"""Backend-owned API view models — Binding Decision 9.

All DTOs: Pydantic, ``extra="forbid"``, ``schema_version: Literal[1]``, str
enums, no ORM rows. These are a deliberate, versioned contract distinct from
internal service/domain models.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    Field,
    SecretStr,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

from afterworlds.api.errors import ApiErrorCode
from afterworlds.entitlement.enums import HostedUnavailableReason, RuntimeAccessPath
from afterworlds.mapper.views import MAX_ROUTE_SQUARES
from afterworlds.models.enums import (
    BranchCountRange,
    BranchingCadence,
    CritiqueIntensity,
    DiceHandling,
    IntentType,
    InteractionRejectionReason,
    InteractionStyle,
    LengthPreference,
    RpgSessionType,
    RpgTone,
    StoryMode,
    StyleDensity,
    WritingForm,
)
from afterworlds.models.rpg import ActionResolutionAdvanceResult, RpgVisibleState
from afterworlds.pipeline.branching.models import BranchingVisibleState
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.provider.credentials import ValidationStatus
from afterworlds.pipeline.writing.models import WritingVisibleState
from afterworlds.services.dnd5e_state.validation import BaseArmorClassChoice


class StoryPlayStatus(StrEnum):
    """API-facing setup/play status, shared shape across all three modes."""

    SETUP = "setup"
    IN_PLAY = "in_play"


class HealthResponse(BaseModel):
    model_config = {"extra": "forbid"}

    status: Literal["ok"]
    db_reachable: bool
    schema_version: Literal[1] = 1


class StoryListItemDTO(BaseModel):
    model_config = {"extra": "forbid"}

    story_id: UUID
    title: str
    mode: StoryMode
    status: StoryPlayStatus
    updated_at: datetime
    schema_version: Literal[1] = 1


class StoryListResponse(BaseModel):
    model_config = {"extra": "forbid"}

    stories: list[StoryListItemDTO]
    schema_version: Literal[1] = 1


class StoryDetailDTO(BaseModel):
    model_config = {"extra": "forbid"}

    story_id: UUID
    title: str
    mode: StoryMode
    status: StoryPlayStatus
    created_at: datetime
    updated_at: datetime
    schema_version: Literal[1] = 1


class CreateStoryRequest(BaseModel):
    model_config = {"extra": "forbid"}

    title: str
    mode: StoryMode
    # RPG only; ignored for other modes. No default per-mode business
    # meaning is inferred here -- this is presentation-form input only.
    character_name: str | None = None
    schema_version: Literal[1] = 1


class MovePathDTO(BaseModel):
    """A route the Sojourner drew on the scene view (issue #211): the squares
    from the mover's square to the end, by label (``"B5"``), and the
    ``view_hash`` of the view it was drawn on."""

    model_config = {"extra": "forbid"}

    squares: list[Annotated[str, Field(pattern=r"^[A-Z]{1,2}[1-9][0-9]{0,2}$")]] = (
        Field(min_length=2, max_length=MAX_ROUTE_SQUARES)
    )
    #: How high the character is at each square, in feet: which surface of a
    #: square that has two, or a line through the air. Left out for a line on
    #: foot that climbs nothing.
    z_ft: list[Annotated[StrictInt, Field(ge=-10_000, le=10_000)]] | None = None
    dash: StrictBool = False
    disengage: StrictBool = False
    view_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    #: #231 M2: the token of a creature the character grapples, dragged
    #: along this route (each foot then costs extra); the Sojourner's choice.
    drag: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    schema_version: Literal[1] = 1

    @model_validator(mode="after")
    def _a_height_for_each_square(self) -> MovePathDTO:
        if self.z_ft is not None and len(self.z_ft) != len(self.squares):
            raise ValueError("a route gives a height for each of its squares")
        return self


class TurnSubmissionRequest(BaseModel):
    model_config = {"extra": "forbid"}

    user_input: str
    #: Issue #211: a drawn route; it wins over a destination in the words.
    move_path: MovePathDTO | None = None
    #: CRD Issue 15d: the play view's explicit request that this Turn only
    #: settle the sheet correction waiting for the GameMaster. The server
    #: checks the hold and supplies the words; it never waives a cost.
    sheet_correction: StrictBool = False
    schema_version: Literal[1] = 1


class SceneAllowanceDTO(BaseModel):
    """The mover's reachable squares, their cost in feet and the route each
    was priced on, from player-visible facts only."""

    model_config = {"extra": "forbid"}

    token_id: str
    speed_ft: int
    dash_ft: int
    costs: dict[str, int]
    warnings: dict[str, str]
    routes: dict[str, list[str]]
    #: A Branching story's allowance: nothing is priced or spent, the story
    #: judges how far a move gets, and costs are drawn distances only.
    judged: bool = False
    #: Whether a route may be drawn through the air, with heights.
    flying: bool = False
    schema_version: Literal[1] = 1


class SceneViewResponse(BaseModel):
    """GET .../scene (issue #211): the player view of the active scene. The
    snapshot never holds what the party doesn't know; opening it changes
    nothing."""

    model_config = {"extra": "forbid"}

    map_id: str
    label: str
    revision: int
    viewer: str
    view_hash: str
    snapshot: dict[str, Any]
    allowance: SceneAllowanceDTO | None = None
    schema_version: Literal[1] = 1


class ProviderRefusalSummaryDTO(BaseModel):
    """Advisory only -- never authoritative policy (mirrors ProviderRefusal).

    Deliberately excludes ``raw_response_excerpt``, ``pass_identifier``, and
    ``refusal_category``: internal routing/audit detail, not a client
    contract (Binding Decision 9).
    """

    model_config = {"extra": "forbid"}

    provider: str
    coarse_reason: str | None = None
    schema_version: Literal[1] = 1


class TurnSubmissionResponse(BaseModel):
    """The turn-submission envelope (Binding Decisions 3, 6, 10, 11)."""

    model_config = {"extra": "forbid"}

    disposition: PipelineDisposition
    turn_id: UUID | None
    delivered_output: str | None = None
    stable_prefix_cache_warmed: bool = False
    interaction_rejection_reason: InteractionRejectionReason | None = None
    interaction_rejection_message: str | None = None
    pipeline_error_summary: str | None = None
    provider_refusal: ProviderRefusalSummaryDTO | None = None
    pending_roll_redirect_message: str | None = None
    settlement_warning: str | None = None
    # Refreshed visible-state for the story's mode: one fetch in the same
    # session/transaction as the turn, before commit -- avoids a client-side
    # read race after this turn's writes land. None whenever the owning mode
    # service has nothing to report yet (e.g. setup not started).
    visible_state: (
        RpgVisibleState | BranchingVisibleState | WritingVisibleState | None
    ) = None
    schema_version: Literal[1] = 1


class RpgSetupRequest(BaseModel):
    """RPG play-config form fields. Conversational setup (character creation,
    world-building) goes through ordinary turn submission, not this route --
    Issue 15's own pipeline owns setup_phase/play_status progression."""

    model_config = {"extra": "forbid"}

    mode: Literal["rpg"]
    dice_handling: DiceHandling | None = None
    gm_cheating: bool | None = None
    tone: RpgTone | None = None
    session_type: RpgSessionType | None = None
    genre_flavor: str | None = None
    house_rules: str | None = None
    acceptable_content: str | None = None
    #: ADR-015c: required while the story is in RPG setup -- the configuration
    #: revision the edited form was based on; a stale one is a 409.
    expected_configuration_revision: StrictInt | None = None
    schema_version: Literal[1] = 1


class BranchingSetupRequest(BaseModel):
    """Branching structured setup fields. The confirmation pass itself is an
    ordinary DELIVERED turn (ADR-016 Decision 3) -- submit it via
    POST .../turns after this call, not through this route."""

    model_config = {"extra": "forbid"}

    mode: Literal["branching"]
    interaction_style: InteractionStyle | None = None
    branching_cadence: BranchingCadence | None = None
    branch_count_range: BranchCountRange | None = None
    length_preference: LengthPreference | None = None
    clear_branch_count_range: bool = False
    schema_version: Literal[1] = 1


class WritingSetupRequest(BaseModel):
    """Writing setup fields. ``persona_id`` is required -- no default persona.

    ``dialogue_narration_ratio`` and ``beat_constraints`` are validated here
    to match ``WritingSessionState``'s own validators (P2 remediation, PR
    #126 review round 4): ``apply_writing_config_update`` assumes its caller
    already validated these -- true for its one production caller
    (``WritingConfigUpdate``, the OOC extractor's DTO), but this route calls
    it directly with unvalidated client input. Without this, an out-of-range
    ratio or a blank beat constraint would flush to the row, then the
    immediately-following ``build_visible_state`` re-read would raise while
    reconstructing ``WritingSessionState``, turning a client validation
    problem into an internal 500 instead of a typed 422.
    """

    model_config = {"extra": "forbid"}

    mode: Literal["writing"]
    persona_id: str
    # Required and nonblank (PR #126 review round 5, owner decision): the
    # server can only legitimately promote play_status to IN_PLAY -- the
    # signal turns.py uses to derive server-owned Writing turn provenance --
    # once WritingSessionState's own IN_PLAY invariant (nonblank persona_id
    # AND nonblank specific_goals) is genuinely satisfied. specific_goals is
    # user-facing content (injected into the model prompt and rendered in
    # the visible-state sidebar), so it must come from the Sojourner, not a
    # server-synthesized placeholder.
    specific_goals: str
    critique_intensity: CritiqueIntensity | None = None
    form: WritingForm | None = None
    form_other: str | None = None
    tense: str | None = None
    pov: str | None = None
    style_density: StyleDensity | None = None
    dialogue_narration_ratio: Annotated[int, Field(ge=0, le=100)] | None = None
    genre_conventions: str | None = None
    acceptable_content: str | None = None
    beat_constraints: list[str] | None = None
    schema_version: Literal[1] = 1

    @field_validator("specific_goals")
    @classmethod
    def _specific_goals_nonblank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("specific_goals must not be blank")
        return v

    @field_validator("beat_constraints")
    @classmethod
    def _beat_constraints_nonblank(cls, v: list[str] | None) -> list[str] | None:
        if v is not None:
            for constraint in v:
                if not constraint.strip():
                    raise ValueError("beat_constraints must not contain empty strings")
        return v


SetupRequest = Annotated[
    RpgSetupRequest | BranchingSetupRequest | WritingSetupRequest,
    Field(discriminator="mode"),
]


class BeginStoryResponse(BaseModel):
    """``POST .../begin`` (ADR-016b). ``started``: the opening was delivered
    (``turn`` carries it). ``not_started``: the opening failed typed and the
    story stays ready to begin (``turn`` carries the disposition, never
    candidate prose). ``already_started``: a no-op -- no provider call, Turn
    or deduction -- with the current persisted visible state."""

    model_config = {"extra": "forbid"}

    outcome: Literal["started", "not_started", "already_started"]
    turn: TurnSubmissionResponse | None = None
    visible_state: (
        RpgVisibleState | BranchingVisibleState | WritingVisibleState | None
    ) = None
    schema_version: Literal[1] = 1


class SetupResponse(BaseModel):
    model_config = {"extra": "forbid"}

    visible_state: (
        RpgVisibleState | BranchingVisibleState | WritingVisibleState | None
    ) = None
    schema_version: Literal[1] = 1


class RpgSetupStateDTO(BaseModel):
    """Currently-persisted RPG setup/config fields (PR #126 review round 5,
    P2). Unlike ``RpgSetupRequest``, every field is optional -- this reflects
    whatever has been saved so far, which may be partial or (for a brand-new
    story) all-default. Read-only mirror of ``RpgSetupRequest``'s field set;
    not a general character-sheet or setup-progress surface.
    """

    model_config = {"extra": "forbid"}

    mode: Literal["rpg"]
    dice_handling: DiceHandling | None = None
    gm_cheating: bool | None = None
    tone: RpgTone | None = None
    session_type: RpgSessionType | None = None
    genre_flavor: str | None = None
    house_rules: str | None = None
    acceptable_content: str | None = None
    schema_version: Literal[1] = 1


class BranchingSetupStateDTO(BaseModel):
    """Currently-persisted Branching setup/config fields. Branching already
    bypasses SetupForm on reload once persisted visible state exists
    (StoryView's ``structuredSetupPersisted``), so no frontend hydration
    consumes this today -- included for GET .../setup symmetry across modes.
    """

    model_config = {"extra": "forbid"}

    mode: Literal["branching"]
    interaction_style: InteractionStyle | None = None
    branching_cadence: BranchingCadence | None = None
    branch_count_range: BranchCountRange | None = None
    length_preference: LengthPreference | None = None
    schema_version: Literal[1] = 1


class WritingSetupStateDTO(BaseModel):
    """Currently-persisted Writing setup/config fields. Writing already
    bypasses SetupForm on reload once persisted visible state exists
    (StoryView's ``structuredSetupPersisted``), so no frontend hydration
    consumes this today -- included for GET .../setup symmetry across modes.
    Unlike ``WritingSetupRequest``, ``persona_id``/``specific_goals`` are
    optional here since setup may not have completed yet.
    """

    model_config = {"extra": "forbid"}

    mode: Literal["writing"]
    persona_id: str | None = None
    critique_intensity: CritiqueIntensity | None = None
    form: WritingForm | None = None
    form_other: str | None = None
    tense: str | None = None
    pov: str | None = None
    style_density: StyleDensity | None = None
    dialogue_narration_ratio: int | None = None
    genre_conventions: str | None = None
    specific_goals: str | None = None
    acceptable_content: str | None = None
    beat_constraints: list[str] | None = None
    schema_version: Literal[1] = 1


class SetupStateResponse(BaseModel):
    """Response for ``GET /api/stories/{story_id}/setup`` (PR #126 review
    round 5, P2): lets a setup form hydrate its initial state from what is
    already persisted, instead of always starting from hardcoded defaults
    and silently overwriting a prior save on the next submit.
    """

    model_config = {"extra": "forbid"}

    setup_state: (
        RpgSetupStateDTO | BranchingSetupStateDTO | WritingSetupStateDTO | None
    ) = None
    schema_version: Literal[1] = 1


class VisibleStateResponse(BaseModel):
    model_config = {"extra": "forbid"}

    visible_state: (
        RpgVisibleState | BranchingVisibleState | WritingVisibleState | None
    ) = None
    schema_version: Literal[1] = 1


class PersonaDTO(BaseModel):
    model_config = {"extra": "forbid"}

    persona_id: str
    display_name: str
    orientation: str
    ui_short_description: str
    ui_long_description: str
    demeanor_tags: list[str]
    signature_move: str
    schema_version: Literal[1] = 1


class PersonaGalleryResponse(BaseModel):
    model_config = {"extra": "forbid"}

    mentors: list[PersonaDTO]
    peers: list[PersonaDTO]
    schema_version: Literal[1] = 1


class PendingInteractionResponse(BaseModel):
    """The story's RPG pending interaction (CRD Issue 15b, 15b-31): ``None``
    with no unresolved action sequence, else its player view -- a pending
    roll (adjustment options ride on it), a pending decision, or
    ``ready_for_narration``, whose affordance is the resume route. Player
    views only (15b-17): no stored snapshot or backend reference."""

    model_config = {"extra": "forbid"}

    interaction: ActionResolutionAdvanceResult | None = None
    schema_version: Literal[1] = 1


class RollAdjustmentRequest(BaseModel):
    """Apply one parameterless adjustment option of the pending roll
    (15b-9, 15b-10). Exact integers only, as for roll submissions."""

    model_config = {"extra": "forbid"}

    pending_roll_request_id: UUID
    expected_instruction_revision: StrictInt
    option_id: str
    schema_version: Literal[1] = 1


class TranscriptTurnDTO(BaseModel):
    model_config = {"extra": "forbid"}

    turn_id: UUID
    user_input: str
    assistant_output: str
    timestamp: datetime
    intent_classification: IntentType
    schema_version: Literal[1] = 1


class TranscriptResponse(BaseModel):
    model_config = {"extra": "forbid"}

    turns: list[TranscriptTurnDTO]
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# CRD Issue 20: account (billing/Cloud Services) and BYOK settings
# ---------------------------------------------------------------------------


class CloudServicesStatus(StrEnum):
    ACTIVE = "active"
    LAPSED = "lapsed"
    NOT_ACTIVATED = "not_activated"


class ByokProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"


class HostedCreditsDTO(BaseModel):
    """Authoritative hosted balances as exact decimal strings (four places).

    ``None`` = no hosted plan was ever activated; ``"0.0000"`` = depleted;
    negative values are shown as recorded, never clamped. Inactive hosted
    access keeps its balances (``hosted_unavailable_reason`` says why turns
    are unavailable).
    """

    model_config = {"extra": "forbid"}

    included: str | None
    top_up: str | None
    total: str | None
    hosted_turn_available: bool
    hosted_unavailable_reason: HostedUnavailableReason | None
    schema_version: Literal[1] = 1


class ByokProviderStateDTO(BaseModel):
    """Non-secret per-provider state; no key material or fragment of it.

    ``credential_present`` is None when the credential store could not be
    read (unknown, not absent). ``enabled``/``validation_status`` are None
    when no credential metadata exists for the provider.
    """

    model_config = {"extra": "forbid"}

    provider: ByokProvider
    credential_present: bool | None
    enabled: bool | None
    validation_status: ValidationStatus | None
    last_validated_at: datetime | None
    schema_version: Literal[1] = 1


class ByokReadinessSource(StrEnum):
    """Where ``byok_ready`` comes from (prerequisite #205 §3).

    ``local_device``: this installation's own credential store. A remote
    deployment never reads a device: ``unavailable_remotely`` means local
    readiness is unknown here, not absent, and ``byok_ready`` is then None.
    """

    LOCAL_DEVICE = "local_device"
    UNAVAILABLE_REMOTELY = "unavailable_remotely"


class ByokStatusDTO(BaseModel):
    """``byok_ready`` is the shared resolver/readiness predicate; None when
    that probe failed (a turn then treats BYOK as not runnable) or when
    ``readiness_source`` is ``unavailable_remotely``."""

    model_config = {"extra": "forbid"}

    license_active: bool
    credential_store_writable: bool
    providers: list[ByokProviderStateDTO]
    openrouter_model: str | None
    byok_ready: bool | None
    readiness_source: ByokReadinessSource = ByokReadinessSource.LOCAL_DEVICE
    schema_version: Literal[1] = 1


class AccountStatusResponse(BaseModel):
    """Authoritative account view (CRD Issue 20).

    ``selected_access_path`` is what the server would select for a turn
    started now (None = blocked with ``blocked_error_code``). The three
    ``*_available`` flags are fixed False: numeric usage estimates await
    calibration, and purchasing/trial enrollment belong to CRD Issue 23.
    """

    model_config = {"extra": "forbid"}

    credits: HostedCreditsDTO
    cloud_services: CloudServicesStatus
    byok: ByokStatusDTO
    selected_access_path: RuntimeAccessPath | None
    blocked_error_code: ApiErrorCode | None
    usage_estimate_available: Literal[False] = False
    purchase_available: Literal[False] = False
    trial_enrollment_available: Literal[False] = False
    refreshed_at: datetime
    schema_version: Literal[1] = 1


class CredentialWriteRequest(BaseModel):
    """Raw key, transient: handed to the credential store, never echoed."""

    model_config = {"extra": "forbid"}

    api_key: SecretStr = Field(min_length=1, max_length=512)
    schema_version: Literal[1] = 1


class ProviderEnabledRequest(BaseModel):
    model_config = {"extra": "forbid"}

    enabled: StrictBool
    schema_version: Literal[1] = 1


class OpenRouterModelRequest(BaseModel):
    """``None`` clears the model (OpenRouter is then not runnable)."""

    model_config = {"extra": "forbid"}

    model_identifier: str | None = Field(max_length=256)
    schema_version: Literal[1] = 1


class CredentialValidationRequest(BaseModel):
    """Validation contacts the provider and may incur provider usage; the
    client must acknowledge that explicitly."""

    model_config = {"extra": "forbid"}

    acknowledge_provider_contact: Literal[True]
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# RPG product startup (ADR-015c)
# ---------------------------------------------------------------------------


class RpgRulesPackageOptionDTO(BaseModel):
    model_config = {"extra": "forbid"}

    package_uuid: UUID
    name: str
    system: str
    version: str
    schema_version: Literal[1] = 1


class RpgWorldTargetDTO(BaseModel):
    model_config = {"extra": "forbid"}

    turn_id: UUID
    world_revision: int
    understanding: str
    schema_version: Literal[1] = 1


class RpgSheetRowDTO(BaseModel):
    """One readable line of a candidate sheet (display only)."""

    model_config = {"extra": "forbid"}

    label: str
    value: str
    schema_version: Literal[1] = 1


class RpgCharacterCandidateDTO(BaseModel):
    """The reviewable, unaccepted candidate. ``problems`` empty means it can
    be accepted; chat prose is never the authoritative sheet."""

    model_config = {"extra": "forbid"}

    revision: int
    path: Literal["gm_led", "completed_sheet"]
    sheet: list[RpgSheetRowDTO]
    unresolved: list[str]
    problems: list[str]
    #: Shown before Accept and not blocking it: a choice that repeats a
    #: proficiency another source gives, to keep or choose again.
    notes: list[str] = Field(default_factory=list)
    #: The standing preferences the candidate's features are gained with,
    #: which the Sojourner sets on Accept (#231): Primal Knowledge's skills
    #: that may use Strength in hidden checks, and whether Persistent Rage's
    #: hidden-Initiative preference is offered.
    primal_strength_options: list[str] = Field(default_factory=list)
    persistent_rage_preference_offered: bool = False
    #: Whether Heroic Inspiration's hidden-roll preference is offered
    #: (Resourceful gained, the reroll typed).
    heroic_inspiration_preference_offered: bool = False
    #: Whether Relentless Endurance's hidden-drop preference is offered (an
    #: Orc, the trait typed).
    relentless_endurance_preference_offered: bool = False
    #: Whether Heroic Warrior's hidden-turn preference is offered (gained,
    #: its turn-start gain typed).
    heroic_warrior_preference_offered: bool = False
    #: Whether Sneak Attack's hidden-hit preference is offered (gained and
    #: typed, #231 M2), sent as ``sneak_attack_hidden_hit``.
    sneak_attack_preference_offered: bool = False
    #: Whether Uncanny Metabolism's hidden-Initiative preference is offered
    #: (gained and typed, #231 M2), sent as
    #: ``uncanny_metabolism_hidden_initiative``.
    uncanny_metabolism_preference_offered: bool = False
    #: Whether Tactical Mind's hidden failed-check preference is offered
    #: (gained and typed, #231 M2), sent as ``tactical_mind_hidden_fail``.
    tactical_mind_preference_offered: bool = False
    #: Whether Alert's hidden-Initiative swap preference is offered (held and
    #: typed, #231 M2), sent as ``alert_hidden_initiative``.
    alert_preference_offered: bool = False
    #: Whether Savage Attacker's hidden-hit preference is offered (held and
    #: typed, #231 M2), sent as ``savage_attacker_hidden_hit``.
    savage_attacker_preference_offered: bool = False
    #: Only One Base AC: where the candidate's base Armor Class calculations
    #: give different results, the ones the Sojourner chooses between on
    #: Accept (sent as ``base_armor_class``, then required); empty otherwise.
    base_armor_class_options: list[BaseArmorClassChoice] = Field(default_factory=list)
    #: Origin choices the candidate leaves unmade that decide its Speed or
    #: resistances (#231 AC2): the Sojourner picks one value of each through
    #: ``origin-choice``, which records it as a new candidate revision.
    origin_choices: list[RpgGrantChoiceDTO] = Field(default_factory=list)
    schema_version: Literal[1] = 1


class RpgChooseOriginRequest(BaseModel):
    """The Sojourner's own origin picks (option keys of the candidate's
    ``origin_choices``), against the displayed candidate revision."""

    model_config = {"extra": "forbid"}

    expected_candidate_revision: StrictInt
    choose: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        min_length=1, max_length=5
    )
    schema_version: Literal[1] = 1


class RpgSetupConfigurationDTO(BaseModel):
    model_config = {"extra": "forbid"}

    dice_handling: DiceHandling
    gm_cheating: bool
    tone: RpgTone
    session_type: RpgSessionType
    genre_flavor: str | None = None
    house_rules: str | None = None
    acceptable_content: str | None = None
    schema_version: Literal[1] = 1


class RpgSetupViewDTO(BaseModel):
    """Authoritative RPG pre-play progress, restored on every reload."""

    model_config = {"extra": "forbid"}

    phase: Literal[
        "world_setup", "character_creation", "play_configuration", "complete"
    ]
    play_status: Literal["setup", "in_play"]
    world_revision: int
    world_target: RpgWorldTargetDTO | None
    packages: list[RpgRulesPackageOptionDTO]
    selected_package_uuid: UUID | None
    candidate: RpgCharacterCandidateDTO | None
    character_accepted: bool
    configuration: RpgSetupConfigurationDTO
    configuration_revision: int = 0
    configuration_target: RpgConfigurationTargetDTO | None = None
    schema_version: Literal[1] = 1


class RpgConfirmWorldRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_world_revision: StrictInt
    schema_version: Literal[1] = 1


class RpgSelectRulesPackageRequest(BaseModel):
    model_config = {"extra": "forbid"}

    package_uuid: UUID
    schema_version: Literal[1] = 1


class RpgAcceptCharacterRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_candidate_revision: StrictInt
    #: The Sojourner's own standing preferences for features the character
    #: gains (#231), of the candidate's offers; omitted: none set, and
    #: Persistent Rage's regain saved for later.
    primal_strength: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=10
    )
    persistent_rage_hidden_initiative: Literal["regain_expended_uses"] | None = None
    #: Omitted: Heroic Inspiration is saved on hidden rolls.
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    #: Omitted: Relentless Endurance is saved on a hidden drop to 0.
    relentless_endurance_hidden_drop: Literal["use"] | None = None
    #: Omitted: Heroic Warrior's Heroic Inspiration is taken as a hidden turn
    #: begins.
    heroic_warrior_hidden_turn: Literal["decline"] | None = None
    #: Omitted: Sneak Attack is not dealt on a hidden eligible hit (#231 M2).
    sneak_attack_hidden_hit: Literal["apply"] | None = None
    #: Omitted: Uncanny Metabolism is saved on a hidden Initiative (#231 M2).
    uncanny_metabolism_hidden_initiative: Literal["use"] | None = None
    #: Omitted: Tactical Mind keeps Second Wind on a hidden failed ability
    #: check; ``spend`` spends it there (#231 M2).
    tactical_mind_hidden_fail: Literal["spend"] | None = None
    #: Omitted: on a hidden Initiative the hero neither makes nor agrees to
    #: an Alert swap (#231 M2).
    alert_hidden_initiative: Literal["take_higher"] | None = None
    #: Omitted: Savage Attacker is not used on a hidden weapon hit; ``use``
    #: rolls the damage dice twice and uses the higher (#231 M2).
    savage_attacker_hidden_hit: Literal["use"] | None = None
    #: The Sojourner's base Armor Class, one of the candidate's
    #: ``base_armor_class_options``: required when it offers any.
    base_armor_class: BaseArmorClassChoice | None = None
    schema_version: Literal[1] = 1


