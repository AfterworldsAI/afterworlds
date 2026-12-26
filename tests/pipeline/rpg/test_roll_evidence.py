"""The historical roll evidence reader (CRD Issue 15d, #231).

Rows are written as production writes them: the ledger event through its own
model, the delivered audit row through ``sequence.audit_rows``. Foreign keys
are not enforced (plain SQLite engine): the reader reads evidence rows only.
"""

from __future__ import annotations

import importlib
import json
import pkgutil
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

import afterworlds.persistence.orm as orm_pkg
from afterworlds.models.enums import (
    DiceSelectionRule,
    ModifierVisibility,
    ResolvedStepKind,
    RollPurpose,
    RollSubmissionSource,
)
from afterworlds.models.rpg import (
    ActionResolutionEvent,
    ContestLinkage,
    DiceResult,
    MechanicalDecisionEventPayload,
    NaturalOutcome,
    RollEventPayload,
    RollInstructionSnapshot,
    RollModifierComponent,
    RollTerm,
    SubjectRef,
)
from afterworlds.persistence.orm.base import Base
from afterworlds.persistence.orm.rpg import (
    ActionResolutionEventORM,
    ActionResolutionSequenceORM,
    RpgRollAuditORM,
)
from afterworlds.pipeline.rpg import dice
from afterworlds.pipeline.rpg.roll_evidence import (
    EvidenceBasis,
    RollEvidenceState,
    read_turn_roll_evidence,
)
from afterworlds.pipeline.rpg.sequence import _roll_payload, audit_rows
from afterworlds.pipeline.rpg.steps import AcceptedRoll

for _m in pkgutil.iter_modules(orm_pkg.__path__):
    importlib.import_module(f"{orm_pkg.__name__}.{_m.name}")

_NOW = datetime(2026, 12, 8, tzinfo=UTC)
_HIDDEN_LABEL = "Cursed ground (secret)"


@pytest.fixture()
def session() -> Iterator[Session]:
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s
    engine.dispose()


class _Story:
    def __init__(self) -> None:
        self.story_id = uuid4()
        self.session_id = uuid4()
        self.character_id = uuid4()
        self.turn_id = uuid4()


def _mod(value: int, *, hidden: bool = False) -> RollModifierComponent:
    return RollModifierComponent(
        modifier_id=uuid4(),
        label=_HIDDEN_LABEL if hidden else "Dexterity",
        value=value,
        visibility=(
            ModifierVisibility.HIDDEN if hidden else ModifierVisibility.PLAYER_VISIBLE
        ),
        source_kind="test",
    )


def _write(
    s: Session,
    story: _Story,
    *,
    kind: ResolvedStepKind = ResolvedStepKind.AI_ROLL,
    values: tuple[int, ...] | None = (12,),
    aggregate: int | None = None,
    count: int = 1,
    rule: DiceSelectionRule = DiceSelectionRule.SUM_ALL,
    keep: int | None = None,
    mods: tuple[RollModifierComponent, ...] = (),
    dc: int | None = 15,
    purpose: RollPurpose = RollPurpose.SKILL_CHECK,
    naturals: tuple[NaturalOutcome, ...] = (),
    total_delta: int = 0,
    outcome: str | None = None,
    contest: ContestLinkage | None = None,
    status: str = "completed",
    delivered_through: int | None = None,
    event_story: UUID | None = None,
    audit_edit: dict[str, Any] | None = None,
    write_event: bool = True,
    corrupt_payload: bool = False,
) -> None:
    """One delivered roll: a sequence row, its ledger event and the audit row
    production derives from that event."""
    sequence_id, step_id = uuid4(), uuid4()
    term = RollTerm(
        term_id=uuid4(),
        count=count,
        sides=20,
        selection_rule=rule,
        keep_count=keep,
    )
    snapshot = RollInstructionSnapshot(
        instruction_id=uuid4(),
        instruction_revision=1,
        purpose=purpose,
        terms=(term,),
        modifier_components=mods,
        display_expression=f"{count}d20",
        display_label="Stealth",
        dc=dc,
        source_rule_refs=(),
        sequence_id=sequence_id,
        step_id=step_id,
        roller=SubjectRef(kind="character", subject_id=story.character_id),
        operation_index=0,
        die_index=0,
        natural_outcomes=naturals,
        contest=contest,
    )
    # The payload is production's own (``sequence._roll_payload``), so the
    # reader is checked against the arithmetic delivery actually records.
    player = kind is ResolvedStepKind.PLAYER_ROLL
    if aggregate is not None:
        accepted = AcceptedRoll(
            snapshot,
            DiceResult(expression=f"{count}d20", raw_rolls=(), chosen=aggregate),
            kind,
            pending_roll_request_id=uuid4(),
            reported_aggregate=aggregate,
            source=RollSubmissionSource.PHYSICAL_SELF_REPORT.value,
        )
    else:
        assert values is not None
        chosen = dice.derive(snapshot, {term.term_id: values})[
            0
        ].contribution_applied_subtotal
        result = DiceResult(expression=f"{count}d20", raw_rolls=values, chosen=chosen)
        accepted = (
            AcceptedRoll(
                snapshot,
                result,
                kind,
                pending_roll_request_id=uuid4(),
                raw_values={str(term.term_id): list(values)},
                source=RollSubmissionSource.INLINE_UI.value,
            )
            if player
            else AcceptedRoll(snapshot, result, kind)
        )
    payload = _roll_payload(accepted, gm_cheating=False)
    tamper: dict[str, Any] = {}
    if total_delta:
        tamper["total"] = payload.total + total_delta
    if outcome is not None:
        tamper["outcome"] = outcome
    payload = payload.model_copy(update=tamper)
    event = ActionResolutionEvent(
        event_id=uuid4(),
        sequence_id=sequence_id,
        step_id=step_id,
        story_id=story.story_id,
        session_id=story.session_id,
        character_id=story.character_id,
        event_order=1,
        kind=kind,
        mechanical_provenance="{}",
        provisional_effects_json="[]",
        created_at=_NOW,
        payload=payload,
    )
    s.add(
        ActionResolutionSequenceORM(
            sequence_id=str(sequence_id),
            story_id=str(story.story_id),
            session_id=str(story.session_id),
            node_id=str(uuid4()),
            character_id=str(story.character_id),
            originating_turn_id=str(story.turn_id),
            status=status,
            current_interaction_kind="none",
            plan_json="{}",
            reads_json="{}",
            records_json="[]",
            unattached_json="[]",
            resolved_steps_json="[]",
            projected_state_json="{}",
            provisional_effects_json="[]",
            revision=1,
            delivered_through=delivered_through,
            created_at=_NOW.isoformat(),
            updated_at=_NOW.isoformat(),
        )
    )
    if write_event:
        s.add(
            ActionResolutionEventORM(
                event_id=str(event.event_id),
                sequence_id=str(sequence_id),
                step_id=str(step_id),
                story_id=str(event_story or story.story_id),
                session_id=str(story.session_id),
                character_id=str(story.character_id),
                event_order=1,
                kind=kind.value,
                mechanical_provenance="{}",
                provisional_effects_json="[]",
                created_at=_NOW.isoformat(),
                payload_json=(
                    "{not json" if corrupt_payload else payload.model_dump_json()
                ),
            )
        )
    (row,) = audit_rows((event,), story.turn_id)
    for column, value in (audit_edit or {}).items():
        setattr(row, column, value)
    s.add(row)
    s.flush()


