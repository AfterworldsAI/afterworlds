"""Historical roll evidence for ordinary RPG OOC anomaly questions (CRD Issue
15d, #231).

A read-only reader. Given the story and a delivered Turn, it returns one
:class:`RollEvidence` per publicly identifiable roll of that Turn: an
``rpg_roll_audit`` row (written only on delivery) whose visibility is
``player`` or ``shown``. Hidden rows are never selected, counted or
returned; ``public_index`` counts public rows only.

States:

* ``PUBLIC``: the delivered result reconciles from what the observer saw
  (ADR-015b 15b-17 public projection: the player's own dice and visible
  modifiers; for a shown roll, the outcome against the public target).
* ``INTENDED_HIDDEN``: the authoritative record reconciles, but only with
  concealed context of the same roll (a hidden modifier). No hidden value,
  label, count or total leaves the reader.
* ``CONFIRMED_INCONSISTENCY``: complete, well-formed, uniquely linked and
  delivered evidence disagrees with itself (arithmetic, rule outcome, or
  the audit row against its ledger event).
* ``UNVERIFIED``: anything the reader cannot prove: a record with no ledger
  (sequence-less) or a contest (one shared code), a missing, ambiguous,
  provisional or corrupt record. Never intent, never inconsistency, and no
  facts.

Proof is against the roll's frozen instruction snapshot (stored-snapshot
authority, ADR-015b): its terms, modifiers, ``dc``, natural-face outcomes and
critical rule, recomputed with :mod:`afterworlds.pipeline.rpg.dice` exactly as
the sequence computed them. The snapshot's DC and modifiers are not re-proved
against the Rules Package (the OOC handler never re-adjudicates).

Provable shapes: a ledger-linked non-contest roll with complete raw values
(any number of terms, keep rules, subtracted terms), and a physical
aggregate-only self-report (total and outcome only; the dice are unknown).
"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from afterworlds.models.enums import (
    ActionResolutionStatus,
    RollPurpose,
    RollVisibility,
)
from afterworlds.models.rpg import (
    ActionResolutionEvent,
    DerivedRollTermResult,
    RollEventPayload,
    RollInstructionSnapshot,
)
from afterworlds.pipeline.rpg import dice

__all__ = [
    "EvidenceBasis",
    "PublicRollFacts",
    "RollEvidence",
    "RollEvidenceState",
    "read_turn_roll_evidence",
]


class RollEvidenceState(StrEnum):
    PUBLIC = "public"
    INTENDED_HIDDEN = "intended_hidden"
    CONFIRMED_INCONSISTENCY = "confirmed_inconsistency"
    UNVERIFIED = "unverified"


class EvidenceBasis(StrEnum):
    """Why the state was reached. Codes only; no hidden detail."""

    # PUBLIC
    TOTAL_AGAINST_TARGET = "total_against_target"
    NATURAL_FACE = "natural_face"
    NO_TARGET = "no_target"
    # INTENDED_HIDDEN
    CONCEALED_CONTEXT = "concealed_context"
    # CONFIRMED_INCONSISTENCY
    ARITHMETIC = "arithmetic"
    OUTCOME = "outcome"
    LEDGER_MISMATCH = "ledger_mismatch"
    # UNVERIFIED. One code for every unprovable shape (a sequence-less row, a
    # contest): a distinct contest code would disclose an unperceived
    # counterpart (ADR-015b Group 17).
    UNPROVABLE_SHAPE = "unprovable_shape"
    MISSING_RECORD = "missing_record"
    AMBIGUOUS_RECORD = "ambiguous_record"
    PROVISIONAL_RECORD = "provisional_record"
    CORRUPT_RECORD = "corrupt_record"


class PublicRollFacts(BaseModel):
    """The allowlisted public facts. ``player_dice`` and ``total`` are the
    Sojourner's own roll only (their submitted dice; dice plus visible
    modifiers). ``dc`` is the public target, never an attack's (a target's
    Armor Class is not public). ``outcome`` is the delivered outcome."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    outcome: str
    player_dice: tuple[int, ...] | None = None
    total: int | None = None
    dc: int | None = None


class RollEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    turn_id: UUID
    #: 1-based position among this Turn's public rolls, in delivery order.
    public_index: int
    roller: Literal["player", "shown"]
    state: RollEvidenceState
    basis: EvidenceBasis
    #: ``None`` when unverified or when the ledger disagrees with the row.
    facts: PublicRollFacts | None = None


_PUBLIC_VISIBILITY = {
    RollVisibility.PLAYER.value: "player",
    RollVisibility.SHOWN.value: "shown",
}