class RpgConfigurationTargetDTO(BaseModel):
    """What the GM's delivered summary presented for confirmation."""

    model_config = {"extra": "forbid"}

    turn_id: UUID
    configuration_revision: int
    configuration: RpgSetupConfigurationDTO
    summary: str
    schema_version: Literal[1] = 1


class RpgCompleteSetupRequest(BaseModel):
    """Confirm the configuration the GM summarized, at its revision."""

    model_config = {"extra": "forbid"}

    expected_configuration_revision: StrictInt
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# RPG sheet review and repair in play (CRD Issue 15d, AC2)
# ---------------------------------------------------------------------------


class RpgSheetProblemDTO(BaseModel):
    """Why the stored Hit Point maximum is illegal or not established."""

    model_config = {"extra": "forbid"}

    code: str
    path: str
    detail: str
    schema_version: Literal[1] = 1


class RpgHitPointAskDTO(BaseModel):
    """The evidence one level needs. ``die`` is null for the level that takes
    the class's level 1 amount."""

    model_config = {"extra": "forbid"}

    level: int
    class_record_key: str
    die: str | None
    fixed_allowed: bool
    schema_version: Literal[1] = 1


class RpgLevelOrderAskDTO(BaseModel):
    """A class the sheet holds and how many of its levels the recorded level
    order must name (a sheet recording no order)."""

    model_config = {"extra": "forbid"}

    class_record_key: str
    levels: int
    schema_version: Literal[1] = 1


