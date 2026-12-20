"""CRD Issue 15d (#231 M1): the GameMaster's Heroic Inspiration award in a
move interrupted for an Opportunity Attack, delivered end to end.

Everything real except the GameMaster's script: the orchestrator, the
spatial turn on a stored map, the adjudication pass, the action-resolution
sequence and its checkpoints, on recorded, certified C25
(``test_reroll_turn``'s rig, with stored goblins on the mill yard map).

A hit that changes the mover asks "keep going?"; the announce Turn is a
delivery checkpoint (ADR-015b 15b-50), applying the hit and nothing of the
award. A later hit asks again in its own Turn (``due``), which gives nothing
either. The final delivery gives the award once, last, on the holding the
whole move left; a failed delivery rolls it back and the retry gives it
once; a replay is refused. A spend inside the move comes first: hidden, the
award is told neutrally; shown, as gained. The GameMaster's reason reaches
no player surface.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import fixture
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import inspiration, rerolls
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_encounter_movement import _reader
from tests.pipeline.orchestrator.test_heroic_inspiration_award_turn import (
    GIVEN,
    MARKER,
    _awarding,
    _awards,
    _stored_only_backend,
    _told,
    gm,
)
from tests.pipeline.orchestrator.test_reroll_turn import (
    _audit,
    _delivered,
    faces,
    opened,
    typed_index,
)
from tests.pipeline.rpg.test_inspiration_award import c25_selected
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

__all__ = ["c25_selected", "faces", "gm", "opened"]  # fixtures used by pytest

#: Past the goblin at G8 (its trigger at F8) and on to E9.
PAST_GOBLIN = ("B5", "C6", "D7", "E8", "F8", "E9")
#: On past a second goblin at D10 (its trigger at E10), with Dash.
PAST_BOTH = (*PAST_GOBLIN, "E10", "F10")
SECOND = (3, 9)  # D10
GHAST = "monsters.ghast.ghast"


def _squares(labels: tuple[str, ...]) -> DrawnRoute:
    return DrawnRoute(squares=labels, dash=len(labels) > 6)


def _foe(template: str, hp: int) -> Any:
    return _creature(template, hp=hp)


@pytest.fixture()
def moving(
    opened: Any, monkeypatch: pytest.MonkeyPatch, c25_selected: Any
) -> Iterator[Any]:
    """``open(foes, **sheet)``: the reroll rig's world on a map with *foes*
    (``(template, entry, hp, square)``; the first takes the goblin's token at
    G8), each stored, in an encounter where the hero's turn has begun. The
    scripted GameMaster takes every Opportunity Attack code finds."""
    index = typed_index(c25_selected)

    def open_(
        foes: list[tuple[str, str, int, Any]], hidden: bool = False, **sheet: Any
    ) -> Any:
        made = [(_foe(t, hp), entry, square) for t, entry, hp, square in foes]
        snapshot = fixture.build(
            fixture.FixtureRefs(goblin_ref=f"creature:{made[0][0].subject_id}"),
            with_hidden=False,
        )
        extra = tuple(
            Token(
                token_id=f"foe-{n}",
                glyph="G",
                ref=f"creature:{foe.subject_id}",
                side="hostile",
                square=square,
            )
            for n, (foe, _, square) in enumerate(made[1:], 2)
        )
        snapshot = snapshot.model_copy(update={"tokens": (*snapshot.tokens, *extra)})
        real = spatial._make_rig

        def on_the_map(factory: Any, **kw: Any) -> Any:
            return real(
                factory,
                snapshot,
                coordination_reader=_reader(factory),
                subject_loader=kw["adjudication"]._subject,
                **kw,
            )

        monkeypatch.setattr(spatial, "_make_rig", on_the_map)
        world = opened(index=index, species="human", **sheet)
        monkeypatch.setattr(spatial, "_make_rig", real)
        entries = {}
        with world.rig.session_factory() as s:
            for foe, entry, _ in made:
                state_store.create_creature(
                    s,
                    world.rig.story_id,
                    "Foe",
                    foe.stored.state,
                    index.binding,
                    now="t",
                    creature_id=foe.subject_id,
                )
                entries[str(foe.subject_id)] = entry
            order = (
                InitiativeEntry(subject=world.me, total=20),
                *(
                    InitiativeEntry(
                        subject=SubjectReference(
                            kind="creature", subject_id=foe.subject_id
                        ),
                        total=10 - n,
                    )
                    for n, (foe, _, _) in enumerate(made)
                ),
            )
            read = coordination.read(s, world.rig.story_id)
            doc, start = coordination.start_encounter(
                read.document, order, encounter_id=uuid4()
            )
            doc, begin = coordination.apply_edge(
                doc, "begin", world.me, begun_this_turn=False
            )
            coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
            s.commit()
        scripted = world.adjudication.adjudicate

        def adjudicate(*args: Any, **kw: Any) -> Any:
            world.adjudication.rolls = [
                _strike(world, t, entries[str(t.reactor.subject_id)], hidden)
                for t in kw.get("triggers") or ()
            ]
            return scripted(*args, **kw)

        world.adjudication.adjudicate = adjudicate
        return world

    yield open_


def _strike(world: Any, trigger: Any, entry: str, hidden: bool) -> dict[str, Any]:
    return {
        "check_label": "The foe strikes as the hero passes",
        "subsystem_tag": "attack",
        "visibility": "hidden" if hidden else "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": {
                "kind": "creature",
                "subject_id": str(trigger.reactor.subject_id),
            },
            "entry": entry,
            "target": reroll._ref(world.me),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
        },
        "reaction_to": trigger.trigger_id,
    }


def _announced(world: Any, gm: Any, route: tuple[str, ...]) -> Any:
    """The announce Turn with the award: a checkpoint that asks "keep
    going?", giving nothing of the award yet."""
    gm.extra = _awarding(MARKER)
    _delivered(world.rig.turn("I dash past them, heroically.", _squares(route)))
    gm.extra = {}
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert "keep_going" in [o.option_id for o in view.pending_decision.options]
    assert MARKER not in view.model_dump_json()
    assert _awards(world) == []
    assert GIVEN not in _told(world) and MARKER not in _told(world)
    return view


