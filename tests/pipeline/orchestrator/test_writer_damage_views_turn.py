"""#231 M1 (PR #256 review, both P2s): on a delivered Turn and on a resumed
one, the Writer is handed the acting character's own damage only, as rolled
before its save and as taken, with its Hit Points before and after. An ally
in the same breath, a hidden roll and a creature say nothing of the kind.

The real pass, the real action-resolution sequence and the store. The ally
is a second stored sheet. Expected text comes from the script and the
printed Acid Breath (DC 11 Dexterity, 5d8 Acid, half on a success:
``monsters-A-Z.md``:1576): every d8 is 2, so the breath rolls 10, a success
takes 5 and a failure 10. Nothing expected is read back from the record.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import HitPoints, SubjectReference
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_rage_turn import _edge, _json
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixtures)
    LUCK_AT_0,
    _audit,
    _delivered,
    _records,
    faces,
    opened,
)

LINE = (
    "Acid Breath. You took 5 damage (rolled 10; halved to 5). "
    "Your Hit Points: 20 → 15."
)


def _summaries(result: Any) -> list[str]:
    return [
        v.player_facing_summary for v in result.rpg_adjudication_result.writer_views
    ]


def _world(open_: Any) -> Any:
    """The acting Halfling wizard at 20 of 20 HP, every non-d20 die a 2."""
    world = open_(hit_points=HitPoints(current=20, maximum=20, temporary=0))
    world.others[:] = [2] * 5
    return world


def _ally(world: Any) -> SubjectReference:
    """A second stored character in the story, a Human wizard at 40 of 40,
    read by id from the store as production's reader does."""
    from afterworlds.models.character_sheet import RpgCharacterSheetBase
    from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
    from tests.pipeline.orchestrator.test_spatial_turn import NOW
    from tests.pipeline.rpg.test_auras import WIZARD, _pc

    index = world.adjudication.index
    state = _pc(WIZARD, 3).stored.state.model_copy(
        update={"hit_points": HitPoints(current=40, maximum=40, temporary=0)}
    )
    ally_id = uuid4()
    factory = world.rig.session_factory
    with factory() as s:
        create_rpg_base_sheet(
            s,
            RpgCharacterSheetBase(
                sheet_id=ally_id,
                story_id=world.rig.story_id,
                character_name="Brin",
                created_at=NOW,
                updated_at=NOW,
            ),
        )
        state_store.create_character_state(s, ally_id, state, index.binding, now="t")
        s.commit()
    service = world.adjudication.service
    read = service._subject_loader  # noqa: SLF001

    def subject(story: Any, ref: Any) -> Any:
        if ref.kind == "character" and ref.subject_id == ally_id:
            with factory() as s:
                stored = state_store.get_character(s, ally_id)
            assert stored is not None
            return TurnCharacter(stored, (), (), index)
        return read(story, ref)

    service._subject_loader = subject  # noqa: SLF001
    return SubjectReference(kind="character", subject_id=ally_id)


def _hp(world: Any, who: SubjectReference) -> int:
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, who.subject_id)
    assert stored is not None and stored.state.hit_points is not None
    return stored.state.hit_points.current


def _breath(world: Any, *targets: SubjectReference, visibility: str = "shown") -> Any:
    """A stored Black Dragon Wyrmling's turn: Acid Breath on *targets*."""
    from tests.pipeline.rpg.test_creature_effects import _breath as breath_of
    from tests.pipeline.rpg.test_creature_effects import _wyrmling

    with world.rig.session_factory() as s:
        stored = state_store.create_creature(
            s,
            world.rig.story_id,
            "Wyrmling",
            _wyrmling().stored.state,
            world.adjudication.index.binding,
            now="t",
        )
        s.commit()
    foe = SubjectReference(kind="creature", subject_id=stored.creature_id)
    read = world.adjudication.service._subject_loader  # noqa: SLF001
    breath = _json(
        breath_of(read(world.rig.story_id, foe), *(read(None, t) for t in targets))
    )
    breath["visibility"] = visibility
    return [_edge("begin_turn", foe), breath, _edge("end_turn", foe)]