class RpgSheetRepairProposalDTO(BaseModel):
    """What a repair changes. No other field of the sheet moves."""

    model_config = {"extra": "forbid"}

    maximum_from: int
    maximum_to: int
    current_from: int
    current_to: int
    #: A recorded reduction of the maximum (0 when none), which the repair
    #: keeps: current Hit Points are capped at ``maximum_to`` less this.
    maximum_reduction: int
    #: The reduction would leave no maximum, so confirming changes nothing
    #: and sends the correction to the GameMaster, who verifies the reduction
    #: in the story's next turn. ``current_to`` is then ``current_from``.
    held: bool = False
    #: Proficiencies and training put right by the same repair: what the
    #: sheet's own sources determine (a lost source restored, a missing fixed
    #: grant added), and the player's named picks and removals.
    grants: list[str] = Field(default_factory=list)
    #: A pick another source already gives: legal, both kept, counted once.
    #: Shown before confirming; the player may keep it or pick another.
    warnings: list[str] = Field(default_factory=list)
    #: What a picked subclass's features have the character choose or learn
    #: that the sheet does not record yet: named, never recorded.
    unrecorded: list[str] = Field(default_factory=list)
    schema_version: Literal[1] = 1


class RpgGrantOptionDTO(BaseModel):
    """One legal pick. ``key`` names it in a repair request."""

    model_config = {"extra": "forbid"}

    key: str
    label: str
    #: Another source already gives this value (legal; counted once).
    overlap: str | None = None
    schema_version: Literal[1] = 1


