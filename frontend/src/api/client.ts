/**
 * The single frontend API-client module (Binding Decision 12) -- every
 * request flows through here. No component constructs its own fetch call
 * or base URL.
 */
import type { components, operations } from "./schema";

// Generated: FastAPI's OpenAPI export doesn't reflect
// `@app.exception_handler`-produced shapes on its own, so the CRD Issue 15b
// routes declare ApiError in their `responses=` (api/errors.py), which puts
// ApiError/ApiErrorCode into components["schemas"].
export type ApiErrorCode = components["schemas"]["ApiErrorCode"];
export type ApiError = components["schemas"]["ApiError"];

export type StoryListItem = components["schemas"]["StoryListItemDTO"];
export type StoryDetail = components["schemas"]["StoryDetailDTO"];
export type CreateStoryRequest = components["schemas"]["CreateStoryRequest"];
export type TurnSubmissionResponse =
  components["schemas"]["TurnSubmissionResponse"];
export type TranscriptTurn = components["schemas"]["TranscriptTurnDTO"];
export type BeginStoryResponse = components["schemas"]["BeginStoryResponse"];
// ADR-015c: RPG product startup.
export type RpgSetupView = components["schemas"]["RpgSetupViewDTO"];
// The Sojourner's standing preferences for features the character gains, and
// their base Armor Class where the candidate's calculations differ.
export type RpgAcceptPreferences = Pick<
  components["schemas"]["RpgAcceptCharacterRequest"],
  | "primal_strength"
  | "persistent_rage_hidden_initiative"
  | "heroic_inspiration_hidden_reroll"
  | "relentless_endurance_hidden_drop"
  | "heroic_warrior_hidden_turn"
  | "sneak_attack_hidden_hit"
  | "tactical_mind_hidden_fail"
  | "uncanny_metabolism_hidden_initiative"
  | "alert_hidden_initiative"
  | "savage_attacker_hidden_hit"
  | "base_armor_class"
>;
export type RpgSetupConfiguration =
  components["schemas"]["RpgSetupConfigurationDTO"];
// CRD Issue 15d: the player's sheet review and evidence-only repair.
export type RpgSheetView = components["schemas"]["RpgSheetViewDTO"];
// The hidden-roll preference a feat picked in a grant choice carries.
export type RpgFeatPreferences = Pick<
  components["schemas"]["RpgSheetRepairRequest"],
  "alert_hidden_initiative" | "savage_attacker_hidden_hit"
>;
export type RpgSheetEvidence = Omit<
  components["schemas"]["RpgHitPointEvidenceDTO"],
  "schema_version"
>;
// The Owner's Primal Knowledge exchange: the earlier choice's skill pick moved
// to it, any picks moved after it (chain), and the last choice's new skill.
export type RpgExchange = Omit<
  components["schemas"]["RpgExchangeRequestDTO"],
  "schema_version"
>;
// Owner ruling C: one of the narrower domains offered, or forgoing.
export type RpgSpecialization = Omit<
  components["schemas"]["RpgSpecializationRequestDTO"],
  "schema_version"
>;
export type VisibleState =
  | components["schemas"]["RpgVisibleState"]
  | components["schemas"]["BranchingVisibleState"]
  | components["schemas"]["WritingVisibleState"];
export type SetupRequest =
  operations["submit_setup_api_stories__story_id__setup_post"]["requestBody"]["content"]["application/json"];
export type SetupState = NonNullable<
  components["schemas"]["SetupStateResponse"]["setup_state"]
>;
export type PersonaGallery = components["schemas"]["PersonaGalleryResponse"];
// CRD Issue 15b: the RPG pending interaction and its deterministic operations.
export type PendingInteraction =
  components["schemas"]["ActionResolutionAdvanceResult"];
export type PendingRoll = components["schemas"]["PlayerRollInstructionView"];
export type PendingDecision =
  components["schemas"]["PendingMechanicalDecisionView"];
export type RollSubmission =
  | components["schemas"]["RawPlayerRollSubmission"]
  | components["schemas"]["PhysicalAggregateRollSubmission"];
export type RollAdjustmentRequest =
  components["schemas"]["RollAdjustmentRequest"];
export type DecisionSubmission =
  components["schemas"]["MechanicalDecisionSubmission"];