def _read(s: Session, story: _Story) -> Any:
    return read_turn_roll_evidence(s, story_id=story.story_id, turn_id=story.turn_id)


# --- shown and player rolls -------------------------------------------------


def test_shown_roll_reconciles_publicly_with_outcome_and_target_only(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, values=(12,), mods=(_mod(4),), dc=15)

    (evidence,) = _read(session, story)

    assert evidence.roller == "shown"
    assert evidence.public_index == 1
    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.basis is EvidenceBasis.TOTAL_AGAINST_TARGET
    assert evidence.facts is not None
    assert evidence.facts.outcome == "success"
    assert evidence.facts.dc == 15
    # A shown roll's dice and total are not part of the allowlist.
    assert evidence.facts.player_dice is None
    assert evidence.facts.total is None


def test_player_roll_reconciles_from_own_dice_and_visible_modifiers(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=(9, 14),
        count=2,
        rule=DiceSelectionRule.KEEP_HIGHEST,
        keep=1,
        mods=(_mod(2),),
        dc=17,
    )

    (evidence,) = _read(session, story)

    assert evidence.roller == "player"
    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.facts is not None
    assert evidence.facts.player_dice == (9, 14)
    assert evidence.facts.total == 16
    assert evidence.facts.outcome == "failure"


def test_natural_face_is_the_public_basis_and_an_attack_target_is_withheld(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=(1,),
        mods=(_mod(30),),
        dc=12,
        purpose=RollPurpose.ATTACK,
        naturals=(NaturalOutcome(face=1, outcome="critical_failure"),),
    )

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.basis is EvidenceBasis.NATURAL_FACE
    assert evidence.facts is not None
    assert evidence.facts.outcome == "critical_failure"
    assert evidence.facts.dc is None


def test_aggregate_self_report_proves_total_and_outcome_not_dice(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=None,
        aggregate=18,
        mods=(_mod(3),),
        dc=18,
    )

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.facts is not None
    assert evidence.facts.player_dice is None
    assert evidence.facts.total == 18
    assert evidence.facts.outcome == "success"


# --- concealed context ------------------------------------------------------


def test_hidden_modifier_under_a_public_result_is_intended_and_leaks_nothing(
    session: Session,
) -> None:
    story = _Story()
    hidden = _mod(-5, hidden=True)
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=(16,),
        mods=(_mod(2), hidden),
        dc=15,
    )

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.INTENDED_HIDDEN
    assert evidence.basis is EvidenceBasis.CONCEALED_CONTEXT
    assert evidence.facts is not None
    assert evidence.facts.outcome == "failure"
    assert evidence.facts.player_dice == (16,)
    # The total the player saw (16 + 2), never the delivered one or the
    # target: either would let the hidden value be subtracted.
    assert evidence.facts.total == 18
    assert evidence.facts.dc is None
    dumped = evidence.model_dump_json()
    assert _HIDDEN_LABEL not in dumped
    assert str(hidden.modifier_id) not in dumped
    # Neither the hidden value nor the total it makes (16 + 2 - 5).
    assert evidence.facts.model_dump() == {
        "outcome": "failure",
        "player_dice": (16,),
        "total": 18,
        "dc": None,
        "added": 0,
    }


