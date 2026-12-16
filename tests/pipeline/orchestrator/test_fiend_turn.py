"""CRD Issue 15d (#231 M1), candidate C24, on ordinary delivered Turns: a
Fiend Warlock 3's club drops a wolf and Dark One's Blessing's Temporary Hit
Points persist; held ones from another source are the player's question
(answered once), and an attack that could drop its target without
``target_is_enemy`` is refused before any die. A hidden melee drop by the
acting character is refused earlier by the knockout offer, so the hidden
default is proved at the seam (``test_fiend_c24``).

The real adjudication pass and action-resolution sequence
(``test_reroll_turn._world``), on the selected recorded C24 as recorded
(``test_fiend_c24.fiend_index``, no fallback).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import GrantSource
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import fiend
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _club,
    _delivered,
    _World,
    faces,
)
from tests.pipeline.rpg.test_fiend_c24 import FIEND, fiend_index
from tests.services.dnd5e_state.builders import legal_character

OWN = GrantSource(
    record_key=fiend.DARK_ONES_BLESSING, component_key="dark_ones_blessing"
)


@pytest.fixture()
def opened(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    worlds: list[_World] = []

    def open_(held: int = 0) -> _World:
        def warlock(index: Any, *_a: Any, **_k: Any) -> Any:
            state = legal_character(index, "classes.warlock", 3, subclass=FIEND)
            assert state.hit_points is not None
            points = state.hit_points.model_copy(update={"temporary": held})
            return state.model_copy(update={"hit_points": points})

        monkeypatch.setattr(reroll, "legal_character", warlock)
        world = reroll._world(
            session_factory, monkeypatch, index=fiend_index(), species=None
        )
        with session_factory() as s:  # the wolf at 1 Hit Point: the club drops it
            wolf = state_store.get_creature(s, world.wolf)
            assert wolf is not None and wolf.state.hit_points is not None
            points = wolf.state.hit_points.model_copy(update={"current": 1})
            state_store.save_state(
                s,
                "creature",
                world.wolf,
                wolf.state.model_copy(update={"hit_points": points}),
                expected_revision=wolf.revision,
                expected_binding=wolf.binding,
                now="t",
            )
            s.commit()
        worlds.append(world)
        return world

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _attack(world: _World, visibility: str = "shown", **facts: Any) -> list[Any]:
    """The warlock's turn begins, then its club."""
    club = _club(world, visibility)
    club["weapon_attack"].update(facts)
    return [reroll._edge("begin_turn", world.me), club]


def _blessing(world: _World) -> dict[str, Any]:
    """The club's resolved record (every sequence of the story), once."""
    with world.rig.session_factory() as s:
        rows = s.execute(
            sa.text("SELECT records_json FROM action_resolution_sequences")
        ).scalars()
        records = [r for raw in rows for r in json.loads(raw)]
    [found] = [
        json.loads(r["modifiers_json"])["dark_ones_blessing"]
        for r in records
        if "dark_ones_blessing" in json.loads(r["modifiers_json"])
    ]
    assert isinstance(found, dict)
    return found


def _options(world: _World) -> list[str]:
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    return [o.option_id for o in view.pending_decision.options]


def _swing(world: _World) -> Any:
    """The shown club: the knockout offer (asked first) declined."""
    _delivered(world.rig.turn("I swing my club at the wolf."))
    assert _options(world) == ["knock_out", "no_knock_out"]
    return world.answer("no_knock_out")


def test_the_warlocks_kill_grants_temporary_hit_points_that_persist(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened()
    world.adjudication.rolls = _attack(world, target_is_enemy=True)
    ready = _swing(world)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.wolf_hp() == 0
    points = world.state().hit_points  # reloaded from the store
    blessing = _blessing(world)
    assert blessing["result"] == "gained"
    assert points.temporary == blessing["amount"] >= 1
    assert points.temporary_source == OWN
    # A replayed resume is refused and grants nothing again.
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.state().hit_points == points


def test_a_failed_delivery_lands_nothing_and_the_retry_grants_once(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened()
    world.adjudication.rolls = _attack(world, target_is_enemy=True)
    ready = _swing(world)
    drawn = list(world.drawn)
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.state().hit_points.temporary == 0 and world.wolf_hp() == 1
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == drawn  # the same dice, nothing redrawn
    points = world.state().hit_points
    assert points.temporary == _blessing(world)["amount"]
    assert points.temporary_source == OWN and world.wolf_hp() == 0


@pytest.mark.parametrize(
    ("option", "taken"), [(fiend.TAKE, True), (fiend.KEEP, False)], ids=["take", "keep"]
)
def test_held_temporary_hit_points_are_the_players_question_answered_once(
    opened: Any, faces: list[int], option: str, taken: bool  # noqa: F811
) -> None:
    from afterworlds.pipeline.rpg.models import ActionResolutionError

    world = opened(held=1)
    world.adjudication.rolls = _attack(world, target_is_enemy=True)
    _swing(world)
    assert _options(world) == [fiend.TAKE, fiend.KEEP]
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    stale = view.pending_decision
    assert world.state().hit_points.temporary == 1  # nothing lands first
    ready = world.answer(option)
    with pytest.raises(ActionResolutionError):  # a retried answer
        world.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=stale.decision_request_id,
                expected_decision_revision=stale.decision_revision,
                option_id=option,
            )
        )
    _delivered(world.resume(ready.sequence_id))
    points = world.state().hit_points
    blessing = _blessing(world)
    assert blessing["result"] == ("replaced" if taken else "kept")
    assert points.temporary == (blessing["amount"] if taken else 1)
    assert points.temporary_source == (OWN if taken else None)


def test_a_drop_without_the_enemy_fact_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened()
    world.adjudication.rolls = _attack(world)
    refused = world.rig.turn("I swing my club at the wolf.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "target_is_enemy" in str(refused.pipeline_error_summary) or any(
        "target_is_enemy" in str(e) for e in world.adjudication.raised
    )
    assert world.drawn == [] and _audit(world) == [] and world.wolf_hp() == 1