class RpgGrantChoiceDTO(BaseModel):
    """A choice not fully made: its source, picks left, and legal picks."""

    model_config = {"extra": "forbid"}

    source: str
    kind: str
    remaining: int
    options: list[RpgGrantOptionDTO]
    schema_version: Literal[1] = 1


class RpgGrantFindingDTO(BaseModel):
    """A recorded grant no held source entitles. ``key`` names it in a
    repair request's removals, when ``removable``."""

    model_config = {"extra": "forbid"}

    key: str
    label: str
    problem: str
    #: What would establish it as held; the sheet records none of it.
    evidence: str
    removable: bool
    schema_version: Literal[1] = 1


class RpgGrantExchangeDTO(BaseModel):
    """An earlier choice's skill pick (``key``) that may move in the Owner's
    exchange when the character holds every skill Primal Knowledge offers:
    to Primal Knowledge itself (``first``), or into the choice another
    offered pick leaves (that pick's ``then`` lists it). The choice it
    leaves (``choice``) then takes one of ``replacements`` (new skills) or
    one of the picks keyed in ``then``; a chain changes each choice once."""

    model_config = {"extra": "forbid"}

    key: str
    label: str
    choice: str
    first: bool
    then: list[str]
    replacements: list[RpgGrantOptionDTO]
    schema_version: Literal[1] = 1


class RpgExchangeRequestDTO(BaseModel):
    """One offered chain, by the keys offered: the pick moved to Primal
    Knowledge (``relinquish``), each pick moved into the choice the one
    before it leaves (``chain``, in order; empty for a single move), and the
    new skill the last one's choice takes (``replacement``)."""

    model_config = {"extra": "forbid"}

    relinquish: str = Field(min_length=1, max_length=2000)
    chain: list[Annotated[str, Field(min_length=1, max_length=2000)]] = Field(
        default_factory=list, max_length=20
    )
    replacement: str = Field(min_length=1, max_length=2000)
    schema_version: Literal[1] = 1


class RpgSpecializationOptionDTO(BaseModel):
    """A narrower domain offered for Primal Knowledge (Owner ruling C): sent
    back, as offered, as a request's ``specialization``."""

    model_config = {"extra": "forbid"}

    skill: str
    domain: str
    schema_version: Literal[1] = 1


class RpgSpecializationRequestDTO(BaseModel):
    """Primal Knowledge with no new skill and no exchange (Owner ruling C):
    one offered ``skill`` and ``domain``, or ``forgo``. It changes no number:
    the GameMaster grants its deeper knowledge in play."""

    model_config = {"extra": "forbid"}

    skill: str | None = Field(default=None, min_length=1, max_length=40)
    domain: str | None = Field(default=None, min_length=1, max_length=60)
    forgo: StrictBool = False
    schema_version: Literal[1] = 1

    @model_validator(mode="after")
    def one_answer(self) -> RpgSpecializationRequestDTO:
        # Never read an incomplete or mixed answer as forgoing.
        if self.forgo != (self.skill is None and self.domain is None) or (
            (self.skill is None) != (self.domain is None)
        ):
            raise ValueError("send an offered skill and domain, or forgo alone")
        return self