def test_hidden_roll_never_selects_evidence_or_shifts_the_public_index(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.HIDDEN_ROLL, values=(20,))
    _write(session, story, values=(3,), dc=10)

    (evidence,) = _read(session, story)

    assert evidence.public_index == 1
    assert evidence.roller == "shown"
    assert evidence.facts is not None
    assert evidence.facts.outcome == "failure"


def test_turn_with_only_hidden_rolls_reads_as_no_public_roll(session: Session) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.HIDDEN_ROLL, values=(20,))

    assert _read(session, story) == ()


# --- confirmed inconsistencies ---------------------------------------------


def test_recorded_total_that_its_dice_cannot_make_is_an_inconsistency(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=(10,),
        mods=(_mod(1),),
        total_delta=4,
    )

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.ARITHMETIC
    assert evidence.facts is not None
    assert evidence.facts.total is None
    assert evidence.facts.player_dice == (10,)


def test_impossible_die_face_is_an_inconsistency(session: Session) -> None:
    story = _Story()
    _write(session, story, values=(21,), dc=None)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.ARITHMETIC


def test_outcome_the_bound_rule_does_not_give_is_an_inconsistency(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, values=(19,), dc=10, outcome="failure")

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.OUTCOME


def test_audit_row_disagreeing_with_its_ledger_event_withholds_facts(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, values=(5,), audit_edit={"total": 25, "outcome": "success"})

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.LEDGER_MISMATCH
    assert evidence.facts is None


def test_hidden_event_under_a_row_claiming_shown_is_never_disclosed(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.HIDDEN_ROLL,
        values=(7,),
        audit_edit={"visibility": "shown", "source": "ai"},
    )

    (evidence,) = _read(session, story)

    assert evidence.basis is EvidenceBasis.LEDGER_MISMATCH
    assert evidence.facts is None


def test_aggregate_report_outside_its_dice_range_is_an_inconsistency(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=None,
        aggregate=40,
        mods=(_mod(3),),
        dc=18,
    )

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.ARITHMETIC


# --- unverified: missing, corrupt, provisional, unprovable ------------------


def test_two_ledger_events_for_one_delivered_roll_are_ambiguous(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, values=(19,), dc=10)
    event = session.execute(sa.select(ActionResolutionEventORM)).scalar_one()
    session.add(
        ActionResolutionEventORM(
            **{
                c.name: getattr(event, c.key)
                for c in ActionResolutionEventORM.__table__.columns
                if c.name not in ("event_id", "event_order")
            },
            event_id=str(uuid4()),
            event_order=2,
        )
    )
    session.flush()

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.AMBIGUOUS_RECORD
    assert evidence.facts is None


@pytest.mark.parametrize(
    ("kwargs", "basis"),
    [
        ({"write_event": False}, EvidenceBasis.MISSING_RECORD),
        ({"corrupt_payload": True}, EvidenceBasis.CORRUPT_RECORD),
        ({"status": "active"}, EvidenceBasis.PROVISIONAL_RECORD),
        (
            {"status": "active", "delivered_through": 0},
            EvidenceBasis.PROVISIONAL_RECORD,
        ),
    ],
)
def test_missing_corrupt_and_provisional_records_prove_nothing(
    session: Session, kwargs: dict[str, Any], basis: EvidenceBasis
) -> None:
    story = _Story()
    _write(session, story, values=(19,), dc=10, **kwargs)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is basis
    assert evidence.facts is None


def test_checkpoint_delivered_event_of_an_active_sequence_is_proved(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, values=(19,), dc=10, status="active", delivered_through=1)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.PUBLIC


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("raw_input_json", '[{"term_id": "x"}]'),
        ("derived_selections_json", '[{"term_id": "x"}]'),
    ],
)
def test_corrupt_dice_record_is_unverified_not_inconsistent(
    session: Session, field: str, value: str
) -> None:
    story = _Story()
    _write(session, story, values=(19,), dc=10)
    event = session.execute(sa.select(ActionResolutionEventORM)).scalar_one()
    payload = json.loads(event.payload_json)
    payload[field] = value
    event.payload_json = json.dumps(payload)
    session.flush()

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.CORRUPT_RECORD


def _sequence_less_row(session: Session, story: _Story) -> None:
    session.add(
        RpgRollAuditORM(
            turn_id=str(story.turn_id),
            story_id=str(story.story_id),
            session_id=str(story.session_id),
            character_id=str(story.character_id),
            check_label="Longsword attack",
            visibility="shown",
            expression="1d20",
            raw_rolls_json="[20]",
            modifiers_json='{"operation": "weapon_attack"}',
            total=25,
            dc=14,
            outcome="critical_success",
            source="ai",
            gm_cheating_at_roll=False,
            sheet_effects_json="[]",
            created_at=_NOW.isoformat(),
        )
    )
    session.flush()