// Issue #211 (mapper M1): the player view of the active scene and a route
// drawn on it. The view holds only what the party knows; the server decides
// every move.
export type SceneView = components["schemas"]["SceneViewResponse"];
export type SceneAllowance = components["schemas"]["SceneAllowanceDTO"];
export type MovePath = components["schemas"]["MovePathDTO"];
// One way the Sojourner may have meant, when Sojourn asks which (ADR-015b
// 15b-47): drawn on the map while the question stands.
export type PlayerRoute = components["schemas"]["PlayerRoute"];

// CRD Issue 20: authoritative account view and BYOK settings.
export type AccountStatus = components["schemas"]["AccountStatusResponse"];
export type ByokProviderName = components["schemas"]["ByokProvider"];

// Prerequisite #205: remote session presentation state. Never authority --
// the server decides every request from its own session record.
export type SessionStatus = components["schemas"]["SessionStatusResponse"];

export class ApiRequestError extends Error {
  constructor(
    public status: number,
    public apiError: ApiError,
  ) {
    super(apiError.message);
  }
}

// Called when the server reports that the session is missing, expired or
// revoked, so the app can return to sign-in. One listener: the App.
let onSignedOut: (() => void) | null = null;
export function setSignedOutListener(listener: (() => void) | null): void {
  onSignedOut = listener;
}

