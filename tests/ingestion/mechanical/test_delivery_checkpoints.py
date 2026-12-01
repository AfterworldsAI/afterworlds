"""Delivery checkpoints on a stored sequence (issue #211 M2b3, ADR-015b
15b-50), on the backend stack (``sequence_stack``).

A delivered Turn that reaches a pause applies the effects of the operations
it narrates, then checkpoints them: their roll events are audited once, the
sequence's ``delivered_through`` mark advances by compare-and-set, and the
reads the sequence rests on are re-read. The rest of the sequence then
resolves against the applied state, and its final delivery audits and
applies only what came after the checkpoint.

The orchestrator applies the narrated effects and edges in production; here
the test applies the Club's, in the checkpoint's transaction, as that Turn
would.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest

from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.models.rpg import (
    MechanicalDecisionSubmission,
    ResolvedAdjudicationRecord,
)
from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.orchestrator.service import OrchestratorService
from afterworlds.pipeline.rpg.models import (
    ActionSequenceIntegrityError,
    ActionSequenceStateConflictError,
)
from afterworlds.pipeline.rpg.steps import MoveContinuation
from afterworlds.services.dnd5e_state import coordination, store
from afterworlds.services.dnd5e_state.effects import apply_effects
from tests.ingestion.mechanical.sequence_stack import (
    Stack,
    Story_,
    no_backend_dice,
    stack,
)
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
    club_attack,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    g1_store,
    gm,
)

__all__ = ["g1_store", "gm", "stack"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]


def _club_then_dagger(stack: Stack, gm: GM) -> tuple[Story_, UUID, UUID, Any]:
    """A delivered plain Turn (for its id), then the Club and the Dagger's
    Light extra attack on a 4-HP wolf, the Club resolved (16 hits, 3
    damage) and the Dagger's attack die pending."""
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    wolf = stack.creature(story, hp=4)
    plain = stack.turn(story, "I look around.")
    assert plain.disposition is PipelineDisposition.DELIVERED, plain
    assert plain.turn_id is not None
    club = club_attack(stack, story, wolf)
    club_id = club["weapon_attack"]["weapon_item_id"]
    dagger = str(stack.item(story, "equipment.weapons.dagger", equipped=True))
    club["weapon_attack"]["hands"] = {
        "held": [{"item_id": club_id, "hands": 1}, {"item_id": dagger, "hands": 1}],
        "free_hands": 0,
    }
    light = {
        **club,
        "check_label": "Dagger attack",
        "weapon_attack": {
            **club["weapon_attack"],
            "weapon_item_id": dagger,
            "ability": "strength",
            "extra": "light",
        },
    }
    gm.append([begin(story), club, light])
    stack.turn(story, "I club the wolf, then stab with my off-hand dagger.")
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    damage = stack.roll(view.pending_roll, 15).pending_roll
    assert damage is not None
    dagger_attack = stack.roll(damage, 4).pending_roll
    assert dagger_attack is not None and dagger_attack.display_label == "Dagger attack"
    return story, wolf, plain.turn_id, dagger_attack


def _apply_club(
    session: Any, stack: Stack, story: Story_, wolf: UUID, turn_id: UUID
) -> None:
    """Apply the Club's effects to the live wolf and commit its edges and uses
    (the Turn begun, the Attack action and its attack spent), as the Turn
    that narrates it does before its checkpoint."""
    records = [
        ResolvedAdjudicationRecord.model_validate(r)
        for r in json.loads(stack.sequence(story)["records_json"])
    ][:2]
    effects = tuple(e for r in records for e in r.sheet_effects)
    assert effects
    stored = store.get_creature(session, wolf)
    assert stored is not None
    store.save_state(
        session,
        "creature",
        wolf,
        apply_effects(stored.state, effects),
        expected_revision=stored.revision,
        expected_binding=stored.binding,
        now=datetime.now(tz=UTC).isoformat(),
    )
    narrated = SimpleNamespace(
        coordination=coordination.read(session, story.story_id), proposals=records
    )
    OrchestratorService._commit_turn_edges(  # noqa: SLF001
        session,
        narrated,  # type: ignore[arg-type]
        turn_id,
        story.sheet_id,
    )