def test_sequence_less_row_is_unverified(session: Session) -> None:
    story = _Story()
    _sequence_less_row(session, story)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.UNPROVABLE_SHAPE
    assert evidence.facts is None


def test_an_in_pass_gamemaster_reaction_reads_exactly_like_a_plain_roll(
    session: Session,
) -> None:
    """The GameMaster's take answered in the pass, with no sequence: its
    record row's provenance names the holder, entry and amount, yet the
    reader proves nothing and leaks nothing, the same as a roll with no
    Reaction (turn51 finding 6)."""
    story, plain = _Story(), _Story()
    _sequence_less_row(session, plain)
    _sequence_less_row(session, story)
    row = session.execute(
        sa.select(RpgRollAuditORM).where(
            RpgRollAuditORM.story_id == str(story.story_id)
        )
    ).scalar_one()
    row.modifiers_json = json.dumps(
        {
            "reactions": [
                {
                    "holder": {"kind": "creature", "id": str(uuid4())},
                    "entry": "Parry",
                    "source": "monsters.knight/Parry",
                    "die": 0,
                    "added": 2,
                    "response": "ac_bonus",
                    "chooser": "gamemaster",
                }
            ]
        }
    )
    row.outcome = "failure"
    session.flush()

    (evidence,) = _read(session, story)
    (baseline,) = _read(session, plain)

    assert evidence.model_dump(exclude={"turn_id"}) == baseline.model_dump(
        exclude={"turn_id"}
    )
    assert evidence.facts is None
    assert "Parry" not in evidence.model_dump_json()


def test_unperceived_contest_reads_exactly_like_a_sequence_less_roll(
    session: Session,
) -> None:
    story, plain = _Story(), _Story()
    plain.turn_id = story.turn_id
    _sequence_less_row(session, plain)
    linkage = ContestLinkage(
        contest_id=uuid4(),
        participant=SubjectRef(kind="character", subject_id=story.character_id),
        counterpart=SubjectRef(kind="creature", subject_id=uuid4()),
        counterpart_perceived=False,
        certificate={},
    )
    _write(session, story, values=(12,), dc=None, contest=linkage)

    (contest,) = _read(session, story)
    (sequence_less,) = _read(session, plain)

    # Nothing distinguishes the contest: not its linkage, not its counterpart.
    assert contest == sequence_less
    assert contest.basis is EvidenceBasis.UNPROVABLE_SHAPE


def _persist_ledger(
    s: Session,
    story: _Story,
    answer: str,
    *,
    tamper: dict[str, Any] | None = None,
    drop_order: int | None = None,
) -> None:
    """A real post-roll contest ledger (``test_rerolls._contest_ledger``)
    delivered as production delivers it: every event and the audit rows
    ``audit_rows`` projects from the whole sequence. *tamper* edits the row
    carrying the resolution; *drop_order* removes that event from the ledger."""
    from tests.pipeline.rpg.test_rerolls import _contest_ledger

    events = tuple(
        e.model_copy(
            update={
                "story_id": story.story_id,
                "session_id": story.session_id,
                "character_id": story.character_id,
            }
        )
        for e in _contest_ledger(answer)
    )
    sequence_id = events[0].sequence_id
    s.add(
        ActionResolutionSequenceORM(
            sequence_id=str(sequence_id),
            story_id=str(story.story_id),
            session_id=str(story.session_id),
            node_id=str(uuid4()),
            character_id=str(story.character_id),
            originating_turn_id=str(story.turn_id),
            status="completed",
            current_interaction_kind="none",
            plan_json="{}",
            reads_json="{}",
            records_json="[]",
            unattached_json="[]",
            resolved_steps_json="[]",
            projected_state_json="{}",
            provisional_effects_json="[]",
            revision=1,
            created_at=_NOW.isoformat(),
            updated_at=_NOW.isoformat(),
        )
    )
    for e in events:
        if e.event_order == drop_order:
            continue
        s.add(
            ActionResolutionEventORM(
                event_id=str(e.event_id),
                sequence_id=str(sequence_id),
                step_id=str(e.step_id),
                story_id=str(story.story_id),
                session_id=str(story.session_id),
                character_id=str(story.character_id),
                event_order=e.event_order,
                kind=e.kind.value,
                mechanical_provenance="{}",
                provisional_effects_json="[]",
                created_at=e.created_at.isoformat(),
                payload_json=e.payload.model_dump_json(),
            )
        )
    for row in audit_rows(events, story.turn_id):
        if row.contest_resolution_json is not None:
            for column, value in (tamper or {}).items():
                setattr(row, column, value)
        s.add(row)
    s.flush()


def _completed_die_order(answer: str) -> int:
    """The order of the die the carried resolution names as completing it."""
    from tests.pipeline.rpg.test_rerolls import _contest_ledger

    events = _contest_ledger(answer)
    (resolution,) = (
        r for e in events if (r := getattr(e.payload, "contest_resolution", None))
    )
    (order,) = (
        e.event_order
        for e in events
        if e.kind is not ResolvedStepKind.MECHANICAL_DECISION
        and e.step_id == resolution.participants[1].step_id
        and e.payload.instruction_snapshot.reroll is None
    )
    return order


