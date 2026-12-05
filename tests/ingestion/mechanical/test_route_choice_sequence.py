"""Issue #211 (ADR-015b 15b-47): a route choice is an ordinary stored
decision of the Sojourner. The announce Turn starts a sequence that asks
"which way did you mean?" and holds nothing else; their answer is one
``mechanical_decision`` event, and the delivery carries the route and the
option chosen back to the Turn that resolves the move.

The real action-resolution service, store and orchestrator
(``sequence_stack``); only the GameMaster's adjudication is replaced, by the
service's own ``ask_route``.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.mapper import coords
from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg.models import MechanicalDecisionInvalidError
from afterworlds.pipeline.rpg.movement import CoarseHop
from afterworlds.pipeline.rpg.route_choice import RouteCandidate, RouteChoice
from tests.ingestion.mechanical.sequence_stack import (
    Stack,
    no_backend_dice,
    stack,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    g1_store,
)

__all__ = ["g1_store", "stack"]  # fixtures used by pytest


def _candidate(letter: str, via: str, label: str, squares: str) -> RouteCandidate:
    *route, crossing = (coords.parse(s) for s in squares.split())
    return RouteCandidate(
        option_id=f"path_{letter.lower()}",
        letter=letter,
        route=tuple(route),
        hop=CoarseHop(via=via, area="mill", zone="mill_floor", crossing=crossing),
        summary=f"by the {label}",
        via_label=label,
    )


CHOICE = RouteChoice(
    area="mill",
    area_label="the mill",
    revision=3,
    candidates=(
        _candidate("A", "mill_door", "mill door", "B5 C5 D5 E5"),
        _candidate("B", "loading_bay", "loading bay", "B5 C6 D7 E8"),
    ),
).as_json()


def _asking(stack: Stack, monkeypatch: pytest.MonkeyPatch) -> None:
    """The Turn's adjudication is the route question alone."""
    adjudication = stack.orchestrator._rpg_adjudication_service  # noqa: SLF001
    assert adjudication is not None

    def adjudicate(_ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        return adjudication.ask_route(kw["story_id"], state, sheet, dice, CHOICE)

    monkeypatch.setattr(adjudication, "adjudicate", adjudicate)


def test_a_route_choice_is_a_stored_decision_that_carries_the_route(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_backend_dice(monkeypatch)
    _asking(stack, monkeypatch)
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    announce = stack.turn(story, "I head into the mill.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_decision is not None
    assert view.interaction_phase is RpgInteractionPhase.PENDING_MECHANICAL_DECISION
    decision = view.pending_decision
    assert decision.prompt == "Which way did you mean?"
    assert [
        (o.option_id, o.player_visible_label, o.route and o.route.via_label)
        for o in decision.options
    ] == [
        ("path_a", "Path A: by the mill door", "mill door"),
        ("path_b", "Path B: by the loading bay", "loading bay"),
    ]
    path_b = decision.options[1].route
    assert path_b is not None
    assert path_b.squares == ("B5", "C6", "D7")
    assert (path_b.area_label, path_b.map_revision) == ("the mill", 3)
    # Nothing resolved and nothing audited: the move waits for the answer.
    assert stack.events(story) == [] and stack.audit(story) == []
    assert stack.sequences.current(story.story_id) == view  # reload

    def submit(option: str) -> Any:
        return stack.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=decision.decision_request_id,
                expected_decision_revision=decision.decision_revision,
                option_id=option,
            )
        )

    with pytest.raises(MechanicalDecisionInvalidError):
        submit("path_c")
    ready = submit("path_b")
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    [event] = stack.events(story)
    assert event.kind == "mechanical_decision"
    payload = json.loads(event.payload_json)
    assert payload["accepted_decision_option_id"] == "path_b"

    sequence_id = UUID(stack.sequence(story)["sequence_id"])
    delivery = stack.sequences.prepare_delivery(
        story.story_id, sequence_id, story.node_id
    )
    assert delivery.route == (CHOICE, "path_b")
    assert delivery.records == ()


def test_without_the_mapper_a_chosen_route_waits(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The resume fails closed and the answered sequence stays ready: play
    never goes on past a route it can't resolve."""
    no_backend_dice(monkeypatch)
    _asking(stack, monkeypatch)
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    stack.turn(story, "I head into the mill.")
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_decision is not None
    stack.sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=view.pending_decision.decision_request_id,
            expected_decision_revision=view.pending_decision.decision_revision,
            option_id="path_a",
        )
    )
    turns = stack.turns()
    stack.orchestrator._spatial = None  # noqa: SLF001 — no mapper wired
    result = stack.resume(story)
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "mapper" in (result.pipeline_error_summary or "")
    assert stack.sequence(story)["status"] == "ready_for_narration"
    assert stack.turns() == turns