class RpgLevelOfferDTO(BaseModel):
    """The next level in one class held, or a first level in another
    class (``class_level`` 1). With ``refusal`` it cannot be gained here,
    and the sentence says why."""

    model_config = {"extra": "forbid"}

    class_record_key: str
    class_level: int
    die: str | None
    fixed_allowed: bool
    #: Who rolls the Hit Point Die: the server (``ai_rolls``), or the player
    #: against a stored request (``player_rolls``).
    rolled_by: Literal["server", "player"]
    refusal: str | None = None
    #: The level's Weapon Mastery: how many distinct kinds of weapon to choose
    #: (null: none) from these record keys, sent with the request.
    weapon_mastery_count: int | None = None
    weapon_mastery_options: list[str] = Field(default_factory=list)
    #: The level's subclass choice (record keys), sent as ``subclass``.
    subclass_options: list[str] = Field(default_factory=list)
    #: Primal Knowledge's skills the character lacks, one sent as
    #: ``primal_knowledge``; with none, the exchanges offered instead (one
    #: sent as ``exchange``).
    primal_knowledge_options: list[RpgGrantOptionDTO] = Field(default_factory=list)
    primal_knowledge_exchanges: list[RpgGrantExchangeDTO] = Field(default_factory=list)
    #: With neither: one of these narrower domains, or forgoing the choice,
    #: sent as ``specialization``.
    primal_knowledge_fallback: bool = False
    primal_knowledge_specialize: list[RpgSpecializationOptionDTO] = Field(
        default_factory=list
    )
    #: The skills (values) whose hidden checks the player may set to Strength
    #: while raging, sent as ``primal_strength``; unset keeps the usual ability.
    primal_strength_options: list[str] = Field(default_factory=list)
    #: The level first gains Heroic Warrior's Heroic Inspiration: whether a
    #: hidden D20 Test's natural 1 spends it to reroll, sent as
    #: ``heroic_inspiration_hidden_reroll``; unset saves it (#231).
    heroic_inspiration_preference_offered: bool = False
    #: The level gains Heroic Warrior: whether its Heroic Inspiration is
    #: declined as a hidden turn begins, sent as ``heroic_warrior_hidden_turn``;
    #: unset gains it (#231).
    heroic_warrior_preference_offered: bool = False
    #: The level gains Uncanny Metabolism: whether a hidden Initiative uses
    #: it, sent as ``uncanny_metabolism_hidden_initiative``; unset saves it
    #: for later (#231 M2).
    uncanny_metabolism_preference_offered: bool = False
    #: The level gains Tactical Mind: whether a hidden failed ability check
    #: spends Second Wind, sent as ``tactical_mind_hidden_fail``; unset keeps
    #: it (#231 M2).
    tactical_mind_preference_offered: bool = False
    #: Fighting Style feats (record keys) the level may take, sent as
    #: ``fighting_style``; optional: unmade, the sheet asks afterwards. With
    #: ``fighting_style_replacing``, the Fighter's feat it would replace.
    fighting_style_options: list[str] = Field(default_factory=list)
    fighting_style_replacing: str | None = None
    #: What the level newly opens and must be made with it (#231 M2): a
    #: further Weapon Mastery kind, Deft Explorer's Expertise. ``remaining``
    #: option keys of each are sent in ``choose``.
    gain_choices: list[RpgGrantChoiceDTO] = Field(default_factory=list)
    schema_version: Literal[1] = 1


class RpgDieRequestDTO(BaseModel):
    """The player's open request to roll their own Hit Point Die for the next
    level, stored before any result: only its result is accepted now."""

    model_config = {"extra": "forbid"}

    class_record_key: str
    class_level: int
    level: int
    die: str
    #: The stored request's own id: a later request for the same class, level
    #: and die has another.
    event_id: str
    #: The Weapon Mastery kinds chosen with the request.
    weapon_mastery: list[str] = Field(default_factory=list)
    #: The subclass and Primal Knowledge picks made with the request.
    subclass: str | None = None
    primal_knowledge: str | None = None
    relinquish: str | None = None
    replacement: str | None = None
    chain: list[str] = Field(default_factory=list)
    specialize: str | None = None
    domain: str | None = None
    forgo: bool = False
    primal_strength: list[str] = Field(default_factory=list)
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    heroic_warrior_hidden_turn: Literal["decline"] | None = None
    uncanny_metabolism_hidden_initiative: Literal["use"] | None = None
    tactical_mind_hidden_fail: Literal["spend"] | None = None
    fighting_style: str | None = None
    #: The offer's ``gain_choices`` keys chosen with the request.
    choose: list[str] = Field(default_factory=list)
    #: What those picks record, in words.
    grants: list[str] = Field(default_factory=list)
    schema_version: Literal[1] = 1


class RpgLevelGainDTO(BaseModel):
    """What gaining a level changes. Current Hit Points do not move."""

    model_config = {"extra": "forbid"}

    class_record_key: str
    level: int
    class_level: int
    method: Literal["fixed", "rolled"]
    #: The die result (the server's, or the player's); null for the fixed
    #: value, a preview, or a request awaiting the player's result.
    roll: int | None
    maximum_from: int
    #: Null in a preview of a roll: it depends on the die.
    maximum_to: int | None
    current_hp: int
    #: The Weapon Mastery kinds chosen with the level, if it takes any.
    weapon_mastery: list[str] = Field(default_factory=list)
    #: The subclass and Primal Knowledge picks as sent, and what they record:
    #: each skill chosen or moved, with its source.
    subclass: str | None = None
    primal_knowledge: str | None = None
    relinquish: str | None = None
    replacement: str | None = None
    chain: list[str] = Field(default_factory=list)
    specialize: str | None = None
    domain: str | None = None
    forgo: bool = False
    primal_strength: list[str] = Field(default_factory=list)
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    heroic_warrior_hidden_turn: Literal["decline"] | None = None
    uncanny_metabolism_hidden_initiative: Literal["use"] | None = None
    tactical_mind_hidden_fail: Literal["spend"] | None = None
    fighting_style: str | None = None
    #: The offer's ``gain_choices`` keys chosen with the level.
    choose: list[str] = Field(default_factory=list)
    grants: list[str] = Field(default_factory=list)
    schema_version: Literal[1] = 1