@pytest.mark.parametrize("answer", ["keep", "luck:0"])
def test_real_kept_or_rerolled_contest_is_unprovable_not_a_mismatch(
    session: Session, answer: str
) -> None:
    # The resolution rides on the keep decision or the finishing reroll, so
    # the row only matches a projection of its whole delivered sequence.
    story = _Story()
    _persist_ledger(session, story, answer)

    evidence = _read(session, story)

    assert evidence
    assert {(e.state, e.basis, e.facts) for e in evidence} == {
        (RollEvidenceState.UNVERIFIED, EvidenceBasis.UNPROVABLE_SHAPE, None)
    }


@pytest.mark.parametrize("answer", ["keep", "luck:0"])
def test_real_contest_row_disagreeing_with_its_resolution_is_a_mismatch(
    session: Session, answer: str
) -> None:
    story = _Story()
    _persist_ledger(session, story, answer, tamper={"contest_resolution_json": None})

    states = {(e.state, e.basis, e.facts) for e in _read(session, story)}

    assert (
        RollEvidenceState.CONFIRMED_INCONSISTENCY,
        EvidenceBasis.LEDGER_MISMATCH,
        None,
    ) in states


@pytest.mark.parametrize("answer", ["keep", "luck:0"])
def test_real_contest_with_its_resolution_carrier_lost_is_corrupt(
    session: Session, answer: str
) -> None:
    # Drop the die the resolution names: its carrier is orphaned, which the
    # ledger's own integrity check refuses; the reader says corrupt, not
    # mismatch, and never raises.
    story = _Story()
    _persist_ledger(session, story, answer, drop_order=_completed_die_order(answer))

    bases = {e.basis for e in _read(session, story)}

    assert EvidenceBasis.CORRUPT_RECORD in bases
    assert EvidenceBasis.LEDGER_MISMATCH not in bases


# --- story scope ------------------------------------------------------------


def test_another_storys_turn_reads_as_no_public_roll(session: Session) -> None:
    story, other = _Story(), _Story()
    _write(session, story, values=(12,))

    assert (
        read_turn_roll_evidence(session, story_id=other.story_id, turn_id=story.turn_id)
        == ()
    )


def test_ledger_event_of_another_story_is_never_read(session: Session) -> None:
    story = _Story()
    _write(session, story, values=(12,), event_story=uuid4())

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.MISSING_RECORD


# --- post-roll Reactions (#231 M1) -------------------------------------------


def _sequence_id(s: Session, story: _Story) -> UUID:
    return UUID(
        s.execute(
            sa.select(ActionResolutionSequenceORM.sequence_id).where(
                ActionResolutionSequenceORM.story_id == str(story.story_id)
            )
        ).scalar_one()
    )


def _decide(
    s: Session,
    story: _Story,
    accepted: str = "take",
    *,
    chooser: str = "gamemaster",
    kind: str = "roll_bonus",
    amount: int = 2,
    total: int = 16,
    outcome: str = "success",
    raw: tuple[int, ...] = (12,),
    die: int = 0,
    options: tuple[str, ...] = ("take", "decline"),
    order: int = 2,
    carry: bool = True,
    earlier: tuple[tuple[str, str], ...] = (),
) -> None:
    """A Reaction's answer to the story's one roll as production writes it:
    the decision ``steps.build_decision`` freezes with ``reaction_choices``'
    own ids, on the event completing the operation, carrying its record as
    ``SequenceDice.claim_reactions`` claims it (``sequence._write_steps``).
    ``"take"`` stands for the take's id; *total*/*outcome* are the record's.
    *earlier*: other holders' ``(chooser, accepted)`` answers to the same die,
    asked first (``SequenceDice._reactions`` plan order), each its own
    decision event; the record carries every take."""
    from afterworlds.models.enums import RollVisibility
    from afterworlds.models.rpg import ResolvedAdjudicationRecord
    from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest
    from afterworlds.pipeline.rpg.reaction_choices import (
        Responder,
        Response,
        Taken,
        option_id,
    )
    from afterworlds.pipeline.rpg.steps import SequenceDice, build_decision

    sequence_id, mine = _sequence_id(s, story), ("character", str(story.character_id))
    dice_source = SequenceDice(
        backend=None,  # type: ignore[arg-type]
        sequence_id=sequence_id,
        actor=mine,
        player_rolls=True,
    )
    asked = []
    for index, (who, answer) in enumerate((*earlier, (chooser, accepted))):
        gamemaster = who == "gamemaster"
        responder = Responder(
            holder=("creature", str(uuid4())),
            name="Sphinx of Wonder",
            response=Response(
                "monsters.sphinxes.sphinx_of_wonder",
                "Burst of Ingenuity",
                amount,
                kind=kind,  # type: ignore[arg-type]
            ),
            rollers=frozenset(),
            chooser=None if gamemaster else mine,
            left=None,
            spend=(),
        )

        def named(o: str, responder: Any = responder) -> str:
            return option_id(responder) if o == "take" else o

        decision = build_decision(
            DecisionRequest(
                decider=("gamemaster", "") if gamemaster else mine,
                prompt="Stealth: the d20 shows 12.",
                options=tuple(DecisionOption(named(o), o, ()) for o in options),
                source_refs=(responder.response.source_ref,),
            ),
            sequence_id=sequence_id,
            operation=0,
            index=index,
            gamemaster=gamemaster,
        )
        asked.append((decision, named(answer)))
        if answer == "take":
            dice_source.taken.setdefault(0, []).append(Taken(responder, die, amount))
    record = dice_source.claim_reactions(
        ResolvedAdjudicationRecord(
            check_label="Stealth",
            visibility=RollVisibility.PLAYER,
            expression="1d20",
            raw_rolls=raw,
            modifiers_json="{}",
            total=total,
            dc=15,
            outcome=outcome,  # type: ignore[arg-type]
            sheet_effects=(),
            source="player",
            gm_cheating_at_roll=False,
        ),
        0,
    )
    for index, (decision, option) in enumerate(asked):
        last = index == len(asked) - 1
        carried = {
            "records": [
                {"operation_index": 0, "record": record.model_dump(mode="json")}
            ],
            "operation_index": 0,
            "decision_index": index,
        }
        payload = MechanicalDecisionEventPayload(
            decision_snapshot=decision, accepted_decision_option_id=option
        )
        s.add(
            ActionResolutionEventORM(
                event_id=str(uuid4()),
                sequence_id=str(sequence_id),
                step_id=str(decision.step_id),
                story_id=str(story.story_id),
                session_id=str(story.session_id),
                character_id=str(story.character_id),
                event_order=order + index,
                kind=ResolvedStepKind.MECHANICAL_DECISION.value,
                # The record rides on the step completing the operation.
                mechanical_provenance=json.dumps(carried if carry and last else {}),
                provisional_effects_json="[]",
                created_at=_NOW.isoformat(),
                payload_json=payload.model_dump_json(),
            )
        )
    s.flush()
    _reproject(s, sequence_id, story)