def _no_ally_values(told: list[str]) -> None:
    text = " ".join(told)
    for ally_value in ("took 10", "40", "30"):
        assert ally_value not in text, (ally_value, text)


def _own_hit(world: Any, sequence_id: Any = None) -> dict[str, Any]:
    """The acting character's hit as stored (audit row, or sequence ledger)."""
    if sequence_id is None:
        rows = [json.loads(r.modifiers_json) for r in _audit(world)]
    else:
        rows = [json.loads(r["modifiers_json"]) for r in _records(world, sequence_id)]
    [effect] = [m for m in rows if m.get("operation") == "creature_save_effect"]
    me = str(world.me.subject_id)
    [hit] = [t["damage"] for t in effect["targets"] if t["subject"]["subject_id"] == me]
    return dict(hit)


@pytest.mark.parametrize(
    "actor_first", [True, False], ids=["actor-first", "ally-first"]
)
def test_a_delivered_breath_tells_only_the_actors_damage(
    opened: Any, faces: list[int], actor_first: bool  # noqa: F811
) -> None:
    """The actor saves (19) and takes 5 of the 10; the ally fails (2) and
    takes all 10. Only the actor's 5 and 20 → 15 reach the Writer, in
    either target order; both sheets persist their own Hit Points."""
    world = _world(opened)
    ally = _ally(world)
    order = (world.me, ally) if actor_first else (ally, world.me)
    faces[:] = [19, 2] if actor_first else [2, 19]
    world.adjudication.rolls = _breath(world, *order)
    result = _delivered(world.rig.turn("I brace."))
    assert world.drawn.count("5d8") == 1, world.drawn
    told = _summaries(result)
    assert LINE in told, told
    _no_ally_values(told)
    assert (_hp(world, world.me), _hp(world, ally)) == (15, 30)
    # The persisted provenance keeps all three amounts.
    hit = _own_hit(world)
    assert (hit["rolled_before_save"], hit["rolled"], hit["taken"]) == (10, 5, 5)


@pytest.mark.parametrize(
    "actor_first", [True, False], ids=["actor-first", "ally-first"]
)
def test_a_resumed_breath_tells_only_the_actors_damage(
    opened: Any, faces: list[int], actor_first: bool  # noqa: F811
) -> None:
    """The actor's save rolls a 1; Halfling Luck pauses the Turn and the
    reroll (20) saves. The resumed Turn rebuilds the same single line from
    the stored record."""
    world = _world(opened)
    ally = _ally(world)
    order = (world.me, ally) if actor_first else (ally, world.me)
    faces[:] = [1, 20, 2] if actor_first else [2, 1, 20]
    world.adjudication.rolls = _breath(world, *order)
    _delivered(world.rig.turn("I brace."))
    ready = world.answer(LUCK_AT_0)
    resumed = _delivered(world.resume(ready.sequence_id))
    told = _summaries(resumed)
    assert LINE in told, told
    _no_ally_values(told)
    assert (_hp(world, world.me), _hp(world, ally)) == (15, 30)
    hit = _own_hit(world, ready.sequence_id)
    assert (hit["rolled_before_save"], hit["rolled"], hit["taken"]) == (10, 5, 5)


def test_an_ally_only_breath_tells_no_damage(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _world(opened)
    ally = _ally(world)
    faces[:] = [2]
    world.adjudication.rolls = _breath(world, ally)
    result = _delivered(world.rig.turn("I watch."))
    told = _summaries(result)
    assert "Acid Breath" in told, told
    assert not any("You" in s or "Your" in s for s in told), told
    assert (_hp(world, world.me), _hp(world, ally)) == (20, 30)


def test_a_hidden_breath_tells_no_damage_or_hit_points(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _world(opened)
    ally = _ally(world)
    faces[:] = [19, 2]
    world.adjudication.rolls = _breath(world, world.me, ally, visibility="hidden")
    result = _delivered(world.rig.turn("I brace."))
    assert (_hp(world, world.me), _hp(world, ally)) == (15, 30)  # it did land
    told = " ".join(_summaries(result)).lower()
    for secret in ("took", "hit points", "rolled", "20", "15", "40", "30"):
        assert secret not in told, (secret, told)