class RpgSheetViewDTO(BaseModel):
    """The player's own character as it may be revised, at its revision."""

    model_config = {"extra": "forbid"}

    sheet_revision: int
    level: int
    experience_points: int | None
    maximum_hp: int | None
    current_hp: int | None
    #: Empty when the stored maximum is the one the build states.
    problems: list[RpgSheetProblemDTO]
    #: A sheet recording no level order: each class and its level count, for
    #: a repair request's ``level_order`` (one class: its only order). For a
    #: multiclass sheet nothing the order decides is offered until it is
    #: recorded. Empty otherwise.
    level_order_ask: list[RpgLevelOrderAskDTO] = Field(default_factory=list)
    #: Empty when the recorded proficiencies and training are the ones the
    #: character's sources state. They do not block a level.
    grant_problems: list[RpgSheetProblemDTO] = Field(default_factory=list)
    #: Choices still to make, with their legal picks.
    grant_choices: list[RpgGrantChoiceDTO] = Field(default_factory=list)
    #: Recorded grants no held source entitles, and what would establish each.
    grant_findings: list[RpgGrantFindingDTO] = Field(default_factory=list)
    #: Recorded picks another source also gives: legal, counted once.
    grant_overlaps: list[str] = Field(default_factory=list)
    #: Primal Knowledge is open and every skill it offers is held: the
    #: earlier choices' picks that may move to it, each with the new skills
    #: that choice may then take (a repair request's ``exchange``).
    grant_exchanges: list[RpgGrantExchangeDTO] = Field(default_factory=list)
    #: With no exchange either (Owner ruling C): the narrower domains offered,
    #: forgoing offered beside them (a repair request's ``specialization``);
    #: null when not offered. ``grant_fallback_blocked``: why the sheet's
    #: evidence must be completed first.
    grant_specialize: list[RpgSpecializationOptionDTO] | None = None
    grant_fallback_blocked: str | None = None
    #: Each recorded specialization or forgone choice, in words.
    grant_specializations: list[str] = Field(default_factory=list)
    #: Each language the sheet records, as its table prints it, with the
    #: source it is recorded from (#231 M2: Thieves' Cant, Deft Explorer).
    languages: list[str] = Field(default_factory=list)
    #: Primal Knowledge's standing hidden-check preference (#231 Owner
    #: ruling): the skills (values) it may set to Strength, empty when the
    #: feature is not gained, and those set. Changed between checks with a
    #: ``primal-preference`` request; a hidden check never asks.
    primal_strength_options: list[str] = Field(default_factory=list)
    primal_strength: list[str] = Field(default_factory=list)
    #: Only One Base AC (``playing-the-game.md``): the base Armor Class
    #: calculations the player may choose between (``default``: 10 + Dexterity
    #: modifier; ``unarmored_defense``: the Barbarian's), empty with no
    #: alternative, ``default`` alone as the repair of a recorded choice the
    #: character does not have (``grant_problems`` names why), and the one
    #: recorded (null: not chosen yet, or a source other than these two;
    #: incoming attacks then refuse before any die where they differ). Changed
    #: between rolls with a ``base-armor-class`` request; an attack never asks.
    base_armor_class_options: list[BaseArmorClassChoice] = Field(default_factory=list)
    base_armor_class: BaseArmorClassChoice | None = None
    #: Whether the character holds Heroic Inspiration now (null: the sheet
    #: does not record it). Only the holding: never who gave it or why.
    heroic_inspiration: bool | None = None
    #: Heroic Inspiration's standing hidden-roll preference as stored (null:
    #: saved on hidden rolls, the default).
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    #: The character got Heroic Inspiration from the GameMaster and no gain
    #: source offered the preference: it may be set (or left unset) with a
    #: ``heroic-inspiration-preference`` request (#231).
    heroic_inspiration_preference_offered: bool = False
    #: The feats (record keys) whose pick in a grant choice opens a
    #: hidden-roll preference the repair carries: ``feats.alert``
    #: (``alert_hidden_initiative``), ``feats.savage_attacker``
    #: (``savage_attacker_hidden_hit``) (#231 M2).
    feat_preference_offers: list[str] = Field(default_factory=list)
    #: Evidence to supply; empty when the sheet records it already.
    asks: list[RpgHitPointAskDTO]
    #: On a read: the repair the recorded evidence determines, if any. On a
    #: repair response: what that request does (or did, when confirmed).
    proposal: RpgSheetRepairProposalDTO | None
    #: A confirmed correction is waiting for the GameMaster; the story's
    #: next turn settles it, and no other repair is taken until then. When
    #: the GameMaster cannot verify the reduction this goes false with the
    #: sheet unchanged, and the repair is offered again.
    correction_held: bool = False
    advancement_available: bool
    advancement_blockers: list[str]
    #: The Experience Points that reach the next level under the bound
    #: Character Advancement table; null with no table or at its last level.
    next_level_at: int | None = None
    #: The level the Experience Point total reaches (one level is gained per
    #: request, so this can be several above ``level``).
    reached_level: int | None = None
    #: When a level is available: the next level in each class held, then a
    #: first level in each other class.
    offers: list[RpgLevelOfferDTO] = Field(default_factory=list)
    #: The player's open Hit Point Die request, awaiting its result.
    die_request: RpgDieRequestDTO | None = None
    #: On an advance response: what that request does (or did, confirmed).
    level_gain: RpgLevelGainDTO | None = None
    schema_version: Literal[1] = 1


class RpgHitPointEvidenceDTO(BaseModel):
    model_config = {"extra": "forbid"}

    method: Literal["level_1", "rolled", "fixed"]
    roll: StrictInt | None = None
    schema_version: Literal[1] = 1


class RpgSheetRepairRequest(BaseModel):
    """Evidence for the levels that record none (one entry per level, in
    order), and the picks and removals the player names by the keys the
    view offered, against the reviewed revision. The maximum is computed by
    the server; a key it did not offer is refused. ``confirm`` false
    previews."""

    model_config = {"extra": "forbid"}

    expected_sheet_revision: StrictInt
    hit_point_evidence: list[RpgHitPointEvidenceDTO] | None = Field(
        default=None, max_length=20
    )
    choose: list[str] = Field(default_factory=list, max_length=40)
    remove: list[str] = Field(default_factory=list, max_length=40)
    #: An exchange the view offered (``grant_exchanges``).
    exchange: RpgExchangeRequestDTO | None = None
    #: A specialization or forgoing (``grant_specialize``).
    specialization: RpgSpecializationRequestDTO | None = None
    #: The order the levels were gained (class record keys, character level
    #: 1 first), for a sheet whose view asks for it (``level_order_ask``).
    level_order: list[Annotated[str, Field(min_length=1, max_length=200)]] | None = (
        Field(default=None, min_length=1, max_length=20)
    )
    #: With a pick that gains Savage Attacker (a level's feat): ``use`` it on
    #: a hidden weapon hit, keeping the higher roll; unset, not used (#231 M2).
    savage_attacker_hidden_hit: Literal["use"] | None = None
    #: With a pick that gains Alert (a level's feat): on a hidden Initiative,
    #: take the higher Initiative; unset, neither swap nor agree (#231 M2).
    alert_hidden_initiative: Literal["take_higher"] | None = None
    confirm: StrictBool
    schema_version: Literal[1] = 1


class RpgSheetAdvanceRequest(BaseModel):
    """Gain the next level in a class the character holds, against the
    reviewed revision: the class, and whether its Hit Points are the fixed
    value or the Hit Point Die. ``confirm`` false previews and rolls
    nothing. Under ``ai_rolls`` the server rolls on confirmation. Under
    ``player_rolls`` confirming ``rolled`` stores the request first, and
    ``roll`` (the face the player rolled) is accepted only against that open
    request. No amount or level is accepted."""

    model_config = {"extra": "forbid"}

    expected_sheet_revision: StrictInt
    class_record_key: str = Field(min_length=1, max_length=200)
    method: Literal["fixed", "rolled"]
    confirm: StrictBool
    roll: StrictInt | None = None
    #: The Weapon Mastery kinds (record keys) the offer asks for, if any.
    weapon_mastery: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default_factory=list, max_length=10
    )
    #: The subclass (record key) and Primal Knowledge skill (option key) the
    #: offer asks for, if any; or, when it offers exchanges, one of them.
    subclass: str | None = Field(default=None, min_length=1, max_length=200)
    primal_knowledge: str | None = Field(default=None, min_length=1, max_length=2000)
    exchange: RpgExchangeRequestDTO | None = None
    #: With neither offered: a specialization or forgoing the choice.
    specialization: RpgSpecializationRequestDTO | None = None
    #: With Primal Knowledge: its skills (of ``primal_strength_options``)
    #: whose hidden checks are made with Strength while raging.
    primal_strength: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=10
    )
    #: With ``heroic_inspiration_preference_offered``: spend Heroic
    #: Inspiration on a hidden D20 Test's natural 1; unset saves it.
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    #: With ``heroic_warrior_preference_offered``: decline Heroic Warrior's
    #: Heroic Inspiration as a hidden turn begins; unset gains it.
    heroic_warrior_hidden_turn: Literal["decline"] | None = None
    #: With ``uncanny_metabolism_preference_offered``: use Uncanny Metabolism
    #: on a hidden Initiative; unset saves it for later (#231 M2).
    uncanny_metabolism_hidden_initiative: Literal["use"] | None = None
    #: With ``tactical_mind_preference_offered``: spend Second Wind on a
    #: hidden failed ability check; unset keeps it (#231 M2).
    tactical_mind_hidden_fail: Literal["spend"] | None = None
    #: One of ``fighting_style_options`` (a feat record key), or none.
    fighting_style: str | None = Field(default=None, min_length=1, max_length=120)
    #: Option keys of the offer's ``gain_choices``, each once.
    choose: list[Annotated[str, Field(min_length=1, max_length=2000)]] = Field(
        default_factory=list, max_length=10
    )
    schema_version: Literal[1] = 1


class RpgPrimalPreferenceRequest(BaseModel):
    """Set Primal Knowledge's standing hidden-check preference between
    checks, against the reviewed revision: the skills of the view's
    ``primal_strength_options`` whose hidden checks are made with Strength
    while raging (empty: the usual ability for each)."""

    model_config = {"extra": "forbid"}

    expected_sheet_revision: StrictInt
    primal_strength: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=10
    )
    schema_version: Literal[1] = 1


