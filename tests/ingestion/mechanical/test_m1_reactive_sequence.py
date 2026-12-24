"""CRD Issue 15d (#231 M1): ``ReactionSpent.taken_in_turn`` and a paused
action sequence's exact reads (``sequence.py`` compares the coordination
document it read, canonically, at every advancement).

A record stored before the field (no ``taken_in_turn`` key) must dump as it
was stored, so a sequence paused before the field resumes; a record whose
spent turn really changed still conflicts before any die.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    ReactionSpent,
    SubjectReference,
    TurnBoundEnd,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.persistence.orm.dnd5e_state import RpgTurnCoordinationORM
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg.models import ActionSequenceStateConflictError
from afterworlds.services.dnd5e_state import coordination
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


def test_a_record_naming_no_turn_dumps_in_its_stored_form() -> None:
    them = SubjectReference(kind="creature", subject_id=UUID(int=1))
    ends = TurnBoundEnd(boundary="start", of=them)
    legacy = ReactionSpent(subject=them, ends=ends)
    assert "taken_in_turn" not in legacy.model_dump(mode="json")
    assert "taken_in_turn" not in json.loads(legacy.model_dump_json())
    named = ReactionSpent(subject=them, ends=ends, taken_in_turn=3)
    assert named.model_dump(mode="json")["taken_in_turn"] == 3
    # Round trip both ways.
    assert ReactionSpent.model_validate(legacy.model_dump(mode="json")) == legacy
    assert ReactionSpent.model_validate(named.model_dump(mode="json")) == named


def _ref(kind: str, subject_id: UUID) -> SubjectReference:
    return SubjectReference.model_validate({"kind": kind, "subject_id": subject_id})


def _paused(stack: Stack, gm: Any) -> tuple[Story_, Any]:
    """A player-rolled Club attack on the wolf, paused for its die, in an
    encounter whose wolf took its Reaction on the other wolf's turn."""
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    wolf = stack.creature(story)
    other = stack.creature(story, name="Other wolf")
    hero, them, it = (
        _ref("character", story.sheet_id),
        _ref("creature", wolf),
        _ref("creature", other),
    )
    order = tuple(
        InitiativeEntry(subject=s, total=t)
        for s, t in ((it, 20), (hero, 15), (them, 9))
    )
    with stack.factory() as s:
        read = coordination.read(s, story.story_id)
        doc, started = coordination.start_encounter(
            read.document, order, encounter_id=UUID(int=7)
        )
        doc, b = coordination.apply_edge(doc, "begin", it, begun_this_turn=False)
        doc, r = coordination.take_reaction(doc, them)
        doc, e = coordination.apply_edge(doc, "end", it, begun_this_turn=True)
        coordination.commit(
            s, read, doc, (started, b, r, e), turn_id=UUID(int=8), now="t"
        )
        s.commit()
    gm.append([begin(story), club_attack(stack, story, wolf)])
    announce = stack.turn(story, "I swing my club at the wolf.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    reads = json.loads(stack.sequence(story)["reads_json"])
    [spent] = reads["coordination"]["document"]["encounter"]["reactions_spent"]
    assert spent["taken_in_turn"] == 1
    return story, view.pending_roll


def _rewrite(stack: Stack, story: Story_, change: Any, *, reads: bool) -> None:
    """Apply *change* to every stored spent Reaction: in the coordination row
    and, with *reads*, in the paused sequence's reads (revisions untouched)."""
    with stack.factory() as s:
        row = s.get(RpgTurnCoordinationORM, str(story.story_id))
        assert row is not None
        stored = (
            row.document if isinstance(row.document, dict) else json.loads(row.document)
        )
        for r in stored["encounter"]["reactions_spent"]:
            change(r)
        s.execute(
            sa.update(RpgTurnCoordinationORM)
            .where(RpgTurnCoordinationORM.story_id == str(story.story_id))
            .values(document=stored)
        )
        if reads:
            sequence = stack.sequence(story)
            saved = json.loads(sequence["reads_json"])
            for r in saved["coordination"]["document"]["encounter"]["reactions_spent"]:
                change(r)
            s.execute(
                sa.text(
                    "UPDATE action_resolution_sequences SET reads_json = :r"
                    " WHERE story_id = :s"
                ),
                {"r": json.dumps(saved), "s": str(story.story_id)},
            )
        s.commit()


@pytest.mark.parametrize("legacy", [False, True])
def test_a_paused_sequence_resumes_with_its_spent_reaction(
    stack: Stack, gm: Any, monkeypatch: pytest.MonkeyPatch, legacy: bool
) -> None:
    """*legacy*: the sequence was paused, and the record stored, before
    ``taken_in_turn`` existed (the key absent in both)."""
    no_backend_dice(monkeypatch)
    story, attack = _paused(stack, gm)
    if legacy:
        _rewrite(stack, story, lambda r: r.pop("taken_in_turn"), reads=True)
    after = stack.roll(attack, 15)
    assert after is not None
    assert json.loads(stack.events(story)[0].payload_json)["kind"] == "player_roll"


def test_a_changed_spent_turn_still_conflicts_before_any_die(
    stack: Stack, gm: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The coordination row's record now names another turn, its revision
    unchanged: only the exact document comparison sees it, and it refuses."""
    rolled = no_backend_dice(monkeypatch)
    story, attack = _paused(stack, gm)
    before = stack.sequence(story)

    def moved(r: dict[str, Any]) -> None:
        r["taken_in_turn"] = 2

    _rewrite(stack, story, moved, reads=False)
    with pytest.raises(ActionSequenceStateConflictError, match="changed"):
        stack.roll(attack, 15)
    assert rolled == [] and stack.events(story) == []
    assert stack.sequence(story)["revision"] == before["revision"]