#: The audit columns a ledger-derived row copies from its event.
_PROJECTED = (
    "story_id",
    "session_id",
    "character_id",
    "check_label",
    "visibility",
    "expression",
    "raw_rolls_json",
    "modifiers_json",
    "total",
    "dc",
    "outcome",
    "source",
    "gm_cheating_at_roll",
    "sheet_effects_json",
    "sequence_id",
    "step_id",
    "pending_roll_request_id",
    "instruction_id",
    "instruction_revision",
    "instruction_schema_version",
    "instruction_snapshot_json",
    "submission_source",
    "raw_values_complete",
    "contest_resolution_json",
)


class _Corrupt(Exception):
    """A record that does not parse. Its message is never surfaced."""


def read_turn_roll_evidence(
    session: Session, *, story_id: UUID, turn_id: UUID
) -> tuple[RollEvidence, ...]:
    """Evidence for every public roll the delivered *turn_id* of *story_id*
    recorded. Empty when the Turn is unknown, belongs to another story, or
    recorded no public roll: these are indistinguishable by design."""
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM

    rows = session.execute(
        sa.select(RpgRollAuditORM)
        .where(
            RpgRollAuditORM.story_id == str(story_id),
            RpgRollAuditORM.turn_id == str(turn_id),
            RpgRollAuditORM.visibility.in_(tuple(_PUBLIC_VISIBILITY)),
            # A record with no dice expression is not a roll (an edge, an
            # attestation): the Writer receives no number for it.
            RpgRollAuditORM.expression != "",
        )
        .order_by(RpgRollAuditORM.global_sequence)
    ).scalars()
    out = []
    for index, row in enumerate(rows, start=1):
        state, basis, facts = _judge(session, story_id, row)
        out.append(
            RollEvidence(
                turn_id=turn_id,
                public_index=index,
                roller=_PUBLIC_VISIBILITY[row.visibility],  # type: ignore[arg-type]
                state=state,
                basis=basis,
                facts=facts,
            )
        )
    return tuple(out)


_Judgment = tuple[RollEvidenceState, EvidenceBasis, PublicRollFacts | None]


def _unverified(basis: EvidenceBasis) -> _Judgment:
    return RollEvidenceState.UNVERIFIED, basis, None


def _judge(session: Session, story_id: UUID, row: Any) -> _Judgment:
    if row.sequence_id is None:
        # shortcut: a sequence-less row (every Turn that needed no player
        # input and resolved no contest, so most shown rolls under AI rolls)
        # keeps no snapshot, natural faces or term structure, only
        # operation-specific provenance: nothing is provable. Prove it once
        # such rows carry a structured instruction.
        return _unverified(EvidenceBasis.UNPROVABLE_SHAPE)
    try:
        return _judge_ledger_row(session, story_id, row)
    except _Corrupt:
        # Corrupt is never an inconsistency, and its message never leaves.
        return _unverified(EvidenceBasis.CORRUPT_RECORD)


def _judge_ledger_row(session: Session, story_id: UUID, row: Any) -> _Judgment:
    event = _ledger_event(session, story_id, row)
    if not isinstance(event, ActionResolutionEvent):
        return _unverified(event)
    payload = event.payload
    assert isinstance(payload, RollEventPayload)  # noqa: S101 - _ledger_event
    delivered = _delivered_events(session, story_id, event)
    if event.event_id not in {e.event_id for e in delivered}:
        return _unverified(EvidenceBasis.PROVISIONAL_RECORD)
    if not _row_matches_event(row, event, delivered):
        # Which side is right is unknown, so no fact of either is emitted.
        return (
            RollEvidenceState.CONFIRMED_INCONSISTENCY,
            EvidenceBasis.LEDGER_MISMATCH,
            None,
        )
    snapshot = payload.instruction_snapshot
    if snapshot.contest is not None or payload.contest_resolution is not None:
        # shortcut: a contest's outcome is its ContestResolution, read through
        # the counterpart's (possibly unperceived) roll; not proved here.
        return _unverified(EvidenceBasis.UNPROVABLE_SHAPE)
    if snapshot.reroll is not None or _rerolled(session, story_id, event):
        # shortcut: a rerolled roll's outcome is its composed pool, read
        # across its reroll events; neither row alone is it. Not proved here.
        return _unverified(EvidenceBasis.UNPROVABLE_SHAPE)
    return _prove(row.visibility, payload, snapshot)