def _reproject(s: Session, sequence_id: UUID, story: _Story) -> None:
    """The audit rows as delivery writes them: projected from the whole
    sequence (``audit_rows``), so a roll's row reads the takes on its die:
    every column the reader compares, not a chosen few (a take restates
    the total, outcome, modifiers and DC)."""
    from afterworlds.pipeline.rpg.roll_evidence import _PROJECTED
    from afterworlds.pipeline.rpg.sequence import _event_from

    events = tuple(
        _event_from(e)
        for e in s.execute(
            sa.select(ActionResolutionEventORM)
            .where(ActionResolutionEventORM.sequence_id == str(sequence_id))
            .order_by(ActionResolutionEventORM.event_order)
        ).scalars()
    )
    projected = {r.step_id: r for r in audit_rows(events, story.turn_id)}
    for row in s.execute(
        sa.select(RpgRollAuditORM).where(
            RpgRollAuditORM.sequence_id == str(sequence_id)
        )
    ).scalars():
        for column in _PROJECTED:
            setattr(row, column, getattr(projected[row.step_id], column))
    s.flush()


def _delivered(s: Session) -> tuple[int, str]:
    """The one delivered row's final total and outcome (the ledger's own)."""
    row = s.execute(sa.select(RpgRollAuditORM)).scalar_one()
    return row.total, row.outcome


def test_the_sojourners_own_reaction_explains_the_final_result(
    session: Session,
) -> None:
    """12 + 2 = 14 fails DC 15 on the die; their familiar's +2 they chose
    makes 16, a success: the die's own "failure" is never the answer."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, chooser="sojourner")

    (evidence,) = _read(session, story)

    assert _delivered(session) == (16, "success")

    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.basis is EvidenceBasis.TOTAL_AGAINST_TARGET
    assert evidence.facts is not None
    assert evidence.facts.model_dump() == {
        "outcome": "success",
        "player_dice": (12,),
        "total": 16,
        "dc": 15,
        "added": 2,
    }


@pytest.mark.parametrize(
    ("kind", "purpose", "seen"),
    [
        (ResolvedStepKind.PLAYER_ROLL, RollPurpose.SKILL_CHECK, 14),
        (ResolvedStepKind.AI_ROLL, RollPurpose.SAVING_THROW, None),
    ],
)
def test_a_gamemasters_reaction_is_intended_and_never_explained(
    session: Session, kind: ResolvedStepKind, purpose: RollPurpose, seen: int | None
) -> None:
    """The GameMaster's sphinx (perhaps unperceived) made 14 a success: the
    delivered outcome, with only what the Sojourner saw; no target, holder
    or amount."""
    story = _Story()
    _write(session, story, kind=kind, mods=(_mod(2),), purpose=purpose)
    _decide(session, story)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.INTENDED_HIDDEN
    assert evidence.basis is EvidenceBasis.CONCEALED_CONTEXT
    assert evidence.facts is not None
    assert (evidence.facts.outcome, evidence.facts.total) == ("success", seen)
    assert evidence.facts.outcome == _delivered(session)[1]
    assert (evidence.facts.dc, evidence.facts.added) == (None, 0)


def test_a_parry_that_turned_a_hit_into_a_miss_is_intended_never_a_hit(
    session: Session,
) -> None:
    """12 + 2 = 14 hits AC 13 on the die; Parry's +2 AC (15) made it miss.
    The raised AC never leaves the reader."""
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        mods=(_mod(2),),
        dc=13,
        purpose=RollPurpose.ATTACK,
    )
    _decide(session, story, kind="ac_bonus", total=14, outcome="failure")

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.INTENDED_HIDDEN
    assert evidence.facts is not None
    assert (evidence.facts.outcome, evidence.facts.total) == ("failure", 14)
    assert evidence.facts.dc is None
    # The ledger's row states the raised AC (15); the reader never emits it.
    row = session.execute(sa.select(RpgRollAuditORM)).scalar_one()
    assert (row.dc, row.outcome) == (15, "failure")
    assert 15 not in evidence.facts.model_dump().values()


@pytest.mark.parametrize(
    "change",
    [
        {"carry": False},  # no record carried
        {"total": 15},  # the record is not what the die and the take make
        {"outcome": "failure"},
        {"die": 1},  # the take answered another die of the operation
        {"raw": (13,)},  # the record's faces are another die's
        {"kind": "ac_bonus"},  # an AC bonus on a check
        {"amount": 0, "total": 14, "outcome": "failure"},  # no amount
    ],
)
def test_a_take_its_record_does_not_prove_proves_nothing(
    session: Session, change: dict[str, Any]
) -> None:
    """Never the die's outcome as final, never an invented one, and never an
    Afterworlds error: valid play is never billed as one."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, chooser="sojourner", **change)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.UNPROVABLE_SHAPE
    assert evidence.facts is None