def _hp(world: Any) -> int:
    hp = world.state().hit_points
    assert hp is not None
    return int(hp.current)


def _final(world: Any, ready: Any) -> Any:
    resumed = _delivered(world.resume(ready.sequence_id))
    [award] = _awards(world)
    rows = [json.loads(r.modifiers_json) for r in _audit(world)]
    assert rows[-1]["operation"] == inspiration.AWARD  # after the ledger's rows
    assert _audit(world)[-1].turn_id == str(resumed.turn_id)
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert len(_awards(world)) == 1
    _stored_only_backend(world, MARKER)
    return award


def test_a_checkpointed_move_gives_the_award_once_on_its_final_delivery(
    moving: Any, faces: list[int], gm: Any, caplog: pytest.LogCaptureFixture
) -> None:
    world = moving([(GOBLIN_TEMPLATE, "Scimitar", 10, None)], heroic_inspiration=False)
    start_hp = _hp(world)
    faces[:] = [18]
    with caplog.at_level(logging.DEBUG):
        _announced(world, gm, PAST_GOBLIN)
        # The checkpoint applied and audited the hit, and nothing more.
        assert _hp(world) == start_hp - 5
        assert _audit(world) != []
        assert world.state().heroic_inspiration is False
        ready = world.answer("keep_going")
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        award = _final(world, ready)
    assert (award["outcome"], award["before"], award["reason"]) == (
        "gained",
        False,
        MARKER,
    )
    assert world.state().heroic_inspiration is True
    assert _hp(world) == start_hp - 5  # the hit is not applied twice
    assert GIVEN in _told(world) and MARKER not in _told(world)
    assert MARKER not in caplog.text


def test_a_failed_final_delivery_rolls_back_and_the_retry_awards_once(
    moving: Any, faces: list[int], gm: Any
) -> None:
    world = moving([(GOBLIN_TEMPLATE, "Scimitar", 10, None)], heroic_inspiration=False)
    faces[:] = [18]
    _announced(world, gm, PAST_GOBLIN)
    ready = world.answer("keep_going")
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    # Nothing landed: no row, and the holding the award would set is unset.
    assert _awards(world) == [] and world.state().heroic_inspiration is False
    writer.raise_exc = None
    award = _final(world, ready)
    assert award["outcome"] == "gained"
    assert world.state().heroic_inspiration is True