def _rerolled(session: Session, story_id: UUID, event: ActionResolutionEvent) -> bool:
    """Whether a later roll of *event*'s sequence rerolls one of its dice
    (ADR-015b Group 3 post-roll amendment): its own outcome is superseded."""
    from afterworlds.persistence.orm.rpg import ActionResolutionEventORM
    from afterworlds.pipeline.rpg.sequence import _event_from

    for candidate in session.execute(
        sa.select(ActionResolutionEventORM).where(
            ActionResolutionEventORM.story_id == str(story_id),
            ActionResolutionEventORM.sequence_id == str(event.sequence_id),
        )
    ).scalars():
        try:
            payload = _event_from(candidate).payload
        except (ValueError, TypeError, ValidationError) as exc:
            raise _Corrupt from exc
        if isinstance(payload, RollEventPayload):
            link = payload.instruction_snapshot.reroll
            if link is not None and link.rerolls_step_id == event.step_id:
                return True
    return False


def _ledger_event(
    session: Session, story_id: UUID, row: Any
) -> ActionResolutionEvent | EvidenceBasis:
    """The one roll event of this row's sequence step and instruction, in this
    story. Another story's event is never read."""
    from afterworlds.persistence.orm.rpg import ActionResolutionEventORM
    from afterworlds.pipeline.rpg.sequence import _event_from

    candidates = session.execute(
        sa.select(ActionResolutionEventORM).where(
            ActionResolutionEventORM.story_id == str(story_id),
            ActionResolutionEventORM.sequence_id == row.sequence_id,
            ActionResolutionEventORM.step_id == row.step_id,
        )
    ).scalars()
    found = []
    for candidate in candidates:
        try:
            event = _event_from(candidate)
        except (ValueError, TypeError, ValidationError) as exc:
            raise _Corrupt from exc
        payload = event.payload
        if isinstance(payload, RollEventPayload) and (
            str(payload.instruction_snapshot.instruction_id) == row.instruction_id
        ):
            found.append(event)
    if not found:
        return EvidenceBasis.MISSING_RECORD
    if len(found) > 1:
        return EvidenceBasis.AMBIGUOUS_RECORD
    return found[0]


def _delivered_events(
    session: Session, story_id: UUID, event: ActionResolutionEvent
) -> tuple[ActionResolutionEvent, ...]:
    """*event*'s sequence's delivered events in this story, in order: all of a
    completed sequence's, or those a delivery checkpoint reached (ADR-015b
    15b-50). Anything else is provisional."""
    from afterworlds.persistence.orm.rpg import (
        ActionResolutionEventORM,
        ActionResolutionSequenceORM,
    )
    from afterworlds.pipeline.rpg.sequence import _event_from

    seq = session.execute(
        sa.select(ActionResolutionSequenceORM).where(
            ActionResolutionSequenceORM.sequence_id == str(event.sequence_id),
            ActionResolutionSequenceORM.story_id == str(story_id),
        )
    ).scalar_one_or_none()
    if seq is None:
        return ()
    completed = seq.status == ActionResolutionStatus.COMPLETED.value
    through = seq.delivered_through
    if not completed and through is None:
        return ()
    query = sa.select(ActionResolutionEventORM).where(
        ActionResolutionEventORM.story_id == str(story_id),
        ActionResolutionEventORM.sequence_id == str(event.sequence_id),
    )
    if not completed:
        query = query.where(ActionResolutionEventORM.event_order <= through)
    try:
        return tuple(
            _event_from(e)
            for e in session.execute(
                query.order_by(ActionResolutionEventORM.event_order)
            ).scalars()
        )
    except (ValueError, TypeError, ValidationError) as exc:
        raise _Corrupt from exc


def _row_matches_event(
    row: Any,
    event: ActionResolutionEvent,
    delivered: tuple[ActionResolutionEvent, ...],
) -> bool:
    """The row against production's projection of its delivered sequence, not
    of the event alone: a contest's resolution can ride on a later keep
    decision or reroll (ADR-015b Group 3 amendment), checked by ``_carriers``
    against its neighbours."""
    from afterworlds.pipeline.rpg.models import ActionSequenceIntegrityError
    from afterworlds.pipeline.rpg.sequence import audit_rows

    try:
        projected = audit_rows(delivered, UUID(row.turn_id))
    except (ValueError, TypeError, KeyError, ActionSequenceIntegrityError) as exc:
        # A mislinked or orphaned resolution is a corrupt ledger, never
        # silently patched and never an inconsistency of this row.
        raise _Corrupt from exc
    # _ledger_event proved this (step, instruction) pair unique.
    (expected,) = (
        p
        for p in projected
        if (p.step_id, p.instruction_id) == (str(event.step_id), row.instruction_id)
    )
    return all(getattr(row, c) == getattr(expected, c) for c in _PROJECTED)