class RpgHeroicInspirationPreferenceRequest(BaseModel):
    """Set Heroic Inspiration's standing hidden-roll preference when the view
    offers it (``heroic_inspiration_preference_offered``), against the
    reviewed revision: ``reroll_natural_1`` spends it on a hidden D20 Test's
    natural 1; null saves it."""

    model_config = {"extra": "forbid"}

    expected_sheet_revision: StrictInt
    heroic_inspiration_hidden_reroll: Literal["reroll_natural_1"] | None = None
    schema_version: Literal[1] = 1


class RpgBaseArmorClassRequest(BaseModel):
    """Record which base Armor Class calculation the character uses (Only One
    Base AC: the player's choice), between rolls, against the reviewed
    revision: one of the view's ``base_armor_class_options``."""

    model_config = {"extra": "forbid"}

    expected_sheet_revision: StrictInt
    base_armor_class: BaseArmorClassChoice
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# Remote identity (prerequisite #205; ADR-021). Credentials are SecretStr:
# never echoed, logged or returned.
# ---------------------------------------------------------------------------


class DeploymentKind(StrEnum):
    LOCAL = "local"
    REMOTE = "remote"


class SessionStatusResponse(BaseModel):
    """Presentation state only -- never authority. ``signed_in`` is always
    False for a local deployment, which needs no sign-in."""

    model_config = {"extra": "forbid"}

    deployment: DeploymentKind
    signed_in: bool
    account_id: UUID | None = None
    contact_address: str | None = None
    schema_version: Literal[1] = 1


class AcceptedResponse(BaseModel):
    """Identical for every outcome, so it reveals no account's existence."""

    model_config = {"extra": "forbid"}

    status: Literal["accepted"] = "accepted"
    schema_version: Literal[1] = 1


class ContactAddressRequest(BaseModel):
    model_config = {"extra": "forbid"}

    contact_address: str = Field(min_length=3, max_length=320)
    schema_version: Literal[1] = 1


class CompleteEnrollmentRequest(BaseModel):
    model_config = {"extra": "forbid"}

    contact_address: str = Field(min_length=3, max_length=320)
    code: SecretStr = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=1024)
    schema_version: Literal[1] = 1


class SignInRequest(BaseModel):
    model_config = {"extra": "forbid"}

    contact_address: str = Field(min_length=1, max_length=320)
    password: SecretStr = Field(min_length=1, max_length=1024)
    schema_version: Literal[1] = 1


class CompleteRecoveryRequest(BaseModel):
    model_config = {"extra": "forbid"}

    contact_address: str = Field(min_length=3, max_length=320)
    code: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=1, max_length=1024)
    schema_version: Literal[1] = 1


class CloseAccountRequest(BaseModel):
    model_config = {"extra": "forbid"}

    password: SecretStr = Field(min_length=1, max_length=1024)
    schema_version: Literal[1] = 1


class StaffSessionResponse(BaseModel):
    model_config = {"extra": "forbid"}

    signed_in: bool
    expires_at: datetime | None = None
    schema_version: Literal[1] = 1


class ReplayCheckDTO(BaseModel):
    """Replay of the ordered ledger compared with the projection -- reported,
    never repaired."""

    model_config = {"extra": "forbid"}

    status: Literal["consistent", "mismatch", "unreadable", "absent"]
    detail_code: str | None = None
    through_sequence: int | None = None
    mismatched_fields: list[str] = Field(default_factory=list)
    schema_version: Literal[1] = 1


class AdminAccountViewResponse(BaseModel):
    """Owner-administrator view of one deliberately targeted hosted account.

    Allowlisted, non-secret operational metadata only: no contact address,
    Story content, credential or local-device state."""

    model_config = {"extra": "forbid"}

    account_id: UUID
    status: Literal["active", "closed"]
    created_at: datetime
    closed_at: datetime | None
    owned_story_count: int
    credits: HostedCreditsDTO
    cloud_services: CloudServicesStatus
    byok_license_active: bool
    byok_readiness_source: ByokReadinessSource
    # CRD Issue 22 support lookup: owning-source state, read-only.
    #: "absent": no entitlement projection exists (never "zero").
    entitlement_state: Literal["absent", "present"] = "absent"
    hosted_access_active: bool = False
    hosted_plan: str | None = None
    cloud_services_expires_at: datetime | None = None
    byok_license_purchased_at: datetime | None = None
    #: Stale-state token for a remediation preview.
    last_entitlement_event_id: UUID | None = None
    #: Expected conditions, not anomalies: negative_balance,
    #: credits_exhausted, hosted_inactive, cloud_services_lapsed.
    expected_conditions: list[str] = Field(default_factory=list)
    replay: ReplayCheckDTO | None = None
    schema_version: Literal[1] = 1


class RevokeSessionsRequest(BaseModel):
    model_config = {"extra": "forbid"}

    reason: str = Field(min_length=1, max_length=280)
    schema_version: Literal[1] = 1


class RevokeSessionsResponse(BaseModel):
    model_config = {"extra": "forbid"}

    account_id: UUID
    revoked_sessions: int
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# CRD Issue 22 support, history and remediation (Owner administrator only).
# Untrusted text (reasons) is returned as plain text, never markup.
# ---------------------------------------------------------------------------


class EntitlementHistoryItemDTO(BaseModel):
    """One entitlement event's allowlisted effect fields. Free-text
    ``detail`` is never shown (``has_detail`` says one exists)."""

    model_config = {"extra": "forbid"}

    global_sequence: int
    event_id: UUID
    event_type: str
    created_at: datetime
    turn_id: UUID | None = None
    support_operation_id: UUID | None = None
    plan: str | None = None
    hosted_credit_delta: str | None = None
    top_up_credit_delta: str | None = None
    effective_at: datetime | None = None
    expires_at: datetime | None = None
    purchased_at: datetime | None = None
    reason_code: str | None = None
    manual_reason: str | None = None
    adjusted_by: str | None = None
    external_source: str | None = None
    external_reference_id: str | None = None
    has_detail: bool = False
    parse_error: str | None = None
    schema_version: Literal[1] = 1


class EntitlementHistoryResponse(BaseModel):
    """A page of the subject's entitlement events in replay order
    (``global_sequence`` ascending, strictly after ``after_sequence``).
    ``next_after_sequence`` continues it; None means this page is the end."""

    model_config = {"extra": "forbid"}

    account_id: UUID
    order: Literal["global_sequence_ascending"] = "global_sequence_ascending"
    after_sequence: int
    events: list[EntitlementHistoryItemDTO]
    total_events: int
    next_after_sequence: int | None
    replay: ReplayCheckDTO
    schema_version: Literal[1] = 1


class SupportEventDTO(BaseModel):
    model_config = {"extra": "forbid"}

    event_id: UUID
    event_order: int
    operation_id: UUID
    actor_ref: str
    action_code: str
    target_type: str
    target_ref: str
    reason_code: str
    reason_text: str | None
    hosted_credit_delta: str | None
    top_up_credit_delta: str | None
    requested_at: datetime
    recorded_at: datetime
    outcome_code: str
    source_entitlement_event_id: UUID | None
    supersedes_event_id: UUID | None
    schema_version: Literal[1] = 1


class SupportHistoryResponse(BaseModel):
    """The account's support stream in its own ``event_order``. Correlate with
    entitlement history by ``source_entitlement_event_id`` only."""

    model_config = {"extra": "forbid"}

    account_id: UUID
    events: list[SupportEventDTO]
    schema_version: Literal[1] = 1


class CreditAdjustmentPreviewRequest(BaseModel):
    model_config = {"extra": "forbid"}

    hosted_credit_delta: str | None = Field(default=None, max_length=32)
    top_up_credit_delta: str | None = Field(default=None, max_length=32)
    schema_version: Literal[1] = 1


class CreditAdjustmentPreviewResponse(BaseModel):
    """Target, signed deltas, current and resulting balances, and the
    stale-state token to submit with the adjustment."""

    model_config = {"extra": "forbid"}

    account_id: UUID
    current: HostedCreditsDTO
    hosted_credit_delta: str
    top_up_credit_delta: str
    resulting_included: str | None
    resulting_top_up: str | None
    last_entitlement_event_id: UUID | None
    #: Why the entitlement owner would refuse it now (no effect would occur).
    refusal_code: str | None
    schema_version: Literal[1] = 1


