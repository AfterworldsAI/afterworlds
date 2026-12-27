"""CRD Issue 15d (#231 M1): a non-acting Orc's Relentless Endurance on
ordinary delivered Turns (``character-origins.md``:323).

The wolf's Bite (1d6 + 2; at most 14 on a Critical Hit) lands on Grisha, an
Orc Wizard 3 stored in the story who is not the acting character, so the
route cannot ask her player. Damage that could drop her to 0 with her use
left refuses before any die and changes nothing; Temporary Hit Points absorb
the bound first (``orc.before_damage``). Damage that cannot drop her, or a
spent use (an ordinary drop), delivers and persists.

The real adjudication pass and action-resolution sequence on the selected
release (``test_reroll_turn._world``), the ``beside`` rig's second stored
character (``test_fiend_turn``), read by the Turn's subject loader.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import HitPoints
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _delivered,
    _World,
    faces,
)
from tests.pipeline.rpg.test_relentless_endurance_c24 import _orc, c24


@pytest.fixture()
def grisha(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., _World]]:
    """A wizard's story with Grisha stored beside it at *current* Hit Points
    (*temporary* held; *expended*: her use's counter)."""
    from afterworlds.models.character_sheet import RpgCharacterSheetBase
    from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
    from tests.pipeline.orchestrator.test_spatial_turn import NOW

    worlds: list[_World] = []

    def open_(current: int, temporary: int = 0, expended: int | None = None) -> _World:
        index = c24()
        world = reroll._world(session_factory, monkeypatch, index=index, species=None)
        hp = HitPoints(current=current, maximum=40, temporary=temporary)
        state = _orc(expended=expended, index=index, hit_points=hp).stored.state
        orc_id = uuid4()
        with session_factory() as s:
            create_rpg_base_sheet(
                s,
                RpgCharacterSheetBase(
                    sheet_id=orc_id,
                    story_id=world.rig.story_id,
                    character_name="Grisha",
                    created_at=NOW,
                    updated_at=NOW,
                ),
            )
            state_store.create_character_state(s, orc_id, state, index.binding, now="t")
            s.commit()
        acting = world.adjudication._subject  # noqa: SLF001

        def subject(story: Any, ref: Any) -> Any:
            if ref.kind == "character" and ref.subject_id == orc_id:
                with session_factory() as s:
                    stored = state_store.get_character(s, orc_id)
                assert stored is not None
                return TurnCharacter(stored, (), (), index)
            return acting(story, ref)

        world.adjudication.service._subject_loader = subject  # noqa: SLF001
        world.orc_id = orc_id  # type: ignore[attr-defined]
        worlds.append(world)
        return world

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _stored(world: _World) -> Any:
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, world.orc_id)  # type: ignore[attr-defined]
    assert stored is not None
    return stored


def _wolf_bites(world: _World) -> Any:
    """The wolf's turn: it begins, the wolf bites Grisha, it ends."""
    grisha = {"kind": "character", "subject_id": str(world.orc_id)}  # type: ignore[attr-defined]
    bite = {
        "check_label": "The wolf bites Grisha",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": reroll._ref(world.foe),
            "entry": "Bite",
            "target": grisha,
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }
    world.adjudication.rolls = [
        reroll._edge("begin_turn", world.foe),
        bite,
        reroll._edge("end_turn", world.foe),
    ]
    return world.rig.turn("The wolf lunges at Grisha.")


def _coordination(world: _World) -> Any:
    with world.rig.session_factory() as s:
        return coordination.read(s, world.rig.story_id)


@pytest.mark.parametrize(
    ("current", "temporary"),
    [(10, 0), (14, 0), (10, 3)],
    ids=["can-drop", "exactly-the-bound", "temp-hp-too-few"],
)
def test_a_bite_that_could_drop_her_refuses_before_any_die_and_changes_nothing(
    grisha: Any, faces: list[int], current: int, temporary: int  # noqa: F811
) -> None:
    world = grisha(current, temporary)
    before, read = _stored(world), _coordination(world)
    refused = _wolf_bites(world)
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    # No die, no audit, no state, no turn edge.
    assert world.drawn == [] and _audit(world) == []
    after = _stored(world)
    assert (after.revision, after.state) == (before.revision, before.state)
    assert world.wolf_hp() == 40
    assert _coordination(world).revision == read.revision
    assert any(
        "relentless_endurance can answer this damage's drop" in str(e)
        for e in world.adjudication.raised
    ), world.adjudication.raised
    summary = refused.pipeline_error_summary or ""
    assert summary == PUBLIC, summary
    assert str(world.orc_id) not in summary  # type: ignore[attr-defined]


#: The party's wording for the refusal, as the orchestrator reports it today:
#: it names the party member's own species trait, never her id or a die.
PUBLIC = (
    "adjudication pass failed: [unsupported_capability] the target's species trait "
    "character_origins.orc/relentless_endurance can answer this damage's drop to "
    "0 Hit Points and is not executable here"
)


@pytest.mark.parametrize(
    ("current", "temporary", "expended", "left"),
    [
        (15, 0, None, (10, 0)),  # one past the bound: it cannot drop her
        (10, 10, None, (10, 5)),  # Temporary Hit Points absorb the bound
        (4, 0, 1, (0, 0)),  # spent: an ordinary drop, never judged on HP
    ],
    ids=["above-the-bound", "temp-hp-absorbs", "use-spent"],
)
def test_a_bite_that_cannot_turn_on_the_trait_delivers_and_persists(
    grisha: Any,
    faces: list[int],  # noqa: F811
    current: int,
    temporary: int,
    expended: int | None,
    left: tuple[int, int],
) -> None:
    """Every die 3 (d20 15): the Bite hits for 5."""
    world = grisha(current, temporary, expended)
    _delivered(_wolf_bites(world))
    assert world.drawn == ["1d20", "1d6"], world.drawn
    hp = _stored(world).state.hit_points
    assert (hp.current, hp.temporary) == left
    assert world.state().hit_points.current == world.state().hit_points.maximum