def _prove(
    visibility: str, payload: RollEventPayload, snapshot: RollInstructionSnapshot
) -> _Judgment:
    visible = dice.modifier_total(snapshot, visible=True)
    hidden = dice.modifier_total(snapshot, visible=False)
    values: list[tuple[UUID, tuple[int, ...]]] | None = None
    if payload.raw_input_json is not None:
        values = _raw_values(payload.raw_input_json, snapshot)
        if values is None:
            return _inconsistent(EvidenceBasis.ARITHMETIC, payload, None)
        derived = dice.derive(snapshot, dict(values))
        stored = _stored_derivation(payload.derived_selections_json)
        subtotal = sum(d.contribution_applied_subtotal for d in derived)
        if (
            stored != derived
            or payload.subtotal != subtotal
            or payload.total != subtotal + visible + hidden
        ):
            return _inconsistent(EvidenceBasis.ARITHMETIC, payload, values)
        face = (
            derived[0].values[derived[0].selected_indices[0]]
            if dice.single_face(snapshot)
            else None
        )
        public_sum = subtotal + visible
    else:
        reported = _reported_aggregate(payload.aggregate_input_json)
        low, high = dice.aggregate_range(snapshot)
        if payload.total != reported + hidden or not low <= reported <= high:
            return _inconsistent(EvidenceBasis.ARITHMETIC, payload, None)
        face = reported - visible if dice.single_face(snapshot) else None
        public_sum = reported
    if payload.outcome != dice.outcome(snapshot, payload.total, face):
        return _inconsistent(EvidenceBasis.OUTCOME, payload, values)
    player = visibility == RollVisibility.PLAYER.value
    player_dice = (
        tuple(v for _, vs in values for v in vs)
        if player and values is not None
        else None
    )
    if player and public_sum != payload.total:
        # The Sojourner's own dice and visible modifiers do not make the
        # delivered total: a hidden modifier does. ``total`` is what they saw
        # (so "my 17" names this roll), never the delivered total or a target.
        return (
            RollEvidenceState.INTENDED_HIDDEN,
            EvidenceBasis.CONCEALED_CONTEXT,
            PublicRollFacts(
                outcome=payload.outcome, player_dice=player_dice, total=public_sum
            ),
        )
    return (
        RollEvidenceState.PUBLIC,
        _public_basis(snapshot, payload.total, face),
        PublicRollFacts(
            outcome=payload.outcome,
            player_dice=player_dice,
            total=payload.total if player else None,
            dc=None if snapshot.purpose is RollPurpose.ATTACK else snapshot.dc,
        ),
    )


def _public_basis(
    snapshot: RollInstructionSnapshot, total: int, face: int | None
) -> EvidenceBasis:
    if snapshot.dc is None:
        return EvidenceBasis.NO_TARGET
    if face is not None and any(n.face == face for n in snapshot.natural_outcomes):
        return EvidenceBasis.NATURAL_FACE
    return EvidenceBasis.TOTAL_AGAINST_TARGET


def _inconsistent(
    basis: EvidenceBasis,
    payload: RollEventPayload,
    values: list[tuple[UUID, tuple[int, ...]]] | None,
) -> _Judgment:
    # No totals: a recorded total less the public sum would expose a hidden
    # modifier. Only the delivered outcome and the player's own dice.
    own = (
        tuple(v for _, vs in values for v in vs)
        if values is not None and payload.pending_roll_request_id is not None
        else None
    )
    return (
        RollEvidenceState.CONFIRMED_INCONSISTENCY,
        basis,
        PublicRollFacts(outcome=payload.outcome, player_dice=own),
    )


def _raw_values(
    raw_input_json: str, snapshot: RollInstructionSnapshot
) -> list[tuple[UUID, tuple[int, ...]]] | None:
    """Each term's recorded dice in snapshot order; ``None`` when a die count
    or face is impossible for its term. Malformed input is corrupt."""
    try:
        recorded = {
            UUID(str(t["term_id"])): tuple(int(v) for v in t["values"])
            for t in json.loads(raw_input_json)
        }
    except (ValueError, TypeError, KeyError) as exc:
        raise _Corrupt from exc
    if set(recorded) != {t.term_id for t in snapshot.terms}:
        raise _Corrupt
    out = []
    for term in snapshot.terms:
        values = recorded[term.term_id]
        if len(values) != term.count or not all(1 <= v <= term.sides for v in values):
            return None
        out.append((term.term_id, values))
    return out


def _stored_derivation(derived_json: str) -> tuple[DerivedRollTermResult, ...]:
    try:
        return tuple(
            DerivedRollTermResult.model_validate(d) for d in json.loads(derived_json)
        )
    except (ValueError, TypeError, ValidationError) as exc:
        raise _Corrupt from exc


def _reported_aggregate(aggregate_json: str | None) -> int:
    try:
        value = json.loads(aggregate_json or "")["reported_aggregate"]
    except (ValueError, TypeError, KeyError) as exc:
        raise _Corrupt from exc
    if not isinstance(value, int) or isinstance(value, bool):
        raise _Corrupt
    return value