def test_a_delivered_take_the_decision_lookup_misses_still_withholds_the_die(
    session: Session,
) -> None:
    """The record took a Reaction on this die, so its delivered row reads
    16/success, but the decision is not the shape the lookup knows (no
    decline beside it): the die's 14/failure is never given as final."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, chooser="sojourner", options=("take", "keep"))

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.UNPROVABLE_SHAPE
    assert evidence.facts is None


def test_a_take_on_a_self_reported_aggregate_proves_nothing(
    session: Session,
) -> None:
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        values=None,
        aggregate=14,
    )
    _decide(session, story, chooser="sojourner", raw=())

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.facts is None


@pytest.mark.parametrize(
    ("accepted", "options"),
    [
        ("decline", ("take", "decline")),
        ("inapplicable", ("take", "decline", "inapplicable")),
        ("heroic_warrior", ("heroic_warrior", "decline")),  # not a Reaction
    ],
)
def test_a_declined_reaction_or_another_question_leaves_the_die_final(
    session: Session, accepted: str, options: tuple[str, ...]
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, accepted, options=options, total=14, outcome="failure")

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.facts is not None
    assert (evidence.facts.outcome, evidence.facts.total) == ("failure", 14)
    assert evidence.facts.added == 0


def test_a_take_after_a_later_roll_answers_that_roll_not_this_one(
    session: Session,
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    # Another die of the same sequence stands between this one and the take.
    first = session.execute(sa.select(ActionResolutionEventORM)).scalar_one()
    rolled = RollEventPayload.model_validate_json(first.payload_json)
    step_id = uuid4()
    later = rolled.model_copy(
        update={
            "instruction_snapshot": rolled.instruction_snapshot.model_copy(
                update={"instruction_id": uuid4(), "step_id": step_id, "die_index": 1}
            )
        }
    )
    session.add(
        ActionResolutionEventORM(
            event_id=str(uuid4()),
            sequence_id=first.sequence_id,
            step_id=str(step_id),
            story_id=first.story_id,
            session_id=first.session_id,
            character_id=first.character_id,
            event_order=2,
            kind=first.kind,
            mechanical_provenance="{}",
            provisional_effects_json="[]",
            created_at=first.created_at,
            payload_json=later.model_dump_json(),
        )
    )
    _decide(session, story, chooser="sojourner", die=1, order=3)

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.PUBLIC
    assert evidence.facts is not None
    assert evidence.facts.outcome == "failure"


def test_a_tampered_die_a_reaction_answered_is_still_an_inconsistency(
    session: Session,
) -> None:
    """The take never excuses the die's own arithmetic."""
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        mods=(_mod(2),),
        total_delta=2,
    )
    _decide(session, story, chooser="sojourner")

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.ARITHMETIC


@pytest.mark.parametrize(
    ("purpose", "kind", "edit"),
    [
        # Edited back to the die's own result.
        (RollPurpose.SKILL_CHECK, "roll_bonus", {"total": 14, "outcome": "failure"}),
        # The take's stated modifier dropped (the row's total is unexplained).
        (RollPurpose.SKILL_CHECK, "roll_bonus", {"modifiers_json": "[]"}),
        # Parry's raised AC put back to the base AC.
        (RollPurpose.ATTACK, "ac_bonus", {"dc": 13}),
    ],
)
def test_an_audit_row_edited_after_a_take_is_a_mismatch(
    session: Session, purpose: RollPurpose, kind: str, edit: dict[str, Any]
) -> None:
    """The row no longer what its delivered sequence projects: no fact of
    either side is given."""
    story = _Story()
    dc = 13 if purpose is RollPurpose.ATTACK else 15
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        mods=(_mod(2),),
        dc=dc,
        purpose=purpose,
    )
    if kind == "ac_bonus":
        _decide(session, story, kind=kind, total=14, outcome="failure")
    else:
        _decide(session, story, chooser="sojourner")
    row = session.execute(sa.select(RpgRollAuditORM)).scalar_one()
    for column, value in edit.items():
        setattr(row, column, value)
    session.flush()

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.CONFIRMED_INCONSISTENCY
    assert evidence.basis is EvidenceBasis.LEDGER_MISMATCH
    assert evidence.facts is None


