# ADR-015: RPG Mode Integration — Adjudication Loop, Bounded d20 Adapter, Dice Rails, and Visible State

**Issue:** CRD Issue 15 — RPG Mode Integration  
**GitHub:** #105  
**Date:** 2026-06-20  
**Status:** Accepted

---

## Context

CRD Issue 15 ships the RPG Adjudication Loop, bounded d20 Rules System Adapter,
deterministic dice rails, `gm_cheating = off` enforcement, and visible-state
payload/DTO for RPG mode. It does not modify the core Sojourn orchestration
pipeline (Planner → Writer → Extractor → Contradiction). RPG mode is a
mode-specific orchestration override layered around an unchanged pipeline core.

Two architectural questions were pre-decided by the owner before implementation
began (Forks A and B). This ADR records those decisions plus eight implementation
decisions made to resolve scope and boundary questions during Issue 15.

---

## Pre-Decided: Fork A — Adjudication Pass Position (A1)

**Decision:** Implement a distinct `RPG_ADJUDICATION` pass that runs after Planner
and before Writer.

**Rationale (owner-decided):** Planner stays mode-agnostic. Writer stays
single-pass. Adjudication facts are available to Writer as a ledger forward, not
as a second Writer pass or a Writer mutation.

**Consequence:** A1 is the implementation target. The `RPG_ADJUDICATION` pass is
a mode-specific orchestration override, not a pipeline edit.

---

## Pre-Decided: Fork B — Sheet Mutation Application Path (B1)

**Decision:** Trust-relevant sheet mutations (HP changes, resource expenditure,
spell-slot use, condition application, and similar) are applied by code from the
resolved adjudication record and the d20 adapter. They are applied inside the 12c
outer transaction, after the provisional Turn row exists. They are outside the
Extractor proposal path — Extractor owns narrative canon proposals; the d20
adapter owns mechanical sheet mutations.

**Rationale (owner-decided):** Sheet mutations from rolls must be deterministic
and auditable. Routing them through Extractor would intermix narrative-canon
proposal semantics with trust-critical numeric state.

**Consequence:** B1 is the implementation target. `ResolvedAdjudicationRecord`
feeds `rpg_roll_audit` rows and `sheet_effects`; it never enters the Extractor
input.

---

## Decision 1: Transaction lifecycle for provisional records, audit rows, and sheet effects

**Decision:** The mechanical state written by the RPG Adjudication Loop lives
entirely inside the existing 12c outer transaction (`session.begin()`). The
sequence inside the transaction is:

1. Adjudication pass runs; all resolved records are provisional in-memory.
2. Writer produces narrative output (receives only the Writer-facing view).
3. Provisional Turn row is created (turn_id now exists).
4. `rpg_roll_audit` rows are written after the provisional turn_id exists.
5. `sheet_effects` are applied to the character sheet via the d20 adapter.
6. On delivery, the outer transaction commits: Turn, audit rows, and sheet
   mutations all persist together.
7. On block (Output Safety, Contradiction, provider refusal, pipeline error):
   the existing 12c rollback removes Turn, audit rows, and sheet mutations
   atomically. No audit rows survive a blocked turn.

`PendingRollRequest` rows (player-roll announce) are written inside the outer
transaction as part of turn creation. They persist for "pending" turns
(disposition `DELIVERED` with a pending-roll Turn shape). They are not written
before the provisional Turn row.

**Rationale:** Using the existing 12c outer transaction removes the need for a
second transaction model. Rollback safety is inherited. A blocked turn leaves no
audit residue.

