"""CRD Issue 15d (#231): a pending roll stored before a defaulted instruction
field existed (``faces_counted``, C26) resumes; a stored instruction that
differs in substance still refuses.

Every path that resumes a stored instruction parses it
(``RollInstructionSnapshot.model_validate_json``) and compares models
(``steps.SequenceDice._draw``): an absent defaulted field parses to its
default, so old JSON is the same instruction. The one string comparison
(``sequence._commit_run``) only meets JSON this code wrote, since an
adjustment rewrites the row before it.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
import sqlalchemy as sa

from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg.models import ActionSequenceIntegrityError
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


def _pending_attack(stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch) -> Any:
    no_backend_dice(monkeypatch)
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    wolf = stack.creature(story)
    gm.append([begin(story), club_attack(stack, story, wolf)])
    stack.turn(story, "I swing my club.")
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    return story, view.pending_roll


def _rewrite(stack: Stack, view: Any, change: Any) -> str:
    """Rewrite the pending row's stored instruction JSON with *change*."""
    (row,) = stack.rows(
        "SELECT instruction_snapshot_json FROM pending_roll_requests"
        " WHERE request_id = :r",
        r=str(view.pending_roll_request_id),
    )
    stored = json.loads(row.instruction_snapshot_json)
    assert stored["faces_counted"] is False  # written by the current code
    change(stored)
    text = json.dumps(stored, separators=(",", ":"))
    with stack.factory() as s:
        s.execute(
            sa.text(
                "UPDATE pending_roll_requests SET instruction_snapshot_json = :j"
                " WHERE request_id = :r"
            ),
            {"j": text, "r": str(view.pending_roll_request_id)},
        )
        s.commit()
    return text


def _state(stack: Stack, story: Story_) -> tuple[Any, ...]:
    seq = stack.sequence(story)
    pending = stack.rows(
        "SELECT request_id, status FROM pending_roll_requests WHERE story_id = :s",
        s=str(story.story_id),
    )
    return (seq["revision"], len(stack.events(story)), tuple(map(tuple, pending)))


def test_a_pending_roll_stored_without_a_new_default_field_resumes(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story, attack = _pending_attack(stack, gm, monkeypatch)
    old = _rewrite(stack, attack, lambda d: d.pop("faces_counted"))
    assert "faces_counted" not in old  # the shape stored before C26
    assert stack.sequences.current(story.story_id) is not None  # still readable
    damage = stack.roll(attack, 15).pending_roll  # 15 + 1 hits AC 12
    assert damage is not None
    ready = stack.roll(damage, 3)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    result = stack.resume(story)
    assert result.disposition is PipelineDisposition.DELIVERED, result
    assert stack.audit(story)[0].total == 16


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(faces_counted=True),
        lambda d: d["modifier_components"][0].update(
            value=d["modifier_components"][0]["value"] + 1
        ),
        lambda d: (d.pop("faces_counted"), d.update(critical_on_success=True)),
    ],
    ids=["new-field-tampered", "modifier", "old-shape-with-a-tampered-field"],
)
def test_a_stored_instruction_that_differs_in_substance_still_refuses(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, change: Any
) -> None:
    story, attack = _pending_attack(stack, gm, monkeypatch)
    _rewrite(stack, attack, change)
    before = _state(stack, story)
    with pytest.raises(ActionSequenceIntegrityError):
        stack.roll(attack, 15)
    assert _state(stack, story) == before
