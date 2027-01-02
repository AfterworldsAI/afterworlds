"""ActionResolutionService — persisted action-resolution sequences (CRD Issue 15b).

A turn whose resolution needs the Sojourner (their own die in a player-rolled
story, or a result-triggered decision) becomes a sequence when its announce
Turn is delivered (:meth:`ActionResolutionService.start`). Each later roll,
adjustment or decision advances it by a deterministic intermediate operation:
no provider call, no Turn, no settlement (15b-20, 15b-27, 15b-28).

Every advancement:

1. **validates the submission against the stored snapshot only**: the pending
   roll's ``RollInstructionSnapshot``, or the pending
   ``MechanicalDecisionSnapshot`` (15b-35). Nothing live is read to judge it;
2. **reads**: reloads the acting character and every subject, repeats the
   turn's dice-free preflight and requires everything it rests on unchanged
   (revisions, exact bindings, holdings, coordination, discovery). It then
   resolves the turn's operations again, folding those already resolved from
   their records and serving the accepted dice and decisions to the one in
   flight. Whatever it rebuilds must equal the stored authority
   (:mod:`.steps`);
3. **commits atomically**: one append-only event per accepted step and the
   sequence's advancement, under compare-and-swap guards on the sequence, the
   pending request and every subject read. An invalid, stale, duplicate or
   concurrent submission commits neither (15b-34).

The final narration is the orchestrator's (``orchestrate_rpg_resume``). This
service never invokes the pipeline (15b-21): :meth:`prepare_delivery` hands it
the ready bundle and the resolved records, rebuilt from the event ledger
alone, and :meth:`complete` writes the delivered-result audit from the ledger
in the delivery transaction.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import (
    ActionResolutionStatus,
    ResolvedStepKind,
    RollPurpose,
    RollSubmissionSource,
    RollVisibility,
    RpgInteractionPhase,
    SequenceInteractionKind,
)
from afterworlds.models.rpg import (
    ActionResolutionAdvanceResult,
    ActionResolutionEvent,
    AdjustmentEventPayload,
    ContestResolution,
    DerivedRollTermResult,
    DiceResult,
    MechanicalDecisionEventPayload,
    MechanicalDecisionSnapshot,
    MechanicalDecisionSubmission,
    PhysicalAggregateRollSubmission,
    RawPlayerRollSubmission,
    ReadyActionResolutionBundle,
    ReadySelection,
    ResolvedAdjudicationRecord,
    ResolvedSequenceStep,
    RollEventPayload,
    RollInstructionSnapshot,
    RollProposal,
    SheetEffect,
    WriterAdjudicationView,
)
from afterworlds.pipeline.rpg import dice as dice_engine
from afterworlds.pipeline.rpg import reaction_choices, reactions, rerolls
from afterworlds.pipeline.rpg.capability import ADAPTER_VERSION, AdjudicationRefusal
from afterworlds.pipeline.rpg.models import (
    ActionAdjustmentIneligibleError,
    ActionAdjustmentNotAllowedError,
    ActionSequenceAlreadyCompletedError,
    ActionSequenceIntegrityError,
    ActionSequenceNotFoundError,
    ActionSequenceStateConflictError,
    AdjudicationPassError,
    GameMasterDecisionRequired,
    MechanicalDecisionInvalidError,
    MechanicalDecisionRevisionMismatchError,
    PendingRollAlreadyConsumedError,
    PendingRollInvalidAggregateError,
    PendingRollInvalidValueError,
    PendingRollNotFoundError,
    PendingRollNotPlayerVisibleError,
    PendingRollRevisionMismatchError,
    PendingRollTermMismatchError,
    PlayerInputRequired,
    SequenceNotReadyForNarrationError,
)
from afterworlds.pipeline.rpg.steps import (
    INAPPLICABLE,
    AcceptedDecision,
    AcceptedRoll,
    CompletedSequence,
    MoveContinuation,
    NewStep,
    SequenceDice,
    SequenceStart,
    announcement,
    decision_view,
    player_expression,
    raw_values_required,
    roll_view,
)
from afterworlds.services.dnd5e_state.errors import StaleRevisionError
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind
from afterworlds.services.dnd5e_state.turn import (
    TurnCreature,
    advanced,
    require_holdings_unchanged,
    require_story_unchanged,
    require_unchanged,
)

if TYPE_CHECKING:
    from afterworlds.models.session import RpgSessionState
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.dice import DiceService
    from afterworlds.pipeline.rpg.service import (
        PreparedTurn,
        RpgAdjudicationPassService,
    )
    from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = [
    "ActionResolutionService",
    "Delivery",
    "UnresolvedSequence",
    "audit_rows",
]


def _ends(continuation: MoveContinuation | None) -> frozenset[str]:
    """The paused move's triggers on its last square (issue #211 M2c): a
    creature's Ready there asks no "keep going?", as nothing is left to go
    along. A move with an open step through a way still to take after its
    last square (issue #211) has none: a trigger there can stop that step."""
    if continuation is None:
        return frozenset()
    if continuation.hop is not None and continuation.hop.get("passable"):
        return frozenset()
    last = len(continuation.travelled) - 1
    return frozenset(t for t, step in continuation.triggers if step == last)


def _ready_checked_before(selection: ReadySelection) -> None:
    """The Ready check of a sequence prepared again (issue #211 M2c): its
    Ready was checked on the scene's map when the sequence began, and while
    a sequence is open no other Turn runs, so no map update moves under it."""
    del selection


#: What produced an event: the adapter version (ADR-015b 15b-34 provenance).
_PROVENANCE = f"d20_rules_system_adapter/{ADAPTER_VERSION}"
_UNRESOLVED = (
    ActionResolutionStatus.ACTIVE.value,
    ActionResolutionStatus.READY_FOR_NARRATION.value,
)
#: Purposes whose instruction is a single check, save or contest die.
_ONE_DIE = (
    RollPurpose.ABILITY_CHECK,
    RollPurpose.SKILL_CHECK,
    RollPurpose.CONTESTED,
)


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


def _dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class UnresolvedSequence:
    """A story's unresolved sequence, as the in-character gate and the OOC
    handler see it: player-visible text only."""

    sequence_id: UUID
    interaction_phase: RpgInteractionPhase
    redirect_message: str


@dataclass
class Delivery:
    """A ready sequence's facts for its final narration, rebuilt from the
    event ledger: the bundle, the resolved records in operation order, and the
    subjects and coordination re-read at the revisions the work rests on."""

    bundle: ReadyActionResolutionBundle
    records: tuple[ResolvedAdjudicationRecord, ...]
    events: tuple[ActionResolutionEvent, ...]
    prepared: PreparedTurn
    revision: int
    #: The move the sequence paused (issue #211 M2b2), if any, and where it
    #: stopped: the trigger whose hit the Sojourner did not keep going past,
    #: or ``None`` when the rest of the route is theirs to walk.
    continuation: MoveContinuation | None = None
    stopped_by: str | None = None
    #: How many of the sequence's operations a delivery checkpoint already
    #: applied (ADR-015b 15b-50): their effects, edges and Reactions are in
    #: the state :attr:`prepared` read, and the Writer narrated them.
    delivered: int = 0
    #: The ledger position of the last event that checkpoint audited.
    delivered_through: int | None = None
    #: Issue #211 M2b3: the trigger a resumed move paused at again, when this
    #: delivery is that pause's Turn (a checkpoint, not the final delivery),
    #: and the Writer view of what the Sojourner is then asked.
    due: str | None = None
    announcement: WriterAdjudicationView | None = None
    #: Set by that Turn: where the move then stands, and the later triggers
    #: it can't reach from there, recorded by its checkpoint.
    paused: tuple[MoveContinuation, tuple[str, ...]] | None = None
    #: Issue #211 (15b-47): the route the Sojourner was asked for, as
    #: ``RouteChoice.as_json()``, and the option they chose.
    route: tuple[dict[str, Any], str] | None = None
    #: #231 M1: the pending GameMaster Heroic Inspiration award's reason
    #: (``_Plan.award``) and the sequence's ``gm_cheating``; the final
    #: delivery gives it, after the last operation.
    award: str | None = None
    award_hidden: bool = False
    gm_cheating: bool = False
    #: #231 M1: the GameMaster's pending Reaction question (its decision
    #: snapshot and typed facts), which this Turn asks before narrating
    #: (:meth:`ActionResolutionService.answer_gamemaster`).
    gamemaster: tuple[MechanicalDecisionSnapshot, dict[str, Any]] | None = None
    #: The Turn of the pause the GameMaster's answer led to (15b-50): a
    #: checkpoint, not the final delivery, with no move of its own.
    narrate: bool = False
    #: #231 M2: the paused move's flier fell, and a delivered checkpoint
    #: applied the fall (``_Plan.landed``): the rest of the flight is not flown.
    landed: bool = False
    #: The fall's operation (the one after the proposals), its dice already
    #: on the ledger but not yet applied (:meth:`ActionResolutionService.land`):
    #: a retry of this Turn serves them, never draws again.
    fall_op: int = 0
    landing: tuple[AcceptedRoll, ...] = ()
    player_rolls: bool = False
    #: Set by the delivering Turn when it lands the fall itself (ADR-015b
    #: 15b-50): its checkpoint marks the flier down.
    fell: bool = False
    #: ``_Plan.fell``: the fall asked, held by the Turn that landed the flier.
    #: While that Turn is still owed (a retry), the move is walked as it
    #: walked, the landing staged again with no die; after it, nothing more.
    fallen: bool = False
    #: ``_Plan.judged_on``: the map revision a replay judged a turn end on.
    judged_on: int | None = None
    #: ``_Plan.deferred``: the fall came before the Sojourner could act.
    deferred: bool = False

    @property
    def checkpointed(self) -> bool:
        """This Turn is a delivery checkpoint, not the final delivery."""
        return self.due is not None or self.narrate


@dataclass
class _Run:
    prepared: PreparedTurn
    records: list[ResolvedAdjudicationRecord]
    steps: list[NewStep]
    pause: PlayerInputRequired | None


@dataclass
class _Plan:
    """A sequence's code-validated proposals and resolution settings."""

    proposals: list[RollProposal]
    gm_cheating: bool
    player_rolls: bool
    revisions: dict[str, int] = field(default_factory=dict)
    pending_decision: tuple[int, int] | None = None
    continuation: MoveContinuation | None = None
    #: The operations a delivery checkpoint applied (ADR-015b 15b-50).
    delivered: int = 0
    #: Issue #211 M2b3: the later triggers the paused move can't reach from
    #: where it last stood, whose attacks lapse before any die.
    unreached: tuple[str, ...] = ()
    #: Issue #211 M2b3: the trigger a resumed move paused at again, whose
    #: Turn is due before the Sojourner answers (ADR-015b 15b-50: each
    #: pause is delivered). ``None`` when no narration is due.
    due: str | None = None
    #: Issue #211 (ADR-015b 15b-47): a route left to the Sojourner, as
    #: ``RouteChoice.as_json()``; its decision is asked before any operation.
    route_choice: dict[str, Any] | None = None
    #: CRD Issue 15d: a fall whose damage asks the Sojourner, resolved as
    #: the operation after the proposals (``SequenceStart.fall``).
    fall: dict[str, Any] | None = None
    #: #231 M1: a pending GameMaster Heroic Inspiration award's reason
    #: (``SequenceStart.award``), given on the final delivery.
    award: str | None = None
    #: ``SequenceStart.award_hidden``: its final view stays neutral.
    award_hidden: bool = False
    #: #231 M1 (ADR-015b 15b-44 as amended): a GameMaster's Reaction question
    #: the sequence reached after the Sojourner's input, for the delivery
    #: Turn to ask: ``{"snapshot", "operation", "index", "question"}``. Kept
    #: here only, never in the Sojourner's decision columns.
    gamemaster: dict[str, Any] | None = None
    #: The GameMaster answered and the sequence paused for the Sojourner
    #: again: that pause is delivered (15b-50) before they answer it.
    narrate: bool = False
    #: #231 M2: ``SequenceStart.unpushable``, by operation index.
    unpushable: dict[int, str] = field(default_factory=dict)
    #: #231 M2: ``SequenceStart.landed``: the operation after the proposals is
    #: a fall the announce Turn's checkpoint already resolved and applied.
    landed: bool = False
    #: #231 M2 (15b-50): the flier fell at what was the final delivery, and
    #: the fall asked the Sojourner (:meth:`ActionResolutionService.hold_fall`):
    #: its landing is staged by the Turn that asks, the fall resolves as
    #: :attr:`fall`, and the move is flown no further.
    fell: bool = False
    #: #231 M2: the map revision a replay judged a turn end on, in operation
    #: order (:func:`.shared_space.fixed_map`); the delivery refuses a moved map.
    judged_on: int | None = None
    #: ``SequenceStart.deferred``: the Sojourner's stated action was not taken.
    deferred: bool = False

    @property
    def operations(self) -> int:
        """How many records the sequence completes: one per proposal, and
        the fall's (a later one, or one already landed)."""
        return len(self.proposals) + (self.fall is not None) + self.landed

    def dump(self) -> str:
        return _dump(
            {
                "award": self.award,
                "award_hidden": self.award_hidden,
                "gamemaster": self.gamemaster,
                "narrate": self.narrate,
                "fall": self.fall,
                "route_choice": self.route_choice,
                "continuation": (
                    None if self.continuation is None else self.continuation.dump()
                ),
                "delivered": self.delivered,
                "due": self.due,
                "unreached": list(self.unreached),
                "proposals": [p.model_dump(mode="json") for p in self.proposals],
                "gm_cheating": self.gm_cheating,
                "player_rolls": self.player_rolls,
                "revisions": self.revisions,
                "pending_decision": (
                    list(self.pending_decision) if self.pending_decision else None
                ),
                # Written only when held: an older plan reads the same.
                **(
                    {"unpushable": {str(i): w for i, w in self.unpushable.items()}}
                    if self.unpushable
                    else {}
                ),
                **({"landed": True} if self.landed else {}),
                **({"fell": True} if self.fell else {}),
                **({"judged_on": self.judged_on} if self.judged_on is not None else {}),
                **({"deferred": True} if self.deferred else {}),
            }
        )

    @classmethod
    def load(cls, raw: str) -> _Plan:
        data = json.loads(raw)
        pending = data.get("pending_decision")
        moved = data.get("continuation")
        return cls(
            continuation=None if moved is None else MoveContinuation.load(moved),
            delivered=int(data.get("delivered", 0)),
            due=data.get("due"),
            unreached=tuple(str(t) for t in data.get("unreached", ())),
            proposals=[RollProposal.model_validate(p) for p in data["proposals"]],
            gm_cheating=bool(data["gm_cheating"]),
            player_rolls=bool(data["player_rolls"]),
            revisions={k: int(v) for k, v in data["revisions"].items()},
            pending_decision=(int(pending[0]), int(pending[1])) if pending else None,
            route_choice=data.get("route_choice"),
            fall=data.get("fall"),
            award=data.get("award"),
            award_hidden=bool(data.get("award_hidden", False)),
            gamemaster=data.get("gamemaster"),
            narrate=bool(data.get("narrate", False)),
            unpushable={int(i): str(w) for i, w in data.get("unpushable", {}).items()},
            landed=bool(data.get("landed", False)),
            fell=bool(data.get("fell", False)),
            judged_on=(
                None if data.get("judged_on") is None else int(data["judged_on"])
            ),
            deferred=bool(data.get("deferred", False)),
        )

    @property
    def deliverable(self) -> bool:
        """A Turn is due before the Sojourner's next answer: a resumed move's
        later pause, a GameMaster's question, or the pause after its answer."""
        return self.due is not None or self.gamemaster is not None or self.narrate


def route_decision(
    stored: dict[str, Any], decider: tuple[str, str]
) -> dice_engine.DecisionRequest:
    """The decision a stored route choice asks (issue #211, 15b-47)."""
    from afterworlds.pipeline.rpg import route_choice

    return route_choice.decision(route_choice.RouteChoice.from_json(stored), decider)


def _records(raw: str) -> list[ResolvedAdjudicationRecord]:
    return [ResolvedAdjudicationRecord.model_validate(r) for r in json.loads(raw)]


def _dump_records(records: list[ResolvedAdjudicationRecord]) -> str:
    return _dump([r.model_dump(mode="json") for r in records])


def _event_from(row: Any) -> ActionResolutionEvent:
    """An event reconstructed from its own persisted row only (AC46)."""
    return ActionResolutionEvent.model_validate(
        {
            "event_id": row.event_id,
            "sequence_id": row.sequence_id,
            "step_id": row.step_id,
            "story_id": row.story_id,
            "session_id": row.session_id,
            "character_id": row.character_id,
            "event_order": row.event_order,
            "kind": row.kind,
            "mechanical_provenance": row.mechanical_provenance,
            "provisional_effects_json": row.provisional_effects_json,
            "created_at": row.created_at,
            "payload": json.loads(row.payload_json),
        }
    )


def _accepted_roll(event: ActionResolutionEvent) -> AcceptedRoll:
    """The dice an accepted roll event yields when its operation is resolved
    again: exactly its recorded values, never a new roll."""
    payload = event.payload
    assert isinstance(payload, RollEventPayload)
    snapshot = payload.instruction_snapshot
    if payload.raw_input_json is not None:
        derived = [
            DerivedRollTermResult.model_validate(d)
            for d in json.loads(payload.derived_selections_json)
        ]
        values = tuple(v for d in derived for v in d.values)
        chosen = sum(d.contribution_applied_subtotal for d in derived)
        raw: dict[str, list[int]] | None = {
            str(d.term_id): list(d.values) for d in derived
        }
        aggregate = None
    else:
        aggregate = json.loads(payload.aggregate_input_json or "{}")[
            "reported_aggregate"
        ]
        values = ()
        chosen = aggregate - dice_engine.modifier_total(snapshot, visible=True)
        raw = None
    return AcceptedRoll(
        snapshot=snapshot,
        result=DiceResult(
            expression=snapshot.display_expression, raw_rolls=values, chosen=chosen
        ),
        kind=payload.kind,
        pending_roll_request_id=payload.pending_roll_request_id,
        raw_values=raw,
        reported_aggregate=aggregate,
        source=payload.submission_source.value,
        contest_resolution=payload.contest_resolution,
    )


class ActionResolutionService:
    """Deterministic ActionResolutionSequence transitions (CRD Issue 15b).

    Args:
        adjudication: the RPG adjudication service whose dice-free
            :meth:`~.service.RpgAdjudicationPassService.prepare_turn` and
            :meth:`~.service.RpgAdjudicationPassService.resolve_turn` the
            sequence repeats; it owns the subject, coordination and discovery
            readers.
        adapter: the bounded d20 adapter (Writer views of records).
        dice_service: backend dice for AI and hidden steps.
        session_factory: a fresh SQLAlchemy session per read or transaction.
        sheet_resolver: the story's RPG session and acting character, under
            its exact binding (the orchestrator's resolver).
    """

    def __init__(
        self,
        adjudication: RpgAdjudicationPassService,
        adapter: D20RulesSystemAdapter,
        dice_service: DiceService,
        session_factory: Callable[[], Session],
        sheet_resolver: Callable[[UUID], tuple[RpgSessionState, TurnCharacter]],
    ) -> None:
        self._adjudication = adjudication
        self._adapter = adapter
        self._dice = dice_service
        self._factory = session_factory
        self._sheet = sheet_resolver

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    def unresolved(self, story_id: UUID) -> UnresolvedSequence | None:
        """The story's unresolved sequence, for the in-character gate (15b-31):
        ordinary in-character input is blocked while one exists in any state."""
        from afterworlds.persistence.orm.rpg import (
            ActionResolutionSequenceORM,
            PendingRollRequestORM,
        )

        with self._factory() as session:
            row = session.execute(
                sa.select(ActionResolutionSequenceORM).where(
                    ActionResolutionSequenceORM.story_id == str(story_id),
                    ActionResolutionSequenceORM.status.in_(_UNRESOLVED),
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            if (
                row.status == ActionResolutionStatus.READY_FOR_NARRATION.value
                or _Plan.load(row.plan_json).deliverable
            ):
                return UnresolvedSequence(
                    UUID(row.sequence_id),
                    RpgInteractionPhase.READY_FOR_NARRATION,
                    "The resolved action is ready to be narrated.",
                )
            if row.current_interaction_kind == SequenceInteractionKind.DECISION.value:
                assert row.current_decision_snapshot_json is not None
                decision = MechanicalDecisionSnapshot.model_validate_json(
                    row.current_decision_snapshot_json
                )
                return UnresolvedSequence(
                    UUID(row.sequence_id),
                    RpgInteractionPhase.PENDING_MECHANICAL_DECISION,
                    f"Decision needed: {decision.prompt}",
                )
            pending = session.get(
                PendingRollRequestORM, row.current_pending_roll_request_id
            )
            assert pending is not None and pending.instruction_snapshot_json
            snapshot = RollInstructionSnapshot.model_validate_json(
                pending.instruction_snapshot_json
            )
            return UnresolvedSequence(
                UUID(row.sequence_id),
                RpgInteractionPhase.PENDING_ROLL,
                f"Roll needed: {snapshot.display_label} "
                f"({player_expression(snapshot)})",
            )

    def current(self, story_id: UUID) -> ActionResolutionAdvanceResult | None:
        """The story's pending interaction as the player sees it, or ``None``
        with no unresolved sequence: the backend seam the pending-interaction
        read uses (15b-31)."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        with self._factory() as session:
            row = session.execute(
                sa.select(ActionResolutionSequenceORM).where(
                    ActionResolutionSequenceORM.story_id == str(story_id),
                    ActionResolutionSequenceORM.status.in_(_UNRESOLVED),
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            return self._advance_result(session, row)

    # ------------------------------------------------------------------
    # Start (announce Turn's transaction)
    # ------------------------------------------------------------------

    def start(
        self,
        session: Session,
        start: SequenceStart,
        *,
        story_id: UUID,
        session_id: UUID,
        node_id: UUID,
        character_id: UUID,
        originating_turn_id: UUID,
    ) -> ActionResolutionAdvanceResult:
        """Persist a paused turn as a new sequence inside the announce
        Turn's transaction: the backend dice drawn before the pause as events,
        and its first pending interaction. Commits or rolls back with that
        Turn; the partial unique index admits one unresolved sequence per
        story."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        existing = session.execute(
            sa.select(ActionResolutionSequenceORM.sequence_id).where(
                ActionResolutionSequenceORM.story_id == str(story_id),
                ActionResolutionSequenceORM.status.in_(_UNRESOLVED),
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ActionSequenceStateConflictError(
                f"story {story_id} already has an unresolved sequence {existing}"
            )
        now = _now()
        plan = _Plan(
            proposals=list(start.proposals),
            gm_cheating=start.gm_cheating,
            player_rolls=start.player_rolls,
            continuation=start.continuation,
            unreached=start.unreached,
            route_choice=start.route_choice,
            fall=start.fall,
            award=start.award,
            award_hidden=start.award_hidden,
            unpushable=dict(start.unpushable),
            landed=start.landed is not None,
            deferred=start.deferred,
        )
        if start.deferred and (start.fall is None or start.proposals):
            raise ActionSequenceIntegrityError(
                "a deferred action's sequence holds its fall alone"
            )
        if start.fall is not None and (start.proposals or start.route_choice):
            raise ActionSequenceIntegrityError("a fall's sequence holds the fall alone")
        if start.landed is not None and (
            start.continuation is None or not start.records
        ):
            raise ActionSequenceIntegrityError(
                "a landed fall follows a paused move's resolved operations"
            )
        row = ActionResolutionSequenceORM(
            sequence_id=str(start.sequence_id),
            story_id=str(story_id),
            session_id=str(session_id),
            node_id=str(node_id),
            character_id=str(character_id),
            originating_turn_id=str(originating_turn_id),
            status=ActionResolutionStatus.ACTIVE.value,
            current_interaction_kind=SequenceInteractionKind.NONE.value,
            plan_json=plan.dump(),
            # A fall's sequence starts after its Turn applied everything else
            # it delivered (CRD Issue 15d): it rests on the state that leaves.
            reads_json=_dump(
                start.reads
                if start.fall is None
                else _reads_now(session, story_id, character_id, start.reads)
            ),
            records_json="[]",
            unattached_json="[]",
            resolved_steps_json="[]",
            projected_state_json="{}",
            provisional_effects_json="[]",
            revision=0,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        self._commit_run(
            session,
            row,
            plan,
            records=list(start.records),
            steps=list(start.steps),
            pause=start.pause,
            projected=None,
            extra=(
                () if start.landed is None else ((len(plan.proposals), start.landed),)
            ),
        )
        return self._advance_result(session, row)

    def record_completed(
        self,
        session: Session,
        done: CompletedSequence,
        *,
        story_id: UUID,
        session_id: UUID,
        node_id: UUID,
        character_id: UUID,
        turn_id: UUID,
    ) -> None:
        """Inside the delivering Turn's transaction: persist a turn that
        needed no player input but resolved a contest (ADR-015b Group 17).
        Every die is its roll event, the combined resolution is on the
        contest-completing one, the sequence is completed with the Turn, and
        the final ``rpg_roll_audit`` rows come from those events alone, one per
        die. Commits or rolls back with the Turn."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        if not done.steps or any(
            s.roll is None
            and (s.decision is None or s.decision.snapshot.chooser != "gamemaster")
            for s in done.steps
        ):
            raise ActionSequenceIntegrityError(
                "a turn completed without the Sojourner has only backend dice "
                "and the GameMaster's answers"
            )
        now = _now()
        plan = _Plan(
            proposals=list(done.proposals),
            gm_cheating=done.gm_cheating,
            player_rolls=done.player_rolls,
        )
        row = ActionResolutionSequenceORM(
            sequence_id=str(done.sequence_id),
            story_id=str(story_id),
            session_id=str(session_id),
            node_id=str(node_id),
            character_id=str(character_id),
            originating_turn_id=str(turn_id),
            status=ActionResolutionStatus.ACTIVE.value,
            current_interaction_kind=SequenceInteractionKind.NONE.value,
            plan_json=plan.dump(),
            reads_json=_dump(done.reads),
            records_json="[]",
            unattached_json="[]",
            resolved_steps_json="[]",
            projected_state_json="{}",
            provisional_effects_json="[]",
            revision=0,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        self._commit_run(
            session,
            row,
            plan,
            records=list(done.records),
            steps=list(done.steps),
            pause=None,
            projected=None,
        )
        events = tuple(_events(session, row))
        _check_contests(events, _ledger_records(events, len(done.proposals)))
        row.status = ActionResolutionStatus.COMPLETED.value
        row.revision = 1
        row.updated_at = _now()
        for audit in audit_rows(events, turn_id):
            session.add(audit)
        session.flush()

    # ------------------------------------------------------------------
    # Intermediate operations
    # ------------------------------------------------------------------

    def consume_roll(
        self, submission: RawPlayerRollSubmission | PhysicalAggregateRollSubmission
    ) -> ActionResolutionAdvanceResult:
        """Validate a roll submission against the stored instruction, then
        accept it: one event per accepted step and the sequence's advancement,
        together. Invalid input changes nothing (#127 Validation 1–10)."""
        with self._factory() as session:
            pending, row = self._pending(session, submission.pending_roll_request_id)
            snapshot = RollInstructionSnapshot.model_validate_json(
                pending.instruction_snapshot_json
            )
            if (
                snapshot.instruction_revision
                != submission.expected_instruction_revision
            ):
                raise PendingRollRevisionMismatchError(
                    f"pending roll {submission.pending_roll_request_id} is at "
                    f"revision {snapshot.instruction_revision}; the submission "
                    f"expected {submission.expected_instruction_revision}"
                )
            accepted = _validate_roll(snapshot, submission)
            expected = row.revision
        return self._advance(
            UUID(row.sequence_id),
            expected,
            accept=accepted,
            consume=(submission.pending_roll_request_id, snapshot.instruction_revision),
        )

    def apply_adjustment(
        self,
        pending_roll_request_id: UUID,
        expected_instruction_revision: int,
        option_id: str,
    ) -> ActionResolutionAdvanceResult:
        """Apply a parameterless pre-roll option of the pending roll: the
        revised instruction (``instruction_revision`` + 1) is returned in the
        same ``PENDING_ROLL`` phase, with an ``ADJUSTMENT`` event (15b-9 to
        15b-13). An option not offered, a stale revision or an option the
        rules no longer admit changes nothing."""
        with self._factory() as session:
            pending, row = self._pending(session, pending_roll_request_id)
            snapshot = RollInstructionSnapshot.model_validate_json(
                pending.instruction_snapshot_json
            )
            # Exact integers only: ``True`` or ``1.0`` is no revision (#127
            # Validation 5's ingress rule, as for the roll submissions).
            if (
                type(expected_instruction_revision) is not int
                or snapshot.instruction_revision != expected_instruction_revision
            ):
                raise PendingRollRevisionMismatchError(
                    f"pending roll {pending_roll_request_id} is at revision "
                    f"{snapshot.instruction_revision}; the adjustment expected "
                    f"{expected_instruction_revision}"
                )
            option = next(
                (o for o in snapshot.adjustment_options if o.option_id == option_id),
                None,
            )
            if option is None or option.timing.value != "pre_roll":
                raise ActionAdjustmentNotAllowedError(
                    f"{option_id!r} is not a pre-roll option of this roll"
                )
            plan = _Plan.load(row.plan_json)
            expected = row.revision
        adjusted = _adjusted(plan, snapshot, option_id)
        return self._advance(
            UUID(row.sequence_id),
            expected,
            plan=adjusted,
            adjustment=(pending_roll_request_id, snapshot, option_id),
        )

    def submit_decision(
        self, submission: MechanicalDecisionSubmission
    ) -> ActionResolutionAdvanceResult:
        """Accept the Sojourner's choice of the pending decision, validated
        purely against its stored snapshot (15b-35, AC41)."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        with self._factory() as session:
            row = session.execute(
                sa.select(ActionResolutionSequenceORM).where(
                    ActionResolutionSequenceORM.current_decision_request_id
                    == str(submission.decision_request_id)
                )
            ).scalar_one_or_none()
            if row is None or row.current_decision_snapshot_json is None:
                raise MechanicalDecisionInvalidError(
                    f"no pending decision {submission.decision_request_id}"
                )
            snapshot = MechanicalDecisionSnapshot.model_validate_json(
                row.current_decision_snapshot_json
            )
            if snapshot.decision_revision != submission.expected_decision_revision:
                raise MechanicalDecisionRevisionMismatchError(
                    f"decision {snapshot.decision_id} is at revision "
                    f"{snapshot.decision_revision}; the submission expected "
                    f"{submission.expected_decision_revision}"
                )
            if submission.option_id not in {o.option_id for o in snapshot.options}:
                raise MechanicalDecisionInvalidError(
                    f"{submission.option_id!r} is not an option of this decision"
                )
            plan = _Plan.load(row.plan_json)
            assert plan.pending_decision is not None
            operation, index = plan.pending_decision
            expected = row.revision
        return self._advance(
            UUID(row.sequence_id),
            expected,
            accept=AcceptedDecision(snapshot, submission.option_id, operation, index),
        )

    def answer_gamemaster(
        self, delivery: Delivery, option_id: str
    ) -> ActionResolutionAdvanceResult:
        """Accept the GameMaster's answer to the question *delivery* carries
        (#231 M1, ADR-015b 15b-44 as amended): the delivery Turn asked it;
        this is the deterministic intermediate operation that takes it, as
        :meth:`submit_decision` takes the Sojourner's. It is validated purely
        against the stored question (the same sequence, decision and
        revision, and an option it offers) and commits as an ordinary
        ``MECHANICAL_DECISION`` event, replayed thereafter. A stale,
        duplicate or concurrent answer commits nothing."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        if delivery.gamemaster is None:
            raise MechanicalDecisionInvalidError("no GameMaster question is pending")
        asked, _ = delivery.gamemaster
        sequence_id = delivery.bundle.sequence_id
        with self._factory() as session:
            row = session.get(ActionResolutionSequenceORM, str(sequence_id))
            if row is None:
                raise ActionSequenceNotFoundError(f"sequence {sequence_id} not found")
            pending = _Plan.load(row.plan_json).gamemaster
            if row.revision != delivery.revision or pending is None:
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} advanced since its question was read"
                )
            snapshot = MechanicalDecisionSnapshot.model_validate(pending["snapshot"])
            if snapshot != asked or snapshot.chooser != "gamemaster":
                raise MechanicalDecisionInvalidError(
                    "the answer is not to the GameMaster's pending question"
                )
            if option_id not in {o.option_id for o in snapshot.options}:
                raise MechanicalDecisionInvalidError(
                    f"{option_id!r} is not an option of this decision"
                )
            operation, index = int(pending["operation"]), int(pending["index"])
        return self._advance(
            sequence_id,
            delivery.revision,
            accept=AcceptedDecision(snapshot, option_id, operation, index),
            gamemaster=True,
        )

    # ------------------------------------------------------------------
    # Final delivery (orchestrator-owned resume)
    # ------------------------------------------------------------------

    def get_ready_bundle(
        self, story_id: UUID, sequence_id: UUID, node_id: UUID
    ) -> ReadyActionResolutionBundle:
        return self.prepare_delivery(story_id, sequence_id, node_id).bundle

    def prepare_delivery(
        self, story_id: UUID, sequence_id: UUID, node_id: UUID
    ) -> Delivery:
        """A ready sequence's delivery facts, or a typed refusal: not found,
        already completed (15b-32), not ready, or another story/node (15b-23).
        Audit facts and effects come from the event ledger alone; the subjects
        are re-read and must be exactly what the work rests on."""
        from afterworlds.persistence.orm.rpg import (
            ActionResolutionEventORM,
            ActionResolutionSequenceORM,
        )

        with self._factory() as session:
            row = session.get(ActionResolutionSequenceORM, str(sequence_id))
            if row is None:
                raise ActionSequenceNotFoundError(f"sequence {sequence_id} not found")
            if row.story_id != str(story_id):
                raise ActionSequenceNotFoundError(
                    f"sequence {sequence_id} is not this story's"
                )
            if row.status == ActionResolutionStatus.COMPLETED.value:
                raise ActionSequenceAlreadyCompletedError(
                    f"sequence {sequence_id} was already narrated"
                )
            plan = _Plan.load(row.plan_json)
            due = plan.due
            if (
                row.status != ActionResolutionStatus.READY_FOR_NARRATION.value
                and not plan.deliverable
            ):
                raise SequenceNotReadyForNarrationError(
                    f"sequence {sequence_id} still awaits the Sojourner"
                )
            if row.node_id != str(node_id):
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} was declared at another node than the "
                    "story's current one"
                )
            events = tuple(
                _event_from(e)
                for e in session.execute(
                    sa.select(ActionResolutionEventORM)
                    .where(ActionResolutionEventORM.sequence_id == str(sequence_id))
                    .order_by(ActionResolutionEventORM.event_order)
                ).scalars()
            )
            reads = json.loads(row.reads_json)
            announced = (
                _pending_announcement(session, row)
                if due is not None or plan.narrate
                else None
            )
            stored = _records(row.records_json)
            user_input = session.execute(
                sa.text("SELECT user_input FROM turns WHERE turn_id = :t"),
                {"t": row.originating_turn_id},
            ).scalar_one()
            identity = (
                UUID(row.session_id),
                UUID(row.character_id),
                UUID(row.originating_turn_id),
                row.revision,
            )
            delivered_through = row.delivered_through
        row_ready = not plan.deliverable
        fall_op = len(plan.proposals)
        # #231 M2: a landed fall's dice a checkpoint has not yet applied.
        pending = tuple(
            e
            for e in events
            if plan.landed
            and _operation_of(e) == fall_op
            and (delivered_through is None or e.event_order > delivered_through)
        )
        if row_ready:
            # A fall landed at a resumed checkpoint with no die has no event
            # to carry its record: that Turn applied and narrated it.
            dieless = plan.landed and not _covers(events, fall_op)
            records = _ledger_records(events, plan.operations - dieless)
            _check_contests(events, records)
            if plan.landed:
                # #231 M2: the landed fall was applied and narrated by the
                # announce Turn's checkpoint; the ledger holds it, once.
                records = records[: len(plan.proposals)]
        else:
            # A pause's Turn (issue #211 M2b3): what resolved so far, some of
            # it not yet completed by an event (a declined Reaction draws no
            # die), and the operations still ahead unresolved.
            records = tuple(stored)
        prepared = self._read(story_id, identity[1], plan, reads)
        from afterworlds.pipeline.rpg import falls

        views = tuple(
            (
                falls.writer_view(r, identity[1])
                if falls.is_fall(r)
                else self._adapter.to_writer_view(r, identity[1])
            )
            for r in records
        )
        bundle = ReadyActionResolutionBundle(
            sequence_id=sequence_id,
            story_id=story_id,
            session_id=identity[0],
            node_id=node_id,
            character_id=identity[1],
            originating_turn_id=identity[2],
            originating_user_input=str(user_input),
            resolved_steps=tuple(_step(e, i) for i, e in enumerate(events, 1)),
            writer_views=views,
            accumulated_provisional_effects=tuple(
                SheetEffect.model_validate(x)
                for e in events
                if delivered_through is None or e.event_order > delivered_through
                for x in json.loads(e.provisional_effects_json)
            ),
        )
        continuation, stopped_by = plan.continuation, due
        # A held fall's Turn, retried, walks where the final delivery walked.
        if continuation is not None and (row_ready or plan.fell):
            mover = SubjectReference(kind="character", subject_id=identity[1])
            stopped_by = reactions.stopped_by(
                records, mover, _kept(events), _ends(continuation)
            )
        route = None
        if plan.route_choice is not None:
            chosen = [
                e.payload.accepted_decision_option_id
                for e in events
                if isinstance(e.payload, MechanicalDecisionEventPayload)
                and e.payload.decision_snapshot.source_rule_refs
                == route_decision(plan.route_choice, ("", "")).source_refs
            ]
            if len(chosen) != 1:
                raise ActionSequenceIntegrityError(
                    "a route choice's sequence does not hold exactly one answer"
                )
            route = (plan.route_choice, chosen[0])
        return Delivery(
            bundle,
            records,
            events,
            prepared,
            identity[3],
            route=route,
            continuation=continuation,
            stopped_by=stopped_by,
            delivered=plan.delivered,
            delivered_through=delivered_through,
            due=due,
            announcement=announced,
            award=plan.award,
            award_hidden=plan.award_hidden,
            gm_cheating=plan.gm_cheating,
            gamemaster=(
                None
                if plan.gamemaster is None
                else (
                    MechanicalDecisionSnapshot.model_validate(
                        plan.gamemaster["snapshot"]
                    ),
                    dict(plan.gamemaster["question"]),
                )
            ),
            narrate=plan.narrate,
            landed=(plan.landed and not pending) or (plan.fell and not plan.narrate),
            fallen=plan.fell,
            fall_op=fall_op,
            landing=tuple(
                _accepted_roll(e)
                for e in pending
                if isinstance(e.payload, RollEventPayload)
            ),
            player_rolls=plan.player_rolls,
            judged_on=plan.judged_on,
            deferred=plan.deferred,
        )

    def checkpoint(
        self,
        session: Session,
        sequence_id: UUID,
        *,
        delivered: int,
        turn_id: UUID,
        continuation: MoveContinuation | None = None,
        unreached: tuple[str, ...] | None = None,
        landed: bool = False,
    ) -> None:
        """Inside a delivered Turn's transaction, after it applied the
        effects, edges and Reactions of the sequence's first *delivered*
        operations: a delivery checkpoint (ADR-015b 15b-50).

        Audits, one ``rpg_roll_audit`` row per roll, the events of those
        operations not audited before; advances ``delivered_through`` past
        them; and saves the reads the sequence now rests on, re-read in this
        transaction, since the applied effects moved the subjects and the
        coordination. Compare-and-set on the sequence revision and the
        previous mark: a second checkpoint over the same operations, or a
        concurrent one, refuses and the Turn rolls back. So does a
        checkpoint that would apply nothing, or an operation still in
        flight. Commits or rolls back with the Turn.

        A paused move's checkpoint (issue #211 M2b3) also records where the
        move now stands (*continuation*) and the later triggers it can't
        reach from there (*unreached*). The Turn of a resumed move's later
        pause may deliver only movement (a saving throw asked before
        anything else resolved); it clears the due narration, so the
        Sojourner can answer. *landed*: that Turn also landed the flier's
        fall (#231 M2), so nothing more of the move is flown."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        row = session.get(ActionResolutionSequenceORM, str(sequence_id))
        if row is None:
            raise ActionSequenceNotFoundError(f"sequence {sequence_id} not found")
        if row.status != ActionResolutionStatus.ACTIVE.value:
            raise ActionSequenceStateConflictError(
                f"sequence {sequence_id} is not awaiting the Sojourner"
            )
        plan = _Plan.load(row.plan_json)
        done = len(_records(row.records_json))
        if plan.gamemaster is not None:
            raise ActionSequenceStateConflictError(
                f"sequence {sequence_id} awaits the GameMaster's answer"
            )
        # A later pause's Turn (a move's, or the one a GameMaster's answer
        # led to) may deliver no new operation: only what it asks next.
        later = plan.due is not None or plan.narrate
        floor = plan.delivered if later else plan.delivered + 1
        if not floor <= delivered <= done:
            raise ActionSequenceIntegrityError(
                f"a checkpoint of operations {plan.delivered} to {delivered} is "
                f"not ahead of what was applied, or not resolved ({done} are)"
            )
        previous = row.delivered_through
        # #231 M2: a landed fall (the operation after the proposals) is
        # applied by the checkpoint of the Turn that landed it, with what
        # caused it (events past the previous mark only: once).
        fall_op = len(plan.proposals) if plan.landed else None
        applied = tuple(
            e
            for e in _events(session, row)
            if (_operation_of(e) < delivered or _operation_of(e) == fall_op)
            and (previous is None or e.event_order > previous)
        )
        through = max((e.event_order for e in applied), default=previous)
        plan.delivered = delivered
        plan.due = None
        plan.narrate = False
        plan.landed = plan.landed or landed
        # The delivery rechecked the pin; the Turn's own edits move the map.
        # Kept while a resolved (possibly judged) end is still undelivered.
        if delivered == done:
            plan.judged_on = None
        if continuation is not None:
            plan.continuation = continuation
        if unreached is not None:
            plan.unreached = unreached
        claimed = session.execute(
            sa.update(ActionResolutionSequenceORM)
            .where(
                ActionResolutionSequenceORM.sequence_id == str(sequence_id),
                ActionResolutionSequenceORM.revision == row.revision,
                (
                    ActionResolutionSequenceORM.delivered_through.is_(None)
                    if previous is None
                    else ActionResolutionSequenceORM.delivered_through == previous
                ),
            )
            .values(
                delivered_through=through,
                plan_json=plan.dump(),
                reads_json=_dump(
                    _reads_now(
                        session,
                        UUID(row.story_id),
                        UUID(row.character_id),
                        json.loads(row.reads_json),
                    )
                ),
                revision=row.revision + 1,
                updated_at=_now(),
            )
        )
        if claimed.rowcount != 1:  # type: ignore[attr-defined]
            raise ActionSequenceStateConflictError(
                f"sequence {sequence_id} was checkpointed concurrently"
            )
        for audit in audit_rows(applied, turn_id):
            session.add(audit)
        session.flush()

    def land(
        self,
        sequence_id: UUID,
        revision: int,
        record: ResolvedAdjudicationRecord,
        steps: list[NewStep],
    ) -> int:
        """#231 M2 (ADR-015b 15b-50): a flier's fall at a resumed delivery,
        whose die that Turn drew, put on the sequence's ledger as the
        operation after its proposals, in one intermediate transaction
        before anything is narrated, so a retry serves it and never draws
        again. Its effects and audit row are applied, once, by the Turn that
        delivers it (a checkpoint, or the final delivery). Compare-and-set on
        *revision*; returns the new one."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        with self._factory() as session, session.begin():
            row = session.get(ActionResolutionSequenceORM, str(sequence_id))
            if row is None:
                raise ActionSequenceNotFoundError(f"sequence {sequence_id} not found")
            plan = _Plan.load(row.plan_json)
            op = len(plan.proposals)
            if (
                plan.landed
                or plan.fall is not None
                or not steps
                or any(s.roll is None or s.operation != op for s in steps)
            ):
                raise ActionSequenceIntegrityError(
                    "a landed fall is one operation of dice after the proposals, once"
                )
            claimed = session.execute(
                sa.update(ActionResolutionSequenceORM)
                .where(
                    ActionResolutionSequenceORM.sequence_id == str(sequence_id),
                    ActionResolutionSequenceORM.revision == revision,
                    ActionResolutionSequenceORM.status
                    != ActionResolutionStatus.COMPLETED.value,
                )
                .values(revision=revision + 1, updated_at=_now())
            )
            if claimed.rowcount != 1:  # type: ignore[attr-defined]
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} advanced concurrently"
                )
            for k, step in enumerate(steps, start=1):
                roll = step.roll
                assert roll is not None  # noqa: S101 — checked above
                mine = k == len(steps)  # the record rides its last die
                _append(
                    session,
                    row,
                    roll.kind,
                    roll.snapshot.step_id,
                    _roll_payload(roll, plan.gm_cheating),
                    {
                        "records": (
                            [
                                {
                                    "operation_index": op,
                                    "record": record.model_dump(mode="json"),
                                }
                            ]
                            if mine
                            else []
                        ),
                        "operation_index": roll.snapshot.operation_index,
                        "die_index": roll.snapshot.die_index,
                    },
                    (
                        [e.model_dump(mode="json") for e in record.sheet_effects]
                        if mine
                        else []
                    ),
                )
            plan.landed = True
            session.execute(
                sa.update(ActionResolutionSequenceORM)
                .where(ActionResolutionSequenceORM.sequence_id == str(sequence_id))
                .values(plan_json=plan.dump())
            )
        return revision + 1

    def hold_fall(
        self,
        sequence_id: UUID,
        revision: int,
        fall: dict[str, Any],
        steps: list[NewStep],
        pause: PlayerInputRequired,
        *,
        discovery: Any = None,
    ) -> tuple[int, WriterAdjudicationView]:
        """#231 M2 (ADR-015b 15b-50): a flier's fall at what was a ready
        sequence's final delivery, where the fall asks the Sojourner (their
        own die, a reroll, Slow Fall, Relentless Rage). In one intermediate
        transaction before anything is narrated: the fall becomes the
        sequence's operation after its proposals (``_Plan.fall``, as a
        ``SequenceStart.fall``), the dice it drew before asking go on the
        ledger, the question is its pending interaction, and the Turn is
        owed (``_Plan.narrate``): that Turn is a delivery checkpoint that
        narrates the proposals and the question, applies the proposals and
        stages the landing (:meth:`checkpoint`). A retry serves those dice
        and asks the same question; nothing is drawn or spent again. The
        answer resolves the fall on the mover as the checkpoint left it, and
        the final delivery narrates and applies it, once. *discovery*: the
        story an aura scan before Relentless Rage's question read, so the
        answer rests on it. Compare-and-set on *revision* of a ready
        sequence; returns the new one and the question's Writer view."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        with self._factory() as session, session.begin():
            claimed = session.execute(
                sa.update(ActionResolutionSequenceORM)
                .where(
                    ActionResolutionSequenceORM.sequence_id == str(sequence_id),
                    ActionResolutionSequenceORM.revision == revision,
                    ActionResolutionSequenceORM.status
                    == ActionResolutionStatus.READY_FOR_NARRATION.value,
                )
                .values(revision=revision + 1, updated_at=_now())
            )
            if claimed.rowcount != 1:  # type: ignore[attr-defined]
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} advanced concurrently"
                )
            row = session.get(ActionResolutionSequenceORM, str(sequence_id))
            assert row is not None  # noqa: S101 — just claimed
            session.refresh(row)
            plan = _Plan.load(row.plan_json)
            op = len(plan.proposals)
            records = _records(row.records_json)
            if (
                plan.fall is not None
                or plan.landed
                or plan.fell
                or plan.deliverable
                or plan.route_choice is not None
                or len(records) != op
                or any(s.operation != op for s in steps)
            ):
                raise ActionSequenceIntegrityError(
                    "a held fall is one operation after the proposals of a ready "
                    "sequence, once"
                )
            plan.fall = fall
            plan.fell = True
            reads = json.loads(row.reads_json)
            if discovery is not None and reads.get("discovery") is None:
                # #261: the save rests on the story its aura scan read (as
                # ``PreparedTurn.reads`` stores it); the checkpoint re-reads it.
                reads["discovery"] = json.loads(_dump(sorted(discovery[1])))
                row.reads_json = _dump(reads)
            row.status = ActionResolutionStatus.ACTIVE.value
            self._commit_run(
                session,
                row,
                plan,
                records=records,
                steps=steps,
                pause=pause,
                projected=None,
                claimed=True,
                # Delivered before the Sojourner answers it (15b-50).
                answered=True,
            )
            if not plan.narrate:
                raise ActionSequenceIntegrityError("a held fall asks the Sojourner")
            return revision + 1, _pending_announcement(session, row)

    def complete(self, session: Session, delivery: Delivery, turn_id: UUID) -> None:
        """Inside the delivery transaction: the final ``rpg_roll_audit`` rows
        from the roll events alone (Final Audit Projection), and the sequence
        completed by compare-and-swap. Rolls back with the Turn."""
        from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

        result = session.execute(
            sa.update(ActionResolutionSequenceORM)
            .where(
                ActionResolutionSequenceORM.sequence_id
                == str(delivery.bundle.sequence_id),
                ActionResolutionSequenceORM.status
                == ActionResolutionStatus.READY_FOR_NARRATION.value,
                ActionResolutionSequenceORM.revision == delivery.revision,
            )
            .values(
                status=ActionResolutionStatus.COMPLETED.value,
                revision=delivery.revision + 1,
                updated_at=_now(),
            )
        )
        if result.rowcount != 1:  # type: ignore[attr-defined]
            raise ActionSequenceAlreadyCompletedError(
                f"sequence {delivery.bundle.sequence_id} was narrated concurrently"
            )
        mark = delivery.delivered_through
        for audit in audit_rows(
            tuple(e for e in delivery.events if mark is None or e.event_order > mark),
            turn_id,
        ):
            session.add(audit)
        session.flush()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _pending(self, session: Session, request_id: UUID) -> tuple[Any, Any]:
        from afterworlds.persistence.orm.rpg import (
            ActionResolutionSequenceORM,
            PendingRollRequestORM,
        )

        pending = session.get(PendingRollRequestORM, str(request_id))
        if pending is None or pending.instruction_snapshot_json is None:
            raise PendingRollNotFoundError(f"pending roll {request_id} not found")
        if pending.status != "pending":
            raise PendingRollAlreadyConsumedError(
                f"pending roll {request_id} is {pending.status}"
            )
        if pending.visibility != RollVisibility.PLAYER.value:
            raise PendingRollNotPlayerVisibleError(
                f"pending roll {request_id} is not the player's"
            )
        row = session.get(ActionResolutionSequenceORM, pending.sequence_id)
        if (
            row is None
            or row.status != ActionResolutionStatus.ACTIVE.value
            or row.current_pending_roll_request_id != str(request_id)
        ):
            raise ActionSequenceStateConflictError(
                f"pending roll {request_id} is not its sequence's pending interaction"
            )
        return pending, row

    def _read(
        self,
        story_id: UUID,
        character_id: UUID,
        plan: _Plan,
        reads: dict[str, Any],
    ) -> PreparedTurn:
        """Reload and re-check the turn before any die; refuse when what the
        sequence rests on has moved (typed, nothing changed)."""
        _, sheet = self._sheet(story_id)
        if sheet.sheet_id != character_id:
            raise ActionSequenceStateConflictError(
                "the story's acting character is not the sequence's"
            )
        try:
            prepared = self._adjudication.prepare_turn(
                story_id,
                sheet,
                list(plan.proposals),
                delivered=plan.delivered,
                ready_check=_ready_checked_before,
            )
        except AdjudicationPassError as exc:
            raise ActionSequenceStateConflictError(
                f"the sequence's operations no longer pass their checks: {exc}"
            ) from exc
        if (
            plan.fall is not None
            and reads.get("coordination") is not None
            and prepared.coordination is None
        ):
            # CRD Issue 15d (#231 M1): a fall in an encounter rests on the
            # coordination its Turn left (Slow Fall's Reaction); a fall has
            # no proposal that would read it, so it is read here, rechecked
            # before any die (_recheck) and committed against on delivery.
            from dataclasses import replace

            from afterworlds.services.dnd5e_state import coordination

            with self._factory() as session:
                prepared = replace(
                    prepared, coordination=coordination.read(session, story_id)
                )
        if (
            plan.fall is not None
            and reads.get("discovery") is not None
            and prepared.discovery is None
        ):
            # #261: likewise the story its holder scans read absent (an aura
            # holder, a Sphinx of Wonder), compared here before any die and
            # rechecked at delivery. A sequence stored without it reads none.
            from dataclasses import replace

            from afterworlds.services.dnd5e_state.turn import story_revisions

            with self._factory() as session:
                prepared = replace(
                    prepared, discovery=(story_id, story_revisions(session, story_id))
                )
        # Compared canonically: the stored reads are JSON (tuples are lists).
        if json.loads(_dump(prepared.reads())) != reads:
            raise ActionSequenceStateConflictError(
                "a subject, its holdings, the turn coordination or the story "
                "changed after the sequence read them"
            )
        return prepared

    @staticmethod
    def _resumed_scene(
        session: Session, row: Any, plan: _Plan, prepared: PreparedTurn
    ) -> tuple[Any, int] | None:
        """#231 M2 (15b-50 note): the map a replay judges each turn end on
        in operation order, before the operations after it: the story's
        active map, read only, where the Sojourner's move did not pause
        (``resolve_turn`` skips an end a move came before), and its
        revision, which the replay pins for the delivery to recheck when it
        newly judges an end. ``None`` with no map or a paused move: the
        delivery judges those ends (orchestrator ``_shared_ends``)."""
        if plan.continuation is not None or not any(
            p.operation == "end_turn" for p in plan.proposals
        ):
            return None
        from afterworlds.mapper import store
        from afterworlds.pipeline.rpg import shared_space

        found = store.active_scene(session, UUID(row.story_id))
        if found is None:
            return None
        record, revision = found
        stored = prepared.coordination
        known = shared_space.remembered(
            [
                *(() if stored is None else stored.document.sizes),
                *(s for p in plan.proposals for s in p.bystander_sizes),
            ],
            record.map_id,
            revision.snapshot,
        )
        scene = shared_space.Scene(revision.snapshot, {}, {}, {}, known, resumed=True)
        return scene, revision.revision

    def _replay(
        self,
        session: Session,
        row: Any,
        plan: _Plan,
        accept: AcceptedRoll | AcceptedDecision | None,
        prepared: PreparedTurn,
    ) -> _Run:
        from afterworlds.persistence.orm.rpg import ActionResolutionEventORM

        events = [
            _event_from(e)
            for e in session.execute(
                sa.select(ActionResolutionEventORM)
                .where(ActionResolutionEventORM.sequence_id == row.sequence_id)
                .order_by(ActionResolutionEventORM.event_order)
            ).scalars()
        ]
        rolls: dict[int, list[AcceptedRoll]] = {}
        decisions: dict[int, list[AcceptedDecision]] = {}
        for event in events:
            provenance = json.loads(event.mechanical_provenance)
            if isinstance(event.payload, RollEventPayload):
                op = event.payload.instruction_snapshot.operation_index
                rolls.setdefault(op, []).append(_accepted_roll(event))
            elif isinstance(event.payload, MechanicalDecisionEventPayload):
                op, index = provenance["operation_index"], provenance["decision_index"]
                decisions.setdefault(op, []).append(
                    AcceptedDecision(
                        event.payload.decision_snapshot,
                        event.payload.accepted_decision_option_id,
                        op,
                        index,
                        contest_resolution=event.payload.contest_resolution,
                    )
                )
        records = _records(row.records_json)
        dice = SequenceDice(
            backend=self._dice,
            sequence_id=UUID(row.sequence_id),
            actor=("character", row.character_id),
            player_rolls=plan.player_rolls,
            rolls=rolls,
            decisions=decisions,
            accept=accept,
            revisions=dict(plan.revisions),
            # A GameMaster's question pauses the sequence for its delivery
            # Turn (GameMasterDecisionRequired); none is asked here (15b-20).
            gamemaster=True,
            # #231 M2 (A-41): a companion's choice is the GameMaster's on
            # resume too, served from the ledger or asked at delivery.
            gamemaster_runs=prepared.gamemaster_runs(),
            # The operations already resolved are not re-run, so their takes
            # are read back: a holder's one Reaction stays spent (#231 M1).
            _reacted={
                (r.kind, str(r.subject_id))
                for rec in records
                for r in rec.reactions_taken
            },
        )
        pause: PlayerInputRequired | None = None
        resumed = self._resumed_scene(session, row, plan, prepared)
        judged_from = len(records)
        try:
            if plan.route_choice is not None:
                # Issue #211 (15b-47): the route is the Sojourner's to choose
                # before anything that depends on it resolves.
                with dice.operation(len(plan.proposals), False):
                    dice.decide(route_decision(plan.route_choice, dice.actor))
            self._adjudication.resolve_turn(
                prepared,
                plan.gm_cheating,
                dice,
                records,
                delivered=plan.delivered,
                unreached=frozenset(plan.unreached),
                ends=_ends(plan.continuation),
                unpushable=plan.unpushable,
                aloft=frozenset(plan.continuation.aloft if plan.continuation else ()),
                shared=None if resumed is None else resumed[0],
            )
            if plan.fall is not None and len(records) == len(plan.proposals):
                # CRD Issue 15d: the fall, on the mover as it now stands; its
                # die, choice and save are served from the ledger.
                from afterworlds.pipeline.rpg.falls import fall_from, fall_operation

                fall_op = len(plan.proposals)
                rerolls.bind(dice, prepared.sheet, prepared.subjects)
                with dice.operation(fall_op, False):
                    record, _ = fall_operation(
                        fall_from(plan.fall),
                        prepared.sheet,
                        dice,
                        gm_cheating=plan.gm_cheating,
                        coordination=(
                            None
                            if prepared.coordination is None
                            else prepared.coordination.document
                        ),
                    )
                records.append(_with_spent(record, dice, fall_op))
        except PlayerInputRequired as exc:
            pause = exc
        except (AdjudicationPassError, AdjudicationRefusal) as exc:
            raise ActionSequenceIntegrityError(
                f"the sequence's resolution failed: {exc}"
            ) from exc
        from afterworlds.pipeline.rpg import shared_space

        if resumed is not None and any(
            shared_space.ends_turn(r) and shared_space.judged(r)
            for r in records[judged_from:]
        ):
            # Pinned only by a replay that judged an end on it, pause or not.
            plan.judged_on = resumed[1]
        if dice.accept is not None:
            raise ActionSequenceIntegrityError(
                "the submission was not reached by the sequence's resolution"
            )
        dice.unclaimed(paused=pause is not None)
        return _Run(prepared, records, dice.new_steps, pause)

    def _advance(
        self,
        sequence_id: UUID,
        expected_revision: int,
        *,
        accept: AcceptedRoll | AcceptedDecision | None = None,
        plan: _Plan | None = None,
        consume: tuple[UUID, int] | None = None,
        adjustment: tuple[UUID, RollInstructionSnapshot, str] | None = None,
        gamemaster: bool = False,
    ) -> ActionResolutionAdvanceResult:
        """Accept one submission in one intermediate transaction, or nothing.

        The turn is first prepared again, dice-free, through the adjudication
        service's own readers (their sessions, never this transaction's). The
        transaction then claims the sequence: a compare-and-swap of the
        revision the submission was validated against (and, for a roll, the
        conditional consume of the pending request). That takes SQLite's write
        lock, so a concurrent or stale submission fails here, before any die.
        Every read the preparation rests on (subjects, holdings, discovery,
        coordination) is then rechecked, so state that moved after the
        preparation also refuses before any die. Only then is the sequence
        resolved again, and any backend (AI or hidden) die it needs, such as a
        contest counterpart's, is drawn inside this same transaction (ADR-015b
        Group 17); its events and the advancement commit with it. Any failure
        rolls everything back, those dice included: they never become
        authority. No provider is called and nothing is
        settled."""
        from afterworlds.persistence.orm.rpg import (
            ActionResolutionSequenceORM,
            PendingRollRequestORM,
        )

        with self._factory() as session:
            read = session.get(ActionResolutionSequenceORM, str(sequence_id))
            if read is None or read.revision != expected_revision:
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} advanced concurrently"
                )
            stored = _Plan.load(read.plan_json)
            if stored.deliverable and not (gamemaster and stored.gamemaster):
                # Issue #211 M2b3: the pause is narrated before it is answered;
                # #231 M1: the GameMaster's question is its delivery Turn's.
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} has a Turn to deliver before its "
                    "next answer"
                )
            plan = plan or _Plan.load(read.plan_json)
            ids = (UUID(read.story_id), UUID(read.character_id))
            reads = json.loads(read.reads_json)
        # Outside the write transaction: the readers may record what they
        # resolve (binding retention) in their own sessions. The claim below
        # proves the plan and reads are still the ones prepared here.
        prepared = self._read(*ids, plan, reads)
        with self._factory() as session, session.begin():
            claimed = session.execute(
                sa.update(ActionResolutionSequenceORM)
                .where(
                    ActionResolutionSequenceORM.sequence_id == str(sequence_id),
                    ActionResolutionSequenceORM.revision == expected_revision,
                    ActionResolutionSequenceORM.status
                    == ActionResolutionStatus.ACTIVE.value,
                )
                .values(revision=expected_revision + 1)
            )
            if claimed.rowcount != 1:  # type: ignore[attr-defined]
                raise ActionSequenceStateConflictError(
                    f"sequence {sequence_id} advanced concurrently"
                )
            if consume is not None:
                request_id, revision = consume
                updated = session.execute(
                    sa.update(PendingRollRequestORM)
                    .where(
                        PendingRollRequestORM.request_id == str(request_id),
                        PendingRollRequestORM.status == "pending",
                        PendingRollRequestORM.instruction_revision == revision,
                    )
                    .values(status="consumed")
                )
                if updated.rowcount != 1:  # type: ignore[attr-defined]
                    raise PendingRollAlreadyConsumedError(
                        f"pending roll {request_id} was consumed concurrently"
                    )
            # Before any die: every read the preparation rests on is still
            # current. State that moved after preparation refuses here, with
            # no draw; holding the write lock, nothing moves after it.
            _recheck(session, prepared)
            row = session.get(ActionResolutionSequenceORM, str(sequence_id))
            assert row is not None
            run = self._replay(session, row, plan, accept, prepared)
            if adjustment is not None:
                request_id, before, option_id = adjustment
                revised = run.pause.roll if run.pause is not None else None
                if not (
                    isinstance(revised, RollInstructionSnapshot)
                    and revised.instruction_id == before.instruction_id
                    and revised.instruction_revision == before.instruction_revision + 1
                    and not run.steps
                ):
                    raise ActionAdjustmentIneligibleError(
                        f"{option_id!r} does not yield a revision of the pending roll"
                    )
                updated = session.execute(
                    sa.update(PendingRollRequestORM)
                    .where(
                        PendingRollRequestORM.request_id == str(request_id),
                        PendingRollRequestORM.status == "pending",
                        PendingRollRequestORM.instruction_revision
                        == before.instruction_revision,
                    )
                    .values(
                        instruction_revision=revised.instruction_revision,
                        instruction_snapshot_json=revised.model_dump_json(),
                    )
                )
                if updated.rowcount != 1:  # type: ignore[attr-defined]
                    raise PendingRollRevisionMismatchError(
                        f"pending roll {request_id} changed concurrently"
                    )
                _append(
                    session,
                    row,
                    ResolvedStepKind.ADJUSTMENT,
                    revised.step_id,
                    AdjustmentEventPayload(
                        resulting_instruction_snapshot=revised,
                        accepted_adjustment_option_id=option_id,
                    ),
                    {"operation_index": revised.operation_index},
                    [],
                )
            self._commit_run(
                session,
                row,
                plan,
                records=run.records,
                steps=run.steps,
                pause=run.pause,
                projected=run.prepared,
                adjusted=adjustment is not None,
                claimed=True,
                answered=gamemaster,
            )
            return self._advance_result(session, row)

    def _commit_run(
        self,
        session: Session,
        row: Any,
        plan: _Plan,
        *,
        records: list[ResolvedAdjudicationRecord],
        steps: list[NewStep],
        pause: PlayerInputRequired | None,
        projected: PreparedTurn | None,
        adjusted: bool = False,
        claimed: bool = False,
        answered: bool = False,
        extra: tuple[tuple[int, ResolvedAdjudicationRecord], ...] = (),
    ) -> None:
        """Write the run's steps as events (each carrying the records of the
        operations its acceptance completed) and advance the sequence.
        *answered*: the run took the GameMaster's answer, so a pause for the
        Sojourner it reaches is delivered before they answer it (15b-50).
        *extra*: completed operations outside *records*' positions (#231 M2:
        a landed fall, the operation after the proposals)."""
        from afterworlds.persistence.orm.rpg import PendingRollRequestORM

        done = _records(row.records_json)
        queue = [
            (int(i), ResolvedAdjudicationRecord.model_validate(r))
            for i, r in json.loads(row.unattached_json)
        ]
        queue += [(i, r) for i, r in enumerate(records) if i >= len(done)]
        queue += list(extra)
        attached: list[list[tuple[int, ResolvedAdjudicationRecord]]] = [
            [] for _ in steps
        ]
        if steps:
            for index, record in queue:
                earlier = [k for k, s in enumerate(steps) if s.operation <= index]
                attached[earlier[-1] if earlier else 0].append((index, record))
            queue = []
        for step, mine in zip(steps, attached, strict=True):
            effects = [
                e.model_dump(mode="json") for _, r in mine for e in r.sheet_effects
            ]
            provenance: dict[str, Any] = {
                "records": [
                    {"operation_index": i, "record": r.model_dump(mode="json")}
                    for i, r in mine
                ]
            }
            if step.roll is not None:
                snapshot = step.roll.snapshot
                provenance["operation_index"] = snapshot.operation_index
                provenance["die_index"] = snapshot.die_index
                _append(
                    session,
                    row,
                    step.roll.kind,
                    snapshot.step_id,
                    _roll_payload(step.roll, plan.gm_cheating),
                    provenance,
                    effects,
                )
            else:
                decision = step.decision
                assert decision is not None
                provenance["operation_index"] = decision.operation
                provenance["decision_index"] = decision.index
                _append(
                    session,
                    row,
                    ResolvedStepKind.MECHANICAL_DECISION,
                    decision.snapshot.step_id,
                    MechanicalDecisionEventPayload(
                        decision_snapshot=decision.snapshot,
                        accepted_decision_option_id=decision.option_id,
                        contest_resolution=decision.contest_resolution,
                    ),
                    provenance,
                    effects,
                )
        row.records_json = _dump_records(records)
        row.unattached_json = _dump([[i, r.model_dump(mode="json")] for i, r in queue])
        # A delivery checkpoint already applied the first ``plan.delivered``
        # operations to the live state the run read (ADR-015b 15b-50): they
        # are neither provisional nor projected again.
        ahead = records[plan.delivered :]
        row.provisional_effects_json = _dump(
            [e.model_dump(mode="json") for r in ahead for e in r.sheet_effects]
        )
        if projected is not None:
            row.projected_state_json = _dump(_projected(projected, ahead))
        row.resolved_steps_json = _dump(
            [
                s.model_dump(mode="json")
                for s in (
                    _step(e, i) for i, e in enumerate(_events(session, row), start=1)
                )
            ]
        )
        plan.pending_decision = None
        plan.due = _due(plan, records, pause) if claimed else None
        plan.gamemaster = None
        plan.narrate = (
            answered
            and pause is not None
            and not isinstance(pause, GameMasterDecisionRequired)
        )
        row.current_pending_roll_request_id = None
        row.current_decision_request_id = None
        row.current_decision_snapshot_json = None
        if pause is None:
            row.status = ActionResolutionStatus.READY_FOR_NARRATION.value
            row.current_interaction_kind = SequenceInteractionKind.NONE.value
        elif isinstance(pause, GameMasterDecisionRequired):
            # #231 M1: the GameMaster's question, for the delivery Turn; the
            # Sojourner's columns stay empty, so nothing offers or shows it.
            if plan.continuation is not None or pause.question is None:
                raise ActionSequenceIntegrityError(
                    "a GameMaster's question reached a paused move or carries no "
                    "facts, which the preflight holds"
                )
            assert pause.decision is not None  # noqa: S101 - decide_gm sets it
            gm_snapshot: MechanicalDecisionSnapshot = pause.decision[0]
            row.current_interaction_kind = SequenceInteractionKind.NONE.value
            plan.gamemaster = {
                "snapshot": gm_snapshot.model_dump(mode="json"),
                "operation": int(pause.decision[1]),
                "index": int(pause.decision[2]),
                "question": pause.question,
            }
        elif isinstance(pause.roll, RollInstructionSnapshot):
            snapshot = pause.roll
            row.current_interaction_kind = SequenceInteractionKind.ROLL.value
            existing = session.execute(
                sa.select(PendingRollRequestORM).where(
                    PendingRollRequestORM.sequence_id == row.sequence_id,
                    PendingRollRequestORM.instruction_id
                    == str(snapshot.instruction_id),
                    PendingRollRequestORM.status == "pending",
                )
            ).scalar_one_or_none()
            if existing is None:
                if adjusted:
                    raise ActionSequenceIntegrityError(
                        "an adjusted roll lost its request"
                    )
                existing = PendingRollRequestORM(
                    request_id=str(uuid4()),
                    story_id=row.story_id,
                    session_id=row.session_id,
                    character_id=row.character_id,
                    originating_turn_id=row.originating_turn_id,
                    visibility=RollVisibility.PLAYER.value,
                    source_proposal_ref=(
                        f"{row.sequence_id}/{snapshot.operation_index}/"
                        f"{snapshot.die_index}"
                    ),
                    status="pending",
                    created_at=_now(),
                    schema_version=2,
                    sequence_id=row.sequence_id,
                    step_id=str(snapshot.step_id),
                    instruction_id=str(snapshot.instruction_id),
                    instruction_revision=snapshot.instruction_revision,
                    instruction_schema_version=snapshot.schema_version,
                    instruction_snapshot_json=snapshot.model_dump_json(),
                )
                session.add(existing)
            elif existing.instruction_snapshot_json != snapshot.model_dump_json():
                raise ActionSequenceIntegrityError(
                    "the pending roll's stored instruction is not reproduced"
                )
            row.current_pending_roll_request_id = existing.request_id
            plan.revisions[f"{snapshot.operation_index}:{snapshot.die_index}"] = (
                snapshot.instruction_revision
            )
        else:
            assert pause.decision is not None
            snapshot_d: MechanicalDecisionSnapshot = pause.decision[0]
            op, index = int(pause.decision[1]), int(pause.decision[2])
            row.current_interaction_kind = SequenceInteractionKind.DECISION.value
            row.current_decision_request_id = str(snapshot_d.decision_id)
            row.current_decision_snapshot_json = snapshot_d.model_dump_json()
            plan.pending_decision = (op, index)
        row.plan_json = plan.dump()
        if not claimed:  # an advancement already moved it when it claimed
            row.revision += 1
        row.updated_at = _now()
        session.flush()

    def _advance_result(
        self, session: Session, row: Any
    ) -> ActionResolutionAdvanceResult:
        from afterworlds.persistence.orm.rpg import PendingRollRequestORM

        sequence_id = UUID(row.sequence_id)
        if (
            row.status == ActionResolutionStatus.READY_FOR_NARRATION.value
            or _Plan.load(row.plan_json).deliverable
        ):
            # A resumed move's later pause is delivered before the Sojourner
            # answers it (issue #211 M2b3): its Turn is the next step.
            return ActionResolutionAdvanceResult(
                sequence_id=sequence_id,
                interaction_phase=RpgInteractionPhase.READY_FOR_NARRATION,
            )
        # Only the Sojourner's own steps count: a backend die or a
        # GameMaster's answer (#231 M1) is never told by the step number.
        step_index = 1 + sum(
            1
            for e in _events(session, row)
            if e.kind == ResolvedStepKind.PLAYER_ROLL
            or (
                isinstance(e.payload, MechanicalDecisionEventPayload)
                and e.payload.decision_snapshot.chooser == "sojourner"
            )
        )
        if row.current_interaction_kind == SequenceInteractionKind.DECISION.value:
            assert row.current_decision_snapshot_json is not None
            snapshot = MechanicalDecisionSnapshot.model_validate_json(
                row.current_decision_snapshot_json
            )
            return ActionResolutionAdvanceResult(
                sequence_id=sequence_id,
                interaction_phase=RpgInteractionPhase.PENDING_MECHANICAL_DECISION,
                pending_decision=decision_view(snapshot),
            )
        pending = session.get(
            PendingRollRequestORM, row.current_pending_roll_request_id
        )
        assert pending is not None and pending.instruction_snapshot_json is not None
        roll = RollInstructionSnapshot.model_validate_json(
            pending.instruction_snapshot_json
        )
        plan = _Plan.load(row.plan_json)
        known = (
            step_index
            if len(plan.proposals) == 1 and roll.purpose in _ONE_DIE
            else None
        )
        return ActionResolutionAdvanceResult(
            sequence_id=sequence_id,
            interaction_phase=RpgInteractionPhase.PENDING_ROLL,
            pending_roll=roll_view(
                roll,
                UUID(pending.request_id),
                step_index=step_index,
                known_step_count=known,
            ),
        )


# ---------------------------------------------------------------------------
# Validation (stored snapshot only)
# ---------------------------------------------------------------------------


def _validate_roll(
    snapshot: RollInstructionSnapshot,
    submission: RawPlayerRollSubmission | PhysicalAggregateRollSubmission,
) -> AcceptedRoll:
    """Validate *submission* against the stored *snapshot* alone and derive
    the dice it yields (#127 Validation 3–8). Raises a typed error and
    changes nothing on any mismatch."""
    if isinstance(submission, PhysicalAggregateRollSubmission):
        if raw_values_required(snapshot):
            # A post-roll reroll chooses among the pool's faces (ADR-015b
            # Group 3 post-roll amendment): report each die.
            raise PendingRollInvalidAggregateError(
                "this roll can be rerolled after rolling; report each die's face"
            )
        low, high = dice_engine.aggregate_range(snapshot)
        if not low <= submission.reported_aggregate <= high:
            raise PendingRollInvalidAggregateError(
                f"a reported total of {submission.reported_aggregate} is outside "
                f"[{low}, {high}]"
            )
        return AcceptedRoll(
            snapshot=snapshot,
            result=DiceResult(
                expression=snapshot.display_expression,
                raw_rolls=(),
                chosen=submission.reported_aggregate
                - dice_engine.modifier_total(snapshot, visible=True),
            ),
            kind=ResolvedStepKind.PLAYER_ROLL,
            pending_roll_request_id=submission.pending_roll_request_id,
            reported_aggregate=submission.reported_aggregate,
            source=RollSubmissionSource.PHYSICAL_SELF_REPORT.value,
        )
    expected = {t.term_id: t for t in snapshot.terms}
    submitted = [r.term_id for r in submission.term_results]
    if len(submitted) != len(set(submitted)) or set(submitted) != set(expected):
        raise PendingRollTermMismatchError(
            "each of the instruction's terms is submitted exactly once"
        )
    values: dict[object, tuple[int, ...]] = {}
    for result in submission.term_results:
        term = expected[result.term_id]
        if len(result.values) != term.count:
            raise PendingRollInvalidValueError(
                f"term {term.term_id} takes {term.count} value(s), got "
                f"{len(result.values)}"
            )
        if any(type(v) is not int or not 1 <= v <= term.sides for v in result.values):
            raise PendingRollInvalidValueError(
                f"term {term.term_id} takes integers from 1 to {term.sides}"
            )
        values[result.term_id] = tuple(result.values)
    derived = dice_engine.derive(snapshot, values)
    return AcceptedRoll(
        snapshot=snapshot,
        result=DiceResult(
            expression=snapshot.display_expression,
            raw_rolls=tuple(v for d in derived for v in d.values),
            chosen=sum(d.contribution_applied_subtotal for d in derived),
        ),
        kind=ResolvedStepKind.PLAYER_ROLL,
        pending_roll_request_id=submission.pending_roll_request_id,
        raw_values={str(d.term_id): list(d.values) for d in derived},
        source=submission.source,
    )


def _adjusted(plan: _Plan, snapshot: RollInstructionSnapshot, option_id: str) -> _Plan:
    """The sequence's plan with a pre-roll option applied to the operation it
    belongs to. The only admitted option is a Finesse weapon attack's choice
    of ability (``finesse_<ability>``); the same ability then serves its
    damage, since both are derived from the one selection."""
    op = snapshot.operation_index
    proposal = plan.proposals[op]
    selection = proposal.weapon_attack
    prefix = "finesse_"
    if selection is None or not option_id.startswith(prefix):
        raise ActionAdjustmentNotAllowedError(
            f"{option_id!r} is not an adjustment this adapter executes"
        )
    proposals = list(plan.proposals)
    proposals[op] = proposal.model_copy(
        update={
            "weapon_attack": selection.model_copy(
                update={"ability": option_id.removeprefix(prefix)}
            )
        }
    )
    key = f"{op}:{snapshot.die_index}"
    return _Plan(
        proposals=proposals,
        gm_cheating=plan.gm_cheating,
        player_rolls=plan.player_rolls,
        revisions={**plan.revisions, key: snapshot.instruction_revision + 1},
        pending_decision=plan.pending_decision,
        award=plan.award,
        award_hidden=plan.award_hidden,
    )


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


def _roll_payload(roll: AcceptedRoll, gm_cheating: bool) -> RollEventPayload:
    snapshot = roll.snapshot
    hidden = dice_engine.modifier_total(snapshot, visible=False)
    if roll.reported_aggregate is not None:
        total = roll.reported_aggregate + hidden
        face = (
            total - dice_engine.modifier_total(snapshot, visible=True) - hidden
            if dice_engine.single_face(snapshot)
            else None
        )
        return RollEventPayload(
            kind=roll.kind,  # type: ignore[arg-type]
            instruction_snapshot=snapshot,
            submission_source=RollSubmissionSource(roll.source),
            pending_roll_request_id=roll.pending_roll_request_id,
            raw_input_json=None,
            aggregate_input_json=_dump({"reported_aggregate": roll.reported_aggregate}),
            derived_selections_json="[]",
            subtotal=None,
            total=total,
            outcome=dice_engine.outcome(snapshot, total, face),  # type: ignore[arg-type]
            gm_cheating_at_roll=gm_cheating,
            contest_resolution=roll.contest_resolution,
        )
    if roll.raw_values is not None:
        values: dict[object, tuple[int, ...]] = {
            UUID(k): tuple(v) for k, v in roll.raw_values.items()
        }
    else:
        # A backend die: the dice service's raw values, which must be the
        # term's whole pool and reproduce its kept total.
        term = snapshot.terms[0]
        raw = roll.result.raw_rolls
        if len(snapshot.terms) != 1 or len(raw) != term.count:
            raise ActionSequenceIntegrityError(
                f"the dice service returned {len(raw)} value(s) for {term.count}"
            )
        values = {term.term_id: tuple(raw)}
    derived = dice_engine.derive(snapshot, values)
    subtotal = sum(d.contribution_applied_subtotal for d in derived)
    if subtotal != roll.result.chosen:
        raise ActionSequenceIntegrityError(
            "the dice's kept total does not match their selection"
        )
    total = (
        subtotal
        + dice_engine.modifier_total(snapshot, visible=True)
        + dice_engine.modifier_total(snapshot, visible=False)
    )
    face = (
        derived[0].values[derived[0].selected_indices[0]]
        if dice_engine.single_face(snapshot)
        else None
    )
    return RollEventPayload(
        kind=roll.kind,  # type: ignore[arg-type]
        instruction_snapshot=snapshot,
        submission_source=RollSubmissionSource(roll.source),
        pending_roll_request_id=roll.pending_roll_request_id,
        raw_input_json=_dump(
            [{"term_id": str(d.term_id), "values": list(d.values)} for d in derived]
        ),
        aggregate_input_json=None,
        derived_selections_json=_dump([d.model_dump(mode="json") for d in derived]),
        subtotal=subtotal,
        total=total,
        outcome=dice_engine.outcome(snapshot, total, face),  # type: ignore[arg-type]
        gm_cheating_at_roll=gm_cheating,
        contest_resolution=roll.contest_resolution,
    )


def _events(session: Session, row: Any) -> list[ActionResolutionEvent]:
    from afterworlds.persistence.orm.rpg import ActionResolutionEventORM

    session.flush()
    return [
        _event_from(e)
        for e in session.execute(
            sa.select(ActionResolutionEventORM)
            .where(ActionResolutionEventORM.sequence_id == row.sequence_id)
            .order_by(ActionResolutionEventORM.event_order)
        ).scalars()
    ]


def _append(
    session: Session,
    row: Any,
    kind: ResolvedStepKind,
    step_id: UUID,
    payload: RollEventPayload | AdjustmentEventPayload | MechanicalDecisionEventPayload,
    provenance: dict[str, Any],
    effects: list[Any],
) -> None:
    """Validate and add one event (committed with the advancement)."""
    from afterworlds.persistence.orm.rpg import ActionResolutionEventORM

    session.flush()
    order = (
        session.execute(
            sa.select(sa.func.max(ActionResolutionEventORM.event_order)).where(
                ActionResolutionEventORM.sequence_id == row.sequence_id
            )
        ).scalar()
        or 0
    ) + 1
    event = ActionResolutionEvent(
        event_id=uuid4(),
        sequence_id=UUID(row.sequence_id),
        step_id=step_id,
        story_id=UUID(row.story_id),
        session_id=UUID(row.session_id),
        character_id=UUID(row.character_id),
        event_order=order,
        kind=kind,
        mechanical_provenance=_dump({"adapter": _PROVENANCE, **provenance}),
        provisional_effects_json=_dump(effects),
        created_at=datetime.now(tz=UTC),
        payload=payload,
    )
    session.add(
        ActionResolutionEventORM(
            event_id=str(event.event_id),
            sequence_id=str(event.sequence_id),
            step_id=str(event.step_id),
            story_id=str(event.story_id),
            session_id=str(event.session_id),
            character_id=str(event.character_id),
            event_order=event.event_order,
            kind=event.kind.value,
            mechanical_provenance=event.mechanical_provenance,
            provisional_effects_json=event.provisional_effects_json,
            created_at=event.created_at.isoformat(),
            payload_json=event.payload.model_dump_json(),
        )
    )
    session.flush()


def _operation_of(event: ActionResolutionEvent) -> int:
    """The operation an event belongs to, from its own provenance."""
    return int(json.loads(event.mechanical_provenance)["operation_index"])


def _covers(events: tuple[ActionResolutionEvent, ...], op: int) -> bool:
    """Whether an event carries operation *op*'s record."""
    return any(
        int(item["operation_index"]) == op
        for e in events
        for item in json.loads(e.mechanical_provenance).get("records", [])
    )


def _reads_now(
    session: Session, story_id: UUID, character_id: UUID, reads: dict[str, Any]
) -> dict[str, Any]:
    """*reads* re-read inside *session*: each subject's revision and
    holdings, the coordination and the discovery snapshot as this
    transaction now has them, after a checkpoint applied what it delivered
    (ADR-015b 15b-50). The same subjects, in the same form as
    :meth:`~.service.PreparedTurn.reads`, so the next advancement's
    preparation must reproduce it exactly; a binding never moves with an
    effect, so it is kept."""
    from afterworlds.persistence.orm.dnd5e_state import (
        Dnd5eCharacterStateORM,
        Dnd5eCreatureORM,
    )
    from afterworlds.services.dnd5e_state import coordination
    from afterworlds.services.dnd5e_state.holdings import items_held_by
    from afterworlds.services.dnd5e_state.turn import story_revisions

    def subject(kind: str, subject_id: str, old: dict[str, Any]) -> dict[str, Any]:
        creature = kind == "creature"
        if old.get("revision") == 0:
            return old  # a newcomer, not created until delivery (CRD Issue 15d)
        table: Any = Dnd5eCreatureORM if creature else Dnd5eCharacterStateORM
        key = table.creature_id if creature else table.sheet_id
        revision = session.execute(
            sa.select(table.revision).where(key == subject_id)
        ).scalar_one()
        holder = Holder(
            HolderKind.CREATURE if creature else HolderKind.CHARACTER,
            UUID(subject_id),
        )
        return {
            **old,
            "revision": int(revision),
            "items": sorted(
                [str(i.item_id), i.revision] for i in items_held_by(session, holder)
            ),
        }

    now: dict[str, Any] = {
        **reads,
        "actor": subject("character", str(character_id), reads["actor"]),
        "subjects": {
            key: subject(key.partition(":")[0], key.partition(":")[2], old)
            for key, old in reads["subjects"].items()
        },
    }
    if reads.get("coordination") is not None:
        read = coordination.read(session, story_id)
        now["coordination"] = {
            "revision": read.revision,
            "document": read.document.model_dump(mode="json"),
        }
    if reads.get("discovery") is not None:
        now["discovery"] = sorted(story_revisions(session, story_id))
    result: dict[str, Any] = json.loads(_dump(now))
    return result


def _pending_announcement(session: Session, row: Any) -> WriterAdjudicationView:
    """The Writer view of what *row*'s pause asks the Sojourner."""
    from afterworlds.persistence.orm.rpg import PendingRollRequestORM

    if row.current_interaction_kind == SequenceInteractionKind.DECISION.value:
        assert row.current_decision_snapshot_json is not None  # noqa: S101
        return announcement(
            None,
            MechanicalDecisionSnapshot.model_validate_json(
                row.current_decision_snapshot_json
            ),
        )
    pending = session.get(PendingRollRequestORM, row.current_pending_roll_request_id)
    if pending is None or pending.instruction_snapshot_json is None:
        raise ActionSequenceIntegrityError("the paused sequence asks nothing")
    return announcement(
        RollInstructionSnapshot.model_validate_json(pending.instruction_snapshot_json),
        None,
    )


def _due(
    plan: _Plan,
    records: list[ResolvedAdjudicationRecord],
    pause: PlayerInputRequired | None,
) -> str | None:
    """The trigger a resumed move paused at again, when that pause is to be
    delivered as its own Turn before the Sojourner answers it (issue #211
    M2b3, ADR-015b 15b-50): a pause at a later trigger than the last
    delivered one, or one that resolved more since. ``None`` otherwise: no
    move, a pause at another operation (narrated with the final delivery),
    or nothing new to deliver."""
    if pause is None or plan.continuation is None:
        return None
    roll = pause.roll
    if isinstance(roll, RollInstructionSnapshot):
        op = roll.operation_index
    elif pause.decision is not None:
        op = int(pause.decision[1])
    else:
        return None
    if not 0 <= op < len(plan.proposals):
        return None
    trigger = plan.proposals[op].reaction_to
    if trigger is None:
        return None
    if trigger == plan.continuation.paused_by and len(records) <= plan.delivered:
        return None
    return trigger


def _kept(events: tuple[ActionResolutionEvent, ...]) -> frozenset[int]:
    """The operations after which the Sojourner chose to keep moving: the
    answers to "keep going?" (issue #211 M2b2), each recorded on the
    operation whose hit asked it."""
    kept = set()
    for event in events:
        payload = event.payload
        if not isinstance(payload, MechanicalDecisionEventPayload):
            continue
        if payload.decision_snapshot.source_rule_refs != (reactions.KEEP_GOING_SOURCE,):
            continue
        if payload.accepted_decision_option_id == reactions.KEEP_GOING:
            kept.add(int(json.loads(event.mechanical_provenance)["operation_index"]))
    return frozenset(kept)


def _ledger_records(
    events: tuple[ActionResolutionEvent, ...], count: int
) -> tuple[ResolvedAdjudicationRecord, ...]:
    """Every operation's record, from the events that completed them, in
    operation order; incomplete or duplicated coverage is an integrity
    failure, never patched."""
    found: dict[int, ResolvedAdjudicationRecord] = {}
    for event in events:
        for item in json.loads(event.mechanical_provenance).get("records", []):
            index = int(item["operation_index"])
            if index in found:
                raise ActionSequenceIntegrityError(f"operation {index} completed twice")
            found[index] = ResolvedAdjudicationRecord.model_validate(item["record"])
    if sorted(found) != list(range(count)):
        raise ActionSequenceIntegrityError(
            "the event ledger does not complete every operation of the sequence"
        )
    return tuple(found[i] for i in range(count))


def _check_contests(
    events: tuple[ActionResolutionEvent, ...],
    records: tuple[ResolvedAdjudicationRecord, ...],
) -> None:
    """Every contest's one resolution: stored on its completing event, what
    its two immutable participant events reproduce (step identities
    included), and the very one its record carries (ADR-015b Group 17). A
    mismatch or a competing copy is an integrity failure, never patched."""
    from afterworlds.pipeline.rpg.contests import compare

    pairs: dict[UUID, list[ActionResolutionEvent]] = {}
    for event in events:
        payload = event.payload
        if (
            isinstance(payload, RollEventPayload)
            and payload.instruction_snapshot.contest
        ):
            pairs.setdefault(
                payload.instruction_snapshot.contest.contest_id, []
            ).append(event)
    carried = _carriers(events)
    at = {e.step_id: i for i, e in enumerate(events)}
    for contest_id, pair in pairs.items():
        if len(pair) != 2:
            raise ActionSequenceIntegrityError(f"contest {contest_id} is incomplete")
        first, second = (e.payload for e in pair)
        assert isinstance(first, RollEventPayload)
        assert isinstance(second, RollEventPayload)
        link = first.instruction_snapshot.contest
        assert link is not None
        # Each total as it stood when compared: after its rerolls, with the
        # Reactions that answered it (steps.SequenceDice._reactions).
        recomputed = compare(
            contest_id,
            (
                first.instruction_snapshot.roller,
                pair[0].step_id,
                _final(pair[0], events)
                + _answered_bonus(events, at[pair[0].step_id], records),
            ),
            (
                second.instruction_snapshot.roller,
                pair[1].step_id,
                _final(pair[1], events)
                + _answered_bonus(events, at[pair[1].step_id], records),
            ),
            link.certificate,
        )
        # One resolution, on the step that completed the contest (checked by
        # _carriers): the second participant's die, its reroll, or the
        # decision keeping it.
        if carried.get(contest_id) != recomputed:
            raise ActionSequenceIntegrityError(
                f"contest {contest_id}'s resolution is not reproduced by its events"
            )
    for record in records:
        copy = record.contest_resolution
        if copy is not None and carried.get(copy.contest_id) != copy:
            raise ActionSequenceIntegrityError(
                f"contest {copy.contest_id}'s record disagrees with its "
                "completing event"
            )


_POST_ROLL_REFS = frozenset({rerolls.LUCK_REF, rerolls.HEROIC_REF, rerolls.ONE_DIE_REF})


def _carriers(
    events: tuple[ActionResolutionEvent, ...],
) -> dict[UUID, ContestResolution]:
    """Each contest's one carried resolution, checked to ride on the step
    that completed it (ADR-015b Group 17; Group 3 post-roll amendment; #231
    M1): the second participant's die, or the last of the rerolls and
    post-roll questions that follow that die at once, a question only when
    it kept the die, or else the last Reaction answer on that die
    (:func:`_settled`). It names that die as its second participant. An
    orphan, moved, duplicated or mislinked copy is an integrity failure,
    never patched."""
    completing: dict[UUID, tuple[int, UUID]] = {}
    for at, event in enumerate(events):
        payload = event.payload
        if not isinstance(payload, RollEventPayload):
            continue
        link = payload.instruction_snapshot.contest
        if link is None or link.counterpart_instruction is not None:
            continue  # not a contest's second participant
        end, answers = _settled(events, at)
        if answers:
            # Asked only once its rerolls settled: the last answer completes.
            completing[link.contest_id] = (answers[-1], event.step_id)
            continue
        last = events[end].payload
        if (
            isinstance(last, MechanicalDecisionEventPayload)
            and last.accepted_decision_option_id != rerolls.KEEP
        ):
            continue  # a reroll chosen and not yet drawn completes nothing
        completing[link.contest_id] = (end, event.step_id)
    carried: dict[UUID, ContestResolution] = {}
    for at, event in enumerate(events):
        resolution = getattr(event.payload, "contest_resolution", None)
        if resolution is None:
            continue
        if completing.get(resolution.contest_id) != (
            at,
            resolution.participants[1].step_id,
        ):
            raise ActionSequenceIntegrityError(
                f"contest {resolution.contest_id}'s resolution is not carried by "
                "the step that completed it"
            )
        carried[resolution.contest_id] = resolution
    return carried


def _reaction_answer(payload: object) -> tuple[str, bool] | None:
    """``(holder id, taken)`` when *payload* answers a post-roll Reaction
    (#231 M1, ``steps.SequenceDice.react``): one holder's take, the decline
    and, where the trigger is "while holding a weapon", the inapplicable
    answer. Any other decision is not one."""
    if not isinstance(payload, MechanicalDecisionEventPayload):
        return None
    ids = {o.option_id for o in payload.decision_snapshot.options}
    takes = [i for i in ids if i.startswith("take:")]
    rest = ids - set(takes)
    if (
        len(takes) != 1
        or reaction_choices.DECLINE not in rest
        or not rest <= {reaction_choices.DECLINE, INAPPLICABLE}
    ):
        return None
    take = takes[0]
    return take.removeprefix("take:"), payload.accepted_decision_option_id == take


def _settled(
    events: tuple[ActionResolutionEvent, ...], at: int
) -> tuple[int, list[int]]:
    """Where the die at *at* settles, as ``steps.SequenceDice.roll_described``
    takes it: the last of its rerolls and post-roll questions that follow it
    at once, then the Reaction answers on the die as it then stands (asked
    only after the rerolls). Returns that last reroll step's index and the
    answers' indexes."""
    step_id = events[at].step_id
    end, answers = at, list[int]()
    for later in range(at + 1, len(events)):
        after = events[later].payload
        if not answers:
            again = isinstance(after, RollEventPayload) and (
                after.instruction_snapshot.reroll is not None
                and after.instruction_snapshot.reroll.rerolls_step_id == step_id
            )
            refs = (
                set(after.decision_snapshot.source_rule_refs)
                if isinstance(after, MechanicalDecisionEventPayload)
                else set()
            )
            if again or (refs and refs <= _POST_ROLL_REFS):
                end = later
                continue
        if _reaction_answer(after) is None:
            break
        answers.append(later)
    return end, answers


def _answered_bonus(
    events: tuple[ActionResolutionEvent, ...],
    at: int,
    records: tuple[ResolvedAdjudicationRecord, ...],
) -> int:
    """The roll bonus the Reactions taken on the contest die at *at* added
    (#231 M1). The takes are the accepted answers on that die
    (:func:`_settled`); the amounts are those its operation's record states
    for exactly those holders on that die. Answers and record disagreeing
    (a take unrecorded, a recorded take never answered, one not a roll
    bonus) is an integrity failure, never patched."""
    payload = events[at].payload
    assert isinstance(payload, RollEventPayload)  # noqa: S101 - a contest die
    snapshot = payload.instruction_snapshot
    _, answers = _settled(events, at)
    found = (_reaction_answer(events[i].payload) for i in answers)
    taken = sorted(a[0] for a in found if a is not None and a[1])
    op = snapshot.operation_index
    stated: list[dict[str, Any]] = []
    if op < len(records):
        provenance = json.loads(records[op].modifiers_json or "{}")
        stated = [
            t
            for t in provenance.get("reactions", ())
            if int(t["die"]) == snapshot.die_index
        ]
    if sorted(str(t["holder"]["id"]) for t in stated) != taken or any(
        t.get("response", "roll_bonus") != "roll_bonus" for t in stated
    ):
        raise ActionSequenceIntegrityError(
            "the Reactions taken on a contest's die are not those its record states"
        )
    return sum(int(t["added"]) for t in stated)


def _with_spent(
    record: ResolvedAdjudicationRecord, dice: object, operation: int
) -> ResolvedAdjudicationRecord:
    """*record* carrying its operation's rerolls and expenditure."""
    claimed: ResolvedAdjudicationRecord = rerolls.claim(record, dice, operation)
    return claimed


def _final(
    event: ActionResolutionEvent, events: tuple[ActionResolutionEvent, ...]
) -> int:
    """A roll's total as it stands after its post-roll rerolls: the pool
    with each reroll's die in place, in event order, and the roll's own
    modifiers (ADR-015b Group 3 post-roll amendment). Without a reroll, the
    event's own total."""
    from afterworlds.pipeline.rpg.rerolls import compose

    payload = event.payload
    assert isinstance(payload, RollEventPayload)
    again = [
        e.payload
        for e in events
        if isinstance(e.payload, RollEventPayload)
        and e.payload.instruction_snapshot.reroll is not None
        and e.payload.instruction_snapshot.reroll.rerolls_step_id == event.step_id
    ]
    if not again:
        return payload.total
    snapshot = payload.instruction_snapshot
    term = snapshot.terms[0]
    visible = dice_engine.modifier_total(snapshot, visible=True)
    hidden = dice_engine.modifier_total(snapshot, visible=False)
    if payload.raw_input_json is not None:
        values = tuple(
            v for d in json.loads(payload.derived_selections_json) for v in d["values"]
        )
    elif term.count == 1:
        values = (payload.total - visible - hidden,)
    else:
        raise ActionSequenceIntegrityError(
            "a rerolled pool was accepted without its faces"
        )
    kept = payload.total - visible - hidden
    for reroll in again:
        link = reroll.instruction_snapshot.reroll
        assert link is not None
        # The reroll's die carries no modifier: its total is its face.
        values, kept = compose(term, values, link.position, reroll.total)
    return kept + visible + hidden


def _step(event: ActionResolutionEvent, index: int) -> ResolvedSequenceStep:
    payload = event.payload
    effects = tuple(
        SheetEffect.model_validate(x)
        for x in json.loads(event.provisional_effects_json)
    )
    if isinstance(payload, RollEventPayload):
        derived = tuple(
            DerivedRollTermResult.model_validate(d)
            for d in json.loads(payload.derived_selections_json)
        )
        return ResolvedSequenceStep(
            sequence_id=event.sequence_id,
            step_id=event.step_id,
            step_index=index,
            kind=event.kind,
            instruction_snapshot=payload.instruction_snapshot,
            submission_source=payload.submission_source,
            reported_aggregate=(
                json.loads(payload.aggregate_input_json)["reported_aggregate"]
                if payload.aggregate_input_json
                else None
            ),
            raw_values_complete=payload.raw_input_json is not None,
            derived_term_results=derived,
            authoritative_total=payload.total,
            internal_outcome=payload.outcome,
            provisional_effects=effects,
        )
    if isinstance(payload, MechanicalDecisionEventPayload):
        return ResolvedSequenceStep(
            sequence_id=event.sequence_id,
            step_id=event.step_id,
            step_index=index,
            kind=event.kind,
            decision_snapshot=payload.decision_snapshot,
            accepted_option_id=payload.accepted_decision_option_id,
            provisional_effects=effects,
        )
    return ResolvedSequenceStep(
        sequence_id=event.sequence_id,
        step_id=event.step_id,
        step_index=index,
        kind=event.kind,
        instruction_snapshot=payload.resulting_instruction_snapshot,
        provisional_effects=effects,
    )


def _projected(
    prepared: PreparedTurn, records: list[ResolvedAdjudicationRecord]
) -> dict[str, Any]:
    """Each subject's state after the provisional effects so far: the
    projection later steps read, never Character Sheet authority (AC23)."""
    actor, subjects = advanced(
        prepared.sheet,
        prepared.subjects,
        tuple(e for r in records for e in r.sheet_effects),
    )

    def summary(subject: TurnSubject) -> dict[str, Any]:
        state = subject.stored.state
        return {
            "hit_points": (
                state.hit_points.model_dump(mode="json") if state.hit_points else None
            ),
            "death_state": (
                state.death_state.model_dump(mode="json") if state.death_state else None
            ),
            "conditions": sorted(c.condition.value for c in state.conditions or ()),
        }

    out = {f"character:{actor.subject_id}": summary(actor)}
    for (kind, sid), subject in sorted(subjects.items()):
        out[f"{kind}:{sid}"] = summary(subject)
    return out


def _recheck(session: Session, prepared: PreparedTurn) -> None:
    """Inside the write transaction: every subject, holding, the discovery
    snapshot and the coordination are still what the run read."""
    from afterworlds.services.dnd5e_state import coordination

    try:
        for subject in (prepared.sheet, *prepared.subjects.values()):
            creature = isinstance(subject, TurnCreature)
            if subject.stored.revision == 0:
                continue  # a newcomer, created at delivery (CRD Issue 15d)
            require_unchanged(
                session,
                subject.subject_id,
                subject.stored.revision,
                subject.stored.binding,
                kind="creature" if creature else "character",
            )
            require_holdings_unchanged(
                session,
                Holder(
                    HolderKind.CREATURE if creature else HolderKind.CHARACTER,
                    subject.subject_id,
                ),
                subject.items,
            )
        if prepared.discovery is not None:
            require_story_unchanged(session, *prepared.discovery)
        if prepared.coordination is not None:
            now = coordination.read(session, prepared.coordination.story_id)
            if now.revision != prepared.coordination.revision:
                raise StaleRevisionError("the turn coordination changed")
    except StaleRevisionError as exc:
        raise ActionSequenceStateConflictError(str(exc)) from exc


#: One take on a die: its response kind, amount, entry and source ref.
_Take = tuple[str, int, str, str]


def _reacted_dice(
    events: tuple[ActionResolutionEvent, ...],
) -> dict[tuple[int, int], tuple[_Take, ...]]:
    """Each die a Reaction answered with a take (#231 M1), by ``(operation,
    die)``, from the records the ledger's events carry (the record's
    ``reactions`` provenance). The roll event keeps the die as rolled; its
    audit row reads the take."""
    found: dict[tuple[int, int], list[_Take]] = {}
    for event in events:
        carried = json.loads(event.mechanical_provenance).get("records", ())
        for entry in carried:
            record = entry["record"]
            provenance = json.loads(record.get("modifiers_json") or "{}")
            for taken in provenance.get("reactions", ()):
                key = (int(entry["operation_index"]), int(taken["die"]))
                found.setdefault(key, []).append(
                    (
                        str(taken.get("response", "roll_bonus")),
                        int(taken["added"]),
                        str(taken["entry"]),
                        str(taken["source"]),
                    )
                )
    return {k: tuple(v) for k, v in found.items()}


def _standing(
    events: tuple[ActionResolutionEvent, ...],
    takes: dict[tuple[int, int], tuple[_Take, ...]],
) -> dict[tuple[int, int], tuple[_Take, ...]]:
    """*takes* moved to the row of the die each answered as it stood: a die
    rerolled before the Reaction (``steps._post_roll`` runs first) stands as
    its last reroll, so the take is stated there once and the replaced die's
    row keeps its facts as rolled."""
    rolled: dict[UUID, tuple[int, int]] = {}
    moved: dict[tuple[int, int], tuple[int, int]] = {}
    for event in events:
        payload = event.payload
        if not isinstance(payload, RollEventPayload):
            continue
        snapshot = payload.instruction_snapshot
        key = (snapshot.operation_index, snapshot.die_index)
        if snapshot.reroll is None:
            rolled[snapshot.step_id] = key
        elif snapshot.reroll.rerolls_step_id in rolled:
            moved[rolled[snapshot.reroll.rerolls_step_id]] = key
    return {moved.get(k, k): v for k, v in takes.items()}


def _stated(
    snapshot: RollInstructionSnapshot, takes: tuple[_Take, ...]
) -> tuple[list[dict[str, Any]], int | None]:
    """The audit row's modifiers and DC with the takes stated: a roll bonus
    is a modifier of the total, an AC bonus raises the DC (AC) it is judged
    against. So the row's total is its face plus its own modifiers, and its
    outcome follows from its own DC."""
    modifiers = [m.model_dump(mode="json") for m in snapshot.modifier_components]
    modifiers += [
        {
            "label": entry,
            "value": amount,
            "source_kind": "reaction",
            "source_reference": source,
        }
        for kind, amount, entry, source in takes
        if kind == "roll_bonus"
    ]
    raised = sum(amount for kind, amount, _, _ in takes if kind == "ac_bonus")
    dc = snapshot.dc if snapshot.dc is None or not raised else snapshot.dc + raised
    return modifiers, dc


def _as_answered(
    payload: RollEventPayload, takes: tuple[_Take, ...]
) -> tuple[int | None, Any]:
    """The roll's audited total and outcome with the Reactions that answered
    it: a roll bonus raises the total, an AC bonus the target it is judged
    against. The die and its natural outcome are unchanged."""
    if not takes or payload.total is None:
        return payload.total, payload.outcome
    snapshot = payload.instruction_snapshot
    total = payload.total + sum(a for k, a, _, _ in takes if k == "roll_bonus")
    raised = sum(a for k, a, _, _ in takes if k == "ac_bonus")
    judged = (
        snapshot
        if not raised or snapshot.dc is None
        else snapshot.model_copy(update={"dc": snapshot.dc + raised})
    )
    face = None
    if dice_engine.single_face(snapshot):
        derived = [
            DerivedRollTermResult.model_validate(d)
            for d in json.loads(payload.derived_selections_json)
        ]
        if derived:
            face = derived[0].values[derived[0].selected_indices[0]]
        else:
            face = (
                payload.total
                - dice_engine.modifier_total(snapshot, visible=True)
                - dice_engine.modifier_total(snapshot, visible=False)
            )
    return total, dice_engine.outcome(judged, total, face)


def audit_rows(events: tuple[ActionResolutionEvent, ...], turn_id: UUID) -> list[Any]:
    """The final ``rpg_roll_audit`` rows: one per roll event, every column
    from that event's envelope, payload or embedded snapshot alone (ADR-015b
    Final Audit Projection). Adjustment and decision events never produce
    one; a decision that completed a contest lends its resolution to the row
    of the die it kept."""
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM

    visibility = {
        ResolvedStepKind.PLAYER_ROLL: (RollVisibility.PLAYER.value, "player"),
        ResolvedStepKind.AI_ROLL: (RollVisibility.SHOWN.value, "ai"),
        ResolvedStepKind.HIDDEN_ROLL: (RollVisibility.HIDDEN.value, "hidden"),
    }
    _carriers(events)
    answered = _standing(events, _reacted_dice(events))
    rows: list[Any] = []
    for event in events:
        payload = event.payload
        if (
            isinstance(payload, MechanicalDecisionEventPayload)
            and payload.contest_resolution is not None
        ):
            # Keeping a die after a post-roll question completed the contest
            # (ADR-015b Group 3 amendment): _carriers proved the question
            # follows that die (or its reroll) at once, so its row carries it.
            rows[-1].contest_resolution_json = (
                payload.contest_resolution.model_dump_json()
            )
            continue
        if not isinstance(payload, RollEventPayload):
            continue
        snapshot = payload.instruction_snapshot
        complete = payload.raw_input_json is not None
        raw = (
            [
                v
                for d in json.loads(payload.derived_selections_json)
                for v in d["values"]
            ]
            if complete
            else []
        )
        shown, source = visibility[event.kind]
        takes = answered.get((snapshot.operation_index, snapshot.die_index), ())
        total, outcome = _as_answered(payload, takes)
        modifiers, dc = _stated(snapshot, takes)
        rows.append(
            RpgRollAuditORM(
                turn_id=str(turn_id),
                story_id=str(event.story_id),
                session_id=str(event.session_id),
                character_id=str(event.character_id),
                check_label=snapshot.display_label,
                visibility=shown,
                expression=snapshot.display_expression,
                raw_rolls_json=json.dumps(raw),
                modifiers_json=json.dumps(modifiers),
                total=total,
                dc=dc,
                outcome=outcome,
                source=source,
                gm_cheating_at_roll=payload.gm_cheating_at_roll,
                sheet_effects_json=event.provisional_effects_json,
                created_at=event.created_at.isoformat(),
                sequence_id=str(event.sequence_id),
                step_id=str(event.step_id),
                pending_roll_request_id=(
                    str(payload.pending_roll_request_id)
                    if payload.pending_roll_request_id
                    else None
                ),
                instruction_id=str(snapshot.instruction_id),
                instruction_revision=snapshot.instruction_revision,
                instruction_schema_version=snapshot.schema_version,
                instruction_snapshot_json=snapshot.model_dump_json(),
                submission_source=payload.submission_source.value,
                raw_values_complete=complete,
                contest_resolution_json=(
                    payload.contest_resolution.model_dump_json()
                    if payload.contest_resolution
                    else None
                ),
            )
        )
    return rows