class CreditAdjustmentRequest(BaseModel):
    """``operation_id`` is the logical action's stable identity: resubmit the
    same one after an uncertain result; never mint a new one to retry."""

    model_config = {"extra": "forbid"}

    operation_id: UUID
    hosted_credit_delta: str | None = Field(default=None, max_length=32)
    top_up_credit_delta: str | None = Field(default=None, max_length=32)
    reason: str = Field(min_length=1, max_length=280)
    expected_last_entitlement_event_id: UUID | None
    schema_version: Literal[1] = 1


class SupportOperationResponse(BaseModel):
    """Authoritative outcome: ``committed`` only with its entitlement event
    and refreshed balances; ``requested`` means not yet confirmed."""

    model_config = {"extra": "forbid"}

    operation_id: UUID
    outcome_code: str
    source_entitlement_event_id: UUID | None
    events: list[SupportEventDTO]
    account: AdminAccountViewResponse | None = None
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# CRD Issue 22 data requests (Story and account-wide export/deletion).
# ---------------------------------------------------------------------------


class DataRequestKind(StrEnum):
    EXPORT = "export"
    DELETION = "deletion"


class DataRequestScope(StrEnum):
    STORY = "story"
    ACCOUNT = "account"


class DataRequestState(StrEnum):
    REQUESTED = "requested"
    AWAITING_AUTHORIZATION = "awaiting_authorization"
    APPROVED = "approved"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class CreateDataRequest(BaseModel):
    """The subject is always the authenticated (or local) owner; a request
    never names an account."""

    model_config = {"extra": "forbid"}

    kind: DataRequestKind
    scope: DataRequestScope
    story_id: UUID | None = None
    schema_version: Literal[1] = 1


class DataRequestTransitionDTO(BaseModel):
    model_config = {"extra": "forbid"}

    revision: int
    state: DataRequestState
    attempt_id: UUID | None
    #: requester | administrator | system
    actor_role: str
    #: Administrator views only.
    actor_ref: str | None = None
    authorization_code: str | None
    reason_code: str | None
    reason_text: str | None
    recorded_at: datetime
    schema_version: Literal[1] = 1


class DataRequestPhaseDTO(BaseModel):
    model_config = {"extra": "forbid"}

    phase_code: str
    #: pending | succeeded | failed | unverified | not_applicable |
    #: dependency_unavailable | owner_controlled
    outcome_code: str
    attempt_id: UUID
    counts: dict[str, int]
    detail_code: str | None
    observed_at: datetime
    deadline_at: datetime | None
    schema_version: Literal[1] = 1


class DataRequestReceiptDTO(BaseModel):
    """An export manifest or deletion receipt: IDs, counts, classes, times."""

    model_config = {"extra": "forbid"}

    receipt_id: UUID
    receipt_kind: str
    attempt_id: UUID
    created_at: datetime
    body: dict[str, Any]
    schema_version: Literal[1] = 1


class ExportArtifactDTO(BaseModel):
    model_config = {"extra": "forbid"}

    status: str
    available_at: datetime | None
    expires_at: datetime
    removed_at: datetime | None
    size_bytes: int | None
    #: A download to the owner completed (its whole body was sent).
    delivered_at: datetime | None = None
    schema_version: Literal[1] = 1


class DataRequestDTO(BaseModel):
    """Authoritative status. ``state`` is the last recorded transition;
    ``progress_code`` names pending deletion phases (for example
    ``active_data_removed_backups_pending``); ``overdue`` lists missed
    deadlines. Completion is never inferred from a queued step."""

    model_config = {"extra": "forbid"}

    request_id: UUID
    kind: DataRequestKind
    environment: Literal["remote", "local"]
    scope: DataRequestScope
    story_ids: list[UUID]
    state: DataRequestState
    revision: int
    requested_at: datetime
    verified_at: datetime
    confirmed_at: datetime | None
    approved_at: datetime | None
    closed_at: datetime | None
    export_deadline_at: datetime | None
    live_deadline_at: datetime | None
    backup_deadline_at: datetime | None
    overdue: list[str]
    #: Deadlines a completed request missed: a late completion stays visible.
    missed_deadlines: list[str] = Field(default_factory=list)
    progress_code: str | None
    policy_version: str
    transitions: list[DataRequestTransitionDTO]
    phases: list[DataRequestPhaseDTO]
    receipts: list[DataRequestReceiptDTO]
    artifact: ExportArtifactDTO | None
    #: Administrator views only.
    subject_ref: UUID | None = None
    schema_version: Literal[1] = 1


class DataRequestListResponse(BaseModel):
    model_config = {"extra": "forbid"}

    requests: list[DataRequestDTO]
    schema_version: Literal[1] = 1


class RetainedCategoryDTO(BaseModel):
    model_config = {"extra": "forbid"}

    code: str
    purpose: str
    end_condition: str
    schema_version: Literal[1] = 1


class DeletionPreviewResponse(BaseModel):
    """What confirmation would delete and retain, with its limits. Submit
    ``scope_revision`` with the confirmation: a changed scope is refused."""

    model_config = {"extra": "forbid"}

    scope: DataRequestScope
    story_ids: list[UUID]
    counts: dict[str, int]
    removed_classes: list[str]
    retained_categories: list[RetainedCategoryDTO]
    scope_revision: str
    live_deletion_limit_days: int
    final_deletion_limit_days: int | None
    commercial_dependency: str
    notices: list[str]
    schema_version: Literal[1] = 1


class ConfirmDeletionRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_revision: StrictInt
    scope_revision: str = Field(min_length=1, max_length=64)
    #: Required to confirm remote account deletion.
    password: SecretStr | None = Field(default=None, max_length=1024)
    schema_version: Literal[1] = 1


class ConfirmDeletionResponse(BaseModel):
    """``receipt_credential`` is shown once (remote account deletion): keep it
    to read this request's status and receipt after the account is closed."""

    model_config = {"extra": "forbid"}

    request: DataRequestDTO
    receipt_credential: str | None = None
    schema_version: Literal[1] = 1


class DataRequestStepRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_revision: StrictInt
    reason: str | None = Field(default=None, max_length=280)
    schema_version: Literal[1] = 1


class RejectDataRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_revision: StrictInt
    reason_code: Literal[
        "out_of_scope", "unverified_requester", "duplicate", "administrator"
    ]
    reason: str = Field(min_length=1, max_length=280)
    schema_version: Literal[1] = 1


class ReissueReceiptCredentialRequest(BaseModel):
    """Password re-authentication to replace a lost receipt credential."""

    model_config = {"extra": "forbid"}

    password: SecretStr = Field(min_length=1, max_length=1024)
    schema_version: Literal[1] = 1


class ReceiptLookupRequest(BaseModel):
    model_config = {"extra": "forbid"}

    request_id: str = Field(min_length=1, max_length=64)
    credential: SecretStr = Field(min_length=1, max_length=128)
    schema_version: Literal[1] = 1


# ---------------------------------------------------------------------------
# CRD Issue 22 anomaly visibility and retention maintenance (administrator).
# ---------------------------------------------------------------------------


class AnomalyNoteDTO(BaseModel):
    model_config = {"extra": "forbid"}

    state: str
    note_code: str | None
    note_text: str | None
    actor: str
    recorded_at: datetime
    schema_version: Literal[1] = 1


class AnomalyDTO(BaseModel):
    """Evidence, not a score: the durable source, subject, observation time,
    a safe explanation and the investigation state."""

    model_config = {"extra": "forbid"}

    anomaly_id: str
    source_kind: str
    source_id: str
    subject_ref: UUID | None
    observed_at: datetime
    signal_code: str
    explanation: str
    investigation_state: str
    notes: list[AnomalyNoteDTO]
    schema_version: Literal[1] = 1


class AnomalyReportResponse(BaseModel):
    """``sources`` says which inputs were read: ``unavailable`` is never an
    all-clear; ``not_integrated`` marks CRD Issue 23 payment events."""

    model_config = {"extra": "forbid"}

    anomalies: list[AnomalyDTO]
    sources: dict[str, str]
    generated_at: datetime
    schema_version: Literal[1] = 1


class AnomalyNoteRequest(BaseModel):
    model_config = {"extra": "forbid"}

    state: Literal["open", "investigating", "closed"]
    note_code: Literal[
        "investigating", "explained_expected", "escalated", "resolved", "other"
    ]
    note_text: str | None = Field(default=None, max_length=280)
    schema_version: Literal[1] = 1


class RetentionSweepResponse(BaseModel):
    """Counts removed at one instant under the approved D4 schedule."""

    model_config = {"extra": "forbid"}

    counts: dict[str, int]
    swept_at: datetime
    schema_version: Literal[1] = 1