# --- several responders on one die (C27, #231 M1) ---------------------------
#
# Two Sphinxes of Wonder (or one beside the Sojourner's familiar) may each
# answer the same check with Burst of Ingenuity: each adds 2 (no same-name
# rule for creature features; SRD 5.2.1 ``spells.md``:252 is spells only).
# The die shows 12 + 2 = 14 against DC 15.


def test_two_gamemaster_takes_on_one_die_are_intended_and_never_counted(
    session: Session,
) -> None:
    """+4 from two GameMaster holders made 14 an 18: only the delivered
    outcome and what the Sojourner saw; neither amount, nor how many."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, total=18, earlier=(("gamemaster", "take"),))

    (evidence,) = _read(session, story)

    assert _delivered(session) == (18, "success")
    assert evidence.state is RollEvidenceState.INTENDED_HIDDEN
    assert evidence.basis is EvidenceBasis.CONCEALED_CONTEXT
    assert evidence.facts is not None
    assert evidence.facts.model_dump() == {
        "outcome": "success",
        "player_dice": (12,),
        "total": 14,
        "dc": None,
        "added": 0,
    }


def test_the_sojourners_take_beside_a_gamemasters_shows_only_their_own(
    session: Session,
) -> None:
    """The GameMaster's sphinx then the familiar (plan order): 14 + 2 + 2.
    The Sojourner saw 16 (their dice, visible modifier and their own +2);
    the GameMaster's +2 and the final 18 never leave the reader."""
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(
        session,
        story,
        chooser="sojourner",
        total=18,
        earlier=(("gamemaster", "take"),),
    )

    (evidence,) = _read(session, story)

    assert _delivered(session) == (18, "success")
    assert evidence.state is RollEvidenceState.INTENDED_HIDDEN
    assert evidence.facts is not None
    assert evidence.facts.model_dump() == {
        "outcome": "success",
        "player_dice": (12,),
        "total": 16,
        "dc": None,
        "added": 2,
    }


@pytest.mark.parametrize(
    ("earlier", "chooser", "state", "seen", "added"),
    [
        # The GameMaster declined; only the Sojourner's own take stands.
        ((("gamemaster", "decline"),), "sojourner", RollEvidenceState.PUBLIC, 16, 2),
        # The familiar declined; the GameMaster's take stays concealed.
        (
            (("sojourner", "decline"),),
            "gamemaster",
            RollEvidenceState.INTENDED_HIDDEN,
            14,
            0,
        ),
    ],
)
def test_a_decline_beside_a_take_counts_only_the_take(
    session: Session,
    earlier: tuple[tuple[str, str], ...],
    chooser: str,
    state: RollEvidenceState,
    seen: int,
    added: int,
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(session, story, chooser=chooser, earlier=earlier)

    (evidence,) = _read(session, story)

    assert _delivered(session) == (16, "success")
    assert evidence.state is state
    assert evidence.facts is not None
    assert (evidence.facts.outcome, evidence.facts.total) == ("success", seen)
    assert evidence.facts.added == added


@pytest.mark.parametrize("chooser", ["gamemaster", "sojourner"])
def test_a_take_on_initiative_proves_nothing_from_the_encounter_record(
    session: Session, chooser: str
) -> None:
    """Initiative is a Dexterity check Burst may answer; its start/join
    record states every combatant's dice with no per-die total (``total=0``,
    ``undetermined``, ``adapter._resolve_encounter``), so neither the raw die
    nor an invented final total is reported."""
    story = _Story()
    _write(
        session,
        story,
        kind=ResolvedStepKind.PLAYER_ROLL,
        mods=(_mod(2),),
        dc=None,
        purpose=RollPurpose.ABILITY_CHECK,
    )
    _decide(session, story, chooser=chooser, total=0, outcome="undetermined")

    (evidence,) = _read(session, story)

    assert _delivered(session)[0] == 16  # the row states the take
    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.facts is None


@pytest.mark.parametrize(
    "change",
    [
        # Two takes, but the record states only one's amount.
        {"total": 16},
        # A several-roller operation's record (a save effect, Initiative)
        # states every roller's dice, not this die's alone: unproved.
        {"raw": (12, 7)},
    ],
)
def test_several_takes_the_record_does_not_prove_prove_nothing(
    session: Session, change: dict[str, Any]
) -> None:
    story = _Story()
    _write(session, story, kind=ResolvedStepKind.PLAYER_ROLL, mods=(_mod(2),))
    _decide(
        session,
        story,
        chooser="sojourner",
        earlier=(("gamemaster", "take"),),
        **{"total": 18, **change},
    )

    (evidence,) = _read(session, story)

    assert evidence.state is RollEvidenceState.UNVERIFIED
    assert evidence.basis is EvidenceBasis.UNPROVABLE_SHAPE
    assert evidence.facts is None