async function request<T>(
  path: string,
  init?: RequestInit,
  options: { staff?: boolean } = {},
): Promise<T> {
  const res = await fetch(path, {
    ...init,
    // The custom header marks a same-origin client request: the remote
    // server refuses state-changing requests without it (cross-site forms
    // cannot set it). Cookies are HttpOnly; the client never stores them.
    headers: {
      "Content-Type": "application/json",
      "X-Afterworlds-Request": "1",
      ...init?.headers,
    },
    credentials: "same-origin",
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiError | null;
    if (body && "error_code" in body) {
      if (
        res.status === 401 &&
        body.error_code === "authentication_required" &&
        !options.staff
      ) {
        onSignedOut?.();
      }
      throw new ApiRequestError(res.status, body);
    }
    throw new Error(`Request to ${path} failed with status ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<components["schemas"]["HealthResponse"]>("/api/health"),

  // Prerequisite #205: remote identity. Codes arrive only by notice, never
  // in a response; every outcome of register/recovery reads the same.
  getSessionStatus: () => request<SessionStatus>("/api/auth/session"),

  signIn: (contactAddress: string, password: string) =>
    request<SessionStatus>("/api/auth/sign-in", {
      method: "POST",
      body: JSON.stringify({ contact_address: contactAddress, password }),
    }),

  signOut: () =>
    request<SessionStatus>("/api/auth/sign-out", { method: "POST" }),

  register: (contactAddress: string) =>
    request<components["schemas"]["AcceptedResponse"]>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ contact_address: contactAddress }),
    }),

  completeRegistration: (
    contactAddress: string,
    code: string,
    password: string,
  ) =>
    request<components["schemas"]["AcceptedResponse"]>(
      "/api/auth/register/complete",
      {
        method: "POST",
        body: JSON.stringify({
          contact_address: contactAddress,
          code,
          password,
        }),
      },
    ),

  beginRecovery: (contactAddress: string) =>
    request<components["schemas"]["AcceptedResponse"]>("/api/auth/recovery", {
      method: "POST",
      body: JSON.stringify({ contact_address: contactAddress }),
    }),

  completeRecovery: (
    contactAddress: string,
    code: string,
    newPassword: string,
  ) =>
    request<components["schemas"]["AcceptedResponse"]>(
      "/api/auth/recovery/complete",
      {
        method: "POST",
        body: JSON.stringify({
          contact_address: contactAddress,
          code,
          new_password: newPassword,
        }),
      },
    ),

  listStories: () =>
    request<components["schemas"]["StoryListResponse"]>("/api/stories").then(
      (r) => r.stories,
    ),

  createStory: (body: CreateStoryRequest) =>
    request<StoryDetail>("/api/stories", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  getStory: (storyId: string) =>
    request<StoryDetail>(`/api/stories/${storyId}`),

  getTranscript: (storyId: string, limit = 50, offset = 0) =>
    request<components["schemas"]["TranscriptResponse"]>(
      `/api/stories/${storyId}/turns?limit=${limit}&offset=${offset}`,
    ).then((r) => r.turns),

  // Round 11 remediation (PR #126 P2): the play view must show the most
  // recently delivered turns, not always the first page -- a story past the
  // default page size otherwise never shows new output on refresh even
  // though it was correctly persisted.
  getLatestTranscript: (storyId: string, limit = 50) =>
    request<components["schemas"]["TranscriptResponse"]>(
      `/api/stories/${storyId}/turns?limit=${limit}&latest=true`,
    ).then((r) => r.turns),

  // ADR-016b: start a configured Branching story (its opening and first
  // cards). A repeat answers "already_started" without any provider call.
  beginStory: (storyId: string) =>
    request<BeginStoryResponse>(`/api/stories/${storyId}/begin`, {
      method: "POST",
    }),

  // sheetCorrection: the Turn only settles the held sheet correction; the
  // server checks the hold, supplies the words and decides any waiver.
  submitTurn: (
    storyId: string,
    userInput: string,
    movePath?: MovePath,
    sheetCorrection?: boolean,
  ) =>
    request<TurnSubmissionResponse>(`/api/stories/${storyId}/turns`, {
      method: "POST",
      body: JSON.stringify({
        user_input: userInput,
        schema_version: 1,
        ...(movePath ? { move_path: movePath } : {}),
        ...(sheetCorrection ? { sheet_correction: true } : {}),
      }),
    }),

  // Issue #211: read-only. A story with no active scene answers null.
  getScene: (storyId: string) =>
    request<SceneView>(`/api/stories/${storyId}/scene`).catch(
      (err: unknown) => {
        if (err instanceof ApiRequestError && err.status === 404) return null;
        throw err;
      },
    ),

  getVisibleState: (storyId: string) =>
    request<components["schemas"]["VisibleStateResponse"]>(
      `/api/stories/${storyId}/visible-state`,
    ).then((r) => r.visible_state ?? null),

  submitSetup: (storyId: string, body: SetupRequest) =>
    request<components["schemas"]["SetupResponse"]>(
      `/api/stories/${storyId}/setup`,
      { method: "POST", body: JSON.stringify(body) },
    ),

  getSetupState: (storyId: string) =>
    request<components["schemas"]["SetupStateResponse"]>(
      `/api/stories/${storyId}/setup`,
    ).then((r) => r.setup_state ?? null),

  listPersonas: () => request<PersonaGallery>("/api/personas"),

  // ADR-015c: typed RPG setup operations. None calls a provider or settles.
  getRpgSetup: (storyId: string) =>
    request<RpgSetupView>(`/api/stories/${storyId}/rpg/setup`),

  confirmWorld: (storyId: string, expectedWorldRevision: number) =>
    request<RpgSetupView>(`/api/stories/${storyId}/rpg/setup/confirm-world`, {
      method: "POST",
      body: JSON.stringify({ expected_world_revision: expectedWorldRevision }),
    }),

  selectRulesPackage: (storyId: string, packageUuid: string) =>
    request<RpgSetupView>(`/api/stories/${storyId}/rpg/setup/rules-package`, {
      method: "POST",
      body: JSON.stringify({ package_uuid: packageUuid }),
    }),

  acceptCharacter: (
    storyId: string,
    expectedCandidateRevision: number,
    preferences: RpgAcceptPreferences = {},
  ) =>
    request<RpgSetupView>(
      `/api/stories/${storyId}/rpg/setup/accept-character`,
      {
        method: "POST",
        body: JSON.stringify({
          expected_candidate_revision: expectedCandidateRevision,
          ...preferences,
        }),
      },
    ),

  // The Sojourner's own origin pick (an offered option key): a new candidate
  // revision to review before Accept.
  chooseOrigin: (
    storyId: string,
    expectedCandidateRevision: number,
    choose: string[],
  ) =>
    request<RpgSetupView>(`/api/stories/${storyId}/rpg/setup/origin-choice`, {
      method: "POST",
      body: JSON.stringify({
        expected_candidate_revision: expectedCandidateRevision,
        choose,
      }),
    }),

  // Confirms exactly what the GM's summary presented, at its revision.
  completeRpgSetup: (storyId: string, expectedConfigurationRevision: number) =>
    request<RpgSetupView>(`/api/stories/${storyId}/rpg/setup/complete`, {
      method: "POST",
      body: JSON.stringify({
        expected_configuration_revision: expectedConfigurationRevision,
      }),
    }),

  // CRD Issue 15d. The repair sends evidence, and the picks and removals the
  // view offered (by key), against the reviewed revision; the server
  // computes the maximum. `confirm: false` previews.
  getRpgSheet: (storyId: string) =>
    request<RpgSheetView>(`/api/stories/${storyId}/rpg/sheet`),

  repairRpgSheet: (
    storyId: string,
    body: {
      expected_sheet_revision: number;
      hit_point_evidence: RpgSheetEvidence[] | null;
      choose?: string[];
      remove?: string[];
      // An exchange the view offered (grant_exchanges), by its keys.
      exchange?: RpgExchange;
      // A domain or forgoing (grant_specialize).
      specialization?: RpgSpecialization;
      // The order levels were gained (level_order_ask), level 1 first.
      level_order?: string[];
      confirm: boolean;
    } & RpgFeatPreferences,
  ) =>
    request<RpgSheetView>(`/api/stories/${storyId}/rpg/sheet/repair`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // A level in a class held. A "rolled" die is the server's, rolled only on
  // confirm; or, under player_rolls, confirming stores the request and
  // `roll` later sends the player's result against it.
  advanceRpgSheet: (
    storyId: string,
    body: {
      expected_sheet_revision: number;
      class_record_key: string;
      method: "fixed" | "rolled";
      confirm: boolean;
      roll?: number;
      // The kinds of weapon an offer's Weapon Mastery asks for.
      weapon_mastery?: string[];
      // The subclass and Primal Knowledge skill an offer asks for; or, when
      // it offers exchanges instead, one of them.
      subclass?: string;
      primal_knowledge?: string;
      exchange?: RpgExchange;
      // With neither offered (primal_knowledge_fallback): a domain or forgoing.
      specialization?: RpgSpecialization;
      // With Primal Knowledge: the skills whose hidden checks use Strength.
      primal_strength?: string[];
      // With heroic_inspiration_preference_offered: spend Heroic Inspiration
      // on a hidden D20 Test's natural 1 (absent: save it).
      heroic_inspiration_hidden_reroll?: "reroll_natural_1";
      // With heroic_warrior_preference_offered: decline Heroic Warrior's
      // Heroic Inspiration as a hidden turn begins (absent: gain it).
      heroic_warrior_hidden_turn?: "decline";
      // With uncanny_metabolism_preference_offered: use Uncanny Metabolism on
      // a hidden Initiative roll when it regains anything (absent: save it).
      uncanny_metabolism_hidden_initiative?: "use";
      // With tactical_mind_preference_offered: risk a use of Second Wind on
      // a hidden failed ability check (absent: keep the use).
      tactical_mind_hidden_fail?: "spend";
      // Option keys of the offer's gain_choices: what the level newly opens
      // and must be made with it (a further Weapon Mastery kind, Expertise).
      choose?: string[];
    },
  ) =>
    request<RpgSheetView>(`/api/stories/${storyId}/rpg/sheet/advance`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Primal Knowledge's standing hidden-check preference, set between checks:
  // the skills (of primal_strength_options) whose hidden checks use Strength.
  setRpgPrimalPreference: (
    storyId: string,
    body: { expected_sheet_revision: number; primal_strength: string[] },
  ) =>
    request<RpgSheetView>(
      `/api/stories/${storyId}/rpg/sheet/primal-preference`,
      { method: "POST", body: JSON.stringify(body) },
    ),

  // Heroic Inspiration's standing hidden-roll preference, offered once the
  // GameMaster has given the character Heroic Inspiration (null: saved).
  setRpgHeroicInspirationPreference: (
    storyId: string,
    body: {
      expected_sheet_revision: number;
      heroic_inspiration_hidden_reroll: "reroll_natural_1" | null;
    },
  ) =>
    request<RpgSheetView>(
      `/api/stories/${storyId}/rpg/sheet/heroic-inspiration-preference`,
      { method: "POST", body: JSON.stringify(body) },
    ),

  // Only One Base AC, recorded between rolls: one of base_armor_class_options.
  setRpgBaseArmorClass: (
    storyId: string,
    body: {
      expected_sheet_revision: number;
      base_armor_class: components["schemas"]["RpgBaseArmorClassRequest"]["base_armor_class"];
    },
  ) =>
    request<RpgSheetView>(
      `/api/stories/${storyId}/rpg/sheet/base-armor-class`,
      { method: "POST", body: JSON.stringify(body) },
    ),

  getPendingInteraction: (storyId: string) =>
    request<components["schemas"]["PendingInteractionResponse"]>(
      `/api/stories/${storyId}/rpg/pending-interaction`,
    ).then((r) => r.interaction ?? null),

  submitRoll: (storyId: string, body: RollSubmission) =>
    request<PendingInteraction>(`/api/stories/${storyId}/rpg/rolls`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  applyAdjustment: (storyId: string, body: RollAdjustmentRequest) =>
    request<PendingInteraction>(`/api/stories/${storyId}/rpg/adjustments`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  submitDecision: (storyId: string, body: DecisionSubmission) =>
    request<PendingInteraction>(`/api/stories/${storyId}/rpg/decisions`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // A turn: the server selects the access path and settles as for any turn.
  // 409 action_sequence_already_completed is success-equivalent (15b-32).
  resumeSequence: (storyId: string, sequenceId: string) =>
    request<TurnSubmissionResponse>(
      `/api/stories/${storyId}/rpg/sequences/${sequenceId}/resume`,
      { method: "POST" },
    ),

  // CRD Issue 20. Every settings operation returns the refreshed account
  // view. The raw key travels only in this request body -- never a URL,
  // never returned, never stored by the client.
  getAccount: () => request<AccountStatus>("/api/account"),

  saveCredential: (provider: ByokProviderName, apiKey: string) =>
    request<AccountStatus>(`/api/account/byok/${provider}/credential`, {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    }),

  removeCredential: (provider: ByokProviderName) =>
    request<AccountStatus>(`/api/account/byok/${provider}/credential`, {
      method: "DELETE",
    }),

  setProviderEnabled: (provider: ByokProviderName, enabled: boolean) =>
    request<AccountStatus>(`/api/account/byok/${provider}/enabled`, {
      method: "PUT",
      body: JSON.stringify({ enabled }),
    }),

  setOpenRouterModel: (modelIdentifier: string | null) =>
    request<AccountStatus>("/api/account/byok/openrouter/model", {
      method: "PUT",
      body: JSON.stringify({ model_identifier: modelIdentifier }),
    }),

  // The only operation here that contacts a provider.
  validateCredential: (provider: ByokProviderName) =>
    request<AccountStatus>(`/api/account/byok/${provider}/validate`, {
      method: "POST",
      body: JSON.stringify({ acknowledge_provider_contact: true }),
    }),
};

// CRD Issue 22: Story and account-wide export/deletion, requester side. The
// subject is always the signed-in (or local) owner -- never chosen here.
export type DataRequest = components["schemas"]["DataRequestDTO"];
export type DeletionPreview = components["schemas"]["DeletionPreviewResponse"];
export type ConfirmDeletionResult =
  components["schemas"]["ConfirmDeletionResponse"];

export const dataRequests = {
  list: () =>
    request<components["schemas"]["DataRequestListResponse"]>(
      "/api/data-requests",
    ).then((r) => r.requests),

  get: (requestId: string) =>
    request<DataRequest>(`/api/data-requests/${requestId}`),

  create: (
    kind: DataRequest["kind"],
    scope: DataRequest["scope"],
    storyId: string | null = null,
  ) =>
    request<DataRequest>("/api/data-requests", {
      method: "POST",
      body: JSON.stringify({ kind, scope, story_id: storyId }),
    }),

  preview: (requestId: string) =>
    request<DeletionPreview>(
      `/api/data-requests/${requestId}/deletion-preview`,
    ),

  // The password travels only in this body (remote account deletion).
  confirm: (
    requestId: string,
    expectedRevision: number,
    scopeRevision: string,
    password: string | null,
  ) =>
    request<ConfirmDeletionResult>(`/api/data-requests/${requestId}/confirm`, {
      method: "POST",
      body: JSON.stringify({
        expected_revision: expectedRevision,
        scope_revision: scopeRevision,
        password,
      }),
    }),

  // Local owner only: authorize and run their own request.
  executeLocal: (requestId: string, expectedRevision: number) =>
    request<DataRequest>(`/api/data-requests/${requestId}/execute`, {
      method: "POST",
      body: JSON.stringify({ expected_revision: expectedRevision }),
    }),

  artifactUrl: (requestId: string) =>
    `/api/data-requests/${requestId}/artifact`,

  // Replace a receipt code whose confirmation response was lost (before
  // closure only; the old code stops working).
  reissueCredential: (requestId: string, password: string) =>
    request<ConfirmDeletionResult>(
      `/api/data-requests/${requestId}/receipt-credential`,
      { method: "POST", body: JSON.stringify({ password }) },
    ),

  // Post-closure status: the one-time credential, never the ID alone.
  receipt: (requestId: string, credential: string) =>
    request<DataRequest>("/api/data-requests/receipt", {
      method: "POST",
      body: JSON.stringify({ request_id: requestId, credential }),
    }),
};

// CRD Issue 22: Owner-administrator support. Staff requests never end the
// ordinary session view: a staff 401 means only the staff session ended.
export type AdminAccountView =
  components["schemas"]["AdminAccountViewResponse"];
export type EntitlementHistory =
  components["schemas"]["EntitlementHistoryResponse"];
export type SupportOperation =
  components["schemas"]["SupportOperationResponse"];
export type AdjustmentPreview =
  components["schemas"]["CreditAdjustmentPreviewResponse"];
export type AnomalyReport = components["schemas"]["AnomalyReportResponse"];
export type Anomaly = components["schemas"]["AnomalyDTO"];

function staff<T>(path: string, init?: RequestInit): Promise<T> {
  return request<T>(path, init, { staff: true });
}

function post(body: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(body) };
}

export const staffApi = {
  signIn: (contactAddress: string, password: string) =>
    staff<components["schemas"]["StaffSessionResponse"]>(
      "/api/admin/session",
      post({ contact_address: contactAddress, password }),
    ),

  signOut: () =>
    staff<components["schemas"]["StaffSessionResponse"]>("/api/admin/session", {
      method: "DELETE",
    }),

  account: (accountId: string) =>
    staff<AdminAccountView>(`/api/admin/accounts/${accountId}`),

  history: (accountId: string, afterSequence = 0, limit = 50) =>
    staff<EntitlementHistory>(
      `/api/admin/accounts/${accountId}/entitlement-history?after_sequence=${afterSequence}&limit=${limit}`,
    ),

  supportActions: (accountId: string) =>
    staff<components["schemas"]["SupportHistoryResponse"]>(
      `/api/admin/accounts/${accountId}/support-actions`,
    ),

  previewAdjustment: (
    accountId: string,
    hosted: string | null,
    topUp: string | null,
  ) =>
    staff<AdjustmentPreview>(
      `/api/admin/accounts/${accountId}/credit-adjustments/preview`,
      post({ hosted_credit_delta: hosted, top_up_credit_delta: topUp }),
    ),

  // Never retried automatically: an uncertain outcome is read back with
  // operationStatus under the same operation ID.
  adjust: (
    accountId: string,
    operationId: string,
    hosted: string | null,
    topUp: string | null,
    reason: string,
    expectedLastEventId: string | null,
  ) =>
    staff<SupportOperation>(
      `/api/admin/accounts/${accountId}/credit-adjustments`,
      post({
        operation_id: operationId,
        hosted_credit_delta: hosted,
        top_up_credit_delta: topUp,
        reason,
        expected_last_entitlement_event_id: expectedLastEventId,
      }),
    ),

  operationStatus: (operationId: string) =>
    staff<SupportOperation>(`/api/admin/support-operations/${operationId}`),

  dataRequests: () =>
    staff<components["schemas"]["DataRequestListResponse"]>(
      "/api/admin/data-requests",
    ).then((r) => r.requests),

  // A privileged approval always carries a nonblank operator reason.
  approve: (requestId: string, expectedRevision: number, reason: string) =>
    staff<DataRequest>(
      `/api/admin/data-requests/${requestId}/approve`,
      post({ expected_revision: expectedRevision, reason }),
    ),

  reject: (
    requestId: string,
    expectedRevision: number,
    reasonCode: components["schemas"]["RejectDataRequest"]["reason_code"],
    reason: string,
  ) =>
    staff<DataRequest>(
      `/api/admin/data-requests/${requestId}/reject`,
      post({
        expected_revision: expectedRevision,
        reason_code: reasonCode,
        reason,
      }),
    ),

  execute: (requestId: string, expectedRevision: number) =>
    staff<DataRequest>(
      `/api/admin/data-requests/${requestId}/execute`,
      post({ expected_revision: expectedRevision }),
    ),

  finalize: (requestId: string) =>
    staff<DataRequest>(`/api/admin/data-requests/${requestId}/finalize`, {
      method: "POST",
    }),

  anomalies: () => staff<AnomalyReport>("/api/admin/anomalies"),

  noteAnomaly: (
    anomalyId: string,
    state: components["schemas"]["AnomalyNoteRequest"]["state"],
    noteCode: components["schemas"]["AnomalyNoteRequest"]["note_code"],
    noteText: string | null,
  ) =>
    staff<Anomaly>(
      `/api/admin/anomalies/${encodeURIComponent(anomalyId)}/notes`,
      post({ state, note_code: noteCode, note_text: noteText }),
    ),

  retentionSweep: () =>
    staff<components["schemas"]["RetentionSweepResponse"]>(
      "/api/admin/maintenance/retention-sweep",
      { method: "POST" },
    ),
};