def test_a_later_pause_gives_nothing_and_the_final_delivery_gives_it_once(
    moving: Any, faces: list[int], gm: Any
) -> None:
    """The second goblin's hit asks again: its own Turn (``due``) narrates
    the hit and gives nothing, through a failed attempt and its retry; the
    final delivery then gives the award once."""
    world = moving(
        [
            (GOBLIN_TEMPLATE, "Scimitar", 10, None),
            (GOBLIN_TEMPLATE, "Scimitar", 10, SECOND),
        ],
        heroic_inspiration=True,
    )
    start_hp = _hp(world)
    faces[:] = [18, 18]
    world.others[:] = [1, 1]  # each Scimitar hit deals 1 + 2: 7 -> 4 -> 1
    _announced(world, gm, PAST_BOTH)
    due = world.answer("keep_going")
    assert due.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(due.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _hp(world) == start_hp - 3 and _awards(world) == []
    writer.raise_exc = None
    _delivered(world.resume(due.sequence_id))
    # The later pause's Turn: the second hit, the question, no award.
    assert _hp(world) == start_hp - 6
    assert _awards(world) == [] and world.state().heroic_inspiration is True
    told = _told(world)
    assert "this one is lost" not in told and MARKER not in told
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert MARKER not in view.model_dump_json()
    ready = world.answer("keep_going")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    award = _final(world, ready)
    # Held through the whole move: a duplicate, lost, never stacked.
    assert (award["outcome"], award["effects"]) == ("lost", [])
    assert world.state().heroic_inspiration is True
    assert "this one is lost" in _told(world)
    assert _hp(world) == start_hp - 6


def test_a_hidden_spend_in_the_move_is_followed_by_a_neutral_award(
    moving: Any, faces: list[int], gm: Any
) -> None:
    """A Ghast's hidden Claw: the hero's save shows a natural 1, and the
    standing preference spends the held Heroic Inspiration on it. The
    checkpoint applies the spend; the final delivery gives the award
    (gained), told without telling gained from lost."""
    world = moving(
        [(GHAST, "Claw", 40, None)],
        hidden=True,
        heroic_inspiration=True,
        heroic_inspiration_hidden_reroll=rerolls.HIDDEN_NATURAL_1,
    )
    faces[:] = [18, 1, 15]
    world.others[:] = [1, 1]  # the Claw's 2d6: 7 Hit Points stay above 0
    _announced(world, gm, PAST_GOBLIN)
    assert world.state().heroic_inspiration is False  # spent at the checkpoint
    ready = world.answer("keep_going")
    award = _final(world, ready)
    assert (award["outcome"], award["before"]) == ("gained", False)
    assert world.state().heroic_inspiration is True
    told = _told(world)
    assert "holds at most one" in told
    assert GIVEN not in told and "this one is lost" not in told
    assert "reroll" not in told.lower()


def test_a_shown_spend_in_the_move_is_followed_by_a_gained_award(
    moving: Any, faces: list[int], gm: Any
) -> None:
    """A Ghast's shown Claw: the hero's save shows a 1 and the Sojourner is
    offered the reroll before "keep going?". They spend the held Heroic
    Inspiration; the hit and the spend land once, and the final delivery
    gives the award after them (gained), told as such."""
    world = moving([(GHAST, "Claw", 40, None)], heroic_inspiration=True)
    faces[:] = [18, 1, 15]
    world.others[:] = [1, 1]  # the Claw's 2d6: 7 Hit Points stay above 0
    gm.extra = _awarding(MARKER)
    _delivered(world.rig.turn("I dash past it, heroically.", _squares(PAST_GOBLIN)))
    gm.extra = {}
    asked = world.sequences.current(world.rig.story_id)
    assert asked is not None and asked.pending_decision is not None
    assert MARKER not in asked.model_dump_json() and _awards(world) == []
    [reroll_option] = [
        o.option_id
        for o in asked.pending_decision.options
        if o.option_id.startswith(rerolls.HEROIC)
    ]
    # The hit, with the save rerolled, then asks "keep going?": a later pause,
    # whose Turn (``due``) delivers the hit and the spend, and no award.
    due = world.answer(reroll_option)
    assert due.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    assert world.state().heroic_inspiration is True and _audit(world) == []
    _delivered(world.resume(due.sequence_id))
    assert world.state().heroic_inspiration is False and _awards(world) == []
    assert GIVEN not in _told(world) and MARKER not in _told(world)
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert MARKER not in view.model_dump_json()
    ready = world.answer("keep_going")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    award = _final(world, ready)
    assert (award["outcome"], award["before"]) == ("gained", False)
    assert world.state().heroic_inspiration is True
    assert world.drawn.count("1d20") == 3  # attack, save, the one reroll
    assert GIVEN in _told(world) and MARKER not in _told(world)