def _checkpoint(stack: Stack, story: Story_, wolf: UUID, turn_id: UUID) -> None:
    sequence_id = UUID(stack.sequence(story)["sequence_id"])
    with stack.factory() as s:
        _apply_club(s, stack, story, wolf, turn_id)
        stack.sequences.checkpoint(s, sequence_id, delivered=2, turn_id=turn_id)
        s.commit()


def _audit(stack: Stack, story: Story_) -> list[tuple[str, int]]:
    return [(a.check_label, a.total) for a in stack.audit(story)]


def test_a_checkpoint_audits_the_narrated_rolls_once_and_rereads(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_backend_dice(monkeypatch)
    story, wolf, turn_id, _ = _club_then_dagger(stack, gm)
    before = stack.sequence(story)
    assert before["delivered_through"] is None
    club_events = [
        e.event_order
        for e in stack.events(story)
        if json.loads(e.mechanical_provenance)["operation_index"] < 2
    ]

    _checkpoint(stack, story, wolf, turn_id)

    after = stack.sequence(story)
    assert after["delivered_through"] == max(club_events)
    assert after["revision"] == before["revision"] + 1
    assert json.loads(after["plan_json"])["delivered"] == 2
    reads = json.loads(after["reads_json"])
    assert reads != json.loads(before["reads_json"])  # the wolf moved
    assert stack.hp(wolf) == (2, 1)
    assert _audit(stack, story) == [("Club attack", 16), ("Club damage", 3)]
    assert {a.turn_id for a in stack.audit(story)} == {str(turn_id)}


def test_a_second_or_premature_checkpoint_is_refused(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_backend_dice(monkeypatch)
    story, wolf, turn_id, _ = _club_then_dagger(stack, gm)
    _checkpoint(stack, story, wolf, turn_id)
    sequence_id = UUID(stack.sequence(story)["sequence_id"])
    for delivered in (2, 3):  # already applied; not yet resolved
        with stack.factory() as s, pytest.raises(ActionSequenceIntegrityError):
            stack.sequences.checkpoint(
                s, sequence_id, delivered=delivered, turn_id=turn_id
            )
    assert len(stack.audit(story)) == 2


def test_a_concurrent_checkpoint_loses_the_compare_and_set(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_backend_dice(monkeypatch)
    story, wolf, turn_id, _ = _club_then_dagger(stack, gm)
    sequence_id = UUID(stack.sequence(story)["sequence_id"])
    with stack.factory() as s:
        stale = s.get(ActionResolutionSequenceORM, str(sequence_id))  # this read
        assert stale is not None
        _checkpoint(stack, story, wolf, turn_id)  # the other Turn wins
        assert stack.sequence(story)["revision"] == stale.revision + 1
        with pytest.raises(ActionSequenceStateConflictError):
            stack.sequences.checkpoint(s, sequence_id, delivered=2, turn_id=turn_id)
    assert len(stack.audit(story)) == 2  # the winner's alone


def test_the_rest_resolves_on_the_applied_state_and_nothing_is_applied_twice(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the checkpoint the Dagger's 2 damage resolves against the live
    1 HP, so the knockout is offered; the final delivery audits and applies
    the Dagger alone."""
    no_backend_dice(monkeypatch)
    story, wolf, turn_id, dagger_attack = _club_then_dagger(stack, gm)
    _checkpoint(stack, story, wolf, turn_id)

    dagger_damage = stack.roll(dagger_attack, 15).pending_roll
    assert dagger_damage is not None
    # The projection starts from the live wolf, which already carries the
    # checkpointed Club: it is not folded in a second time.
    projected = json.loads(stack.sequence(story)["projected_state_json"])
    assert projected[f"creature:{wolf}"]["hit_points"]["current"] == 1
    assert json.loads(stack.sequence(story)["provisional_effects_json"]) == []
    paused = stack.roll(dagger_damage, 3)
    assert paused.pending_decision is not None
    ready = stack.sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=paused.pending_decision.decision_request_id,
            expected_decision_revision=paused.pending_decision.decision_revision,
            option_id="knock_out",
        )
    )
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    dagger = ResolvedAdjudicationRecord.model_validate(
        json.loads(stack.sequence(story)["records_json"])[2]
    )
    assert json.loads(stack.sequence(story)["provisional_effects_json"]) == [
        e.model_dump(mode="json") for e in dagger.sheet_effects
    ]
    result = stack.resume(story)
    assert result.disposition is PipelineDisposition.DELIVERED, result

    assert _audit(stack, story) == [
        ("Club attack", 16),
        ("Club damage", 3),
        ("Dagger attack", 16),
        ("Dagger damage", 2),
    ]
    revision, current = stack.hp(wolf)
    assert revision == 3  # the Club at the checkpoint, the Dagger at delivery
    assert current == 1  # knocked out at 1 HP, as without a checkpoint
    assert stack.sequence(story)["status"] == "completed"


def _set_due(stack: Stack, story: Story_, trigger: str) -> None:
    """Mark the stored sequence's pause as due for narration, as a resumed
    move's later pause leaves it (issue #211 M2b3)."""
    sequence_id = stack.sequence(story)["sequence_id"]
    with stack.factory() as s:
        row = s.get(ActionResolutionSequenceORM, sequence_id)
        assert row is not None
        plan = json.loads(row.plan_json)
        plan["due"] = trigger
        row.plan_json = json.dumps(plan)
        s.commit()


def test_a_due_pause_is_narrated_before_it_is_answered(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #211 M2b3 (ADR-015b 15b-50): a pause due for narration reads as
    ready for narration and refuses its answer. Its delivery carries what
    resolved so far and what the pause asks; its checkpoint may deliver
    nothing new, records where the move now stands, and clears the due
    narration, after which the pause takes its answer."""
    no_backend_dice(monkeypatch)
    story, wolf, turn_id, dagger_attack = _club_then_dagger(stack, gm)
    _checkpoint(stack, story, wolf, turn_id)
    sequence_id = UUID(stack.sequence(story)["sequence_id"])
    trigger = "opportunity_attack:creature:6:x"
    _set_due(stack, story, trigger)

    gate = stack.sequences.unresolved(story.story_id)
    assert gate is not None
    assert gate.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    with pytest.raises(ActionSequenceStateConflictError, match="Turn to deliver"):
        stack.roll(dagger_attack, 15)

    delivery = stack.sequences.prepare_delivery(
        story.story_id, sequence_id, story.node_id
    )
    assert delivery.due == delivery.stopped_by == trigger
    assert delivery.delivered == 2 and len(delivery.records) == 2
    assert delivery.announcement is not None
    assert delivery.announcement.player_facing_summary.startswith(
        "Roll needed: Dagger attack"
    )

    rest = MoveContinuation(
        mover_token="hero", travelled=("A1", "B1", "C1"), paused_at=1, triggers=()
    )
    with stack.factory() as s:
        stack.sequences.checkpoint(
            s,
            sequence_id,
            delivered=2,
            turn_id=turn_id,
            continuation=rest,
            unreached=("opportunity_attack:creature:8:y",),
        )
        s.commit()
    plan = json.loads(stack.sequence(story)["plan_json"])
    assert plan["due"] is None and plan["delivered"] == 2
    assert plan["unreached"] == ["opportunity_attack:creature:8:y"]
    assert MoveContinuation.load(plan["continuation"]) == rest
    assert len(stack.audit(story)) == 2  # nothing audited twice
    # Without a due narration, a checkpoint that delivers nothing is refused.
    with stack.factory() as s, pytest.raises(ActionSequenceIntegrityError):
        stack.sequences.checkpoint(s, sequence_id, delivered=2, turn_id=turn_id)
    # The pause now takes its answer.
    assert stack.roll(dagger_attack, 15).pending_roll is not None