> **CRD Issue 22 lifecycle amendment (Owner-accepted 2026-10-17)** — applies to Decision 1's
> delivery transaction and Decision 4's “immutable single source of truth for outcome and
> `sheet_effects`”. Authority: [CRD Issue 22 #206](https://github.com/AfterworldsAI/afterworlds/issues/206),
> the [accepted lifecycle ADR amendment contract, revision 1](https://github.com/AfterworldsAI/afterworlds/issues/206#issuecomment-6246562569)
> and the [field/store retention matrix, revision 1](https://github.com/AfterworldsAI/afterworlds/issues/206#issuecomment-6246563742);
> repository copies in `docs/architecture/crd-issue-22-governing/`.
>
> **Superseded portion:** neither decision for a live Story. Immutability of final audit and sheet
> content is superseded only for confirmed terminal erasure of the entire Story/account.
>
> **Inserted clause:** “Delivery still atomically commits Turn, RPG final audit and sheet effects; a
> block still rolls them back. For confirmed terminal erasure of the entire Story/account, fence
> continuing work and dispose of scoped final audit/sheet content through the reviewed lifecycle
> path. This does not reverse a delivered result in a live Story, falsify hidden-roll history while
> retained, reroll or refund. The minimized receipt has IDs/counts, not hidden results or full
> snapshots.”
>
> **Preserved:** mechanical truth and hidden/player visibility for live Stories.
>
> **Common amendment clause (verbatim):** Ordinary operation retains this ADR's append-only, immutable, transactional, replay and provenance requirements. A verified, explicitly confirmed Story or account-wide terminal deletion, or an approved record's retention expiry, is a separately authorized lifecycle operation. It may remove only inventoried in-scope content or expired minimized records through the owning service and a reviewed migration/maintenance contract. The operation records trusted actor, subject/scope, confirmation and source revision, policy version, exact affected classes/counts, per-store progress, timestamps and verification in minimized append-safe receipts. It fences new work, preserves unrelated subjects, shared Rules Packages, current money/access reconstructability and perpetual BYOK rights, and prevents restore, replay, delayed jobs and reindex from resurrecting erased data. Existing database UPDATE/DELETE triggers are not simply disabled by an ad hoc administrator action; the reviewed lifecycle path must preserve ordinary immutability and have tests for its exceptional behavior. An operational receipt is not a retained copy of narrative, provider, RPG or credential payload. This exception neither resolves gameplay cancellation/expiration/rewind nor creates a refund, credit repair, payment event or new entitlement path. Backups and legal exceptions follow the accepted CRD Issue 22 matrix; final deletion cannot be claimed before verified backup disposition.
>
> A service that cannot meet the approved 7-day live or overall 30-day backup deletion limit is an
> unmet prerequisite, not grounds for an implicit extension.

---

## Decision 2: `RPG_ADJUDICATION` pass identity

**Decision:** `RPG_ADJUDICATION` is a new value in both `PipelinePassId`
(`entitlement/enums.py`) and `PassIdentifier` (`pipeline/_refusal.py`). It uses
Haiku-tier model selection by default (entry in `PASS_TIER_DEFAULTS`). It uses
the same turn-bound `ProviderAdapter` as other passes. It is settled through the
existing structured-output / tool-use machinery (Issues 10/11).

**Rationale:** Reusing the existing structured-output machinery and
`TurnProviderBinding` avoids forking provider resolution or response parsing.
Haiku-tier is appropriate for proposal extraction (short, schema-bounded output).

**Consequence:** `TurnCostPolicy.extract_snapshots` must be extended to include
the adjudication pass token snapshot when present. The cost is charged on
`DELIVERED` turns via the existing credit deduction path.

---

## Decision 3: Roll-authorship invariant — schema-first enforcement

**Decision:** Roll-authorship is enforced structurally before prompt discipline.
`RollProposal` carries no result field, no DC field, no numeric modifier field,
and no advisory numeric field of any kind. `difficulty_reference_note` is a
non-authoritative textual hint only. Any numeric DC is sourced by code from the
rule slice, house-rule overrides, or adapter policy, or is set to `None` /
`outcome = "undetermined"`. A model that author-hallucinates a number cannot
embed it in a `RollProposal` because the schema provides no such field.

**Rationale:** Prompt discipline is a secondary defense. Schema enforcement
prevents structural violations regardless of prompt failures.

---

## Decision 4: `gm_cheating = off` enforcement

**Decision:** When `gm_cheating = off`, `ResolvedAdjudicationRecord` is the
immutable single source of truth for outcome and `sheet_effects`. Writer prose
that contradicts a resolved result changes neither the audited result nor the
applied sheet mutations — in both directions, including climactic moments.
`gm_cheating_at_roll` is snapshotted into `ResolvedAdjudicationRecord` at
resolution time and is immutable thereafter.

Writer output that overstates or understates a resolved outcome is a prose
continuity issue for the Contradiction Checker, not a mechanical-truth violation.
The mechanical truth is already locked in the record.

**Rationale:** `gm_cheating = off` is a player-trust invariant, not a preference.
Code enforcement (not prompt-only) is required.

> *CRD Issue 22 lifecycle amendment (2026-10-17):* immutability here is unchanged for live Stories;
> terminal erasure of an entire Story/account follows the amendment recorded under Decision 1.

---

## Decision 5: Hidden-roll handling

**Decision:** Hidden rolls are backend-visible but player-facing nulled.
`ResolvedAdjudicationRecord.visibility = RollVisibility.HIDDEN` flows through
the full audit path (total, dc, outcome, source, sheet_effects all recorded).
`WriterAdjudicationView` for a hidden roll has `total = None`, `dc = None`, and
`player_facing_summary` describing only what the character perceives from the
outcome — never the roll number, target number, mechanical reason, or hidden
actor.

`hidden_modifier_present` on `PendingRollRequest` is internal-only. It must never
appear in `WriterAdjudicationView`, `RpgVisibleState`, player-facing prompts, or
delivered output.

**Rationale:** Hidden rolls exist because the character has no in-world awareness
that a check is occurring. The audit record must be complete; the player-facing
view must be filtered.

---

## Decision 6: Safety-skip predicate interaction

**Decision:** Adding `RPG_ADJUDICATION` as a `PipelinePassId` does NOT change the
`CapabilityProfileAwareSafetyPolicy` skip predicate. The predicate is driven by
eligible Writer routes and `request_risk_signal`, not by pass identity. Confirmed
by source inspection of `pipeline/provider/_routing.py`.

**Rationale:** The Safety skip predicate was designed to be provider- and
pass-count-agnostic. Adding a new pass id that is not a Writer pass does not
affect it.

**Consequence:** The Safety-skip predicate requires no change for Issue 15. If a
future issue requires the adjudication pass to affect Safety routing, that is a
new owner decision requiring a new ADR.

---

## Decision 7: Bounded d20 / no-ingestion-mechanics boundary

**Decision:** Code owns deterministic RPG rails and auditability. The bounded d20
Rules System Adapter is hand-authored and covers d20 semantics only: modifier
assembly from sheet + rule slice + `RuleOverride`s, DC verification from
authoritative sources, degree-of-success calculation, advantage/disadvantage
via `DiceService`, and audit-record construction. Rules ingestion does not
generate executable mechanics. A Rules Package may be ingested and queried
without a compatible adapter, but it cannot be offered as a fully adjudicated
system without one.

The adapter returns `outcome = "undetermined"` when the mechanic is outside the
supported boundary, rather than inventing a result.

**Rationale:** The adapter-specific-mechanics boundary was established during the
RPG dice-handling Known Unknown resolution. Hand-authored adapters prevent
mechanic drift and keep auditability deterministic.

**Forward reference (ADR-005d, 2026-07-30):**
[ADR-005d](adr-005d-complete-typed-mechanical-authority.md) supplies the typed
Rules Package authority a later CRD Issue 15c adapter verifies against, and keeps
representation separate from execution: projection publication never converts
`undetermined` into adapter support. Adjudication records the exact effective
binding — package, release, mechanical projection, and override set — that
supplied its authority. This decision's boundary is unchanged.

**Forward reference (CRD Issue 15c, 2026-10-11):** under ADR-005c Decision 6
and #191 (AC4, AC5), the backend adapter no longer returns `undetermined` for
a mechanic outside its boundary: an unsupported, uncertified or authority-less
mechanic is refused with a typed error, and `undetermined` is reserved for
expressly admitted behavior (an Initiative roll with no comparison). The
hand-authored, bounded adapter boundary of this decision is unchanged. See
[`issue-15c-bounded-d20.md`](../architecture/issue-15c-bounded-d20.md).

**Coverage obligation (CRD Issue 15d, #231, 2026-12-05):** the Owner confirmed
that full SRD 5.2.1 playability in RPG Mode is a v1 release requirement. The
adapter stays hand-authored and code-owned (this decision is unchanged), but
its boundary is no longer the v1 boundary: every mechanically substantive
record and component of the accepted 5d successor is a row of the generated
source-to-play inventory
([`issue-15d-srd-inventory/`](../architecture/issue-15d-srd-inventory/)), and a
release requires that inventory's release check to report zero open rows. A
row closes only with linked proof bound to the current projection and adapter,
or as a non-mechanical or wholly GameMaster-judged clause the Owner approved
for its exact evidence digest. A typed refusal protects play but leaves its row
open. Historical exclusions of CRD Issues 15 and 15c are starting gaps wherever the
SRD supplies an in-scope rule. See
[`issue-15d-srd-playability.md`](../architecture/issue-15d-srd-playability.md).

---

## Decision 8: Active mechanical conditions/effects are sheet-owned concrete d20 state (owner decision)

**Decision:** Active conditions and active effects are owned by the concrete d20
character sheet layer, not by `RpgSessionState.combat_context.active_conditions`.

Implementation direction:
- Add active conditions/effects to the concrete `Dnd5eCharacterSheet` layer as a
  typed child DTO / sheet-owned child table (e.g., `Dnd5eActiveCondition`).
- Do not add condition semantics to `RpgCharacterSheetBase`. The base sheet
  stores structure; the active Rules Package and d20 adapter interpret mechanical
  meaning.
- Condition records carry sufficient structured metadata for v1 adjudication and
  visibility: condition/effect identifier, display label, source, visibility,
  duration/expiry policy, applied turn reference, and an optional Rules Package
  mechanical entity reference.
- Temporary conditions (frightened, poisoned, stunned, exhaustion, etc.) that
  survive an app/session restart are stored here. Fictional time, rest events,
  turn counters, or explicit clear effects remove them — not process/session
  lifecycle.
- Permanent or long-lived effects (curses, diseases, lingering injuries) use the
  same sheet-owned path with appropriate duration/expiry metadata.
- `RpgSessionState.combat_context.active_conditions` may be retained as
  non-authoritative combat scaffolding (e.g., initiative-linked duration counters,
  encounter-local views) but must not be the authoritative store.
- `SheetEffect.apply_condition` and `SheetEffect.clear_condition` target this
  sheet-owned child table/DTO.
- If a condition is narratively significant, the Extractor may record a Story
  Bible fact or event through the normal narrative canon path. That does not
  replace the sheet-owned mechanical record.

**Rationale:** Active conditions can survive session restarts (exhaustion carries
across a long rest; curses persist until removed). Owning them on session state
would lose them on process restart. The Issue 2a boundary is preserved: the base
sheet stores structure; the adapter interprets meaning.

---

## Decision 9: `RpgSessionState` extension — play status and session configuration

> **Addendum (2026-10-16): [ADR-015c](adr-015c-rpg-product-startup.md)** defines the product path that drives this sequence: the setup Writer envelope, code-owned world confirmation, Rules Package selection, typed character acceptance through the character service, and setup completion. The decision text below is unchanged.

**Decision:** `RpgSessionState` must carry the fields required for play-status
dispatch and per-session configuration:

- `play_status: Literal["setup", "in_play"]` — drives orchestration dispatch
  (setup path vs. adjudication path)
- `gm_cheating: bool` — snapshotted into `ResolvedAdjudicationRecord` at roll
  time; defaults to `True` per the prompt contract (`gm_cheating = on` is default)
- `tone: Literal["gritty", "balanced", "forgiving", "danger_free"]`
- `session_type: Literal["short_adventure", "campaign", "open_ended"]`
- `genre_flavor: str | None`
- `house_rules: str | None`
- `acceptable_content: str | None`
- `setup_phase: Literal["world_setup", "character_creation", "play_configuration",
  "complete"]` — tracks pre-play progress

These are session-configuration fields established during the pre-play sequence.
`play_status` transitions from `setup` to `in_play` when the character sheet is
adjudicable (`D20RulesSystemAdapter.is_adjudicable(sheet)` returns `True`) and
the pre-play sequence reaches `setup_phase = "complete"`.

**Rationale:** The orchestration override in Phase 5 dispatches on `play_status`
and reads `gm_cheating` at roll time. Without these fields on session state,
the dispatch and `gm_cheating_at_roll` snapshot have no authoritative source.

---

## Decision 10: `BLOCKED_PENDING_ROLL` disposition — supersedes prior scope note

**Decision (owner-accepted correction):** An earlier statement in the Issue 15
specification said that the `PipelineDisposition` set is unchanged by Issue 15.
That statement is superseded for the **pending-roll intercept case only**.

`BLOCKED_PENDING_ROLL` is an accepted disposition within `PipelineDisposition`
for the case where a Sojourner submits a new in-character action while a
`PendingRollRequest` is outstanding.

**What `BLOCKED_PENDING_ROLL` must do:**

- Return a disposition of `BLOCKED_PENDING_ROLL` that surfaces the outstanding
  pending roll to the caller.
- Redirect the Sojourner to supply the requested roll result before new in-character
  narration continues.

**What `BLOCKED_PENDING_ROLL` must NOT do:**

- Run the Planner, RPG adjudication, Writer, Extractor, or sheet-effect application
  for the intercepted action.
- Create a new narrative outcome Turn row or Node.
- Consume, modify, or expire the pending roll request.

**Interaction with OOC/config input:** Out-of-character and configuration inputs
arriving while a pending roll is outstanding may be answered normally (OOC short-
circuit path). The pending roll is preserved and the BLOCKED_PENDING_ROLL
intercept applies only to new in-character narrative actions.

**Rationale:** Allowing new in-character actions to bypass a pending-roll state
would create ambiguous canon (the narrative proceeds before the player's declared
result). Blocking is the correct response. Adding `BLOCKED_PENDING_ROLL` is a
narrow, well-scoped extension of the disposition set with no pipeline ownership
implications.

---

## Decision 11: Mode-aware OOC handler selection

**Decision:** `OrchestratorService._run_ooc()` accepts a `story_mode:
StoryMode` keyword argument and selects the OOC handler prompt at call time.
RPG mode uses `docs/prompts/rpg_ooc_handler.md`; all other modes fall back
to the generic `docs/prompts/ooc_handler.md`.  Both prompts are loaded at
`__init__` time and stored as instance variables to avoid per-turn I/O.

**What changed:** `_run_ooc()` gained a `story_mode` keyword-only parameter
and the call site in the main orchestration path passes the `story_mode`
already resolved by `_build_context()`.  `load_rpg_ooc_handler_prompt()` was
added alongside `load_ooc_handler_prompt()`.

**What must not change:** The OOC short-circuit shape itself is stable — no
new pipeline passes, no new disposition values, no change to the transaction
boundary.  Issues 16 and 17 should follow the same pattern for Branching and
Writing modes.

**Rationale:** `known_unknowns.md` required that any handler-selection path
change be documented in an ADR.  The change is narrow (one new parameter, one
conditional expression) but the path shape changed from unconditional to
mode-conditional, making a decision record appropriate.

**Amendment (CRD Issue 15d, #231, 8 December 2026): code-owned anomaly
replies.** Under the Owner decision on anomaly questions as relayed by the
CRD Issue 15d assignment (not quoted from the Owner), an RPG OOC question
about one unexpected outcome (an Experience Point award or a recent public
roll) is answered by code from the story's records before the RPG OOC handler
is called (`pipeline/rpg/ooc_outcomes`, wired by
`api/pipeline_wiring._make_rpg_ooc_outcomes`). It is read-only, makes no
provider call, and returns one fixed reply per typed verdict (`OocVerdict`):
the reply depends only on the records, never on the question's guess. A
question it does not recognize goes to the RPG OOC handler as before; a
check that fails to read the records is a pipeline error, never a guessed
reply and never charged (ADR-013). The short-circuit keeps its disposition (`OOC_HANDLED`) and transaction boundary;
the one addition is `ooc_verdict` on that result, which the hosted billing
amendment of ADR-013 reads (only `error` is waived), and a Turn admitted at
zero balance for a confirmed error whose own check does not return `error` is
a pipeline error with nothing written or charged (ADR-013). Details and evidence:
`docs/architecture/issue-15d-srd-playability.md`, "Combined #231 candidate".

---

## Decision 12: Places recorded from ordinary narration

> **Status: Accepted by the Owner (2026-12-06), for the mapper's M3 (#211, acceptance 16), on
> PR #234.** Proposed the same day. Decisions 1 to 11 are unchanged.

**Context:** #211's M3 asks that an ordinary story keep a map without anyone drawing it: geography the
narration describes is recorded coarse, refined to squares only when an action needs them, shown
exactly as established when the view opens, and found as the story left it when the party returns.
No pass so far reads places out of the Writer's prose, and no ADR says which pass may.

**Decision:** The Extractor reports places; the mapper records them; nothing else changes.

- **Who reads the prose.** In RPG Mode, with the scene map wired, the Extractor's forced tool gains a
  `spatial` array of typed place reports (enter a place, a room, a door, a thing, a ledge, a creature,
  a state change, something gone), and the Extractor's system blocks gain the places addendum
  (`docs/prompts/extractor_spatial.md`). Every other Extractor call is byte-for-byte as before: the
  plain tool, no addendum, and any `spatial` the model returns anyway is discarded.
- **Not canon.** Place reports never go through Story Bible routing or staging. They are handed back
  on the proposal set and recorded by `NarrationRecorder` as typed spatial updates on the story's
  spatial records, in the Turn's delivery-gated transaction, after the Turn's own moves. The Story
  Bible stays narrative canon and the Rules Package mechanical canon; the spatial record is neither.
  The mapper only records: no model call, no rules, no adjudication.
- **Coarse first.** A report is recorded at the story's precision, with no squares. A room gets
  squares only when a move needs them (the existing on-demand refinement, twice at most), with seeded
  fill for whatever the story left unsaid. A thing named after its room was drawn is settled on a
  seeded free square; nothing already drawn moves. The same seed and Turns give the same squares.
- **One record per place.** Each place the story names (by its name, ignoring case and a leading
  article) has its own record and seed. Entering a place makes its record the story's active scene;
  the others are kept, archived, exactly as left. A change the story tells of in another place
  (a door broken while the party is away) goes to that place's record.
- **No new place while play waits.** While a roll or reaction this Turn announced is pending, a report
  that would take the party to another place is dropped (Owner, 2026-12-05: "Everything is halted
  until the save or reaction is completed").
- **Never fails the story.** A report the map can't take (a name it doesn't know, a state for
  something that has none) is dropped and logged. Only a store failure fails the Turn.
- **Creatures are positions only.** A creature the narration places is a token marked as from the
  story (`story:` reference) with no stat block. Turning it into a game creature that can fight
  belongs to CRD Issue 15d's rules work, not the mapper.

**Stable prefix:** unchanged and still built once per Turn. The addendum is a system block of the
Extractor's own, placed after its own prompt; the scene text the Extractor sees is the pass-forward
entry the Planner and Writer already share.

**Known limits, deliberately left:** on return, the party's token stays on the square where it was
left; a departure the story doesn't name a destination for leaves the last place active; Branching
Mode is not asked yet, though the Owner has said Branching can have every RPG feature (see
Decision 13).

---

## Decision 13: Branching Mode keeps the same map

> **Status: Accepted by the Owner (2026-12-06), with Decision 14, on PR #236.** Proposed the same
> day for the mapper's M4 (#211, acceptance 17); its "rooms stay sketched" is changed by Decision 14.
> Decisions 1 to 12 are unchanged; Decision 12's rules hold for Branching except as stated here.

**Context:** #211's M4 asks that a Branching story keep the same map as an RPG story. The Owner has
said Branching Mode can have every feature RPG Mode has (creatures, combat, pits, ledges, light);
only adjudication differs: the story's judgment, based on what makes the story interesting and the
character's established abilities, never dice. Decision 12 recorded places from narration in RPG
Mode only, and the scene view, the per-Turn scene read and the party token were RPG-only.

**Decision:** Branching uses the same record, the same reports and the same view; the mapper still
only records.

- **Same reports.** On a Branching Turn with the recorder wired, the Extractor gets the same
  `spatial` array and the same places addendum (now version 2, titled for both modes), and the
  reports are recorded exactly as Decision 12 says, in the Turn's transaction.
- **Same scene for every pass.** Before the narrative passes, the active place's player-visible text
  view is added to the pass-forward ledger as `spatial_scene`, as RPG's consult does. It is a plain
  read: no model call, no move pricing, no dice, nothing staged. What happens in the scene is the
  Planner's and Writer's judgment; the map records what the narration then says.
- **The party is the Sojourner.** A Branching story has no character sheet, so the party token is
  `party:<story id>`, labelled "You". Narration never moves it within a room (Decision 12).
- **View only, for now.** The scene view serves Branching stories. With no character sheet there is
  no mover, so the view offers no reachable squares and a drawn route is still refused for anything
  but an RPG story. This is a stopping point, not a settled design: see open question 3. Rooms are
  laid out only when a drawn move needs them, so a Branching story's rooms stay sketched; the map
  pencils in each sketched room's ground and lists, in words, what the story has told of it (who is
  there, its ledges, pits and things, and the ways on). This reads only the player view.
- **Pits from narration (both modes).** A new `pit` report names a pit in a room. Its size is the
  story's, or 10 ft across and 10 ft deep when unstated (Owner, 2026-11-24). It is
  recorded coarse; when its room is laid out, it is dug inside the room, clear of the walls by a
  square, square-shaped indoors and a rough circle outdoors. A room too small for it stays coarse.
  A pit named after its room was drawn is dug on seeded free floor. A told-of pit is never hidden:
  the party knows of it.

**Planner output contract:** unchanged (acceptance 18). The Planner reads the scene; it sends the
mapper nothing new.

**Stable prefix:** unchanged; the scene text is a pass-forward entry, after the prefix.

**Open for the Owner (not decided here):**

1. *Per-branch history.* A place's revisions are linear, each recorded against the Turn's node. Today
   a Branching story has one node and no way to go back and choose again (ADR-016 Decision 6 defers
   branch traversal), so "a door open on one branch and closed on another" cannot arise in play yet.
   Either the record grows branches now, ready for traversal, or it waits for traversal.
2. *Spotting hidden pits.* A pit the story tells of is known. A pit hidden on a map supplied in
   advance needs a design for who knows hidden things in Branching and how the story's judgment that
   the Sojourner spotted one reaches the record.
3. *Drawing moves in Branching.* Drawing a route is the Sojourner's input, not adjudication, so the
   Owner's rule that Branching has every RPG feature suggests Branching should have it too. Pricing a
   route today reads Speed and Strength from a character sheet, which a Branching story lacks. Either
   a drawn route in Branching goes to the story as a stated intent, its outcome settled by judgment
   (with some stand-in for how far the Sojourner can go), or Branching stays view-only.

**Owner's answers (2026-12-06), taken up in Decision 14:** keep the map history per branch now, so
it is ready when going back to a fork comes after v1; Branching has every RPG feature, so drawing
moves comes to Branching, judged by the story; spotting hidden pits waits until something in a
Branching story can hide a pit.

---

## Decision 14: Drawn moves and per-branch maps in Branching Mode

> **Status: Accepted by the Owner (2026-12-06), for the mapper (#211, acceptance 17b), with
> Decision 13, on PR #236.** Proposed the same day. Decisions 1 to 13 are unchanged except as stated here.

**Context:** The Owner said yes to per-branch map history and confirmed that Branching has no way
to go back to a fork before v1 (ADR-016 Decision 6); that feature comes after v1, so the map should
be ready for it. The Owner's rule that Branching has every RPG feature, judged rather than rolled,
answers Decision 13's third question: the Sojourner draws moves in Branching too.

**Decision:**

- **Per-branch history.** A branch is the nodes from the story's root to the Turn's node. A place's
  latest revision on a branch is the newest one recorded at a node on that branch (or at no node);
  every read and every new revision in a Branching Turn is on its branch, so a door opened on one
  branch stays shut on another. Revision numbers stay one count per place. A new
  `spatial_scene_entries` table records which place a branch entered, at which node, so each branch
  keeps its own scene; a story with no entries reads the active place as before. Nothing in v1
  writes a branch tree yet, so every Branching story reads as one line today. Going back to a fork
  is not built here (ADR-016 Decision 6 still defers it).
- **Drawing a move is input; the story judges it.** In Branching the view offers every known square
  a route can reach from "You", with no Speed, no dash and no prices (`judged: true`); the
  Sojourner's screen says "The story judges how far you get." Before the Turn, Sojourn checks only
  what the drawing can know, as RPG's pre-check does: a stale view, a route that doesn't start at
  "You", a step that isn't a step, a wall or a solid thing, a known pit (refused unless the route
  starts in it: "say how you cross it"), and an occupied last square. Doors may be drawn through in
  any state; whether a shut or locked door stops the Sojourner is the story's call.
- **Every pass reads the intended move.** The route and what it crosses (doors and their states,
  things and creatures beside it) go into the pass-forward ledger with the scene, as "Intended
  move (drawn)". No roll, no model call, nothing staged before the narration.
- **The move goes as far as the prose lets it.** A new Extractor report, `stop`, says the prose kept
  the Sojourner from finishing the move: beside a named thing, ledge, pit or creature, or, with
  nothing named, where they started. It is reported only in Branching, only when there is a drawn
  move (the places addendum is now version 3). After the narration the mapper moves "You" to the
  route's end, or to the first square beside what the stop names (where they started, if that is
  already beside it; nowhere, if the line never comes beside it), then never past a step the map
  blocks (a shut door, a wall, a solid thing, any pit), then back to a free square. A move of no
  squares is recorded as no move. The squares passed are marked explored. The mapper still only
  records.
- **The Sojourner's room is laid out.** This changes Decision 13's "rooms stay sketched": when the
  story puts "You" in a sketched room, the room is laid out after that Turn, as RPG lays it out, so
  the next Turn has squares to draw on. Other rooms stay sketched. Light limits what is explored:
  in the dark, the squares beside "You" at each step of the settled move become known. (An RPG move
  marks only what is seen from where it ends; that gap is noted for its own change, not made here.)
- **Not changed:** a Branching story with no map service wired, or no map, refuses a drawn route as
  before; RPG's priced moves are untouched; the Planner output contract and the stable prefix are
  unchanged.

**Still open:** spotting hidden pits (Decision 13's second question) waits until something in a
Branching story can hide a pit. A hidden pit already stops a judged move in the mapper's
settling, so a pit the Sojourner didn't know of never lets them walk over it.

---

## Decision 15: Heights on the map

> **Status: Proposed (2026-12-31), for the mapper's half of flight (#211).** Decisions 1 to 14 are
> unchanged except as stated here. The Owner approved building it on 30 December 2026, and chose that
> doorways have a width and a height (5 ft by 7 ft when unstated) and that reach counts up and down.

**Context:** Creatures fly, climb and stand above one another, and the map knew only squares. The rules
for flying are CRD Issue 15d's; where everything is, up and down, is the map's.

**Decision** (the full design is `docs/architecture/mapper-flight.md`):

- **The record holds exact heights**: a creature's when it isn't standing on its square's surface, a
  room's ceiling, a doorway's width and height, the underside and top of what is raised or overhead, and
  a wall's top. A height nobody gave is unknown, never guessed.
- **The Planner may give heights** for what a beat brings in for the first time. This changes Decision 13's
  "Planner output contract: unchanged": the plan gains one optional field, `heights`, left out of the
  serialized plan when empty. It fills only what the story has not said. The mapper still only records.
- **Narration gives them too.** The places addendum (version 5) adds ceilings, door sizes, undersides,
  beams, and a `height` report for who rises, sinks, lands or falls. In RPG Mode it lifts only creatures
  the story itself placed; the party's and the game's own creatures move by the rules.
- **Distance, reach, sight and cover count up and down** wherever the map reports them. On level ground
  nothing changes.
- **RPG Mode refuses a flight** until the rules side plays one. **Branching Mode judges it**, as Decision 14
  does any drawn move: the view offers flying controls (`flying: true`), and the story decides whether the
  Sojourner can fly the line.

**Stable prefix:** unchanged.

---

## Consequences

- `PipelinePassId.RPG_ADJUDICATION` is added to `entitlement/enums.py`
- `PassIdentifier.RPG_ADJUDICATION` is added to `pipeline/_refusal.py`
- `PASS_TIER_DEFAULTS[PipelinePassId.RPG_ADJUDICATION] = ModelTier.HAIKU` in
  `entitlement/policy.py`
- `OrchestrationResult` gains `rpg_visible_state: RpgVisibleState | None`; the
  disposition-matrix invariant validator gains an RPG branch
- `Dnd5eCharacterSheet` gains a typed active-condition relationship
  (`Dnd5eActiveCondition` or equivalent child table)
- `RpgSessionState` gains play-status and session-configuration fields (migration)
- `rpg_roll_audit` table added (append-only, raw-SQL UPDATE/DELETE triggers)
- `pending_roll_request` table added
- `RpgVisibleState`, `WriterAdjudicationView`, `ResolvedAdjudicationRecord`,
  `RollProposal`, `AdjudicationProposalOutput`, `DiceResult`, `SheetEffect`,
  `PendingRollRequest` models added
- `DiceService` protocol + `SystemRandomDiceService` added
- `D20RulesSystemAdapter` added
- `RpgAdjudicationPassService` added
- `RpgVisibleStateService` protocol + implementation added
- `docs/prompts/rpg_adjudication.md` added
- RPG OOC protocol replaces 12c placeholder for RPG mode
- `known_unknowns.md` updated: mode-specific OOC partially resolved for RPG;
  pending-roll rewind/cancel added as new deferred item; frontend stack entry
  already resolved
- (Decision 12) `ExtractorProposalSet.spatial`, `models/spatial_narration.py`,
  `docs/prompts/extractor_spatial.md`, `mapper/narration.py` and
  `pipeline/rpg/spatial_narration.py` added; `store.begin_scene` can open a place's record without
  making it active, and `store.place_record` reads one place's record
- (Decision 13) `PitReport` and the mapper's `AddPit` update added; a `Pit` may be coarse (no squares,
  held to an area); `NarrationRecorder.scene_text` added; the places addendum is version 2
- (Decision 15) `mapper/heights.py` and `mapper/flight.py` added; `PlannerOutput.heights`,
  `PlannedHeights` and `HeightReport` added; `MovePathDTO.z_ft` and `SceneAllowanceDTO.flying` added;
  the places addendum is version 5
