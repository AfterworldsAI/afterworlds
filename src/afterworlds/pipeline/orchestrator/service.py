"""OrchestratorService — CRD Issue 12c / 14a.

Wires existing per-pass callables (Issues 7–12b) into one end-to-end Sojourn
Turn.  Owns the outer transaction, OOC short-circuit, Safety envelope
gating, provider-refusal routing, the parallel-sync Extractor/Contradiction
join, and the disposition-population invariants enforced by the typed
``OrchestrationResult``.

Architectural invariants this module enforces (Issue 12c / 14a):

1. The orchestrator makes no direct model calls.  All model calls remain
   inside ``IntentClassifierService``, ``PlannerService``, ``WriterService``,
   ``SafetyService``, ``ExtractorService``, and ``ContradictionService``.
2. The orchestrator writes no canon directly.  Story Bible writes route
   only through ``StoryBibleService.route_extractor_proposals`` (Issue 10).
   Turn writes remain repository-backed in ``persistence/crud/node.py``.
3. ``AssembledContext`` is built once per Turn via ``ContextBuilder`` and
   threaded through all passes.  The orchestrator's ledger mutations are:
   appending ``PlannerOutput`` after Planner returns, and (RPG IN_PLAY
   turns only) appending adjudication writer-views after the adjudication
   pass.  No other orchestrator code mutates the ledger.
4. Blocked or refused prose produces no Turn row, no Story Bible writes,
   and no Node update.  ``BLOCKED_INPUT_SAFETY`` opens no outer transaction
   at all; later block / refusal / operational-error paths roll the outer
   transaction back.
5. ``SafetyResult`` is never appended to ``PassForwardLedger``.
6. ``RecentTurnReader`` (``RecentTurnsProvider``) is consulted only via the
   Context Builder; the orchestrator does not call it directly.
7. (Issue 14a) A single ``TurnProviderBinding`` is resolved once per turn by
   ``ProviderResolver`` and threaded through every pass.  The orchestrator
   never makes direct model calls or selects models.

The orchestrator's typed result, disposition enum, and
``CapabilityProfileAwareSafetyPolicy`` live in ``models`` so test code can
import them without dragging the service in.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from afterworlds.entitlement.enums import PipelinePassId, RuntimeAccessPath
from afterworlds.models.context import (
    AssembledContext,
    PassForwardLedger,
    StablePrefix,
)
from afterworlds.models.enums import (
    BranchingPlayStatus,
    DiceHandling,
    IntentType,
    InteractionRejectionReason,
    InteractionStyle,
    OocVerdict,
    RollVisibility,
    RpgPlayStatus,
    StoryMode,
    WritingCanonEligibility,
    WritingForm,
    WritingPlayStatus,
    WritingWorkProductKind,
)
from afterworlds.models.intent_classification import (
    IntentClassificationError,
    IntentClassificationResult,
)
from afterworlds.models.retrieval import RetrievalQueryRequest
from afterworlds.models.rpg import WriterAdjudicationView
from afterworlds.models.rules_package import RuleSliceRequest
from afterworlds.pipeline._refusal import (
    ProviderRefusal,
    ProviderRefusalError,
)
from afterworlds.pipeline.branching.models import (
    BranchingOocExtractionUsageError,
    BranchingPassError,
)
from afterworlds.pipeline.branching.models import (
    BranchingPassResult as _BranchingPassResult,
)
from afterworlds.pipeline.rpg import aura_reach, encounters, troll_limbs
from afterworlds.pipeline.rpg import flight as rpg_flight
from afterworlds.pipeline.rpg.models import (
    ActionResolutionError,
    AdjudicationPassError,
    AdjudicationPassResult,
)
from afterworlds.pipeline.writing.models import WritingOocExtractionUsageError
from afterworlds.services.dnd5e_state.errors import (
    BindingRefusedError,
    StaleRevisionError,
)
from afterworlds.services.rules_authority.outcomes import AuthorityOutcome

if TYPE_CHECKING:
    from afterworlds.mapper.models import Revision
    from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
    from afterworlds.models.rpg import RpgVisibleState, SheetEffect
    from afterworlds.models.session import (
        BranchingSessionState,
        RpgSessionState,
        WritingSessionState,
    )
    from afterworlds.pipeline.branching.models import (
        SelectedBranchContext,
    )
    from afterworlds.pipeline.branching.ooc_config_extractor import (
        BranchingOocConfigExtractorService,
    )
    from afterworlds.pipeline.branching.selection import (
        BranchSelectionValidationService,
    )
    from afterworlds.pipeline.branching.service import BranchingWriterService
    from afterworlds.pipeline.branching.visible_state import (
        BranchingVisibleStateService,
    )
    from afterworlds.pipeline.rpg.creature_moves import CreatureMovePlanner
    from afterworlds.pipeline.rpg.dice import DiceService
    from afterworlds.pipeline.rpg.ooc_outcomes import Answer
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService, Delivery
    from afterworlds.pipeline.rpg.service import (
        ChargeReader,
        ReadyChecker,
        RpgAdjudicationPassService,
    )
    from afterworlds.pipeline.rpg.steps import MoveContinuation
    from afterworlds.pipeline.rpg.visible_state import RpgVisibleStateService
    from afterworlds.pipeline.writing.models import WritingTurnRequest
    from afterworlds.pipeline.writing.ooc_config_extractor import (
        WritingOocConfigExtractorService,
    )
    from afterworlds.pipeline.writing.visible_state import WritingVisibleStateService
    from afterworlds.services.dnd5e_state.coordination import (
        AppliedEdge,
        StoredCoordination,
    )
    from afterworlds.services.dnd5e_state.turn import RpgTurnHold, TurnCharacter
from afterworlds.pipeline._stable_prefix_renderer import RenderedBlock
from afterworlds.pipeline.branching.scene_map import (
    BranchingScene,
    BranchingSceneService,
    branch_path,
)
from afterworlds.pipeline.contradiction.models import (
    ContradictionPassError,
    ContradictionResult,
)
from afterworlds.pipeline.contradiction.service import ContradictionService
from afterworlds.pipeline.extractor.models import ExtractorPassError, ExtractorResult
from afterworlds.pipeline.extractor.service import ExtractorService
from afterworlds.pipeline.orchestrator.models import (
    CapabilityProfileAwareSafetyPolicy,
    IntentClassifierUsage,
    OrchestrationResult,
    PipelineDisposition,
    SafetyPolicyContext,
)
from afterworlds.pipeline.planner.models import (
    PlannerPassError,
    PlannerResult,
)
from afterworlds.pipeline.planner.service import PlannerService
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderCallResult,
    ProviderTextPart,
)
from afterworlds.pipeline.provider._protocol import ProviderAdapter
from afterworlds.pipeline.provider._resolver import ProviderResolver
from afterworlds.pipeline.provider._routing import TurnProviderBinding
from afterworlds.pipeline.provider.adapters._scoped import ScopedProviderAdapter
from afterworlds.pipeline.rolling_summary import (
    RollingSummaryPassError,
    RollingSummaryPassResult,
    RollingSummaryPassService,
)
from afterworlds.pipeline.rpg.movement import MoveIntent, MoveOutcome
from afterworlds.pipeline.rpg.reactions import OpportunityTrigger
from afterworlds.pipeline.rpg.setup_writer import RpgSetupWriterService
from afterworlds.pipeline.rpg.spatial_narration import NarrationRecorder
from afterworlds.pipeline.rpg.spatial_turn import (
    DrawnRoute,
    Mover,
    RouteRefused,
    SceneTurn,
    SpatialTurnService,
    happened,
    hop_from,
    outcome_text,
    price_character,
)
from afterworlds.pipeline.safety.models import (
    SafetyPassError,
    SafetyResult,
    SafetyTarget,
    SafetyVerdict,
)
from afterworlds.pipeline.safety.service import SafetyService
from afterworlds.pipeline.writer.models import WriterPassError, WriterResult
from afterworlds.pipeline.writer.service import WriterService
from afterworlds.prompt_contracts import PROMPT_DIR
from afterworlds.services.context_builder import ContextBuilderService
from afterworlds.services.intent_classifier import IntentClassifierService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Default timeout for the Contradiction worker future join (seconds).
DEFAULT_PARALLEL_PASS_TIMEOUT_SECONDS: float = 30.0

#: Default ``max_workers`` for the orchestrator-owned ContradictionService
#: executor (used when no executor is injected).  Bounds the total number of
#: live contradiction worker threads so repeated timeouts cannot accumulate
#: workers without bound — see Codex P1 round 8 / the owner-decision thread
#: on worker buildup.  A small bounded value is the right cap because
#: Contradiction performs no DB I/O, so a single hung worker only blocks
#: one queue slot; the orchestrator still returns PIPELINE_ERROR promptly
#: for the requesting turn because the timeout fires on its own future,
#: not on the worker.
DEFAULT_PARALLEL_PASS_MAX_WORKERS: int = 4

#: Intent types for which the Context Builder will use a ``RuleSliceRequest``
#: to include mechanical-rule content in the stable prefix.  Matches the gate
#: inside ``ContextBuilderService.build_stable_prefix()``.
_ADJUDICATING_INTENT_TYPES: frozenset[IntentType] = frozenset(
    {
        IntentType.IN_CHARACTER_ACTION,
        IntentType.DIALOGUE,
        IntentType.LORE_QUESTION,
    }
)

#: CRD Issue 15d (Owner decision of 2026-12-08): why a Turn admitted only by
#: the held-correction waiver was not delivered.
_CORRECTION_ONLY_REFUSAL = (
    "this turn was admitted without credits only to settle the sheet correction"
    " waiting for the GameMaster, and it would have done something else"
)
_OOC_ERROR_ONLY_REFUSAL = (
    "this turn was admitted without credits only to answer an out-of-character"
    " question about a result whose records disagree, and it would have done"
    " something else"
)


# ---------------------------------------------------------------------------
# OOC handler prompt loading
# ---------------------------------------------------------------------------

_PROMPT_DIR: Path = PROMPT_DIR

#: Modes whose Extractor reports places for the scene map (issue #211: RPG
#: from M3, Branching from M4). Writing Mode keeps no map.
_MAPPED_MODES: frozenset[StoryMode] = frozenset({StoryMode.RPG, StoryMode.BRANCHING})


def load_ooc_handler_prompt() -> str:
    """Load the v1 OOC handler instruction from docs/prompts/ooc_handler.md."""
    prompt_path = _PROMPT_DIR / "ooc_handler.md"
    return prompt_path.read_text(encoding="utf-8")


def load_rpg_ooc_handler_prompt() -> str:
    """Load the RPG-mode OOC handler from docs/prompts/rpg_ooc_handler.md."""
    prompt_path = _PROMPT_DIR / "rpg_ooc_handler.md"
    return prompt_path.read_text(encoding="utf-8")


def load_branching_ooc_handler_prompt() -> str:
    """Load the Branching-mode OOC handler from docs/prompts/branching_ooc_handler.md."""  # noqa: E501
    prompt_path = _PROMPT_DIR / "branching_ooc_handler.md"
    return prompt_path.read_text(encoding="utf-8")


def load_writing_ooc_handler_prompt() -> str:
    """Load the Writing-mode OOC handler from docs/prompts/writing_ooc_handler.md."""
    prompt_path = _PROMPT_DIR / "writing_ooc_handler.md"
    return prompt_path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Mode resolver
# ---------------------------------------------------------------------------

#: Resolves a story_id to the StoryMode that should drive context assembly.
#: Injected so the orchestrator does not depend on a particular persistence
#: shape.  v1 default lives in the service module.
ModeResolver = Callable[[UUID], "Any"]


def _noop_fn() -> None:
    pass


# ---------------------------------------------------------------------------
# Retrieval Memory ingestion seam (CRD Issue 18 / ADR-018 D6/D7)
# ---------------------------------------------------------------------------


class RetrievalIngestionServiceLike(Protocol):
    """Narrow protocol for the retrieval-memory write path.

    The orchestrator depends only on this shape, not on
    ``RetrievalMemoryWriteService`` or ChromaDB directly — mirrors the
    ``_RulesPackageServiceLike``-style narrow protocols in
    ``services/context_builder.py``.
    """

    def ingest_turn(
        self,
        story_id: UUID,
        turn_id: UUID,
        node_id: UUID | None,
        mode: str,
        delivered_output: str,
        created_at: str,
    ) -> None: ...


class RetrievalQueryBuilderLike(Protocol):
    """Narrow protocol for ``pipeline.retrieval.query_builder.RetrievalQueryBuilder``."""  # noqa: E501

    def build_query_request(
        self,
        story_id: UUID,
        current_input: str,
        story_mode: StoryMode,
        classified_intent: IntentClassificationResult,
    ) -> RetrievalQueryRequest: ...


# ---------------------------------------------------------------------------
# OrchestratorService
# ---------------------------------------------------------------------------


class OrchestratorService:
    """End-to-end Sojourn Turn orchestrator (Issue 12c / 14a).

    The orchestrator's job is policy, not generation.  It schedules existing
    pass services, opens / commits / rolls back the outer transaction,
    short-circuits OOC turns through ``WriterService`` with the v1 OOC
    instruction, runs Safety calls when ``CapabilityProfileAwareSafetyPolicy``
    says so, and joins Extractor with Contradiction in parallel sync against
    the Writer's output.

    **Exception-mapping boundary** (Issue 12c family invariant):

    ``orchestrate_turn`` is an exhaustive typed boundary for ordinary
    operational failures.  Every ``Exception`` raised by an injected
    orchestration dependency or orchestration-owned runtime step maps to
    a typed terminal disposition on the returned ``OrchestrationResult``.
    The specific dispositions remain authoritative for their categories
    (Safety BLOCK verdicts, Contradiction BLOCK, ``ProviderRefusalError``
    → REFUSED_BY_PROVIDER, pass-specific typed errors and the
    contradiction-refusal-with-extractor preservation behavior); for any
    other ``Exception`` the mapping is PIPELINE_ERROR with useful cause
    text in ``pipeline_error_summary``, upstream pass results preserved
    where the result model allows it, and rollback semantics preserved.

    ``BaseException`` (``KeyboardInterrupt``, ``SystemExit``,
    ``concurrent.futures.CancelledError`` raised in the host) is
    explicitly outside this contract and is allowed to propagate so the
    host process can shut down cleanly.  The single ``CancelledError``
    site inside ``_run_parallel_sync`` only normalises future-surfaced
    cancellations from the contradiction worker — caller-side
    ``CancelledError`` still propagates.

    Per-site ``except Exception`` fallbacks therefore appear at every
    injected-service call site in this module; their cause-text prefix
    (e.g. ``"writer unexpected error: ..."``) disambiguates them from
    the typed-error prefixes (e.g. ``"writer pass failed: ..."``) in
    observability and tests.

    Args:
        intent_classifier: callable Intent Classifier (Issue 7).
        context_builder: ContextBuilder (Issue 8).  Builds one
            AssembledContext per turn.
        safety_service: SafetyService (Issue 12b).
        planner_service: PlannerService (Issue 12a).
        writer_service: WriterService (Issue 9) — also used for OOC.
        extractor_service: ExtractorService (Issue 10).
        contradiction_service: ContradictionService (Issue 11).
        session_factory: factory returning a fresh SQLAlchemy Session per
            turn.  The orchestrator opens one outer transaction on the
            session and forwards it into Writer / Extractor for SAVEPOINT
            nesting.
        safety_policy: CapabilityProfileAwareSafetyPolicy controlling
            whether Input Preflight and Output Audit run.
        provider_resolver: ProviderResolver that resolves a
            TurnProviderBinding for each turn.  The binding is used to
            call all pass services with the correct adapter.
        mode_resolver: resolves a story_id to a StoryMode for the Context
            Builder.  Defaults to a SQLite-backed lookup against the
            stories table.
        executor: optional ThreadPoolExecutor for the Contradiction worker.
            When None (default), the orchestrator creates one bounded
            executor of size ``parallel_pass_max_workers`` and reuses it
            for the lifetime of this ``OrchestratorService`` instance.
            ``close()`` releases it; tests should call ``close()`` (or use
            the orchestrator as a context manager) to release the pool.
            When supplied, the caller owns lifecycle and the orchestrator
            NEVER calls ``shutdown`` on it.
        parallel_pass_timeout_seconds: bound on the Contradiction worker
            future join.  Timeout produces PIPELINE_ERROR + rollback.
        parallel_pass_max_workers: ``max_workers`` for the orchestrator-
            owned executor (ignored when ``executor`` is provided).  Caps
            the total number of live contradiction worker threads so
            repeated timeouts cannot accumulate workers without bound;
            see ``DEFAULT_PARALLEL_PASS_MAX_WORKERS`` for the rationale.

    Executor-lifecycle contract (Codex P1 round 8 / owner direction):
        Orchestrator-owned executor is created once in ``__init__`` and
        lives until ``close()``.  Per-turn ``submit()`` queues a fresh
        future; on timeout the orchestrator calls ``future.cancel()``
        (which cancels queued-not-started work but cannot interrupt a
        running provider call).  Already-running contradiction workers
        run to natural completion — they hold one executor slot apiece
        until done.  Total live workers are bounded by ``max_workers``.
        Contradiction has no DB I/O, so a hung worker is side-effect-
        free for canon and only blocks one queue slot.
    """

    def __init__(
        self,
        intent_classifier: IntentClassifierService,
        context_builder: ContextBuilderService,
        safety_service: SafetyService,
        planner_service: PlannerService,
        writer_service: WriterService,
        extractor_service: ExtractorService,
        contradiction_service: ContradictionService,
        session_factory: Callable[[], Session],
        safety_policy: CapabilityProfileAwareSafetyPolicy,
        provider_resolver: ProviderResolver,
        mode_resolver: ModeResolver | None = None,
        executor: ThreadPoolExecutor | None = None,
        parallel_pass_timeout_seconds: float = DEFAULT_PARALLEL_PASS_TIMEOUT_SECONDS,
        parallel_pass_max_workers: int = DEFAULT_PARALLEL_PASS_MAX_WORKERS,
        rpg_adjudication_service: RpgAdjudicationPassService | None = None,
        rpg_session_sheet_resolver: (
            Callable[[UUID], tuple[RpgSessionState, TurnCharacter]] | None
        ) = None,
        rpg_session_resolver: Callable[[UUID], RpgSessionState | None] | None = None,
        #: CRD Issue 2b: the durable in-flight lease around RPG turns, and the
        #: post-turn processing of held rule changes and adoptions.
        rpg_turn_hold: RpgTurnHold | None = None,
        rpg_dice_service: DiceService | None = None,
        #: CRD Issue 15b: persists a turn that pauses for the Sojourner as
        #: an action-resolution sequence, gates in-character input on it and
        #: completes it on the final narration.
        rpg_sequence_service: ActionResolutionService | None = None,
        rpg_visible_state_service: RpgVisibleStateService | None = None,
        branching_writer_service: BranchingWriterService | None = None,
        branching_session_resolver: (
            Callable[[UUID], BranchingSessionState | None] | None
        ) = None,
        branching_visible_state_service: BranchingVisibleStateService | None = None,
        branching_selection_service: BranchSelectionValidationService | None = None,
        branching_ooc_config_extractor: (
            BranchingOocConfigExtractorService | None
        ) = None,
        writing_session_resolver: (
            Callable[[UUID], WritingSessionState | None] | None
        ) = None,
        writing_visible_state_service: WritingVisibleStateService | None = None,
        writing_ooc_config_extractor: WritingOocConfigExtractorService | None = None,
        retrieval_write_service: RetrievalIngestionServiceLike | None = None,
        retrieval_query_builder: RetrievalQueryBuilderLike | None = None,
        rolling_summary_pass_service: RollingSummaryPassService | None = None,
        rpg_setup_writer_service: RpgSetupWriterService | None = None,
        #: Issue #211 (mapper M1): the per-Turn scene consult, movement
        #: resolution and staging of the spatial record's next revision.
        spatial_turn_service: SpatialTurnService | None = None,
        narration_recorder: NarrationRecorder | None = None,
        #: Issue #211: a Branching story's map, drawn moves the story judges.
        branching_scene_service: BranchingSceneService | None = None,
        #: CRD Issue 15d: the story's sheet correction held for the
        #: GameMaster (``services.rpg_sheet.HeldCorrection``), if one waits.
        rpg_correction_loader: Callable[[UUID], Any] | None = None,
        #: CRD Issue 15d (anomaly questions): the code-owned reply to an RPG
        #: OOC question about an unexpected outcome, or ``None`` for any other
        #: question (``pipeline.rpg.ooc_outcomes``). A reply is delivered
        #: instead of the OOC Writer's, so no model with the hidden Story
        #: Bible composes it.
        rpg_ooc_outcomes: Callable[[UUID, str], Answer | None] | None = None,
    ) -> None:
        self._intent_classifier = intent_classifier
        self._context_builder = context_builder
        self._safety_service = safety_service
        self._planner_service = planner_service
        self._writer_service = writer_service
        self._extractor_service = extractor_service
        self._contradiction_service = contradiction_service
        self._session_factory = session_factory
        self._safety_policy = safety_policy
        self._provider_resolver = provider_resolver
        self._mode_resolver: ModeResolver = mode_resolver or _default_mode_resolver(
            session_factory
        )
        self._rpg_adjudication_service = rpg_adjudication_service
        self._rpg_session_sheet_resolver = rpg_session_sheet_resolver
        self._rpg_session_resolver = rpg_session_resolver
        self._rpg_turn_hold = rpg_turn_hold
        self._rpg_correction_loader = rpg_correction_loader
        self._rpg_ooc_outcomes = rpg_ooc_outcomes
        self._rpg_dice_service = rpg_dice_service
        self._rpg_sequence_service = rpg_sequence_service
        self._rpg_visible_state_service = rpg_visible_state_service
        self._branching_writer_service = branching_writer_service
        self._branching_session_resolver = branching_session_resolver
        self._branching_visible_state_service = branching_visible_state_service
        self._branching_selection_service = branching_selection_service
        self._branching_ooc_config_extractor = branching_ooc_config_extractor
        self._writing_session_resolver = writing_session_resolver
        self._writing_visible_state_service = writing_visible_state_service
        self._writing_ooc_config_extractor = writing_ooc_config_extractor
        self._retrieval_write_service = retrieval_write_service
        self._retrieval_query_builder = retrieval_query_builder
        # ADR-006b: always present -- a due compression is never skipped.
        self._rolling_summary_pass = (
            rolling_summary_pass_service or RollingSummaryPassService()
        )
        # ADR-015c: the RPG setup Writer envelope (same WRITER pass).
        self._rpg_setup_writer = rpg_setup_writer_service or RpgSetupWriterService()
        self._spatial = spatial_turn_service
        # Issue #211 M3: places the narration establishes, recorded with the
        # Turn (RPG Mode).
        self._narration = narration_recorder
        self._branching_scene = branching_scene_service
        self._provided_executor = executor
        # Owned executor is created once and reused for the lifetime of
        # this instance — see the Executor-lifecycle contract above.
        self._owned_executor: ThreadPoolExecutor | None = (
            ThreadPoolExecutor(
                max_workers=parallel_pass_max_workers,
                thread_name_prefix="orchestrator-contradiction",
            )
            if executor is None
            else None
        )
        self._timeout = parallel_pass_timeout_seconds
        self._ooc_handler_prompt: str = load_ooc_handler_prompt()
        self._rpg_ooc_handler_prompt: str = load_rpg_ooc_handler_prompt()
        self._branching_ooc_handler_prompt: str = load_branching_ooc_handler_prompt()
        self._writing_ooc_handler_prompt: str = load_writing_ooc_handler_prompt()

    @property
    def spatial_turn_service(self) -> SpatialTurnService | None:
        """The mapper's per-Turn service (issue #211), for the route
        pre-check and the scene view; ``None`` when the mapper isn't wired."""
        return self._spatial

    @property
    def branching_scene_service(self) -> BranchingSceneService | None:
        """A Branching story's map (issue #211): its view and the drawn
        route's pre-check; ``None`` when the mapper isn't wired."""
        return self._branching_scene

    def close(self) -> None:
        """Release the orchestrator-owned executor.

        No-op when an executor was injected via the constructor — that
        executor's lifecycle is caller-owned.  Safe to call multiple
        times.  Uses ``shutdown(wait=False, cancel_futures=True)`` so
        queued-not-started workers are cancelled and the call does not
        block on still-running workers (Contradiction has no DB I/O, so
        the leak is bounded and side-effect-free).
        """
        if self._owned_executor is not None:
            self._owned_executor.shutdown(wait=False, cancel_futures=True)
            self._owned_executor = None

    def __enter__(self) -> OrchestratorService:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def orchestrate_turn(
        self,
        story_id: UUID,
        node_id: UUID,
        user_input: str,
        sojourner_id: UUID,
        access_path: RuntimeAccessPath,
        *,
        request_risk_signal: bool = False,
        writing_turn_request: WritingTurnRequest | None = None,
        drawn_route: DrawnRoute | None = None,
        correction_only: bool = False,
        correction_request: bool = False,
        ooc_error_only: bool = False,
    ) -> OrchestrationResult:
        """Run one full Sojourn Turn, bracketed by the RPG turn lease.

        ``correction_only`` (CRD Issue 15d, Owner decision of 2026-12-08):
        the Turn was admitted only because the story holds a sheet
        correction. It is delivered only if it settles or defers that
        correction; any other outcome is a pipeline error, nothing written.

        ``ooc_error_only`` (CRD Issue 15d, #231 diagnostic billing): the Turn
        was admitted only because the route's read-only OOC check found the
        question names an outcome whose records contradict each other. It
        is delivered only as an RPG OOC Turn whose own check confirms that
        error; any other outcome is a pipeline error, nothing written. With
        ``correction_only`` too, an in-character Turn follows the correction
        rule and an OOC one this rule.

        ``correction_request``: the route validated the play view's explicit
        correction request against a held correction. It implies
        ``correction_only`` and replaces intent classification with a fixed
        in-character intent.

        For an RPG story with the CRD Issue 2b hold wired, a durable lease is
        committed before the turn reads any character binding, so a shared rule
        change cannot activate underneath it. The lease is released once the
        turn's transaction has ended, then held changes and adoptions for the
        story are processed. A turn whose lease cannot be taken fails typed,
        before any work.
        """
        lease: str | None = None
        if self._rpg_turn_hold is not None:
            try:
                if self._mode_resolver(story_id) is StoryMode.RPG:
                    lease = self._rpg_turn_hold.acquire(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    _synthesize_intent(user_input),
                    {},
                    time.perf_counter(),
                    f"rpg turn lease could not be taken: {exc}",
                )
        try:
            return self._orchestrate_turn(
                story_id,
                node_id,
                user_input,
                sojourner_id,
                access_path,
                request_risk_signal=request_risk_signal,
                writing_turn_request=writing_turn_request,
                drawn_route=drawn_route,
                correction_only=correction_only or correction_request,
                correction_request=correction_request,
                ooc_error_only=ooc_error_only and not correction_request,
            )
        finally:
            if lease is not None:
                assert self._rpg_turn_hold is not None
                self._rpg_turn_hold.finish(story_id, lease)

    def _orchestrate_turn(
        self,
        story_id: UUID,
        node_id: UUID,
        user_input: str,
        sojourner_id: UUID,
        access_path: RuntimeAccessPath,
        *,
        request_risk_signal: bool = False,
        writing_turn_request: WritingTurnRequest | None = None,
        drawn_route: DrawnRoute | None = None,
        correction_only: bool = False,
        correction_request: bool = False,
        ooc_error_only: bool = False,
    ) -> OrchestrationResult:
        """Run one full Sojourn Turn end-to-end.

        Returns a typed ``OrchestrationResult`` matching one of the eight
        ``PipelineDisposition`` values.  Construction-time invariants on
        the result enforce the spec's per-disposition field matrix.
        """
        turn_start = time.perf_counter()
        latency: dict[str, int] = {}

        # 0. Resolve provider binding for this turn.
        #
        # Fail-fast before any model call.  ProviderConfigError and any other
        # exception from the resolver map to PIPELINE_ERROR per the
        # orchestrator's exhaustive terminal-state contract.
        try:
            binding = self._provider_resolver.resolve_for_turn(
                access_path, sojourner_id
            )
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                _synthesize_intent(user_input),
                latency,
                turn_start,
                f"provider resolution failed: {exc}",
            )

        # 1. Intent classification.
        #
        # Round 6 remediation (PR #126 P1): classification is routed through
        # `binding.adapter` (resolved in step 0), the same selected
        # hosted/BYOK access path every other pass uses -- not a standalone
        # process-hosted key. `IntentClassifierService.classify` may raise
        # the typed `IntentClassificationError` (parse / validation failure),
        # a `ProviderRefusalError` (content-policy refusal), OR any untyped
        # runtime failure from the model caller (transport error, provider
        # hiccup, etc.).
        #
        # Round 7 remediation (PR #126 P2): a `ProviderRefusalError` is now
        # caught before the broad exception handler and mapped to
        # `REFUSED_BY_PROVIDER` with `provider_refusal` populated -- the same
        # `_build_result(...)` pattern Planner/Writer/Extractor/Contradiction
        # use, per Architecture Invariant 5 ("Provider refusals are typed
        # pass failures, not Safety verdicts"). Collapsing a content-policy
        # refusal into PIPELINE_ERROR would drop `provider_refusal` and make
        # a content-policy decision look like an infrastructure failure. No
        # real `IntentClassificationResult` exists yet at this point (the
        # classifier failed before producing one), so `_synthesize_intent`
        # supplies the same neutral placeholder used by every other
        # pre-classification failure path. All other classifier failures
        # (parser/schema/transport/unexpected) still map to typed
        # PIPELINE_ERROR, unchanged.
        # Round 8 remediation (PR #126 P1): a fresh, per-turn capture -- not a
        # shared/global holder -- lets the caller below expose the classifier's
        # provider usage without a second provider call. See
        # `_ClassifierUsageCapture`.
        classifier_usage_capture = _ClassifierUsageCapture()
        try:
            if correction_request:
                # CRD Issue 15d: the server-validated correction request has a
                # code-owned intent (as a resume does); its ruling never
                # depends on classifying filler text.
                intent_result = _synthesize_resume_intent(user_input)
            else:
                intent_caller = _make_intent_classifier_caller(
                    binding.adapter,  # type: ignore[arg-type]
                    sojourner_id,
                    classifier_usage_capture,
                )
                intent_result, classify_ms = _timed(
                    lambda: self._intent_classifier.classify(
                        user_input, story_id, model_caller=intent_caller
                    )
                )
                latency["intent"] = classify_ms
        except ProviderRefusalError as exc:
            return self._build_result(
                PipelineDisposition.REFUSED_BY_PROVIDER,
                _synthesize_intent(user_input),
                latency,
                turn_start,
                provider_refusal=exc.refusal,
                intent_classifier_usage=_extract_classifier_usage(
                    classifier_usage_capture
                ),
            )
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                _synthesize_intent(user_input),
                latency,
                turn_start,
                f"intent classification failed: {exc}",
                intent_classifier_usage=_extract_classifier_usage(
                    classifier_usage_capture
                ),
            )
        # Classification succeeded, so `_call` (inside `intent_caller`) always
        # ran and populated the capture -- carried into every terminal result
        # from here on so hosted settlement can account for classifier spend.
        intent_classifier_usage = _extract_classifier_usage(classifier_usage_capture)

        def _stamp_classifier_usage(result: OrchestrationResult) -> OrchestrationResult:
            """Carry this turn's classifier usage onto a result built deep
            inside `_run_narrative`/`_run_ooc` (and everything nested under
            them) without threading a new parameter through every nested
            call site -- `model_copy` does not re-run the disposition
            validator, which is fine here since this field is additive and
            outside the disposition-population invariant matrix."""
            if intent_classifier_usage is None:
                return result
            return result.model_copy(
                update={"intent_classifier_usage": intent_classifier_usage}
            )

        # 2. Early mode resolution (P2-2: must happen before context assembly so
        # we know whether to build a RuleSliceRequest for the stable prefix).
        try:
            story_mode: StoryMode = self._mode_resolver(story_id)
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result, latency, turn_start, f"mode resolution failed: {exc}"
            )

        # 2a. For RPG adjudicating intents with adjudication wired, resolve
        # session/sheet early so the RuleSliceRequest can be built before
        # context assembly (stable-prefix-once invariant: context is built
        # exactly once, with the rule slice already determined).
        rule_slice_request: RuleSliceRequest | None = None
        pre_session_state: RpgSessionState | None = None
        pre_sheet: TurnCharacter | None = None
        if (
            story_mode is StoryMode.RPG
            and intent_result.intent_type in _ADJUDICATING_INTENT_TYPES
            and self._rpg_adjudication_service is not None
        ):
            if self._rpg_session_sheet_resolver is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "RPG adjudication wired without session/sheet resolver",
                )
            try:
                pre_session_state, pre_sheet = self._resolve_rpg_turn(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    _rpg_resolution_failure(exc),
                )
            # The resolver enforces the character's exact recorded binding
            # (CRD Issue 2b): a stale, unpublished, quarantined or invalid
            # binding raised above and failed the turn. Which mechanics an
            # adjudicating turn selects is CRD Issue 15c's selection contract,
            # so no rule slice is requested here.

        # 2a-retrieval. Build the retrieval query request before context
        # assembly (ADR-018 D8) — orchestrator-owned and deterministic,
        # mirroring the RuleSliceRequest pattern above. This is a pre-context
        # read/query-construction step, not the post-commit Chroma
        # ingestion/write path (ADR-018 D7's best-effort swallow applies only
        # to that write path) -- a query-build failure here is a
        # context-assembly failure and must fail the turn with a typed
        # PIPELINE_ERROR, not silently proceed with retrieval memory omitted
        # (Codex review, PR #119 round 8). No configured builder at all
        # (``None``) remains a valid no-retrieval turn.
        retrieval_query_request: RetrievalQueryRequest | None = None
        if self._retrieval_query_builder is not None:
            try:
                retrieval_query_request = (
                    self._retrieval_query_builder.build_query_request(
                        story_id, user_input, story_mode, intent_result
                    )
                )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"retrieval query construction failed: {exc}",
                )

        # 2b. Context assembly (once per turn).
        try:
            ctx, _, ctx_ms = self._build_context(
                story_id,
                user_input,
                intent_result,
                mode=story_mode,
                rule_slice_request=rule_slice_request,
                retrieval_query_request=retrieval_query_request,
            )
            latency["context"] = ctx_ms
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result, latency, turn_start, f"context assembly failed: {exc}"
            )

        # 2c. Writing session pre-resolve and stable prefix extension (once per turn).
        # Must run after context assembly and before any pass so the persona fragment
        # is in the stable prefix that all passes share (Invariant 7).
        pre_writing_state: WritingSessionState | None = None
        if story_mode is StoryMode.WRITING:
            if self._writing_session_resolver is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "writing session resolver not wired for WRITING turn;"
                    " cannot determine play status or inject persona context",
                )
            try:
                pre_writing_state = self._writing_session_resolver(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"writing session resolution failed: {exc}",
                )
            if pre_writing_state is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "writing session not found for story;"
                    " cannot determine play status or inject persona context",
                )
            # IN_PLAY turns require a configured persona present in the registry.
            # SETUP turns have no persona yet; the base mode contract handles setup.
            # (ADR-017 Decision 9: setup gating is via play_status check in code.)
            if pre_writing_state.play_status is WritingPlayStatus.IN_PLAY:
                if pre_writing_state.persona_id is None:
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        "writing IN_PLAY session has no persona_id;"
                        " persona must be configured before Writing output proceeds",
                    )
                if self._writing_visible_state_service is None:
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        "writing visible state service not wired for IN_PLAY turn;"
                        " cannot validate persona before Writing output proceeds",
                    )
                try:
                    from afterworlds.modes.personas.registry import (  # noqa: PLC0415
                        SupportedMode as _SM_W,
                    )

                    self._writing_visible_state_service.registry.get_profile(
                        pre_writing_state.persona_id, _SM_W.WRITING
                    )
                except (KeyError, ValueError) as exc:
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        f"writing IN_PLAY persona_id"
                        f" {pre_writing_state.persona_id!r}"
                        f" not found in registry: {exc}",
                    )
            # Extend stable prefix with persona fragment + authoring controls.
            # SETUP turns may have no persona yet; injection is best-effort and
            # render_context_appendix returns "" when persona_id is None.
            if self._writing_visible_state_service is not None:
                try:
                    _svc = self._writing_visible_state_service
                    _appendix = _svc.render_context_appendix(pre_writing_state)
                    if _appendix:
                        ctx = _extend_system_prompt(ctx, _appendix)
                except Exception:  # noqa: BLE001
                    pass  # best-effort; IN_PLAY persona was already validated above

        is_ooc = intent_result.intent_type is IntentType.OOC
        if (correction_only or ooc_error_only) and (
            story_mode is not StoryMode.RPG
            or (is_ooc and not ooc_error_only)
            or (not is_ooc and not correction_only)
        ):
            # CRD Issue 15d: the held-correction waiver admits that
            # correction's Turn, which only the RPG narrative path settles;
            # the confirmed-error waiver admits only an RPG OOC Turn.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                (
                    _CORRECTION_ONLY_REFUSAL
                    if correction_only
                    else _OOC_ERROR_ONLY_REFUSAL
                ),
            )

        # OOC short-circuit owns its own pipeline shape.
        # OOC while a sequence is unresolved: the gate below is deliberately
        # skipped for OOC turns (15b-31); OOC never alters the sequence.
        if intent_result.intent_type is IntentType.OOC:
            return _stamp_classifier_usage(
                self._run_ooc(
                    ctx,
                    story_id,
                    node_id,
                    sojourner_id,
                    intent_result,
                    binding,
                    latency,
                    turn_start,
                    request_risk_signal,
                    story_mode=story_mode,
                    pre_writing_state=pre_writing_state,
                    ooc_error_only=ooc_error_only,
                )
            )

        # Sequence-aware in-character gate (CRD Issue 15b, 15b-31): while the
        # story has an unresolved action-resolution sequence (a pending roll, a
        # pending decision, or one ready for narration), ordinary in-character
        # input is blocked and redirected. Runs before Planner, so no provider
        # call is made.
        if story_mode == StoryMode.RPG and self._rpg_sequence_service is not None:
            try:
                unresolved = self._rpg_sequence_service.unresolved(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"action sequence lookup failed: {exc}",
                )
            if unresolved is not None:
                return self._build_result(
                    PipelineDisposition.BLOCKED_PENDING_ROLL,
                    intent_result,
                    latency,
                    turn_start,
                    pending_roll_redirect_message=unresolved.redirect_message,
                )

        # Pre-resolve Branching session state once for INTERACTION_REJECTED check
        # and for the narrative path (HYBRID/TRUE_CYOA).  Modeled on the RPG
        # pre_session_state pattern: resolve once, thread through as _pre_branching_state.  # noqa: E501
        pre_branching_state: BranchingSessionState | None = None
        if story_mode is StoryMode.BRANCHING:
            # In-play interaction-style enforcement (TRUE_CYOA freeform
            # rejection, BRANCH_CHOICE validation) and writer routing all depend
            # on the resolved Branching session state to distinguish setup,
            # FREEFORM_ONLY, HYBRID, TRUE_CYOA, and play status.  Without the
            # resolver we cannot prove the turn is one of the "unchanged" paths,
            # so fail closed before any interaction-style enforcement or
            # writer-routing decision rather than silently proceeding with
            # pre_branching_state=None (which would skip in-play HYBRID/TRUE_CYOA
            # enforcement and downgrade to the prose Writer).
            if self._branching_session_resolver is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "branching session resolver not wired for BRANCHING turn;"
                    " cannot determine interaction style or play status",
                )
            try:
                pre_branching_state = self._branching_session_resolver(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branching session resolution failed: {exc}",
                )
            # A wired resolver returning None means the Branching session
            # row/state is missing or corrupt.  Fail closed: without state we
            # cannot prove the turn is setup, FREEFORM_ONLY, HYBRID, or
            # TRUE_CYOA, so treating None as "setup" or "FREEFORM_ONLY" would
            # silently skip in-play enforcement and downgrade to the prose
            # Writer.  Error before any interaction-style enforcement,
            # branch-choice validation, writer routing, or LLM call.
            if pre_branching_state is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "branching session state missing or corrupt for BRANCHING"
                    " turn; resolver returned None",
                )

        # INTERACTION_REJECTED: True CYOA mode rejects non-OOC freeform input.
        # Runs after the OOC short-circuit (OOC is always valid) and after the
        # pending-roll intercept (RPG-only).  No LLM call, no Turn, no canon.
        # Gated on in_play: during setup, TRUE_CYOA setup confirmation and
        # clarification route through the ordinary prose Writer path per
        # ADR-016 Decision 3; interaction-style enforcement is in-play only.
        if (
            pre_branching_state is not None
            and pre_branching_state.play_status is BranchingPlayStatus.IN_PLAY
            and pre_branching_state.interaction_style is InteractionStyle.TRUE_CYOA
            and intent_result.intent_type is not IntentType.BRANCH_CHOICE
        ):
            return self._build_result(
                PipelineDisposition.INTERACTION_REJECTED,
                intent_result,
                latency,
                turn_start,
                interaction_rejection_reason=InteractionRejectionReason.INVALID_FOR_INTERACTION_STYLE,
                interaction_rejection_message=(
                    "True CYOA mode requires explicit branch selection"
                    " (e.g., 'I choose option 2')."
                    " Freeform narrative input is not valid in this mode."
                    " Use [OOC] to switch to Hybrid mode."
                ),
            )

        # Fail closed: an in-play HYBRID/TRUE_CYOA BRANCH_CHOICE requires the
        # BranchSelectionValidationService.  Without it we cannot validate the
        # selection against the presented option set; treating the choice as
        # freeform narrative input would bypass the typed branch-card contract
        # and proceed to generation with selected_branch_context=None.  This
        # guard is in-play only, so setup rows stay on the existing wired-only
        # validation path ("setup unchanged").  Must precede any LLM call, Turn
        # persistence, canon mutation, or provider billing.
        if (
            pre_branching_state is not None
            and pre_branching_state.play_status is BranchingPlayStatus.IN_PLAY
            and intent_result.intent_type is IntentType.BRANCH_CHOICE
            and pre_branching_state.interaction_style
            in (
                InteractionStyle.HYBRID,
                InteractionStyle.TRUE_CYOA,
            )
            and self._branching_selection_service is None
        ):
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "branch selection validation service not wired for in-play"
                " HYBRID/TRUE_CYOA branch choice; refusing unvalidated"
                " selection",
            )

        # INTERACTION_REJECTED: validate BRANCH_CHOICE selection against the
        # presented option set from the current node's mode_metadata.branching.
        # Runs for in-play HYBRID and TRUE_CYOA when intent is BRANCH_CHOICE.
        # Branch-choice validation is an in-play rail: a setup row routes through
        # the prose setup-confirmation path per ADR-016 Decision 3 even when the
        # selection service is wired and the classifier emits BRANCH_CHOICE, so
        # this block is gated on IN_PLAY to match the missing-service guard above.
        # No LLM call, no Turn, no canon mutation on rejection.
        pre_selected_context: SelectedBranchContext | None = None
        if (
            pre_branching_state is not None
            and pre_branching_state.play_status is BranchingPlayStatus.IN_PLAY
            and intent_result.intent_type is IntentType.BRANCH_CHOICE
            and pre_branching_state.interaction_style
            in (
                InteractionStyle.HYBRID,
                InteractionStyle.TRUE_CYOA,
            )
            and self._branching_selection_service is not None
        ):
            from afterworlds.models.node import (
                BranchingNodeMetadata,
                PersistedBranchOption,
            )
            from afterworlds.pipeline.branching.models import (
                BranchSelectionValidationVerdict,
            )

            # A DB/session/crud failure while reading the presented option set
            # is an operational fault, not invalid user input — surface it as
            # PIPELINE_ERROR before any validate() call.  A successful read that
            # yields no options (node missing, non-branching metadata, or empty
            # branch_options) is a valid empty set; the validator then returns
            # INVALID_BRANCH_SELECTION.
            _presented_options: list[PersistedBranchOption] = []
            _lineage_ok = True
            try:
                with self._session_factory() as _read_session:
                    from afterworlds.persistence.crud.node import (
                        get_node as _get_node,
                    )
                    from afterworlds.persistence.crud.node import (
                        node_belongs_to_story as _nbs,
                    )

                    # Lineage guard: never read branch-card options for a node
                    # that does not belong to this story.  Foreign-story option
                    # labels must not reach the selection validator or any
                    # rejection text — fail closed with a generic lineage error
                    # before the options are read.
                    if not _nbs(_read_session, node_id, story_id):
                        _lineage_ok = False
                    else:
                        _current_node = _get_node(_read_session, node_id)
                        if _current_node is not None and isinstance(
                            _current_node.mode_metadata, BranchingNodeMetadata
                        ):
                            _presented_options = list(
                                _current_node.mode_metadata.branch_options
                            )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branch-card read failed: {exc}",
                )

            if not _lineage_ok:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branch-choice lineage check failed: node {node_id} does"
                    f" not belong to story {story_id}",
                )

            _sel_result = self._branching_selection_service.validate(
                intent_result.raw_input,
                _presented_options,
            )
            if _sel_result.verdict is BranchSelectionValidationVerdict.REJECT:
                return self._build_result(
                    PipelineDisposition.INTERACTION_REJECTED,
                    intent_result,
                    latency,
                    turn_start,
                    interaction_rejection_reason=_sel_result.rejection_reason,
                    interaction_rejection_message=(
                        _sel_result.rejection_message
                        or "Branch selection was rejected."
                    ),
                )
            pre_selected_context = _sel_result.selected_context

        # 2e. Issue #211: the per-Turn scene consult (one read, no model
        # call). Whether the Sojourner has the view open never reaches here,
        # so opening, closing or auto-opening it can't change the Turn. The
        # scene and the intended move go after the stable prefix, in the
        # ledger every pass renders; the stable prefix is untouched.
        scene: SceneTurn | None = None
        branching_scene: BranchingScene | None = None
        if story_mode is StoryMode.RPG and self._spatial is not None:
            try:
                scene = self._spatial.prepare(story_id, user_input, drawn_route)
            except RouteRefused as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"spatial route refused: {exc.reason}",
                )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"spatial consult failed: {exc}",
                )
            if scene is not None:
                ctx.pass_forward_ledger.add("spatial_scene", scene.planner_text())
        elif (
            story_mode is StoryMode.BRANCHING
            and self._narration is not None
            and self._branching_scene is not None
        ):
            # Issue #211 (ADR-015 Decision 14): the branch's own scene, and a
            # drawn move with what lies along it. The story judges how far
            # it gets; nothing is priced.
            try:
                branching_scene = self._branching_scene.prepare(
                    story_id, node_id, drawn_route
                )
            except RouteRefused as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"spatial route refused: {exc.reason}",
                )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"spatial consult failed: {exc}",
                )
            if branching_scene is not None:
                ctx.pass_forward_ledger.add(
                    "spatial_scene", branching_scene.planner_text()
                )
        elif drawn_route is not None:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "a drawn route needs a story with the mapper wired",
            )
        elif story_mode is StoryMode.BRANCHING and self._narration is not None:
            # Issue #211 M4: Branching keeps the same record and gives every
            # pass the same scene; what happens there is the story's
            # judgment, recorded from the narration, with no dice or rules.
            try:
                with self._session_factory() as _scene_session:
                    branching_text = self._narration.scene_text(
                        _scene_session, story_id
                    )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"spatial consult failed: {exc}",
                )
            if branching_text is not None:
                ctx.pass_forward_ledger.add("spatial_scene", branching_text)

        return _stamp_classifier_usage(
            self._run_narrative(
                ctx,
                story_id,
                node_id,
                sojourner_id,
                intent_result,
                binding,
                latency,
                turn_start,
                request_risk_signal,
                story_mode,
                _pre_session_state=pre_session_state,
                _pre_sheet=pre_sheet,
                _pre_branching_state=pre_branching_state,
                _pre_selected_context=pre_selected_context,
                _pre_writing_state=pre_writing_state,
                writing_turn_request=writing_turn_request,
                _scene=scene,
                _branching_scene=branching_scene,
                correction_only=correction_only,
            )
        )

    # ------------------------------------------------------------------
    # Narrative path
    # ------------------------------------------------------------------

    def _run_narrative(
        self,
        ctx: AssembledContext,
        story_id: UUID,
        node_id: UUID,
        sojourner_id: UUID,
        intent_result: IntentClassificationResult,
        binding: TurnProviderBinding,
        latency: dict[str, int],
        turn_start: float,
        request_risk_signal: bool,
        story_mode: StoryMode,
        *,
        _pre_session_state: RpgSessionState | None = None,
        _pre_sheet: TurnCharacter | None = None,
        _pre_branching_state: BranchingSessionState | None = None,
        _pre_selected_context: SelectedBranchContext | None = None,
        _pre_writing_state: WritingSessionState | None = None,
        writing_turn_request: WritingTurnRequest | None = None,
        story_start: bool = False,
        _scene: SceneTurn | None = None,
        _route_resume: Delivery | None = None,
        _branching_scene: BranchingScene | None = None,
        correction_only: bool = False,
    ) -> OrchestrationResult:
        # 3. Input Safety Preflight, conditional. A chosen route's Turn adds
        # no Sojourner prose: its input was checked on the announce Turn
        # (15b-22), and a route option is a code-owned answer.
        input_safety: SafetyResult | None = None
        preflight_ctx = SafetyPolicyContext(
            eligible_writer_routes=binding.eligible_writer_routes,
            request_risk_signal=request_risk_signal,
            access_path=binding.access_path,
        )
        if _route_resume is None and self._safety_policy.should_run_input_preflight(
            preflight_ctx
        ):
            try:
                input_safety, ms = _timed(
                    lambda: self._safety_service.check(
                        ctx,
                        ctx.volatile_suffix.current_input,
                        SafetyTarget.INPUT,
                        provider=ScopedProviderAdapter(binding.adapter, sojourner_id),  # type: ignore[arg-type]
                    )
                )
                latency["input_safety"] = ms
            except SafetyPassError as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"input safety failed: {exc}",
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"input safety unexpected error: {exc}",
                )
            assert input_safety is not None  # noqa: S101 — mypy narrowing
            if input_safety.verdict is SafetyVerdict.BLOCK:
                return self._build_result(
                    PipelineDisposition.BLOCKED_INPUT_SAFETY,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                )

        # 4. Planner.
        try:
            planner_result, ms = _timed(
                lambda: self._planner_service.plan(
                    ctx,
                    provider=ScopedProviderAdapter(binding.adapter, sojourner_id),  # type: ignore[arg-type]
                )
            )
            latency["planner"] = ms
        except ProviderRefusalError as exc:
            return self._build_result(
                PipelineDisposition.REFUSED_BY_PROVIDER,
                intent_result,
                latency,
                turn_start,
                input_safety_result=input_safety,
                provider_refusal=exc.refusal,
            )
        except PlannerPassError as exc:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"planner pass failed: {exc}",
                input_safety_result=input_safety,
            )
        except Exception as exc:  # noqa: BLE001 — see boundary docstring
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"planner unexpected error: {exc}",
                input_safety_result=input_safety,
            )

        ctx.pass_forward_ledger.add("planner", _serialize_planner(planner_result))

        # Preallocate writer_turn_id before adjudication: a turn that starts an
        # action-resolution sequence records it as its originating turn.
        writer_turn_id = uuid4()

        # Issue #211: movement resolves in code after the Planner and before
        # the Writer; a fall rolls on the dice rails. The Writer gets the
        # outcome; the Planner never did.
        movement: MoveOutcome | None = None
        triggers: tuple[OpportunityTrigger, ...] = ()
        if _scene is not None and _scene.intent is not None:
            assert self._spatial is not None  # noqa: S101 — set with _scene
            if self._rpg_dice_service is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "a move needs the dice service wired",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            _spatial, _move_dice = self._spatial, self._rpg_dice_service
            try:
                # Issue #211 M2b: Opportunity Attacks the move triggers are
                # checked before any die. With any, the GameMaster decides
                # them and the move resolves after adjudication, stopped
                # where one changed the mover.
                triggers = _spatial.opportunities(_scene)
                if triggers:
                    ctx.pass_forward_ledger.add(
                        "rpg_opportunity_attacks",
                        _spatial.route_text(_scene, triggers),
                    )
                else:
                    # CRD Issue 15d (#231 M1): a fall's protections are
                    # checked on the mover as read before its die.
                    _guarded = _fall_guarded(
                        _move_dice,
                        _scene,
                        lambda: (
                            None
                            if self._rpg_adjudication_service is None
                            else (
                                _pre_sheet
                                if _pre_sheet is not None
                                else self._resolve_rpg_turn(story_id)[1]
                            )
                        ),
                        # No record of the Turn precedes this move.
                        lambda: (self._coordination_now(story_id).document, ()),
                        self._fall_shared(story_id),
                    )
                    movement, move_ms = _timed(
                        lambda: _spatial.resolve(_scene, dice=_guarded)
                    )
                    latency["rpg_movement"] = move_ms
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    _moved(exc),
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            if movement is not None:
                ctx.pass_forward_ledger.add("rpg_movement", outcome_text(movement))

        # --- RPG Adjudication pass (Fork A→A1): runs after Planner, before Writer.
        # Result is held in memory and flushed inside the outer transaction (Fork B→B1).
        adj_result: AdjudicationPassResult | None = None
        rpg_session_id: UUID | None = None
        rpg_character_id: UUID | None = None
        rpg_sheet: TurnCharacter | None = None
        # Threaded to _narrative_persist for the RPG turn-retrieval-marker
        # classification (ADR-018 D6). Resolved independently of adjudication
        # wiring below (Codex #119 P2) — a story can have Retrieval Memory
        # enabled before RPG adjudication is wired, and marker classification
        # must not silently default an unresolved SETUP turn to
        # ORDINARY_NARRATIVE. Remains None only when no session/sheet
        # resolver is wired at all, or resolution fails; the marker-write
        # block below fails closed (typed PIPELINE_ERROR) in that case.
        rpg_play_status: RpgPlayStatus | None = None
        # ADR-015c: the session state this turn resolved, for setup turns.
        rpg_session_state: RpgSessionState | None = None
        # Issue #211: whether the move's fall reached the record path below.
        fall_recorded = False
        focus_recorded = False

        if story_mode == StoryMode.RPG and self._rpg_adjudication_service is not None:
            if (
                self._rpg_session_sheet_resolver is None
                or self._rpg_dice_service is None
            ):
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "RPG adjudication wired without session/sheet resolver"
                    " or dice service",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            # Use pre-resolved values from early phase (P2-2) when available to
            # avoid a second resolver call for the same story within the same turn.
            _sh: TurnCharacter | None
            if _pre_session_state is not None:
                _ss: RpgSessionState = _pre_session_state
                _sh = _pre_sheet
            else:
                try:
                    _ss, _sh = self._resolve_rpg_turn(story_id)
                except Exception as exc:  # noqa: BLE001
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        _rpg_resolution_failure(exc),
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
            session_state = _ss
            rpg_session_id = session_state.session_id
            rpg_play_status = session_state.play_status
            rpg_session_state = session_state
            if _sh is not None:
                rpg_character_id = _sh.sheet_id
                rpg_sheet = _sh
            # Gate: skip adjudication for setup turns. play_status SETUP covers
            # character creation and world-setup turns that flow through
            # _run_narrative (OOC turns are already short-circuited upstream).
            # An IN_PLAY character whose recorded state is not ready for its
            # binding fails the turn typed, naming what is missing (CRD Issue
            # 2b): skipping mechanics silently would degrade the turn.
            _adj_svc = self._rpg_adjudication_service
            if session_state.play_status is RpgPlayStatus.IN_PLAY and _sh is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "[missing_state] an in-play RPG story has no recorded"
                    " character state",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            sheet = _sh
            if (
                session_state.play_status is RpgPlayStatus.IN_PLAY
                and sheet is not None
                and not _adj_svc.is_adjudicable(sheet)
            ):
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "[missing_state] rpg character state is not ready for its"
                    " rules binding: " + "; ".join(str(f) for f in sheet.readiness[:8]),
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            if session_state.play_status is RpgPlayStatus.IN_PLAY and sheet is not None:
                # Use local to narrow from DiceService | None for the lambda capture.
                _dice_svc = self._rpg_dice_service
                _route = _scene.route_choice if _scene is not None else None
                # CRD Issue 15d (Owner ruling of 2026-12-07): a sheet
                # correction held for the GameMaster is settled first, in a
                # Turn that resolves nothing else. A move resolved on the
                # sheet as it was stored, so that Turn carries none.
                _held = None
                if self._rpg_correction_loader is not None:
                    try:
                        _held = self._rpg_correction_loader(story_id)
                    except Exception as exc:  # noqa: BLE001
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            f"held sheet correction could not be read: {exc}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                if correction_only and _held is None:
                    # The hold the waiver admitted this Turn for is gone (settled
                    # by a concurrent Turn): never ask the ordinary GameMaster.
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        _CORRECTION_ONLY_REFUSAL,
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
                if _held is not None and (
                    _route is not None or movement is not None or triggers
                ):
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        "a correction of this character's sheet is waiting for"
                        " the GameMaster; it is settled in a turn without a move",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
                # #231 M2 R7: a flight lost before this Turn (Draconic Flight's
                # 10 minutes run out between Turns) fell when it was lost, so
                # the fall comes first: the Turn's operations read the sheet
                # and the map it leaves (as a paid Step of the Wind's spend).
                _first: AdjudicationPassResult | None = None
                _fell_first = False
                # The predated fall asks: this Turn is that fall alone.
                _fall_alone = False
                if (
                    _scene is not None
                    and _scene.intent is None
                    and _scene.mover is not None
                    and _route is None
                    and _held is None
                    and self._spatial is not None
                    and self._spatial.aloft(_scene, None)
                ):
                    from afterworlds.pipeline.rpg.spatial_turn import (
                        loss_cause as _lost_before,
                    )

                    if _lost_before(sheet, _scene.mover.profile) is not None:
                        try:
                            _early = _fall_first(
                                self._spatial,
                                _scene,
                                sheet,
                                _fall_guarded(
                                    _dice_svc,
                                    _scene,
                                    lambda: sheet,
                                    lambda: (
                                        self._coordination_now(story_id).document,
                                        (),
                                    ),
                                    self._fall_shared(story_id),
                                ),
                                read=lambda: self._coordination_now(story_id),
                                gm_cheating=session_state.gm_cheating,
                                player_rolls=(
                                    session_state.dice_handling
                                    is DiceHandling.PLAYER_ROLLS
                                ),
                                backend=_dice_svc,
                            )
                        except Exception as exc:  # noqa: BLE001
                            # A fall refused before its die reads neutrally.
                            return self._pipeline_error(
                                intent_result,
                                latency,
                                turn_start,
                                _moved(exc),
                                input_safety_result=input_safety,
                                planner_result=planner_result,
                            )
                        if isinstance(_early, str):
                            return self._pipeline_error(
                                intent_result,
                                latency,
                                turn_start,
                                f"movement resolution failed: {_early}",
                                input_safety_result=input_safety,
                                planner_result=planner_result,
                            )
                        if _early is not None:
                            movement, _first, _fall_alone = _early
                            _fell_first = True
                # Issue #211 M2b3c1: GameMaster creatures move on the map as
                # the Sojourner's own move leaves it, and the GameMaster sees
                # the whole map, party members the party hides included.
                _planner: CreatureMovePlanner | None = None
                _gm_map: str | None = None
                _ready_check: ReadyChecker | None = None
                _charge_read: ChargeReader | None = None
                _map_tokens: encounters.MapTokens | None = None
                _placement: aura_reach.Placement | None = None
                _map_flight: bool | None = None
                if _scene is not None:
                    assert self._spatial is not None  # noqa: S101 — set with _scene
                    _base = (
                        self._spatial.scene_after(_scene, movement)
                        if movement is not None
                        else _scene
                    )
                    _planner = self._spatial.creature_planner(_base)
                    _gm_map = self._spatial.gamemaster_map(_base)
                    _ready_check = self._spatial.ready_checker(_base)
                    _charge_read = self._spatial.charge_reader(_base)
                    _map_tokens = encounters.MapTokens(
                        _base.record.map_id,
                        {t.token_id: t.ref for t in _base.truth.tokens},
                        frozenset(
                            t.token_id
                            for t in _base.truth.tokens
                            if t.hidden and t.side != "party"
                        ),
                    )
                    # #231 M1: stated ranges are checked on the landed map.
                    _placement = aura_reach.Placement(_base.truth, _base.player)
                    # #231 M2: whether this scene's service binds flight
                    # geometry (Duet's, unbound today), so a Draconic Flight
                    # start never spends for a flight the map can't carry.
                    _map_flight = rpg_flight.bound(
                        getattr(self._spatial, "flight_geometry", None)
                    )

                # #231 M2: a paid Step of the Wind's Focus Point is spent as
                # the move resolved, before the Turn's operations: they read
                # the pool after it, so their own Focus writes compose with
                # its record (``_with_focus_step``). None left: no die rolls.
                _adj_sheet = sheet
                if _first is not None:
                    # The fall that came first, as the Turn's operations read it.
                    from afterworlds.services.dnd5e_state.turn import (
                        with_effects as _first_effects,
                    )

                    _adj_sheet = _first_effects(sheet, _own_effects(sheet, _first))
                if (
                    movement is not None
                    and movement.focus_step
                    and movement.movement_spent_ft
                    and not (_scene is not None and _scene.stepped)
                ):
                    _stepped_sheet = _focus_spent(sheet)
                    if isinstance(_stepped_sheet, str):
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            f"movement resolution failed: {_stepped_sheet}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    _adj_sheet = _stepped_sheet

                def _adjudicate() -> AdjudicationPassResult:
                    if _fall_alone:
                        # #231 M2: the fall happened before anything this
                        # Turn does and asks first (its die, a reroll, a
                        # Reaction), so, as a route choice, nothing else
                        # resolves this Turn and no model is asked; the
                        # Sojourner acts on the sheet its answer leaves.
                        return AdjudicationPassResult(proposals=(), writer_views=())
                    if _held is not None:
                        return _adj_svc.settle_correction(
                            ctx,
                            sheet,
                            _held,
                            provider=ScopedProviderAdapter(
                                binding.adapter,  # type: ignore[arg-type]
                                sojourner_id,
                            ),
                            story_id=story_id,
                        )
                    if _route is not None:
                        # Issue #211 (ADR-015b 15b-47): the route is the
                        # Sojourner's to choose first; nothing else resolves
                        # this Turn, and no model is asked.
                        return _adj_svc.ask_route(
                            story_id, session_state, sheet, _dice_svc, _route.as_json()
                        )
                    return _adj_svc.adjudicate(
                        ctx,
                        session_state,
                        _adj_sheet,
                        _dice_svc,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                        ),
                        story_id=story_id,
                        originating_turn_id=writer_turn_id,
                        sequences=self._rpg_sequence_service is not None,
                        triggers=triggers,
                        creature_moves=_planner,
                        gamemaster_map=_gm_map,
                        ready_check=_ready_check,
                        charge_read=_charge_read,
                        map_tokens=_map_tokens,
                        placement=_placement,
                        fell=movement is not None and movement.fall is not None,
                        # #231 M2-DSH-01: its Dash checked before any die. A
                        # fall that came first is no move of the Sojourner's.
                        hero_move=None if _fell_first else movement,
                        map_flight=_map_flight,
                    )

                if _route is not None and self._rpg_sequence_service is None:
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        "a route choice needs the action sequence service wired",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
                try:
                    adj_result, adj_ms = _timed(_adjudicate)
                    latency["rpg_adjudication"] = adj_ms
                except ProviderRefusalError as exc:
                    return self._build_result(
                        PipelineDisposition.REFUSED_BY_PROVIDER,
                        intent_result,
                        latency,
                        turn_start,
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        provider_refusal=exc.refusal,
                    )
                except AdjudicationPassError as exc:
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        f"adjudication pass failed: {_told(exc, _placement, sheet)}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
                except Exception as exc:  # noqa: BLE001
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        "adjudication unexpected error: "
                        f"{_told(exc, _placement, sheet)}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
                # All except branches return; adj_result is set at this point.
                assert adj_result is not None  # noqa: S101 — mypy narrowing
                if _first is not None:
                    if (
                        adj_result.sequence is not None
                        or adj_result.completed_sequence is not None
                    ):
                        # As Step of the Wind's record: a sequence's ledger
                        # doesn't join a record the Turn resolved before it.
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            "movement resolution failed: a fall from flight lost "
                            "before this Turn, in a Turn that starts or completes "
                            "an action sequence, is not recorded yet",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    adj_result = adj_result.model_copy(
                        update={
                            "proposals": (*_first.proposals, *adj_result.proposals),
                            "writer_views": (
                                *_first.writer_views,
                                *adj_result.writer_views,
                            ),
                        }
                    )
                    fall_recorded = True
                if triggers:
                    assert _scene is not None  # noqa: S101 — set with triggers
                    stop = next(
                        (t for t in triggers if t.trigger_id == adj_result.stopped_by),
                        None,
                    )
                    # CRD Issue 15d (#231 M1): the fall's protections, on the
                    # mover as this Turn's records leave it, before its die.
                    _after = adj_result
                    _guarded = _fall_guarded(
                        _move_dice,
                        _scene,
                        lambda: None if sheet is None else _fall_mover(sheet, _after),
                        lambda: (
                            (
                                _after.coordination or self._coordination_now(story_id)
                            ).document,
                            _after.proposals,
                        ),
                        self._fall_shared(story_id),
                    )
                    try:
                        movement, move_ms = _timed(
                            lambda: _spatial.resolve(_scene, dice=_guarded, stop=stop)
                        )
                        latency["rpg_movement"] = move_ms
                    except Exception as exc:  # noqa: BLE001
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            _moved(exc),
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    if movement is not None:
                        ctx.pass_forward_ledger.add(
                            "rpg_movement", outcome_text(movement)
                        )
                    if adj_result.sequence is not None:
                        # Issue #211 M2b2: the move paused at *stop* for the
                        # Sojourner; the sequence holds the rest of it.
                        if movement is None or stop is None:
                            return self._pipeline_error(
                                intent_result,
                                latency,
                                turn_start,
                                "an interrupted move paused with no stop",
                                input_safety_result=input_safety,
                                planner_result=planner_result,
                            )
                        from dataclasses import replace as _replace

                        try:
                            _rest = _spatial.continuation(
                                _scene, triggers, movement, stop
                            )
                            # Issue #211 M2b3: the later triggers the mover,
                            # as the attacks before the pause leave it,
                            # can't reach; their attacks never come.
                            assert _scene.mover is not None  # noqa: S101
                            _unreached = _spatial.unreached(
                                _spatial.scene_after(_scene, movement),
                                _rest,
                                _priced_mover(
                                    _scene.mover,
                                    sheet,
                                    (
                                        e
                                        for r in adj_result.proposals
                                        for e in r.sheet_effects
                                    ),
                                    _scene.mover.profile.spent_ft
                                    + movement.movement_spent_ft,
                                ),
                            )
                        except (ValueError, RuntimeError) as exc:
                            return self._pipeline_error(
                                intent_result,
                                latency,
                                turn_start,
                                f"the paused move could not be recorded: {exc}",
                                input_safety_result=input_safety,
                                planner_result=planner_result,
                            )
                        adj_result = adj_result.model_copy(
                            update={
                                "sequence": _replace(
                                    adj_result.sequence,
                                    continuation=_rest,
                                    unreached=_unreached,
                                )
                            }
                        )
                        # #231 M2 R7: a hit before the pause that leaves the
                        # flier aloft without flight brings it down here, on
                        # this Turn (ADR-015b 15b-50), on the sequence's ledger.
                        assert _scene is not None  # noqa: S101 — set with movement
                        try:
                            _here = _landed_fall(
                                _spatial,
                                _scene,
                                movement,
                                sheet,
                                adj_result,
                                gm_cheating=session_state.gm_cheating,
                                player_rolls=(
                                    session_state.dice_handling
                                    is DiceHandling.PLAYER_ROLLS
                                ),
                                backend=_dice_svc,
                                shared=self._fall_shared(story_id),
                            )
                        except Exception as exc:  # noqa: BLE001
                            _here = f"{exc}"
                        if isinstance(_here, str):
                            return self._pipeline_error(
                                intent_result,
                                latency,
                                turn_start,
                                f"movement resolution failed: {_here}",
                                input_safety_result=input_safety,
                                planner_result=planner_result,
                            )
                        if _here is not None:
                            adj_result, movement = _here
                if (
                    movement is not None
                    and movement.focus_step
                    and movement.movement_spent_ft
                ):
                    # #231 M2: Step of the Wind's Focus Point, written with
                    # the Turn as its own record, before any fall's; only for
                    # a move that spent feet, as STEPPED is (``_moved_on``).
                    stepped = _with_focus_step(
                        adj_result,
                        sheet,
                        paid=_scene is not None and _scene.stepped,
                        gm_cheating=session_state.gm_cheating,
                    )
                    if isinstance(stepped, str):
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            f"movement resolution failed: {stepped}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    adj_result = stepped
                    focus_recorded = True
                _fall_after_records = False
                _flight_lost = _fell_first
                if (
                    _first is not None
                    and movement is not None
                    and _shared_landing_held(
                        _scene, movement, sheet, adj_result, judged=True
                    )
                ):
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        f"movement resolution failed: {_shared_landing_refused()}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    )
                if (
                    _scene is not None
                    and _scene.mover is not None
                    and self._spatial is not None
                    and adj_result.sequence is None
                    and (movement is None or movement.fall is None)
                    and self._spatial.aloft(_scene, movement)
                ):
                    # #231 M2 R7: a flier the Turn's records leave aloft without
                    # flight falls now, straight down, recorded as a move's
                    # fall is; one that can't be staged here is refused.
                    from afterworlds.services.dnd5e_state.turn import (
                        with_effects as _with_effects,
                    )

                    _mine = _own_effects(sheet, adj_result)
                    _after_sheet = _with_effects(sheet, _mine)
                    _proposals = tuple(adj_result.proposals)
                    try:
                        _lost = self._spatial.aloft_fall(
                            _scene,
                            movement,
                            _after_sheet,
                            _priced_mover(
                                _scene.mover,
                                sheet,
                                _mine,
                                _scene.mover.profile.spent_ft,
                            ),
                            _fall_guarded(
                                self._rpg_dice_service,
                                _scene,
                                lambda: _after_sheet,
                                lambda: (
                                    self._coordination_now(story_id).document,
                                    _proposals,
                                ),
                                self._fall_shared(story_id),
                            ),
                            # ADR-015b: the fall names the mover as roller;
                            # in a player-rolled story the die is theirs.
                            own_die=(
                                session_state.dice_handling is DiceHandling.PLAYER_ROLLS
                            ),
                        )
                    except Exception as exc:  # noqa: BLE001
                        _lost = f"{exc}"
                    if isinstance(_lost, str):
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            f"movement resolution failed: {_lost}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    if _lost is not None:
                        movement, _flight_lost = _lost, True
                        # Held up as the Turn read it: this Turn's records
                        # (a hit, a save) brought it down, so its fall
                        # follows them, on the sheet they leave.
                        from afterworlds.pipeline.rpg.spatial_turn import (
                            loss_cause as _loss_cause,
                        )

                        _fall_after_records = (
                            _loss_cause(sheet, _scene.mover.profile) is None
                        )
                if movement is not None and movement.fall is not None:
                    # Issue #211: the fall's damage and Prone are Sojourn's,
                    # audited and applied with the Turn like any roll.
                    assert _scene is not None  # noqa: S101 — set with movement
                    assert self._spatial is not None  # noqa: S101 — set with _scene
                    _landed = self._spatial.scene_after(_scene, movement).truth.tokens
                    if movement.fall.encounter and adj_result.coordination is None:
                        # CRD Issue 15d (#231 M1): a fall in an encounter
                        # reads Slow Fall's Reaction from the coordination the
                        # Turn then commits against (its move included).
                        try:
                            adj_result = adj_result.model_copy(
                                update={
                                    "coordination": self._coordination_now(story_id)
                                }
                            )
                        except Exception as exc:  # noqa: BLE001
                            return self._pipeline_error(
                                intent_result,
                                latency,
                                turn_start,
                                f"the turn coordination could not be read: {exc}",
                                input_safety_result=input_safety,
                                planner_result=planner_result,
                            )
                    # #231 M1: a bystander's Reaction (Burst of Ingenuity) is
                    # read from the coordination the fall's Slow Fall reads.
                    _fall_read = (
                        adj_result.coordination if movement.fall.encounter else None
                    )
                    _fall_records = adj_result.proposals
                    # The story snapshot the fall's holder scans took first.
                    _fall_scans: list[Any] = []
                    fell = _with_fall(
                        adj_result,
                        movement,
                        _scene.mover.roller if _scene.mover is not None else None,
                        sheet,
                        gm_cheating=session_state.gm_cheating,
                        player_rolls=(
                            session_state.dice_handling is DiceHandling.PLAYER_ROLLS
                        ),
                        backend=_dice_svc,
                        after_records=_fall_after_records,
                        # CRD Issue 15d: the map as the move leaves it.
                        auras=lambda mover: _fall_scans.append(
                            _adj_svc.fall_auras(
                                story_id,
                                mover,
                                _landed,
                                None if _fall_read is None else _fall_read.document,
                                _fall_records,
                            )
                        ),
                    )
                    if isinstance(fell, str):
                        # #231 M1 (AC6): a fall is always into a hidden pit
                        # (``movement``: a seen one is jumped or refused), and
                        # the refused Turn leaves it hidden, so the player's
                        # summary names neither the fall nor what refused it
                        # (an aura holder, its trait), as FallRefused does
                        # before the die, and reads as any move held on what
                        # the party can't see, with the same next step. The
                        # precise reason is logged.
                        from afterworlds.pipeline.rpg.spatial_turn import (
                            MOVE_REFUSED,
                        )

                        logger.warning("a fall was refused after its die: %s", fell)
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            "movement resolution failed: [unsupported_capability] "
                            f"{MOVE_REFUSED}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    adj_result = fell
                    if _fall_alone and adj_result.sequence is not None:
                        # #231 M2: the fall came before the Sojourner could act,
                        # so what they stated is not taken: they are told so,
                        # and its resume narrates the fall alone.
                        from dataclasses import replace as _replace_deferred

                        ctx.pass_forward_ledger.add(
                            "rpg_action_deferred", _DEFERRED_NOTE
                        )
                        adj_result = adj_result.model_copy(
                            update={
                                "sequence": _replace_deferred(
                                    adj_result.sequence, deferred=True
                                ),
                                "writer_views": (
                                    _DEFERRED_VIEW,
                                    *adj_result.writer_views,
                                ),
                            }
                        )
                    # #231 M2: a turn end after the record that grounded the
                    # flier is judged on the landed map where supported.
                    _before_ends = (
                        _fall_before_ends(
                            self._spatial, _scene, movement, sheet, adj_result
                        )
                        if _flight_lost and _fall_after_records
                        else None
                    )
                    if isinstance(_before_ends, str):
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            f"movement resolution failed: {_before_ends}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    if _before_ends is not None:
                        adj_result = _before_ends
                    elif _flight_lost and _shared_landing_held(
                        _scene, movement, sheet, adj_result
                    ):
                        return self._pipeline_error(
                            intent_result,
                            latency,
                            turn_start,
                            "movement resolution failed: "
                            f"{_shared_landing_refused()}",
                            input_safety_result=input_safety,
                            planner_result=planner_result,
                        )
                    if adj_result.discovery is None and _fall_scans:
                        # #231 M1: the commit rechecks the story the fall's
                        # holder scans (auras, Burst) read absent.
                        adj_result = adj_result.model_copy(
                            update={"discovery": _fall_scans[0]}
                        )
                    _paused = adj_result.sequence
                    if (
                        _paused is not None
                        and _paused.fall is not None
                        and adj_result.discovery is not None
                        and _paused.reads.get("discovery") is None
                    ):
                        # #261: the paused save rests on those scans too. The
                        # sequence stores the story as the announce Turn
                        # leaves it (``sequence._reads_now``) and its resume
                        # compares it before any die.
                        from dataclasses import replace as _replace_start

                        adj_result = adj_result.model_copy(
                            update={
                                "sequence": _replace_start(
                                    _paused,
                                    reads={
                                        **_paused.reads,
                                        "discovery": sorted(adj_result.discovery[1]),
                                    },
                                )
                            }
                        )
                    fall_recorded = True
                if adj_result.creature_moves:
                    # Issue #211 M2b3c1: the Writer narrates the GameMaster
                    # creatures' moves the party sees, as the Turn's map holds.
                    assert self._spatial is not None  # noqa: S101 — planner set
                    _moves_text = self._spatial.creature_moves_text(
                        adj_result.creature_moves
                    )
                    if _moves_text is not None:
                        ctx.pass_forward_ledger.add(
                            "rpg_creature_movement", _moves_text
                        )
                if adj_result.writer_views:
                    ctx.pass_forward_ledger.add(
                        "rpg_adjudication", _serialize_adj_views(adj_result)
                    )
                if (
                    adj_result.sequence is not None
                    or adj_result.completed_sequence is not None
                ) and self._rpg_sequence_service is None:
                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        "the turn needs the Sojourner's input or the event"
                        " ledger, and no action sequence service is wired to"
                        " persist it",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        rpg_adjudication_result=adj_result,
                    )
        elif story_mode == StoryMode.RPG:
            # RPG adjudication is not wired for this story, but the mandatory
            # turn-retrieval-marker write in _narrative_persist still needs
            # rpg_play_status (ADR-018 D6), independent of adjudication
            # wiring. Reads only the durable session record; never infers
            # from Writer prose. Left None (fails closed at marker-write
            # time) if no resolver is wired or resolution fails.
            #
            # Prefers rpg_session_resolver (session-state-only) over
            # rpg_session_sheet_resolver (session+sheet): a concrete
            # recorded character state does not exist yet during RPG setup (only
            # RpgCharacterSheetBase is bootstrapped at story creation), so a
            # sheet-requiring resolver raises on every setup turn and
            # incorrectly fails this classification closed (Codex P1, PR
            # #126 round 3). rpg_session_sheet_resolver remains the fallback
            # for callers that only wire the sheet-requiring resolver (its
            # tuple's play_status half is still valid session data).
            if self._rpg_session_resolver is not None:
                try:
                    _pre_ss = self._rpg_session_resolver(story_id)
                    rpg_play_status = (
                        _pre_ss.play_status if _pre_ss is not None else None
                    )
                    rpg_session_state = _pre_ss
                except Exception:  # noqa: BLE001
                    rpg_play_status = None
            elif self._rpg_session_sheet_resolver is not None:
                try:
                    _pre_ss2, _ = self._rpg_session_sheet_resolver(story_id)
                    rpg_play_status = _pre_ss2.play_status
                    rpg_session_state = _pre_ss2
                except Exception:  # noqa: BLE001
                    rpg_play_status = None
        if triggers and movement is None:
            # An Opportunity Attack on the move is decided in adjudication;
            # the move never resolves around it.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "the move triggers an Opportunity Attack, which needs an"
                " in-play character with RPG adjudication wired to decide it",
                input_safety_result=input_safety,
                planner_result=planner_result,
            )
        if (
            _scene is not None
            and _scene.route_choice is not None
            and (adj_result is None or adj_result.sequence is None)
        ):
            # Issue #211 (15b-47): play waits for the route; it never goes on
            # past an unasked choice.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "a route choice needs an in-play character with RPG adjudication"
                " wired to ask it",
                input_safety_result=input_safety,
                planner_result=planner_result,
            )
        if _route_resume is not None and (
            adj_result is None or rpg_session_id is None or rpg_character_id is None
        ):
            # The answered route sequence completes with this Turn's
            # adjudication; without one it would wait forever.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "a chosen route needs an in-play character with RPG adjudication"
                " wired to resolve it",
                input_safety_result=input_safety,
                planner_result=planner_result,
            )
        if (
            movement is not None
            and movement.focus_step
            and movement.movement_spent_ft
            and not focus_recorded
        ):
            # #231 M2: the Focus Point is a sheet write; with no adjudication
            # to carry it, nothing moves.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "Step of the Wind for Focus needs an in-play character with RPG "
                "adjudication wired to spend its Focus Point",
                input_safety_result=input_safety,
                planner_result=planner_result,
            )
        if movement is not None and movement.fall is not None and not fall_recorded:
            # A fall never goes unrecorded: its damage and Prone need an
            # in-play character and the adjudication path to audit them.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "a fall needs an in-play character with RPG adjudication wired"
                " to record its damage",
                input_safety_result=input_safety,
                planner_result=planner_result,
            )
        if correction_only and (
            adj_result is None or adj_result.sheet_correction is None
        ):
            # CRD Issue 15d: whatever else this Turn would resolve, a
            # waiver-admitted Turn is delivered only as the correction's own.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                _CORRECTION_ONLY_REFUSAL,
                input_safety_result=input_safety,
                planner_result=planner_result,
                rpg_adjudication_result=adj_result,
            )
        # -------------------------------------------------------------------------

        # Open outer transaction now: Writer is about to persist a Turn.
        # Session lifecycle (factory, begin, finalize, close) is centralized
        # in ``_run_with_transaction`` so the narrative and OOC paths cannot
        # drift, and so every raw exception in that lifecycle is mapped to a
        # typed terminal state per the orchestrator's exhaustive
        # terminal-state contract (Issue 12c).
        def _persist(session: Session) -> OrchestrationResult:
            persisted = self._narrative_persist(
                session,
                ctx,
                story_id,
                node_id,
                sojourner_id,
                intent_result,
                planner_result,
                input_safety,
                binding,
                request_risk_signal,
                latency,
                turn_start,
                writer_turn_id=writer_turn_id,
                adj_result=adj_result,
                rpg_session_id=rpg_session_id,
                rpg_character_id=rpg_character_id,
                rpg_sheet=rpg_sheet,
                moved=_encounter_move(_scene, movement),
                branching_state=_pre_branching_state,
                story_mode=story_mode,
                selected_branch_context=_pre_selected_context,
                writing_session_state=_pre_writing_state,
                writing_turn_request=writing_turn_request,
                rpg_play_status=rpg_play_status,
                rpg_session_state=rpg_session_state,
                story_start=story_start,
                route_settled=_route_resume,
            )
            # Issue #211 M2b3c1: the GameMaster creatures' moves, each on the
            # map as the moves before it leave it, stage after the
            # Sojourner's own; their spend commits with the Turn's edges.
            plans = adj_result.creature_moves if adj_result is not None else ()
            if persisted.disposition is not PipelineDisposition.DELIVERED:
                return persisted
            if _scene is None or (
                movement is None and not plans and not _scene.staged_first
            ):
                return self._record_narration(
                    session,
                    story_id,
                    persisted,
                    turn_id=writer_turn_id,
                    node_id=node_id,
                    paused=adj_result is not None and adj_result.sequence is not None,
                    branching=story_mode is StoryMode.BRANCHING,
                    branching_scene=_branching_scene,
                    error=lambda reason: self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        reason,
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                    ),
                )
            assert self._spatial is not None  # noqa: S101 — set with _scene
            try:
                # Issue #211 acceptance 15: an area refined for this Turn's
                # move is recorded ahead of it, even when no move follows.
                self._spatial.stage_first(
                    session, _scene, turn_id=writer_turn_id, node_id=node_id
                )
                # #231 M2: a fall these records brought (the Sojourner made no
                # move first) came after the creatures' moves were planned on
                # the Turn's revision, so it follows them (as it follows the
                # records), on the revision they stage.
                _late = (
                    movement is not None
                    and bool(plans)
                    and plans[0].scene.revision.revision == _scene.revision.revision
                    and bool(self._spatial.updates_for(_scene, movement))
                )
                if movement is not None:
                    moved = _encounter_move(_scene, movement)
                    if moved is not None and not _edges_committed(
                        adj_result, rpg_sheet
                    ):
                        # No adjudication read the coordination this Turn:
                        # the move's spend commits alone (15b-48).
                        self._commit_move(session, story_id, moved, writer_turn_id)
                if movement is not None and not _late:
                    self._spatial.stage(
                        session,
                        _scene,
                        movement,
                        turn_id=writer_turn_id,
                        node_id=node_id,
                        sequence_id=(
                            adj_result.sequence.sequence_id
                            if adj_result is not None
                            and adj_result.sequence is not None
                            else None
                        ),
                    )
                    # Issue #211 M2c: a creature's readied door, shut as the
                    # mover entered its square, stands shut after the move.
                    for door in _creature_doors(adj_result):
                        _after = self._spatial.scene_after(_scene, movement)
                        _, _shut = self._spatial.shut(_after, door)
                        self._spatial.stage_update(
                            session,
                            _after,
                            _shut,
                            turn_id=writer_turn_id,
                            node_id=node_id,
                            sequence_id=(
                                adj_result.sequence.sequence_id
                                if adj_result is not None
                                and adj_result.sequence is not None
                                else None
                            ),
                        )
                _planned: Revision | None = None
                for plan in plans:
                    # Issue #211 M2b3c2: a move stopped for the Sojourner's
                    # Opportunity Attack is held by its sequence (15b-40).
                    _planned = (
                        self._spatial.stage(
                            session,
                            plan.scene,
                            plan.outcome,
                            turn_id=writer_turn_id,
                            node_id=node_id,
                            sequence_id=(
                                adj_result.sequence.sequence_id
                                if adj_result is not None
                                and adj_result.sequence is not None
                                else None
                            ),
                        )
                        or _planned
                    )
                if _late:
                    assert movement is not None  # noqa: S101 — _late checks it
                    if _creature_doors(adj_result):
                        # A readied door shuts as the mover enters: a fall
                        # enters nothing, so none is owed; never drop one.
                        raise RuntimeError("a fall can't shut a readied door")
                    _on, _landing = _landing_on(_scene, _planned, movement)
                    self._spatial.stage(
                        session,
                        _on,
                        _landing,
                        turn_id=writer_turn_id,
                        node_id=node_id,
                        sequence_id=(
                            adj_result.sequence.sequence_id
                            if adj_result is not None
                            and adj_result.sequence is not None
                            else None
                        ),
                    )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"spatial record update failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            return self._record_narration(
                session,
                story_id,
                persisted,
                turn_id=writer_turn_id,
                node_id=node_id,
                paused=adj_result is not None and adj_result.sequence is not None,
                error=lambda reason: self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    reason,
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                ),
            )

        def _persist_bound(session: Session) -> OrchestrationResult:
            persisted = _persist(session)
            failed = self._bind_tokens(
                session, story_id, adj_result, persisted, writer_turn_id, node_id
            )
            if failed is None:
                return persisted
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                failed,
                input_safety_result=input_safety,
                planner_result=planner_result,
            )

        result = self._run_with_transaction(
            _persist_bound,
            intent_result,
            latency,
            turn_start,
            success_disposition=PipelineDisposition.DELIVERED,
            pre_transaction_fn=binding.pre_transaction_fn,
            post_transaction_fn=binding.post_transaction_fn,
        )
        # Retrieval Memory ingestion gate (ADR-018 §6): fires only after the
        # outer transaction has committed successfully, on the post-
        # finalization result — a returned DELIVERED disposition already IS
        # proof of commit (commit failure maps to PIPELINE_ERROR inside
        # _finalize_transaction). Session is closed by now; ingestion opens
        # its own short-lived read, matching the backfill/reindex path.
        # Best-effort and swallowed (D7) — the opposite of the mandatory RPG
        # marker write above: a Chroma failure here must never change
        # `result` or escape this method.
        self._maybe_ingest_retrieval_memory(result, story_id, story_mode)
        return result

    def _narrative_persist(
        self,
        session: Session,
        ctx: AssembledContext,
        story_id: UUID,
        node_id: UUID,
        sojourner_id: UUID,
        intent_result: IntentClassificationResult,
        planner_result: PlannerResult | None,
        input_safety: SafetyResult | None,
        binding: TurnProviderBinding,
        request_risk_signal: bool,
        latency: dict[str, int],
        turn_start: float,
        *,
        writer_turn_id: UUID,
        adj_result: AdjudicationPassResult | None = None,
        rpg_session_id: UUID | None = None,
        rpg_character_id: UUID | None = None,
        rpg_sheet: TurnCharacter | None = None,
        moved: EncounterMove | None = None,
        delivery: Delivery | None = None,
        branching_state: BranchingSessionState | None = None,
        story_mode: StoryMode = StoryMode.WRITING,
        selected_branch_context: SelectedBranchContext | None = None,
        writing_session_state: WritingSessionState | None = None,
        writing_turn_request: WritingTurnRequest | None = None,
        rpg_play_status: RpgPlayStatus | None = None,
        rpg_session_state: RpgSessionState | None = None,
        story_start: bool = False,
        route_settled: Delivery | None = None,
    ) -> OrchestrationResult:
        """Writer, Output Safety, Extractor/Contradiction and the RPG delivery
        commits, inside the outer transaction: the shared delivery core of an
        ordinary turn and of an RPG resume (CRD Issue 15b, 15b-21). A resume
        passes its ready sequence's ``delivery`` and no planner result (its
        action was planned on the announce turn; ``planner_skipped``)."""
        planner_skipped = delivery is not None

        def _built(
            disposition: PipelineDisposition,
            intent: IntentClassificationResult,
            lat: dict[str, int],
            start: float,
            **kwargs: Any,
        ) -> OrchestrationResult:
            return self._build_result(
                disposition,
                intent,
                lat,
                start,
                planner_skipped=planner_skipped,
                **kwargs,
            )

        def _error(
            intent: IntentClassificationResult,
            lat: dict[str, int],
            start: float,
            summary: str,
            **kwargs: Any,
        ) -> OrchestrationResult:
            return self._pipeline_error(
                intent, lat, start, summary, planner_skipped=planner_skipped, **kwargs
            )

        # Determine if this is a BRANCHING HYBRID/TRUE_CYOA turn (BranchingWriterService
        # replaces WriterService for these modes; FREEFORM_ONLY stays on prose Writer).
        # Gated on in_play: during setup, HYBRID/TRUE_CYOA setup confirmation and
        # clarification route through the prose Writer path per ADR-016 Decision 3.
        # An in-play HYBRID/TRUE_CYOA turn REQUIRES the BranchingWriterService.
        # The service-wiring check is split out from _use_branching_writer so a
        # missing service fails closed (below) rather than silently falling
        # through to the prose Writer, which would bypass the typed branch-card
        # contract and omit branching_pass_result.  Setup turns and
        # FREEFORM_ONLY still route through the prose Writer per ADR-016 Dec. 3.
        # ADR-016b: the explicit Begin story operation runs on a story still
        # in SETUP and is routed exactly like the in-play turn it creates.
        _plays = story_start or (
            branching_state is not None
            and branching_state.play_status is BranchingPlayStatus.IN_PLAY
        )
        _branching_required = (
            story_mode is StoryMode.BRANCHING
            and branching_state is not None
            and _plays
            and branching_state.interaction_style
            in (
                InteractionStyle.HYBRID,
                InteractionStyle.TRUE_CYOA,
            )
        )
        if _branching_required and self._branching_writer_service is None:
            return _error(
                intent_result,
                latency,
                turn_start,
                "branching writer service not wired for in-play"
                " HYBRID/TRUE_CYOA session; refusing prose-writer downgrade",
                input_safety_result=input_safety,
                planner_result=planner_result,
            )
        _use_branching_writer = (
            _branching_required and self._branching_writer_service is not None
        )

        # 5. Writer persists provisional Turn inside the outer transaction.
        #
        # writer_turn_id is pre-allocated by _run_narrative (a new id for a
        # resume) before the transaction opens.  RefusalFallbackRouter also
        # carries the same id so
        # refusal-log rows are consistent with the Turn row on success.  On
        # failure no Turn is persisted; the log row still carries the candidate id.
        branching_pass_result: _BranchingPassResult | None = None
        # ADR-015c: what Output Safety audits when it is more than the
        # delivered text (an RPG setup envelope's other visible fields).
        output_audit_text: str | None = None
        if _use_branching_writer:
            # 5a-branching: BranchingWriterService produces narrative + branch cards.
            # Fail-closed: BranchingPassError + ProviderRefusalError both abort the turn.  # noqa: E501
            assert branching_state is not None  # noqa: S101 — narrowed above
            assert (
                self._branching_writer_service is not None
            )  # noqa: S101 — narrowed above
            _branching_svc = self._branching_writer_service
            # Lineage guard: verify node/story lineage before the LLM call so no
            # provider spend is wasted on a turn that cannot be persisted.
            from afterworlds.persistence.crud.node import (
                node_belongs_to_story as _nbs,
            )

            if not _nbs(session, node_id, story_id):
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branching writer: node {node_id} does not belong to story"
                    f" {story_id}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            _ctx_story_id = ctx.stable_prefix.story_bible_context.story_id
            if _ctx_story_id != story_id:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branching writer: assembled context story {_ctx_story_id}"
                    f" != target story {story_id}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            _sel_ctx = selected_branch_context
            try:
                branching_pass_result, ms = _timed(
                    lambda: _branching_svc.write(
                        ctx,
                        branching_state,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                            turn_id=writer_turn_id,
                        ),
                        selected_branch_context=_sel_ctx,
                    )
                )
                latency["branching_writer"] = ms
            except ProviderRefusalError as exc:
                return _built(
                    PipelineDisposition.REFUSED_BY_PROVIDER,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    provider_refusal=exc.refusal,
                )
            except BranchingPassError as exc:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branching writer pass failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branching writer unexpected error: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            # Persist Turn row with branching narrative_text inside the outer
            # transaction.  Turn creation uses the same CRUD as WriterService.
            assert branching_pass_result is not None  # noqa: S101 — mypy narrowing
            _bpr = branching_pass_result
            from datetime import UTC, datetime

            from afterworlds.models.turn import Turn
            from afterworlds.persistence.crud.node import create_turn

            try:
                _icr = ctx.volatile_suffix.classified_intent
                _branching_turn = Turn(
                    turn_id=writer_turn_id,
                    user_input=ctx.volatile_suffix.current_input,
                    assistant_output=_bpr.narrative_text,
                    timestamp=datetime.now(UTC),
                    intent_classification=IntentType(_icr.intent_type.value),
                    node_id=node_id,
                    intent_classification_result=_icr,
                )
                create_turn(session, _branching_turn)
            except Exception as exc:  # noqa: BLE001
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branching turn persistence failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    branching_pass_result=branching_pass_result,
                )
            # Phase G: persist branch options + presentation state to
            # Node.mode_metadata.branching.  This metadata is the authoritative
            # surface the next BRANCH_CHOICE turn validates against, so it must be
            # committed in the same transaction that delivers the turn — for
            # held/omitted just as much as for shown.  A shown turn needs its
            # option set persisted; a held/omitted turn needs the prior beat's
            # branch_options cleared (held/omitted always carry an empty option
            # set) so stale cards cannot be selected.  If this write fails we fail
            # closed (PIPELINE_ERROR -> rollback) rather than deliver a turn whose
            # next valid choice surface cannot be trusted.
            try:
                from afterworlds.models.node import (
                    BranchingNodeMetadata,
                    PersistedBranchOption,
                )
                from afterworlds.persistence.crud.node import (
                    get_node as _gn,
                )
                from afterworlds.persistence.crud.node import (
                    update_node as _un,
                )

                _node_to_update = _gn(session, node_id)
                if _node_to_update is None:
                    raise RuntimeError(
                        f"node {node_id} not found for branch-option persistence"
                    )
                _existing_mm = _node_to_update.mode_metadata
                _ps_str = _bpr.branch_presentation_state
                _new_mm = BranchingNodeMetadata(
                    pacing_stage_at_beat=(
                        _existing_mm.pacing_stage_at_beat
                        if isinstance(_existing_mm, BranchingNodeMetadata)
                        else None
                    ),
                    interaction_style=(
                        branching_state.interaction_style if branching_state else None
                    ),
                    branching_cadence=(
                        branching_state.branching_cadence if branching_state else None
                    ),
                    freeform_available=_bpr.freeform_available,
                    branch_count_range=(
                        branching_state.branch_count_range.value
                        if branching_state and branching_state.branch_count_range
                        else None
                    ),
                    branch_options=[
                        PersistedBranchOption(
                            option_id=o.option_id,
                            action_text=o.action_text,
                        )
                        for o in _bpr.branch_options
                    ],
                    branch_presentation_state=_ps_str,
                )
                _node_to_update.mode_metadata = _new_mm
                if _un(session, _node_to_update) is None:
                    raise RuntimeError(
                        f"node {node_id} update returned no row during "
                        "branch-option persistence"
                    )
            except Exception as exc:  # noqa: BLE001
                # Authoritative branch-choice surface failed to persist (shown
                # options unsaved, or stale held/omitted options not cleared).
                # Fail closed so the next turn cannot validate against a surface
                # that was never committed.  The BranchingWriter already ran, so
                # branching_pass_result is preserved for settlement/audit.
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"branch-card metadata persistence failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    branching_pass_result=branching_pass_result,
                )

            # Phase G (selection edge): persist the resolved selection into the
            # node's mode_metadata.branching so callers can replay what was chosen.
            # Best-effort — failure does not block turn delivery.
            if selected_branch_context is not None:
                try:
                    from afterworlds.models.node import (
                        BranchingNodeMetadata as _BNM,
                    )
                    from afterworlds.persistence.crud.node import (
                        get_node as _gn2,
                    )
                    from afterworlds.persistence.crud.node import (
                        update_node as _un2,
                    )

                    _sel_node = _gn2(session, node_id)
                    if _sel_node is not None and isinstance(
                        _sel_node.mode_metadata, _BNM
                    ):
                        _sel_node.mode_metadata.selected_option_id = (
                            selected_branch_context.option_id
                        )
                        # Stable selection record: option_id alone is ambiguous
                        # because IDs (opt_1, …) are reused every beat. Persist
                        # the chosen action text so the selection stays
                        # reconstructable after the next beat's branch_options
                        # overwrite this metadata.
                        _sel_node.mode_metadata.selected_action_text = (
                            selected_branch_context.action_text
                        )
                        _sel_node.mode_metadata.selection_annotation = (
                            selected_branch_context.annotation
                        )
                        _un2(session, _sel_node)
                except Exception:  # noqa: BLE001
                    pass  # Non-critical for current turn delivery

            # Build a thin WriterResult from branching output for downstream passes
            # (Extractor, Contradiction, Output Safety).  These passes need the
            # narrative text; branch_options live in branching_pass_result.
            from afterworlds.pipeline.writer.models import WriterResult as _WriterResult

            writer_result = _WriterResult(
                turn_id=writer_turn_id,
                assistant_output=_bpr.narrative_text,
                model_identifier=_bpr.model_identifier or "",
                latency_ms=_bpr.latency_ms,
                input_token_count=_bpr.input_token_count,
                output_token_count=_bpr.output_token_count,
                cache_read_token_count=_bpr.cache_read_token_count,
                cache_creation_token_count=_bpr.cache_creation_token_count,
                provider=_bpr.provider,
                model_tier=_bpr.model_tier or "",
            )
            # Output Safety also audits the cards the Sojourner is shown
            # (PR #204); the Turn, canon and summary keep the narrative alone.
            if _bpr.branch_options:
                output_audit_text = "\n\n".join(
                    [
                        _bpr.narrative_text,
                        *(f"Choice: {o.action_text}" for o in _bpr.branch_options),
                    ]
                )
        elif (
            story_mode is StoryMode.RPG
            and rpg_play_status is RpgPlayStatus.SETUP
            and delivery is None
        ):
            # 5a-rpg-setup (ADR-015c): the setup Writer returns a versioned
            # envelope -- visible GM text plus a phase-specific proposal --
            # on the same WRITER pass. The Turn and what it proposed (world
            # confirmation target or character candidate) commit together.
            from datetime import UTC as _SUTC  # noqa: PLC0415
            from datetime import datetime as _sdt  # noqa: PLC0415

            from afterworlds.models.turn import Turn as _STurn  # noqa: PLC0415
            from afterworlds.persistence.crud.node import (  # noqa: PLC0415
                create_turn as _screate_turn,
            )
            from afterworlds.pipeline.rpg.setup_writer import (  # noqa: PLC0415
                RpgSetupWriterError,
                visible_output,
            )
            from afterworlds.pipeline.writer.models import (  # noqa: PLC0415
                WriterResult as _SWriterResult,
            )
            from afterworlds.services import rpg_setup as _setup  # noqa: PLC0415

            _snow = _sdt.now(_SUTC).isoformat()
            try:
                _sphase, _sblock = _setup.render_setup_block(
                    session, story_id, node_id, now=_snow, state=rpg_session_state
                )
                _sres, ms = _timed(
                    lambda: self._rpg_setup_writer.write(
                        ctx,
                        _sphase,
                        _sblock,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                            turn_id=writer_turn_id,
                        ),
                    )
                )
                latency["writer"] = ms
            except ProviderRefusalError as exc:
                return _built(
                    PipelineDisposition.REFUSED_BY_PROVIDER,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    provider_refusal=exc.refusal,
                )
            except RpgSetupWriterError as exc:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg setup writer failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg setup writer unexpected error: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                )
            writer_result = _SWriterResult(
                turn_id=writer_turn_id,
                assistant_output=_sres.envelope.gm_text,
                model_identifier=_sres.model_identifier or "",
                latency_ms=_sres.latency_ms,
                input_token_count=_sres.input_token_count,
                output_token_count=_sres.output_token_count,
                cache_read_token_count=_sres.cache_read_token_count,
                cache_creation_token_count=_sres.cache_creation_token_count,
                provider=_sres.provider,
                model_tier=_sres.model_tier or "",
            )
            output_audit_text = visible_output(_sres.envelope)
            try:
                _icr_s = ctx.volatile_suffix.classified_intent
                _screate_turn(
                    session,
                    _STurn(
                        turn_id=writer_turn_id,
                        user_input=ctx.volatile_suffix.current_input,
                        assistant_output=_sres.envelope.gm_text,
                        timestamp=_sdt.now(_SUTC),
                        intent_classification=IntentType(_icr_s.intent_type.value),
                        node_id=node_id,
                        intent_classification_result=_icr_s,
                    ),
                )
                _setup.apply_envelope(
                    session,
                    story_id,
                    node_id,
                    _sphase,
                    writer_turn_id,
                    _sres.envelope,
                    now=_snow,
                    state=rpg_session_state,
                )
            except Exception as exc:  # noqa: BLE001
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg setup persistence failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                )
        else:
            # Thread selected branch context into the ledger when the branching
            # writer is not active (partially-wired orchestrator: selection service
            # wired, branching writer service not).  The prose WriterService renders
            # the ledger as a volatile block, so selected context reaches the model.
            if selected_branch_context is not None:
                _sbc = selected_branch_context
                _sbc_lines = [
                    "[Selected Branch]",
                    f"option_id: {_sbc.option_id}",
                    f"action_text: {_sbc.action_text}",
                ]
                if _sbc.annotation is not None:
                    _sbc_lines.append(f"annotation: {_sbc.annotation}")
                ctx.pass_forward_ledger.add(
                    "branching_selection", "\n".join(_sbc_lines)
                )
            # In-play FREEFORM_ONLY Branching turns use the prose Writer (no
            # branch cards), but the code-owned Branching session configuration
            # still governs storyteller response density.  Surface it as a
            # volatile ledger block so cadence/length preference reaches the
            # model.  Configuration context only: no branch cards or affordances
            # are created here, and this block is never sent on non-Branching
            # stories or for HYBRID/TRUE_CYOA (those use BranchingWriter).
            if (
                story_mode is StoryMode.BRANCHING
                and branching_state is not None
                and _plays
                and branching_state.interaction_style is InteractionStyle.FREEFORM_ONLY
            ):
                _cfg_lines = [
                    "[Branching Session Configuration]",
                    f"interaction_style: {branching_state.interaction_style.value}",
                ]
                if branching_state.branching_cadence is not None:
                    _cfg_lines.append(
                        f"branching_cadence: {branching_state.branching_cadence.value}"
                    )
                if branching_state.length_preference is not None:
                    _cfg_lines.append(
                        "length_preference: "
                        f"{branching_state.length_preference.value}"
                    )
                ctx.pass_forward_ledger.add("branching_config", "\n".join(_cfg_lines))
            try:
                writer_result, ms = _timed(
                    lambda: self._writer_service.write(
                        ctx,
                        story_id,
                        node_id,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                            turn_id=writer_turn_id,
                        ),
                        session=session,
                        turn_id=writer_turn_id,
                    )
                )
                latency["writer"] = ms
            except ProviderRefusalError as exc:
                return _built(
                    PipelineDisposition.REFUSED_BY_PROVIDER,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    provider_refusal=exc.refusal,
                    rpg_adjudication_result=adj_result,
                )
            except WriterPassError as exc:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"writer pass failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    rpg_adjudication_result=adj_result,
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"writer unexpected error: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    rpg_adjudication_result=adj_result,
                )
            # Phase G for an in-play Freeform-only beat: every narrative beat
            # replaces the choices on offer (ADR-016), and this one offers
            # none, so the anchor Node's committed card set is cleared in the
            # same transaction. Otherwise an earlier card beat's options could
            # be shown and selected again after a later switch back to a card
            # style. Fails closed like the card-beat write.
            if (
                story_mode is StoryMode.BRANCHING
                and branching_state is not None
                and _plays
                and branching_state.interaction_style is InteractionStyle.FREEFORM_ONLY
            ):
                try:
                    from afterworlds.models.node import (  # noqa: PLC0415
                        BranchingNodeMetadata as _FreeBNM,
                    )
                    from afterworlds.persistence.crud.node import (  # noqa: PLC0415
                        get_node as _free_gn,
                    )
                    from afterworlds.persistence.crud.node import (  # noqa: PLC0415
                        update_node as _free_un,
                    )

                    _free_node = _free_gn(session, node_id)
                    if _free_node is None:
                        raise RuntimeError(f"node {node_id} not found")
                    _free_mm = _free_node.mode_metadata
                    _free_node.mode_metadata = _FreeBNM(
                        pacing_stage_at_beat=(
                            _free_mm.pacing_stage_at_beat
                            if isinstance(_free_mm, _FreeBNM)
                            else None
                        ),
                        interaction_style=InteractionStyle.FREEFORM_ONLY,
                        branching_cadence=branching_state.branching_cadence,
                        freeform_available=True,
                        branch_options=[],
                    )
                    if _free_un(session, _free_node) is None:
                        raise RuntimeError(f"node {node_id} update returned no row")
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"branch-card metadata persistence failed: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                    )

        # 5a-start: [Branching Begin story only] the SETUP -> IN_PLAY
        # transition commits with the opening Turn and its first cards
        # (ADR-016b Decision 4). Conditional on the row still being in SETUP,
        # so a concurrent start can never produce a second opening.
        if story_start:
            import sqlalchemy as _sa  # noqa: PLC0415

            from afterworlds.persistence.orm.session_state import (  # noqa: PLC0415
                BranchingSessionStateORM as _BSS,
            )

            _start_failure: str | None = None
            try:
                _promotion: _sa.CursorResult[Any] = session.execute(  # type: ignore[assignment]
                    _sa.update(_BSS)
                    .where(
                        _BSS.story_id == str(story_id),
                        _BSS.play_status == BranchingPlayStatus.SETUP.value,
                        # The opening was generated for this configuration; a
                        # setup write that landed meanwhile must not be paired
                        # with it (CRD Issue 21 round 1, F3).
                        *_start_config_clauses(_BSS, branching_state),
                    )
                    .values(play_status=BranchingPlayStatus.IN_PLAY.value)
                    .execution_options(synchronize_session=False)
                )
                if _promotion.rowcount != 1:
                    _start_failure = (
                        "the story is no longer in setup with the configuration"
                        " this opening was generated for; retry Begin story"
                    )
            except Exception as exc:  # noqa: BLE001
                _start_failure = str(exc)
            if _start_failure is not None:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"story start transition failed: {_start_failure}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    branching_pass_result=branching_pass_result,
                )

        # 5a-writing: [WRITING only] Phase G — persist WritingNodeMetadata (persona
        # snapshot + work_product_kind + canon_eligibility + authoring controls
        # snapshot + version pointer refs) inside the outer transaction, on BOTH
        # the delivered Turn (per-turn durable provenance — NodeORM.turns is a
        # list, so multiple Turns can share a Node, and only a per-Turn record
        # survives a later Writing turn on the same Node) and the Node (a
        # Node-level compatibility/summary snapshot, not itself per-turn durable).
        # This is the provenance record that lets future issues filter non-canon
        # output from Rolling Summary (ADR-017 Architecture Note).  Best-effort:
        # failure logs but does not abort the turn (provenance is audit-quality;
        # the turn prose is already persisted).
        if story_mode is StoryMode.WRITING and writing_session_state is not None:
            try:
                from afterworlds.models.node import WritingNodeMetadata as _WNM
                from afterworlds.persistence.crud.node import get_node as _get_node
                from afterworlds.persistence.crud.node import (
                    update_node as _update_node,
                )
                from afterworlds.persistence.crud.node import (
                    update_turn_mode_metadata as _update_turn_mode_metadata,
                )
                from afterworlds.pipeline.writing.models import (
                    AuthoringControlsSnapshot as _ACS,
                )
                from afterworlds.pipeline.writing.models import (
                    WritingVersionPointer as _WVP,
                )

                _w_node = _get_node(session, node_id)
                if _w_node is not None:
                    _wss = writing_session_state
                    _wtr = writing_turn_request

                    # Resolve work_product_kind and canon_eligibility from request.
                    # Setup-provenance invariant (ADR-017 Decision 9): a turn taken
                    # while the session is still in SETUP is a setup-confirmation
                    # turn, not ordinary prose continuation.  When no explicit
                    # writing_turn_request is supplied, default the recorded
                    # work-product kind from play_status rather than blindly to
                    # PROSE_CONTINUATION.
                    # Durable setup-turn guard (ADR-018 D6, corrected from
                    # Issue #117's withdrawn "structurally excluded" claim):
                    # WritingTurnRequest carries no play-status field, so its
                    # validator cannot reject a prose-like work_product_kind
                    # + canon_eligibility_override=EXTRACTOR_ELIGIBLE request
                    # constructed while the session is still in SETUP. Force
                    # both fields on the persisted, durable per-turn record
                    # whenever play_status is SETUP, regardless of what the
                    # request carries — this is the record retrieval
                    # eligibility reads, so it must never expose a
                    # request-supplied override during setup.
                    if _wss.play_status is WritingPlayStatus.SETUP:
                        _wpk = WritingWorkProductKind.SETUP_CONFIRMATION.value
                        _ce = WritingCanonEligibility.NON_CANON_SUPPORT.value
                    elif _wtr is not None:
                        _wpk = _wtr.work_product_kind.value
                        _ce = _wtr.effective_canon_eligibility.value
                    else:
                        _wpk = WritingWorkProductKind.PROSE_CONTINUATION.value
                        _ce = WritingCanonEligibility.NON_CANON_SUPPORT.value

                    # Build authoring-controls snapshot.
                    _acs: dict[str, object] | None = None
                    if _wss.form is not None:
                        try:
                            _acs = _ACS(
                                critique_intensity=_wss.critique_intensity,
                                form=_wss.form,
                                form_other=(
                                    _wss.form_other
                                    if _wss.form is WritingForm.OTHER
                                    else None
                                ),
                                tense=_wss.tense,
                                pov=_wss.pov,
                                style_density=_wss.style_density,
                                dialogue_narration_ratio=_wss.dialogue_narration_ratio,
                                genre_conventions=_wss.genre_conventions,
                                acceptable_content=_wss.acceptable_content,
                            ).model_dump()
                        except Exception:  # noqa: BLE001
                            _acs = None

                    # Snapshot version-pointer references (minimal v1 provenance —
                    # signposts only, no diff/restore/branch semantics).  Skip
                    # malformed entries individually rather than aborting the
                    # whole turn's provenance record.
                    _version_pointer_refs: list[UUID] = []
                    for _raw_vp in _wss.version_pointers:
                        with suppress(Exception):
                            _version_pointer_refs.append(
                                _WVP.model_validate(_raw_vp).pointer_id
                            )

                    # Resolve persona display_name and orientation from registry.
                    _disp_name: str | None = None
                    _orientation: str | None = None
                    if (
                        _wss.persona_id is not None
                        and self._writing_visible_state_service is not None
                    ):
                        try:
                            from afterworlds.modes.personas.registry import (  # noqa: PLC0415
                                SupportedMode as _SM2,
                            )

                            _preg = self._writing_visible_state_service.registry
                            _pprof = _preg.get_profile(_wss.persona_id, _SM2.WRITING)
                            _disp_name = _pprof.display_name
                            _orientation = _pprof.orientation.value
                        except Exception:  # noqa: BLE001
                            pass

                    _writing_metadata = _WNM(
                        persona_id=_wss.persona_id,
                        persona_display_name=_disp_name,
                        relationship_orientation=_orientation,
                        persona_registry_version=_wss.persona_registry_version,
                        persona_profile_version=_wss.persona_profile_version,
                        persona_prompt_fingerprint=_wss.persona_prompt_fingerprint,
                        work_product_kind=_wpk,
                        canon_eligibility=_ce,
                        beat_constraints_snapshot=list(_wss.beat_constraints),
                        version_pointer_refs=_version_pointer_refs,
                        authoring_controls_snapshot=_acs,
                    )
                    # Node.mode_metadata: kept for Node-level compatibility/
                    # summary (e.g. "what governed the most recent turn on
                    # this Node").  NOT per-turn durable — NodeORM.turns is a
                    # list, so a later Writing turn on the same Node
                    # overwrites this.  The per-Turn write below is the
                    # durable provenance record ADR-017 relies on.
                    _w_node.mode_metadata = _writing_metadata
                    _update_node(session, _w_node)
                    _update_turn_mode_metadata(
                        session, writer_turn_id, _writing_metadata
                    )
            except Exception:  # noqa: BLE001
                pass  # Provenance failure does not abort the turn

            # Round 13 boundary decision (owner-approved, ADR-017 Decision 9 /
            # ADR-018 D6): POST /setup no longer promotes play_status itself
            # (see api/routes/setup.py) -- a story stays SETUP after
            # structured setup until this, the setup-confirmation turn
            # classified SETUP_CONFIRMATION/NON_CANON_SUPPORT above precisely
            # because play_status was still SETUP, actually lands. Promote to
            # IN_PLAY here, in the same session/transaction as the rest of
            # this DELIVERED turn, so the transition is atomic with the
            # turn's own commit -- never speculative, never done in React.
            # Deliberately NOT inside the provenance try/except above: unlike
            # a missing audit record, a failed promotion must not be
            # silently swallowed -- that would strand the story in SETUP.
            # apply_writing_config_update's own play_status guard is a no-op
            # here if persona_id/specific_goals are somehow missing (cannot
            # happen: WritingSetupRequest always persists both together
            # before this turn is reachable), so this call cannot newly
            # corrupt the row.
            if writing_session_state.play_status is WritingPlayStatus.SETUP:
                from afterworlds.persistence.crud.session_state import (  # noqa: PLC0415
                    apply_writing_config_update as _promote_writing_play_status,
                )

                _promote_writing_play_status(
                    session, story_id, play_status=WritingPlayStatus.IN_PLAY
                )

        # 5a-rpg: [RPG only] Write the turn-category retrieval marker
        # (ADR-018 D6) inside the outer transaction — same location/
        # transaction-scoping as the Writing-mode block above, but NOT its
        # best-effort swallow behavior. This write is mandatory: a
        # marker-write failure on an otherwise-deliverable turn must map to
        # a typed PIPELINE_ERROR and roll back with the turn (never commit
        # markerless). Runs only on the narrative-persist path — the OOC
        # persist path (_ooc_persist) structurally never reaches this block.
        if story_mode is StoryMode.RPG:
            from datetime import UTC, datetime  # noqa: PLC0415

            from afterworlds.models.enums import (  # noqa: PLC0415
                RpgTurnRetrievalCategory as _RTRC,
            )
            from afterworlds.persistence.crud.retrieval import (  # noqa: PLC0415
                create_rpg_turn_retrieval_marker as _create_marker,
            )

            if rpg_play_status is RpgPlayStatus.SETUP:
                _marker_category = _RTRC.SETUP_CONFIRMATION
            elif rpg_play_status is RpgPlayStatus.IN_PLAY:
                if adj_result is not None and adj_result.sequence is not None:
                    # The turn announces an action-resolution sequence's
                    # first interaction (CRD Issue 15b).
                    _marker_category = _RTRC.ROLL_REQUEST
                else:
                    _marker_category = _RTRC.ORDINARY_NARRATIVE
            else:
                # RpgPlayStatus is a two-value enum (SETUP, IN_PLAY); None
                # here means it could not be resolved at all -- no
                # session/sheet resolver wired, or resolution failed. Fail
                # closed rather than writing a misleading ORDINARY_NARRATIVE
                # marker for an unclassified RPG turn (Codex #119 P2).
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    "RPG turn retrieval marker classification requires"
                    " rpg_play_status, but it could not be resolved (no RPG"
                    " session/sheet resolver wired, or resolution failed)",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )
            try:
                _create_marker(
                    session,
                    turn_id=writer_turn_id,
                    story_id=story_id,
                    category=_marker_category,
                    created_at=datetime.now(UTC).isoformat(),
                )
            except Exception as exc:  # noqa: BLE001
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg turn retrieval marker write failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )

        # 5a-2. [RPG only] Commit-time recheck (CRD Issue 2b): this turn's
        # adjudication was computed against the character's revision and exact
        # binding it read; if either moved, its work cannot commit.
        if (
            adj_result is not None
            and rpg_sheet is not None
            and self._rpg_turn_hold is not None
        ):
            try:
                self._rpg_turn_hold.recheck(session, rpg_sheet)
                # CRD Issue 15c: every other subject the turn read, too.
                for subject in adj_result.subjects:
                    if subject.stored.revision == 0:
                        continue  # a newcomer, created below (CRD Issue 15d)
                    self._rpg_turn_hold.recheck(session, subject)
                # And the story its discovery scans' absences rest on.
                if adj_result.discovery is not None:
                    from afterworlds.services.dnd5e_state.turn import (
                        require_story_unchanged,
                    )

                    require_story_unchanged(session, *adj_result.discovery)
            except StaleRevisionError as exc:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg character changed during the turn: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )

        # 5b. [RPG only] Inside the outer transaction (Fork B→B1): the turn's
        # adjudication audit rows; or, for a turn that paused for the Sojourner,
        # its new action-resolution sequence (CRD Issue 15b: no audit and no
        # effect yet, unless it is a delivery checkpoint, ADR-015b 15b-50,
        # audited after 5c applies what it delivered); or, for a contest
        # needing no player input, its completed ledger and the audit derived
        # from it (Group 17); or, for a resume, the final audit derived from
        # the sequence's event ledger and the sequence completed.
        if (
            adj_result is not None
            and rpg_session_id is not None
            and rpg_character_id is not None
        ):
            sequences = self._rpg_sequence_service
            try:
                if route_settled is not None:
                    # Issue #211 (15b-47): the route sequence the Sojourner
                    # answered completes first, its decision audited with
                    # this Turn, so the move's own sequence can start.
                    assert sequences is not None  # noqa: S101 — it was read
                    sequences.complete(session, route_settled, writer_result.turn_id)
                if delivery is not None and delivery.checkpointed:
                    # Issue #211 M2b3: a later pause's Turn completes nothing;
                    # it checkpoints below, after its effects apply.
                    pass
                elif delivery is not None:
                    assert sequences is not None  # noqa: S101 — resume requires it
                    sequences.complete(session, delivery, writer_result.turn_id)
                    award = adj_result.heroic_inspiration_award
                    if award is not None:
                        # #231 M1: the paused Turn's award has no event; its
                        # die-less row joins the ledger's final audit, after
                        # it, and commits or rolls back with it (ADR-015b).
                        self._write_rpg_audit(
                            session,
                            adj_result.model_copy(update={"proposals": (award,)}),
                            writer_result.turn_id,
                            story_id,
                            rpg_session_id,
                            rpg_character_id,
                        )
                elif (
                    adj_result.sequence is not None
                    and adj_result.sequence.fall is not None
                ):
                    # CRD Issue 15d: the Turn's other records are its own,
                    # audited as any; the fall's sequence starts after 5c.
                    self._write_rpg_audit(
                        session,
                        adj_result,
                        writer_result.turn_id,
                        story_id,
                        rpg_session_id,
                        rpg_character_id,
                    )
                elif adj_result.sequence is not None:
                    assert sequences is not None  # noqa: S101 — checked pre-Writer
                    sequences.start(
                        session,
                        _start_after_move(
                            adj_result.sequence,
                            adj_result,
                            moved if _edges_committed(adj_result, rpg_sheet) else None,
                        ),
                        story_id=story_id,
                        session_id=rpg_session_id,
                        node_id=node_id,
                        character_id=rpg_character_id,
                        originating_turn_id=writer_result.turn_id,
                    )
                elif adj_result.completed_sequence is not None:
                    # Group 17: a contest needing no player input still
                    # persists its participant events; its audit rows come
                    # from them, committed with this Turn.
                    assert sequences is not None  # noqa: S101 — wired to adjudicate
                    sequences.record_completed(
                        session,
                        adj_result.completed_sequence,
                        story_id=story_id,
                        session_id=rpg_session_id,
                        node_id=node_id,
                        character_id=rpg_character_id,
                        turn_id=writer_result.turn_id,
                    )
                else:
                    self._write_rpg_audit(
                        session,
                        adj_result,
                        writer_result.turn_id,
                        story_id,
                        rpg_session_id,
                        rpg_character_id,
                    )
            except ActionResolutionError as exc:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"[{exc.code}] action sequence write failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                    action_sequence_error=exc.code,
                )
            except Exception as exc:  # noqa: BLE001
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg audit write failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )

        # 5c. Apply sheet effects (Fork B→B1) inside the outer transaction, then
        # compute visible state from the post-mutation snapshot.  Both run only
        # when adjudication produced proposals; skipped otherwise.
        rpg_visible_state: RpgVisibleState | None = None
        if adj_result is not None and rpg_sheet is not None:
            from afterworlds.services.dnd5e_state.turn import ITEM_QUANTITY

            every_effect = tuple(
                effect
                for record in adj_result.proposals
                for effect in record.sheet_effects
            )
            item_effects = tuple(e for e in every_effect if e.target == ITEM_QUANTITY)
            all_effects = tuple(e for e in every_effect if e.target != ITEM_QUANTITY)
            if adj_result.sheet_correction is not None:
                # CRD Issue 15d: the held correction the GameMaster ruled on
                # is written with the Turn, by compare-and-swap on the
                # revision it was held at, with its ``settled`` event. A
                # deferral writes only its ``deferred`` event: same sheet.
                from dataclasses import replace as _settled
                from datetime import UTC, datetime

                from afterworlds.services import rpg_sheet as _sheet_owner

                try:
                    rpg_sheet = _settled(
                        rpg_sheet,
                        stored=_sheet_owner.settle(
                            session,
                            adj_result.sheet_correction,
                            turn_id=writer_result.turn_id,
                            now=datetime.now(tz=UTC).isoformat(),
                        ),
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"sheet correction could not be settled: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            if adj_result.experience_award is not None:
                # CRD Issue 15d: the GameMaster's award is written with the
                # Turn, by compare-and-swap on the revision the Turn read,
                # with its ``awarded`` event (unique per Turn).
                from dataclasses import replace as _awarded
                from datetime import UTC, datetime

                from afterworlds.services import rpg_sheet as _sheet_owner

                try:
                    rpg_sheet = _awarded(
                        rpg_sheet,
                        stored=_sheet_owner.award_experience(
                            session,
                            story_id,
                            adj_result.experience_award,
                            turn_id=writer_result.turn_id,
                            expected_revision=rpg_sheet.stored.revision,
                            now=datetime.now(tz=UTC).isoformat(),
                        ),
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"Experience Points could not be awarded: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            if (
                adj_result.companion_bind is not None
                or adj_result.companion_release is not None
                or adj_result.companion_resume is not None
                or adj_result.companion_advance is not None
            ):
                # #231 M2 (OD-M2-1): the GameMaster's classed companion is
                # created and registered, or its registration ended, with
                # the Turn; judged again against this transaction's store.
                from datetime import UTC, datetime

                from afterworlds.services import companions as _companions

                try:
                    now = datetime.now(tz=UTC).isoformat()
                    if adj_result.companion_advance is not None:
                        # K-10: on the revision the Turn read; a server die
                        # only after validation.
                        from afterworlds.pipeline.rpg.dice import (
                            SystemRandomDiceService,
                        )

                        leveled, revision = adj_result.companion_advance
                        _companions.advance(
                            session,
                            story_id,
                            leveled,
                            expected_revision=revision,
                            turn_id=writer_result.turn_id,
                            dice=SystemRandomDiceService(),
                            now=now,
                        )
                    elif adj_result.companion_bind is not None:
                        _companions.bind(
                            session,
                            story_id,
                            rpg_sheet.stored.binding.package_uuid,
                            adj_result.companion_bind,
                            turn_id=writer_result.turn_id,
                            now=now,
                        )
                    elif adj_result.companion_release is not None:
                        _companions.release(
                            session,
                            story_id,
                            adj_result.companion_release,
                            turn_id=writer_result.turn_id,
                            now=now,
                        )
                    else:
                        _companions.resume(
                            session,
                            story_id,
                            adj_result.companion_resume,
                            turn_id=writer_result.turn_id,
                            now=now,
                        )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"the companion could not be registered: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            if item_effects:
                try:
                    self._apply_item_effects(
                        session, item_effects, rpg_sheet, adj_result.subjects
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"item expenditure failed: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            if all_effects:
                try:
                    # The actor's effects, however addressed, apply in order.
                    def _own(e: SheetEffect) -> bool:
                        return e.subject_id is None or (
                            e.subject_kind == "character"
                            and e.subject_id == rpg_sheet.sheet_id  # type: ignore[union-attr]
                        )

                    own = tuple(e for e in all_effects if _own(e))
                    if own:
                        rpg_sheet = self._apply_rpg_sheet_effects(
                            session, own, rpg_sheet
                        )
                    # #231 M1: a newcomer has no row yet; its effects are
                    # folded into its creation (encounters.admit, below).
                    unmade = encounters.entering(
                        adj_result.proposals, adj_result.subjects
                    )
                    self._apply_subject_effects(
                        session,
                        tuple(
                            e
                            for e in all_effects
                            if not _own(e)
                            and not (
                                e.subject_kind == "creature" and e.subject_id in unmade
                            )
                        ),
                        rpg_sheet,
                        adj_result.subjects,
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"sheet effect application failed: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            try:
                # CRD Issue 15d: a newcomer's instance is created with the
                # event that puts it in the Initiative order, or not at all.
                from datetime import UTC, datetime

                encounters.admit(
                    session,
                    story_id,
                    adj_result.proposals,
                    adj_result.subjects,
                    now=datetime.now(tz=UTC).isoformat(),
                    effects=all_effects,
                )
                # A severed Troll Limb is created with the turn's end that
                # severed it (CRD Issue 15d).
                troll_limbs.create(
                    session,
                    adj_result.proposals,
                    now=datetime.now(tz=UTC).isoformat(),
                )
                self._commit_turn_edges(
                    session,
                    adj_result,
                    writer_result.turn_id,
                    rpg_sheet.subject_id,
                    moved=moved,
                )
            except Exception as exc:  # noqa: BLE001
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"actor-turn edges could not commit: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )
            if (
                delivery is None
                and adj_result.sequence is not None
                and adj_result.sequence.fall is None
                and adj_result.proposals
            ) or (delivery is not None and delivery.checkpointed):
                # ADR-015b 15b-50: a paused Turn that resolved operations
                # before its pause is a delivery checkpoint, and so is the
                # Turn of a resumed move's later pause (issue #211 M2b3). What
                # it narrated was applied above; the sequence audits it and
                # rests on the state it leaves.
                try:
                    _checkpoint(
                        self._rpg_sequence_service,
                        session,
                        adj_result,
                        writer_result.turn_id,
                        delivery,
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"the delivery checkpoint could not commit: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            if (
                delivery is None
                and adj_result.sequence is not None
                and adj_result.sequence.fall is not None
                and rpg_session_id is not None
            ):
                # CRD Issue 15d: a fall that asks the Sojourner starts its
                # sequence after this Turn applied what it delivered, resting
                # on the state that leaves.
                try:
                    assert self._rpg_sequence_service is not None  # noqa: S101
                    self._rpg_sequence_service.start(
                        session,
                        adj_result.sequence,
                        story_id=story_id,
                        session_id=rpg_session_id,
                        node_id=node_id,
                        character_id=rpg_sheet.sheet_id,
                        originating_turn_id=writer_result.turn_id,
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"the fall's sequence could not start: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )
            if self._rpg_visible_state_service is not None:
                try:
                    rpg_visible_state = self._rpg_visible_state_service.build(
                        rpg_sheet.stored, rpg_sheet.items
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"visible state build failed: {exc}",
                        input_safety_result=input_safety,
                        planner_result=planner_result,
                        writer_result=writer_result,
                        rpg_adjudication_result=adj_result,
                        branching_pass_result=branching_pass_result,
                    )

        # 6. Output Safety Audit, conditional.
        output_safety: SafetyResult | None = None
        audit_ctx = SafetyPolicyContext(
            eligible_writer_routes=binding.eligible_writer_routes,
            request_risk_signal=request_risk_signal,
            access_path=binding.access_path,
            writer_result=writer_result,
        )
        if self._safety_policy.should_run_output_audit(audit_ctx):
            _post_writer_turn_id = writer_result.turn_id
            _audited = output_audit_text or writer_result.assistant_output
            try:
                output_safety, ms = _timed(
                    lambda: self._safety_service.check(
                        ctx,
                        _audited,
                        SafetyTarget.OUTPUT,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                            turn_id=_post_writer_turn_id,
                        ),
                    )
                )
                latency["output_safety"] = ms
            except SafetyPassError as exc:
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"output safety failed: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"output safety unexpected error: {exc}",
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )
            assert output_safety is not None  # noqa: S101 — mypy narrowing
            if output_safety.verdict is SafetyVerdict.BLOCK:
                return _built(
                    PipelineDisposition.BLOCKED_OUTPUT_SAFETY,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                    planner_result=planner_result,
                    writer_result=writer_result,
                    output_safety_result=output_safety,
                    rpg_adjudication_result=adj_result,
                    branching_pass_result=branching_pass_result,
                )

        # 7. Extractor || Contradiction (parallel sync, asymmetric).
        # Canon is suppressed by default on all Writing turns (NON_CANON_SUPPORT).
        # Proposals only reach the Story Bible when the caller explicitly promotes
        # the turn to EXTRACTOR_ELIGIBLE via WritingTurnRequest. Fail closed: a
        # missing turn request is treated as NON_CANON_SUPPORT, not as promotion.
        _skip_story_bible_routing = story_mode is StoryMode.WRITING and (
            writing_turn_request is None
            or writing_turn_request.effective_canon_eligibility
            is WritingCanonEligibility.NON_CANON_SUPPORT
        )
        _scoped_post_writer = ScopedProviderAdapter(
            binding.adapter,  # type: ignore[arg-type]
            sojourner_id,
            turn_id=writer_result.turn_id,
        )
        try:
            (
                extractor_result,
                contradiction_result,
                ext_ms,
                contr_ms,
            ) = self._run_parallel_sync(
                ctx,
                writer_result,
                story_id,
                session,
                _scoped_post_writer,
                skip_story_bible_routing=_skip_story_bible_routing,
                spatial=story_mode in _MAPPED_MODES and self._narration is not None,
            )
            latency["extractor"] = ext_ms
            latency["contradiction"] = contr_ms
        except _ContradictionRefusalWithExtractor as exc:
            # Contradiction refused after Extractor succeeded — preserve the
            # already-completed extractor_result per the refusal contract
            # ("upstream results preserved; only the failing pass result is
            # absent").  The outer transaction still rolls back because the
            # disposition is REFUSED_BY_PROVIDER, not the success disposition.
            return _built(
                PipelineDisposition.REFUSED_BY_PROVIDER,
                intent_result,
                latency,
                turn_start,
                input_safety_result=input_safety,
                planner_result=planner_result,
                writer_result=writer_result,
                output_safety_result=output_safety,
                extractor_result=exc.extractor_result,
                provider_refusal=exc.refusal,
                rpg_adjudication_result=adj_result,
                branching_pass_result=branching_pass_result,
            )
        except ProviderRefusalError as exc:
            # Extractor-side refusal: the failing pass result must remain
            # absent so the OrchestrationResult invariant
            # ("failing pass result must be None on REFUSED_BY_PROVIDER") holds.
            return _built(
                PipelineDisposition.REFUSED_BY_PROVIDER,
                intent_result,
                latency,
                turn_start,
                input_safety_result=input_safety,
                planner_result=planner_result,
                writer_result=writer_result,
                output_safety_result=output_safety,
                provider_refusal=exc.refusal,
                rpg_adjudication_result=adj_result,
                branching_pass_result=branching_pass_result,
            )
        except _ParallelSyncError as exc:
            return _error(
                intent_result,
                latency,
                turn_start,
                f"parallel sync failed: {exc}",
                input_safety_result=input_safety,
                planner_result=planner_result,
                writer_result=writer_result,
                output_safety_result=output_safety,
                rpg_adjudication_result=adj_result,
                branching_pass_result=branching_pass_result,
            )
        except Exception as exc:  # noqa: BLE001 — see boundary docstring
            # Defense-in-depth: ``_run_parallel_sync`` already maps every
            # known typed failure inside its body, but any unexpected
            # exception from helpers around it (e.g. an executor shutdown
            # in the finally) still must not escape the orchestrator raw.
            return _error(
                intent_result,
                latency,
                turn_start,
                f"parallel sync unexpected error: {exc}",
                input_safety_result=input_safety,
                planner_result=planner_result,
                writer_result=writer_result,
                output_safety_result=output_safety,
                rpg_adjudication_result=adj_result,
                branching_pass_result=branching_pass_result,
            )

        # 8. Gate on Contradiction.
        if contradiction_result.violations:
            return _built(
                PipelineDisposition.BLOCKED_CONTRADICTION,
                intent_result,
                latency,
                turn_start,
                input_safety_result=input_safety,
                planner_result=planner_result,
                writer_result=writer_result,
                output_safety_result=output_safety,
                extractor_result=extractor_result,
                contradiction_result=contradiction_result,
                rpg_adjudication_result=adj_result,
                branching_pass_result=branching_pass_result,
            )

        # 8a. ADR-006b: record this Turn's durable Rolling Summary eligibility
        # and, when the eligible count reaches the threshold, compress inside
        # this outer transaction so Turn, canon, eligibility and the new
        # current summary commit (or roll back) together. Runs only after
        # Output Safety and the Contradiction gate have passed.
        rolling_summary_result: RollingSummaryPassResult | None = None
        if story_mode in (StoryMode.BRANCHING, StoryMode.RPG):
            from afterworlds.models.node import (  # noqa: PLC0415
                BranchingNodeMetadata as _SumBNM,
            )
            from afterworlds.models.node import (  # noqa: PLC0415
                RpgNodeMetadata as _SumRNM,
            )
            from afterworlds.persistence.crud.node import (  # noqa: PLC0415
                update_turn_mode_metadata as _set_turn_mm,
            )
            from afterworlds.services.rolling_summary import (  # noqa: PLC0415
                RollingSummaryService,
            )

            if story_mode is StoryMode.BRANCHING:
                _eligible = story_start or (
                    branching_state is not None
                    and branching_state.play_status is BranchingPlayStatus.IN_PLAY
                )
                _turn_mm: _SumBNM | _SumRNM = _SumBNM(
                    rolling_summary_eligible=_eligible
                )
            else:
                # A turn announcing a pending roll/decision is not narrative
                # delivery; its resume narration (no new sequence) is.
                _eligible = rpg_play_status is RpgPlayStatus.IN_PLAY and not (
                    adj_result is not None and adj_result.sequence is not None
                )
                _turn_mm = _SumRNM(rolling_summary_eligible=_eligible)
            _summary_upstream: dict[str, Any] = {
                "input_safety_result": input_safety,
                "planner_result": planner_result,
                "writer_result": writer_result,
                "output_safety_result": output_safety,
                "rpg_adjudication_result": adj_result,
                "branching_pass_result": branching_pass_result,
                # Completed before the summary: kept on any non-delivered
                # result for audit (never settled; ADR-006b D5).
                "extractor_result": extractor_result,
                "contradiction_result": contradiction_result,
            }
            try:
                if not _set_turn_mm(session, writer_result.turn_id, _turn_mm):
                    raise RuntimeError(f"turn {writer_result.turn_id} not found")
            except Exception as exc:  # noqa: BLE001
                return _error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rolling summary eligibility write failed: {exc}",
                    **_summary_upstream,
                )
            if _eligible:
                _summary_calls: list[RollingSummaryPassResult] = []
                _summary_provider = ScopedProviderAdapter(
                    binding.adapter,  # type: ignore[arg-type]
                    sojourner_id,
                    turn_id=writer_result.turn_id,
                )

                def _generate(prior: str | None, window: list[str]) -> str:
                    try:
                        produced = self._rolling_summary_pass.summarize(
                            ctx, prior, window, provider=_summary_provider
                        )
                    except RollingSummaryPassError as exc:
                        if exc.usage is not None:
                            _summary_calls.append(exc.usage)
                        raise
                    _summary_calls.append(produced)
                    return produced.summary_text

                try:
                    _, ms = _timed(
                        lambda: RollingSummaryService(
                            session, generator=_generate
                        ).advance_if_due(story_id)
                    )
                    if _summary_calls:
                        latency["rolling_summary"] = ms
                except ProviderRefusalError as exc:
                    return _built(
                        PipelineDisposition.REFUSED_BY_PROVIDER,
                        intent_result,
                        latency,
                        turn_start,
                        provider_refusal=exc.refusal,
                        **_summary_upstream,
                    )
                except RollingSummaryPassError as exc:
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"rolling summary pass failed: {exc}",
                        rolling_summary_result=exc.usage,
                        **_summary_upstream,
                    )
                except Exception as exc:  # noqa: BLE001
                    return _error(
                        intent_result,
                        latency,
                        turn_start,
                        f"rolling summary persistence failed: {exc}",
                        rolling_summary_result=(
                            _summary_calls[-1] if _summary_calls else None
                        ),
                        **_summary_upstream,
                    )
                rolling_summary_result = _summary_calls[-1] if _summary_calls else None

        # Build branching visible state for BRANCHING-mode DELIVERED turns.
        branching_visible_state = None
        if (
            story_mode is StoryMode.BRANCHING
            and branching_state is not None
            and self._branching_visible_state_service is not None
        ):
            try:
                branching_visible_state = self._branching_visible_state_service.build(
                    (
                        branching_state.model_copy(
                            update={"play_status": BranchingPlayStatus.IN_PLAY}
                        )
                        if story_start
                        else branching_state
                    ),
                    branching_pass_result,
                )
            except Exception:  # noqa: BLE001
                branching_visible_state = None

        # Build Writing visible state for WRITING-mode DELIVERED turns.
        writing_visible_state = None
        if (
            story_mode is StoryMode.WRITING
            and writing_session_state is not None
            and self._writing_visible_state_service is not None
        ):
            try:
                writing_visible_state = self._writing_visible_state_service.build(
                    writing_session_state
                )
            except Exception:  # noqa: BLE001
                writing_visible_state = None

        # ALLOW → commit Turn + Extractor writes.  Outer transaction context
        # manager will commit on normal exit; no explicit commit needed.
        return _built(
            PipelineDisposition.DELIVERED,
            intent_result,
            latency,
            turn_start,
            input_safety_result=input_safety,
            planner_result=planner_result,
            writer_result=writer_result,
            output_safety_result=output_safety,
            extractor_result=extractor_result,
            contradiction_result=contradiction_result,
            rpg_adjudication_result=adj_result,
            rpg_visible_state=rpg_visible_state,
            branching_pass_result=branching_pass_result,
            branching_visible_state=branching_visible_state,
            writing_visible_state=writing_visible_state,
            delivered_output=writer_result.assistant_output,
            turn_id=writer_result.turn_id,
            rolling_summary_result=rolling_summary_result,
        )

    # ------------------------------------------------------------------
    # Branching Begin story (ADR-016b)
    # ------------------------------------------------------------------

    def orchestrate_branching_start(
        self,
        story_id: UUID,
        node_id: UUID,
        sojourner_id: UUID,
        access_path: RuntimeAccessPath,
        *,
        request_risk_signal: bool = False,
    ) -> OrchestrationResult:
        """Generate the first playable beat of a configured Branching story.

        The explicit start operation (ADR-016b): it carries no Sojourner text,
        so its intent is code-owned and fixed before context assembly (the
        RPG resume precedent, 15b-22). Context is assembled once, with a
        code-owned ``story_start`` frame; the ordinary narrative path then
        runs Planner, the style's Writer, conditional Safety, Extractor and
        Contradiction, and commits the opening Turn, its first cards and the
        SETUP -> IN_PLAY transition together. A story no longer in setup is
        refused before any provider call (the route answers that as a no-op).
        """
        from afterworlds.services.rolling_summary import (  # noqa: PLC0415
            STORY_START_INPUT,
        )

        turn_start = time.perf_counter()
        latency: dict[str, int] = {}
        intent_result = IntentClassificationResult(
            intent_type=IntentType.BEAT_MILESTONE,
            confidence=1.0,
            raw_input=STORY_START_INPUT,
            ambiguous=False,
        )
        if self._branching_session_resolver is None:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "branching session resolver not wired for story start",
            )
        try:
            state = self._branching_session_resolver(story_id)
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"branching session resolution failed: {exc}",
            )
        if state is None or state.play_status is not BranchingPlayStatus.SETUP:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "story start requires a Branching story still in setup",
            )
        try:
            binding = self._provider_resolver.resolve_for_turn(
                access_path, sojourner_id
            )
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"provider resolution failed: {exc}",
            )
        retrieval_query_request: RetrievalQueryRequest | None = None
        if self._retrieval_query_builder is not None:
            try:
                retrieval_query_request = (
                    self._retrieval_query_builder.build_query_request(
                        story_id, STORY_START_INPUT, StoryMode.BRANCHING, intent_result
                    )
                )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"retrieval query construction failed: {exc}",
                )
        try:
            ctx, _, ctx_ms = self._build_context(
                story_id,
                STORY_START_INPUT,
                intent_result,
                mode=StoryMode.BRANCHING,
                retrieval_query_request=retrieval_query_request,
            )
            latency["context"] = ctx_ms
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result, latency, turn_start, f"context assembly failed: {exc}"
            )
        ctx.pass_forward_ledger.add("story_start", _story_start_frame(state))
        return self._run_narrative(
            ctx,
            story_id,
            node_id,
            sojourner_id,
            intent_result,
            binding,
            latency,
            turn_start,
            request_risk_signal,
            StoryMode.BRANCHING,
            _pre_branching_state=state,
            story_start=True,
        )

    # ------------------------------------------------------------------
    # RPG resume (CRD Issue 15b, ADR-015b Group 8)
    # ------------------------------------------------------------------

    def orchestrate_rpg_resume(
        self,
        story_id: UUID,
        node_id: UUID,
        sequence_id: UUID,
        *,
        access_path: RuntimeAccessPath,
        sojourner_id: UUID,
        request_risk_signal: bool = False,
    ) -> OrchestrationResult:
        """Narrate a ready action-resolution sequence: the only path that
        turns its committed mechanics into a delivered Turn (15b-21).

        Before any provider call, the sequence must exist in *story_id*, be
        ready, and have been declared at *node_id*, the story's current
        canonical node the caller resolves as for ordinary turns (15b-23).
        Each refusal is a PIPELINE_ERROR whose ``action_sequence_error``
        carries its typed code, ``ACTION_SEQUENCE_ALREADY_COMPLETED`` included
        (15b-32's success-equivalent mapping is the product layer's).

        The turn then runs the ordinary access path and the shared delivery
        core (:meth:`_narrative_persist`) with the binding's refusal-buffering
        hooks: no Planner (planned on the announce turn), no Input Preflight
        and no intent classification (15b-22, no new Sojourner text). Context
        is the originating input, a code-owned continuation frame and the
        sequence's visibility-filtered views (15b-24). The final audit (from
        the event ledger), the effects, the sequence's completion and the Turn
        commit together; a blocked or failed narration rolls them back and
        leaves the ready sequence and its ledger as they were (15b-34).
        """
        lease: str | None = None
        if self._rpg_turn_hold is not None:
            try:
                lease = self._rpg_turn_hold.acquire(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    _synthesize_intent(""),
                    {},
                    time.perf_counter(),
                    f"rpg turn lease could not be taken: {exc}",
                    planner_skipped=True,
                )
        try:
            return self._resume(
                story_id,
                node_id,
                sequence_id,
                access_path=access_path,
                sojourner_id=sojourner_id,
                request_risk_signal=request_risk_signal,
            )
        finally:
            if lease is not None:
                assert self._rpg_turn_hold is not None  # noqa: S101
                self._rpg_turn_hold.finish(story_id, lease)

    def _resume(
        self,
        story_id: UUID,
        node_id: UUID,
        sequence_id: UUID,
        *,
        access_path: RuntimeAccessPath,
        sojourner_id: UUID,
        request_risk_signal: bool,
    ) -> OrchestrationResult:
        turn_start = time.perf_counter()
        latency: dict[str, int] = {}
        placeholder = _synthesize_intent("")
        sequences = self._rpg_sequence_service
        if sequences is None:
            return self._pipeline_error(
                placeholder,
                latency,
                turn_start,
                "no action sequence service is wired",
                planner_skipped=True,
            )
        try:
            delivery = sequences.prepare_delivery(story_id, sequence_id, node_id)
        except ActionResolutionError as exc:
            return self._pipeline_error(
                placeholder,
                latency,
                turn_start,
                f"[{exc.code}] {_told(exc)}",
                planner_skipped=True,
                action_sequence_error=exc.code,
            )
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                placeholder,
                latency,
                turn_start,
                f"action sequence read failed: {exc}",
                planner_skipped=True,
            )
        bundle = delivery.bundle
        intent_result = _synthesize_resume_intent(bundle.originating_user_input)
        try:
            binding = self._provider_resolver.resolve_for_turn(
                access_path, sojourner_id
            )
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"provider resolution failed: {exc}",
                planner_skipped=True,
            )
        try:
            ctx, _, ctx_ms = self._build_context(
                story_id,
                bundle.originating_user_input,
                intent_result,
                mode=StoryMode.RPG,
            )
            latency["context"] = ctx_ms
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"context assembly failed: {exc}",
                planner_skipped=True,
            )
        # #231 M1 (ADR-015b 15b-44 as amended): a GameMaster's Reaction
        # question the sequence reached after the Sojourner's input is asked
        # here, on this Turn's access path and stable prefix, and its answer
        # taken by a deterministic advance before anything is narrated. Its
        # usage is this Turn's. An answer once committed is never asked again:
        # a retry of a failed Turn narrates on it.
        from afterworlds.models.rpg import (
            MechanicalDecisionEventPayload,
            RollEventPayload,
        )
        from afterworlds.pipeline.rpg.service import (
            gamemaster_per_roll,
            gamemaster_question_due,
        )

        asked: AdjudicationPassResult | None = None
        # Bounded by the sequence's rolls (gamemaster_question_due), not the
        # proposal limit: one operation can roll for many savers.
        while delivery.gamemaster is not None:
            gm_asked = [
                e.payload.decision_snapshot
                for e in delivery.events
                if isinstance(e.payload, MechanicalDecisionEventPayload)
                and e.payload.decision_snapshot.chooser == "gamemaster"
            ]
            try:
                gamemaster_question_due(
                    delivery.gamemaster[0],
                    {s.decision_id for s in gm_asked},
                    sum(
                        isinstance(e.payload, RollEventPayload) for e in delivery.events
                    ),
                    # Every holder answered for, applied operations included.
                    gamemaster_per_roll(
                        delivery.prepared, (*gm_asked, delivery.gamemaster[0])
                    ),
                )
            except AdjudicationPassError as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "adjudication pass failed: "
                    f"{_told(exc, None, delivery.prepared.sheet)}",
                    rpg_adjudication_result=asked,
                    planner_skipped=True,
                )
            adjudication = self._rpg_adjudication_service
            if adjudication is None:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "no RPG adjudication service is wired to ask the GameMaster",
                    planner_skipped=True,
                )
            snapshot, question = delivery.gamemaster
            try:
                option, usage = adjudication.ask_reaction(
                    ctx,
                    story_id,
                    delivery.prepared.sheet,
                    ScopedProviderAdapter(
                        binding.adapter,  # type: ignore[arg-type]
                        sojourner_id,
                    ),
                    snapshot,
                    question,
                )
            except ProviderRefusalError as exc:
                # shortcut: an earlier ask's usage is not on this result; the
                # refusal invariant (models.py "failing pass result must be
                # None") forbids it for an RPG_ADJUDICATION refusal. Not billed
                # either way (a refused Turn is not settled); upgrade with
                # that invariant's owner.
                return self._build_result(
                    PipelineDisposition.REFUSED_BY_PROVIDER,
                    intent_result,
                    latency,
                    turn_start,
                    provider_refusal=exc.refusal,
                    planner_skipped=True,
                )
            except AdjudicationPassError as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    "adjudication pass failed: "
                    f"{_told(exc, None, delivery.prepared.sheet)}",
                    rpg_adjudication_result=asked,
                    planner_skipped=True,
                )
            asked = usage if asked is None else _added_usage(asked, usage)
            latency["rpg_adjudication"] = asked.latency_ms
            try:
                sequences.answer_gamemaster(delivery, option)
                delivery = sequences.prepare_delivery(story_id, sequence_id, node_id)
            except ActionResolutionError as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"[{exc.code}] {_told(exc, None, delivery.prepared.sheet)}",
                    rpg_adjudication_result=asked,
                    planner_skipped=True,
                    action_sequence_error=exc.code,
                )
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"the GameMaster's answer could not be taken: {exc}",
                    rpg_adjudication_result=asked,
                    planner_skipped=True,
                )

        def failed(reason: str) -> OrchestrationResult:
            # Every later exit keeps the asks' usage on its result (never
            # billed: a failed Turn is not settled).
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                reason,
                rpg_adjudication_result=asked,
                planner_skipped=True,
            )

        if delivery.route is not None and asked is not None:
            # A chosen route plays through the Planner (15b-47); it never
            # follows a GameMaster's answer in one delivery.
            return failed("a chosen route follows the GameMaster's answer")
        if delivery.route is not None:
            return self._resume_route(
                ctx,
                story_id,
                node_id,
                sojourner_id,
                intent_result,
                binding,
                latency,
                turn_start,
                request_risk_signal,
                delivery,
            )
        # ADR-015b 15b-50: what a checkpoint already narrated and applied is
        # neither narrated nor applied again.
        delivered = delivery.delivered
        bundle = delivery.bundle
        adj_result = AdjudicationPassResult(
            proposals=delivery.records[delivered:],
            writer_views=bundle.writer_views[delivered:],
            subjects=tuple(delivery.prepared.subjects.values()),
            coordination=delivery.prepared.coordination,
            discovery=delivery.prepared.discovery,
            # #231 M1: the GameMaster's questions this Turn asked, settled
            # with it.
            **(
                {}
                if asked is None
                else asked.model_dump(
                    include={
                        "provider",
                        "model_identifier",
                        "model_tier",
                        "latency_ms",
                        "input_token_count",
                        "output_token_count",
                        "cache_read_token_count",
                        "cache_creation_token_count",
                    }
                )
            ),
        )
        # Issue #211 M2b2: the rest of a move the sequence paused, walked
        # against the map and the mover as they now stand.
        try:
            rest = self._remainder(story_id, delivery)
        except Exception as exc:  # noqa: BLE001
            return failed(
                _moved(exc, "the rest of the paused move could not be resolved")
            )
        if rest is None:
            rest = _Rest((), None, frozenset(), None)
        legs, movement, lapsed = rest.legs, rest.movement, rest.lapsed
        scene = legs[0][0] if legs else None
        # Issue #211 M2b3c2: the rest of a GameMaster creature's move that
        # stopped for the Sojourner's Opportunity Attack, planned against
        # the map and the creature as the attack leaves them.
        try:
            creature_rest = self._creature_rest(story_id, delivery)
        except Exception as exc:  # noqa: BLE001
            return failed(
                f"the rest of the creature's move could not be planned: {exc}"
            )
        if creature_rest is not None and legs:
            return failed(
                "a sequence paused both the Sojourner's move and a creature's"
            )
        if creature_rest is not None and creature_rest.text is not None:
            ctx.pass_forward_ledger.add("rpg_creature_movement", creature_rest.text)
        # #231 M2 party lane: a paid Withdraw this resume delivers, planned
        # again on the map as it stands; one it can't make fails the resume.
        try:
            withdrawn = self._withdraw_rest(story_id, delivery)
        except Exception as exc:  # noqa: BLE001
            return failed(
                _moved(exc, f"{self._withdraw_name(delivery)} can't be made now")
            )
        if withdrawn is not None and (legs or creature_rest is not None):
            return failed(
                f"a sequence paused a move and holds {self._withdraw_name(delivery)}"
            )
        if withdrawn is not None:
            assert self._spatial is not None  # noqa: S101 — planned with it
            text = self._spatial.creature_moves_text((withdrawn,))
            if text is not None:
                ctx.pass_forward_ledger.add("rpg_creature_movement", text)
        # #231 M2: the Retaliation push the Sojourner chose and landed, planned
        # again on the map as it stands; one it can't make fails the resume.
        try:
            pushed = self._push_rest(story_id, delivery)
        except Exception as exc:  # noqa: BLE001
            return failed(_moved(exc, "the Retaliation's push can't be made now"))
        if pushed is not None and (
            legs or creature_rest is not None or withdrawn is not None
        ):
            return failed("a sequence paused a move and holds a Retaliation push")
        push_plan = None
        if pushed is not None:
            from afterworlds.pipeline.rpg import grapple_moves

            at, push_plan, ended = pushed
            adj_result = adj_result.model_copy(
                update={
                    "proposals": grapple_moves.with_push_ends(
                        adj_result.proposals, at - delivered, ended
                    )
                }
            )
            assert self._spatial is not None  # noqa: S101 — planned with it
            text = self._spatial.creature_moves_text((push_plan,))
            if text is not None:
                ctx.pass_forward_ledger.add("rpg_creature_movement", text)
        # #231 M2 (C31): a turn end this resume resolved, judged on the map
        # the rest of its paused move leaves (shared_space.settle_resumed).
        try:
            adj_result = self._shared_ends(
                story_id, delivery, adj_result, rest, creature_rest, withdrawn, pushed
            )
        except AdjudicationPassError as exc:
            return failed(
                "adjudication pass failed: "
                f"{_told(exc, None, delivery.prepared.sheet)}"
            )
        if delivery.due is not None:
            # Issue #211 M2b3: the Turn of a resumed move's later pause, a
            # delivery checkpoint (ADR-015b 15b-50). It narrates what resolved
            # since the last one and asks what the pause asks.
            if rest.paused is None or delivery.announcement is None:
                return failed("a paused move's later pause has no move to deliver")
            from dataclasses import replace as _replace

            delivery = _replace(delivery, paused=rest.paused)
            adj_result = adj_result.model_copy(
                update={
                    "writer_views": (
                        *adj_result.writer_views,
                        delivery.announcement,
                    )
                }
            )
        elif delivery.narrate:
            # #231 M1: the pause the GameMaster's answer led to, a delivery
            # checkpoint (15b-50) with no move: what resolved since the last
            # one, and what the Sojourner is asked next.
            if delivery.announcement is None or rest.paused is not None:
                return failed(
                    "the pause after the GameMaster's answer has nothing to ask"
                )
            adj_result = adj_result.model_copy(
                update={
                    "writer_views": (
                        *adj_result.writer_views,
                        delivery.announcement,
                    )
                }
            )
        if lapsed:
            # Attacks whose trigger the mover never reached (a hit before
            # them left too little movement): no effect, no Reaction spent,
            # nothing narrated. Their rolls stay on the audit as rolled.
            # One Writer view per record, in operation order.
            gone = {
                i
                for i, r in enumerate(adj_result.proposals)
                if r.reaction is not None and r.reaction.trigger_id in lapsed
            }
            adj_result = adj_result.model_copy(
                update={
                    "proposals": tuple(
                        r for i, r in enumerate(adj_result.proposals) if i not in gone
                    ),
                    "writer_views": tuple(
                        v
                        for i, v in enumerate(adj_result.writer_views)
                        if i not in gone
                    ),
                }
            )
        if delivery.narrate and delivery.fallen:
            # #231 M2: the Turn that held the flier's fall, owed again (its
            # narration failed): its landing, staged again with no die.
            if self._spatial is None:
                return failed("no spatial service is wired")
            try:
                relanded = self._held_landing(story_id, delivery, adj_result, legs)
            except Exception as exc:  # noqa: BLE001
                relanded = f"{exc}"
            if isinstance(relanded, str):
                return failed(f"movement resolution failed: {relanded}")
            legs = relanded
            movement, scene = _joined(legs), legs[0][0]
        elif (
            delivery.continuation is not None
            and not delivery.landed
            and not delivery.narrate
            and self._spatial is not None
            and _own_effects(delivery.prepared.sheet, adj_result)
        ):
            # #231 M2 (ADR-015b 15b-50): a later hit this delivery narrates
            # that brings the flier down lands it here, on this Turn, on the
            # sequence's ledger, as the announce Turn's does.
            try:
                fell = self._resume_fall(story_id, delivery, adj_result, legs)
            except Exception as exc:  # noqa: BLE001
                fell = f"{exc}"
            if isinstance(fell, str):
                return failed(f"movement resolution failed: {fell}")
            if fell is not None:
                delivery, adj_result, legs = fell
                movement, scene = _joined(legs), legs[0][0]
        if legs and (
            creature_rest is not None or withdrawn is not None or pushed is not None
        ):
            # #231 M2: a landing these falls added is staged with the legs,
            # which such a write returns before; refused, never dropped (as
            # the same pairs are refused above, before the fall).
            return failed("a sequence paused a move and holds another creature's move")
        if delivery.award is not None and not delivery.checkpointed:
            # #231 M1 (ADR-015b): the paused Turn's GameMaster Heroic
            # Inspiration award, given after the sequence's last operation on
            # its final delivery, on the holding those operations leave; it
            # is applied and audited with this Turn, so it lands once.
            from afterworlds.pipeline.rpg import inspiration
            from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

            try:
                award, award_view = inspiration.given(
                    delivery.prepared.sheet,
                    delivery.award,
                    adj_result.proposals,
                    gm_cheating=delivery.gm_cheating,
                    beside=delivery.records,
                    hidden=delivery.award_hidden,
                )
            except AdjudicationRefusal as exc:
                return failed(f"adjudication pass failed: {exc}")
            adj_result = adj_result.model_copy(
                update={
                    "proposals": (*adj_result.proposals, award),
                    "writer_views": (*adj_result.writer_views, award_view),
                    "heroic_inspiration_award": award,
                }
            )
        if movement is not None:
            ctx.pass_forward_ledger.add("rpg_movement", outcome_text(movement))
        if adj_result.writer_views:
            ctx.pass_forward_ledger.add(
                "rpg_adjudication",
                _serialize_adj_views(
                    adj_result,
                    pending=(
                        None
                        if delivery.announcement is None
                        else delivery.announcement.player_facing_summary
                    ),
                ),
            )
        # The code-owned continuation frame (15b-24): system-authored, no new
        # Sojourner prose, and no mechanical fact (those are the views above).
        ctx.pass_forward_ledger.add(
            "rpg_resume_continuation",
            (
                _PAUSE_FRAME
                if delivery.checkpointed
                else (
                    _DEFERRED_FRAME
                    if getattr(delivery, "deferred", False)
                    else _CONTINUATION_FRAME
                )
            ),
        )

        writer_turn_id = uuid4()

        def _persist(session: Session) -> OrchestrationResult:
            persisted = self._narrative_persist(
                session,
                ctx,
                story_id,
                node_id,
                sojourner_id,
                intent_result,
                None,
                None,
                binding,
                request_risk_signal,
                latency,
                turn_start,
                writer_turn_id=writer_turn_id,
                adj_result=adj_result,
                rpg_session_id=bundle.session_id,
                rpg_character_id=bundle.character_id,
                rpg_sheet=delivery.prepared.sheet,
                delivery=delivery,
                story_mode=StoryMode.RPG,
                rpg_play_status=RpgPlayStatus.IN_PLAY,
                moved=(
                    _encounter_move(scene, movement)
                    if creature_rest is None
                    else creature_rest.moved
                ),
            )
            if persisted.disposition is not PipelineDisposition.DELIVERED:
                return persisted

            def _narrate() -> OrchestrationResult:
                return self._record_narration(
                    session,
                    story_id,
                    persisted,
                    turn_id=writer_turn_id,
                    node_id=node_id,
                    paused=delivery.checkpointed,
                    error=failed,
                )

            if creature_rest is not None and (
                creature_rest.plan is not None or creature_rest.door is not None
            ):
                assert self._spatial is not None  # noqa: S101 — planned with it
                try:
                    if creature_rest.door is not None:
                        shut_on, update = creature_rest.door
                        self._spatial.stage_update(
                            session,
                            shut_on,
                            update,
                            turn_id=writer_turn_id,
                            node_id=node_id,
                            sequence_id=sequence_id,
                        )
                    if creature_rest.plan is not None:
                        self._spatial.stage(
                            session,
                            creature_rest.plan.scene,
                            creature_rest.plan.outcome,
                            turn_id=writer_turn_id,
                            node_id=node_id,
                            sequence_id=sequence_id,
                        )
                except Exception as exc:  # noqa: BLE001
                    return failed(f"spatial record update failed: {exc}")
                return _narrate()
            if withdrawn is not None:
                assert self._spatial is not None  # noqa: S101 — planned with it
                try:  # #231 M2: no turn movement; staged with the Turn
                    self._spatial.stage(
                        session,
                        withdrawn.scene,
                        withdrawn.outcome,
                        turn_id=writer_turn_id,
                        node_id=node_id,
                        sequence_id=sequence_id,
                    )
                except Exception as exc:  # noqa: BLE001
                    return failed(f"spatial record update failed: {exc}")
                return _narrate()
            if push_plan is not None:
                assert self._spatial is not None  # noqa: S101 — planned with it
                try:  # #231 M2: a forced move, staged with the Turn
                    self._spatial.stage(
                        session,
                        push_plan.scene,
                        push_plan.outcome,
                        turn_id=writer_turn_id,
                        node_id=node_id,
                        sequence_id=sequence_id,
                    )
                except Exception as exc:  # noqa: BLE001
                    return failed(f"spatial record update failed: {exc}")
                return _narrate()
            if movement is None or scene is None:
                return _narrate()
            assert self._spatial is not None  # noqa: S101 — set with scene
            try:
                for leg_scene, leg in legs:
                    self._spatial.stage(
                        session,
                        leg_scene,
                        leg,
                        turn_id=writer_turn_id,
                        node_id=node_id,
                        sequence_id=sequence_id,
                    )
            except Exception as exc:  # noqa: BLE001
                return failed(f"spatial record update failed: {exc}")
            return _narrate()

        def _persist_bound(session: Session) -> OrchestrationResult:
            persisted = _persist(session)
            unbound = self._bind_tokens(
                session, story_id, adj_result, persisted, writer_turn_id, node_id
            )
            return persisted if unbound is None else failed(unbound)

        result = self._run_with_transaction(
            _persist_bound,
            intent_result,
            latency,
            turn_start,
            success_disposition=PipelineDisposition.DELIVERED,
            pre_transaction_fn=binding.pre_transaction_fn,
            post_transaction_fn=binding.post_transaction_fn,
        )
        self._maybe_ingest_retrieval_memory(result, story_id, StoryMode.RPG)
        return result

    def _resume_route(
        self,
        ctx: AssembledContext,
        story_id: UUID,
        node_id: UUID,
        sojourner_id: UUID,
        intent_result: IntentClassificationResult,
        binding: TurnProviderBinding,
        latency: dict[str, int],
        turn_start: float,
        request_risk_signal: bool,
        delivery: Delivery,
    ) -> OrchestrationResult:
        """Issue #211 (ADR-015b 15b-47): the Turn after the Sojourner chose
        which way a move into a sketched area goes. The move is then played
        exactly as a drawn route would be: the Planner, the move, its
        Opportunity Attacks and the GameMaster's adjudication run against
        the map and the mover as they now stand, and the answered route
        sequence completes with this Turn."""
        from afterworlds.pipeline.rpg.route_choice import RouteChoice

        assert delivery.route is not None  # noqa: S101 — the caller checked
        if self._spatial is None:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                "a chosen route needs the mapper wired",
                planner_skipped=True,
            )
        stored, option_id = delivery.route
        try:
            scene = self._spatial.prepare_chosen(
                story_id, RouteChoice.from_json(stored), option_id
            )
        except RouteRefused as exc:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"spatial route refused: {exc.reason}",
                planner_skipped=True,
            )
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"spatial consult failed: {exc}",
                planner_skipped=True,
            )
        ctx.pass_forward_ledger.add("spatial_scene", scene.planner_text())
        return self._run_narrative(
            ctx,
            story_id,
            node_id,
            sojourner_id,
            intent_result,
            binding,
            latency,
            turn_start,
            request_risk_signal,
            StoryMode.RPG,
            _scene=scene,
            _route_resume=delivery,
        )

    @staticmethod
    def _withdraw_name(delivery: Any) -> str:
        """The staged move this resume delivers, by name: Cunning Strike's
        Withdraw or a Fighter's half-Speed move (never mislabelled)."""
        from afterworlds.pipeline.rpg import withdraw

        records, proposals = delivery.records, delivery.prepared.proposals
        for i in range(delivery.delivered, len(records)):
            if withdraw.withdrew(records[i]):
                return withdraw.name_of(withdraw.move_feature(proposals[i]))
        return "Cunning Strike's Withdraw"

    def _withdraw_rest(self, story_id: UUID, delivery: Any) -> Any:
        """The paid Cunning Strike Withdraw whose record this resume delivers
        (#231 M2 party lane, :mod:`.rpg.withdraw`), planned again against the
        current map revision with the Rogue as the delivered records leave
        it: ``None`` when none. Raises when it can't be made now (the map
        changed while the Turn waited): the resume fails, nothing applied."""
        from afterworlds.pipeline.rpg import withdraw
        from afterworlds.pipeline.rpg.service import _resolver_of
        from afterworlds.services.dnd5e_state.turn import advanced

        records, prepared = delivery.records, delivery.prepared
        due = [
            i
            for i in range(delivery.delivered, len(records))
            if withdraw.withdrew(records[i])
        ]
        if not due:
            return None
        if len(due) > 1:
            raise RuntimeError("one Turn holds more than one staged move")
        route = withdraw.route_of(prepared.proposals[due[0]])
        if route is None:
            raise RuntimeError("the move's operation names no route")
        if self._spatial is None:
            raise RuntimeError("no map is wired for the move")
        base = self._spatial.prepare(story_id, "")
        if base is None or prepared.coordination is None:
            raise RuntimeError("the move's scene or encounter is gone")
        hero, subjects = advanced(
            prepared.sheet,
            dict(prepared.subjects),
            tuple(e for r in records[delivery.delivered :] for e in r.sheet_effects),
        )
        rogue, _ = _resolver_of(prepared.proposals[due[0]], hero, subjects)
        return withdraw.plan(
            self._spatial.creature_planner(base),
            rogue,
            route,
            prepared.coordination.document,
            feature=withdraw.move_feature(prepared.proposals[due[0]]),
        )

    def _shared_ends(
        self,
        story_id: UUID,
        delivery: Any,
        adj_result: AdjudicationPassResult,
        rest: _Rest,
        creature_rest: _CreatureRest | None,
        withdrawn: Any,
        pushed: Any,
    ) -> AdjudicationPassResult:
        """*adj_result* with each turn end this resume resolved judged
        (#231 M2, :func:`.rpg.shared_space.settle_resumed`) on the stored map
        with the rest of the paused move (the Sojourner's, a creature's, a
        Withdraw or a push) landed before the operations after it. Sharers
        are the Turn's reads (the encounter's roster, admitted with the Turn
        as on its first run); the announce Turn's preflight refused every end
        that could refuse here. Raises ``AdjudicationRefusal``."""
        from afterworlds.pipeline.rpg import shared_space, withdraw

        records = adj_result.proposals
        judged_on = getattr(delivery, "judged_on", None)
        if judged_on is not None:
            # A replay judged a turn end on this map revision, in operation
            # order (ADR-015b 15b-50 note): a map moved since refuses. Nothing
            # re-judges it, so the refusal holds until the map is restored.
            now = None if self._spatial is None else self._spatial.prepare(story_id, "")
            if now is None or now.revision.revision != judged_on:
                raise AdjudicationPassError(
                    "the map changed after this Turn's turn ends were judged on it"
                )
        if self._spatial is None or not any(
            shared_space.ends_turn(r) and not shared_space.judged(r) for r in records
        ):
            return adj_result
        base = self._spatial.prepare(story_id, "")
        if base is None:
            return adj_result  # no map: the rule isn't read off the map
        start = base.truth
        if rest.legs and rest.movement is not None:
            start = self._spatial.scene_after(rest.legs[0][0], rest.movement).truth
        landed: list[tuple[int, Any]] = []
        if creature_rest is not None and creature_rest.plan is not None:
            landed.append((-1, creature_rest.plan))
        if withdrawn is not None:
            at = next(i for i, r in enumerate(records) if withdraw.withdrew(r))
            landed.append((at, withdrawn))
        if pushed is not None:
            landed.append((pushed[0] - delivery.delivered, pushed[1]))
        # #231 M2 (15b-56): the sizes remembered, and those the announce Turn
        # determined, which its persisted proposals carry.
        stored = delivery.prepared.coordination
        known = shared_space.remembered(
            [
                *(() if stored is None else stored.document.sizes),
                *(s for p in delivery.prepared.proposals for s in p.bystander_sizes),
            ],
            base.record.map_id,
            start,
        )
        settled = shared_space.settle_resumed(
            records,
            lambda at: shared_space.moved(start, [x for x in landed if x[0] < at]),
            delivery.prepared.sheet,
            delivery.prepared.subjects,
            known,
        )
        return adj_result.model_copy(update={"proposals": settled})

    def _push_rest(self, story_id: UUID, delivery: Any) -> Any:
        """The Retaliation push this resume delivers (#231 M2,
        :func:`.rpg.grapple_moves.push_rest`): ``(index, plan, grapple
        ends)``, planned again on the current map revision with the subjects
        as the delivered records leave them, or ``None``. Raises when it
        can't be made now (the map or a creature changed while the Turn
        waited): the resume fails, nothing applied."""
        from afterworlds.pipeline.rpg import grapple_moves
        from afterworlds.pipeline.rpg.service import _resolver_of
        from afterworlds.services.dnd5e_state.turn import advanced

        records, prepared = delivery.records, delivery.prepared
        if not any(
            isinstance(m := json.loads(r.modifiers_json or "{}"), dict)
            and m.get("result") == "pushed"
            for r in records[delivery.delivered :]
        ):
            return None  # read first, as a Withdraw's: no push landed
        hero, subjects = advanced(
            prepared.sheet,
            dict(prepared.subjects),
            tuple(e for r in records[delivery.delivered :] for e in r.sheet_effects),
        )
        base = None if self._spatial is None else self._spatial.prepare(story_id, "")
        if base is None:
            # No map: a landed push stays recorded feet, as a Turn without one.
            return None
        from afterworlds.models.dnd5e_state import SubjectReference

        return grapple_moves.push_rest(
            base,
            prepared.proposals,
            records,
            delivery.delivered,
            lambda p: SubjectReference(
                kind="character",
                subject_id=_resolver_of(p, hero, subjects)[0].subject_id,
            ),
            {("character", str(hero.subject_id)): hero, **subjects},
            grapple_moves.reader(
                # Read-only, as the announce Turn read placed subjects.
                getattr(self._rpg_adjudication_service, "_subject_loader", None),
                story_id,
            ),
        )

    def _creature_rest(self, story_id: UUID, delivery: Any) -> _CreatureRest | None:
        """What became of a GameMaster creature's move that stopped for the
        Sojourner's Opportunity Attack (issue #211 M2b3c2, ADR-015b 15b-45)
        or readied action (M2c, 15b-40), once they answered: ``None`` when
        the sequence paused no such move.

        Declined, missed, or hit with the GameMaster's ``keep_going``, the
        rest of its route is planned from the interruption point against
        the current map revision, the creature as the Reaction leaves it and
        the movement its encounter turn has left; the Sojourner's Reaction
        on this move is already decided. A readied door response shuts the
        door first, and the rest is planned on the map with it shut and the
        doors the move had already opened carried. A rest the creature can
        no longer make (the hit left it unable, the shut door bars it, or
        the map changed) ends the move where it stands, as does the
        GameMaster's ``stop``."""
        records = delivery.records

        def move_before(i: int) -> int | None:
            # The paused move is just before its offer, or, for a committed
            # move that entered creatures, just before the effect on them
            # (issue #211 M2c3).
            for at in (i - 1, i - 2):
                if at < 0:
                    return None
                moved = records[at].creature_move
                if moved is not None:
                    reaction = records[i].reaction
                    return (
                        at
                        if reaction is not None
                        and moved.paused_by == reaction.trigger_id
                        else None
                    )
            return None

        found = next(
            (
                (i, at)
                for i in range(len(records) - 1, 0, -1)
                if records[i].reaction is not None
                and (at := move_before(i)) is not None
            ),
            None,
        )
        if found is None or found[0] < delivery.delivered:
            return None
        from afterworlds.models.dnd5e_state import SubjectReference

        index, moved_at = found
        offer, moved = records[index], records[moved_at].creature_move
        assert offer.reaction is not None and moved is not None  # noqa: S101
        mover = SubjectReference(kind="creature", subject_id=moved.mover.subject_id)
        if self._spatial is None:
            raise RuntimeError("no map is wired for the creature's move")
        base = self._spatial.prepare(story_id, "")
        if base is None:
            raise RuntimeError("the scene of the paused creature move is gone")
        placed = base.truth.token(moved.token_id)
        door: tuple[Any, Any] | None = None
        if offer.door_closed is not None:
            # The door the readied response shut, before the rest is planned.
            shut, update = self._spatial.shut(base, offer.door_closed)
            door, base = (base, update), shut
        readied = moved.paused_by is not None and moved.paused_by.startswith("ready:")
        stopped: dict[str, object] = {
            "creature": (
                placed.label if placed is not None and placed.label else moved.token_id
            ),
            "stays_at": moved.travelled[-1],
            (
                "stopped_after_your_readied_action"
                if readied
                else "stopped_after_your_opportunity_attack"
            ): True,
        }
        if door is not None:
            stopped["door_shut"] = offer.door_closed
        # The Sojourner's character saw it at the interruption point.
        stays = _CreatureRest(
            None,
            json.dumps({"creature_moves": [stopped]}, sort_keys=True),
            None,
            door,
        )
        if not offer.reaction.move_goes_on or len(moved.ahead) < 2:
            return stays
        from afterworlds.mapper.coords import label
        from afterworlds.models.rpg import CreatureMoveSelection
        from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
        from afterworlds.services.dnd5e_state import coordination
        from afterworlds.services.dnd5e_state.turn import TurnCreature, advanced

        prepared = delivery.prepared
        read = prepared.coordination
        if read is None:
            raise RuntimeError("the paused creature move has no encounter state")
        _, subjects = advanced(
            prepared.sheet, dict(prepared.subjects), offer.sheet_effects
        )
        creature = subjects.get(("creature", str(moved.mover.subject_id)))
        if not isinstance(creature, TurnCreature):
            raise RuntimeError("the paused creature was not read")
        spent = coordination.spent_ft(read.document, mover)
        if spent is None:
            raise RuntimeError("the paused creature move left the encounter")
        # A committed entry's rest goes on from what its own movement has
        # spent, none of the turn's (issue #211 M2c3).
        own = moved.movement_spent_ft if moved.entry is not None else spent
        # Dash and Disengage, taken with the first leg, are in the encounter
        # state and last the rest of the creature's turn.
        selection = CreatureMoveSelection(
            mover=moved.mover,
            route=moved.ahead,
            aware_of=moved.aware_of,
            entry=moved.entry,
        )
        reactor = SubjectReference(
            kind="character", subject_id=prepared.sheet.subject_id
        )
        # #231 M2 (A-44): the companions that answered this leg's start were
        # judged on the whole declared route, the rest included.
        answered: set[SubjectReference] = set()
        at = moved_at - 1
        while at >= 0 and (gone := records[at].reaction) is not None:
            if gone.trigger_id != f"opportunity_attack:{moved.token_id}":
                break
            answered.add(
                SubjectReference(
                    kind=gone.reactor.kind, subject_id=gone.reactor.subject_id
                )
            )
            at -= 1
        try:
            plan = self._spatial.creature_planner(base)(
                selection,
                creature,
                own,
                read.document,
                (),
                exempt=frozenset({reactor, *answered}),
                carried=(moved.doors_opened, 0),
            )
        except AdjudicationRefusal:
            return stays
        trampled = set(moved.entered)
        if plan.pause is not None or any(
            t.token_id not in trampled for t in plan.entered
        ):
            # Interim (M2c3): the rest of a committed move that would enter a
            # creature has no dice on this sequence for its effect, so the
            # move ends where it stands. The first leg refuses such a route.
            # One the first leg already entered was targeted once, as the
            # entry says, so the rest may pass through it again.
            return stays
        text = self._spatial.creature_moves_text((plan,))
        return _CreatureRest(
            plan,
            text,
            EncounterMove(
                mover,
                0 if moved.entry is not None else plan.outcome.movement_spent_ft,
                spent,
                tuple(label(sq) for sq in plan.outcome.travelled),
            ),
            door,
        )

    def _resume_fall(
        self,
        story_id: UUID,
        delivery: Delivery,
        adj_result: AdjudicationPassResult,
        legs: tuple[tuple[SceneTurn, MoveOutcome], ...],
    ) -> (
        tuple[
            Delivery,
            AdjudicationPassResult,
            tuple[tuple[SceneTurn, MoveOutcome], ...],
        ]
        | str
        | None
    ):
        """#231 M2: the flier's fall at a resumed delivery (a later pause's
        checkpoint, or the final delivery), where the rest walked leaves it
        (its place, when nothing was walked), on the records it narrates. A
        die it draws goes on the sequence's ledger before narration
        (:meth:`ActionResolutionService.land`); a retry serves it from there.
        Every trigger not yet resolved lapses. ``None`` when it stays up."""
        from dataclasses import replace

        assert self._spatial is not None  # noqa: S101 — caller checks
        if self._rpg_dice_service is None:
            return "no dice service is wired"
        if legs:
            scene, movement = legs[-1][0], legs[-1][1]
        else:
            here = self._spatial.prepare(story_id, "")
            if here is None:
                return "the paused move's map is gone"
            scene, movement = here, None
        fell = _fall_aloft(
            self._spatial,
            scene,
            movement,
            delivery.prepared.sheet,
            adj_result,
            sequence_id=delivery.bundle.sequence_id,
            op=delivery.fall_op,
            gm_cheating=delivery.gm_cheating,
            player_rolls=delivery.player_rolls,
            backend=self._rpg_dice_service,
            rolls=delivery.landing,
            shared=self._fall_shared(story_id),
            auras=self._fall_scan(story_id, scene, adj_result),
        )
        if fell is None and delivery.landing:
            return "the fall on the sequence's ledger no longer comes"
        if fell is not None and not isinstance(fell, str):
            # #231 M2 (15b-50 note): the ends this delivery resolved after the
            # grounding were judged with the flier aloft (``_shared_ends``):
            # judged again on its landing, before its die is on the ledger.
            landed = self._delivery_landed_ends(
                scene,
                movement,
                fell.landing if isinstance(fell, _FallAsks) else fell[2],
                delivery.prepared.sheet,
                adj_result,
                None if isinstance(fell, _FallAsks) else fell[0],
            )
            if isinstance(landed, str):
                return landed
            adj_result = landed
        if isinstance(fell, _FallAsks):
            return self._hold_fall(delivery, adj_result, legs, scene, fell)
        if fell is None or isinstance(fell, str):
            return fell
        record, view, lost, steps = fell
        revision = delivery.revision
        if steps:
            assert self._rpg_sequence_service is not None  # noqa: S101
            revision = self._rpg_sequence_service.land(
                delivery.bundle.sequence_id, revision, record, steps
            )
        paused = delivery.paused
        if paused is not None:
            resolved = {
                r.reaction.trigger_id
                for r in delivery.records
                if r.reaction is not None
            }
            rest, unreached = paused
            later = {t for t, _ in rest.triggers} - resolved
            paused = (rest, tuple(sorted({*unreached, *later})))
        views = adj_result.writer_views
        asks = delivery.announcement is not None and bool(views)
        at = len(views) - (asks and views[-1] == delivery.announcement)
        return (
            replace(delivery, revision=revision, paused=paused, fell=True),
            adj_result.model_copy(
                update={
                    "proposals": (*adj_result.proposals, record),
                    "writer_views": (*views[:at], view, *views[at:]),
                }
            ),
            (*legs[:-1], (scene, lost)),
        )

    def _delivery_landed_ends(
        self,
        scene: SceneTurn,
        movement: MoveOutcome | None,
        lost: MoveOutcome,
        sheet: TurnCharacter,
        adj_result: AdjudicationPassResult,
        fall: Any,
    ) -> AdjudicationPassResult | str:
        """#231 M2: :func:`_landed_ends` for a resumed delivery's fall
        (*fall* ``None``: it asks, so its outcome waits). The map is the one
        the delivery stands on, the rest walked included; a delivery that
        moved another token has none this can rebuild (fail closed where an
        end follows the grounding). A changed end is replaced in place (the
        fall keeps its place on the sequence's ledger); one whose outcome
        waits on the fall refuses. Before anything is written."""
        from afterworlds.pipeline.rpg import shared_space

        assert self._spatial is not None  # noqa: S101 — caller checks
        mover = scene.mover
        if mover is None:
            return adj_result
        base = (
            scene.truth
            if movement is None
            else self._spatial.scene_after(scene, movement).truth
        )
        records = list(adj_result.proposals)
        shared = (
            None
            if any(shared_space.moves_a_token(r) for r in records)
            else shared_space.Scene(base, {}, {}, {})
        )
        flier = mover.profile.token_id
        judged = _landed_ends(
            shared,
            flier,
            self._spatial.scene_after(scene, lost).truth.token(flier),
            sheet,
            adj_result,
            records,
            fall,
            map_id=scene.record.map_id,
        )
        if judged is None:
            return adj_result
        if isinstance(judged, str):
            return judged
        _, changed = judged
        if fall is None:
            # Its outcome waits (whether the flier lives): a changed Prone
            # refuses; a status only (``exempt``, not ``alone``) is left.
            if any(
                len(s.sheet_effects) != len(records[j].sheet_effects)
                for j, s in changed.items()
            ):
                return _shared_landing_refused()
            return adj_result
        for j, s in changed.items():
            records[j] = s
        return adj_result.model_copy(update={"proposals": tuple(records)})

    def _fall_scan(
        self, story_id: UUID, scene: SceneTurn, adj_result: AdjudicationPassResult
    ) -> Callable[[TurnCharacter, MoveOutcome], Any] | None:
        """The aura scan before a resumed fall's Relentless Rage question
        (CRD Issue 15d), on the map as its landing leaves it: the story it
        read, or a refusal (``RpgAdjudicationPassService.fall_auras``)."""
        service = self._rpg_adjudication_service
        if service is None or self._spatial is None:
            return None
        spatial = self._spatial
        read = adj_result.coordination

        def scan(mover: TurnCharacter, lost: MoveOutcome) -> Any:
            tokens = spatial.scene_after(scene, lost).truth.tokens
            return service.fall_auras(
                story_id,
                mover,
                tokens,
                None if read is None else read.document,
                adj_result.proposals,
            )

        return scan

    def _hold_fall(
        self,
        delivery: Delivery,
        adj_result: AdjudicationPassResult,
        legs: tuple[tuple[SceneTurn, MoveOutcome], ...],
        scene: SceneTurn,
        asks: _FallAsks,
    ) -> (
        tuple[
            Delivery,
            AdjudicationPassResult,
            tuple[tuple[SceneTurn, MoveOutcome], ...],
        ]
        | str
    ):
        """#231 M2 (ADR-015b 15b-50): the flier's fall at the final delivery
        asks the Sojourner, so this Turn becomes a delivery checkpoint: the
        fall is held on the sequence (:meth:`ActionResolutionService.hold_fall`,
        before anything is narrated), and this Turn narrates what resolved
        and the question, applies it and lands the flier. A later pause's Turn
        already asks one question, so there the Turn refuses."""
        from dataclasses import replace

        from afterworlds.pipeline.rpg.falls import fall_stored

        if delivery.checkpointed or delivery.paused is not None:
            return _TWO_QUESTIONS
        assert self._rpg_sequence_service is not None  # noqa: S101
        revision, asked = self._rpg_sequence_service.hold_fall(
            delivery.bundle.sequence_id,
            delivery.revision,
            fall_stored(asks.fall),
            asks.steps,
            asks.pause,
            discovery=asks.scan,
        )
        return (
            replace(
                delivery,
                revision=revision,
                narrate=True,
                fallen=True,
                announcement=asked,
            ),
            adj_result.model_copy(
                update={
                    "writer_views": (*adj_result.writer_views, asked),
                    "discovery": adj_result.discovery or asks.scan,
                }
            ),
            (*legs[:-1], (scene, asks.landing)),
        )

    def _held_landing(
        self,
        story_id: UUID,
        delivery: Delivery,
        adj_result: AdjudicationPassResult,
        legs: tuple[tuple[SceneTurn, MoveOutcome], ...],
    ) -> tuple[tuple[SceneTurn, MoveOutcome], ...] | str:
        """#231 M2: a retry of the Turn that held the flier's fall
        (:meth:`_hold_fall`): the move walked as it walked, and the landing
        staged again where it leaves the flier, with no die (the fall's is
        the held sequence's), guarded as when it was held."""
        from dataclasses import replace

        from afterworlds.services.dnd5e_state.turn import with_effects

        assert self._spatial is not None  # noqa: S101 — caller checks
        if self._rpg_dice_service is None:
            return "no dice service is wired"
        if legs:
            scene, movement = legs[-1][0], legs[-1][1]
        else:
            here = self._spatial.prepare(story_id, "")
            if here is None:
                return "the paused move's map is gone"
            scene, movement = here, None
        if scene.mover is None:
            return "the held fall's mover is not on the map"
        sheet = delivery.prepared.sheet
        mine = _own_effects(sheet, adj_result)
        after = with_effects(sheet, mine)
        read = adj_result.coordination
        lost = self._spatial.aloft_fall(
            scene,
            movement,
            after,
            _priced_mover(scene.mover, sheet, mine, scene.mover.profile.spent_ft),
            _fall_guarded(
                self._rpg_dice_service,
                scene,
                lambda: after,
                lambda: (
                    None if read is None else read.document,
                    adj_result.proposals,
                ),
                self._fall_shared(story_id),
            ),
            own_die=True,
        )
        if isinstance(lost, str):
            return lost
        if lost is None or lost.fall is None:
            return "the fall the sequence holds no longer comes"
        if _shared_landing_held(scene, lost, sheet, adj_result):  # as when held
            return _shared_landing_refused()
        return (*legs[:-1], (scene, replace(lost, fall=None)))

    def _remainder(self, story_id: UUID, delivery: Any) -> _Rest | None:
        """The rest of the move a sequence paused (issue #211 M2b2,
        ADR-015b 15b-41), leg by leg; the whole of it as one outcome for the
        Writer (``None`` when nothing more was walked); and the later
        triggers the mover never reached, whose attacks therefore never
        came. ``None`` when the sequence paused no move.

        The continuation is intent, not authority. The route from the
        interruption point is prepared against the current map revision and
        walked against the movement the mover's encounter turn has left. The
        mover is priced, for each stretch, from its state after the attacks
        it has passed: those up to the paused one for the first stretch,
        then each later hit the Sojourner kept going past from its own step
        (a hit that left them Prone crawls on from there). A later hit they
        stopped at cuts the route; a stretch over their movement goes as far
        as it can; one that would fall stops on the square before the fall,
        since the fall's die is not yet on the sequence's ledger (interim).
        A later attack comes only if the mover could take the step that
        leaves its reach; one they never reached lapses (interim: its rolls,
        made before the walk, stay on the audit).

        A delivery due at a resumed move's later pause (issue #211 M2b3)
        walks only to that pause, which the mover must still reach, and
        returns where the move now stands and the triggers after it the
        mover can't reach from there (``_Rest.paused``)."""
        from dataclasses import replace

        from afterworlds.mapper.coords import parse as _parse_square

        continuation = delivery.continuation
        if continuation is None:
            return None
        if delivery.landed:
            # #231 M2: the flier fell at the pause (its announce Turn); the
            # rest was a flight, not a move from the ground: nothing is walked.
            return _Rest((), None, frozenset(), None)
        due = delivery.due
        squares, stop = continuation.remaining(delivery.stopped_by)
        # A move on into a sketched area (issue #211) still steps through the
        # way when the Sojourner keeps going from its last square.
        hop = hop_from(continuation.hop) if stop is None and due is None else None
        # A later pause on the route's last square still has the step
        # through the way ahead of it, though no square is left to walk.
        ahead_of_due = due is not None and continuation.hop is not None
        if (len(squares) < 2 and hop is None and not ahead_of_due) or (
            stop == 0 and due is None
        ):
            if due is not None:
                raise RuntimeError("the paused move has no route past its pause")
            return _Rest((), None, frozenset(), None)
        if self._spatial is None:
            raise RuntimeError("no spatial service is wired")
        if len(squares) < 2:
            scene = self._spatial.prepare(story_id, "")
            if scene is not None and scene.mover is not None:
                token = scene.truth.token(scene.mover.profile.token_id)
                if token is None or token.square != _parse_square(squares[0]):
                    raise RuntimeError("the paused mover is no longer at its pause")
                scene = replace(
                    scene,
                    intent=MoveIntent(
                        route=(token.square,),
                        dash=continuation.dash,
                        disengage=continuation.disengage,
                    ),
                )
        else:
            scene = self._spatial.prepare(
                story_id,
                "",
                DrawnRoute(
                    squares=squares,
                    dash=continuation.dash,
                    disengage=continuation.disengage,
                    # #231 M2: a paused flight goes on at its heights.
                    z_ft=continuation.rest_z(),
                ),
            )
        if scene is None or scene.mover is None or scene.intent is None:
            raise RuntimeError("the paused move's map or mover is gone")
        # #231 M2-DSH-01: the rest keeps how its Dash or Disengage was paid.
        scene = replace(
            scene,
            intent=replace(scene.intent, bonus_action=continuation.bonus_action),
        )
        assert scene.mover is not None and scene.intent is not None  # noqa: S101
        base_mover = scene.mover
        if continuation.surfaces:
            # On top of a balcony or beneath it, as the paused move had it.
            scene = replace(
                scene,
                intent=replace(
                    scene.intent,
                    surfaces=tuple(
                        (_parse_square(s), z) for s, z in continuation.surfaces
                    ),
                ),
            )
        assert scene.intent is not None  # noqa: S101 — checked above
        # The rest goes on through the way only when the Sojourner keeps
        # going (``hop``), but every walk of it passes the route's last square
        # on that way, so a square only passed there (an ally's) is passed.
        through = hop_from(continuation.hop)
        if through is not None:
            scene = replace(scene, intent=replace(scene.intent, coarse_hop=through))
        prepared = delivery.prepared
        paused_step = continuation.step_of(continuation.paused_by)
        if paused_step is None:
            raise RuntimeError("the paused move names no trigger it paused at")

        def step(record: Any) -> int | None:
            if record.reaction is None:
                return None
            at: int | None = continuation.step_of(record.reaction.trigger_id)
            return at

        def mover_after(through: int, spent_ft: int | None = None) -> Mover:
            # What a checkpoint applied is already in the mover read.
            return _priced_mover(
                base_mover,
                prepared.sheet,
                (
                    e
                    for r in delivery.records[delivery.delivered :]
                    if (at := step(r)) is not None and at <= through
                    for e in r.sheet_effects
                ),
                base_mover.profile.spent_ft if spent_ft is None else spent_ft,
            )

        offset = continuation.paused_at
        if due is not None:
            # The Turn of a later pause: the move to it, priced as the
            # attacks up to the last pause leave the mover, and no further.
            due_step = continuation.step_of(due)
            if due_step is None or stop is None:
                raise RuntimeError("the move paused again at no trigger of its own")
            walked: tuple[tuple[SceneTurn, MoveOutcome], ...] = ()
            here, carried, moved_ft = scene, continuation.carried, 0
            ahead = hop_from(continuation.hop)
            if stop:
                walked, left, carried, reached = self._spatial.walk_on(
                    scene,
                    ((mover_after(paused_step), stop, due),),
                    carried,
                )
                came = bool(walked) and happened(due, stop, left, reached)
                if (
                    not came
                    and ahead is not None
                    and walked
                    and stop == len(squares) - 1
                    and left == stop
                    and walked[-1][1].final_square == _parse_square(squares[stop])
                    and self._spatial.could_step_through(*walked[-1], ahead)
                ):
                    # The pause is on the route's last square, the step
                    # through the way still ahead: the mover leaves it only
                    # by that step, taken after the decision, so the attack
                    # against it comes if the step could be taken.
                    came = True
                waits = stop
                if not came and walked:
                    # The pause is on a square the mover only passes (an
                    # ally's): it waits on the last square before it where
                    # it fits, as a first pause there does.
                    before = self._spatial.waits_before(
                        scene, walked[-1], stop, due, ahead
                    )
                    if before is not None:
                        came, waits = True, before
                if not came:
                    raise RuntimeError(
                        "the paused move no longer reaches the attack it paused at"
                    )
                here = self._spatial.scene_after(*walked[-1])
                moved_ft = sum(o.movement_spent_ft for _, o in walked)
                due_step = continuation.paused_at + waits
            paused = replace(
                continuation, paused_at=due_step, paused_by=due, carried=carried
            )
            # The move walks only to this pause, but the triggers past it
            # are judged on the whole rest, the step through the way
            # included, so an attack there isn't wrongly lapsed.
            if ahead is not None and here.intent is not None:
                here = replace(here, intent=replace(here.intent, coarse_hop=ahead))
            unreached = self._spatial.unreached(
                here,
                paused,
                mover_after(due_step, base_mover.profile.spent_ft + moved_ft),
            )
            return _Rest(
                walked,
                _joined(walked) if walked else None,
                frozenset(),
                (paused, unreached),
            )

        # Each later hit the Sojourner kept going past, before any stop,
        # starts a stretch priced with its effects.
        kept = sorted(
            {
                (at, r.reaction.trigger_id)
                for r in delivery.records
                if r.sheet_effects
                and r.reaction is not None
                and (at := step(r)) is not None
                and paused_step < at
                and (stop is None or at - offset < stop)
            }
        )
        legs: list[tuple[Mover, int | None, str]] = []
        start = paused_step
        for at, by in kept:
            legs.append((mover_after(start), at - offset, by))
            start = at
        legs.append((mover_after(start), stop, str(delivery.stopped_by)))
        walked, left, _, reached = self._spatial.walk_on(
            scene, tuple(legs), continuation.carried
        )
        lapsed = frozenset(
            r.reaction.trigger_id
            for r in delivery.records
            if r.reaction is not None
            and (at := step(r)) is not None
            and at > paused_step
            and not happened(r.reaction.trigger_id, at - offset, left, reached)
        )
        return _Rest(walked, (_joined(walked) if walked else None), lapsed, None)

    # ------------------------------------------------------------------
    # OOC path
    # ------------------------------------------------------------------

    def _build_rpg_ooc_state(self, story_id: UUID) -> str | None:
        """Build a player-visible RPG state payload for the OOC handler ledger.

        Returns None when rpg_session_sheet_resolver is not wired (graceful
        degrade — OOC prompt instructs the model to say it lacks state).
        Raises on resolver or service failure; caller maps to PIPELINE_ERROR.

        Allowlisted fields only — never serialises the full sheet or a
        sequence's stored authority; a pending interaction appears only as its
        player-visible redirect text (CRD Issue 15b).
        """
        if self._rpg_session_sheet_resolver is None:
            return None
        session_state, sheet = self._rpg_session_sheet_resolver(story_id)
        parts: list[str] = [
            "## RPG Session State",
            f"play_status: {session_state.play_status.value}",
            f"setup_phase: {session_state.setup_phase.value}",
            f"dice_handling: {session_state.dice_handling.value}",
            f"gm_cheating: {session_state.gm_cheating}",
            f"tone: {session_state.tone.value}",
            f"session_type: {session_state.session_type.value}",
        ]
        if self._rpg_visible_state_service is not None:
            visible = self._rpg_visible_state_service.build(sheet.stored, sheet.items)
        else:
            visible = None
        if visible is not None:
            char = visible.character
            parts += [
                "",
                "## Character",
                f"name: {char.character_name}",
                f"class: {char.character_class}",
                f"level: {char.level}",
                f"hp: {char.current_hp}/{char.maximum_hp}",
                (
                    f"conditions: {', '.join(char.active_conditions)}"
                    if char.active_conditions
                    else "conditions: none"
                ),
            ]
        if self._rpg_sequence_service is not None:
            unresolved = self._rpg_sequence_service.unresolved(story_id)
            if unresolved is not None:
                parts += [
                    "",
                    "## Pending Interaction",
                    f"state: {unresolved.interaction_phase.value}",
                    f"instruction: {unresolved.redirect_message}",
                ]
        return "\n".join(parts)

    def _run_ooc(
        self,
        ctx: AssembledContext,
        story_id: UUID,
        node_id: UUID,
        sojourner_id: UUID,
        intent_result: IntentClassificationResult,
        binding: TurnProviderBinding,
        latency: dict[str, int],
        turn_start: float,
        request_risk_signal: bool,
        *,
        story_mode: StoryMode,
        pre_writing_state: WritingSessionState | None = None,
        ooc_error_only: bool = False,
    ) -> OrchestrationResult:
        input_safety: SafetyResult | None = None
        preflight_ctx = SafetyPolicyContext(
            eligible_writer_routes=binding.eligible_writer_routes,
            request_risk_signal=request_risk_signal,
            access_path=binding.access_path,
        )
        if self._safety_policy.should_run_input_preflight(preflight_ctx):
            try:
                input_safety, ms = _timed(
                    lambda: self._safety_service.check(
                        ctx,
                        ctx.volatile_suffix.current_input,
                        SafetyTarget.INPUT,
                        provider=ScopedProviderAdapter(binding.adapter, sojourner_id),  # type: ignore[arg-type]
                    )
                )
                latency["input_safety"] = ms
            except SafetyPassError as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"input safety failed: {exc}",
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"input safety unexpected error: {exc}",
                )
            assert input_safety is not None  # noqa: S101 — mypy narrowing
            if input_safety.verdict is SafetyVerdict.BLOCK:
                return self._build_result(
                    PipelineDisposition.BLOCKED_INPUT_SAFETY,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                )

        # Select mode-specific OOC handler; RPG/Branching/Writing each have a prompt.
        if story_mode is StoryMode.RPG:
            ooc_prompt = self._rpg_ooc_handler_prompt
        elif story_mode is StoryMode.BRANCHING:
            ooc_prompt = self._branching_ooc_handler_prompt
        elif story_mode is StoryMode.WRITING:
            ooc_prompt = self._writing_ooc_handler_prompt
        else:
            ooc_prompt = self._ooc_handler_prompt
        ooc_ctx = _swap_system_prompt(ctx, ooc_prompt)

        code_reply: Answer | None = None
        if story_mode is StoryMode.RPG:
            try:
                rpg_ooc_state = self._build_rpg_ooc_state(story_id)
            except Exception as exc:  # noqa: BLE001
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"rpg_ooc_state build failed: {exc}",
                )
            if rpg_ooc_state:
                ooc_ctx.pass_forward_ledger.add("rpg_ooc_state", rpg_ooc_state)
            if self._rpg_ooc_outcomes is not None:
                try:
                    code_reply = self._rpg_ooc_outcomes(
                        story_id, ctx.volatile_suffix.current_input
                    )
                except Exception:  # noqa: BLE001 -- never the Writer
                    # No completed diagnostic: a pipeline error, so nothing is
                    # delivered, charged or waived (ADR-013); the summary is
                    # the safe message, never the exception text.
                    logger.exception("rpg ooc anomaly check failed")
                    from afterworlds.pipeline.rpg import ooc_outcomes  # noqa: PLC0415

                    return self._pipeline_error(
                        intent_result,
                        latency,
                        turn_start,
                        ooc_outcomes.UNAVAILABLE,
                        input_safety_result=input_safety,
                    )
        elif story_mode is StoryMode.WRITING and pre_writing_state is not None:
            from afterworlds.pipeline.writing.context import (  # noqa: PLC0415
                render_writing_ooc_state_block as _writing_ooc_state_fn,
            )

            _writing_ooc_block = _writing_ooc_state_fn(pre_writing_state)
            if _writing_ooc_block:
                ooc_ctx.pass_forward_ledger.add("writing_ooc_state", _writing_ooc_block)

        if ooc_error_only and (
            code_reply is None or code_reply.verdict is not OocVerdict.ERROR
        ):
            # This Turn's own check must confirm the error it was admitted
            # for (CRD Issue 15d, #231); nothing is written or charged.
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                _OOC_ERROR_ONLY_REFUSAL,
                input_safety_result=input_safety,
            )

        result = self._run_with_transaction(
            lambda session: self._ooc_persist(
                session,
                ooc_ctx,
                story_id,
                node_id,
                sojourner_id,
                intent_result,
                input_safety,
                binding,
                request_risk_signal,
                latency,
                turn_start,
                story_mode=story_mode,
                writing_session_state=pre_writing_state,
                code_reply=None if code_reply is None else code_reply.text,
            ),
            intent_result,
            latency,
            turn_start,
            success_disposition=PipelineDisposition.OOC_HANDLED,
            pre_transaction_fn=binding.pre_transaction_fn,
            post_transaction_fn=binding.post_transaction_fn,
        )
        if code_reply is not None and result.disposition is (
            PipelineDisposition.OOC_HANDLED
        ):
            # The verdict of the check whose reply this Turn delivered: what
            # the route bills by (ADR-013, #231 diagnostic billing).
            result = result.model_copy(update={"ooc_verdict": code_reply.verdict})
        return result

    def _ooc_persist(
        self,
        session: Session,
        ooc_ctx: AssembledContext,
        story_id: UUID,
        node_id: UUID,
        sojourner_id: UUID,
        intent_result: IntentClassificationResult,
        input_safety: SafetyResult | None,
        binding: TurnProviderBinding,
        request_risk_signal: bool,
        latency: dict[str, int],
        turn_start: float,
        *,
        story_mode: StoryMode,
        writing_session_state: WritingSessionState | None = None,
        code_reply: str | None = None,
    ) -> OrchestrationResult:
        ooc_turn_id = uuid4()
        try:
            if code_reply is not None:
                writer_result = _code_owned_ooc_turn(
                    session, ooc_ctx, story_id, node_id, ooc_turn_id, code_reply
                )
            else:
                writer_result, ms = _timed(
                    lambda: self._writer_service.write(
                        ooc_ctx,
                        story_id,
                        node_id,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                            turn_id=ooc_turn_id,
                        ),
                        session=session,
                        turn_id=ooc_turn_id,
                    )
                )
                latency["writer"] = ms
        except ProviderRefusalError as exc:
            return self._build_result(
                PipelineDisposition.REFUSED_BY_PROVIDER,
                intent_result,
                latency,
                turn_start,
                input_safety_result=input_safety,
                provider_refusal=exc.refusal,
            )
        except WriterPassError as exc:
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"ooc handler failed: {exc}",
                input_safety_result=input_safety,
            )
        except Exception as exc:  # noqa: BLE001 — see boundary docstring
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"ooc writer unexpected error: {exc}",
                input_safety_result=input_safety,
            )

        output_safety: SafetyResult | None = None
        audit_ctx = SafetyPolicyContext(
            eligible_writer_routes=binding.eligible_writer_routes,
            request_risk_signal=request_risk_signal,
            access_path=binding.access_path,
            writer_result=writer_result,
        )
        if self._safety_policy.should_run_output_audit(audit_ctx):
            _ooc_post_writer_turn_id = writer_result.turn_id
            try:
                output_safety, ms = _timed(
                    lambda: self._safety_service.check(
                        ooc_ctx,
                        writer_result.assistant_output,
                        SafetyTarget.OUTPUT,
                        provider=ScopedProviderAdapter(
                            binding.adapter,  # type: ignore[arg-type]
                            sojourner_id,
                            turn_id=_ooc_post_writer_turn_id,
                        ),
                    )
                )
                latency["output_safety"] = ms
            except SafetyPassError as exc:
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"output safety failed: {exc}",
                    input_safety_result=input_safety,
                    writer_result=writer_result,
                )
            except Exception as exc:  # noqa: BLE001 — see boundary docstring
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"output safety unexpected error: {exc}",
                    input_safety_result=input_safety,
                    writer_result=writer_result,
                )
            assert output_safety is not None  # noqa: S101 — mypy narrowing
            if output_safety.verdict is SafetyVerdict.BLOCK:
                return self._build_result(
                    PipelineDisposition.BLOCKED_OUTPUT_SAFETY,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=input_safety,
                    writer_result=writer_result,
                    output_safety_result=output_safety,
                )

        # Phase F (OOC config extraction): for BRANCHING turns, extract any
        # interaction-config changes the Sojourner requested and persist them
        # inside this transaction.  Best-effort — failure skips persistence
        # without blocking OOC_HANDLED.
        _ooc_cfg_extractor_result: object | None = None
        # Set when a requested switch to HYBRID/TRUE_CYOA is suppressed because no
        # compatible branch-count range exists.  Appended to the delivered OOC
        # output so the prose response cannot imply a style change that
        # persistence did not actually make (confirmation/persistence parity).
        _ooc_style_noop_note: str | None = None
        # Set when an OOC request supplied an explicit branch_count_range that is
        # invalid for the applicable style and is therefore discarded.  Surfaced
        # for the range-only case (when no style switch was suppressed for the
        # same reason) so the prose cannot imply a range change that did not
        # persist.  Mutually exclusive with _ooc_style_noop_note to avoid
        # contradictory duplicate corrections.
        _ooc_range_noop_note: str | None = None
        # Set when the OOC extractor returned a persona_id that is not in the
        # Writing persona registry, so the persona change was not persisted.
        # Appended to the delivery note so the prose cannot imply a switch that
        # did not happen.
        _ooc_persona_noop_note: str | None = None
        # Set when a requested IN_PLAY transition is suppressed because no
        # verified Writing persona is present after the update.  Appended to the
        # delivery note so the prose cannot imply a setup completion that did
        # not happen.  Can fire together with _ooc_persona_noop_note when the
        # extractor returns an unrecognised persona_id AND play_status=IN_PLAY.
        _ooc_play_noop_note: str | None = None
        # Set when a requested form=OTHER lacks a valid effective form_other (no
        # nonblank new value, and the existing row is not already form=OTHER
        # with a valid custom description).  The CRUD guard silently skips this
        # form change to avoid an unreadable row; surfaced here so the prose
        # cannot imply the form changed when it did not persist.
        _ooc_form_noop_note: str | None = None
        # Set when a requested blank/whitespace specific_goals update is
        # suppressed because the effective post-update play_status is (or
        # remains) IN_PLAY.  Confirmation/persistence parity: the CRUD guard
        # silently keeps the existing goal to avoid an unreadable row;
        # surfaced here so the prose cannot imply the goal was cleared when it
        # was not.  Blank goals remain allowed when the same update
        # transitions the session to SETUP (no note in that case).
        _ooc_goal_noop_note: str | None = None
        if (
            story_mode is StoryMode.BRANCHING
            and self._branching_ooc_config_extractor is not None
        ):
            try:
                from afterworlds.models.enums import InteractionStyle as _IS
                from afterworlds.models.session import BranchingSessionState as _BSS
                from afterworlds.persistence.crud.session_state import (
                    apply_branching_config_update as _apply_cfg,
                )
                from afterworlds.persistence.crud.session_state import (
                    get_branching_session_state_by_story as _get_bss,
                )
                from afterworlds.pipeline.branching.config import (
                    ALLOWED_RANGES_BY_STYLE as _ALLOWED,
                )

                # Scope the extractor's provider call to the OOC prose-writer's
                # turn so any refusal/fallback/provider-call audit row is
                # reconstructable from that same turn (post-writer convention,
                # mirroring the output-audit call above).  turn_id may be None
                # if the writer did not produce one — ScopedProviderAdapter
                # omits it safely in that case.
                _extract_result = self._branching_ooc_config_extractor.extract(
                    ooc_ctx,
                    ScopedProviderAdapter(
                        binding.adapter,  # type: ignore[arg-type]
                        sojourner_id,
                        turn_id=writer_result.turn_id,
                    ),
                )
                # Capture metrics immediately so usage is visible to settlement
                # even if a later best-effort persistence step raises.
                _ooc_cfg_extractor_result = _extract_result
                _cfg_update = _extract_result.config_update

                # Determine the target interaction style for range validation.
                _bss_row: _BSS | None = None
                _target_style: _IS | None = _cfg_update.interaction_style
                if _target_style is None:
                    _bss_row = _get_bss(session, story_id)
                    _target_style = (
                        _bss_row.interaction_style if _bss_row is not None else None
                    )

                # Separate "no range requested" from "explicit range requested but
                # later found invalid" so the two cases get different treatment.
                _requested_range = _cfg_update.branch_count_range

                # Validate branch_count_range against the target style.  Track
                # whether an explicitly requested range was rejected so the
                # range-only case can surface a corrective note (the style-only
                # suppression already carries its own note below).
                _range_invalid = False
                _validated_range = _requested_range
                if _validated_range is not None and _target_style is not None:
                    _allowed_ranges = _ALLOWED.get(_target_style)
                    if (
                        _allowed_ranges is None
                        or _validated_range not in _allowed_ranges
                    ):
                        _range_invalid = True
                        _validated_range = None  # discard invalid range

                # Determine persistence strategy for the style × range pair to
                # avoid leaving the row in a mismatched configuration:
                # • FREEFORM_ONLY: persist style, clear range to NULL.
                # • HYBRID/TRUE_CYOA with a valid requested range: persist both.
                # • HYBRID/TRUE_CYOA, no range requested, persisted range
                #   compatible with target style: persist style, keep existing range.
                # • HYBRID/TRUE_CYOA, no range requested, persisted range
                #   incompatible (or absent): suppress style change (atomicity).
                # • HYBRID/TRUE_CYOA, explicit range requested but invalid:
                #   suppress style change (do not fall back to persisted range).
                _apply_style = _cfg_update.interaction_style
                _should_clear_range = False
                if _cfg_update.interaction_style is _IS.FREEFORM_ONLY:
                    _should_clear_range = True
                elif _cfg_update.interaction_style in (_IS.HYBRID, _IS.TRUE_CYOA):
                    if _validated_range is not None:
                        pass  # persist style + explicit valid range
                    elif _requested_range is None:
                        # No range requested — check if the persisted range is
                        # valid for the target style before allowing the switch.
                        if _bss_row is None:
                            _bss_row = _get_bss(session, story_id)
                        _persisted = (
                            _bss_row.branch_count_range
                            if _bss_row is not None
                            else None
                        )
                        _target_allowed = _ALLOWED.get(_cfg_update.interaction_style)
                        if (
                            _persisted is None
                            or _target_allowed is None
                            or _persisted not in _target_allowed
                        ):
                            _apply_style = None  # incompatible persisted range
                        # else: persisted range is valid for target — allow style
                    else:
                        # Explicit range was requested but is invalid; suppress.
                        _apply_style = None

                # If a switch to HYBRID/TRUE_CYOA was requested but suppressed
                # (no compatible range), the style is NOT persisted.  Record an
                # explicit non-confirmation so the OOC prose cannot silently
                # imply the change happened.
                if _apply_style is None and _cfg_update.interaction_style in (
                    _IS.HYBRID,
                    _IS.TRUE_CYOA,
                ):
                    _allowed_for_note = _ALLOWED.get(_cfg_update.interaction_style)
                    _ranges_txt = (
                        ", ".join(sorted(r.value for r in _allowed_for_note))
                        if _allowed_for_note
                        else ""
                    )
                    _ooc_style_noop_note = (
                        f"[Interaction style not changed: switching to "
                        f"{_cfg_update.interaction_style.value} needs a compatible "
                        f"branch-count range. Set one of: {_ranges_txt} and try "
                        f"again.]"
                    )

                # An explicitly requested branch-count range that is invalid for
                # the applicable style is discarded (never persisted).  Surface a
                # dedicated correction ONLY when the style switch was not itself
                # suppressed for the same reason (that note already names the
                # range and lists compatible ranges — a second note would be a
                # contradictory duplicate) and the range is not being cleared by
                # a deliberate FREEFORM_ONLY switch (a "not changed" note would be
                # false there, since the switch clears it by design).
                if (
                    _range_invalid
                    and _ooc_style_noop_note is None
                    and not _should_clear_range
                    and _requested_range is not None
                ):
                    _range_allowed = (
                        _ALLOWED.get(_target_style)
                        if _target_style is not None
                        else None
                    )
                    _range_ranges_txt = (
                        ", ".join(sorted(r.value for r in _range_allowed))
                        if _range_allowed
                        else ""
                    )
                    _range_style_txt = (
                        _target_style.value
                        if _target_style is not None
                        else "the current interaction style"
                    )
                    if _range_ranges_txt:
                        _ooc_range_noop_note = (
                            f"[Branch-count range not changed: "
                            f"{_requested_range.value} is not valid for "
                            f"{_range_style_txt}. Set one of: {_range_ranges_txt} "
                            f"and try again.]"
                        )
                    else:
                        _ooc_range_noop_note = (
                            f"[Branch-count range not changed: "
                            f"{_requested_range.value} is not valid for "
                            f"{_range_style_txt}.]"
                        )

                # ADR-016b: an in-play story may not become True CYOA (style
                # switch or range change) unless its committed card set is
                # selectable under the effective range -- configuration does
                # not generate cards. Keep the playable configuration and say
                # so, as for the other suppressed changes above.
                if _bss_row is None:
                    _bss_row = _get_bss(session, story_id)
                if (
                    _bss_row is not None
                    and _bss_row.play_status is BranchingPlayStatus.IN_PLAY
                ):
                    from afterworlds.models.node import (  # noqa: PLC0415
                        BranchingNodeMetadata as _OocBNM,
                    )
                    from afterworlds.persistence.crud.node import (  # noqa: PLC0415
                        get_node as _ooc_gn,
                    )
                    from afterworlds.pipeline.branching.config import (  # noqa: PLC0415
                        true_cyoa_unplayable_reason as _tc_reason,
                    )

                    _eff_style = _apply_style or _bss_row.interaction_style
                    _eff_range = (
                        None
                        if _should_clear_range
                        else _validated_range or _bss_row.branch_count_range
                    )
                    _anchor = _ooc_gn(session, node_id)
                    _anchor_mm = _anchor.mode_metadata if _anchor else None
                    _committed = (
                        len(_anchor_mm.branch_options)
                        if isinstance(_anchor_mm, _OocBNM)
                        else 0
                    )
                    _why = _tc_reason(_eff_style, _eff_range, _committed)
                    if _why is not None and (
                        _apply_style is not None or _validated_range is not None
                    ):
                        _apply_style = None
                        _validated_range = None
                        _ooc_style_noop_note = (
                            "[Interaction style and branch-count range not"
                            f" changed: {_why}.]"
                        )
                        _ooc_range_noop_note = None

                _apply_cfg(
                    session,
                    story_id,
                    interaction_style=_apply_style,
                    branching_cadence=_cfg_update.branching_cadence,
                    branch_count_range=_validated_range,
                    length_preference=_cfg_update.length_preference,
                    clear_branch_count_range=_should_clear_range,
                )
            except BranchingOocExtractionUsageError as _usage_exc:
                # The provider call succeeded (tokens consumed) but a local
                # validation step rejected the response.  Preserve the usage-only
                # result for settlement/audit; the config update is skipped as
                # best-effort, exactly like the generic swallow below.
                _ooc_cfg_extractor_result = _usage_exc.usage_result
            except Exception:  # noqa: BLE001
                pass  # Best-effort; OOC prose already delivered

        # Phase F (Writing OOC config extraction): for WRITING turns, extract any
        # session config changes the Sojourner requested and persist them inside
        # this transaction.  Best-effort — failure skips persistence without
        # blocking OOC_HANDLED.
        _writing_ooc_cfg_result: object | None = None
        if (
            story_mode is StoryMode.WRITING
            and self._writing_ooc_config_extractor is not None
        ):
            try:
                from afterworlds.persistence.crud.session_state import (  # noqa: PLC0415
                    apply_writing_config_update as _apply_writing_cfg,
                )

                _w_extract_result = self._writing_ooc_config_extractor.extract(
                    ooc_ctx,
                    ScopedProviderAdapter(
                        binding.adapter,  # type: ignore[arg-type]
                        sojourner_id,
                        turn_id=writer_result.turn_id,
                    ),
                )
                _writing_ooc_cfg_result = _w_extract_result
                _w_cfg = _w_extract_result.config_update

                # Determine registry provenance if persona_id is changing.
                # On a registry miss the persona change is a no-op; other fields
                # in the same update still persist.  A corrective note is recorded
                # so the delivered prose cannot imply a persona switch that did
                # not happen.
                _registry_version: int | None = None
                _profile_version: int | None = None
                _prompt_fingerprint: str | None = None
                _persona_id_to_persist: str | None = None
                if _w_cfg.persona_id is not None:
                    if self._writing_visible_state_service is not None:
                        try:
                            from afterworlds.modes.personas.registry import (  # noqa: PLC0415
                                PersonaAvailability as _PA,
                            )
                            from afterworlds.modes.personas.registry import (
                                SupportedMode as _SM,
                            )

                            _reg = self._writing_visible_state_service.registry
                            _prof = _reg.get_profile(_w_cfg.persona_id, _SM.WRITING)
                            # Registry contract distinguishes resolvable (any
                            # availability) from selectable (ACTIVE only).
                            # Hidden/deprecated profiles may still resolve for
                            # existing persisted sessions but must not be newly
                            # selected via OOC config updates.  Gate ALL
                            # provenance fields on this check together so a
                            # non-ACTIVE profile's version/fingerprint never
                            # lands on the row while persona_id stays unchanged.
                            if _prof.availability is not _PA.ACTIVE:
                                # Never echo the raw requested persona_id here:
                                # WritingConfigUpdate.persona_id is an
                                # extractor/user-supplied free string, and this
                                # note is appended to delivered/persisted OOC
                                # output *after* the output safety audit has
                                # already run — an unsanitized echo would let
                                # arbitrary text bypass that audit.
                                _ooc_persona_noop_note = (
                                    "[Persona not changed: requested persona is"
                                    " not currently available for selection.]"
                                )
                            else:
                                _registry_version = _reg.registry_version
                                _profile_version = _prof.profile_version
                                _prompt_fingerprint = _prof.prompt_fingerprint
                                _persona_id_to_persist = _w_cfg.persona_id
                        except Exception:  # noqa: BLE001
                            _ooc_persona_noop_note = (
                                "[Persona not changed: requested persona is not"
                                " recognized as an available Writing persona.]"
                            )
                    else:
                        # No registry service wired — treat as no-op for safety.
                        _ooc_persona_noop_note = (
                            "[Persona not changed: requested persona could not"
                            " be verified (registry not available).]"
                        )

                # Convert version_pointers to plain dicts for CRUD persistence.
                _vp_dicts: list[dict[str, object]] | None = None
                if _w_cfg.version_pointers is not None:
                    _vp_dicts = [
                        vp.model_dump(mode="json") for vp in _w_cfg.version_pointers
                    ]

                # Form/custom-form invariant: form_other is meaningful only when
                # form is OTHER.  A requested form=OTHER without a valid
                # effective form_other would be silently skipped by the CRUD
                # guard (to avoid an unreadable row) while the OOC turn is still
                # returned as handled.  Surface that suppression here so the
                # prose cannot imply a form change that did not persist.  A
                # stale form_other on a row whose *current* form is not already
                # OTHER must never satisfy this requirement.
                _form_to_persist: WritingForm | None = _w_cfg.form
                _form_other_to_persist: str | None = _w_cfg.form_other
                if _w_cfg.form is WritingForm.OTHER:
                    _new_form_other = (
                        _w_cfg.form_other if (_w_cfg.form_other or "").strip() else None
                    )
                    _existing_form_other = (
                        writing_session_state.form_other
                        if (
                            writing_session_state is not None
                            and writing_session_state.form is WritingForm.OTHER
                            and writing_session_state.form_other
                        )
                        else None
                    )
                    if _new_form_other is None and _existing_form_other is None:
                        _form_to_persist = None
                        _form_other_to_persist = None
                        _ooc_form_noop_note = (
                            "[Form not changed:"
                            ' "other" requires a custom form description.]'
                        )

                # Invariant: a Writing session may enter or remain IN_PLAY only
                # when the resulting persisted state has a verified Writing
                # persona.  Compute the effective persona after this update:
                # use the newly-verified persona_id from this update if present,
                # otherwise fall back to the existing row's persona_id (verified
                # against the registry).  If neither yields a verified persona,
                # suppress the IN_PLAY transition and surface a corrective note.
                _play_status_to_persist = _w_cfg.play_status
                if _w_cfg.play_status is WritingPlayStatus.IN_PLAY:
                    _effective_persona_id: str | None = _persona_id_to_persist
                    if (
                        _effective_persona_id is None
                        and writing_session_state is not None
                        and writing_session_state.persona_id is not None
                        and self._writing_visible_state_service is not None
                    ):
                        try:
                            from afterworlds.modes.personas.registry import (  # noqa: PLC0415
                                SupportedMode as _SM_P,
                            )

                            _reg_p = self._writing_visible_state_service.registry
                            _reg_p.get_profile(
                                writing_session_state.persona_id, _SM_P.WRITING
                            )
                            _effective_persona_id = writing_session_state.persona_id
                        except Exception:  # noqa: BLE001
                            pass
                    if _effective_persona_id is None:
                        _play_status_to_persist = None
                        _ooc_play_noop_note = (
                            "[Play status not changed: IN_PLAY requires a"
                            " verified Writing persona to be configured first.]"
                        )
                    else:
                        # Setup-completion rule (owner decision, PR #116 remediation):
                        # IN_PLAY also requires an immediate writing goal.  Effective
                        # goal is the new value from this update if supplied,
                        # otherwise the existing session state's specific_goals,
                        # trimmed.  writing_interests describes broader project/taste
                        # and does not satisfy this immediate-work gate.
                        _effective_goal = (
                            _w_cfg.specific_goals
                            if _w_cfg.specific_goals is not None
                            else (
                                writing_session_state.specific_goals
                                if writing_session_state is not None
                                else ""
                            )
                        )
                        if not _effective_goal.strip():
                            _play_status_to_persist = None
                            _ooc_play_noop_note = (
                                "[Play status not changed: IN_PLAY requires an"
                                " immediate writing goal.]"
                            )

                # Confirmation/persistence parity (mirrors the form/form_other
                # and persona/play-status notes above): a blank/whitespace
                # specific_goals update would be silently kept-as-is by the
                # CRUD guard when the effective post-update play_status is (or
                # remains) IN_PLAY, to avoid an unreadable row.  Compute the
                # effective status the same way CRUD does — the requested
                # play_status if this update supplies one, else the existing
                # row's current value — and surface the suppression so the
                # prose cannot imply the goal was cleared when it was not.  A
                # blank goal paired with an explicit transition to SETUP is
                # unaffected (no note; CRUD allows it).
                _goals_to_persist = _w_cfg.specific_goals
                if (
                    _w_cfg.specific_goals is not None
                    and not _w_cfg.specific_goals.strip()
                ):
                    _effective_status_for_goal_note = (
                        _play_status_to_persist
                        if _play_status_to_persist is not None
                        else (
                            writing_session_state.play_status
                            if writing_session_state is not None
                            else None
                        )
                    )
                    if _effective_status_for_goal_note is WritingPlayStatus.IN_PLAY:
                        _goals_to_persist = None
                        _ooc_goal_noop_note = (
                            "[Immediate goal not changed: IN_PLAY requires a"
                            " nonblank immediate writing goal. Switch back to"
                            " setup before clearing it.]"
                        )

                _apply_writing_cfg(
                    session,
                    story_id,
                    persona_id=_persona_id_to_persist,
                    persona_registry_version=_registry_version,
                    persona_profile_version=_profile_version,
                    persona_prompt_fingerprint=_prompt_fingerprint,
                    critique_intensity=_w_cfg.critique_intensity,
                    form=_form_to_persist,
                    form_other=_form_other_to_persist,
                    tense=_w_cfg.tense,
                    pov=_w_cfg.pov,
                    style_density=_w_cfg.style_density,
                    dialogue_narration_ratio=_w_cfg.dialogue_narration_ratio,
                    genre_conventions=_w_cfg.genre_conventions,
                    specific_goals=_goals_to_persist,
                    acceptable_content=_w_cfg.acceptable_content,
                    beat_constraints=_w_cfg.beat_constraints,
                    beat_constraints_mode=_w_cfg.beat_constraints_mode,
                    version_pointers=_vp_dicts,
                    play_status=_play_status_to_persist,
                )
            except WritingOocExtractionUsageError as _w_usage_exc:
                _writing_ooc_cfg_result = _w_usage_exc.usage_result
            except Exception:  # noqa: BLE001
                pass  # Best-effort; OOC prose already delivered

        _ooc_delivered = writer_result.assistant_output
        # Compose all suppression notes into one correction block.  Notes are
        # independent: _ooc_persona_noop_note and _ooc_play_noop_note can both
        # fire when the extractor requests an unrecognised persona together with
        # play_status=IN_PLAY.  _ooc_style_noop_note and _ooc_range_noop_note
        # are mutually exclusive with each other but independent of the others.
        _ooc_config_noop_notes = [
            _note
            for _note in (
                _ooc_style_noop_note,
                _ooc_range_noop_note,
                _ooc_persona_noop_note,
                _ooc_play_noop_note,
                _ooc_form_noop_note,
                _ooc_goal_noop_note,
            )
            if _note is not None
        ]
        if _ooc_config_noop_notes:
            _ooc_delivered = (
                _ooc_delivered + "\n\n" + "\n\n".join(_ooc_config_noop_notes)
            )
            # Keep the persisted OOC Turn truthful.  The corrective no-op note is
            # appended to the delivered output because the requested style/range
            # change was suppressed; the raw writer prose alone could falsely
            # imply the change happened.  Persist the same corrected output to
            # the Turn row and mirror it onto the in-memory writer_result so
            # delivered output, returned writer_result, and future recent-turn
            # context all agree.  Done inside this transaction; a write failure
            # rolls the whole OOC turn back rather than persisting a false
            # confirmation.
            if writer_result.turn_id is not None:
                from afterworlds.persistence.crud.node import (
                    update_turn_assistant_output,
                )

                update_turn_assistant_output(
                    session, writer_result.turn_id, _ooc_delivered
                )
            writer_result = writer_result.model_copy(
                update={"assistant_output": _ooc_delivered}
            )

        return self._build_result(
            PipelineDisposition.OOC_HANDLED,
            intent_result,
            latency,
            turn_start,
            input_safety_result=input_safety,
            writer_result=writer_result,
            output_safety_result=output_safety,
            delivered_output=_ooc_delivered,
            turn_id=writer_result.turn_id,
            branching_ooc_config_result=_ooc_cfg_extractor_result,
            writing_ooc_config_result=_writing_ooc_cfg_result,
        )

    # ------------------------------------------------------------------
    # Parallel sync — Extractor on orchestrator thread, Contradiction on worker.
    # ------------------------------------------------------------------

    def _run_parallel_sync(
        self,
        ctx: AssembledContext,
        writer_result: WriterResult,
        story_id: UUID,
        session: Session,
        provider: ProviderAdapter,
        *,
        skip_story_bible_routing: bool = False,
        spatial: bool = False,
    ) -> tuple[ExtractorResult, ContradictionResult, int, int]:
        """Run Extractor synchronously and Contradiction on a worker thread.

        Asymmetric by design: Contradiction has no DB I/O so worker-thread
        execution is safe; Extractor writes via the orchestrator-owned
        session under a SAVEPOINT, so it MUST run on the orchestrator
        thread to avoid sharing the session across threads (Issue 12c
        invariant).

        Returns Extractor and Contradiction results plus their individual
        latencies in milliseconds.  Raises:
          - ``ProviderRefusalError`` if Extractor refuses (the failing pass
            result must stay absent on the resulting REFUSED_BY_PROVIDER).
          - ``_ContradictionRefusalWithExtractor`` if Contradiction refuses
            AFTER Extractor completed successfully, so the caller can
            preserve the upstream ``extractor_result`` on the resulting
            REFUSED_BY_PROVIDER per the refusal contract.
          - ``_ParallelSyncError`` for any other operational failure: an
            extractor pass error, a contradiction pass error, a worker
            timeout, or a contradiction worker submission failure (e.g.
            an injected executor that has already been shut down).
          - In every case the caller is responsible for rolling back the
            outer transaction.

        Executor lifecycle (Codex P1 round 8):
          - The orchestrator-owned executor (``self._owned_executor``) is
            a single bounded ``ThreadPoolExecutor`` created in
            ``__init__`` with ``max_workers=parallel_pass_max_workers``.
            It is reused across every turn and lives until ``close()``.
            Per-turn ``submit()`` queues a fresh future; on timeout the
            orchestrator calls ``future.cancel()`` (which cancels
            queued-not-started work but cannot interrupt a running
            provider call).  Total live contradiction workers are
            therefore bounded by ``max_workers`` — repeated timeouts
            against a slow provider cannot accumulate workers without
            bound (the prior per-turn local executor + ``shutdown(wait=
            False, cancel_futures=True)`` design bounded request wall
            time correctly but did not cap worker accumulation).
          - When ``self._provided_executor`` was injected the caller
            owns the executor's lifecycle; the orchestrator never calls
            ``shutdown`` on it.
        """
        executor: ThreadPoolExecutor = (
            self._provided_executor
            if self._provided_executor is not None
            else self._owned_executor  # type: ignore[assignment]
        )
        # ``executor.submit`` itself can raise — most commonly
        # ``RuntimeError("cannot schedule new futures after shutdown")``
        # when an injected executor was already shut down by the caller,
        # or when ``close()`` was called on this orchestrator and a turn
        # is still in flight.  That must NOT escape the orchestrator: the
        # terminal-state contract requires a typed PIPELINE_ERROR, so we
        # wrap any submission failure into ``_ParallelSyncError`` which
        # the caller already maps to PIPELINE_ERROR + outer-txn rollback.
        contradiction_future: Future[tuple[ContradictionResult, int]]
        try:
            contradiction_future = executor.submit(
                _timed_for_thread,
                lambda: self._contradiction_service.check(
                    ctx, writer_result.assistant_output, provider=provider
                ),
            )
        except Exception as exc:  # noqa: BLE001
            raise _ParallelSyncError(
                f"contradiction worker submission failed: {exc}"
            ) from exc

        # Extractor on this thread, under SAVEPOINT inside the outer txn.
        _skip_routing = skip_story_bible_routing
        try:
            extractor_result, ext_ms = _timed(
                lambda: self._extractor_service.extract(
                    ctx,
                    writer_result.assistant_output,
                    story_id,
                    writer_result.turn_id,
                    provider=provider,
                    session=session,
                    skip_story_bible_routing=_skip_routing,
                    # Issue #211 M3: asked only with the scene map on, so
                    # every other Extractor call is unchanged.
                    **({"spatial": True} if spatial else {}),
                )
            )
        except ProviderRefusalError:
            # Best-effort cancel of the contradiction future: succeeds only
            # if the future has not started yet (the bounded executor may
            # have already promoted it onto a worker thread).  Running
            # work continues until natural completion — it cannot be
            # interrupted — but holds at most one of the executor's
            # ``max_workers`` slots and performs no DB I/O.
            #
            # Extractor refusal must NOT propagate any partial Extractor
            # state: the refusal contract's "failing pass result absent"
            # invariant applies here, so we re-raise the plain
            # ``ProviderRefusalError`` rather than the
            # ``_ContradictionRefusalWithExtractor`` wrapper used for
            # the contradiction-refusal-after-extractor-success case.
            contradiction_future.cancel()
            raise
        except ExtractorPassError as exc:
            contradiction_future.cancel()
            raise _ParallelSyncError(f"extractor: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 — see boundary docstring
            # Unexpected non-typed exception from Extractor (e.g. a
            # transport error, a serialization bug, a SQLAlchemy write
            # surface).  Convert to ``_ParallelSyncError`` so the
            # narrative caller already maps it to PIPELINE_ERROR with
            # the cause text and rolls back the outer transaction.
            # ``BaseException`` is NOT caught.
            contradiction_future.cancel()
            raise _ParallelSyncError(f"extractor unexpected error: {exc}") from exc

        try:
            contradiction_result, contr_ms = contradiction_future.result(
                timeout=self._timeout
            )
        except FutureTimeout as exc:
            # Cancel the future so a queued-but-not-started worker is
            # released back to the executor pool (already-running work
            # cannot be interrupted and will run to natural completion).
            # The orchestrator returns PIPELINE_ERROR promptly here; the
            # bounded executor caps total live workers at ``max_workers``
            # so repeated timeouts against a slow provider cannot
            # accumulate workers without bound.
            contradiction_future.cancel()
            raise _ParallelSyncError(
                f"contradiction worker exceeded {self._timeout:.1f}s timeout"
            ) from exc
        except ProviderRefusalError as exc:
            # Contradiction refused AFTER Extractor completed
            # successfully.  The refusal contract says upstream pass
            # results are preserved on REFUSED_BY_PROVIDER; only the
            # failing pass result is absent.  Carry the completed
            # ``extractor_result`` through the refusal path via a
            # private wrapper so the narrative caller can populate it
            # on the resulting OrchestrationResult.
            raise _ContradictionRefusalWithExtractor(
                exc.refusal, extractor_result
            ) from exc
        except ContradictionPassError as exc:
            raise _ParallelSyncError(f"contradiction: {exc}") from exc
        except CancelledError as exc:
            # ``concurrent.futures.CancelledError`` subclasses
            # ``BaseException`` (Python 3.8+) so it would slip past
            # ``except Exception`` below.  Handle it explicitly so a
            # cancelled contradiction future still maps to a typed
            # PIPELINE_ERROR rather than escaping raw.
            contradiction_future.cancel()
            raise _ParallelSyncError(f"contradiction worker cancelled: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 — see boundary docstring
            # Catch-all for anything else the contradiction worker may
            # surface through the future: a generic ``RuntimeError`` from
            # the injected model caller, a transport error, an unexpected
            # ``ValueError`` from downstream serialization, etc.  Mapped
            # to PIPELINE_ERROR per the orchestrator's exhaustive
            # terminal-state contract; specific typed branches above
            # remain authoritative for their categories.  ``BaseException``
            # is NOT caught so ``KeyboardInterrupt`` / ``SystemExit``
            # propagate and the host process can shut down cleanly.
            contradiction_future.cancel()
            raise _ParallelSyncError(f"contradiction worker failed: {exc}") from exc

        return extractor_result, contradiction_result, ext_ms, contr_ms

    # ------------------------------------------------------------------
    # RPG audit persistence
    # ------------------------------------------------------------------

    def _write_rpg_audit(
        self,
        session: Session,
        adj_result: AdjudicationPassResult,
        turn_id: UUID,
        story_id: UUID,
        session_id: UUID,
        character_id: UUID,
    ) -> None:
        """Write one ``RpgRollAuditORM`` row per resolved record inside the
        outer transaction (Fork B→B1), for a turn resolved without a sequence.
        Rolled back atomically with the Turn on any block. A sequence's final
        audit is derived from its event ledger instead (CRD Issue 15b)."""
        from datetime import UTC, datetime

        from afterworlds.persistence.orm.rpg import RpgRollAuditORM

        now_str = datetime.now(tz=UTC).isoformat()
        if any(r.contest_resolution is not None for r in adj_result.proposals):
            # Group 17: a contest is audited per participant from its events
            # (``record_completed``), never as one record row.
            from afterworlds.pipeline.rpg.models import ActionSequenceIntegrityError

            raise ActionSequenceIntegrityError(
                "a contest reached the record audit path: its participants are "
                "audited from the event ledger"
            )
        for record in adj_result.proposals:
            session.add(
                RpgRollAuditORM(
                    turn_id=str(turn_id),
                    story_id=str(story_id),
                    session_id=str(session_id),
                    character_id=str(character_id),
                    check_label=record.check_label,
                    visibility=record.visibility.value,
                    expression=record.expression,
                    raw_rolls_json=json.dumps(list(record.raw_rolls)),
                    modifiers_json=record.modifiers_json,
                    total=record.total,
                    dc=record.dc,
                    outcome=record.outcome,
                    source=record.source,
                    gm_cheating_at_roll=record.gm_cheating_at_roll,
                    sheet_effects_json=json.dumps(
                        [e.model_dump(mode="json") for e in record.sheet_effects]
                    ),
                    created_at=now_str,
                )
            )

    def _resolve_rpg_turn(
        self, story_id: UUID
    ) -> tuple[RpgSessionState, TurnCharacter | None]:
        """The RPG session state, and the bound character when in play.

        CRD Issue 15c wires adjudication in production, so a setup turn must
        not require recorded character state that setup has not created yet:
        the session-only resolver decides play status first, and the
        binding-enforcing sheet resolver runs only for an in-play story. With
        no session-only resolver wired, the sheet resolver decides both.
        """
        assert self._rpg_session_sheet_resolver is not None  # noqa: S101
        if self._rpg_session_resolver is not None:
            state = self._rpg_session_resolver(story_id)
            if state is None:
                raise ValueError(f"no RpgSessionState for story {story_id}")
            if state.play_status is not RpgPlayStatus.IN_PLAY:
                return state, None
        return self._rpg_session_sheet_resolver(story_id)

    # ------------------------------------------------------------------
    # RPG sheet-effect application (Fork B→B1)
    # ------------------------------------------------------------------

    def _apply_rpg_sheet_effects(
        self,
        session: Session,
        effects: tuple[SheetEffect, ...],
        character: TurnCharacter,
    ) -> TurnCharacter:
        """Apply sheet effects to the typed character state inside the outer
        transaction, by compare-and-swap (CRD Issue 2b).

        The write commits only if the character's revision and exact binding
        are still the ones this turn read. No current-HP floor is applied
        (ADR-0003). Unknown or ambiguous targets fail closed (raise); callers
        map that to a pipeline error so the outer transaction rolls back Turn,
        audit rows and mutations atomically.
        """
        from dataclasses import replace
        from datetime import UTC, datetime

        from afterworlds.services.dnd5e_state import service, store
        from afterworlds.services.dnd5e_state.effects import apply_effects

        stored = character.stored
        new_state = apply_effects(stored.state, effects)
        service.check_references(session, stored.story_id, new_state)
        store.save_state(
            session,
            "character",
            stored.sheet_id,
            new_state,
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now=datetime.now(tz=UTC).isoformat(),
        )
        refreshed = store.get_character(session, stored.sheet_id)
        if refreshed is None:
            raise ValueError(f"character {stored.sheet_id} vanished during the turn")
        return replace(character, stored=refreshed)

    def _bind_tokens(
        self,
        session: Session,
        story_id: UUID,
        adj_result: AdjudicationPassResult | None,
        persisted: OrchestrationResult,
        turn_id: UUID,
        node_id: UUID | None,
    ) -> str | None:
        """Bind each story-placed map token a delivered encounter entry names
        to its combatant (CRD Issue 15d), or say why it could not be. Staged
        last, on the map as the Turn's own moves leave it; a binding the map
        can't take fails the Turn, so the instance created for it rolls back
        with everything else."""
        if (
            adj_result is None
            or persisted.disposition is not PipelineDisposition.DELIVERED
        ):
            return None
        from datetime import UTC, datetime

        try:
            encounters.bind(
                session,
                story_id,
                adj_result.proposals,
                now=datetime.now(tz=UTC),
                turn_id=turn_id,
                node_id=node_id,
            )
        except Exception as exc:  # noqa: BLE001
            return f"map token binding failed: {exc}"
        return None

    @staticmethod
    def _commit_turn_edges(
        session: Session,
        adj_result: AdjudicationPassResult,
        turn_id: UUID,
        character_id: UUID,
        *,
        moved: EncounterMove | None = None,
    ) -> None:
        """Replay the records' actor-turn edges, uses, encounter events
        (issue #211 M2), Reactions taken (M2b) and Readies held (M2c) onto
        the coordination the turn read and commit them with the Turn (CRD
        Issue 15c, contract G1). *character_id* is the acting character's
        subject, who holds a Ready it readies. A concurrent change raises, so
        the outer transaction rolls back."""
        from datetime import UTC, datetime

        from afterworlds.models.dnd5e_state import SubjectReference
        from afterworlds.pipeline.rpg import reactions, shared_space
        from afterworlds.pipeline.rpg.service import readied_action
        from afterworlds.services.dnd5e_state import coordination

        read = adj_result.coordination
        if read is None:
            return  # a move's spend, if any, commits on its own (_commit_move)
        document = read.document
        edges: list[AppliedEdge] = []
        begun = False
        if moved is not None:
            # The move resolved before adjudication, so it comes first.
            document, moved_events = _moved_on(document, moved)
            edges.extend(moved_events)
        for record in adj_result.proposals:
            for use in record.turn_uses:
                document, used = coordination.use_event(
                    document,
                    SubjectReference(kind=use.by.kind, subject_id=use.by.subject_id),
                    use.key,
                )
                edges.append(used)
            if record.creature_move is not None:
                # Issue #211 M2b3c1: a GameMaster creature's move counts
                # against its turn in the encounter (15b-48).
                mover = record.creature_move.mover
                document, step = coordination.record_move(
                    document,
                    SubjectReference(kind=mover.kind, subject_id=mover.subject_id),
                    record.creature_move.turn_movement_ft,
                    record.creature_move.travelled,
                )
                edges.append(step)
            if record.route_spent is not None:
                # Issue #211 M2c3: an attack ends the route its attacker
                # travelled; a later charge reads only what comes after.
                by = record.route_spent
                document, step = coordination.attacked(
                    document, SubjectReference(kind=by.kind, subject_id=by.subject_id)
                )
                edges.append(step)
            if record.sunlight and document.encounter is not None:
                # CRD Issue 15d: a later roll's own sunlight determination
                # replaces the encounter's finding for the next roll to reuse.
                document, event = coordination.reassess(
                    document, encounters.findings(record.sunlight)
                )
                edges.append(event)
            if record.bystander_sizes:
                # #231 M2 (15b-56): the sizes the GameMaster determined for a
                # turn's end, remembered for their tokens on that map.
                document, remembered = coordination.remember_sizes(
                    document, shared_space.findings(record)
                )
                if remembered is not None:
                    edges.append(remembered)
            if record.encounter_event is not None:
                document, event = encounters.apply(document, record.encounter_event)
                edges.append(event)
            # CRD Issue 15d: a severed Troll Limb acts right after its troll.
            document, placed = troll_limbs.place(document, record)
            edges.extend(placed)
            if record.reaction is not None and record.reaction.taken:
                # Issue #211 M2b: an Opportunity Attack spends its reactor's
                # Reaction until the start of its next turn.
                reactor = record.reaction.reactor
                document, spent = coordination.react(
                    document,
                    SubjectReference(kind=reactor.kind, subject_id=reactor.subject_id),
                    # #231 M1: a typed per-turn Reaction renews, keeps a Ready.
                    every_turn=reactor in record.reactions_every_turn,
                    fires_ready=reactions.fires_ready(record.reaction.trigger_id),
                )
                edges.extend(spent)
            for by in record.reactions_taken:
                # #231 M1: a post-roll Reaction (Burst of Ingenuity) spends its
                # holder's Reaction where the fight tracks it: in the order.
                holder = SubjectReference(kind=by.kind, subject_id=by.subject_id)
                encounter = document.encounter
                if encounter is not None and holder in {
                    e.subject for e in encounter.order
                }:
                    document, spent = coordination.react(
                        document,
                        holder,
                        every_turn=by in record.reactions_every_turn,
                    )
                    edges.extend(spent)
            if record.readied is not None:
                # Issue #211 M2c: held until it fires or the reactor's next
                # turn starts (15b-43).
                action = readied_action(record.readied, character_id)
                document, held = coordination.ready(
                    document,
                    action,
                    # #231 M1: a typed per-turn holder readies past a spent one.
                    every_turn=any(
                        (t.kind, t.subject_id)
                        == (action.reactor.kind, action.reactor.subject_id)
                        for t in record.reactions_every_turn
                    ),
                )
                edges.append(held)
            if record.turn_edge is None:
                continue
            ref = record.turn_edge.subject
            document, edge = coordination.apply_edge(
                document,
                record.turn_edge.kind,
                SubjectReference(kind=ref.kind, subject_id=ref.subject_id),
                begun_this_turn=begun,
            )
            begun = begun or edge.kind == "begin"
            edges.append(edge)
        coordination.commit(
            session,
            read,
            document,
            tuple(edges),
            turn_id=turn_id,
            now=datetime.now(tz=UTC).isoformat(),
        )

    def _record_narration(
        self,
        session: Session,
        story_id: UUID,
        persisted: OrchestrationResult,
        *,
        turn_id: UUID,
        node_id: UUID | None,
        paused: bool,
        error: Callable[[str], OrchestrationResult],
        branching: bool = False,
        branching_scene: BranchingScene | None = None,
    ) -> OrchestrationResult:
        """Record what a delivered Turn's narration established about places
        (issue #211 M3), in the Turn's transaction, after its moves. While
        play waits on a roll or reaction this Turn announced, the party
        stays where it is: a report that would take it to another place is
        dropped (Owner, 2026-12-05). A report the map can't take is dropped;
        only a store failure fails the Turn.

        In a *branching* story everything is read and staged on the Turn's
        branch, and then the drawn move goes as far as the prose let it, and
        a sketched room the Sojourner stands in is laid out (ADR-015
        Decision 14). Outside Branching a ``stop`` report is dropped."""
        extracted = persisted.extractor_result
        if self._narration is None:
            return persisted
        reports = extracted.proposal_set.spatial if extracted is not None else []
        planned = (
            persisted.planner_result.plan.heights
            if persisted.planner_result is not None
            else []
        )
        if not branching and not reports and not planned:
            return persisted
        try:
            path = branch_path(session, story_id, node_id) if branching else None
            recorded = self._narration.record(
                session,
                story_id,
                reports,
                turn_id=turn_id,
                node_id=node_id,
                hold_place=paused,
                path=path,
                branching=branching,
                planned=planned,
                moving=branching_scene is not None and branching_scene.move is not None,
            )
            notes = list(recorded.refused)
            if branching and self._branching_scene is not None:
                notes.extend(
                    self._branching_scene.after_narration(
                        session,
                        story_id,
                        path=path,
                        node_id=node_id,
                        turn_id=turn_id,
                        move=(
                            branching_scene.move
                            if branching_scene is not None
                            else None
                        ),
                        stops=recorded.stops,
                        rises=recorded.rises,
                        again=recorded.again,
                    )
                )
            elif recorded.stops:
                notes.append("a stop is only for a Branching story's drawn move")
        except Exception as exc:  # noqa: BLE001
            return error(f"spatial record update failed: {exc}")
        if notes:
            logger.info(
                "spatial narration notes for story %s: %s",
                story_id,
                "; ".join(notes),
            )
        return persisted

    def _coordination_now(self, story_id: UUID) -> StoredCoordination:
        """The story's turn coordination as stored, read in its own session
        (a fall's Slow Fall Reaction, CRD Issue 15d)."""
        from afterworlds.services.dnd5e_state import coordination

        with self._session_factory() as session:
            return coordination.read(session, story_id)

    @staticmethod
    def _commit_move(
        session: Session, story_id: UUID, moved: EncounterMove, turn_id: UUID
    ) -> None:
        """Record an encounter move's spend when no adjudication read the
        coordination this Turn (15b-48): compare-and-swap like any edge."""
        from datetime import UTC, datetime

        from afterworlds.services.dnd5e_state import coordination

        read = coordination.read(session, story_id)
        document, events = _moved_on(read.document, moved)
        if not events:
            return
        coordination.commit(
            session,
            read,
            document,
            events,
            turn_id=turn_id,
            now=datetime.now(tz=UTC).isoformat(),
        )

    @staticmethod
    def _apply_item_effects(
        session: Session,
        effects: tuple[SheetEffect, ...],
        actor: TurnCharacter,
        subjects: tuple[object, ...],
    ) -> None:
        """Expend held items (ammunition) the turn's records spent (CRD Issue
        15c), each by compare-and-swap against the revision the turn read it
        at; the last one removes the holding. Raises on an item the turn did
        not read or a moved revision, so the outer transaction rolls back."""
        from datetime import UTC, datetime

        from afterworlds.ingestion.mechanical.representation import ToolVariant
        from afterworlds.services.dnd5e_state.holdings import (
            Holder,
            HolderKind,
            create_item,
            spend_item,
            update_item_use,
        )
        from afterworlds.services.dnd5e_state.turn import TurnCharacter

        read = {
            str(i.item_id): i
            for holder in (actor, *subjects)
            for i in getattr(holder, "items", ())
        }
        spend: dict[str, int] = {}
        # #231 M2 D4: a kit's use, the charges left (absolute; the last
        # wins); #231 M2 gear: armor or a Shield donned or doffed
        # (:mod:`.don_doff`). Merged per item into one CAS at the revision read.
        uses: dict[str, dict[str, object]] = {}
        for effect in effects:
            value = json.loads(effect.value_json)
            if "create" in value:
                # #231 M2 gear (:mod:`.item_grant`): a new item, with the id
                # the Turn gave it; the recipient's sheet write (its grant
                # record, by CAS) commits with it or not at all.
                made = value["create"]
                holder = next(
                    (
                        h
                        for h in (actor, *subjects)
                        if isinstance(h, TurnCharacter)
                        and str(h.subject_id) == str(effect.subject_id)
                    ),
                    None,
                )
                if holder is None or holder.index is None:
                    raise ValueError(f"{effect.subject_id} was not read by this turn")
                create_item(
                    session,
                    holder.index,
                    Holder(HolderKind.CHARACTER, holder.subject_id),
                    made["record_key"],
                    component_key=made.get("component_key"),
                    quantity=int(made["quantity"]),
                    tool_variant=(
                        ToolVariant(made["tool_variant"])
                        if made.get("tool_variant")
                        else None
                    ),
                    item_id=UUID(value["item_id"]),
                    now=datetime.now(tz=UTC).isoformat(),
                )
                continue
            if "charges" in value or "equipped" in value:
                uses.setdefault(value["item_id"], {}).update(value)
                continue
            spend[value["item_id"]] = spend.get(value["item_id"], 0) + int(
                value["spend"]
            )
        if set(spend) & set(uses):
            raise ValueError("an item is both spent and used in one Turn")
        for item_id, value in uses.items():
            used = read.get(item_id)
            if used is None:
                raise ValueError(f"item {item_id} was not read by this turn")
            update_item_use(
                session,
                used.item_id,
                expected_revision=used.revision,
                equipped=bool(value.get("equipped", used.equipped)),
                attuned=used.attuned_subject_id is not None,
                charges_remaining=(
                    int(str(value["charges"]))
                    if "charges" in value
                    else used.charges_remaining
                ),
                applied_poison_record_key=used.applied_poison_record_key,
                now=datetime.now(tz=UTC).isoformat(),
            )
        for item_id, count in spend.items():
            item = read.get(item_id)
            if item is None:
                raise ValueError(f"item {item_id} was not read by this turn")
            spend_item(
                session, item.item_id, expected_revision=item.revision, count=count
            )

    def _apply_subject_effects(
        self,
        session: Session,
        effects: tuple[SheetEffect, ...],
        actor: TurnCharacter,
        subjects: tuple[object, ...],
    ) -> None:
        """Apply subject-addressed effects (CRD Issue 15c), each subject by
        compare-and-swap against the revision and exact binding the turn read
        it at. An effect for a subject the turn did not read fails closed, so
        the outer transaction rolls back Turn, audit rows and every mutation.
        """
        from datetime import UTC, datetime

        from afterworlds.services.dnd5e_state import service, store
        from afterworlds.services.dnd5e_state.effects import apply_effects
        from afterworlds.services.dnd5e_state.turn import TurnCreature

        read: dict[tuple[str, str], object] = {
            ("character", str(actor.sheet_id)): actor
        }
        for subject in subjects:
            kind = "creature" if isinstance(subject, TurnCreature) else "character"
            read[(kind, str(subject.subject_id))] = subject  # type: ignore[attr-defined]
        grouped: dict[tuple[str, str], list[SheetEffect]] = {}
        for effect in effects:
            key = (str(effect.subject_kind), str(effect.subject_id))
            if key not in read:
                raise ValueError(f"an effect names {key}, which this turn did not read")
            grouped.setdefault(key, []).append(effect)
        now = datetime.now(tz=UTC).isoformat()
        for (kind, _), group in grouped.items():
            subject = read[(kind, _)]
            stored = subject.stored  # type: ignore[attr-defined]
            new_state = apply_effects(stored.state, tuple(group))
            service.check_references(session, stored.story_id, new_state)
            store.save_state(
                session,
                kind,
                stored.subject_id,
                new_state,
                expected_revision=stored.revision,
                expected_binding=stored.binding,
                now=now,
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_context(
        self,
        story_id: UUID,
        user_input: str,
        intent_result: IntentClassificationResult,
        *,
        mode: StoryMode | None = None,
        rule_slice_request: RuleSliceRequest | None = None,
        retrieval_query_request: RetrievalQueryRequest | None = None,
    ) -> tuple[AssembledContext, StoryMode, int]:
        resolved_mode: StoryMode = (
            mode if mode is not None else self._mode_resolver(story_id)
        )
        ctx, ms = _timed(
            lambda: self._context_builder.assemble(
                story_id=story_id,
                mode=resolved_mode,
                current_input=user_input,
                classified_intent=intent_result,
                rule_slice_request=rule_slice_request,
                retrieval_query_request=retrieval_query_request,
            )
        )
        return ctx, resolved_mode, ms

    def _build_result(
        self,
        disposition: PipelineDisposition,
        intent_result: IntentClassificationResult,
        latency: dict[str, int],
        turn_start: float,
        *,
        delivered_output: str | None = None,
        turn_id: UUID | None = None,
        input_safety_result: SafetyResult | None = None,
        planner_result: PlannerResult | None = None,
        writer_result: WriterResult | None = None,
        output_safety_result: SafetyResult | None = None,
        extractor_result: ExtractorResult | None = None,
        contradiction_result: ContradictionResult | None = None,
        rpg_adjudication_result: AdjudicationPassResult | None = None,
        rpg_visible_state: RpgVisibleState | None = None,
        provider_refusal: ProviderRefusal | None = None,
        pipeline_error_summary: str | None = None,
        pending_roll_redirect_message: str | None = None,
        interaction_rejection_reason: InteractionRejectionReason | None = None,
        interaction_rejection_message: str | None = None,
        branching_pass_result: _BranchingPassResult | None = None,
        branching_visible_state: object | None = None,
        branching_ooc_config_result: object | None = None,
        writing_visible_state: object | None = None,
        writing_ooc_config_result: object | None = None,
        intent_classifier_usage: IntentClassifierUsage | None = None,
        planner_skipped: bool = False,
        action_sequence_error: str | None = None,
        rolling_summary_result: RollingSummaryPassResult | None = None,
    ) -> OrchestrationResult:
        total_ms = max(0, int((time.perf_counter() - turn_start) * 1000))
        cache_warmed = _any_cache_read(
            input_safety_result,
            planner_result,
            writer_result,
            output_safety_result,
            extractor_result,
            contradiction_result,
            rpg_adjudication_result,
            # Branching provider results are stable-prefix-backed calls
            # equivalent to planner/writer/extractor for cache observability.
            branching_pass_result,
            branching_ooc_config_result,
            writing_ooc_config_result,
            rolling_summary_result,
        )
        return OrchestrationResult(
            disposition=disposition,
            delivered_output=delivered_output,
            turn_id=turn_id,
            intent_classification=intent_result,
            input_safety_result=input_safety_result,
            planner_result=planner_result,
            writer_result=writer_result,
            output_safety_result=output_safety_result,
            extractor_result=extractor_result,
            contradiction_result=contradiction_result,
            rpg_adjudication_result=rpg_adjudication_result,
            rpg_visible_state=rpg_visible_state,
            provider_refusal=provider_refusal,
            pipeline_error_summary=pipeline_error_summary,
            pending_roll_redirect_message=pending_roll_redirect_message,
            interaction_rejection_reason=interaction_rejection_reason,
            interaction_rejection_message=interaction_rejection_message,
            branching_pass_result=branching_pass_result,
            branching_visible_state=branching_visible_state,
            branching_ooc_config_result=branching_ooc_config_result,
            writing_visible_state=writing_visible_state,
            writing_ooc_config_result=writing_ooc_config_result,
            intent_classifier_usage=intent_classifier_usage,
            planner_skipped=planner_skipped,
            action_sequence_error=action_sequence_error,
            rolling_summary_result=rolling_summary_result,
            total_latency_ms=total_ms,
            pass_latency_breakdown=dict(latency),
            stable_prefix_cache_warmed=cache_warmed,
        )

    def _fall_shared(self, story_id: UUID) -> Callable[[Any, Any], None] | None:
        """The pre-die Bound check of a fall (#231 M1), on the adjudication
        service's story reader; none without the service."""
        check = getattr(self._rpg_adjudication_service, "fall_shared", None)
        if check is None:
            return None
        return lambda route, tokens: check(story_id, route, tokens)

    def _pipeline_error(
        self,
        intent_result: IntentClassificationResult,
        latency: dict[str, int],
        turn_start: float,
        summary: str,
        *,
        input_safety_result: SafetyResult | None = None,
        planner_result: PlannerResult | None = None,
        writer_result: WriterResult | None = None,
        output_safety_result: SafetyResult | None = None,
        rpg_adjudication_result: AdjudicationPassResult | None = None,
        branching_pass_result: _BranchingPassResult | None = None,
        intent_classifier_usage: IntentClassifierUsage | None = None,
        planner_skipped: bool = False,
        action_sequence_error: str | None = None,
        rolling_summary_result: RollingSummaryPassResult | None = None,
        extractor_result: ExtractorResult | None = None,
        contradiction_result: ContradictionResult | None = None,
    ) -> OrchestrationResult:
        return self._build_result(
            PipelineDisposition.PIPELINE_ERROR,
            intent_result,
            latency,
            turn_start,
            input_safety_result=input_safety_result,
            planner_result=planner_result,
            writer_result=writer_result,
            output_safety_result=output_safety_result,
            extractor_result=extractor_result,
            contradiction_result=contradiction_result,
            pipeline_error_summary=summary,
            rpg_adjudication_result=rpg_adjudication_result,
            branching_pass_result=branching_pass_result,
            intent_classifier_usage=intent_classifier_usage,
            planner_skipped=planner_skipped,
            action_sequence_error=action_sequence_error,
            rolling_summary_result=rolling_summary_result,
        )

    def _run_with_transaction(
        self,
        inner: Callable[[Session], OrchestrationResult],
        intent_result: IntentClassificationResult,
        latency: dict[str, int],
        turn_start: float,
        *,
        success_disposition: PipelineDisposition,
        pre_transaction_fn: Callable[[], None] = _noop_fn,
        post_transaction_fn: Callable[[], None] = _noop_fn,
    ) -> OrchestrationResult:
        """Run ``inner`` under a fresh session + outer transaction.

        Centralizes every session-lifecycle operation so the narrative and
        OOC wrappers cannot drift and so the orchestrator's exhaustive
        typed-terminal-state contract holds across the entire lifecycle.
        Each lifecycle hook is mapped explicitly:

        - ``self._session_factory()`` raises → PIPELINE_ERROR with the
          underlying cause text preserved.  No session was created, so no
          cleanup is attempted.
        - ``session.begin()`` raises → PIPELINE_ERROR with the underlying
          cause text preserved.  A session exists but no transaction was
          opened, so cleanup only calls ``close()`` (never ``rollback()``).
        - ``inner(session)`` returns a typed result → ``_finalize_transaction``
          decides commit vs rollback per the success disposition; commit
          failure is mapped to PIPELINE_ERROR there.
        - ``inner(session)`` raises ``BaseException`` → best-effort
          rollback then reraise.  This preserves the historical contract
          for genuinely unexpected escapes (including ``KeyboardInterrupt``
          and ``SystemExit``) while keeping the typed-result path for
          everything the inner explicitly catches.
        - ``session.close()`` raises during cleanup → suppressed.  Close
          is a cleanup operation; the typed ``OrchestrationResult`` is the
          boundary contract and must not be silently replaced by a raw
          cleanup exception.  Same rationale applies to the rollback in
          the BaseException branch and inside ``_finalize_transaction``.
        """
        try:
            session = self._session_factory()
        except Exception as exc:  # noqa: BLE001
            return self._pipeline_error(
                intent_result,
                latency,
                turn_start,
                f"session factory failed: {exc}",
            )
        try:
            pre_transaction_fn()
            try:
                session.begin()
            except Exception as exc:  # noqa: BLE001
                # No transaction was opened; only ``close()`` runs in the
                # outer finally.  rollback() must NOT be attempted because
                # ``session.in_transaction()`` would be False and calling
                # rollback() on a non-transactional session can itself fail.
                return self._pipeline_error(
                    intent_result,
                    latency,
                    turn_start,
                    f"session begin failed: {exc}",
                )
            try:
                inner_result = inner(session)
            except BaseException:
                if session.in_transaction():
                    with suppress(Exception):
                        session.rollback()
                raise
            return self._finalize_transaction(
                session,
                inner_result,
                intent_result,
                latency,
                turn_start,
                success_disposition=success_disposition,
            )
        finally:
            with suppress(Exception):
                session.close()
            with suppress(Exception):
                post_transaction_fn()

    def _finalize_transaction(
        self,
        session: Session,
        inner_result: OrchestrationResult,
        intent_result: IntentClassificationResult,
        latency: dict[str, int],
        turn_start: float,
        *,
        success_disposition: PipelineDisposition,
    ) -> OrchestrationResult:
        """Apply the post-pipeline commit/rollback decision in one place.

        Centralized so the narrative and OOC wrappers cannot drift on the
        commit policy or on commit-failure handling.

        Policy:
          - ``inner_result.disposition`` matches ``success_disposition`` and
            the session is still in a transaction → try ``session.commit()``.

            - Commit succeeds → return ``inner_result`` unchanged.
            - Commit raises → best-effort rollback, return a typed
              ``PIPELINE_ERROR`` result that preserves the already-
              completed pass results (planner, writer, extractor,
              contradiction, both Safety results) but explicitly drops
              ``delivered_output`` and ``turn_id``.  The Turn write and
              any Extractor SAVEPOINT writes were rolled back, so the
              candidate result's surviving-row claim is no longer true.
              The underlying cause text is preserved in
              ``pipeline_error_summary``.

          - Any other disposition (Safety BLOCK, Contradiction BLOCK,
            refusal, pipeline error from a pass, …) → best-effort rollback
            if the session is still in a transaction, then return the
            inner result unchanged.

        ``session.in_transaction()`` is checked before every operation so
        this remains idempotent even when a downstream pass already rolled
        the transaction back.  ``session.rollback()`` is wrapped in
        ``suppress(Exception)`` because the contract for this method is
        "return a typed result, never raise" — a rollback that itself
        fails must not propagate.
        """
        if inner_result.disposition is success_disposition and session.in_transaction():
            try:
                session.commit()
            except Exception as commit_exc:  # noqa: BLE001
                # Commit failed AFTER nominal pipeline success.  The Turn
                # write and Extractor SAVEPOINT writes did not survive,
                # so the candidate result's ``delivered_output`` and
                # ``turn_id`` cannot stand; the post-pipeline diagnostic
                # is PIPELINE_ERROR with the completed pass results
                # preserved for observability.
                if session.in_transaction():
                    with suppress(Exception):
                        session.rollback()
                return self._build_result(
                    PipelineDisposition.PIPELINE_ERROR,
                    intent_result,
                    latency,
                    turn_start,
                    input_safety_result=inner_result.input_safety_result,
                    planner_result=inner_result.planner_result,
                    writer_result=inner_result.writer_result,
                    output_safety_result=inner_result.output_safety_result,
                    extractor_result=inner_result.extractor_result,
                    contradiction_result=inner_result.contradiction_result,
                    rpg_adjudication_result=inner_result.rpg_adjudication_result,
                    # Preserve usage-carrying Branching and Writing OOC-config
                    # pass results.  A BranchingWriter, Branching OOC-config
                    # extractor, or Writing OOC-config extractor that ran before
                    # the failed commit already consumed provider tokens; the
                    # disposition changes to PIPELINE_ERROR but that successful
                    # provider-usage evidence must survive so cost settlement
                    # (BRANCHING_WRITER / BRANCHING_OOC_CONFIG_EXTRACTOR /
                    # WRITING_OOC_CONFIG_EXTRACTOR) and audit can reconstruct
                    # the spend.  Delivery is gated by the PIPELINE_ERROR
                    # disposition, not by nulling these records.
                    branching_pass_result=inner_result.branching_pass_result,
                    branching_ooc_config_result=(
                        inner_result.branching_ooc_config_result
                    ),
                    writing_ooc_config_result=(inner_result.writing_ooc_config_result),
                    # ADR-006b: a compression that ran is audit evidence too.
                    rolling_summary_result=inner_result.rolling_summary_result,
                    planner_skipped=inner_result.planner_skipped,
                    pipeline_error_summary=(
                        f"transaction commit failed after "
                        f"{success_disposition.value}: {commit_exc}"
                    ),
                )
            return inner_result

        if session.in_transaction():
            with suppress(Exception):
                session.rollback()
        return inner_result

    def _maybe_ingest_retrieval_memory(
        self, result: OrchestrationResult, story_id: UUID, story_mode: StoryMode
    ) -> None:
        """Fire the Retrieval Memory ingestion gate (ADR-018 §6/D6/D7).

        Gates on the post-finalization ``OrchestrationResult`` — never a
        provisional ``WriterResult.turn_id``, which can still roll back
        before ``_finalize_transaction`` completes. Deny-list dispositions
        (``BLOCKED_PENDING_ROLL``, ``INTERACTION_REJECTED``, all Safety/
        Contradiction blocks, refusals, ``PIPELINE_ERROR``, any rolled-back
        turn) never reach this method's body because they never produce a
        ``DELIVERED`` disposition here.

        Best-effort and swallowed (D7): a failure anywhere in this method
        — including a D6-ineligible turn correctly declining to ingest —
        must never change ``result`` or raise out of this method. This is
        the deliberate opposite of the RPG marker write's mandatory,
        typed-PIPELINE_ERROR semantics inside ``_narrative_persist``.
        """
        if self._retrieval_write_service is None:
            return
        if (
            result.disposition is not PipelineDisposition.DELIVERED
            or result.turn_id is None
        ):
            return
        try:
            from afterworlds.persistence.crud.retrieval import (
                get_turn_for_eligibility,
            )
            from afterworlds.pipeline.retrieval.eligibility import (
                gather_turn_eligibility_for_turn,
            )

            session = self._session_factory()
            try:
                # get_turn_for_eligibility (not the general-purpose get_turn)
                # so a Writing turn with malformed persisted mode_metadata
                # resolves cleanly to ineligible/not-ingested instead of
                # raising here and being masked by this method's outer D7
                # best-effort swallow (Codex review, PR #119).
                turn = get_turn_for_eligibility(session, result.turn_id)
                if turn is None:
                    return
                decision = gather_turn_eligibility_for_turn(session, turn, story_mode)
                if not decision.eligible:
                    return
                self._retrieval_write_service.ingest_turn(
                    story_id=story_id,
                    turn_id=turn.turn_id,
                    node_id=turn.node_id,
                    mode=story_mode.value,
                    delivered_output=turn.assistant_output,
                    created_at=turn.timestamp.isoformat(),
                )
            finally:
                session.close()
        except Exception as exc:  # noqa: BLE001 — D7: log and swallow, never raise
            logger.error(
                "retrieval memory ingestion failed for turn_id=%s: %s",
                result.turn_id,
                exc,
            )


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


class _ParallelSyncError(Exception):
    """Operational failure during the Extractor || Contradiction stage.

    Raised by ``_run_parallel_sync`` for non-refusal failures: extractor
    operational error, contradiction operational error, contradiction
    worker timeout, or contradiction worker submission failure.  The caller
    maps this to ``PIPELINE_ERROR``.
    """


class _ContradictionRefusalWithExtractor(Exception):
    """Contradiction refused AFTER Extractor completed successfully.

    Internal-only carrier raised by ``_run_parallel_sync`` so the narrative
    caller can populate the already-completed ``extractor_result`` on the
    resulting REFUSED_BY_PROVIDER.  The refusal contract preserves upstream
    pass results; only the failing pass result is absent.  Extractor-side
    refusal continues to raise plain ``ProviderRefusalError`` because the
    failing pass there IS Extractor.
    """

    def __init__(
        self, refusal: ProviderRefusal, extractor_result: ExtractorResult
    ) -> None:
        super().__init__(
            f"contradiction refused after extractor success: {refusal.coarse_reason}"
        )
        self.refusal = refusal
        self.extractor_result = extractor_result


def _any_cache_read(
    *results: object,
) -> bool:
    """Return True if any result reports a non-zero cache_read_token_count."""
    for r in results:
        if r is None:
            continue
        count = getattr(r, "cache_read_token_count", None)
        if isinstance(count, int) and count > 0:
            return True
    return False


@dataclass(frozen=True)
class EncounterMove:
    """A Turn's resolved move, for encounter state (ADR-015b 15b-48): who
    moved, the movement it spent, and what it had spent in its encounter
    turn when the move was priced (``None``: no encounter then)."""

    subject: SubjectReference
    feet: int
    spent_at_pricing: int | None
    #: The squares it travelled on the map, from where it set out (issue
    #: #211 M2c3); none for a move whose squares the encounter doesn't keep.
    squares: tuple[str, ...] = ()
    #: #231 M2-DSH-01: the Sojourner's move took the Dash or Disengage action,
    #: or with *bonus_action* took it as a Bonus Action (its grant checked
    #: lawful before any die: ``SpatialTurnService.resolve``).
    dash: bool = False
    disengage: bool = False
    bonus_action: bool = False
    #: #231 M2: both as Step of the Wind for a Focus Point (one Bonus Action).
    focus_step: bool = False


def _encounter_move(
    scene: SceneTurn | None, movement: MoveOutcome | None
) -> EncounterMove | None:
    if scene is None or movement is None or not movement.movement_spent_ft:
        return None
    subject = scene.mover_subject
    if subject is None:
        return None
    return EncounterMove(
        subject,
        movement.movement_spent_ft,
        scene.spent_ft,
        dash=movement.dash,
        disengage=movement.disengage,
        bonus_action=movement.bonus_action,
        focus_step=movement.focus_step,
    )


class _CreatureRest(NamedTuple):
    """The rest of a GameMaster creature's move after the Sojourner's
    Opportunity Attack (issue #211 M2b3c2) or readied action (M2c): its plan
    (``None`` when it goes no further), the Writer's facts, its spend for
    encounter state, and the door a readied response shut, as the scene it
    shut on and the update that shuts it, staged before the plan."""

    plan: Any
    text: str | None
    moved: EncounterMove | None
    door: tuple[Any, Any] | None = None


class _Rest(NamedTuple):
    """The rest of a paused move a resume Turn walks (issue #211 M2b2):
    each leg's scene and outcome, the whole as one outcome for the Writer,
    the later triggers the mover never reached, and, for the Turn of a
    later pause (M2b3), where the move now stands and the triggers it can't
    reach from there."""

    legs: tuple[tuple[SceneTurn, MoveOutcome], ...]
    movement: MoveOutcome | None
    lapsed: frozenset[str]
    paused: tuple[MoveContinuation, tuple[str, ...]] | None


def _priced_mover(
    base: Mover,
    sheet: TurnCharacter,
    effects: Iterable[SheetEffect],
    spent_ft: int,
) -> Mover:
    """*base*, the mover a map scene read, priced as its character stands
    after *effects* (those on the character), with *spent_ft* of movement
    spent this turn."""
    from dataclasses import replace

    from afterworlds.services.dnd5e_state.turn import advanced

    own = str(sheet.subject_id)
    mine = tuple(
        e
        for e in effects
        if e.subject_id is None
        or (e.subject_kind == "character" and str(e.subject_id) == own)
    )
    after, _ = advanced(sheet, {}, mine)
    priced = price_character(after)
    if priced is None:
        raise RuntimeError("the mover can't be priced after the sequence")
    profile, rules = priced
    return replace(
        base,
        profile=replace(
            profile,
            token_id=base.profile.token_id,
            spent_ft=spent_ft,
            incapacitated=base.profile.incapacitated,
            dead=base.profile.dead,
        ),
        rules=rules,
    )


def _joined(walked: tuple[tuple[SceneTurn, MoveOutcome], ...]) -> MoveOutcome:
    """A paused move's rest, walked in stretches, as one outcome for the
    Writer and the encounter's movement spent: where it ended and why, and
    all it travelled, spent and met on the way."""
    from dataclasses import replace

    first, last = walked[0][1], walked[-1][1]
    travelled = list(first.travelled)
    for _, outcome in walked[1:]:
        travelled.extend(outcome.travelled[1:])
    return replace(
        last,
        route=walked[0][0].intent.route if walked[0][0].intent else last.route,
        travelled=tuple(travelled),
        distance_ft=sum(o.distance_ft for _, o in walked),
        movement_spent_ft=sum(o.movement_spent_ft for _, o in walked),
        consequences=tuple(c for _, o in walked for c in o.consequences),
        updates=tuple(u for _, o in walked for u in o.updates),
        warnings=tuple(w for _, o in walked for w in o.warnings),
        citations=tuple(c for _, o in walked for c in o.citations),
        dash=any(o.dash for _, o in walked),
    )


def _creature_doors(adj_result: AdjudicationPassResult | None) -> tuple[str, ...]:
    """The doors GameMaster creatures shut on the Turn's move with a Ready
    they held (issue #211 M2c), in the order they shut."""
    if adj_result is None:
        return ()
    return tuple(
        r.door_closed
        for r in adj_result.proposals
        if r.door_closed is not None
        and r.reaction is not None
        and r.reaction.taken
        and r.reaction.reactor.kind == "creature"
    )


def _edges_committed(
    adj_result: AdjudicationPassResult | None, rpg_sheet: TurnCharacter | None
) -> bool:
    """Whether the Turn's edge commit carries its move (it read the
    coordination)."""
    return (
        adj_result is not None
        and adj_result.coordination is not None
        and rpg_sheet is not None
    )


def _added_usage(
    usage: AdjudicationPassResult, more: AdjudicationPassResult
) -> AdjudicationPassResult:
    """*usage* with another GameMaster question's call added (#231 M1)."""
    from afterworlds.pipeline.rpg.service import _summed

    return _summed(usage, more)


def _checkpoint(
    sequences: Any,
    session: Session,
    adj_result: AdjudicationPassResult,
    turn_id: UUID,
    delivery: Delivery | None = None,
) -> None:
    """A paused Turn's delivery checkpoint (ADR-015b 15b-50): every
    operation the sequence resolved before its pause, which this Turn
    narrated and applied, is applied exactly once. The announce Turn's, or
    (*delivery*) the Turn of a resumed move's later pause (issue #211
    M2b3), which also records where the move now stands. Raises so the
    outer transaction rolls back."""
    if sequences is None:
        raise RuntimeError("no action sequence service is wired")
    if delivery is not None and delivery.narrate:
        # #231 M1: the pause the GameMaster's answer led to; no move.
        sequences.checkpoint(
            session,
            delivery.bundle.sequence_id,
            delivered=len(delivery.records),
            turn_id=turn_id,
        )
        return
    if delivery is not None:
        if delivery.paused is None:
            raise RuntimeError("a later pause's Turn records no move")
        continuation, unreached = delivery.paused
        sequences.checkpoint(
            session,
            delivery.bundle.sequence_id,
            delivered=len(delivery.records),
            turn_id=turn_id,
            continuation=continuation,
            unreached=unreached,
            # Only when it fell: every other checkpoint's call is unchanged.
            **({"landed": True} if delivery.fell else {}),
        )
        return
    start = adj_result.sequence
    assert start is not None  # noqa: S101 — caller checks
    landed = () if start.landed is None else (start.landed,)
    if tuple(adj_result.proposals) != (*start.records, *landed):
        raise RuntimeError(
            "a checkpoint applies exactly what its sequence resolved before the "
            "pause"
        )
    sequences.checkpoint(
        session, start.sequence_id, delivered=len(start.records), turn_id=turn_id
    )


def _start_after_move(
    start: Any, adj_result: AdjudicationPassResult, moved: EncounterMove | None
) -> Any:
    """A paused Turn's sequence, resting on the coordination its own move
    leaves (15b-48).

    The move resolved before adjudication and commits with this announce
    Turn (``_commit_turn_edges``), so the sequence's saved coordination read
    is the post-move revision and document; resuming rechecks it. A paused
    Turn with no resolved proposals commits the move as its only edge. One
    that resolved some is a delivery checkpoint (ADR-015b 15b-50), which
    saves the reads after everything it applied, the move included."""
    read = adj_result.coordination
    if moved is None or read is None or adj_result.proposals:
        return start
    document, events = _moved_on(read.document, moved)
    if not events:
        return start
    from dataclasses import replace

    reads = {
        **start.reads,
        "coordination": {
            "revision": read.revision + 1,
            "document": document.model_dump(mode="json"),
        },
    }
    return replace(start, reads=reads)


def _moved_on(
    document: TurnCoordination, moved: EncounterMove
) -> tuple[TurnCoordination, tuple[AppliedEdge, ...]]:
    """*document* after the Turn's move, and its events (none outside an
    encounter). Raises when the encounter state moved since the move was
    priced, so the outer transaction rolls back."""
    from afterworlds.services.dnd5e_state import coordination

    if moved.spent_at_pricing is None:
        if document.encounter is not None:
            raise RuntimeError("combat started after the move was priced")
        return document, ()
    if coordination.spent_ft(document, moved.subject) != moved.spent_at_pricing:
        raise RuntimeError("the movement spent this turn moved after pricing")
    document, step = coordination.record_move(
        document, moved.subject, moved.feet, moved.squares
    )
    events = [step]
    # #231 M2-DSH-01: the Dash and Disengage the Sojourner's move took, each
    # the action (or the surged one), once a turn, as use events after the
    # move. One the turn can't pay raises, so the transaction rolls back.
    from afterworlds.pipeline.rpg.economy import _used, movement_actions

    by = moved.subject
    for use in movement_actions(
        by,
        _used(document, by),
        moved.dash,
        moved.disengage,
        bonus=moved.bonus_action,
        # Its grant was found lawful when the move was priced.
        grants=frozenset({"glossary.dash", "glossary.disengage"}),
        package=moved.focus_step,
    ):
        document, used = coordination.use_event(document, use.by, use.key)
        events.append(used)
    return document, tuple(events)


def _timed[T](fn: Callable[[], T]) -> tuple[T, int]:
    start = time.perf_counter()
    result = fn()
    elapsed_ms = max(0, int((time.perf_counter() - start) * 1000))
    return result, elapsed_ms


def _timed_for_thread[T](fn: Callable[[], T]) -> tuple[T, int]:
    """Worker-thread variant of ``_timed`` (identical semantics)."""
    return _timed(fn)


def _serialize_planner(result: PlannerResult) -> str:
    """Serialize a PlannerResult.plan for inclusion in the ledger.

    Uses Pydantic's deterministic JSON serializer so the resulting string
    is byte-stable for cache integrity (CRD Item 14 invariant #10).
    """
    return result.plan.model_dump_json()


def _extend_system_prompt(ctx: AssembledContext, appendix: str) -> AssembledContext:
    """Return a derived AssembledContext with ``appendix`` appended to system_prompt.

    Used to inject Writing-mode persona + authoring-controls context into the
    stable prefix once per turn.  All other stable-prefix fields are preserved.
    The original ``ctx`` is not mutated.
    """
    sp = ctx.stable_prefix
    new_sp = StablePrefix(
        system_prompt=sp.system_prompt + "\n\n" + appendix,
        story_bible_context=sp.story_bible_context,
        rolling_summary_text=sp.rolling_summary_text,
        rules_package_slice=sp.rules_package_slice,
        retrieval_memory=sp.retrieval_memory,
    )
    return AssembledContext(
        stable_prefix=new_sp,
        volatile_suffix=ctx.volatile_suffix,
        pass_forward_ledger=ctx.pass_forward_ledger,
    )


def _swap_system_prompt(
    ctx: AssembledContext, new_system_prompt: str
) -> AssembledContext:
    """Return a derived AssembledContext whose system_prompt is replaced.

    Used by the OOC short-circuit to swap the active mode contract for the
    v1 OOC handler instruction.  All other stable-prefix fields are
    preserved unchanged.  The original ``ctx`` is not mutated.
    """
    sp = ctx.stable_prefix
    new_sp = StablePrefix(
        system_prompt=new_system_prompt,
        story_bible_context=sp.story_bible_context,
        rolling_summary_text=sp.rolling_summary_text,
        rules_package_slice=sp.rules_package_slice,
        retrieval_memory=sp.retrieval_memory,
    )
    return AssembledContext(
        stable_prefix=new_sp,
        volatile_suffix=ctx.volatile_suffix,
        pass_forward_ledger=PassForwardLedger(),
    )


def _code_owned_ooc_turn(
    session: Session,
    ooc_ctx: AssembledContext,
    story_id: UUID,
    node_id: UUID,
    turn_id: UUID,
    reply: str,
) -> WriterResult:
    """Persist *reply* as the OOC Turn the Writer would have written, with no
    provider call (CRD Issue 15d anomaly questions): the same lineage check
    and Turn row, no tokens."""
    from datetime import UTC, datetime

    from afterworlds.models.enums import IntentType
    from afterworlds.models.turn import Turn
    from afterworlds.persistence.crud.node import create_turn, node_belongs_to_story

    if not node_belongs_to_story(session, node_id, story_id):
        raise WriterPassError(f"node {node_id} does not belong to story {story_id}")
    icr = ooc_ctx.volatile_suffix.classified_intent
    create_turn(
        session,
        Turn(
            turn_id=turn_id,
            user_input=ooc_ctx.volatile_suffix.current_input,
            assistant_output=reply,
            timestamp=datetime.now(UTC),
            intent_classification=IntentType(icr.intent_type.value),
            node_id=node_id,
            intent_classification_result=icr,
        ),
    )
    return WriterResult(
        turn_id=turn_id,
        assistant_output=reply,
        model_identifier="code:rpg_ooc_anomaly",
        latency_ms=0,
        input_token_count=None,
        output_token_count=None,
        cache_read_token_count=None,
        cache_creation_token_count=None,
        code_owned=True,
    )


def _synthesize_intent(user_input: str) -> IntentClassificationResult:
    """Fallback intent for pre-classification PIPELINE_ERROR results.

    Intent classification can fail before we know the intent type.  The
    typed ``OrchestrationResult`` requires an ``IntentClassificationResult``
    so the caller can still introspect ``raw_input``.  We synthesize a
    conservative neutral value: ``AUTHOR_INSTRUCTION`` with zero
    confidence.  The disposition is always ``PIPELINE_ERROR`` for this
    path so callers know the classification was not real.
    """
    return IntentClassificationResult(
        intent_type=IntentType.AUTHOR_INSTRUCTION,
        confidence=0.0,
        raw_input=user_input,
        ambiguous=False,
    )


def _synthesize_resume_intent(user_input: str) -> IntentClassificationResult:
    """The code-owned intent of an RPG resume (CRD Issue 15b, 15b-22): the
    originating in-character action, never a classifier result."""
    return IntentClassificationResult(
        intent_type=IntentType.IN_CHARACTER_ACTION,
        confidence=1.0,
        raw_input=user_input,
        ambiguous=False,
    )


def _start_config_clauses(orm: Any, state: BranchingSessionState | None) -> list[Any]:
    """SQL conditions matching the Branching configuration a Begin story
    opening was generated for (``IS NULL`` for an unset field)."""
    if state is None:
        return []
    clauses: list[Any] = []
    for column, value in (
        (orm.interaction_style, state.interaction_style),
        (orm.branching_cadence, state.branching_cadence),
        (orm.branch_count_range, state.branch_count_range),
        (orm.length_preference, state.length_preference),
    ):
        clauses.append(column.is_(None) if value is None else column == value.value)
    return clauses


def _story_start_frame(state: BranchingSessionState) -> str:
    """The code-owned frame of a Branching Begin story opening (ADR-016b):
    persisted setup context only, no Sojourner prose and no invented choice."""
    lines = [
        "[Story Start]",
        "This turn is the explicit Begin story operation: write the opening "
        "scene of this story. No player action or choice has happened yet; "
        "do not invent one. Ground the opening in the Story Bible and the "
        "persisted setup context below.",
    ]
    for label, value in (
        ("world_summary", state.world_summary),
        ("story_seeds", state.story_seeds),
        ("character_concept", state.character_concept),
        ("supporting_cast", state.supporting_cast),
        ("world_constraints", state.world_constraints),
        ("pacing_notes", state.pacing_notes),
        ("acceptable_content", state.acceptable_content),
    ):
        if value:
            lines.append(f"{label}: {value}")
    return "\n".join(lines)


#: The code-owned continuation frame of an RPG resume (15b-24).
_CONTINUATION_FRAME = (
    "[Action Resolution]\n"
    "This turn narrates the outcome of the Sojourner's action above, whose "
    "mechanics are now resolved. No new input arrived from the Sojourner. "
    "Narrate the whole action once, from the resolved facts in the "
    "rpg_adjudication block; add no mechanic of your own."
)


#: #231 M2: what the Sojourner and the Writer are told on the Turn whose
#: fall came before the Sojourner could act (ADR-015b 15b-50 note).
_DEFERRED_VIEW = WriterAdjudicationView(
    check_label="Your action waits",
    visibility=RollVisibility.SHOWN,
    player_facing_summary=(
        "You are falling before you can act: what you said you would do has "
        "not happened. Resolve the fall first; your turn and its action are "
        "still yours to take after it."
    ),
)

#: The Writer's code-owned instruction on that Turn itself.
_DEFERRED_NOTE = (
    "[Action Deferred]\n"
    "The Sojourner is falling before they can act. The action they stated "
    "this turn was not taken: do not narrate it, or any result of it, as "
    "done. Narrate the fall beginning and ask for the pending roll; tell them "
    "they may act once the fall is resolved, their turn and its action still "
    "theirs."
)

#: The frame of that fall's resume: the fall alone, the action not taken.
_DEFERRED_FRAME = (
    "[Action Resolution]\n"
    "This turn narrates only the fall that came before the Sojourner could "
    "act, from the resolved facts in the rpg_adjudication block. The action "
    "the Sojourner stated above was not taken: do not narrate it, or any "
    "result of it, as done. End by telling them they may now act, their turn "
    "and its action still theirs. No new input arrived from the Sojourner; "
    "add no mechanic of your own."
)


#: Issue #211 M2b3: the frame of a resumed move's later pause, delivered
#: before the Sojourner answers it (ADR-015b 15b-50).
_PAUSE_FRAME = (
    "[Action Resolution]\n"
    "This turn narrates what happened since the last pause in the Sojourner's "
    "action above, from the resolved facts in the rpg_adjudication block, up "
    "to where it pauses again. No new input arrived from the Sojourner. The "
    "action is not finished: end by asking the Sojourner for the pending "
    "instruction, and narrate no result of it; add no mechanic of your own."
)


_INTENT_CLASSIFIER_MAX_TOKENS = 256


class _ClassifierUsageCapture:
    """Per-turn holder for the Intent Classifier's most recent provider result.

    A fresh instance is created per call to ``_make_intent_classifier_caller``
    (once per turn, in ``orchestrate_turn``) -- never a shared/global instance,
    so concurrent turns never see each other's usage (Round 8 remediation,
    PR #126 P1).
    """

    def __init__(self) -> None:
        self.result: ProviderCallResult | None = None


def _make_intent_classifier_caller(
    adapter: ProviderAdapter, sojourner_id: UUID, usage_capture: _ClassifierUsageCapture
) -> Callable[[str], str]:
    """Build a ``ModelCallerT`` that routes Intent Classification through the
    turn's already-resolved provider adapter.

    Architecture Note (Round 6 remediation, PR #126 P1): Intent Classification
    is a model call, so it must be mediated by the selected access path like
    every other pass -- a standalone process-hosted key bypassing
    ``TurnProviderBinding`` would let a BYOK turn silently spend a
    hosted/server key outside the Sojourner's BYOK pool. ``ScopedProviderAdapter``
    fills sojourner_id (Issue 14a refusal-log scoping) exactly as the other
    passes do; no second, hidden provider resolver is created here.

    Round 8 remediation (PR #126 P1): the raw ``ProviderCallResult`` is
    written to ``usage_capture`` so the caller can carry its usage into
    ``OrchestrationResult.intent_classifier_usage`` for hosted settlement --
    without this, classifier tokens were spent through the selected provider
    but never accounted for.
    """
    scoped = ScopedProviderAdapter(adapter, sojourner_id)

    def _call(prompt: str) -> str:
        request = ProviderCallRequest(
            pass_id=PipelinePassId.INTENT_CLASSIFIER,
            rendered_blocks=[RenderedBlock(text=prompt)],
            max_output_tokens=_INTENT_CLASSIFIER_MAX_TOKENS,
        )
        result = scoped.call(request)
        usage_capture.result = result
        text_parts = [
            part.text
            for part in result.content_parts
            if isinstance(part, ProviderTextPart)
        ]
        if not text_parts:
            raise IntentClassificationError(
                "Provider returned no text content for intent classification"
            )
        return text_parts[0]

    return _call


def _extract_classifier_usage(
    usage_capture: _ClassifierUsageCapture,
) -> IntentClassifierUsage | None:
    """Convert a captured classifier ``ProviderCallResult`` to the narrow
    usage snapshot carried on ``OrchestrationResult``. ``None`` if
    classification never reached a provider result (e.g. refused before
    responding)."""
    result = usage_capture.result
    if result is None:
        return None
    return IntentClassifierUsage(
        pass_id=result.pass_id,
        provider=result.provider_name,
        model_identifier=result.model_identifier,
        model_tier=result.model_tier,
        input_token_count=result.input_token_count,
        output_token_count=result.output_token_count,
        cache_read_token_count=result.cache_read_token_count,
        cache_creation_token_count=result.cache_creation_token_count,
        latency_ms=result.latency_ms,
    )


def _rpg_resolution_failure(exc: Exception) -> str:
    """The typed, visible message for a failed RPG session/sheet resolution.

    CRD Issue 15c (AC5): a stale binding is distinguishable from missing or
    unpublished authority; any other failure is reported as it is.
    """
    if isinstance(exc, BindingRefusedError):
        kind = (
            "stale_binding"
            if exc.outcome is AuthorityOutcome.STALE
            else "missing_authority"
        )
        return f"[{kind}] RPG session/sheet resolution failed: {exc}"
    return f"RPG session/sheet resolution failed: {exc}"


def _fall_mover(
    sheet: TurnCharacter, adj_result: AdjudicationPassResult
) -> TurnCharacter:
    """The Turn's character as the Turn's other records leave it: what its
    fall reads (and a sequence, resumed, reads)."""
    from afterworlds.services.dnd5e_state.turn import with_effects

    return with_effects(sheet, _own_effects(sheet, adj_result))


def _own_effects(
    sheet: TurnCharacter, adj_result: AdjudicationPassResult
) -> list[SheetEffect]:
    return [
        e
        for r in adj_result.proposals
        for e in r.sheet_effects
        if e.subject_kind in (None, "character")
        and e.subject_id in (None, sheet.sheet_id)
    ]


def _fall_guarded(
    dice: DiceService,
    scene: SceneTurn,
    mover_of: Callable[[], TurnCharacter | None],
    read: Callable[[], tuple[TurnCoordination | None, tuple[Any, ...]]] | None = None,
    shared: Callable[[Any, Any], None] | None = None,
) -> DiceService:
    """The move's dice, refusing a fall before its die where the mover's
    protections cannot settle it (CRD Issue 15d, #231 M1,
    :class:`.falls.FallGuard`). *read*: the coordination the Turn commits
    against and its records so far, for Slow Fall's Reaction in an
    encounter (:func:`.falls.reaction_spent_in`), read only when asked.
    *shared*: another creature's trait on the fall's damage (Bound), given
    the squares the fall can land on (``None``: not detailed) and the map's
    tokens (``RpgAdjudicationPassService.fall_shared``), asked only of a
    fall that can damage the mover. A fall onto anyone but the Turn's
    character is refused after the move by :func:`_with_fall`, as before."""
    from afterworlds.pipeline.rpg.falls import (
        FallGuard,
        fall_damages,
        fall_preflight,
        slow_fall_ready,
    )

    def check(roller: tuple[str, str], depth_ft: int, expression: str) -> None:
        mover = mover_of()
        if mover is None or scene.mover is None:
            return
        if roller != ("character", str(mover.sheet_id)):
            return
        fall_preflight(
            mover, depth_ft, expression, prone=scene.mover.rules.fall_leaves_prone
        )
        slow_fall_ready(mover, expression, scene.mover.profile.encounter, read)
        if shared is not None and fall_damages(mover, expression):
            intent = scene.intent
            route = None if intent is None or intent.coarse_hop else intent.route
            shared(route, scene.truth.tokens)

    return FallGuard(dice, check)


def _told(exc: Exception, placement: Any = None, sheet: Any = None) -> str:
    """*exc*, a refused Turn's adjudication error, as the party may read it
    (#231 M1, AC6; :func:`.rpg.disclosure.public_error`). *placement*: the
    party's view of the map (``aura_reach.Placement``); *sheet*: the acting
    character."""
    from afterworlds.pipeline.rpg.disclosure import public_error

    return public_error(exc, placement, None if sheet is None else sheet.sheet_id)


def _moved(exc: Exception, failed: str = "movement resolution failed") -> str:
    """A move's resolution error as the party reads it: a fall refused before
    its die is into a hidden pit, so it reads as any move held on what the
    party can't see (#231 M1, AC6); ``FallRefused`` logged the precise one."""
    from afterworlds.pipeline.rpg.falls import FallRefused
    from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED

    if not isinstance(exc, FallRefused):
        return f"{failed}: {exc}"
    # One tag for every such refusal (spatial_turn's unseen reactor too).
    return f"{failed}: [unsupported_capability] {MOVE_REFUSED}"


def _landing_on(
    scene: SceneTurn, staged: Revision | None, landing: MoveOutcome
) -> tuple[SceneTurn, MoveOutcome]:
    """#231 M2: a fall's *landing*, derived on *scene*'s revision, on the one
    this Turn's transaction staged after it (*staged*: the creatures' moves;
    ``None``: they staged nothing). Only that own revision is taken: the
    mapper still stages on it alone (an outside write since is refused) and
    checks each update again on its truth."""
    from dataclasses import replace

    from afterworlds.mapper.views import player_snapshot

    if staged is None:
        return scene, landing
    on = replace(
        scene,
        revision=staged,
        player=player_snapshot(staged.snapshot),
        staged_first=(),
        before=None,
    )
    moved = tuple(
        u.model_copy(update={"base_revision": staged.revision}) for u in landing.updates
    )
    return on, replace(landing, updates=moved)


def _shared_landing_refused() -> str:
    """#231 M2: a fall held for a shared landing no turn end can judge
    (:func:`_shared_landing_held`), as the party reads it. The creature there
    may be one they can't see, so it reads as any move held on what the party
    can't see (15b-55); the precise reason is logged."""
    from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED, SHARED_LANDING

    logger.warning("a fall was held: %s", SHARED_LANDING)
    return f"[unsupported_capability] {MOVE_REFUSED}"


def _focus_spent(sheet: TurnCharacter) -> TurnCharacter | str:
    """*sheet* as the Turn's operations read it once the Sojourner's paid
    Step of the Wind took its Focus Point (#231 M2), or why it can't."""
    from dataclasses import replace

    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.economy import step_for_focus

    try:
        spend = step_for_focus(sheet)
    except AdjudicationRefusal as exc:
        return str(exc)
    wrote = json.loads(spend.value_json)
    state = sheet.stored.state
    counters = tuple(
        (
            c.model_copy(update={"expended": wrote["expended"]})
            if c.counter_id == wrote["counter_id"]
            else c
        )
        for c in state.usage_counters or ()
    )
    stored = replace(
        sheet.stored, state=state.model_copy(update={"usage_counters": counters})
    )
    return replace(sheet, stored=stored)


def _with_focus_step(
    adj_result: AdjudicationPassResult,
    sheet: TurnCharacter,
    *,
    paid: bool,
    gm_cheating: bool,
) -> AdjudicationPassResult | str:
    """*adj_result* with the Focus Point of the Sojourner's Step of the Wind
    as one more record (#231 M2), or why the Turn refuses it. A later leg of
    a turn that already took it (*paid*: :data:`.economy.STEPPED` on the
    coordination the move was priced on, ``SceneTurn.stepped``) spends
    nothing again. The spend is an absolute counter
    write from the sheet as read, first in the Turn: the operations read the
    pool after it (:func:`_focus_spent`), so their own Focus writes come
    later and hold it. A Turn that starts or completes a sequence (whose
    ledger a sheet-only record doesn't join) is refused."""
    from afterworlds.models.enums import RollVisibility
    from afterworlds.models.rpg import (
        ResolvedAdjudicationRecord,
        WriterAdjudicationView,
    )
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.economy import step_for_focus

    if paid:
        return adj_result
    if adj_result.sequence is not None or adj_result.completed_sequence is not None:
        return (
            "Step of the Wind for Focus in a Turn that starts or completes an "
            "action sequence is not recorded yet"
        )
    try:
        spend = step_for_focus(sheet)
    except AdjudicationRefusal as exc:
        return str(exc)
    record = ResolvedAdjudicationRecord(
        check_label="Step of the Wind (Focus)",
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json=json.dumps(
            {
                "operation": "step_of_the_wind",
                "focus_spent": 1,
                "takes": ["glossary.dash", "glossary.disengage"],
                "source_refs": ["classes.monk.monks_focus/step_of_the_wind"],
            },
            sort_keys=True,
        ),
        total=0,
        outcome="undetermined",
        sheet_effects=(spend,),
        source="ai",
        gm_cheating_at_roll=gm_cheating,
    )
    view = WriterAdjudicationView(
        check_label=record.check_label,
        visibility=RollVisibility.SHOWN,
        player_facing_summary=(
            "Step of the Wind: 1 Focus Point spent to take the Disengage and "
            "Dash actions as one Bonus Action; jump distance doubled this turn."
        ),
    )
    return adj_result.model_copy(
        update={
            "proposals": (record, *adj_result.proposals),
            "writer_views": (view, *adj_result.writer_views),
        }
    )


def _with_fall(
    adj_result: AdjudicationPassResult,
    movement: MoveOutcome,
    roller: tuple[str, str] | None,
    sheet: TurnCharacter,
    *,
    gm_cheating: bool,
    player_rolls: bool,
    backend: DiceService,
    auras: Callable[[TurnCharacter], None],
    after_records: bool = False,
) -> AdjudicationPassResult | str:
    """*adj_result* with the move's fall as one more resolved record and
    Writer view (issue #211, ADR-015 Fork B1), or why the Turn refuses it.

    The fall lands on the mover, so the mover must be this Turn's character;
    its damage is judged on the Hit Points the Turn read, so no other record
    of the Turn may set them; and a paused or contested Turn audits from its
    own event ledger, which a fall doesn't join.

    #231 M2 R7: *after_records*, a fall from flight the Turn's own records
    caused (a hit or a save left the flier Prone or Incapacitated) follows
    them: it is judged on the mover as they leave it (Hit Points, Rage, rest)
    and recorded after them, so they may set those.

    CRD Issue 15d: a fall whose damage asks the Sojourner (Relentless Rage
    at a drop to 0) comes back as its own sequence (``SequenceStart.fall``)
    instead of a record: the move and the Turn's other records are
    delivered; the fall's die, the choice and the save are its ledger.
    *auras* refuses, before that question, a save an aura could change."""
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.falls import (
        HIT_POINT_TARGETS,
        fall_operation,
        relentless_asked,
    )

    assert movement.fall is not None  # noqa: S101 — caller checks
    if roller is None or roller != ("character", str(sheet.sheet_id)):
        return "a fall landed on a mover that is not this Turn's character"
    if adj_result.sequence is not None or adj_result.completed_sequence is not None:
        return (
            "a fall in a Turn that starts or completes an action sequence is not"
            " recorded yet"
        )
    from afterworlds.pipeline.rpg import inspiration

    award = adj_result.heroic_inspiration_award
    # Whether the pass told the award neutrally: a hidden roll of this Turn,
    # which neither the fall nor its sequence holds, sits beside it.
    award_hidden = False
    if award is not None:
        # #231 M1: the award comes after the Turn's operations, so after the
        # fall too: taken out here (the fall never spends it) and given again
        # after the fall's record, or by the fall's sequence (ADR-015b).
        told = [
            inspiration.writer_view(award, beside_hidden=hidden)
            for hidden in (False, True)
        ]
        award_hidden = told[1] in adj_result.writer_views
        adj_result = adj_result.model_copy(
            update={
                "proposals": tuple(r for r in adj_result.proposals if r != award),
                "writer_views": tuple(
                    v for v in adj_result.writer_views if v not in told
                ),
                "heroic_inspiration_award": None,
            }
        )
    if not after_records and any(
        e.target in HIT_POINT_TARGETS
        and e.subject_kind in (None, "character")
        and e.subject_id in (None, sheet.sheet_id)
        for r in adj_result.proposals
        for e in r.sheet_effects
    ):
        return "a fall in a Turn whose other rolls change the mover's Hit Points"
    from afterworlds.pipeline.rpg.rage import RAGE, active

    # The fall reads the Rage (its Resistance) and the rest it interrupts as
    # the Turn read them; their order against a Rage entered or ended, or a
    # rest moved, by another record is not recorded. A Rage only extended or
    # attested still stands either way.
    mine = _own_effects(sheet, adj_result)
    raged = {
        op: {
            json.loads(e.value_json).get("instance_id")
            for e in mine
            if e.target in ("rage", RAGE) and e.operation == op
        }
        for op in ("apply_effect", "end_effect")
    }
    standing = active(sheet)
    entered = raged["apply_effect"] - {standing.instance_id if standing else None}
    if not after_records and (
        entered
        or raged["end_effect"] - raged["apply_effect"]
        or any(e.target == "rest_anchors" for e in mine)
    ):
        return (
            "a fall in a Turn whose other records enter or end the mover's Rage "
            "or change its rest, whose order against the fall is not established"
        )
    from uuid import uuid4 as _uuid4

    from afterworlds.models.enums import ResolvedStepKind
    from afterworlds.models.rpg import DiceResult
    from afterworlds.pipeline.rpg import rerolls
    from afterworlds.pipeline.rpg.falls import fall_stored
    from afterworlds.pipeline.rpg.models import PlayerInputRequired
    from afterworlds.pipeline.rpg.movement import fall_request
    from afterworlds.pipeline.rpg.service import PreparedTurn
    from afterworlds.pipeline.rpg.steps import (
        AcceptedRoll,
        SequenceDice,
        SequenceStart,
        build_snapshot,
    )
    from afterworlds.services.dnd5e_state.turn import with_effects

    fall = movement.fall
    # CRD Issue 15d (#231 M1): in an encounter, Slow Fall's Reaction is read
    # from the coordination this Turn commits against (the caller supplies it).
    read = adj_result.coordination if fall.encounter else None
    # CRD Issue 15d: the fall is one operation of a sequence, so a decision
    # its damage asks (Relentless Rage at a drop to 0) pauses durably: the
    # move's own die is that operation's first step, accepted as rolled and
    # never rolled again; the choice and the save follow it on the ledger.
    dice = SequenceDice(
        backend=backend,
        sequence_id=_uuid4(),
        actor=roller,
        player_rolls=player_rolls,
    )
    # The mover as the Turn's other records leave it: what the sequence,
    # resumed, reads.
    mover = with_effects(sheet, mine)
    try:
        # CRD Issue 15d: the mover may reroll the fall's die or a save it
        # asks (Heroic Inspiration, Luck), as the Turn leaves them.
        rerolls.bind(dice, mover, {})
    except AdjudicationRefusal as exc:
        return f"the fall's damage could not be adjudicated: {exc}"
    # #231 M2: a flight's fall left undrawn (the Sojourner's own die in a
    # player-rolled story, ``aloft_fall(own_die=True)``) is requested by the
    # operation itself, so it pauses for them as any die they own.
    if fall.expression and fall.raw_rolls:
        dice.accept = AcceptedRoll(
            build_snapshot(
                fall.expression,
                # Described as the operation will describe it, its post-roll
                # options included, so the accepted die is reproduced.
                dice.announced(fall.expression, fall_request(fall.depth_ft, roller)),
                sequence_id=dice.sequence_id,
                operation=0,
                die=0,
                revision=1,
            ),
            DiceResult(
                expression=fall.expression,
                raw_rolls=fall.raw_rolls,
                chosen=fall.total,
            ),
            ResolvedStepKind.AI_ROLL,
        )
    try:
        if relentless_asked(fall, mover):
            auras(mover)
        with dice.operation(0, False):
            record, view = fall_operation(
                fall,
                mover,
                dice,
                gm_cheating=gm_cheating,
                coordination=read.document if read is not None else None,
                records=adj_result.proposals,
            )
        record = rerolls.claim(record, dice, 0)
        dice.unclaimed()
    except PlayerInputRequired as pause:
        dice.unclaimed(paused=True)
        start = SequenceStart(
            sequence_id=dice.sequence_id,
            proposals=(),
            # In an encounter the sequence rests on the coordination too; it
            # is re-read when the sequence starts, after this Turn's edges.
            reads=PreparedTurn([], sheet, {}, read, None, {}).reads(),
            gm_cheating=gm_cheating,
            player_rolls=player_rolls,
            records=(),
            steps=tuple(dice.new_steps),
            pause=pause,
            fall=fall_stored(fall),
            award=None if award is None else inspiration.reason_of(award),
            award_hidden=award_hidden,
        )
        return adj_result.model_copy(
            update={
                "sequence": start,
                "writer_views": (*adj_result.writer_views, start.announcement()),
            }
        )
    except AdjudicationRefusal as exc:
        return f"the fall's damage could not be adjudicated: {exc}"
    fell = adj_result.model_copy(
        update={
            "proposals": (*adj_result.proposals, record),
            "writer_views": (*adj_result.writer_views, view),
        }
    )
    if award is None:
        return fell
    try:
        given, told_now = inspiration.given(
            sheet,
            inspiration.reason_of(award),
            fell.proposals,
            gm_cheating=award.gm_cheating_at_roll,
            beside=fell.proposals,
            hidden=award_hidden,
        )
    except AdjudicationRefusal as exc:
        return f"the Heroic Inspiration award could not follow the fall: {exc}"
    return fell.model_copy(
        update={
            "proposals": (*fell.proposals, given),
            "writer_views": (*fell.writer_views, told_now),
            "heroic_inspiration_award": given,
        }
    )


def _fall_first(
    spatial: Any,
    scene: Any,
    sheet: TurnCharacter,
    dice: DiceService,
    *,
    read: Callable[[], Any],
    gm_cheating: bool,
    player_rolls: bool,
    backend: DiceService,
) -> tuple[MoveOutcome, AdjudicationPassResult | None, bool] | str | None:
    """#231 M2 R7: the Sojourner, aloft at the Turn's start on a flight
    already lost (its cause predates the Turn), falls first, straight down,
    its die on *dice* (the fall's guards, :func:`_fall_guarded`). The landed
    move (its ``fall`` cleared) and the fall's record and view, judged on
    the sheet as read, for the Turn to put before its operations. A fall
    whose damage asks the Sojourner (a reroll, Slow Fall, Relentless Rage,
    or the Sojourner's own die in a player-rolled story, left undrawn) comes
    back as the move with its fall and ``True``: it is the Turn's only
    operation (its question comes first; nothing after it resolves on Hit
    Points it hasn't set yet). One whose Slow Fall Reaction is taken comes
    back with its fall and ``False``, recorded by the Turn's own path.
    ``None`` when it stays up; a refusal as :meth:`aloft_fall`'s."""
    from dataclasses import replace

    lost = spatial.aloft_fall(
        scene, None, sheet, scene.mover, dice, own_die=player_rolls
    )
    if lost is None or isinstance(lost, str):
        return lost
    assert lost.fall is not None  # noqa: S101 — aloft_fall sets it
    fell = _with_fall(
        AdjudicationPassResult(
            proposals=(),
            writer_views=(),
            # Slow Fall's Reaction, in an encounter, as the Turn commits it.
            coordination=read() if lost.fall.encounter else None,
        ),
        lost,
        scene.mover.roller,
        sheet,
        gm_cheating=gm_cheating,
        player_rolls=player_rolls,
        backend=backend,
        # Scanned only before Relentless Rage's question, and a fall that
        # asks is recorded by the Turn's own path, which scans it there.
        auras=lambda _mover: None,
    )
    if isinstance(fell, str):
        return fell
    if fell.sequence is not None or any(r.reactions_taken for r in fell.proposals):
        # Asked, or a Reaction taken (Slow Fall): the pass reads coordination
        # as stored, so the Turn's own path records it, once, as before.
        return lost, None, fell.sequence is not None
    return replace(lost, fall=None), fell, False


def _landed_fall(
    spatial: Any,
    scene: Any,
    movement: MoveOutcome,
    sheet: TurnCharacter,
    adj_result: AdjudicationPassResult,
    *,
    gm_cheating: bool,
    player_rolls: bool,
    backend: DiceService,
    shared: Callable[[Any, Any], None] | None = None,
) -> tuple[AdjudicationPassResult, MoveOutcome] | str | None:
    """#231 M2 R7 at a paused move's announce Turn (ADR-015b 15b-50): the
    operations resolved before the pause (an Opportunity Attack's hit) leave
    the flier aloft without flight, so it falls there, now, on the Turn that
    narrates the hit. The fall is the sequence's operation after its
    proposals (``SequenceStart.landed``): its die is drawn on the sequence's
    own ledger with the announce Turn and applied by its checkpoint, once;
    its landing is staged with the move. Every trigger the move had not yet
    resolved lapses (a fall straight down leaves no reach). ``None`` when it
    stays up; a refusal (the Turn rolls back) where this pause can't carry
    the fall: a question its damage or die would ask (Relentless Rage, Slow
    Fall, a reroll, the Sojourner's own die), or rules it can't read."""
    from dataclasses import replace

    start = adj_result.sequence
    assert start is not None  # noqa: S101 — caller checks
    if start.fall is not None or start.continuation is None:
        return None
    fell = _fall_aloft(
        spatial,
        scene,
        movement,
        sheet,
        adj_result,
        sequence_id=start.sequence_id,
        op=len(start.proposals),
        gm_cheating=gm_cheating,
        player_rolls=player_rolls,
        backend=backend,
        shared=shared,
    )
    if isinstance(fell, _FallAsks):
        # The announce Turn's pause already asks one question.
        return _TWO_QUESTIONS
    if fell is None or isinstance(fell, str):
        return fell
    record, view, lost, steps = fell
    resolved = {
        r.reaction.trigger_id for r in adj_result.proposals if r.reaction is not None
    }
    lapsed = {t for t, _ in start.continuation.triggers} - resolved
    views = adj_result.writer_views
    at = len(views) - (bool(views) and views[-1] == start.announcement())
    return (
        adj_result.model_copy(
            update={
                "proposals": (*adj_result.proposals, record),
                "writer_views": (*views[:at], view, *views[at:]),
                "sequence": replace(
                    start,
                    landed=record,
                    steps=(*start.steps, *steps),
                    unreached=tuple(sorted({*start.unreached, *lapsed})),
                ),
            }
        ),
        lost,
    )


def _fall_aloft(
    spatial: SpatialTurnService,
    scene: Any,
    movement: MoveOutcome | None,
    sheet: TurnCharacter,
    adj_result: AdjudicationPassResult,
    *,
    sequence_id: UUID,
    op: int,
    gm_cheating: bool,
    player_rolls: bool,
    backend: DiceService,
    rolls: tuple[Any, ...] = (),
    shared: Callable[[Any, Any], None] | None = None,
    auras: Callable[[TurnCharacter, MoveOutcome], Any] | None = None,
) -> tuple[Any, Any, MoveOutcome, list[Any]] | _FallAsks | str | None:
    """#231 M2 R7 at a delivery of a paused move (ADR-015b 15b-50): the
    records this Turn narrates (*adj_result*) leave the flier aloft without
    flight where *movement* (or, with none, its place) leaves it, so it falls
    there as the sequence's operation *op*, its die drawn under that
    operation (*rolls*: those already on the ledger, served, never drawn
    again; the Sojourner's own in a player-rolled story). The record, its
    view, the move with the landing staged (``fall`` cleared) and the new
    steps; or, where the fall asks a question (the Sojourner's die, a
    reroll, Slow Fall, Relentless Rage), :class:`_FallAsks` for the caller
    to hold or refuse. ``None`` when it stays up; a refusal (the Turn rolls
    back) where it can't be decided. Before its die, the fall's guards
    (:func:`_fall_guarded`: its protections, Slow Fall's Reaction, *shared*
    landing traits) refuse as the ordinary Turn's do; *auras* scans, before
    Relentless Rage's question, a save an aura could change (its result is
    :attr:`_FallAsks.scan`)."""
    from dataclasses import replace

    from afterworlds.pipeline.rpg import rerolls
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.falls import fall_operation, relentless_asked
    from afterworlds.pipeline.rpg.models import PlayerInputRequired
    from afterworlds.pipeline.rpg.steps import SequenceDice
    from afterworlds.services.dnd5e_state.turn import with_effects

    if scene.mover is None or not spatial.aloft(scene, movement):
        return None
    mine = _own_effects(sheet, adj_result)
    after = with_effects(sheet, mine)
    dice = SequenceDice(
        backend=backend,
        sequence_id=sequence_id,
        actor=scene.mover.roller,
        player_rolls=player_rolls,
        rolls={op: list(rolls)} if rolls else {},
    )
    read = adj_result.coordination
    document = read.document if read is not None else None
    guard = _fall_guarded(
        dice, scene, lambda: after, lambda: (document, adj_result.proposals), shared
    )
    lost: MoveOutcome | str | None = None
    scan: Any = None
    try:
        rerolls.bind(dice, after, {})
        with dice.operation(op, False):
            lost = spatial.aloft_fall(
                scene,
                movement,
                after,
                _priced_mover(scene.mover, sheet, mine, scene.mover.profile.spent_ft),
                guard,
                own_die=True,  # drawn below, on the ledger, by its owner
            )
            if not isinstance(lost, MoveOutcome):
                return lost
            assert lost.fall is not None  # noqa: S101 — aloft_fall sets it
            if auras is not None and relentless_asked(lost.fall, after):
                scan = auras(after, lost)
            record, view = fall_operation(
                lost.fall,
                after,
                dice,
                gm_cheating=gm_cheating,
                coordination=document if lost.fall.encounter else None,
                records=adj_result.proposals,
            )
        record = rerolls.claim(record, dice, op)
        dice.unclaimed()
    except PlayerInputRequired as pause:
        dice.unclaimed(paused=True)
        assert isinstance(lost, MoveOutcome) and lost.fall is not None  # noqa: S101
        # Its Prone waits on the answer (Slow Fall can leave no damage), so
        # the landing is judged without it, as the ordinary Turn's is.
        if _shared_landing_held(scene, lost, sheet, adj_result):
            return _shared_landing_refused()
        return _FallAsks(
            lost.fall, pause, list(dice.new_steps), replace(lost, fall=None), scan
        )
    except AdjudicationRefusal as exc:
        return f"the fall's damage could not be adjudicated: {exc}"
    landed = adj_result.model_copy(
        update={"proposals": (*adj_result.proposals, record)}
    )
    if _shared_landing_held(scene, lost, sheet, landed):
        return _shared_landing_refused()  # before anything is committed
    return record, view, replace(lost, fall=None), list(dice.new_steps)


#: A fall's question at a pause that already asks one (#231 M2).
_TWO_QUESTIONS = (
    "the fall at this pause asks a question (a die, a save or a Reaction), and "
    "the pause already asks one"
)


@dataclass(frozen=True)
class _FallAsks:
    """#231 M2: a flight's fall at a delivery that asks the Sojourner (its
    die, a reroll, Slow Fall, Relentless Rage): the fall as staged (its die
    undrawn), the pause, the steps drawn before it, the landing (``fall``
    cleared) and the aura scan its save rests on (``None``: none)."""

    fall: Any
    pause: Any
    steps: list[Any]
    landing: MoveOutcome
    scan: Any = None


def _shared_landing_held(
    scene: Any,
    outcome: MoveOutcome,
    sheet: TurnCharacter,
    adj_result: AdjudicationPassResult,
    *,
    judged: bool = False,
) -> bool:
    """#231 M2: a flight-loss fall whose landing would owe the end-of-turn
    Prone of ``playing-the-game.md:1015`` where no turn end can judge it
    (:func:`.spatial_turn.shared_landing_owed`), judged on the sheet this
    Turn's records, the fall's included, leave.

    Where the release types the rule (C31, :func:`.shared_space.read`) the
    landing is left to the Sojourner's own turn end, which judges it on the
    map as it then stands (moved clear or not), so nothing is held. The one
    order not supported: the Sojourner's own end in these records after a
    record that changed them (what may have brought the fall). The fall then
    landed before that end, which was judged without it (the fall resolves
    after the records), so held. An end before every such record (another
    creature's turn knocks them down) leaves the landing to their next end.
    *judged*: the fall came first, on the map the records resolved on."""
    from afterworlds.pipeline.rpg import shared_space
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.spatial_turn import shared_landing_owed
    from afterworlds.services.dnd5e_state.turn import with_effects

    try:
        shared_space.read(sheet.index)
        typed = True
    except AdjudicationRefusal:
        typed = False
    records = adj_result.proposals
    ends = [
        i
        for i, r in enumerate(records)
        if shared_space.ends_turn(r)
        and r.turn_edge is not None
        and r.turn_edge.subject.kind == "character"
        and r.turn_edge.subject.subject_id == sheet.subject_id
    ]
    caused_before_end = bool(ends) and _grounded_before(sheet, records, ends[-1])
    if typed and (judged or not caused_before_end):
        return False
    after = with_effects(sheet, _own_effects(sheet, adj_result))
    prone = any(
        c.condition.value == "prone" for c in after.stored.state.conditions or ()
    )
    return shared_landing_owed(scene, outcome, after, prone)


def _mine(sheet: TurnCharacter, record: Any) -> list[SheetEffect]:
    return [
        e
        for e in record.sheet_effects
        if e.subject_kind in (None, "character")
        and e.subject_id in (None, sheet.sheet_id)
    ]


def _grounding_at(sheet: TurnCharacter, records: Sequence[Any]) -> int | None:
    """#231 M2: the first record whose effects leave the flier held up no
    longer (:func:`.spatial_turn.grounds`), or ``None`` where none is seen
    to (the rules can't be read, or it was down before the Turn)."""
    from afterworlds.pipeline.rpg.spatial_turn import grounds
    from afterworlds.services.dnd5e_state.turn import with_effects

    now = sheet
    for at, record in enumerate(() if grounds(sheet) else records):
        changed = _mine(sheet, record)
        if not changed:
            continue
        now = with_effects(now, changed)
        if grounds(now):
            return at
    return None


def _grounded_before(sheet: TurnCharacter, records: Sequence[Any], end: int) -> bool:
    """#231 M2: whether the flier came down before the record at *end* (its
    own turn end): the record that grounded it (:func:`_grounding_at`) comes
    before *end*. A record before *end* that changed it without grounding it
    (a Second Wind it hovered on after) doesn't count. Where no record is
    seen to ground it, any record before *end* that changed it counts, fail
    closed."""
    at = _grounding_at(sheet, records)
    if at is not None:
        return at < end
    return any(_mine(sheet, r) for r in records[:end])


def _fall_before_ends(
    spatial: SpatialTurnService,
    scene: Any,
    outcome: MoveOutcome,
    sheet: TurnCharacter,
    adj_result: AdjudicationPassResult,
) -> AdjudicationPassResult | str | None:
    """#231 M2 (ADR-015b 15b-50 note): a flight-loss fall that follows the
    Turn's records (R7), while turn ends (any subject's: the flier's, a
    creature's, a companion's) came after the record that grounded the flier.
    The fall happened at that record, so each such end is judged again on the
    map as it really stood then: the first run's map at that end
    (``shared_space.Scene.truth_at``, the Turn's landed moves included) with
    the flier on its landing, on the state the records before it and the
    fall leave.

    An end whose judgement is unchanged is kept as it is. Where any changed,
    the fall is put right after the grounding record and the changed ends
    replaced. That change is withheld (the refusal string, read as any move
    held on what the party can't see, 15b-55) where it can't be made
    correctly: a Prone it adds or removes that a later non-edge record
    resolved without; an effect on the flier between the grounding and the
    fall (its order with the fall is unknown); the judgement itself refusing
    on the landed map. So is any Turn where a move landed after the grounding
    moved the flier or passed through its landing (planned on the map with
    the flier aloft). ``None``: nothing to judge again (no grounding, no
    judged end after it, no map scene, a paused Turn); the landing is then
    left to :func:`_shared_landing_held`. Changes nothing itself."""
    from afterworlds.pipeline.rpg import falls

    proposals = adj_result.proposals
    mover = getattr(scene, "mover", None)
    asks = adj_result.sequence is not None  # the fall's own die or choice waits
    if asks and getattr(adj_result.sequence, "fall", None) is None:
        return None  # a Turn paused for another question: no fall resolved here
    if not asks and (not proposals or not falls.is_fall(proposals[-1])):
        return None
    if mover is None:
        return None
    records = list(proposals if asks else proposals[:-1])
    fall = None if asks else proposals[-1]
    landing = spatial.scene_after(scene, outcome).truth.token(mover.profile.token_id)
    judged = _landed_ends(
        adj_result.shared_scene,
        mover.profile.token_id,
        landing,
        sheet,
        adj_result,
        records,
        fall,
        map_id=getattr(getattr(scene, "record", None), "map_id", None),
    )
    if judged is None or isinstance(judged, str):
        return judged
    grounded, changed = judged
    if not changed:
        return None
    prone_changed = any(
        len(s.sheet_effects) != len(records[j].sheet_effects)
        for j, s in changed.items()
    )
    interposed = _interposed(sheet, records, grounded)
    if asks and not prone_changed:
        # Whether the flier lives waits on its die; no Prone turns on it
        # either way (``exempt`` alive, ``alone`` as a body): left as judged.
        return None
    if asks or (prone_changed and interposed):
        # The fall's outcome (its die waits, so whether the flier lives), or
        # its order with an effect on the flier between, isn't known.
        return _shared_landing_refused()
    for j, s in changed.items():
        records[j] = s
    views = adj_result.writer_views
    if len(views) != len(proposals) or interposed:
        # Only what the records say changed, in place: the fall stays where it
        # resolved (after an effect on the flier it can't be ordered with).
        return adj_result.model_copy(update={"proposals": (*records, fall)})
    at = grounded + 1
    fall_at = len(records)
    return adj_result.model_copy(
        update={
            "proposals": (*records[:at], fall, *records[at:]),
            "writer_views": (*views[:at], views[fall_at], *views[at:fall_at]),
        }
    )


def _interposed(sheet: TurnCharacter, records: Sequence[Any], grounded: int) -> bool:
    """An operation's effect on the flier after the grounding (not a turn
    edge's: those read no Hit Points), resolved on it before its fall, in an
    order the fall can't be put back into."""
    return any(r.turn_edge is None and _mine(sheet, r) for r in records[grounded + 1 :])


def _landed_ends(
    shared: Any,
    flier: str,
    landing: Any,
    sheet: TurnCharacter,
    adj_result: AdjudicationPassResult,
    records: Sequence[Any],
    fall: Any,
    *,
    map_id: Any,
) -> tuple[int, dict[int, Any]] | str | None:
    """#231 M2 (15b-50 note): each judged turn end in *records* (the fall
    not among them) after the record that grounded the flier, judged again on
    *shared*'s map at that end with the flier's token on *landing*, on the
    state the records before it and *fall* (``None``: not resolved yet) leave.
    ``(grounding index, changed ends by index)``; the refusal string where an
    end can't be judged correctly (see :func:`_fall_before_ends`); ``None``
    where no judged end follows the grounding. Where no record is seen to
    ground the flier, the first that changed it counts and any change
    refuses (fail closed, as :func:`_grounded_before`)."""
    from afterworlds.mapper import heights
    from afterworlds.pipeline.rpg import shared_space
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.services.dnd5e_state.turn import TurnCreature, advanced

    found = _grounding_at(sheet, records)
    certain = found is not None
    grounded = (
        found
        if found is not None
        else next((i for i, r in enumerate(records) if _mine(sheet, r)), -1)
    )
    ends = [
        j
        for j in range(grounded + 1, len(records))
        if shared_space.ends_turn(records[j]) and shared_space.judged(records[j])
    ]
    if not ends:
        return None
    if shared is None or landing is None:
        # Judged on a map this can't rebuild, or a flier with no token left.
        logger.warning("a turn end after a flier's grounding has no landed map")
        return _shared_landing_refused()
    for i, plan in shared.landed(records):
        if i <= grounded:
            continue
        # A move after the grounding was planned with the flier aloft.
        if plan.token_id == flier or any(
            flier
            in {
                t.token_id
                for t in heights.sharing_space(
                    _on_landing(plan.after.truth, flier, landing),
                    _at(plan.after.truth, plan.token_id, square),
                )
            }
            # Its own first square is where it started, not a square entered.
            for square in plan.outcome.travelled[1:]
        ):
            return _shared_landing_refused()
    subjects = {
        (
            "creature" if isinstance(s, TurnCreature) else "character",
            str(s.subject_id),
        ): s
        for s in adj_result.subjects
    }
    stored = adj_result.coordination
    known = {
        **shared_space.remembered(
            [
                *(() if stored is None else stored.document.sizes),
                *(s for r in records for s in r.bystander_sizes),
            ],
            map_id,
            shared.base,
        ),
        **shared.known,
    }
    work = list(records)
    changed: dict[int, Any] = {}
    for j in ends:
        now, around = advanced(
            sheet,
            subjects,
            tuple(
                e
                for r in (
                    *work[: grounded + 1],
                    *(() if fall is None else (fall,)),
                    *work[grounded + 1 : j],
                )
                for e in r.sheet_effects
            ),
        )
        actual = _on_landing(shared.truth_at(j, records), flier, landing)
        try:
            settled = shared_space.settle(
                shared_space.unjudged(records[j]), actual, now, around, known=known
            )
        except AdjudicationRefusal as exc:
            logger.warning("a turn end after a flier's grounding was held: %s", exc)
            return _shared_landing_refused()
        before = json.loads(records[j].modifiers_json)[shared_space.COMPONENT]
        if json.loads(settled.modifiers_json)[shared_space.COMPONENT] == before:
            continue  # the landing changes nothing at this end
        if not certain or (
            len(settled.sheet_effects) != len(records[j].sheet_effects)
            and any(r.turn_edge is None for r in records[j + 1 :])
        ):
            # Where it fell isn't known, or a later record read the old Prone.
            return _shared_landing_refused()
        work[j] = changed[j] = settled
    return grounded, changed


def _on_landing(truth: Any, flier: str, landing: Any) -> Any:
    """*truth* with the flier's token where its fall landed it."""
    return truth.model_copy(
        update={
            "tokens": tuple(landing if t.token_id == flier else t for t in truth.tokens)
        }
    )


def _at(truth: Any, token_id: str, square: Any) -> Any:
    """*token_id*'s token on *truth*, standing on *square*."""
    token = truth.token(token_id)
    assert token is not None  # noqa: S101 - the plan's own mover
    return token.model_copy(update={"square": square})


def _serialize_adj_views(
    adj_result: AdjudicationPassResult, *, pending: str | None = None
) -> str:
    """Serialize adjudication writer views for the pass-forward ledger.

    Produces a JSON string that the Writer pass reads from the ledger key
    ``"rpg_adjudication"``.  The ``pending_player_roll_instruction`` field is
    set only when the turn starts an action-resolution sequence, or delivers
    a later pause of one (*pending*, issue #211 M2b3), so the Writer asks the
    Sojourner for what it needs (their roll or decision) and narrates no
    result of it (CRD Issue 15b).
    """
    views_data = [json.loads(v.model_dump_json()) for v in adj_result.writer_views]
    pending_instruction: str | None = pending
    if adj_result.sequence is not None:
        # The pause's own announcement: an interrupted move narrates what it
        # resolved before it (ADR-015b 15b-50), so it is not the first view.
        announced = adj_result.sequence.announcement()
        pending_instruction = announced.player_facing_summary
    return json.dumps(
        {"views": views_data, "pending_player_roll_instruction": pending_instruction},
        sort_keys=True,
    )


def _default_mode_resolver(
    session_factory: Callable[[], Session],
) -> ModeResolver:
    """Default mode resolver: SQLite lookup against the stories table."""
    from afterworlds.persistence.orm.story import StoryORM

    def resolve(story_id: UUID) -> StoryMode:
        session = session_factory()
        try:
            row = session.get(StoryORM, str(story_id))
            if row is None:
                raise LookupError(f"story {story_id} not found")
            return StoryMode(row.mode)
        finally:
            session.close()

    return resolve
