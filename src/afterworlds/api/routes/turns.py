"""POST /api/stories/{story_id}/turns -- turn submission (Binding Decisions 3-8).

Thin handler: acquire the per-story lock (non-blocking) -> run the gate ->
access-path selection -> orchestrate -> settle sequence in a worker thread
(so a slow/blocking turn on one story never serializes requests for other
stories against the single asyncio event loop) -> release the lock in a
``finally`` on every path.

POST .../rpg/sequences/{sequence_id}/resume (CRD Issue 15b) is the same flow
with the orchestrator's RPG resume entry in place of ``orchestrate_turn``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from afterworlds.api.access_path import (
    probe_byok_readiness,
    probe_held_correction,
    probe_ooc_error,
    select_access_path,
)
from afterworlds.api.deps import (
    AdmittedWorkerRoute,
    get_byok_readiness_provider,
    get_orchestrator,
    get_rpg_actions,
    get_session,
    get_sojourner_id,
    get_story_lock,
    run_under_story_lock,
)
from afterworlds.api.dto import (
    BeginStoryResponse,
    MovePathDTO,
    ProviderRefusalSummaryDTO,
    TranscriptResponse,
    TranscriptTurnDTO,
    TurnSubmissionRequest,
    TurnSubmissionResponse,
)
from afterworlds.api.errors import API_ERROR_RESPONSES, ApiErrorCode, ApiErrorResponse
from afterworlds.api.rpg_actions import RpgActions, raise_for_action_sequence_error
from afterworlds.api.scene import drawn_route, precheck_route
from afterworlds.api.story_bootstrap import (
    branching_configuration_problems,
    derive_writing_turn_request,
    ensure_story_turn_anchor_node,
    require_released_mode,
)
from afterworlds.api.visible_state import build_visible_state
from afterworlds.entitlement.enums import HostedUnavailableReason, RuntimeAccessPath
from afterworlds.entitlement.errors import (
    EntitlementConcurrencyError,
    EntitlementIdempotencyConflictError,
    EntitlementSettlementConflictError,
    EntitlementSettlementError,
)
from afterworlds.entitlement.policy import TurnCostPolicy
from afterworlds.entitlement.service import EntitlementService
from afterworlds.models.enums import BranchingPlayStatus, OocVerdict, StoryMode
from afterworlds.models.story import Story
from afterworlds.operations.anomalies import (
    SETTLEMENT_SINK,
    SettlementSink,
    record_settlement_failure,
)
from afterworlds.persistence.crud.node import list_turns_by_story
from afterworlds.persistence.crud.session_state import (
    get_branching_session_state_by_story,
)
from afterworlds.persistence.crud.story import get_story
from afterworlds.pipeline.orchestrator.models import (
    OrchestrationResult,
    PipelineDisposition,
)
from afterworlds.pipeline.orchestrator.service import OrchestratorService
from afterworlds.pipeline.provider import ByokCredentialReadinessProvider
from afterworlds.services import rpg_sheet

logger = logging.getLogger("afterworlds.api.turns")

router = APIRouter(
    prefix="/api/stories", tags=["turns"], route_class=AdmittedWorkerRoute
)

_BILLABLE_DISPOSITIONS = (
    PipelineDisposition.DELIVERED,
    PipelineDisposition.OOC_HANDLED,
)

# All settlement write failures that must survive a delivered/OOC turn
# (Binding Decision 5 / DoR-D). Deliberately not the AfterworldsError base --
# that would also swallow replay/payload-version errors that
# settle_hosted_turn_cost() cannot actually raise.
SETTLEMENT_WARNING_ERRORS = (
    EntitlementSettlementError,
    EntitlementSettlementConflictError,
    EntitlementIdempotencyConflictError,
    EntitlementConcurrencyError,
)


#: The words of a requested sheet-correction Turn (CRD Issue 15d), supplied
#: by the server in place of anything the client sent.
CORRECTION_TURN_INPUT = "I pause for a moment."


#: Runs the orchestrator for one turn: (session, story, current canonical
#: node, selected access path, correction_only, ooc_error_only) -> result.
#: ``correction_only`` is True only for a Turn admitted by the held-correction
#: waiver, ``ooc_error_only`` only for one admitted by a confirmed-error OOC
#: question (CRD Issue 15d).
_Orchestrate = Callable[
    [Session, Story, UUID, RuntimeAccessPath, bool, bool], OrchestrationResult
]


def _submit_turn_sync(
    session_factory: sessionmaker[Session],
    orchestrator: OrchestratorService,
    byok_readiness_provider: ByokCredentialReadinessProvider,
    story_id: UUID,
    sojourner_id: UUID,
    user_input: str,
    move_path: MovePathDTO | None = None,
    *,
    sheet_correction: bool = False,
) -> TurnSubmissionResponse:
    if sheet_correction:
        if move_path is not None:
            raise ApiErrorResponse(
                422,
                ApiErrorCode.VALIDATION_FAILED,
                "A sheet-correction Turn takes no move.",
            )
        # The client's words never reach the Turn: it only settles the hold.
        user_input = CORRECTION_TURN_INPUT
    drawn = drawn_route(move_path)

    def orchestrate(
        session: Session,
        story: Story,
        node_id: UUID,
        access_path: RuntimeAccessPath,
        correction_only: bool,
        ooc_error_only: bool,
    ) -> OrchestrationResult:
        if drawn is not None:
            precheck_route(orchestrator, story, drawn)
        # PR #126 review round 5 (owner decision): the server, never the
        # client, derives Writing turn provenance -- TurnSubmissionRequest
        # has no work_product_kind/canon_eligibility fields (extra="forbid"
        # rejects them if a client sends them). See
        # ``derive_writing_turn_request`` for the fail-closed derivation
        # rule (routed through story_bootstrap.py, not imported directly
        # here, per Binding Decision 2).
        writing_turn_request = derive_writing_turn_request(
            session, story.story_id, story.mode
        )
        return orchestrator.orchestrate_turn(
            story.story_id,
            node_id,
            user_input,
            sojourner_id,
            access_path,
            writing_turn_request=writing_turn_request,
            drawn_route=drawn,
            correction_only=correction_only,
            # Validated against the story's hold before access selection.
            correction_request=sheet_correction,
            ooc_error_only=ooc_error_only,
        )

    return _run_turn_sync(
        session_factory,
        byok_readiness_provider,
        story_id,
        sojourner_id,
        orchestrate,
        # A held correction is settled in a Turn without a move.
        correction_waiver_eligible=move_path is None,
        correction_request=sheet_correction,
        # The words an OOC question is checked against; a correction
        # request's are the server's, so it is never such a question.
        ooc_question=(
            None if sheet_correction or move_path is not None else user_input
        ),
    )


def _resume_sync(
    session_factory: sessionmaker[Session],
    orchestrator: OrchestratorService,
    byok_readiness_provider: ByokCredentialReadinessProvider,
    actions: RpgActions,
    story_id: UUID,
    sojourner_id: UUID,
    sequence_id: UUID,
) -> TurnSubmissionResponse:
    def classify_settled(session: Session, story: Story) -> None:
        # 15b-32 ordering: without a runnable access path, a sequence that is
        # no longer the story's unresolved one still gets the owning
        # service's typed classification (already completed, or not found),
        # so a replay after the narration that exhausted access stays
        # success-equivalent. The story's unresolved sequence keeps the block
        # and its facts. The anchor is only read here (an uncommitted
        # bootstrap is rolled back with this session).
        anchor = ensure_story_turn_anchor_node(session, story.story_id, story.mode)
        actions.refuse_settled_resume(story.story_id, sequence_id, anchor.node_id)

    def orchestrate(
        session: Session,
        story: Story,
        node_id: UUID,
        access_path: RuntimeAccessPath,
        correction_only: bool,
        ooc_error_only: bool,
    ) -> OrchestrationResult:
        # resume is never waiver-admitted
        assert not correction_only and not ooc_error_only
        # CRD Issue 15b (15b-21, 15b-23): the orchestrator's own resume entry,
        # given the current canonical node exactly as an ordinary turn is.
        # Its typed refusals (not found, not ready, another node, already
        # completed) come back before any provider call and are translated
        # into the error envelope; no Turn exists, so nothing is settled.
        result = orchestrator.orchestrate_rpg_resume(
            story.story_id,
            node_id,
            sequence_id,
            access_path=access_path,
            sojourner_id=sojourner_id,
        )
        if result.action_sequence_error is not None:
            raise_for_action_sequence_error(result.action_sequence_error)
        return result

    return _run_turn_sync(
        session_factory,
        byok_readiness_provider,
        story_id,
        sojourner_id,
        orchestrate,
        before_access_block=classify_settled,
    )


def _begin_sync(
    session_factory: sessionmaker[Session],
    orchestrator: OrchestratorService,
    byok_readiness_provider: ByokCredentialReadinessProvider,
    story_id: UUID,
    sojourner_id: UUID,
) -> BeginStoryResponse:
    """ADR-016b Decision 2: refusals and the already-started no-op come
    before access selection, so none reaches a provider or settlement."""
    session = session_factory()
    try:
        story = get_story(session, story_id)
        if story is None:
            raise ApiErrorResponse(
                404, ApiErrorCode.NOT_FOUND, f"Story {story_id} not found"
            )
        require_released_mode(story.mode)
        if story.mode is not StoryMode.BRANCHING:
            raise ApiErrorResponse(
                409,
                ApiErrorCode.SETUP_STATE_CONFLICT,
                f"Story {story_id} is mode {story.mode.value}; only Branching"
                " stories begin through this operation",
            )
        state = get_branching_session_state_by_story(session, story_id)
        if state is None:
            raise ApiErrorResponse(
                404,
                ApiErrorCode.NOT_FOUND,
                f"No Branching session state for story {story_id}",
            )
        if state.play_status is BranchingPlayStatus.IN_PLAY:
            return BeginStoryResponse(
                outcome="already_started",
                visible_state=build_visible_state(session, story_id, story.mode),
            )
        missing, invalid = branching_configuration_problems(state)
        if missing or invalid:
            raise ApiErrorResponse(
                409,
                ApiErrorCode.SETUP_REQUIRED,
                "Complete Branching setup before beginning the story: "
                + "; ".join([f"{field} is not set" for field in missing] + invalid),
            )
    finally:
        session.close()

    def orchestrate(
        session: Session,
        story: Story,
        node_id: UUID,
        access_path: RuntimeAccessPath,
        correction_only: bool,
        ooc_error_only: bool,
    ) -> OrchestrationResult:
        # begin is never waiver-admitted
        assert not correction_only and not ooc_error_only
        return orchestrator.orchestrate_branching_start(
            story.story_id, node_id, sojourner_id, access_path
        )

    turn = _run_turn_sync(
        session_factory, byok_readiness_provider, story_id, sojourner_id, orchestrate
    )
    return BeginStoryResponse(
        outcome=(
            "started"
            if turn.disposition is PipelineDisposition.DELIVERED
            else "not_started"
        ),
        turn=turn,
        visible_state=turn.visible_state,
    )


def _run_turn_sync(
    session_factory: sessionmaker[Session],
    byok_readiness_provider: ByokCredentialReadinessProvider,
    story_id: UUID,
    sojourner_id: UUID,
    orchestrate: _Orchestrate,
    before_access_block: Callable[[Session, Story], None] | None = None,
    correction_waiver_eligible: bool = False,
    correction_request: bool = False,
    ooc_question: str | None = None,
) -> TurnSubmissionResponse:
    """Runs entirely in one worker thread (Binding Decision 8): opens and
    closes its own session so a slow turn never pins the event loop or a
    session across threads. Shared by ordinary turn submission and RPG
    resume, so both use the one access-path and settlement flow.

    CRD Issue 15d (Owner decision of 2026-12-08): a hosted Turn whose own
    ``rpg_sheet_corrections`` event settled or deferred a held correction
    is not charged; its cost is recorded as waived. When the story holds a
    correction (read here, never taken from the client) an exhausted
    balance alone does not block the Turn, and the orchestrator is told to
    deliver it only as that correction's Turn.

    ``correction_request`` (the play view's explicit button) asks for that
    Turn at any balance. Without a held correction it is refused here,
    before access selection, so no provider call or charge happens. The
    request never decides a waiver: the hold and the Turn's own ruling do.

    CRD Issue 15d (#231, ADR-013): a hosted ``OOC_HANDLED`` Turn whose own
    RPG OOC check confirmed an Afterworlds error (``ooc_verdict`` ``ERROR``)
    is not charged; its cost is recorded as waived. Every other verdict is
    ordinary OOC billing. When the subscription's only obstacle is an
    exhausted balance, the same check run read-only on ``ooc_question``
    before any provider call admits that Turn, which the orchestrator then
    delivers only if its own check confirms the error.
    """
    session = session_factory()
    try:
        story = get_story(session, story_id)
        if story is None:
            raise ApiErrorResponse(
                404, ApiErrorCode.NOT_FOUND, f"Story {story_id} not found"
            )
        # Before access-path selection, anchor creation, orchestration and
        # settlement (ADR-017b).
        require_released_mode(story.mode)

        held = correction_waiver_eligible and probe_held_correction(
            session_factory, story_id, log=logger
        )
        if correction_request and not held:
            raise ApiErrorResponse(
                409,
                ApiErrorCode.SHEET_CORRECTION_NOT_HELD,
                "No sheet correction is waiting for the GameMaster; nothing"
                " was sent and nothing was charged.",
            )

        entitlement_service = EntitlementService(session)
        status = entitlement_service.get_access_path_status(sojourner_id)
        byok_ready = (
            probe_byok_readiness(
                byok_readiness_provider,
                sojourner_id,
                {"story_id": str(story_id)},
                log=logger,
            )
            is True
        )
        # Read only when it could admit: an RPG question, credits exhausted.
        ooc_error = (
            ooc_question is not None
            and story.mode is StoryMode.RPG
            and status.hosted_unavailable_reason
            is HostedUnavailableReason.CREDITS_EXHAUSTED
            and probe_ooc_error(session_factory, story_id, ooc_question, log=logger)
        )
        selection = select_access_path(
            status, byok_ready, correction_waiver=held, ooc_error_waiver=ooc_error
        )

        if selection.access_path is None:
            assert selection.blocked_error_code is not None
            if before_access_block is not None:
                before_access_block(session, story)
            raise ApiErrorResponse(
                403,
                selection.blocked_error_code,
                "No runnable access path for this Sojourner.",
                detail=(
                    {
                        "hosted_unavailable_reason": (
                            selection.hosted_unavailable_reason.value
                        )
                    }
                    if selection.hosted_unavailable_reason is not None
                    else None
                ),
            )

        anchor = ensure_story_turn_anchor_node(session, story.story_id, story.mode)
        if anchor.created:
            # Pre-turn commit for durable story-bootstrap state only (not
            # turn output/canon/settlement -- none exists yet). The
            # orchestrator opens its own session immediately below, and
            # WriterService validates node_belongs_to_story there; a
            # just-flushed anchor is invisible to that separate session
            # until this one commits. Without this commit, the first turn
            # for a legacy/pre-API story (created before this anchor
            # existed) fails as PIPELINE_ERROR and only then persists the
            # anchor on retry. The anchor is idempotent v1 bootstrap state,
            # not narrative output -- it may legitimately survive a later
            # PIPELINE_ERROR from this same request.
            session.commit()

        result = orchestrate(
            session,
            story,
            anchor.node_id,
            selection.access_path,
            selection.correction_only,
            selection.ooc_error_only,
        )

        settlement_warning: str | None = None
        if (
            result.disposition in _BILLABLE_DISPOSITIONS
            and selection.access_path.value == "hosted"
        ):
            try:
                try:
                    ruling = (
                        rpg_sheet.turn_ruling(session, story_id, result.turn_id)
                        if result.disposition is PipelineDisposition.DELIVERED
                        and result.turn_id is not None
                        else None
                    )
                except SQLAlchemyError as exc:
                    session.rollback()
                    # Fail closed: an unknown ruling may mean a waived Turn,
                    # so nothing is charged; surfaced below like any failure.
                    raise EntitlementSettlementError(
                        "the Turn's sheet-correction ruling could not be read;"
                        " its cost was not settled"
                    ) from exc
                if result.ooc_verdict is OocVerdict.ERROR:
                    # The Turn's own check confirmed an Afterworlds error.
                    entitlement_service.waive_hosted_turn_cost(
                        sojourner_id,
                        result,
                        policy=TurnCostPolicy(),
                        reason="ooc_platform_error_confirmed",
                    )
                elif ruling is not None:
                    entitlement_service.waive_hosted_turn_cost(
                        sojourner_id,
                        result,
                        policy=TurnCostPolicy(),
                        reason=(
                            "sheet_correction_settled"
                            if ruling == "settled"
                            else "sheet_correction_deferred"
                        ),
                    )
                else:
                    entitlement_service.settle_hosted_turn_cost(
                        sojourner_id,
                        result,
                        policy=TurnCostPolicy(),
                        access_path=selection.access_path,
                    )
            except SETTLEMENT_WARNING_ERRORS as exc:
                # Never rolls back or hides the delivered turn (Binding
                # Decision 5 / DoR-D) -- surfaced as a structured log entry
                # + non-blocking warning field, never silently swallowed.
                logger.error(
                    "entitlement settlement failed",
                    extra={
                        "sojourner_id": str(sojourner_id),
                        "story_id": str(story_id),
                        "turn_id": str(result.turn_id) if result.turn_id else None,
                        "error_class": type(exc).__name__,
                    },
                )
                settlement_warning = str(exc)
                # CRD Issue 22: the durable, source-linked anomaly is recorded
                # here, inside the admitted worker, so a cancelled or lost
                # HTTP response cannot drop it (review round 2, F9). The turn
                # stays delivered; nothing is retried or charged.
                record_settlement_failure(
                    SETTLEMENT_SINK.get(),
                    subject_ref=str(sojourner_id),
                    turn_id=str(result.turn_id) if result.turn_id else None,
                    error_class=type(exc).__name__,
                    now=datetime.now(UTC),
                )

        provider_refusal_dto = (
            ProviderRefusalSummaryDTO(
                provider=result.provider_refusal.provider,
                coarse_reason=result.provider_refusal.coarse_reason,
            )
            if result.provider_refusal is not None
            else None
        )

        # Round 16 remediation (PR #126 P2): orchestrate_turn() runs in its
        # own session/transaction and may commit mode-session-state changes
        # there (e.g. the Writing setup-confirmation turn promoting
        # play_status to IN_PLAY). This session's identity map can already
        # hold that same row from an earlier pre-turn read (e.g.
        # derive_writing_turn_request() above) -- if so, a plain re-query
        # would silently keep serving the pre-turn attributes instead of the
        # orchestrator's committed write, because the ORM does not overwrite
        # an already-loaded object's attributes from a fresh SELECT by
        # default. expire_all() forces the next read to reflect what the
        # orchestrator actually committed. Safe to call here: settlement
        # (receive_entitlement_event) and any anchor-creation write above
        # have already committed by this point, so there is nothing pending
        # in this session for expire_all() to discard, and the route's own
        # commit/rollback semantics are otherwise unchanged.
        session.expire_all()

        # Single fetch, same session, before commit -- avoids a client-side
        # read race after this turn's writes land (spec: "refreshed
        # visible-state payload ... single fetch, avoids a read race after
        # commit"). Not reused from OrchestrationResult's own visible-state
        # fields: those are forbidden on every non-DELIVERED disposition,
        # including OOC_HANDLED, which is exactly where config most often
        # changes.
        visible_state = build_visible_state(session, story.story_id, story.mode)

        session.commit()
        return TurnSubmissionResponse(
            disposition=result.disposition,
            turn_id=result.turn_id,
            delivered_output=result.delivered_output,
            stable_prefix_cache_warmed=result.stable_prefix_cache_warmed,
            interaction_rejection_reason=result.interaction_rejection_reason,
            interaction_rejection_message=result.interaction_rejection_message,
            pipeline_error_summary=result.pipeline_error_summary,
            provider_refusal=provider_refusal_dto,
            pending_roll_redirect_message=result.pending_roll_redirect_message,
            settlement_warning=settlement_warning,
            visible_state=visible_state,
        )
    finally:
        session.close()


def _settlement_sink(request: Request) -> SettlementSink:
    ops = request.app.state.ops_factory
    content = request.app.state.session_factory
    return SettlementSink(ops, content if content is not ops else None)


@router.post(
    "/{story_id}/turns",
    response_model=TurnSubmissionResponse,
    responses=API_ERROR_RESPONSES,
)
async def submit_turn(
    story_id: UUID,
    body: TurnSubmissionRequest,
    request: Request,
    orchestrator: OrchestratorService = Depends(get_orchestrator),
    byok_readiness_provider: ByokCredentialReadinessProvider = Depends(
        get_byok_readiness_provider
    ),
    sojourner_id: UUID = Depends(get_sojourner_id),
    lock: asyncio.Lock = Depends(get_story_lock),
) -> TurnSubmissionResponse:
    SETTLEMENT_SINK.set(_settlement_sink(request))
    response = await run_under_story_lock(
        lock,
        _submit_turn_sync,
        request.app.state.session_factory,
        orchestrator,
        byok_readiness_provider,
        story_id,
        sojourner_id,
        body.user_input,
        body.move_path,
        sheet_correction=body.sheet_correction,
    )
    return response


@router.post(
    "/{story_id}/begin",
    response_model=BeginStoryResponse,
    responses=API_ERROR_RESPONSES,
)
async def begin_story(
    story_id: UUID,
    request: Request,
    orchestrator: OrchestratorService = Depends(get_orchestrator),
    byok_readiness_provider: ByokCredentialReadinessProvider = Depends(
        get_byok_readiness_provider
    ),
    sojourner_id: UUID = Depends(get_sojourner_id),
    lock: asyncio.Lock = Depends(get_story_lock),
) -> BeginStoryResponse:
    """Begin story (ADR-016b): generate a configured Branching story's first
    playable beat -- and, for Hybrid/True CYOA, its first cards -- through
    the ordinary access-path selection, pipeline and settlement. Runs under
    the story's turn lock, so repeated or concurrent requests serialize; once
    started, it answers ``already_started`` without any provider call."""
    SETTLEMENT_SINK.set(_settlement_sink(request))
    response = await run_under_story_lock(
        lock,
        _begin_sync,
        request.app.state.session_factory,
        orchestrator,
        byok_readiness_provider,
        story_id,
        sojourner_id,
    )
    return response


@router.post(
    "/{story_id}/rpg/sequences/{sequence_id}/resume",
    response_model=TurnSubmissionResponse,
    responses=API_ERROR_RESPONSES,
)
async def resume_rpg_sequence(
    story_id: UUID,
    sequence_id: UUID,
    request: Request,
    orchestrator: OrchestratorService = Depends(get_orchestrator),
    byok_readiness_provider: ByokCredentialReadinessProvider = Depends(
        get_byok_readiness_provider
    ),
    sojourner_id: UUID = Depends(get_sojourner_id),
    lock: asyncio.Lock = Depends(get_story_lock),
    actions: RpgActions = Depends(get_rpg_actions),
) -> TurnSubmissionResponse:
    """Narrate a ``ready_for_narration`` action sequence (CRD Issue 15b).

    The client calls this as soon as an advancement returns
    ``ready_for_narration``, and again from the same affordance after a
    reload (15b-31). It is a turn: the ordinary access-path selection, the
    orchestrator's resume entry and the ordinary settlement. With no runnable
    access path, or after a failed, refused or blocked narration, the ready
    sequence and its validated results stay as they were, and a retry
    narrates the identical facts.

    ``409 action_sequence_already_completed`` means this sequence was already
    narrated: success-equivalent (15b-32). The client refetches the
    transcript and the pending interaction instead of presenting an error.
    """
    SETTLEMENT_SINK.set(_settlement_sink(request))
    response = await run_under_story_lock(
        lock,
        _resume_sync,
        request.app.state.session_factory,
        orchestrator,
        byok_readiness_provider,
        actions,
        story_id,
        sojourner_id,
        sequence_id,
    )
    return response


_MAX_PAGE_SIZE = 200


@router.get("/{story_id}/turns", response_model=TranscriptResponse)
def get_transcript(
    story_id: UUID,
    session: Session = Depends(get_session),
    limit: int = 50,
    offset: int = 0,
    latest: bool = False,
) -> TranscriptResponse:
    """Round 11 remediation (PR #126 P2): ``latest=true`` returns the most
    recent ``limit`` turns (still in chronological order within the page)
    instead of the first ``limit`` -- without it, a story past the default
    page size always re-showed its oldest turns on refresh, hiding newly
    delivered output that was correctly persisted. ``limit``/``offset``
    without ``latest`` are unchanged, for explicit oldest-first
    pagination/backfill.
    """
    story = get_story(session, story_id)
    if story is None:
        raise ApiErrorResponse(
            404, ApiErrorCode.NOT_FOUND, f"Story {story_id} not found"
        )
    if not 1 <= limit <= _MAX_PAGE_SIZE:
        raise ApiErrorResponse(
            422,
            ApiErrorCode.VALIDATION_FAILED,
            f"limit must be between 1 and {_MAX_PAGE_SIZE}",
        )
    if offset < 0:
        raise ApiErrorResponse(
            422, ApiErrorCode.VALIDATION_FAILED, "offset must be >= 0"
        )
    if latest and offset != 0:
        raise ApiErrorResponse(
            422,
            ApiErrorCode.VALIDATION_FAILED,
            "offset is not supported together with latest=true",
        )

    turns = list_turns_by_story(
        session, story_id, limit=limit, offset=offset, newest_first=latest
    )
    return TranscriptResponse(
        turns=[
            TranscriptTurnDTO(
                turn_id=t.turn_id,
                user_input=t.user_input,
                assistant_output=t.assistant_output,
                timestamp=t.timestamp,
                intent_classification=t.intent_classification,
            )
            for t in turns
        ]
    )
