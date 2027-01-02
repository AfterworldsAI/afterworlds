# ADR-015b: Structured RPG Roll Instructions, Action-Resolution Sequences, and Player-Roll Lifecycle Completion

**Issue:** CRD Issue 15b — corrective extension to CRD Issue 15 / ADR-015
**GitHub:** #127
**Date:** 2026-07-13
**Status:** Proposed — Phase 1 (this document) requires explicit owner acceptance and merge before Phase 2
(`feature/issue-15b-structured-roll-lifecycle`) may begin.

> **Status note (2026-10-11, CRD Issue 15c):** this ADR was accepted and merged through PR #128; the
> `Proposed` line above is historical. CRD Issue 15c discharges only the backend-roll part of
> supersession item 7: it constructs the adjudication and dice services in `create_app()` for
> shown/hidden rolls and wires no pending-roll service. Player-roll routes, pending construction,
> adjustments, decisions, resume and the persisted action-resolution sequence remain CRD Issue
> 15b/19b's; PR #129 stays frozen. The seam is recorded in
> [`issue-15c-bounded-d20.md`](../architecture/issue-15c-bounded-d20.md).

> **Status note (2026-10-14, CRD Issue 15b contest amendment — proposed):** Group 17 (15b-37) below
> proposes how #127 acceptance criterion 8 is executed. Its text is unchanged and stays positive
> execution. The Owner adopted the SRD 5.1 contest procedure as an explicit supplement
> ([Owner Decision 2026-10-14](owner-decision-2026-10-14-contest-supplement.md)). Group 17 and the two
> authority candidates it depends on, S1 and C9, are proposals. They await independent review, exact
> semantic acceptance and Owner acceptance of the whole PR. No contest executes until those land and
> are recorded. PR #129 stays frozen. *(Superseded by the acceptance note below; kept as history.)*

> **Status note (2026-10-14, Owner acceptance):** the Owner accepted PR #194 (head `5d05f473`, CI
> run `38555377777` green) and the native C9 review packet, including the proposed combat Action
> cost: *"I accept PR #194 and the native review packet, including the proposed combat Action cost.
> Check CI and prepare the next whole 15b PR. Preserve #129’s explicit resume gate; no merges or
> shared-runtime operations."* Receipt:
> `.claude/review-notes/issue-15b-c9-recording/owner-acceptance-2026-10-14.md`.
> - **Accepted:** Group 17 (15b-37) as written below, S1 (`c232a786…`) and C9 r2 (`a3d40545…`), and
>   the Action-cost policy recorded under *Action accounting*.
> - **Authority landing gate (gate 2 below), done in the next 15b PR:** the C9 successor is recorded
>   natively (`srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json`, `01729b53…`, projection `3703faf5-…`;
>   only acceptance evidence differs from the reviewed preview), schema 22 lands with it, and every
>   executable 15c operation is recertified on it.
> - **Unchanged:** S1 stays an explicit release-bound authored override applied only to isolated
>   in-memory fixtures; it is not SRD 5.2.1 corpus authority and is not activated in any store
>   (gate 3). No contest operation or lifecycle exists yet.
> - **PR #129 stays frozen at `d8233a43`.** Its explicit resume gate is not released by this
>   acceptance: cross-layer contract acceptance and the required Rules Package, ingestion, adapter and
>   15b amendment dispositions must be explicitly recorded and reviewed before dependent lifecycle
>   changes.
> - **Ordinary future 15b implementation, already decided:** Owner Decision 15b-36's empty-table
>   cutover and fail-before-destruction guard (Group 12 pointer); the Finesse Strength/Dexterity
>   pre-roll adjustment as the positive adjustment case; the stored yes/no knockout decision as the
>   positive result-triggered decision; CRD Issue 19b consuming the settled 15b public API.
>
> **Acceptance status, 3 December 2026 (#211, creature Speeds).** The Owner accepted the creature
> Speed update: *"Accept it"*, for the review copy `review/c10-creature-speed-preview` at `b35f846`,
> including the succubus reading (Humanoid form: walking 30 ft., no Fly Speed). Receipt:
> `.claude/review-notes/issue-211-creature-speed/recording/owner-acceptance-2026-12-03.md`.
> - **Recorded:** the C10 successor `srd-5-2-1-corpus-8781d4e0-a3b-c10.json` (`ebaf532c…`, oracle
>   identity `ae38e83c…`, projection `7670c4b3-6ec0-51a7-b4c4-481858459af5`), natively on the
>   unchanged C9 successor, which is now superseded by digest. Schema 23 lands with it. Only
>   acceptance evidence differs from the reviewed preview, which stays a simulation.
> - **Recertified:** all 22 executable operations, on C10. No governing set or fingerprint moved,
>   so no adapter or manifest version changed; `CERTIFIED_RELEASE` moves to `7670c4b3-…`.
> - **Unchanged:** Group 17, S1 and the Action-cost policy. S1 is still not recorded and is applied
>   only in memory. PR #129's explicit resume gate is still not released. No merge, publication,
>   activation or shared-runtime change is authorized.
>
> **Acceptance status, 5 December 2026 (CRD Issue 15d M1, #231, C11).** The Owner: *"Accept C11 at
> e7594a3 for recording. Have Claude Code CLI record it with schema 24 and recertify the affected
> behavior."* Receipt: `review-15d-m1/recording-c11/owner-acceptance-2026-12-05.md`.
> - **Recorded:** the C11 successor `srd-5-2-1-corpus-8781d4e0-a3b-c11.json` (`787e3068…`, oracle
>   identity `9aac2675…`, projection `b6f63629-5934-50cb-b5fd-169681743dba`), natively on the
>   unchanged C10 successor, now superseded by digest. Schema 24 lands with it. Only acceptance
>   evidence differs from the reviewed preview (`78ff3c6e…`), which stays a simulation.
> - **Recertified:** all 22 executable operations, on C11. Only `creature_attack`'s governing set
>   changed, through `spells.find_familiar/effect`; its fingerprint is re-pinned and the manifest
>   version moves to `15b-manifest-9`. Adapter code is unchanged (`15b-d20-9`). All 336 creature
>   template digests move, so a creature certificate made on C10 is stale on C11.
> - **Unchanged:** Group 17, S1 (`ffcb9a48-…`, applied only in memory) and the Action-cost policy. No
>   merge, publication, activation or shared-runtime change is authorized.
>
> **Acceptance status, 6 December 2026 (CRD Issue 15d, #231, C12).** The Owner: *"Accept C12 at
> ea6e5e7 for recording under schema 24. Have Claude Code CLI record it, recertify the affected
> behavior, and fix the missing sunlight determination."* Receipt:
> `review-15d-m1/recording-c12/owner-acceptance-2026-12-06.md`.
> - **Recorded:** the C12 successor `srd-5-2-1-corpus-8781d4e0-a3b-c12.json` (`9feca735…`, oracle
>   identity `11a613a5…`, projection `1093cf94-6d8c-5cf5-8573-ef7025bd6fa6`), natively on the
>   unchanged C11 successor, now superseded by digest. Schema 24 is unchanged. Only acceptance
>   evidence differs from the reviewed preview (`fb7b9a54…`), which stays a simulation.
> - **Recertified:** all 23 executable operations, on C12. No governing set or fingerprint moved;
>   manifest `15b-manifest-10` and adapter `15b-d20-10` (both introduced on this unpublished branch)
>   stay. `CERTIFIED_RELEASE` moves to C12's projection. Three creature template digests move
>   (Shadow, Vampire Spawn, Vampire), so their certificates made on C11 are stale.
> - **Behaviour:** the three stat blocks' typed sunlight Disadvantage now governs Initiative, and,
>   from the encounter's recorded finding, their contest checks and the Shadow's saving throws; with
>   no finding those rolls refuse (`missing_state`) where C11 rolled. A combat-entry proposal that
>   omits a sunlight call is completed by one GameMaster clarification and then the hidden
>   `DETERMINATION` coin (`issue-15d-srd-playability.md`, Sunlight at combat entry).
> - **Review remediation (later rolls):** those contest checks and saving throws no longer read the
>   encounter's finding. Each such operation carries the GameMaster's own determination for where
>   and when the roll is made (`RollProposal.sunlight`), in a tracked fight or out of one; a call it
>   leaves out is obtained by the same single clarification. Only a call the GameMaster makes
>   `ambiguous` is settled by the `DETERMINATION` coin; an absent, malformed or incomplete
>   clarification is the pass's typed failure. A reassessment in a tracked fight is logged as a
>   `sunlight` actor-turn event (migration 0055). No governing set, fingerprint, manifest or adapter
>   identity moves (`issue-15d-srd-playability.md`, Sunlight at later rolls).
> - **Unchanged:** Group 17, S1 (`ffcb9a48-…`, applied only in memory) and the Action-cost policy. No
>   merge, publication, activation or shared-runtime change is authorized.

> **Status note (2026-10-15, Phase 2 backend candidate on `codex/issue-15b-backend-integration`;
> awaiting review and Owner acceptance, no new authority):** Phase 2 implements this ADR against
> main `f6f39721`, reusing #129's shapes but not its numeric-label authority. #129 stays frozen. The
> implementation reconciles the wording below as follows. Each item is either propagation the ADR
> already requires or engineering detail. None is a new product decision.
> - **Final Audit Projection** gains one nullable column, `contest_resolution_json`. Its source is the
>   contest-completing roll event's nullable `payload.contest_resolution` (Group 17), so nullable feeds
>   nullable. See the table below.
> - **Contests needing no player input (Group 17 as written).** Both dice are drawn in the originating
>   turn's adjudication, and the turn's delivery transaction persists the ledger already completed:
>   - both participants' roll events, with the combined resolution on the completing event;
>   - one final audit row per participant, from its event alone;
>   - the sequence, completed with the Turn.
>
>   It has no pending interaction, no ready state and no resume, and its Turn is ordinary narration for
>   retrieval. If adjudication cannot persist the ledger (no action-resolution service), a contest
>   refuses before any die (`unsupported_capability`). The record audit path refuses a contest
>   record as a typed integrity failure before writing, so a contest is never audited as one row.
> - **`RollPurpose.RECHARGE`** joins the purpose vocabulary. A creature's Recharge die is a supported
>   15c mechanic, and 15b-7 requires every supported mechanic to be representable.
> - **`RollPurpose.DETERMINATION`** joins the purpose vocabulary (CRD Issue 15d, Owner ruling of
>   6 December 2026 on sunlight at combat entry). It is the fair coin code flips for a circumstance
>   the GameMaster found entirely ambiguous: always a hidden backend die, never the Sojourner's, with
>   no modifier, DC or adjustment option. Added with the combat-entry change and surfaced for Owner
>   confirmation in `issue-15d-srd-playability.md`.
> - **Accepting transaction (Groups 6 and 15).**
>   - The turn is prepared again dice-free, through the adjudication service's own readers, before
>     the write transaction. Those readers may record binding retention in their own sessions.
>   - Inside one write transaction, in this order: the sequence-revision CAS (claim); for a roll, the
>     conditional consume of the pending request; the recheck of every prepared read (subjects,
>     holdings, discovery, coordination); only then any new backend die, such as a contest
>     counterpart's or a Stable recovery interval; then the events and the advancement.
>   - A stale or concurrent submission, or state that moved after preparation, refuses before any die.
>   - Any later failure rolls back the dice with everything else.
> - **Knockout (positive decision).**
>   - Wherever decisions can be offered, a melee hit by the acting character that would drop a target
>     from above 0 to 0 Hit Points always raises the stored `knock_out`/`no_knock_out` decision, under
>     either dice handling. An AI-rolled hit can therefore start a decision-first sequence.
>   - A GameMaster knockout preselection refuses. So does a hidden melee attack by the acting
>     character, whose decision could not be offered without revealing the hit.
> - **Unwired behaviour (Group 11; product wiring is Phase 3's).** `create_app()` and
>   `api/pipeline_wiring.py` are unchanged.
>   - With no action-resolution service, adjudication runs with `sequences=False`: 15c's
>     `PLAYER_ROLL_UNSUPPORTED` refusal stands, the 15c knockout preselection stands, and no partial
>     lifecycle is exposed.
>   - The orchestrator's sequence gate, OOC pending-interaction text and `orchestrate_rpg_resume` act
>     only when a service is given. Today only tests construct one.
> - **Migration 0043** applies 15b-36: it guards that the table is empty before any destructive
>   statement, then drops columns by direct `ALTER`.
>   - `pending_roll_requests.sequence_id` carries no foreign key, because SQLite cannot drop a
>     foreign-key column on downgrade.
>   - Downgrade refuses before any DDL while any lifecycle data exists: pending rows, sequences,
>     events, or linked audit rows.
> - **Holds.** `blocking_events` counts unresolved sequences, so shared rule changes and adoption wait
>   for completion. An abandoned sequence therefore holds them indefinitely. That is recorded under
>   *Pending-roll rewind/cancel policy* in [`known_unknowns.md`](../architecture/known_unknowns.md)
>   and is not decided here.

> **Status note (2026-10-15, Phase 3 product wiring on `codex/issue-15b-phase3-product-wiring`;
> awaiting review and Owner acceptance, no new authority):** this supersedes the *Unwired behaviour*
> item above. Everything else in that note stands.
> - **Construction.** `create_app()` builds the orchestrator and its one `ActionResolutionService`
>   through `api/pipeline_wiring.py::build_pipeline`. The routes reach that same instance through the
>   typed seam `api/rpg_actions.py`; no second service, lock or error envelope exists (Group 11).
> - **Routes (CRD Issue 19 conventions).**
>   - `GET .../rpg/pending-interaction`;
>   - `POST .../rpg/rolls` (raw or aggregate), `.../rpg/adjustments`, `.../rpg/decisions`;
>   - `POST .../rpg/sequences/{sequence_id}/resume`, a turn on the ordinary access-path and
>     settlement flow.
>
>   Every mutation and ordinary turns share the one non-blocking story lock (`409 turn_in_flight`).
>   A submission is delegated only when its id is the story's current pending interaction. Backend
>   codes become lowercase `ApiErrorCode` values with fixed messages.
> - **Completed resume (15b-32).** With no runnable access path, a sequence that is no longer the
>   story's unresolved one is classified by the service's own `prepare_delivery` (already completed,
>   or not found). The story's unresolved sequence keeps the access block, its facts untouched.
> - **Client (Group 13, minimum).** The play view reads the pending interaction and submits rolls,
>   adjustments and decisions. It resumes at once when an advancement is ready, shows a resume
>   affordance on reload without resuming by itself, and treats `action_sequence_already_completed`
>   as success with a refetch. The dice tray, scorecard and browser dice remain CRD Issue 19b's.
> - **Known Unknown now reachable in production, not resolved:** an abandoned sequence holds shared
>   rule changes and adoption (*Pending-roll rewind/cancel policy*).

> **Status note (2026-11-28, interrupted-actions amendment for the mapper's M2 — accepted):** Group 18
> (15b-38 to 15b-50) below says how an action paused at a trigger point is executed: an Opportunity
> Attack or a readied action interrupting a move, in either direction, with the rest of the move
> reassessed rather than replayed. It is #211's M2 dependency on this ADR. The Owner accepted it on
> 2026-11-28 with four calls: 15b-46, the committed roster (Forceful Blow and Instinctive Pounce say
> the character "can move", so their movement is ordinary; Trampling Charge, Charging Horn and Engulf
> stay committed); 15b-47, replaced as proposed: a route left open after refinement is the
> Sojourner's choice, asked with the map shown briefly, and play waits for it; 15b-48, encounter state
> on 15c's `TurnCoordination`, as proposed; 15b-50, delivery checkpoints, as proposed. Groups 1 to 17
> are unchanged; where Group 18 narrows one of them, it says so. 15b-50 amends Group 15's final
> delivery transaction for Group 18 sequences only: each delivered Turn that reaches a pause commits
> the effects and audit rows accepted so far.

> **Status note (2026-12-14, post-roll rerolls amendment for CRD Issue 15d / #231 M1 — proposed):**
> the Group 3 amendment below activates the post-roll-before-outcome timing for Heroic Inspiration and
> the Halfling's Luck. It covers where the choice sits (the shared dice path, on- and off-turn), the
> one-die Advantage/Disadvantage rule and same-die succession, hidden-roll defaults with a standing
> preference set at acquisition, ledger and contest composition, and its ordering with Group 18. It is
> inert under any binding that does not type the rerolls. Groups 1 to 18 are otherwise unchanged.

> **Status note (2026-12-15, C24 player choices for CRD Issue 15d / #231 M1 — proposed):** C24's
> optional benefits add no lifecycle mechanism. Each is an ordinary pending decision (Group 16,
> 15b-35) of the operation that offers it, replayed from the ledger on resume. Each is inert under a
> binding that does not type it; there its earlier refusal stands.
> - Heroic Warrior (`begin_turn` in combat): gain or decline.
> - Relentless Endurance (a drop to 0, after Relentless Rage's question): use or drop.
> - Dark One's Blessing (Temporary Hit Points already held from another source): take or keep.
> - Slow Fall (a damaging fall outside a tracked encounter, after the fall's die and its rerolls):
>   use or take full damage.
>
> Hidden rolls never ask (ADR-015 Decision 5):
> - Falls are always shown.
> - A hidden drop follows the standing preference the player sets at setup
>   (`relentless_endurance_hidden_drop`). Absent, the limited use is saved; `use` spends it.
> - A hidden Blessing keeps the Temporary Hit Points already held.
> - A hidden `begin_turn` with Heroic Warrior's offer pending follows the standing preference set
>   where the feature is gained, at setup or at the level (`heroic_warrior_hidden_turn`). Absent,
>   the free Heroic Inspiration is gained; `decline` refuses it. The gain is then certain, so it is
>   previewed for the Turn's later operations. This settles the earlier open question under the
>   Owner's standing #231 guidance, as relayed for this work: set preferences at acquisition,
>   and favour the player where there is no tradeoff.
>
> In each case the shown operation still asks. The record notes `chosen_by: standing_preference`.
>
> Groups 1 to 18 are unchanged.

> **Status note (2026-12-17, M1 protections for CRD Issue 15d / #231 — proposed):** still C24; no
> new lifecycle mechanism. Adapter `15b-d20-20`, manifest `15b-manifest-16` (`-19`/`-15` are on
> `main`).
> - Dark One's Blessing for someone else's drop: the keep-or-take is the same ordinary pending
>   decision of the damaging operation (`weapon_attack`, `creature_attack` or
>   `creature_save_effect`), asked only of the acting character's player, replayed from the ledger
>   on resume. A hidden operation keeps what is held. A non-acting holder already holding another
>   source's Temporary Hit Points is refused before any die: no route asks that player, and no
>   default is invented. Who stands within 10 feet is the GameMaster's private fact
>   (`enemies_within_10_feet`, prompt contract v46); unstated where it could matter, the operation
>   refuses before any die naming no character or creature.
> - Falls: a fall's protections are checked before the fall's die (the move's dice are guarded).
>   A refusal there names nothing, since the pit is hidden. Slow Fall's question is unchanged and
>   still offered only outside a tracked encounter.
> - Certification: `creature_attack` and `creature_save_effect` now govern
>   `play.damage_and_healing/no_stacking_temporary`, as `weapon_attack` already did; both
>   fingerprints moved. A Sojourner's fall is certified by no manifest operation (the move is the
>   mapper's); this is recorded as a boundary, not changed here.

> **Status note (2026-12-18, M1 playtest readiness for CRD Issue 15d / #231 — proposed):** still C24;
> no new lifecycle mechanism. Adapter `15b-d20-21`, manifest `15b-manifest-17` (`-20`/`-16` are on
> `main`). This supersedes the Slow Fall clauses of the two notes above; their text is kept as history.
> - Slow Fall in a tracked encounter: the same ordinary pending decision of the fall (Group 16), now
>   also offered in an encounter. The Reaction is read from the coordination the Turn commits
>   against, before the fall's die. A Reaction already spent means no offer. A Reaction another
>   record of the same Turn takes refuses, because their order is not established. Used, the fall's
>   record carries the Reaction and the delivering Turn's edge commit spends it until the start of
>   the mover's next turn, atomically with the damage, Prone and audit (the Group 18 edge-commit path
>   an Opportunity Attack's Reaction takes). A paused fall in an encounter rests on that
>   coordination and on its subjects' exact bindings: either changed before the answer, the answer
>   is refused before any effect, and the re-resolved fall re-certifies its rules.
> - Fall certification: a fall stays an adapter-owned consequence of the mapper's move, not a
>   manifest operation and not a mapper operation. Its shared rules are pinned per branch
>   (`capability.FALL_RULES`, `FALL_FINGERPRINTS`) and certified where each branch first reads
>   them, before the fall's die (the move's guarded dice) and again in the record's backstop:
>   - `fall`: every component of `glossary.falling` and the reroll rules (Heroic Inspiration may
>     reroll the fall's own die), on every rolled fall;
>   - `fall_damage`: the damage, save, check/reroll, Hit Point ceiling and condition rules, where
>     the fall deals damage (never under the Ring);
>   - `slow_fall_reaction`: `glossary.reaction`, where Slow Fall is judged in a tracked encounter.
>
>   Another release, an override of a governing component or a removed one refuses the fall with
>   nothing rolled or written. A set the branch does not read is not certified, so its override
>   does not refuse that fall. Per-subject records (Slow Fall and its Monk source, the Ring, Rage,
>   Relentless Rage and Endurance) stay certified per read. The fall's record carries a
>   `certificate` (versions, exact binding with its override set, and the fingerprint of each set it
>   read). Slow Fall's provenance names the Reaction rule. Records written before this carry none
>   and replay unchanged. No operation's governing set or fingerprint moved
>   (`review-15d-m1/m1-playtest-cert/`).
> - Combat refusals, each before any die and naming what it holds: a creature's hit applying
>   Charmed or Frightened with no save to an ally an Aura of Devotion or Courage could cover (the
>   GameMaster's `auras_in_range`); a held feature giving untyped Immunity to the applied condition
>   (those auras, Mindless Rage while raging); damage that could set up a Troll's Loathsome Limbs
>   (no state records a turn's Slashing damage; its AC1 comparison row is unresolved at this
>   writing); and every save contributor found, not only the first. They add no pending decision.

> **Status note (2026-12-19, the GameMaster's Heroic Inspiration award through a pause, CRD Issue
> 15d / #231 M1 — proposed):** C25 types the award (`play.d20_tests/gaining_heroic_inspiration`,
> field-less `heroic_inspiration_award`). The award is not an operation, takes no die and asks
> nothing. It comes after the Turn's operations and is settled on the holding they leave, so a
> reroll in the same Turn never spends it. Everything that can refuse it (release, certification,
> override, typed shape, the limit of one, a recorded holding) is checked before any die.
> - Not paused: it is the Turn's last record, a die-less `rpg_roll_audit` row written with the
>   Turn's records, and rolled back with them.
> - Paused (a reroll, keep-going or any other decision or player die): the award is **kept, not
>   dropped**. The GameMaster's reason is stored only in the sequence's backend plan
>   (`action_resolution_sequences.plan_json`, key `award`). No player view, announcement, pending
>   interaction, Writer pass or log receives it.
> - Delivery checkpoints (15b-50) give nothing. The final delivery of the sequence gives the award
>   after the last operation: certification is checked again, the outcome (gained or lost) is
>   settled on the holding the undelivered operations leave, and the effect is applied with the
>   rest.
> - **Amendment to the Final Audit Projection:** in that same transaction, after the ledger's rows
>   (`complete`), the award writes one die-less `rpg_roll_audit` row with no event behind it. It
>   is the only row in a final delivery not projected from a `RollEventPayload`.
> - Exactly once: the sequence's compare-and-swap completion with its transaction. A failed or
>   refused delivery rolls the award back with everything else and the retry gives it once. A
>   replayed resume is refused as completed. Certification refused at final delivery fails the
>   delivery and leaves the sequence ready, as any re-check does.
> - A fall joining the Turn after adjudication takes the award off and gives it again after the
>   fall's record, so the fall's reroll never spends it. A fall that asks the Sojourner carries
>   the award on its own sequence. That sequence holds the fall alone, so the plan also keeps one
>   boolean (`award_hidden`): whether a hidden roll of the announce Turn sat beside the award.
>   The resume then words the award neutrally, as the announce Turn would have.
> - A move interrupted for a Reaction completes or pauses as above. Its triggers are code-found
>   and may be hidden creatures, so they never refuse the award. Delivered witnesses, on the real
>   pass, sequence and map:
>   - a checkpointed move gives the award once, on its final delivery;
>   - a later pause (`due`) gives nothing, through a failed attempt and its retry;
>   - a failed final delivery rolls back, and the retry gives it once;
>   - after a hidden spend inside the move, the award is worded neutrally;
>   - after a shown spend, taken before "keep going?", it is gained and worded as gained.
> - Still refused before any die: a Turn with a contest. The die-less row could follow
>   `record_completed`'s rows as it follows `complete`'s. But that widens this amendment, and the
>   versioned prompt contract states the refusal. Both need their own change.
>
> No new table, column, migration, event kind or owner. Groups 1 to 18 are otherwise unchanged.

---

## Central Invariant

> **The model may propose that a roll or mechanical decision is required; it may never make a
> trust-relevant mechanical value authoritative.**
>
> The active Rules System Adapter and code-owned services create the authoritative roll instruction.
> The Sojourner supplies bounded roll results or selects permitted options. Code validates, resolves,
> audits, and applies mechanical effects.
>
> Mechanically linked rolls accumulate inside one action-resolution sequence and reach the Writer
> together at a meaningful narrative boundary — not once per die roll.
>
> Every accepted intermediate roll, adjustment, or mechanical decision commits durable, append-only
> provenance atomically with sequence advancement — without becoming sheet, canon, or delivered-result
> authority until final narrative delivery.

Audit honesty and hidden-state protection are governed by Decision Group 5 below (15b-16, 15b-17).
Durable intermediate provenance is governed by Decision Group 15 below (15b-34). Stored-snapshot authority
applies equally to pending rolls and pending mechanical decisions, per Decision Group 16 below (15b-35).

---

## Context

CRD Issue 15 / ADR-015 established the correct RPG authority boundaries — code-owned deterministic
rails, schema-first roll-authorship enforcement, `gm_cheating = off` as an immutable-record invariant,
and hidden-roll visibility filtering. Those boundaries are correct and are not reopened here.

What ADR-015 did not establish, and what the shipped implementation does not provide, is a player-roll
contract wide enough for ordinary bounded-d20 play: multi-die pools, keep-highest/keep-lowest selection,
mixed and repeated terms, typed adjustments (advantage/disadvantage as a player-facing choice rather
than model-inferred text), a persisted unit larger than one request for mechanically linked rolls
(e.g., an attack roll followed by a damage roll), and any product-API route through which a Sojourner
can actually submit a roll result. CRD Issue 19 shipped a frontend/API shell but left the RPG roll
lifecycle unreachable through it.

This ADR amends ADR-015. It does not reopen the RPG adjudication pass position (Fork A/A1), the
sheet-mutation application path (Fork B/B1), schema-first roll-authorship enforcement (ADR-015 Decision
3), `gm_cheating = off` enforcement (ADR-015 Decision 4), hidden-roll handling (ADR-015 Decision 5), or
the bounded-d20/no-ingestion-mechanics boundary (ADR-015 Decision 7). See **Inherited ADR-015 Decisions**
below for the complete non-reopened list.

---

## Delivery Phases

1. **Phase 1 (this PR, `feature/issue-15b-structured-roll-adr`):** this ADR, the Design/CRD clarification
   edits below, and the directly related `known_unknowns.md` edit. No implementation code. Implementation
   begins only after explicit owner acceptance and merge of this PR.
2. **Phase 2 (`feature/issue-15b-structured-roll-lifecycle`):** DTOs, persistence, migration, adapter
   expansion, sequence service, validation, projected state, audit integration, orchestrator resume,
   legacy consume-path retirement, and backend/orchestration tests — proven without HTTP routes.
3. **Phase 3 (`feature/issue-15b-rpg-product-wiring`):** service construction in `create_app()`, API DTOs
   and routes, story-lock participation, OpenAPI/TypeScript generation, fake-provider E2E coverage. Splits
   into a new CRD Issue 19c if it requires persistence/migration/orchestration/business-policy work beyond
   what Phase 2 delivers, or more than twelve hand-authored production files outside tests and generated
   artifacts.

---

## Superseded ADR-015 / Shipped-Implementation Assumptions (15b-2)

ADR-015b identifies exactly which narrow player-roll assumptions it supersedes. Each item below cites the
shipped source as it stands on `origin/main`, not a paraphrase of it.

| # | Narrow assumption (ADR-015 / shipped code) | Citation | Superseded by |
|---|---|---|---|
| 1 | `PendingRollRequest` is a single free-standing row with no unit above it linking mechanically related rolls. | ADR-015 Decision 1 ("`PendingRollRequest` rows... persist for 'pending' turns"); `models/rpg.py:184-221` has no sequence/step field; grep across `models/rpg.py` and `pipeline/rpg/` finds no multi-step linkage concept. | `ActionResolutionSequence` with `sequence_id`/`step_id` (15b-18, 15b-19). |
| 2 | The only roll expressions the system ever produces are three hardcoded strings, and consumption is total-only with the raw die *derived* by subtraction. | `pipeline/rpg/adapter.py:245-250` (hardcoded `if/elif` emitting `"1d20"`/`"2d20kh1"`/`"2d20kl1"` only); `adapter.py:413-467` `consume_player_roll(pending, reported_total, ...)`; `raw_die = reported_total - visible_mod - hidden_mod` at `adapter.py:430`; `dice.py:51-63` `chosen_die_range` gates validation to single-chosen-die expressions only. Note: `dice.py:17-20`'s `_EXPRESSION_RE` accepts general `NdS(kh\|kl)K([+-]N)` syntax, including `keep_n > 1`, but the executor (`dice.py:117-122`) does not correctly implement it: for `keep_n > 1` it returns `sorted(raw, ...)[:keep_n][0]` — the single highest/lowest die, not the sum of the kept dice — and neither the executor nor `chosen_die_range` rejects `keep_n > count`. The defect is the adapter's narrow *generator*, the total-only *consumption* path, AND the executor's unproven multi-keep selection logic — not a parser ceiling. | Structured `RollInstructionSnapshot`/`RollTerm` contract supporting summed pools, keep-highest, keep-lowest, mixed pools, repeated pools, and code-owned integer modifiers (15b-3, 15b-4, 15b-5); raw per-term submission (15b-14, 15b-15). |
| 3 | Advantage/disadvantage is inferred by regex over the model's free-text `subsystem_tag`; there is no player-facing adjustment mechanism at all. | `adapter.py:42-44` (`_ADV_RE`/`_DISADV_RE`); applied at `adapter.py:241-243`; no `AdjustmentOption`-shaped model exists anywhere in `src/` (only the unrelated billing `ManualCreditAdjustmentPayload`); `RollProposal` (`models/rpg.py:37-53`) has no dedicated field. | Typed `RollAdjustmentOption` with a stable `option_id`, backend-derived eligibility, and pre-roll timing (15b-9 through 15b-13). |
| 4 | Consuming a reported roll total re-enters the full provider-backed narrative pipeline (Planner, and later Writer, Contradiction, Extractor when preceding gates permit) rather than resolving deterministically. | `orchestrator/service.py:822-839` routes the `player_reported_total is not None` branch through `self._run_narrative(...)`; `_run_narrative` re-enters the narrative pipeline: Input Safety Preflight is conditional, gated behind `self._safety_policy.should_run_input_preflight(preflight_ctx)` (`:1145-1178`), the Planner call is unconditional (`:1181-1213`), and later Writer/Contradiction/Extractor run in the same function when preceding gates permit. | Deterministic intermediate operations with no provider call or settlement (15b-27, 15b-28); narration only at sequence completion via `orchestrate_rpg_resume` (15b-20, 15b-21). |
| 5 | `PendingRollRequest` carries precomputed display/derivation fields that duplicate authority instead of deriving from one structured snapshot. | `models/rpg.py:184-221`: `roll_expression`, `expected_value_shape`, `visible_modifier_total`, `visible_modifier_breakdown_json`, `check_label`, `player_facing_instruction`, `visible_modifier_note`, `hidden_modifier_present` all present as plain fields with no structured snapshot backing them. | Column Disposition table in **Revised PendingRollRequest** below — these fields retire after backfill in favor of `instruction_snapshot_json`. |
| 6 | The pending-roll intercept (`BLOCKED_PENDING_ROLL`) triggers on a single outstanding `PendingRollRequest` row and has no notion of a pending mechanical decision or a completed-but-not-narrated sequence. | `orchestrator/service.py:863-891`; `pipeline/rpg/pending.py:54-72` (`load_pending_for_story`, single-row `.one_or_none()` lookup); DB uniqueness index at `persistence/orm/rpg.py:65-72` structurally allows only one pending row per story. | Sequence-aware gate blocking ordinary in-character input for any unresolved sequence state — pending roll, pending mechanical decision, or `ready_for_narration` (**Gate and Resume Trigger**, 15b-31, 15b-32). |
| 7 | No product-API wiring exists for the RPG roll lifecycle, and the gap is deeper than a missing route: the RPG adjudication pass service itself is left unwired in the running application. | `api/dto.py:94-98` (`TurnSubmissionRequest` has `extra="forbid"` and only `user_input`); `api/routes/turns.py:164-171` (orchestrator call never threads a roll total); `Glob` of `api/routes/*.py` shows no roll-submission/adjustment/decision/resume route; `api/pipeline_wiring.py:406-435` (`build_orchestrator()`) never passes `rpg_adjudication_service`, `rpg_dice_service`, or `rpg_pending_roll_service` — all left at `None` defaults, confirmed by the module's own docstring at `pipeline_wiring.py:9-10, 66-68, 83-85`. | Phase 3 product-API wiring reusing CRD Issue 19 conventions (**Product API Wiring** below, 15b-29). Flagged here because Phase 2's orchestrator-integration work and Phase 3's route work both depend on closing this gap, and neither should assume the other already did. |
| 8 | No durable, append-only record of an intermediate mechanical operation survives independently of final delivery. `rpg_roll_audit` is delivery-gated and rolled back atomically with any blocked/errored turn; `PendingRollRequest` is a single row mutated in place on consumption. Nothing records that a specific intermediate roll/adjustment/decision was accepted, independent of whether the Turn that eventually narrates it is ever delivered. | `persistence/orm/rpg.py:32-36` (`RpgRollAuditORM.turn_id` is `nullable=False`, FK to `turns.turn_id`); `persistence/orm/rpg.py:16-27` docstring ("Rows are written inside the 12c outer transaction after the provisional turn_id exists... rolled back atomically with the Turn if any block disposition fires"); `pipeline/rpg/pending.py`'s `mark_consumed` performs an in-place `UPDATE` on the existing `pending_roll_requests` row; no append-only or event-sourced table for intermediate RPG operations exists anywhere in `persistence/orm/rpg.py`. | Append-only `action_resolution_events` ledger, committed atomically with sequence advancement, independent of final-delivery gating (Group 15, 15b-34). |

Item 2's caveat needs restating precisely, because the original phrasing overclaimed the executor's
capability — a Codex review of this document (round 1) caught it. What's actually true: the parser
(`_EXPRESSION_RE`) accepts general `NdS(kh|kl)K([+-]N)` syntax, and the executor correctly handles the two
shapes the shipped adapter ever generates — a summed-all pool (`keep_op is None`) and a single kept die
(`keep_n == 1`). It does **not** correctly handle `keep_n > 1`: `sorted(raw, ...)[:keep_n][0]` takes the
first element of the kept slice, not its sum, so `4d6kh3` would return one die's value instead of the sum
of the top three, and neither the executor nor `chosen_die_range` rejects `keep_n > count`. This is a
correction to the ADR's own defect inventory, not a Phase 2 implementation note: **Phase 2 must fix or
replace the executor's selection logic under the new `RollTerm` contract** — reusing `dice.py`'s parser is
still reasonable; reusing its unproven multi-keep executor as-is is not. This document does not patch
`dice.py`; it is documents-only. Phase 2's tests must prove at least one `NdSkhK`/`NdSklK` case with
`K > 1` (e.g. `4d6kh3`, and a multi-die keep-lowest case) and must prove rejection of a zero or excessive
`keep_count` (i.e., outside `[1, count]`).

Item 4's citation needs the same kind of restatement — a Codex review of this document (round 2) caught it.
`_run_narrative` does not run Input Safety Preflight unconditionally: that block is gated behind
`self._safety_policy.should_run_input_preflight(preflight_ctx)` (`orchestrator/service.py:1145`). What is
unconditional is the Planner call immediately after it (`:1181-1213`), and, when preceding gates permit,
the later Writer/Contradiction/Extractor passes. The underlying defect is unchanged by this correction: the
legacy consume path re-enters the provider-backed narrative pipeline — including unconditional Planner
execution — to resolve what should be a deterministic intermediate operation, regardless of whether Safety
itself runs on any given call.

---

## Decisions of Record

### Group 1 — Scope and ADR relationship

**Decision (15b-1, 15b-2):** Deliver this corrective issue through three sequential PRs (ADR, backend
lifecycle, product wiring), using the Phase 3 split escape hatch above if product wiring exceeds its
approved boundary. This ADR identifies exactly which narrow player-roll assumptions it supersedes — see
the table above — rather than presenting itself as a silent rewrite.

**Rationale:** ADR-015's authority boundaries (adjudication pass position, sheet-mutation path,
schema-first roll authorship, `gm_cheating = off`, hidden-roll filtering, bounded-d20 boundary) are sound
and are not being revisited. Only the player-roll representation and consume path were too narrow. A
scoped amendment against a named defect inventory keeps the correction auditable instead of ambiguous.

### Group 2 — Roll Instruction Contract

**Decision (15b-3 through 15b-7):** A structured `RollInstructionSnapshot` is authoritative; human-readable
expressions are display/diagnostic text only. Every independently meaningful dice term receives a stable
backend-owned `term_id`. The common contract supports summed pools, keep-highest, keep-lowest, mixed
pools, repeated pools, and code-owned integer modifiers — it does not execute arbitrary expressions. Roll
purpose uses a bounded adapter-owned `RollPurpose` vocabulary, never a free-form string. The bounded d20
adapter must represent the ordinary mechanics required by the curated v1 Rules Package; unsupported
mechanics fail explicitly rather than inventing a result.

**Rationale:** A typed term/modifier contract lets the backend validate submissions structurally (exact
term IDs, legal value ranges, stored selection rules) instead of re-deriving intent from a total. Stable
`term_id`s make repeated same-size pools (e.g., two `2d6` damage terms) distinguishable, which a bare
expression string cannot do. Explicit failure on unsupported mechanics preserves the ADR-015 Decision 7
boundary: an unrepresentable mechanic is a merge blocker for the coverage inventory, not something the
adapter silently approximates.

**Consequence:** See **Roll Instruction Contract** shapes under Consequences below. `RollTerm` validation
(bounded positive `count`/`sides`, `keep_count` only for keep operations, `1 <= keep_count <= count`,
adapter approval for supported dice/operations) is a Phase 2 implementation obligation, not optional
polish.

### Group 3 — Pending status, adjustments, and revisioning

**Decision (15b-8 through 15b-13):** Keep dormant `PendingRollStatus.CANCELLED`/`EXPIRED` for schema
compatibility with no v1 behavior — confirmed already true of the shipped `status` literal
(`models/rpg.py:184-221`), so this is a "keep as-is" decision, not new code. Adjustments are optional
operations against a pending roll, not a separate interaction phase; backend-supplied options ride on
`PlayerRollInstructionView`. V1 adjustment options are parameterless selections by stable `option_id`
unless the bounded-d20 coverage inventory proves a supported mechanic needs typed parameters, in which
case 15b-10 requires an ADR-015b amendment before that shape ships. Only pre-roll adjustments are
implemented in v1; the post-roll-before-outcome timing category is preserved but inert until the curated
package requires it (now active for rerolls: see the Group 3 amendment below). Adjustment costs/effects stay provisional until final narrative delivery. Accepted
adjustments increment `instruction_revision`; stale submissions are rejected and rehydrated. Full revision
history is deferred.

**Rationale:** Treating an adjustment as a sub-operation on the pending roll (rather than its own
interaction phase) keeps `RpgInteractionPhase` a three-value enum instead of growing a fourth
"pending-adjustment" state that would need its own gate/resume handling. Deferring typed adjustment
parameters unless proven necessary avoids building a generalized parameter framework the curated v1
package may never need — the coverage inventory is the gate, not a guess.

#### Group 3 amendment — post-roll rerolls (CRD Issue 15d, #231 M1; proposed 2026-12-14)

**Decision.** `POST_ROLL_BEFORE_OUTCOME` is active for rules that let a roller change a die once it
shows. The first are Heroic Inspiration (`playing-the-game.md`:419, any die the holder rolls, expended)
and the Halfling's Luck (`character-origins.md`:291, a 1 on the d20 of a D20 Test, free). Both obey the
Advantage/Disadvantage limit (`playing-the-game.md`:413: one die, the roller's choice). Each executes only
where its fact is typed under the binding: Luck on `character_origins.halfling/luck`, Heroic Inspiration on
`play.d20_tests/heroic_inspiration` (`die_reroll` with its `resource_expenditure`), and the limit on
`play.d20_tests/rerolls`. Untyped, nothing is offered and the earlier contributor refusals stand. A typed
reroll without the limit, in a shape this path does not execute, or changed by an override refuses
before any die.

*Certification alongside S1 (Group 17).* The Owner-accepted contest supplement S1 overrides
`play.d20_tests`, the record two of these components live in. This path accepts that override
narrowly. It must be the certified release with exactly S1's override set (`override_set_uuid`
`ffcb9a48…`, content-derived), touching only `play.d20_tests`, and its contest component must carry
S1's accepted identity (`802ea038…`). Even then, a governing reroll component, or any of its facts,
that an override supplied or changed still refuses. Any other override of a governing record
refuses: a changed S1, a further override, or one on `character_origins.halfling`. The pins are
re-checked whenever the certified release moves; they held across C23's and C24's recordings.

1. **Where.** In the shared dice path (`SequenceDice`), right after the holder's die is drawn or
   accepted and before any caller reads it, on the holder's turn or off it. Operations bind the holders
   from the state they resolve against. Sequence dice that were never bound refuse a character's die,
   and other dice refuse a holder (preflight, before any die). The holder's turn therefore needs an
   action-resolution sequence.
2. **Announcement.** The instruction lists the roller's options as `RollAdjustmentOption`s with this
   timing. The player view shows them as `post_roll_options`, apart from the pre-roll
   `adjustment_options`; the pre-roll route keeps refusing them.
3. **The choice.** A shown roll asks through the ordinary pending decision flow (Group 16, 15b-35),
   off-turn included. The options are one per ability and distinct face, plus "keep". The prompt carries
   the roll's player-visible label and faces only, never a target, total, outcome or hidden modifier.
   - Luck may reroll a 1 on either die of Advantage/Disadvantage, before the kept die is selected
     again.
   - A die Luck can reroll is not also offered to Heroic Inspiration.
   - Each ability rerolls a die at most once. After a reroll, only that same die may be rerolled
     again, and only by another eligible ability, so both dice never change.
   - *Attribution:* Luck on either die and this same-die chaining are Codex's readings of SRD 5.2.1
     (`character-origins.md`:291; `playing-the-game.md`:413, whose example rerolls either die, and
     :419). They are not Owner rulings and await Owner review with this amendment.
4. **Hidden rolls** never ask or reveal (ADR-015 Decision 5). Luck, free and never worse for the roller,
   is taken. Heroic Inspiration is saved unless the holder's standing preference
   (`Dnd5eCharacterState.heroic_inspiration_hidden_reroll = "reroll_natural_1"`) says otherwise; it then
   rerolls a natural 1 on a hidden D20 Test's d20. The preference is set at acquisition (Accept, when
   Resourceful's gain and the reroll are typed). It is kept across Long Rests and never asked again.
   Absent, the resource is saved. This applies the Owner's standing guidance for hidden limited
   resources (12 December 2026, Persistent Rage's hidden Initiative: a hidden roll never asks, a
   preference set at gain decides, absent saves it). It is not a separate Owner ruling on Heroic
   Inspiration.
5. **The new die** is a described roll of the same operation at die index `1000 × attempt + die`. It
   has the same roller, purpose and visibility: one die of the same size, with no modifier, target or
   natural outcome of its own. It carries backend-only `RerollLink` (the original step, pool position
   and ability). Dice ownership follows the original: the Sojourner rolls it in player-rolled mode,
   otherwise the backend does.
6. **Faces.** A post-roll option on a pool of more than one die sets `raw_values_required`. An
   aggregate physical report of it is refused before acceptance, and physical dice report each face.
7. **Authority of the result.**
   - Every die stays on the ledger as rolled, and the original roll event keeps the outcome it showed.
   - The operation record's backend provenance also lists each reroll (`rerolls`: ability, pool
     position, the face it replaced and the new face). A run that never pauses (a hidden reroll, or
     a turn with no question) writes no ledger, so this is where its original die is kept. A run
     that leaves a reroll unrecorded fails.
   - The operation's record carries the final result, composed with each reroll in place under the
     term's keep rule.
   - `rpg_roll_audit` keeps one row per roll event.
   - No single row is the rerolled roll's outcome. Roll evidence (`roll_evidence.py`, read by the
     out-of-character outcome check) treats a roll that a later event rerolls, and each reroll die,
     as `unverified`/`unprovable_shape`, the code contests already use. A superseded natural 1 is
     never proved or answered as the result.
8. **Expenditure.** Choosing Heroic Inspiration adds `heroic_inspiration set false` to the operation's
   record effects, previewed on the option and provisional until delivery. Later dice of the run are
   not offered it. A run whose expenditure no record took fails.
9. **Contests (Group 17).** A participant's total is its composed result. The single resolution rides
   on the step that completed the contest: the second die, its last reroll, or the decision that kept
   it (`MechanicalDecisionEventPayload.contest_resolution`).
10. **Ordering with Group 18.** A creature-move Turn may pause only after its last move (15b-50). Its
    preflight therefore refuses a shown die of a reroll holder before the last move, as it does a
    player-rolled one. A question that reopens an operation after its own resolution ("keep going?",
    15b-45) is numbered after the questions the operation already asked.
11. **Replay, retry and rollback** are the sequence's own. The original die is recorded before the
    question, so a retry cannot reroll it. The decision and the new die replay in order. A die
    accepted before its sequence draws it (a move's fall) is described with the same post-roll
    options, so the holder is asked once it shows and the replay reproduces it.

**Rationale.** Treating the choice as a result-triggered decision and the new die as a described roll
reuses every accepted lifecycle guarantee (Groups 6, 8, 10, 15, 16, 17). It needs only one backend-only
link, one decision-payload field and two view fields.

### Group 4 — Submission channels and validation

**Decision (15b-14, 15b-15):** Inline rolling submits raw integer values grouped by `term_id`; the backend
derives selections, subtotals, totals, and outcomes. Physical self-report may provide raw values or an
aggregate-only result; audit provenance distinguishes the two and never fabricates raw dice for an
aggregate-only report.

**Rationale:** This is the direct replacement for the superseded total-only `consume_player_roll` path
(table item 2). Submitting raw values per term lets the backend own every derivation instead of trusting
a client-computed total, closing the "derive raw die by subtraction" gap.

### Group 5 — Audit and hidden-state protection

**Decision (15b-16, 15b-17):** Audit records the structured instruction and result used; anti-cheat,
browser attestation, and cryptographic fairness are out of scope. Player DTOs expose only player-visible
facts — hidden values, hidden-modifier existence, and internal references remain backend-only. Durable
audit for intermediate, pre-delivery operations is the append-only event ledger (Group 15, 15b-34); this
decision's audit-recording obligation for delivered results continues to mean `rpg_roll_audit`.

**Rationale:** This is a direct continuation of ADR-015 Decision 5 (hidden-roll handling), extended to the
richer instruction/adjustment surface: `ability_id` on `RollAdjustmentOption` is backend-only precisely
because ADR-015 already established that hidden-modifier existence must never leak into a player-facing
view.

### Group 6 — Action-Resolution Sequence identity and concurrency

**Decision (15b-18, 15b-19):** At most one unresolved `ActionResolutionSequence` exists per story,
enforced by a SQLite partial unique index over `active`/`ready_for_narration` statuses — the same pattern
already used for the single-pending-roll index (`persistence/orm/rpg.py:65-72`). A sequence exposes at
most one pending interaction: either a roll or a mechanical decision, never both.

**Rationale:** Reusing the existing partial-unique-index pattern (rather than inventing new concurrency
primitives) keeps the new persistence shape consistent with CRD Issue 3's established patterns and gives
Phase 2 a proven enforcement mechanism instead of an application-level race.

### Group 7 — Narration batching

**Decision (15b-20):** Narrate at mechanically coherent action boundaries, not after every roll.
Intermediate operations invoke no Writer, Extractor, Contradiction, Safety, or settlement pass.

**Rationale:** This is the architectural core of the fix for table item 4 — the current implementation's
"a provider-backed turn per reported roll" defect. A pool such as `10d6` is one instruction with ten dice,
not ten requests; a multiattack sequence resolves every linked roll before the Writer runs once.

### Group 8 — Orchestrator-owned resume

**Decision (15b-21 through 15b-24):** Pipeline resumption is orchestrator-owned through a new
`orchestrate_rpg_resume(...)` entry point. `ActionResolutionService` supplies a typed
`ReadyActionResolutionBundle` and never returns `OrchestrationResult` or invokes the pipeline itself. RPG
resume uses a code-owned synthetic intent and typed continuation context — it does not classify an empty
string or call `IntentClassifierService`. The resume route resolves and passes the current canonical
`node_id`, matching ordinary turn submission; the orchestrator requires it to match the unresolved
sequence's stored `node_id`, and a mismatch is a typed sequence conflict. Resume context uses the
originating action's user input plus a code-owned continuation frame — resolved mechanics enter through
the ready-bundle/pass-forward seam, not fabricated user prose.

**Rationale:** Keeping orchestration authority inside `OrchestratorService` (never inside
`ActionResolutionService`) preserves the CRD Issue 12c invariant that the orchestrator is the sole
pipeline owner. `orchestrate_turn(...)` and `orchestrate_rpg_resume(...)` must delegate to shared internal
pipeline machinery rather than duplicate Writer/Safety/Extractor/Contradiction/transaction code — the
exact shape of that shared machinery is a mandatory Phase 2 advisor checkpoint, not decided here, because
it requires inspecting `orchestrate_turn`'s full body (including `_synthesize_intent` and the delivery
transaction) before committing an extraction shape that must not alter CRD 12c's disposition semantics,
transaction boundary, or pass ordering.

### Group 9 — Legacy retirement and duplicate protection

**Decision (15b-25, 15b-26):** Phase 2 retires the shipped total-only consume path in full: the
orchestration intercept inside `orchestrate_turn` (`orchestrator/service.py:822-839, 1288-1304`), the
`player_reported_total` parameter, `consume_player_roll(...)` (`adapter.py:413-467`), and
`chosen_die_range` (`dice.py:51-63`). Their tests migrate; nothing survives as a second parallel path.
Atomic duplicate-consumption protection is preserved with no persistent client replay ledger added.

**Rationale:** A surviving parallel consume path is explicitly prohibited (15b-25) — this is a merge
blocker for Phase 2, not a cleanup nice-to-have, precisely because table item 2 and item 4 both trace back
to this one code path.

### Group 10 — Transaction and disposition shape

**Decision (15b-27, 15b-28):** Intermediate roll, adjustment, and decision operations are not narrative
Turns and add no `PipelineDisposition` value. They make no provider call and incur no settlement. Initial
announcement and final narration use the ordinary access-path/settlement flow unchanged.

**Rationale:** This keeps CRD Issue 13's entitlement/settlement boundary intact — only provider-backed
Turns participate in settlement, and intermediate deterministic operations are, by construction, never
provider-backed.

### Group 11 — Product wiring reuse

**Decision (15b-29):** Product routes stay thin and reuse CRD Issue 19's app factory, error envelope,
access-path helper, story lock, and generated contracts. Reusing `409 TURN_IN_FLIGHT` for deterministic
RPG mutations is deliberate despite the name.

**Rationale:** This is a Phase 3 concern but recorded here because it bounds Phase 2: nothing in Phase 2's
service design may require a second lock, a second error envelope, or a second route-construction
mechanism.

### Group 12 — Migration

> **Superseded in part by recorded Owner Decision 15b-36 (pre-release clean schema cutover).** That
> decision is recorded in #127 and in the frozen ADR text of #129 (`d8233a43`). This main-branch body
> predates it, and 15b-36 governs wherever the two differ:
> - the eight legacy display/derivation columns of `pending_roll_requests` are dropped by direct
>   `ALTER TABLE`, with no widening, rebuild-copy, active-row backfill or row-conversion pass;
> - the migration asserts that the table is empty and aborts with an explicit message before any
>   destructive change if a row exists.
>
> 15b-36 supersedes only the nullable-preservation choice below. It reopens nothing else, including
> 15b-25 and the deterministic-conversion rule. This note does not change any migration.

**Decision (15b-30):** Convert existing pending expressions (`1d20`, `2d20kh1`, `2d20kl1`) deterministically
into the new structured shape. Unknown pending expressions fail visibly and are never coerced to a default
roll. Backfilled rows carry `schema_version = 2` (the versioning rule under **Revised PendingRollRequest**
above); untouched legacy consumed rows keep `schema_version = 1`, their nullable sequence/instruction
linkage, and their existing `consumed_turn_id`/`source_proposal_ref` provenance exactly as shipped. The
action-resolution event ledger (15b-34) requires no backfill: no historical intermediate-operation data
exists to populate it from, since the shipped implementation never persisted per-step provenance
(supersession table item 8). The migration creates the table empty; only sequences created after Phase 2
ships generate events.

`pending_roll_requests` stays one physical SQLite table with one fixed column set across both row versions
(Round 5, correcting a specification defect — Codex, PR #128, "Specify a table-level v1/v2 migration
shape"): the migration widens the five currently-`NOT NULL` legacy columns to nullable and adds the six
nullable structured columns via a standard SQLite rebuild-copy pass, then backfills the structured columns
for unconsumed rows only. No column is dropped and no row is lost. See **Revised PendingRollRequest** →
Column Disposition / physical migration shape below for the full correction.

**Rationale:** Table item 2 confirms the shipped generator only ever produces these three expressions, so
the migration's deterministic-conversion set is exhaustive against real data — but "fail visibly" is the
correct behavior for any row this ADR's inspection did not anticipate, consistent with CLAUDE.md invariant
11 (auditability from explicit event logs, not inferred state). Versioning backfilled rows as `2` rather
than leaving them at `1` keeps `schema_version` a truthful description of a row's actual column shape. A
single physical table with nullable field families, rather than an implied per-row column set, is the only
shape SQLite can actually express (Round 5) — proposing otherwise would have forced Phase 2 to choose
between dropping historical data or inventing an unspecified destructive migration.

### Group 13 — Client gate and resume UX

**Decision (15b-31, 15b-32):** The client immediately invokes resume when advancement returns
`ready_for_narration`; reloading a ready sequence produces the same resume affordance. Ordinary
in-character input remains blocked while any unresolved sequence exists; OOC remains available and does
not alter the sequence. A resume attempt against an already-completed sequence returns typed
`ACTION_SEQUENCE_ALREADY_COMPLETED`, which the client treats as success-equivalent (refetch transcript and
pending state) rather than an error toast.

**Rationale:** This directly generalizes ADR-015 Decision 10's `BLOCKED_PENDING_ROLL` gate (table item 6)
from "one pending roll row" to "any unresolved sequence state," while preserving the same block-and-redirect
philosophy Decision 10 established rather than inventing a new gate semantics.

### Group 14 — Deferred scope

**Decision (15b-33):** Cancellation, expiration, rewind, retry/regenerate, and supersession remain
deferred. Failed final narration preserves validated results and does not authorize rerolling.

**Rationale:** This is a continuation, not a resolution, of the open `known_unknowns.md` entry
"Pending-roll rewind/cancel policy" — see the `known_unknowns.md` edit accompanying this PR. The append-only
event ledger (Group 15, 15b-34) is the durable mechanism that makes "failed final narration preserves
validated results" a transactional guarantee rather than a stated intention only.

> *CRD Issue 22 lifecycle amendment (2026-10-17):* 15b-33 remains unresolved for continuing Stories.
> The only addition is the terminal-disposal boundary for a confirmed deleted Story/account, recorded
> under 15b-34 below; it is not a cancellation, expiration or rewind policy.

### Group 15 — Durable intermediate audit

**Decision (15b-34):** Every accepted intermediate roll, adjustment, or mechanical decision commits an
append-only action-resolution event atomically with sequence advancement. These events preserve durable
mechanical provenance without becoming sheet, canon, or delivered-result authority. `rpg_roll_audit`
remains delivery-gated and tied to a non-null final `turn_id`.

> **CRD Issue 22 lifecycle amendment (Owner-accepted 2026-10-17)** — applies to 15b-34 (“Every accepted
> intermediate roll, adjustment, or mechanical decision commits an append-only action-resolution event
> atomically with sequence advancement.”), its DB-trigger clause, and the Group 14 / 15b-33 deferral.
> Authority: [CRD Issue 22 #206](https://github.com/AfterworldsAI/afterworlds/issues/206), the
> [accepted lifecycle ADR amendment contract, revision 1](https://github.com/AfterworldsAI/afterworlds/issues/206#issuecomment-6246562569)
> and the [field/store retention matrix, revision 1](https://github.com/AfterworldsAI/afterworlds/issues/206#issuecomment-6246563742);
> repository copies in `docs/architecture/crd-issue-22-governing/`.
>
> **Superseded portion:** the append-only/no-delete guarantee only for confirmed terminal erasure of
> the entire Story/account. 15b-34 stays the ordinary rule and 15b-33 stays unresolved.
>
> **Inserted clause:** “For a confirmed terminal erasure of the entire Story/account, fence submission
> and resume, then remove its pending request, sequence JSON, intermediate events and final audit
> content through a guarded lifecycle path. This is disposal of a no-longer-existing Story, not a
> gameplay cancel, expiration, rewind, mechanical decision, retry or refund for a continuing Story. An
> unfenceable in-flight external operation is a visible operational failure to resolve within the
> approved deletion service deadline; it is not an indefinite gameplay-policy hold.”
>
> **Preserved:** normal atomic sequence advancement and recovery after failed narration in an existing
> Story; 15b-33 remains unresolved.
>
> **Common amendment clause (verbatim):** Ordinary operation retains this ADR's append-only, immutable, transactional, replay and provenance requirements. A verified, explicitly confirmed Story or account-wide terminal deletion, or an approved record's retention expiry, is a separately authorized lifecycle operation. It may remove only inventoried in-scope content or expired minimized records through the owning service and a reviewed migration/maintenance contract. The operation records trusted actor, subject/scope, confirmation and source revision, policy version, exact affected classes/counts, per-store progress, timestamps and verification in minimized append-safe receipts. It fences new work, preserves unrelated subjects, shared Rules Packages, current money/access reconstructability and perpetual BYOK rights, and prevents restore, replay, delayed jobs and reindex from resurrecting erased data. Existing database UPDATE/DELETE triggers are not simply disabled by an ad hoc administrator action; the reviewed lifecycle path must preserve ordinary immutability and have tests for its exceptional behavior. An operational receipt is not a retained copy of narrative, provider, RPG or credential payload. This exception neither resolves gameplay cancellation/expiration/rewind nor creates a refund, credit repair, payment event or new entitlement path. Backups and legal exceptions follow the accepted CRD Issue 22 matrix; final deletion cannot be claimed before verified backup disposition.
>
> A service that cannot meet the approved 7-day live or overall 30-day backup deletion limit is an
> unmet prerequisite, not grounds for an implicit extension.

The Phase 2 contract:

- A dedicated append-only event table, or an equivalent normalized immutable persistence shape, owned by
  the action-resolution subsystem. Exact repository-native naming/schema is a mandatory Phase 2 advisor
  checkpoint — not decided here, in the same way Group 8 leaves the shared-machinery extraction shape to
  an advisor checkpoint rather than guessing at it.
- Events are keyed by `sequence_id`, `step_id`, an ordered event identity, and event kind, and carry stable
  `story_id`/`session_id`/`character_id` identity directly on the common envelope (Round 5) — so final audit
  construction never needs to join `ActionResolutionSequence` or `RpgSessionState` for these values.
- Every accepted `ResolvedStepKind` is covered: player roll, AI roll, hidden roll, adjustment, and
  mechanical decision.
- Each event preserves provisional effects, timestamps, and mechanical provenance in its common envelope,
  plus a kind-discriminated payload: roll-kind events preserve the applicable instruction snapshot,
  submission source, raw or aggregate input, and derived selections/subtotal/total/outcome; adjustment
  events preserve the resulting instruction snapshot and a string accepted option ID; mechanical-decision
  events preserve the complete decision snapshot (including decision ID and revision) and a string accepted
  option ID. No event carries fields outside its own kind's payload (see **Action-Resolution Event Ledger**
  below for the exact shape).
- The event and its corresponding sequence advancement commit atomically — one write, one commit; no
  partially-advanced sequence with a missing event, and no orphaned event without a matching advancement.
- Invalid, stale, rejected, or duplicate submissions change neither the sequence nor the event ledger.
- Append-only behavior is enforced at the database layer — the same trigger-based pattern `rpg_roll_audit`
  already uses (`persistence/orm/rpg.py:23`, migration 0011). Phase 2's migration and tests must cover it.
- `rpg_roll_audit` stays semantically unchanged as the final delivered-result audit: non-null `turn_id`,
  written only inside the final delivery transaction, per ADR-015 Decision 1.
- On successful narration: final `rpg_roll_audit` rows are derived from the immutable action-resolution
  events, sheet effects apply, the sequence completes, and all of it commits together with the delivered
  Turn. This derivation is field-complete (Round 5): every `rpg_roll_audit` column other than DB-generated
  identity and the final `turn_id` has a named source on the roll event's envelope, payload, or embedded
  `RollInstructionSnapshot` — see **Final Audit Projection** below.
- On blocked, refused, or failed final narration: the Turn, `rpg_roll_audit` rows, sheet effects, and
  sequence completion roll back exactly as ADR-015 Decision 1 already requires — but the previously
  committed `ready_for_narration` sequence and its event ledger survive that rollback undisturbed. A later
  resume attempt reuses exactly those recorded mechanics; it does not authorize rerolling, re-deciding, or
  regenerating a different outcome (continuation of 15b-33).

**Rationale:** This is audit completeness and transaction correctness, not anti-cheat or fairness
enforcement — Group 5's disclaimer (15b-17) still governs cryptographic/attestation scope. Supersession
table item 8 identified a real gap: nothing durable survives between "a mechanical operation was accepted"
and "the Turn that narrates it is delivered," which forces Phase 2 to choose between losing a validated
result on rollback or persisting trust-relevant mechanics outside any audit boundary. An append-only event
ledger closes that gap without touching ADR-015's delivery-transaction rollback discipline: sequence state
remains provisional operational state with no independent audit weight, the event ledger is immutable
pre-delivery provenance, and `rpg_roll_audit` remains the sole final delivered-result audit. Committing the
event atomically with sequence advancement — rather than as an afterthought write — is what makes "no lost
validated result" a transactional guarantee instead of a best-effort one.

### Group 16 — Persisted decision request snapshot

**Decision (15b-35):** A pending mechanical decision is backed by the same stored-snapshot authority
pattern as a pending roll. `MechanicalDecisionSnapshot` is the backend-authoritative record — analogous to
`RollInstructionSnapshot` — persisted for the lifetime of the pending decision and referenced by the
sequence's `current_decision_request_id`. `PendingMechanicalDecisionView` gains a `decision_revision`
field; a decision submission requires `expected_decision_revision`, validated and rejected/rehydrated on
mismatch exactly as `expected_instruction_revision` already governs roll submissions (15b-13).
`ResolvedSequenceStep` gains `decision_snapshot: MechanicalDecisionSnapshot | None` and
`accepted_option_id: str | None` alongside its existing roll-shaped fields, so a `MECHANICAL_DECISION`
step's stored authority — and the audit/event row later reconstructed from it (15b-34) — never depends on
re-reading live adapter or Character Sheet state at validation or reconstruction time.

**Rationale:** ADR-015b already requires this level of authority for rolls — a structured snapshot, stable
identity (`term_id`/`instruction_id`), and revision-gated staleness rejection. Mechanical decisions are a
first-class pending-interaction kind (15b-19), not a lesser one, and the inherited ADR-015 principle of
"stored-snapshot authority over later live-state drift" (see **Inherited ADR-015 Decisions** below)
already applies to both interaction kinds — this decision makes that application explicit instead of
leaving decisions as the one interaction kind without a defined stored contract. Removing mechanical
decisions from scope was the offered alternative, but it would silently cut acceptance criterion 11, the
`submit_decision` service method, `MECHANICAL_DECISION_INVALID`, and `SequenceInteractionKind.DECISION` —
a materially smaller lifecycle than the one already accepted across 15b-19 through 15b-24 — so the
additive fix is the correct, smaller change.

### Group 17 — Generic two-participant contests (accepted amendment, 2026-10-14)

**Decision (15b-37, accepted 2026-10-14; see the acceptance status note):** CRD Issue 15b executes generic two-participant ability-check contests
in v1. It does so through the action-resolution lifecycle above and one new adapter operation. That
operation is governed by the Owner-adopted SRD 5.1 contest supplement:

- **The comparison.** Code compares the two participants' authoritative final check totals, and the
  greater total wins.
- **A tie.** Equal totals preserve the situation that existed before the contest.
- **Specific SRD 5.2.1 mechanics** keep their own rules.

#127 acceptance criterion 8 keeps its text and stays positive execution.

**Forms that are distinct and not converted.** Each of these keeps its current rule and status. None
satisfies criterion 8.

| Form | Rule | Status |
|---|---|---|
| Generic contest (this Group) | both participants check at once; totals compared; tie preserves the prior situation | S1 supplement plus C9 creature skills; executable after acceptance |
| A later check against a recorded total | Hide: the Stealth total becomes the DC to find the hider (`rules-glossary.md`:875; C8 `dc_kind: recorded_check_total`) | unchanged; not executed by 15c |
| Passive comparison | Passive Perception (`glossary.passive_perception`, prose-bound, `gamemaster_latitude`) | unchanged; out of scope |
| Fixed or formula DC | Influence's higher-of DC, escape DCs, Investigation against a spell save DC | unchanged (15c checks where admitted) |
| Attack and save mechanics | Grapple and Shove are saving throws in SRD 5.2.1 | unchanged (15c operations) |

**Authority.** Each item below names where the authority comes from:

- **Comparison and tie: supplement S1.**
  - S1 is one authored `package_patch` override. It APPENDs the prose-bound component
    `play.d20_tests/contest`, which carries the exact SRD 5.1 excerpt, the three adopted points and the
    CC-BY-4.0 attribution.
  - It is authored against release `5.2.1-corpus.8781d4e0-a3b` under the deterministic override id
    `b9134dea-52c3-546a-b13c-795fe16bfe90`. This is the existing authored-authority mechanism of
    ADR-005d Decision 10, as amended 2026-08-08. It never claims SRD 5.2.1 provenance.
  - The contest operation's governing set includes that component, so its certification fingerprint
    binds the exact text and override (`component_schema_id` `802ea038…`).
  - Under a binding whose effective authority lacks the component, a contest refuses as missing
    authority. Under a binding that changes it, the contest refuses as incompatible certification.
  - Each contest certificate records the binding's `override_set_uuid`.
- **A character's check.** The accepted 15c check procedure applies, unchanged, to that character's own
  state:
  - the ability modifier;
  - skill proficiency and Expertise;
  - the Proficiency Bonus band;
  - Advantage and Disadvantage from recorded conditions;
  - every existing hold and contributor refusal, including worn armor.
- **A creature's check: candidate C9, `creature_skills`, schema 22.**
  - **A listed skill used with its usual ability** (the Skills table's pairing, which each C9 entry
    records explicitly) uses its printed total as the complete bonus. Nothing is added to it.
  - **A listed skill used with any other ability**, such as Strength (Acrobatics): the source permits
    the pairing (`playing-the-game.md`:239), but the printed total is for the usual ability only.
    - Example: the Assassin's Acrobatics +7 is Dexterity's; its Strength is +0.
    - Decomposing the total is not established, so the check refuses before any die unless separately
      supported authority exists.
    - This is a bounded adapter exclusion, not a claim that the rules forbid the pairing.
  - **An unlisted skill under a complete list** means no proficiency. Under any pairing it uses the
    chosen ability's modifier.
  - **A check with no skill** uses the ability's modifier.
  - If the profile has no `creature_skills` fact, the check refuses as missing authority.
  - Typed contributors (`creature_roll_modifier`, conditions) apply or refuse as they do for every
    creature roll.
- **What the GameMaster selects.** Selections are identities only, validated in code:
  - two distinct participants of the story;
  - each participant's ability;
  - an optional skill for each, governed by that ability;
  - display text for the stakes.

  The GameMaster never selects dice, modifiers, totals, a winner or an effect.

**Timing.**

- Both checks belong to one contest inside one action-resolution sequence. Neither participant's
  instruction depends on the other's result.
- Both participants' instruction snapshots are frozen when the contest is created (stored-snapshot
  authority).
- A player-rolled participant's check is the sequence's single pending interaction.
- The dice for a backend participant (shown AI or hidden) are generated in the same intermediate
  transaction that accepts the player's result, never earlier. No opposing total therefore exists while
  the player's roll is pending, and reloading reveals nothing.
- If no participant is player-rolled, both checks are backend-generated inside the originating turn's
  adjudication, as ordinary 15c rolls are.

**Representation.** This introduces no new event kind and no new outcome value.

- **Each participant's check** is an ordinary roll-kind step and event (`PLAYER_ROLL`, `AI_ROLL` or
  `HIDDEN_ROLL`) with `purpose = CONTESTED` and `dc = None`. Its `outcome` is the existing
  `"undetermined"`, because a contest roll has no target number.
  - Neither roll is ever recorded as success or failure against the other's total.
  - The second roll is never resolved with the first total as its DC. `>=` would award every tie to one
    side, which the adopted rule forbids.
- **Backend-only contest linkage** goes on each participant's `RollInstructionSnapshot`:
  - the contest identity;
  - the participant and counterpart subject references;
  - the supplement certificate.

  None of it enters `PlayerRollInstructionView`.
- **The combined resolution** is computed by code exactly once, when the second total is accepted. It
  is committed atomically with that completing roll event, as a typed, immutable contest resolution on
  the event's payload, set only on a contest-completing roll event. It holds:
  - the contest identity;
  - both participants' subject, step and total;
  - `result` = `win` or `tie`;
  - the winner, or none on a tie;
  - the certificate.

  Recomputing it from the two immutable participant events must reproduce it; a mismatch is a typed
  integrity failure at resume.
- **A tie** is `result = tie` with no winner and no effect. The Writer is told that the situation is
  unchanged.

**Consequences.** A generic contest establishes a winner or a tie, and nothing else. It applies:

- no sheet change;
- no condition;
- no damage, movement or attitude change;
- no resource change.

Its result is a narrative fact for the Writer. That is what structurally keeps a contest from standing
in for Hide (Invisible), Influence (attitude), Grapple or Shove (saves and conditions). Those effects
remain reachable only through their own operations. The GameMaster prompt contract must route such
actions to those operations.

**Action accounting.** Resolving the comparison and accounting for the initiating action are separate
steps.

- **The comparison** (S1) prescribes no action cost and spends nothing.
- **The initiating effort** is the action the initiator takes. Its cost is governed by SRD 5.2.1 and by
  the accepted 15c action-accounting contract (`pipeline/rpg/economy.py`, contract G1), not by the
  supplement:
  - "When you do something other than moving or communicating, you typically take an action"
    (`playing-the-game.md`:612).
  - An improvised action is one "not detailed elsewhere in the rules", for which the GameMaster says
    "what kind of D20 Test you need to make" (`:675`).
  - "You can take only one action at a time" (`:679`).
  - A Bonus Action exists only where a feature states one (`:685`).
  - A Reaction exists only where an ability or situation provides one (`:693`).

**Where each turn situation leads.**

| Turn situation | What happens |
| --- | --- |
| No turn is active (exploration or social play) | No per-turn use is recorded. This matches every admitted 15c check |
| A turn is active and the initiator is the active subject | The contest takes the turn's one action, `glossary.action/action`, for the initiator, through the existing economy. It refuses before any die if that action is already used or the initiator cannot take actions |
| A turn is active and the initiator is not the active subject | Initiating would need a Reaction or a Readied action. Reactions are not executable (`economy.py`), so the contest refuses before any die |
| The initiating effort is offered as a Bonus Action, a Reaction or a free effort | No admitted typed authority grants that, so the contest refuses |
| The resisting participant | Its check is part of the contest the initiator's action triggers. No source states a cost for it, so no use is recorded, as for saving throws in 15c. No Reaction is spent |

Movement, Reactions and Ready are not built here. **One product policy remains, proposed and not
decided.** In an active turn, the source's "typically" leaves the GameMaster latitude to treat an effort
as part of movement or communication. The proposal: for v1, the contest operation always charges the
initiator's action in an active turn, and refuses rather than accepting a GameMaster-declared costless
contest.

**Accepted 2026-10-14 (Owner, with PR #194).** During an active combat turn, the initiating
participant's contest costs its one action, `glossary.action/action`, charged through the existing
economy; a GameMaster-declared costless contest in an active turn refuses. The resisting check costs no
additional action and spends no Reaction. Outside active combat no per-turn use is recorded. The
off-turn, Bonus Action, Reaction and free-effort refusals in the table above remain binding.

**A related observation, out of scope and not changed here.** Admitted 15c check operations (fixed-DC,
difficulty, tool) record no action use in an active turn either (`economy.costs`). That is surfaced for
review, not patched here.

**Audit and visibility.**

- **Final audit rows.** Each participant roll derives one final `rpg_roll_audit` row as Group 15
  requires, with `dc` NULL and `outcome` `undetermined`. The contest resolution reaches the
  delivered-result audit from the completing event alone. Its exact column or encoding extends the
  Final Audit Projection table and its nullability sibling check, at Phase 2's mandatory ledger/audit
  advisor checkpoint. It never reads sequence, session, adapter or sheet state.
- **A hidden participant** is a `HIDDEN_ROLL`. Its total and modifiers, and whether hidden modifiers
  exist, never reach a player DTO or the Writer. Leaving out the backend linkage is not enough on its
  own, because public `purpose = CONTESTED`, progress counts, labels or Writer framing can still disclose
  a counterpart. There are two different cases:
  - **A known opponent whose roll is hidden.** The character perceives the opposition, for example
    someone holding the door. The public projection may present the check as a contest and name the
    perceived counterpart. Only the counterpart's numbers are hidden.
  - **A counterpart whose existence is hidden.** The character does not perceive the opposition. The
    public projection is then an ordinary check, labelled for the character's own effort:
    - `purpose` is the ordinary skill or ability check purpose, never `CONTESTED`;
    - the counterpart is not named, and progress counts the player's own steps only;
    - the result is presented as the effort succeeding or not;
    - the Writer receives the same filtered framing.

    Nothing discloses the hidden linkage or whether hidden modifiers exist.

  Backend events and the combined resolution keep full, immutable authority in both cases. This
  carries the accepted privacy boundary (15b-17, ADR-015 Decision 5) through to contests. It is not a
  new stealth or detection mechanic, and whether a counterpart is perceivable is a GameMaster-selected
  identity validated like any other selection.
- **A shown participant** is an `AI_ROLL`, visible as ordinary shown rolls are.

**Preserved invariants.** All of the following still hold:

- one pending interaction;
- atomic event plus advancement;
- rejection of stale, duplicate and concurrent submissions;
- no provider or settlement call between narrations;
- failed or refused final narration preserves both participant events and the resolution, without
  rerolling, and an identical-facts retry is idempotent;
- final audit, Turn and sequence completion commit together.

**Proof that criterion 8 requires** (Phase 2 without HTTP; Phase 3 fake-provider E2E):

- **Ordinary selections:** contests with different skills (Athletics against Athletics; Athletics
  against Acrobatics) and plain ability contests.
- **Outcomes:** both win directions, and equal totals preserving the prior situation.
- **Opposition types:**
  - a player against a shown AI participant;
  - a player against a hidden participant;
  - a character against a creature, with a listed skill, an unlisted skill and an empty list.
- **Lifecycle:**
  - reload between the two results;
  - stale, duplicate and concurrent submissions;
  - source or state drift refused through certification or stored snapshots;
  - no provider or settlement call during deterministic advancement;
  - failed resume followed by an identical-facts retry.
- **Production reachability.**
- **Combat accounting:**
  - an active-turn initiator spends its action;
  - a used action refuses;
  - an off-turn initiator refuses;
  - no use is recorded outside an active turn.
- **Hidden-counterpart projection:** the player DTO, progress and Writer framing are indistinguishable
  from an ordinary check.
- **Refusals:**
  - a missing supplement;
  - a changed supplement;
  - a missing creature-skill fact;
  - a listed skill used with an atypical ability;
  - an unexecuted contributor.

Refusal and representation tests do not count as positive coverage. A two-actor engine fixture alone
is not v1 delivery.

**Gates, in order.**

1. **Before dependent lifecycle implementation:**
   - independent review and exact native semantic acceptance of S1 and of the C9 native packet;
   - the explicit #129 resume-gate disposition.
2. **The landing gate for the authority.** This follows acceptance and comes with or before the
   dependent code that reads it:
   - recording the C9 successor;
   - landing schema 22 with it;
   - recertifying every 15c operation against the new projection, as C8 did.

   Dependent code is written and proven against that recorded authority. S1 is applied to isolated
   fixtures in memory, as `supplement-s1/validate_s1.py` does.
3. **A later operational gate, never performed by agents here:** activating S1 in each package's
   override state, and any publication. This is separately authorized and is not a prerequisite for
   writing or proving dependent code.

*Gate status, 2026-10-14:* in gate 1, the exact acceptance of S1 and the C9 native packet is given
(Owner, with PR #194); the explicit #129 resume-gate release is **not** given. Gate 2 is discharged by
the next 15b PR: C9 recorded (`01729b53…`, projection `3703faf5-…`), schema 22 landed with it, and all
14 executable 15c operations recertified with no governing fingerprint moved (C9 typed only creature
profiles, which are certified per subject). Gate 3 is untouched.

**Ownership.**

- **15b:** the contest lifecycle and the adapter operation.
- **The Rules Package authority seams:** S1 and C9.
- **15c:** its exclusion of contests described its completed scope and stays as history.
- **19b:** consumes the API and owns no comparison or dice authority.

**Rationale.**

- The Owner made positive contest execution a v1 requirement. The accepted SRD 5.2.1 corpus states no
  contest rule: `DcKind.CONTESTED` is used by no C8 fact. The adopted supplement is therefore explicit,
  separately identified authority under the existing override mechanism, not an adapter fallback.
- Creature checks need the printed Skills entry. In C8, 159 of the 429 printed entries equal the
  modifier plus twice the Proficiency Bonus, and two fit no derivation. Recording the printed totals is
  the only representation that neither invents nor double-adds a bonus.

---

### Group 18 — Interrupted actions (amendment, accepted 2026-11-28)

**Why this Group exists.** #211's M2 needs an action paused at a trigger point: a goblin breaking past
a fighter is stopped right before it leaves his reach while he decides on an Opportunity Attack; a
companion's readied action shuts a door in its face when it reaches the doorway; a centaur's
Trampling Charge takes a hit and carries on. The sequence lifecycle above already pauses for a
mechanical decision, delivers the Turn that reached the pause, keeps the ledger through a blocked
narration and resumes through `orchestrate_rpg_resume`. Four things are missing, and Group 18 adds
only those:

1. a decision whose subject is not the actor (today a sequence and its ready bundle name one
   `character_id`, the story's character);
2. a typed record of an unfinished move that resume reassesses rather than replays;
3. executable Reactions: Opportunity Attacks and readied responses, with a validated trigger and the
   Reaction spent;
4. somewhere for encounter state to live: whose combatant turn it is, movement and Reactions spent,
   Readied actions.

**Rules authority.** The SRD 5.2.1 Rules Package (`srd-5-2-1-corpus-8781d4e0-a3b-c11.json` since
5 December 2026, #231; `…-c10.json` from 3 December 2026; `…-15b-c9.json` when this Group was accepted; release `5.2.1-corpus.8781d4e0-a3b`). Prose quotations are from
`docs/sources/community/dnd-5e-srd-markdown/`. The records this Group executes:

| Rule | Record › component | Handling |
|---|---|---|
| Opportunity Attack: "when a creature that you can see leaves your reach using its action, its Bonus Action, its Reaction, or one of its speeds"; it "occurs right before the creature leaves your reach" | `glossary.opportunity_attacks` › `opportunity_attack` (Reaction cost, one attack roll); `play.combat` › `opportunity_attacks` | mixed; trigger prose-bound |
| Being moved without your action, Bonus Action or Reaction provokes none | `play.combat` › `opportunity_attacks` | prose-bound |
| Disengage prevents it | `glossary.disengage` › `no_opportunity_attacks` (`reaction_provocation`) | structured |
| Teleporting never provokes | `glossary.teleportation` › `teleportation` | prose-bound |
| Reach is 5 ft unless a rule says otherwise | `glossary.reach` › `default_reach` | prose-bound |
| One Reaction until the start of your next turn | `glossary.reaction` › `reaction`; `glossary.ready` › `readied_reaction` (`effect_duration` until the subject's start of turn) | prose-bound / mixed |
| Ready: a perceivable trigger and a response; react right after the trigger finishes, or ignore it | `glossary.ready` › `trigger_and_response` (prose-bound, `contextual_applicability`), `trigger_resolution` (`triggered_resolution`, optional, `immediately_after_trigger`) | prose-bound / structured |
| Readied spell: Concentration, slot expended | `glossary.ready` › `readied_spell`, `readied_spell_dissipates` | mixed |
| Breaking up a move | `play.combat` › `breaking_up_move` | prose-bound |
| Initiative | `play.combat` › `initiative_roll` (typed), `initiative_order`, `ties`, `rounds_and_turns` | mixed / prose-bound |

**Decision (15b-38): scope.** Group 18 executes an action interrupted at a trigger point inside the
existing action-resolution lifecycle. The executable Reactions are exactly two:

- an **Opportunity Attack**: "one melee attack with a weapon or an Unarmed Strike against the
  provoking creature" (`rules-glossary.md`, *Opportunity Attacks*), through the accepted 15c attack
  operations. For a character that is a melee weapon attack or an Unarmed Strike; for a creature, a
  roster entry that is a melee attack. A ranged attack, a spell or a save effect is never an
  Opportunity Attack, even where the roster admits it as an ordinary attack (a goblin's Shortbow);
- the response of a **Ready**: an action the 15c operations already execute, a typed spatial update
  (a door closed), or a move up to the reactor's Speed.

Every other Reaction keeps refusing as today (`economy.py`), including spell Reactions and feature
Reactions. A readied spell refuses (`glossary.ready` › `readied_spell`), since general spell execution
is excluded (`capability.py`). A general reaction framework stays out of scope. Reactions and Ready
execute only in an encounter with recorded Initiative (15b-48); outside one, nothing is a trigger, so
a move outside combat is never paused for a Reaction.

**Decision (15b-39): actor and subject.** The sequence's `character_id` keeps its meaning: the story's
character whose session the sequence belongs to, for sheet effects and audit identity. Two references
are added, each a `SubjectReference` (character, creature or cast member, checked against the story):

- each step records its **actor**, who acts in it (the goblin moving, the fighter attacking);
- each stored decision snapshot (15b-35) records its **subject**, whose choice it is.

A decision is offered to the Sojourner only when its subject is a character they control. Any other
subject's choice is the GameMaster's (15b-44) and is never offered as a pending interaction. 15b-19
stands: at most one pending interaction per sequence.

**Amendment (CRD Issue 15d M2): an operation actor other than the hero.** *Status: proposed, pending
Owner merge (#231 M2 candidate, amendment M-2, implementing OD-M2-1).* A `RollProposal` may name an
`actor`, a character subject that must be an open classed companion of the story; null means the
hero. It is admitted only for the operations the manifest lists as companion operations; any other
refuses the whole Turn before any die. The sequence's `character_id` stays the hero. A die is the
Sojourner's only when its roller is the hero, so every roll a companion makes is a backend roll
whatever the story's `dice_handling`, and a hidden one stays off player surfaces. The decision
subject decides who chooses: the Sojourner for the hero, the GameMaster for a companion. A
companion's choice is never a pending interaction, and no Sojourner standing preference is read from
or written to a companion's sheet. A Turn carrying companion operations may still pause for the
hero's own eligible Reaction or a shown die the hero rolls; the companion operations before the pause
commit with its checkpoint and are not re-run on resume.

**Decision (15b-40): the interruption point.** When adjudication finds a trigger on a route, the
move is resolved up to the trigger point and no further. For an Opportunity Attack that is the last
square inside the reactor's reach, since the attack occurs right before the mover leaves it. For a
Ready it is the step at which the trigger finishes (`trigger_resolution`). Then:

- The spatial update staged with that Turn records the mover on the square it reached and the
  `sequence_id` that holds the pause (the mapper revision's existing `sequence_id`).
- If the pause waits on the Sojourner, the Turn is delivered with the pending decision, exactly as a
  decision-first sequence is today (Phase 2 note, *Knockout*). The Writer narrates up to the pause and
  no further.
- The staged revision commits with that delivered Turn under the delivery-gated transaction; a
  blocked Turn rolls it back with everything else.

The mapper only answers geometric queries: where a route leaves a distance Sojourn supplies, what a
creature can geometrically see, which square a step enters. It holds no notion of a Reaction.

**Decision (15b-41): a move continuation.** An unfinished move is recorded in the sequence as a typed
continuation, normalized rather than hidden in one opaque blob (the 15b-18 rule for sequence state):

- the mover (`SubjectReference`) and the movement kind (ordinary or committed; forced movement is
  never a continuation, 15b-45);
- the declared route intent, as squares, and the destination;
- the route actually travelled so far, step by step, with the movement spent on each step;
- the trigger that paused it and the revision staged at the pause;
- for movement a feature grants, the granting feature and its terms (Forceful Blow's half Speed
  straight toward the target), and for committed movement, its roster entry (15b-46);
- the intended action at the end of the move, if one was declared (an attack after a Pounce, the Gore).

The continuation records intent, not authority. On resume, adjudication reassesses it against the
state as it now stands: the mover's Hit Points, conditions and Speed; the current revision's
geometry (a door shut since the pause is shut); and any Ready that the rest of the route meets. It
never replays the stored route. If the mover dropped to 0 Hit Points, the move ends where it is. The
travelled steps are appended to the ledger as they are accepted, so a blocked resume Turn loses
nothing already committed (15b-34).

**Decision (15b-42): validating an Opportunity Attack.** The trigger is code-checked before anyone
is offered the attack. All of these must hold:

- the reactor's Reaction is unspent (15b-48);
- the reactor can see the mover at the trigger point, judged by adjudication from the mapper's
  geometric sight, light and the reactor's conditions;
- the reactor has an eligible melee attack (15b-38), and the mover leaves the reach of that attack
  (default 5 ft, `glossary.reach`); a reactor with only ranged attacks has no Opportunity Attack;
- the mover moves using its own action, Bonus Action, Reaction or speed, so forced movement and
  teleportation never qualify;
- the mover did not Disengage, and the movement's granting feature does not exempt it.

Exemption belongs to the granting feature, not to the movement kind (15b-45): ordinary movement can be
exempt and committed movement need not be. The exemptions are a code-owned list, reviewed like the
15c creature roster, each citing its record:

| Exempt movement | Record › component | Kind |
|---|---|---|
| Forceful Blow's move toward the target ("without provoking Opportunity Attacks") | `classes.barbarian.brutal_strike` › `forceful_blow` | ordinary |
| Trampling Charge (Centaur Trooper) | `monsters.centaur.centaur_trooper` › `bonus_actions` | committed |
| Charging Horn (Unicorn) | `monsters.unicorn.unicorn` › `legendary_actions` | committed |
| Engulf (Gelatinous Cube) | `monsters.gelatinous_cube.gelatinous_cube` › `actions` | committed |

Instinctive Pounce (`classes.barbarian.instinctive_pounce` › `instinctive_pounce`) is not exempt.

When every check holds, the reactor's choice is a decision (15b-39): the Sojourner's for their own
character, every time, since Sojourn never takes a Reaction for them (Owner, 2026-11-25); the
GameMaster's for anyone else. Taking it spends the Reaction until the start of the reactor's next
turn, recorded with the existing `TurnBoundEnd(boundary="start", of=reactor)`. Declining spends
nothing.

**Decision (15b-43): a Ready, held and fired.** Readying records in encounter state (15b-48) the
reactor, the trigger, the response and the turn it was readied in. Taking the Ready action spends that
turn's action under the 15c economy. Waiting for something is a Ready, with no Delay rule (Owner,
2026-11-26).

- **Trigger kinds.** A trigger that is a spatial fact on a route (a creature enters a named square or
  area, leaves a square, comes into the reactor's sight) is checked by code against every route query
  that could meet it. Any other perceivable circumstance is judged by the GameMaster at a step
  boundary and recorded with that basis, since the record itself leaves trigger applicability to
  context (`trigger_and_response`, `contextual_applicability`).
- **Firing.** The response comes right after the trigger finishes. The Sojourner chooses to react or
  ignore the trigger for their own character's Ready; the GameMaster chooses for anyone else's.
- **Spend and expiry.** Reacting spends the Reaction until the start of the reactor's next turn. An
  unfired Ready ends at the start of the reactor's next turn.
- **Staging.** A response's spatial effect, such as the closed door, is a typed update staged with the
  Turn in which it fires.

**Decision (15b-44): GameMaster-controlled reactors in the same sequence.** An Opportunity Attack or
readied response by a creature or cast member is resolved in the same adjudication, with no question
to the Sojourner. Its decision is recorded as a decision event with the GameMaster as chooser, and its
attack roll goes through the dice rails as a backend roll in the same sequence. If nothing material
changes for the mover (15b-45), an ordinary move continues to the end of its route in the same Turn.

*Amendment (CRD Issue 15d M2, M-2; status: proposed, pending Owner merge).* The proposed first
sentence of 15b-44 reads: "An Opportunity Attack or readied response by a creature, a cast member or
a **classed companion** (a character the GameMaster controls, ADR-015c amendment) is resolved in the
same adjudication, with no question to the Sojourner." The accepted sentence above governs until the
Owner merges this amendment.

**Decision (15b-45): "keep going?", and the movement kinds.** For an ordinary move by the Sojourner's
character, after a material change at an interruption, if continuing is still possible, the move stops
there and the Turn is delivered with a pending decision for that character: keep going along the
remaining route, or stop. This is Afterworlds interaction policy (Owner, 2026-11-26, qualified
2026-11-27), not an SRD rule. A material change is any of:

- the mover took damage, or gained or lost a condition;
- the remaining route's legality or cost changed (a door shut, a creature now in the way);
- something the mover didn't know became known to it (a hidden creature or pit revealed).

A miss, or a reaction declined, is not material, and the move goes on in the same Turn. If continuing
is impossible (Speed 0, no route left), the move ends without a question. A GameMaster-controlled
mover's continuation is the GameMaster's choice, made in the same adjudication. The three kinds:

| Kind | What it is | At an interruption |
|---|---|---|
| Ordinary | Moving with a Speed, Dash included; a Ready's move up to Speed; movement a feature says the character "can move" (Instinctive Pounce, Forceful Blow's move toward the target; Owner, 2026-11-28) | Stops and asks after a material change, as above; a feature's terms still bind the route |
| Committed | Movement a roster entry bundles into one effect (15b-46) | Never asks; continues as 15b-46 says |
| Forced | Being pushed, pulled or hurled (Shove, Forceful Blow's push) | Not a route: a typed update the effect sets; never a continuation and never a trigger for an Opportunity Attack |

**Decision (15b-46): committed movement (Owner, 2026-11-28).** Committed movement is identified only by
a code-owned roster, reviewed like the 15c creature roster, each entry citing its record. Movement no
entry names is ordinary. The Owner's reading of SRD 5.2.1: a feature whose text says the character
"can move" (Instinctive Pounce: "you can move up to half your Speed"; Forceful Blow: "You can then
move up to half your Speed") grants optional movement the Sojourner directs, so it is ordinary and
asks "keep going?" after a material change. The three entries whose text says the creature "moves"
as part of one effect are committed:

| Entry | Record › component | Exempt from Opportunity Attacks |
|---|---|---|
| Trampling Charge (Centaur Trooper) | `monsters.centaur.centaur_trooper` › `bonus_actions` | yes |
| Charging Horn (Unicorn) | `monsters.unicorn.unicorn` › `legendary_actions` | yes |
| Engulf (Gelatinous Cube) | `monsters.gelatinous_cube.gelatinous_cube` › `actions` | yes |

At each trigger, a committed move keeps its declared route and continues automatically, as far as the
mover's capabilities, the entry's terms and the current scene permit. It stops where continuing
becomes impossible (a door shut by a Ready), with the unused movement unspent. Three questions stay
separate:

1. **Does the entry grant the movement on terms?** Its terms are checked before anyone is offered an
   Opportunity Attack (15b-42).
2. **Does an effect need movement already completed?** It reads the route actually travelled from the
   continuation, never the declared route. The rhinoceros's Gore deals its extra 2d8 and Prone only
   "if the target is a Large or smaller creature and the rhinoceros moved 20+ feet straight toward it
   immediately before the hit" (`animals.rhinoceros` › `actions`); after a swerve the Gore is still a
   legal attack, without the bonus. A running jump's run-up is likewise the squares actually
   travelled.

   *Implementation note (#211 M2c3a), readings surfaced for the Owner:* the encounter keeps the
   squares the active combatant travelled this turn, from where it set out, and an attack by it ends
   that route (an explicit `attacked` event, so the route replays from the log). "Moved N+ feet
   straight toward it immediately before the hit" is read as the route's last stretch whose every
   step goes the same way and brings the attacker nearer the target (grid distance between the
   nearest squares of the two tokens); a turn or a step that doesn't close in ends it. So only the
   first attack after a charge can have the extra effect. The data types the charge on the extra
   damage only; the Prone condition is gated on the same charge because the printed sentence gives
   both one condition. With no map, the GameMaster still states the charge (OD-15c-1); with one, a
   statement the map contradicts is refused.
3. **What changed, and when?** Changes apply in order: a door closed earlier in Initiative is closed
   from the first step; a readied response applies at its trigger.

*Implementation note (#211 M2c3b), readings surfaced for the Owner:* the Trampling Charge executes
(the Charging Horn refuses until Legendary Actions do, and Engulf until engulfing does). The
GameMaster proposes the move with its entry, and right after it the entry's save effect on exactly
the creatures whose spaces the move entered, in the order it entered them (with no map, an ordinary
save effect naming them). Six readings:

- **Its own movement.** "Moves up to its Speed" in a Bonus Action is read as the entry's own
  movement: it spends the Bonus Action and the Recharge, none of the centaur's turn movement, and a
  Dash or Disengage taken for the turn's movement is no part of it.
- **Medium or smaller is one square.** A one-square token holds a Tiny, Small or Medium creature, so
  the centaur passes through any one-square token, whichever side; a Large or larger one still bars
  it. The map can't tell a Tiny creature, so every such space is priced as Difficult Terrain unless
  the creature is an ally, and the centaur can't end its move in one.
- **Every creature entered is a target,** allies included, as the text says ("each creature whose
  space the centaur enters").
- **Each target's damage is its own roll.** The creatures are entered one after another, not "at the
  same time", so the roll-once rule (playing-the-game.md › "Damage against Multiple Targets") does
  not apply.
- **The saves resolve after the move,** as one effect on the creatures entered, in order.
- **After a Ready (interim).** The move stops at the Ready like any other and goes on by itself
  afterwards unless the Reaction left the centaur at 0 Hit Points or dead. A route that would enter a
  creature after the Ready is refused for now, since the rest of the move rolls no dice yet.
- **Player-rolled dice.** When the Sojourner rolls their own dice, the charge can still enter their
  character's space (Owner, 2026-12-05: "Build the save pause now"). The creature's Turn pauses for
  their save after its last move: the announce Turn delivers the move (a delivery checkpoint, 15b-50),
  and the sequence holds their save, its effect and the rest of the creature's turn. A die of theirs
  asked before a move later in the same Turn is still refused, since a held move would have to be
  planned again on resume.

**Decision (15b-47): a route left open is the mover's choice (Owner, 2026-11-28).** When refinement
fails twice and the coarse facts leave materially different outcomes for a move (two routes to the same
square, one leaving a goblin's reach), nothing that depends on the route resolves until the route is
chosen: no spatial update, no roll, no Reaction offered, spent or erased (#211, "When refinement fails
twice"). Play does not carry on past it. The Owner's reason is to record accurately what the Sojourner
wanted.

- **The Sojourner's character.** The Turn is delivered with a pending decision for that character:
  which route they meant, offered as the distinct candidates ("Path A or Path B"). It is an ordinary
  pending interaction, so 15b-19 and 15b-31 stand unchanged: the sequence waits for the answer, which
  is recorded as a decision event (15b-35).
- **The map pops up for the choice.** The client opens the map view briefly to show the candidates,
  even when the Sojourner isn't using it, and returns the view to how it was once they choose. The
  candidates come from the player view only and are drawn at the precision the record holds (squares
  where it is gridded, zone to zone where it is coarse). They reveal nothing the Sojourner doesn't
  know: a route over an unspotted pit is shown only as a route. Showing the view changes display only;
  it never generates, rerolls, moves or reveals anything (#211 acceptance 2, 4 and 12).
- **Resolving the choice.** Adjudication then resolves the move on the chosen route against the true
  scene, exactly as it resolves a drawn route, and the outcome that differed follows from it (an
  Opportunity Attack only on the route that leaves the reach).
- **A GameMaster-controlled mover.** Its route is the GameMaster's choice, made in the same adjudication
  and recorded as a decision event (15b-44); nothing is offered to the Sojourner.

*Implementation note (#211, 2026-12-05).* How the code reads 15b-47, for review:

- **What counts as materially different** is judged on the player view, so the question never hints at
  anything hidden. Candidates differ when they end at different places (a shut way stops the mover at
  it) or when one leaves a creature's reach and another doesn't. Ways that end alike settle on the
  first and nothing is asked: disengaging, for example, removes the reach difference.
- **The announce Turn** runs the Planner and the Writer, which narrates the question. It adjudicates
  nothing else and makes no model call to build the question: the sequence it starts holds the route
  choice and the decision alone, with no operation. Nothing is staged on the map.
- **The answer's Turn** resolves the move exactly as a drawn route: the Planner runs again with the
  chosen route, then the move, its Opportunity Attacks and the GameMaster's adjudication, against the
  map and the mover as they then stand. This departs from 15b-22, where a resume only narrates, because
  nothing that depends on the route has resolved yet. Input Safety is not rerun: the Turn adds no
  Sojourner prose, and its input was checked on the announce Turn. The answered sequence completes
  first in that Turn's transaction (its decision event is never an audit row), so the move's own
  sequence, if it pauses, can start.
- **A coarse step through a way.** Into an area still sketched, the move ends at a zone, not a square.
  An open or broken way is passed; a shut one stops the mover at it and stays shut. A gridded walk opens
  a closed door instead, so the two differ until the area is drawn. The mover's token is placed in the
  zone, its square cleared.
- **Fails closed.** Without the mapper, the sequence service or an in-play character with adjudication,
  the Turn is a pipeline error and nothing changes. An answer on a map that moved on is refused the same
  way, and the answered sequence stays ready: play cannot move the map while the question stands (the
  in-character gate, 15b-31), so this needs an outside edit, but a refused answer then has no way back
  except the GameMaster's repair. Flagged for the Owner, not decided.
- **A GameMaster-controlled mover** never reaches this: a creature's route is a list of squares and
  cannot name a sketched area, so a creature's move into one is refused, not offered as a choice. Its
  move into a sketched area waits for the area to be drawn.
- **The map pop-up** opens the view while the question stands, draws each candidate's squares from the
  player view with its letter, and returns the view to how the Sojourner had it once answered. The
  answer is given with the question's own buttons; the auto-open preference is never touched.

**Decision (15b-48): encounter state (Owner, 2026-11-28, for CRD Issue 15 and 15c).** Accepted as
proposed: extend 15c's `TurnCoordination` (contract G1), which already holds the active turn, the turn instance
counter and once-per-turn uses, into the story's encounter state:

- **Initiative order**, recorded when combat starts from the dice rails' Initiative rolls
  (`play.combat` › `initiative_roll`), ties settled as `play.combat` › `ties` says and recorded;
- **whose combatant turn it is**: `begin_turn` and `end_turn` stay explicit GameMaster edges, as 15c
  specifies, but a `begin_turn` for anyone other than the next combatant in the recorded order
  refuses;
- **movement spent** in the active turn, so a move is priced against what is left, not the mover's
  whole movement (M1's stand-in);
- **Reactions spent**, each with its `TurnBoundEnd`;
- **Readied actions** (15b-43), each ending at the start of its reactor's next turn;
- **encounter end**, which clears all of it.

Encounter state changes only in the delivered Turn's transaction, as `TurnCoordination` does today, and
every change is an appended event, so it is reconstructable (CLAUDE.md invariant 11). It holds no Hit
Points, conditions or effects, which stay on the sheet and creature state. The alternative, a separate
encounter record beside `TurnCoordination`, would duplicate the turn pointer.

**Decision (15b-49): answers in words.** 15b-31 stands: a pending decision is answered through the
pending-interaction control, not in plain words ("I swing at it"). Plain-word answers are deferred;
the Owner may ask for them later.

**Transaction shape (Group 10 unchanged).** Decisions, rolls and accepted move steps during an
interruption are intermediate operations: one event each, no provider call, no settlement. Only the
Turns that reach a pause and the final resume Turn are provider-backed, each on the ordinary
access-path and settlement flow.

**Decision (15b-50): delivery checkpoints (Owner, 2026-11-28, as proposed; amends Group 15's final delivery
transaction for Group 18 sequences).** Group 15 applies a sequence's effects and projects its audit rows once, when narration
completes it. An interrupted action can deliver several Turns before it completes: a goblin's
Opportunity Attack hits the Sojourner's fighter, and the Turn delivered with "Keep going?" has already
narrated the damage. Those effects must be authoritative from that Turn, not deferred to a completion
that may be several Turns away. So, for a sequence that carries a move continuation or a Reaction
(15b-41 to 15b-44):

- **Each delivered Turn that reaches a pause is a checkpoint.** Its delivery transaction applies the
  effects of every event accepted since the previous checkpoint: Hit Points and conditions on sheets
  and creature state; movement and Reactions spent in encounter state (15b-48); the staged spatial
  revision. It derives `rpg_roll_audit` rows for those events only, and advances the sequence's
  `delivered_through` mark (the ledger position of the last event it applied). All of it commits with
  the delivered Turn.
- **Final delivery** does the same for the events after the last checkpoint, then completes the
  sequence, as Group 15 says.
- **Exactly once.** An event's effects and audit row are applied only by the transaction that moves
  `delivered_through` past it, checked by compare-and-set on the sequence revision. A retry, a reload
  or a second resume finds them applied and applies nothing again.
- **Blocked or failed narration** rolls back only that Turn's checkpoint: its effects, audit rows,
  staged revision and mark advance. The events and every earlier checkpoint survive, and a retry
  reuses the recorded mechanics (15b-33, 15b-34).
- **What the Writer sees.** Each checkpoint's Writer narrates the events up to that checkpoint and no
  further.

A sequence with no continuation and no Reaction has no checkpoint before its final delivery, so every
sequence Groups 1 to 17 describe behaves exactly as today.

*Implementation note (#231 M2, flight loss on a delivered Turn; engineering under 15b-45 and 15b-50,
not a new decision).* A hit that knocks a flier down (Prone, Incapacitated, death, or a lost Fly Speed)
at a trigger it meets aloft asks no "Keep going?": the rest of the route was a flight, so none is left
(15b-45). The trigger is marked aloft when the move is planned (`OpportunityTrigger.aloft`), and the
mark is kept in the move continuation (`MoveContinuation.aloft`, written only when set), so a resumed
move asks no moot question either. A continuation stored before the mark reads with none and asks as
it did. With no question, the hit's Turn is an ordinary delivery: it narrates the hit, then the fall,
recorded after the hit on the sheet the hit leaves (R7), and the move ends there.

The fall's die follows the fall's roller, the mover (`movement.fall_request`). In a player-rolled story
the Sojourner rolls a shown fall of their own character (`SequenceDice.player_owned`), and their reroll
of it follows the original (post-roll rerolls, item 5: "Dice ownership follows the original"). The die
is left undrawn (`aloft_fall(own_die=True)`, its pre-die
guards still checked), and the fall becomes its own sequence asking for it, as any fall that asks does.
A hidden or backend die, and another actor's, is unchanged. A move's walking fall is unchanged as well:
its die is accepted before the sequence draws it (post-roll rerolls, item 11).

A fall at a pause that asks another question still lands on that pause's Turn, as the operation after
the move's resolved proposals (`SequenceStart.landed`, the plan's `landed` flag). Its die, if any, is
drawn once under that operation and applied and audited by the checkpoint. If that fall would itself ask
(the Sojourner's die, a reroll, Slow Fall or Relentless Rage), the Turn refuses by name, because the pause
already asks one. The same holds on a resumed move's later pause.

A later hit that lands the flier on a resumed move's later pause, or on its final delivery, is the same
operation. A die that asks nothing goes on the ledger in one intermediate transaction before narration
(`ActionResolutionService.land`, compare-and-set on the sequence revision). A blocked or failed narration
keeps that die, and the retry serves it. The Turn's checkpoint or the final delivery applies and audits
it once.

On what was the final delivery, a fall that asks is held instead (`ActionResolutionService.hold_fall`).
In one intermediate transaction before narration, compare-and-set on a ready sequence, the fall becomes
the operation after the proposals (`_Plan.fall`, with `_Plan.fell`, written only when set):
- The dice it drew before asking go on the ledger, and the question becomes the pending interaction.
- The Turn is owed. It becomes a delivery checkpoint that narrates the proposals and the question,
  applies the proposals and stages the landing.
- A blocked or failed narration keeps the held fall. The retry walks the move as it walked, stages the
  landing again with no die, and asks the same question. Nothing is drawn or spent twice.
- The question can't be answered before its Turn is delivered, so a second resume is refused.
- The answer resolves the fall on the sheet that checkpoint left, and the final delivery applies it
  once, flying nothing further.

The held fall stays in the resumed sequence's own ledger: no second sequence is opened for it. Its
question adds one delivered Turn, the checkpoint that asks it.

At every site that lands a flier, a landing in a creature's space that could owe the untyped turn-end
Prone is held (`spatial_turn.shared_landing_owed`). Where C31 types the rule, the landing is held only
when the record that grounded the flier comes before the flier's own `end_turn` in the same records
(`_grounded_before`, #231 M2 integrated play). A record before that end that changed the flier without
grounding it no longer holds the landing. It is judged on the Prone the landing Turn's records
leave. A fall still to be resolved is not counted, since its answer (Slow Fall, a low die) may leave the
flier standing.

A fall can follow the records while turn ends came after the grounding record. Those ends may be
any subject's: the flier's own, a creature's, or a companion's. Each is judged again on the map as it
really stood at that end (`_fall_before_ends`, #231 M2 integrated play, engineering; the boundary
check applies AC1/4/6 and 15b-50 to every subject). That map is the first run's map at the end
(`shared_space.Scene.truth_at`, carried on `AdjudicationPassResult.shared_scene`, the Turn's landed
moves included), with the flier on its landing. It is judged on the state the earlier records and
the fall leave.
- An end whose judgement is unchanged is kept as is (an unrelated end, or a creature that stepped
  clear).
- Where any judgement changed, the fall is placed right after the grounding record, told and applied
  there, and the changed ends are replaced. Examples: Prone for a Medium creature in a Medium flier's
  space, or `exempt` for a Tiny or larger creature.
- A change that only corrects the recorded status (`exempt`, not `alone`) after an operation's
  effect on the flier keeps the fall where it resolved.

The Turn is withheld, with the generic movement refusal (15b-55) and the reason logged, where the
change can't be made correctly. It is a first-run refusal, so it persists no die, spend or sequence.
The cases are:
- a changed Prone that a later non-edge record resolved without;
- a changed Prone after an operation's effect on the flier between the grounding and the fall (its
  order with the fall isn't known);
- the judgement refusing on the landed map;
- a move landed after the grounding that moved the flier, or entered a square the landed flier holds.
  It was planned with the flier aloft; a move starting there and stepping clear is not held.

A fall whose die or choice asks the Sojourner (10 ft or more in a player-rolled story) resolves after
the records are delivered, so whether the flier lives waits on it. There, a changed Prone withholds
the Turn before its sequence is stored; a change of status only is left as judged.

The same judgement runs on a resumed delivery's fall (`_delivery_landed_ends`), before its die is
written to the ledger. It uses the map the delivery stands on, with the rest walked, and a changed
end is replaced in place, the fall keeping its place on the ledger. A delivery that moved another
token, or an asking fall whose outcome a Prone turns on, refuses there.

Fail closed:
- no record seen to ground the flier: the first record that changed it counts, and any change
  refuses;
- no map scene, or no token for the flier, where a judged end follows: refused.

A flier's own end whose judgement doesn't change is left to the hold above. Before this, ends after
the grounding were judged on the pre-landing map ("alone").

Where a Turn has several moves, the maps judged for a shared end are each course the moves can take,
not only each single move (`shared_space._landings`, #231 M2 integrated play, engineering). Creature
moves and Withdraws are taken in every combination. A push is planned on the branch the earlier pushes
took (`grapple_moves.plan_pushes`), so only that branch's plan lands with them. A later push's plan made
on an earlier push landing never lands with that push resisted, nor the reverse. The "all landed" map
is one such course. Before this it applied every branch at once. Unknown sizes and a creature with no
instance still refuse. Sizes the GM
establishes (15b-56) are remembered from the proposal that carried them even when that `end_turn`
lapses (a grounding stopped the move), so the resumed end does not ask again.

A turn end a resume resolves, where nothing in the Turn moves (no creature move, push or Withdraw,
and the Sojourner's move did not pause; `shared_space.fixed_map`), is judged in operation order
during the replay, before the operations after it (#231 M2 integrated play, engineering, not
Owner-approved). Play reaches it when the Sojourner starts a Turn in another creature's space
(a 5-ft landing on the other creature's turn: no damage, so not Prone). A die of their own then
pauses the Turn before their end (player-rolled), and the foe's turn follows. This is an architecture
change: the sequence service reads the story's active map (`mapper.store.active_scene`, read-only)
at replay and judges the end there, as the first run's `resolve_turn(shared=...)` does, so the Prone
is in the state the later operations read. It stores the map revision it judged on
(`_Plan.judged_on`, written only when set), only when that replay newly judged an end, and a
delivery checkpoint that delivers every resolved operation clears it (its own Turn moves the map). The delivery refuses if the map has moved
since, or if it has no map service; nothing re-judges the end, so that refusal stands until the map
is restored. Nothing in the engine stages a map revision between the judging replay and its
delivery. The preflight's `LATER` refusal is lifted for exactly those ends. It still refuses an end that follows a
move, a push or a Withdraw, or the Sojourner's paused move. No such end is seen in a shared space in
play: a stopped move lapses the mover's end (`rpg.service._lapses`), a completed one never ends in
an occupied square, and other moves are planned before the die.

A flight lost before the Turn, by state entering between Turns (a settled sheet correction, an older
store), falls first, before the Turn's records. Its fall is judged on the sheet as read, and the records
follow on the sheet it leaves. A predated fall that asks (in a player-rolled story, always) is that Turn's
only operation (#231 M2 integrated play, engineering, not Owner-approved). As with a route choice
(15b-47), no model is asked and nothing else resolves: the Turn delivers the landing and the question,
and the Sojourner acts on a later Turn, on the sheet the answer leaves. The Turn first tells them that
what they stated has not happened and that their turn and its action are still theirs after the fall
(the view "Your action waits"). The sequence is marked `deferred` (`_Plan.deferred`, written only when
set). Its resume gives the Writer a frame of its own: narrate the fall alone, never the stated action
as done, and end by saying they may now act; the announce Turn's Writer gets the same instruction
(ledger note `rpg_action_deferred`). Nothing of the turn's economy is spent. This replaces the earlier
refusal of such a Turn whose records changed the flier's Hit Points. The timed end of a flight, attested on
a Turn, is one of that Turn's records, so its fall follows them as any record-caused loss does.

**Decision (15b-51): what a GameMaster-controlled creature knows when it moves (Owner, 2026-12-01).**
A GameMaster-controlled creature moving on the map knows the terrain of its own domain: it plans its
route with hidden pits and the like known to it. It does not know where the party's members are, or
what they are doing, unless it has seen, heard or scented them. In the Owner's words: "the DM must
play monsters with that homefield advantage but without allowing them to be omniscient about player
position and action (unless seen, heard, or scented)." Perceiving them is the GameMaster's judgment,
which a creature's move records (the party's tokens it is aware of); the mapper never leaks the
others into its route. A party member it did not know of stops it where it runs into them, as a
hidden creature stops the Sojourner's own move. The GameMaster's own view of the map stays complete,
since adjudicating perception is the GameMaster's (issue #211 M2b3c1).

**Decision (15b-52): post-roll Reaction choices (#231 M1; proposed amendment, 2026-12-24; Codex
approved the engineering under 15b-27, 15b-28 and 15b-50; awaiting Owner acceptance).** A creature's
Reaction that answers a roll once it shows comes in two kinds. Burst of Ingenuity adds to an ability
check or saving throw. Parry adds to AC against a melee attack roll that hits. Either one is a
result-triggered decision (15b-35), taken or declined after the roller's own rerolls settle and before
anything uses the die. Code owns the trigger, the amount, the one Reaction per holder, the spend and
the recomputed outcome. The response's parameters come only from the holder's own bound, certified
typed fact; where the release states none, the roll keeps its precise pre-die refusal.

- **Who chooses (15b-39 applied).** The Sojourner chooses for a familiar their character controls.
  They are asked on a shown roll with the faces and the roll's label only, never a total, a DC or an
  AC. A hidden roll never asks: the use is kept, the standing default for hidden limited resources.
  Anyone else's Reaction is the GameMaster's choice and is never offered to the Sojourner.
- **The GameMaster's question.** It is one typed question (`decide_reaction`): the holder, the
  Reaction, its kind and amount, and the roll's engine facts. For a Reaction triggered "while holding
  a weapon", the same question carries the attestation (`weapons`, `[]` where code has no hint; there
  is no separate held-weapon field). The listed names are hints only: any weapon held qualifies. A
  `take` or a `decline` must name the weapon the holder is holding. Where no weapon is established in
  hand at that moment, the answer is `inapplicable`. It is recorded as its own answer and replayed as
  itself, never as a decline. The GameMaster never states a number or an outcome.
- **Range for Burst of Ingenuity.** Range is the GameMaster's stated spatial fact, never measured by
  code. One `auras_in_range` naming cannot say which of several rollers is near. A creature's save
  effect therefore states range per saver in `reaction_coverage`: each holder with exactly the other
  targets within its range. One eligible holder with exact coverage is asked on each covered save in
  turn, its own included, until its first take spends its Reaction. A malformed coverage, an
  unresolved range, or more than one holder that could answer refuses before any die.
- **When it is asked (amends 15b-44).** Where the question comes before any pause for the Sojourner,
  it is asked in the same adjudication on the pass's own request (its stable prefix, one more block,
  a forced tool), as before. Every question uses one key set, whichever rule built it: subjects
  as `{kind, subject_id}`, as everywhere in the adjudication contract, and the roll's target
  (DC or AC) as `against`. Where it comes after one (their own die, a reroll's say, their
  familiar's choice), the deterministic advancement that reaches it calls no provider (15b-20,
  15b-27, 15b-28). It commits what resolved so far, holds the question privately on the sequence
  (never in the Sojourner's pending-decision columns) and reports the sequence ready for narration.
  The Turn that delivers it asks the GameMaster on that Turn's access path and stable prefix, and
  settles the question's usage with that Turn. The answer is then taken by a deterministic advance,
  validated against the stored question (sequence, decision, revision, offered option) under
  compare-and-set, and recorded as a decision event with the GameMaster as chooser. Nothing else may
  be submitted while the question waits. The GameMaster's answer is never one of the Sojourner's
  steps: the step number they are shown counts only their own dice and choices, so it tells
  nothing of a question they never saw (a decline included). The event stays on the private audit.
- **What that Turn delivers.** If the sequence is then complete, it is the final delivery. If the
  answer leads to another pause for the Sojourner, that Turn is a delivery checkpoint (15b-50) for
  that pause, with no move of its own: it narrates what resolved and what they are asked next. No
  second Sojourner action and no extra empty Turn is needed to reach it. One caveat: when
  nothing completed before the next pause (a declined Parry before the attacker's damage die), that
  checkpoint narrates the pause alone.
- **Retry.** The answer commits before narration. A blocked, failed or dropped delivery after it
  rolls back only that Turn: the retry narrates on the recorded answer, asking nothing again and
  drawing no die. A failure before it (a provider refusal or failure, a malformed answer, stale
  state) commits nothing, and the retry asks again. A Turn that is not delivered is not settled,
  so the Sojourner is never charged for it. Every failure after an ask still reports the ask's
  usage on its result. The exception is a provider refusal of a later ask: the refusal rule says
  the refusing pass leaves no result, so earlier asks' usage is not reported there. That Turn has
  failed and is not billable, so this is accepted as a known M1 limitation, with no change to the
  refusal or settlement policy.
- **Audit.** The roll event is immutable. It keeps the die, its base AC or DC, and its outcome as
  rolled. Every answer is on its record's provenance (`reaction_decisions`), and every take is on
  `reactions` (`added`, `response`, `chooser`, `die`). The audit row then depends on the path.
  - *A direct record.* This is a GameMaster's answer in the same adjudication, with no sequence. The
    orchestrator writes the row from the record. Its DC is the base AC. The take is applied through
    `reactions[].added` in the provenance, and the record's total and outcome are the answered result.
  - *A sequence's ledger-derived row.* The row states the take itself. A roll bonus is a `reaction`
    modifier of the total. An AC bonus makes the row's DC the effective, raised AC that the outcome
    is judged against. The row's total is therefore its face plus its own modifiers.
  - In both cases a natural outcome is unchanged. A die rerolled before the Reaction (the reroll
    settles first) stands as its last reroll, so the take is stated once, on that row. The replaced
    die's row keeps its face, total and outcome as rolled.
- **Per-turn Reaction allowance (amends 15b-42, 15b-43 and 15b-48).** A holder whose certified
  template types an allowance of one Reaction on every turn of combat (C27
  `creature_reaction_allowance`; a Marilith, never read from a name) renews its Reaction at the start
  of each later turn of combat. The take replaces its spent record, and a second take in the same
  turn is refused. A record naming no turn renews nothing. Its Ready lasts until it fires or the
  start of its holder's next turn. A different Reaction taken in a turn keeps the Ready, logged as a
  `ready` event after the `reaction` event. The Ready cannot fire in that turn, whose Reaction is
  spent, and may fire on a later turn before it expires. Firing it spends that turn's Reaction and
  ends it. `reactions_spent` holds at most one record per combatant; a Ready and a spent Reaction
  coexist only on a record marked as having kept the Ready (`ReactionSpent.every_turn`, omitted when
  false). The GameMaster answers such a holder's Parry like any other: one question per attack and
  turn. A Sojourner's move runs under no operation certificate (a pre-existing #211 gap). So a
  renewed Reaction or a kept Ready offered on that move certifies the Reaction rule as
  `decline_reaction` pins it, and refuses otherwise.
- **Still held, before any die.** A GameMaster's question in a Turn whose move triggered Opportunity
  Attacks is held, Parry's included: its pause checkpoints the move, and no question may come
  between. So is a Parry wherever no decision can be asked (no action-resolution sequence). So is a
  Parry on an attack that follows a turn's start that came after an earlier attack of the same
  delivery. The holder's Reaction may be renewed there, and the delivery answers each holder once,
  so a later Parry would otherwise be skipped unasked. Contests and Initiative are held too, because
  their totals do not yet read a bonus. Two holders answering one roll are held, because no
  ordering is built for them yet. A ranged attack, a thrown weapon's included, is not held: it does
  not trigger Parry, so it rolls as an ordinary attack.
- **Replay across several questions.** A run may restart after each GameMaster answer. Each
  restart folds only the steps not yet accepted. So every accepted die and answer is served exactly
  once, and the question numbering does not drift.

**Decision (15b-53): several responders, contests, Initiative and turn boundaries (#231 M1; proposed
amendment to 15b-52, 2026-12-25; awaiting Codex review and Owner acceptance).** Release stays C27;
versions `15b-manifest-22` / `15b-d20-30`; prompt v52. Where this text differs from 15b-52, this
governs; 15b-52 otherwise stands.

- **Several holders on one roll (amends 15b-52's range and held bullets).** SRD 5.2.1 states no
  same-name rule for creature traits ("Combining Spell Effects" covers spells), so two sphinxes'
  Bursts on one roll each add 2. Under "Simultaneous Effects" the turn's owner orders effects that
  happen together; identical additions commute, so no order changes a total and none is offered.
  Every bearing holder is bound before any die, and one holder that cannot be executed precisely
  (an override, unrecorded uses, a non-typed fact, an ambiguous range) keeps the hold for all, so
  none is skipped unasked. Each holder decides independently and is asked in one fixed, replayable
  order: the GameMaster's holders by id, then the Sojourner's own. That order is a question order,
  not an effect order. The GameMaster's question shows a total that includes earlier takes on that
  die; it does not list which holder took them. The Sojourner's question still shows the faces and
  the roll's label only (15b-52), never another holder's answer, an amount or a total. No player
  knowledge of the GameMaster's decisions is claimed or implied.
- **Contests and Initiative (amends 15b-52's held bullet).** A contest's checks and the Initiative
  rolls of `start_encounter` and `join_encounter` now read the bonus (an Initiative roll is a
  Dexterity check), and these operations govern the Reaction-answer rules. With several rollers the
  GameMaster states range per roller in the proposal's top-level `reaction_coverage` (same shape as
  a save effect's); a holder's own roll needs no range. One `auras_in_range` naming for several
  rollers refuses as ambiguous (`INVALID_SELECTION`), as does a top-level `reaction_coverage` on any
  other operation, which is never silently dropped. An unstated range beside another roller is asked
  of the GameMaster (`MISSING_STATE`), writing nothing. A shared Initiative roll is one roll: a holder
  in range of any member answers it for the whole group, its own group included. Order and ties
  follow the answered totals, then the GameMaster's `tie_order`. Surprise's Disadvantage applies to
  the die first. A holder whose Reaction is spent in the fight is not asked at a join. The encounter
  record's per-roll entry gains `reaction` (the bonus its total includes) only when non-zero, so
  earlier records are unchanged. The player's Initiative line shows each seen roll's total
  truthfully, a GameMaster's +2 included and unexplained (the Owner accepts that numerical anomaly).
  It never shows that key, the holder, its trait or its id. An unseen roll or combatant is left out
  entirely, so hidden plot and ambushes stay protected.
- **A creature created by the entry (new entrant).** A newcomer sphinx that takes Burst on its own
  entry Initiative has no stored row yet: its spent use is applied to the state it is created with,
  in the same delivered Turn, and its Reaction is spent in the encounter until its first turn. The
  same holds when the start pauses for the Sojourner's own Initiative die, is reloaded, and the
  GameMaster's question is asked on the delivering Turn. That Turn creates the sphinx once, under
  the id the announcing Turn minted. A sphinx outside the order spends the use; its Reaction stays
  untracked (15b-48).
- **Reaction windows (amends 15b-52's same-delivery Parry hold).** A take spends the holder's
  Reaction for the later operations of the same resolution, as the commit spends it. A turn start in
  the run renews it where the commit would ("until the start of your next turn"; a typed per-turn
  holder on every turn of combat), and the holder may be asked again. A decline spends nothing. A
  later attack on a holder whose Reaction is spent lands with no question. Two holds are lifted: the
  Parry hold on an attack after a turn start that followed an earlier attack, and the Burst hold on
  a holder whose own turn starts later in the same Turn, which is asked again after that turn
  start. A holder cannot spend its Reaction twice in one window:
  - the preflight's action economy refuses an attack on a holder inside its own turn before any die;
  - a creature's own Reaction-spending operation exists only as a trigger decision on an interrupted
    Sojourner move, whose Turn holds no attack on a creature;
  - a run refuses a second post-roll take by one holder.
- **Eligibility at binding.** Each bound Burst holder is judged again on the state its die is rolled
  in, with the turn edges before it applied. The preflight may count a holder with a timed
  Incapacitated condition as able, because that condition may lapse at an edge. Such a holder is
  asked only once the condition has actually lapsed. A holder with no daily use left is not asked.
  An overridden authority still refuses.
- **The GameMaster's question budget.** A Turn total: no more questions than the rolls drawn times
  the distinct GameMaster-chosen holders, counting holders already answered on applied checkpoints.
  It is not a per-roll cap. A repeated or non-advancing question fails before any provider call.
- **Still held, before any die.** Burst on the `initiative` operation's roll, a first-aid check, a
  death save (`begin_turn`) or a fall's save; and Burst chosen by the GameMaster in a Turn whose move
  triggered Opportunity Attacks. That guard is vacuous for Parry. On an interrupted move every
  attack targets the mover, a character, never a Parry holder.
  A fall is scanned for a bearing holder at announce if any total one eligible reroll could leave
  would reach Relentless Rage's save, so it refuses there before the reroll's question. Earlier, the
  resumed save rolled unscanned. Where only a reroll could reach the save, this over-holds. The
  remaining 15b-52 holds stand.
- **Audit and evidence.** A take on one roller of a several-roller operation (a save effect, a
  contest, Initiative) is recorded on the record's `reactions` but has no per-die final total, so
  the out-of-character reader reports it `UNVERIFIED`. With a GameMaster take and the Sojourner's
  own take on one die, the reader shows only their own take and total, and the GameMaster's amount
  stays hidden.

**Decision (15b-54): Reaction coverage of the remaining check and save rolls, and stated ranges
against the map (#231 M1; proposed amendment to 15b-52 and 15b-53, 2026-12-25; awaiting Codex review
and Owner acceptance).** Release stays C27; versions `15b-manifest-23` / `15b-d20-31`; prompt v53.
Where this text differs from 15b-52 or 15b-53, this governs; they otherwise stand.

- **Initiative, first aid and the death save (amends 15b-53's held bullet).** Burst of Ingenuity's
  trigger is "an ability check or a saving throw". The `initiative` operation's roll is a Dexterity
  check, first aid's is a Wisdom (Medicine) check, and a turn start's death save (`begin_turn`) is a
  saving throw. Each now reads a take's bonus. The bonus counts toward the death save's 10. A natural
  1 (two failures) and a natural 20 (regain 1 Hit Point) are read on the die's face, and the holder is
  still asked on either. Each route is answerable only while every certificate it rests on governs the
  Reaction-answer rules (the death save's record carries the death save's certificate). Otherwise
  the hold stands. These are single-roller routes, so a top-level `reaction_coverage` there still
  refuses. Burst on a fall's save, and a GameMaster's Burst in a Turn whose move triggered
  Opportunity Attacks, stay held.
- **A Sojourner's question before a later creature move (applies 15b-50).** A creature-move Turn may
  pause only after its last move. So a Sojourner-chosen (familiar) Reaction on a shown roll in a Turn
  where a creature moves later is refused before any die. A hidden roll never asks, so it is not
  affected.
- **Stated ranges against the map (amends 15b-52's range bullet).** Range stays the GameMaster's
  stated spatial fact. Code still never measures it to lift a hold or to run an effect. Where the
  landed map places the creatures on detailed squares, code refuses (`INVALID_SELECTION`, before any
  die) a stated range that the map contradicts:
  - a holder named beyond its printed reach of every creature it is named for;
  - a Sphinx of Wonder left out within 30 feet of a roller, or placed in range of a roller the map
    puts beyond 30 feet;
  - an omitted distance-only trait in reach, or an omitted "any creature" Emanation in reach along a
    line that Total Cover does not block. An Emanation is an area, and Total Cover on every line
    excludes a creature. A plain distance is not an area.

  Nothing is judged on a coarse or missing placement, on an unread creature (never counted as beyond
  reach), on a token an earlier operation of the Turn can move, or on a Turn interrupted for
  Opportunity Attacks or a triggered Ready. A resumed sequence rests on the check made at announce
  and does not read the map again; nothing new is persisted. An omission is judged only for a
  holder that surely works and that no earlier operation can change. Protection's 5 feet is not
  typed, so the map never narrows its hold. Predicates the map
  cannot settle remain the GameMaster's statement: ally, enemy, sight, kind, immunity and the
  wearer. The Turn fails, and nothing asks again. A refusal involving a token hidden from the party
  is generic, so the precise refusal is only its cause.
- **Visibility (the Owner's hidden-information decision applied).** The visible numerical result is
  reported truthfully, and its secret source is withheld. A GameMaster's hidden +2 shows in the
  total and outcome of the `initiative` operation, first aid and the death save, as on the
  Initiative line (15b-53), unexplained. No player surface, roll evidence or Writer view names the
  holder, the trait or the amount. As before, a Turn with a hidden roll proposal fails without
  detail. A shown GameMaster creature move refused for a creature the party cannot see is refused
  generically, with the precise refusal kept as its cause.

**Decision (15b-55): the party's refusal text, and a readied door's Reaction (#231 M1; proposed
amendment to 15b-54, 2026-12-26; awaiting Codex review and Owner acceptance).** Release stays C27;
versions `15b-manifest-24` / `15b-d20-32`; prompt v54. Where this text differs from 15b-54, this
governs; it otherwise stands.

- **One boundary for the party's refusal text (amends 15b-54's visibility bullet).**
  - **Where it applies.** A refused Turn's summary is converted once, where the orchestrator writes
    `pipeline_error_summary` (`pipeline/rpg/disclosure.py`). That covers the main Turn, the
    GameMaster-question resume and the resume's preparation. The refusal kind is kept.
  - **What becomes generic.** A summary becomes "this action can't be resolved here yet; choose
    another action" if it names any of these:
    - another creature's trait, state, remaining Reaction or use;
    - a creature template key;
    - a uuid other than the acting sheet or a token the party sees;
    - a hidden token's id.

    This now applies to a seen reactor's protected refusal too. A seen creature's remaining
    Reaction is the same secret as an unseen one's.
  - **What stays readable.** The character's own features. A seen token reads as its party label.
  - **The precise refusal.** It stays the error's cause and is logged. Seams, certificates and
    the AC1 comparison read it unchanged.
  - **The resume API.** It already returns only an `ActionResolutionError`'s predefined code
    (`api/rpg_actions.py`:200).
- **Moves and falls share one text.** "This move can't be resolved here yet; choose another route"
  (`spatial_turn.MOVE_REFUSED`) is used for:
  - an unseen reactor's move refusal;
  - a fall refused before its die;
  - a fall refused after its die.

  So a summary cannot mark a hidden pit. A charge the map contradicts, or an unreadable route,
  keeps the attacker's feet and squares on the cause only.
- **A creature's readied door spends its Reaction in preflight (applies 15b-50).** A
  creature's `close_door` that answers its own readied door is counted against that creature's
  Reaction when the Turn is checked, before any die, as delivery already spent it. A resume past
  the delivery checkpoint does not spend it again.

**Version note (#231 M1 owner play and legality; no decision change).** The adapter moves to
`15b-d20-33` for sheet-legality and Hit Point maximum guards, each of which refuses before any die. The manifest stays `15b-manifest-24`, and the release stays C27. No 15b decision is amended.
The versions named in 15b-55 are that amendment's record. See `issue-15d-srd-playability.md`, "M1
readiness (owner play and legality)".

**Version note (#231 M2 martial party; proposed, pending merge; no decision change).** Codex
approved this note as technically consistent with the verified recording. It is not an
Owner-approved version change. The certified release moves to the locally recorded and selected C30
(schema 42, projection `47a65e5a-ddde-50d2-9429-46f00ee1d200`). C30 is C29 (schema 41,
`a79a4d5d-4490-53f1-8bd1-ae890ea198fa`, the release this note first named) carried across the
schema-only lift `5d-lift-schema-41-to-42`: no fact or acceptance changes, and no component schema id,
template digest, operation, fall, award, grapple, flight or S1 pin moved, so it is the same bump with
no further version change. A store bound to C29 is refused on its projection. Nothing is published
or activated. The single M2 bump moves both versions:
`15b-manifest-25` and `15b-d20-34`. The manifest moves because M2 adds 21 executable operations, the
grapple rule set, and the vision, hiding and Tremorsense rows on `contest`, `creature_attack`,
`difficulty_check` and `weapon_attack`. The adapter moves for M2's runtime: classed companions and
the martial features they execute. C29 itself moved no governing set: it types only creature Senses,
which are certified per read. The same `-25` / `-34` cover the hero's flight certificate, with no
further bump. A hero's map move is no manifest operation, and `creature_move`'s pin names no flight
record. So a pinned `flight` set outside the manifest, like the grapple and fall sets, governs it:
`capability.certify_flight`, pinned on C29 (`5c9e7804…`) and unmoved on C30. It covers 24 components: the walking
procedure (`movement.CITATIONS`) plus every component of `glossary.flying`, `glossary.fly_speed` and
`glossary.hover`. It is checked when a hero's Fly Speed is priced and before a flier's stays-up or
falls decision. Its fingerprint is recorded on a fall from flight. The checkpoint change, where a
flier knocked down at a move's pause falls on that same checkpoint Turn as one more operation of the
sequence, is engineering under 15b-50; see the implementation note under 15b-50. It moves no version
and amends no decision. The prompt is v58: the Fighter's
half-Speed moves, Remarkable Athlete after a Critical Hit and Tactical Shift after Second Wind. On a
map, the squares or an advance decline are given before any die; the move is asked at that moment. Its
history keeps v57 (v56, plus the engine-added Unarmed Strike ways of a Retaliation offer). This branch
changes the prompt from `main`. No 15b decision is amended by this note. The
amendments M-2 above remain proposed pending Owner merge. See `issue-15d-srd-playability.md`, "M2
(issue #231, milestone 2): martial party".

**Version note (#231 M2 after #268: C31 and the adapter; no decision change).** `15b-manifest-25`
and `15b-d20-34` are on `main` (#268), so this PR's runtime moves the adapter to `15b-d20-35`. The
manifest stays `15b-manifest-25`: no operation's governing set, pin, exclusion or description moves.
The certified release moves to the locally recorded and selected C31 (schema 43, projection
`89a0913e-2c1d-5c0c-a9ad-f3fdb9884120`), Codex-approved under the Owner's standing delegation for
verified SRD data, with the Owner's option A for the counterpart Known Unknown. C31 types
`play.combat/ending_in_occupied_space`'s trigger (`ends_turn_in_occupied_space`) and its exception
(a negated size comparison: Tiny, or larger than the other creature) as `applies_when` and one fact
qualifier. `component_schema_id` hashes neither, so no component id, template digest, operation,
fall, award, grapple, flight or S1 pin moves; `end_turn`'s pin does not name the component. What
identifies the clause is the release pin (the projection hashes both) and the consumer's exact
read of the clause per use, which refuses any other shape, an override or a suppression; its
`rule:play.combat/ending_in_occupied_space` value is therefore evidence only beside the story's
bound projection. A store bound to C30 (`47a65e5a-…`) is refused on its projection. The adapter
moves for: Prone at the end of a creature's own turn in another creature's space (unless Tiny or
larger), which lifts the shared-landing hold; a flier's fall die belongs to its owner, and a resumed
fall that asks is held to a checkpoint (see 15b-50); a GameMaster-run Orc companion's Relentless
Endurance is the GameMaster's choice, and a companion bound as a monster holds none unless
treated as a character. The flight
pinned set is unmoved (`5c9e7804…`). Nothing is published or activated. No 15b decision is
amended.

**Decision (15b-56): a bystander's size, established by the GameMaster when needed (#231 M2 after
#268; Owner decision A, 1 January 2027: "Have the GM privately establish and remember the
bystander's size when needed"; proposed, pending Codex review and merge).** Release stays C31. No
manifest operation, governing set, pin or schema-43 fact moves.

*Problem.* The rule at `playing-the-game.md:1015` leaves a creature Prone at the end of its own turn
in another creature's space, unless it is Tiny or larger than the other creature. It judges only
creatures the Turn read. Three sharers left every end unsettled, refused `MISSING_STATE` on every
attempt:
- a token the narration placed (`story:<token>`, ADR-015 Decision 12: a position with no stat
  block);
- a real instance standing on the map outside the fight's order;
- a stat block printing more than one size ("Medium or Small").

A Paralyzed flier that fell onto one could never end its turn, so its end-of-turn save never came.

- **The GameMaster decides only the size.** Before any die, code finds each `end_turn` whose
  Prone still turns on a size nothing typed or remembered settles:
  - the maps checked are those the end may be judged on (before the Turn's moves, with all or each
    of them landed, and, for an end a resume resolves, each place a mover may stop);
  - an end whose rule can't be read, or whose subject is already Prone or immune, needs no size;
  - a map where another creature already settles the Prone needs none.

  What may be asked:
  - a story token's size, any of the six;
  - the size of a creature, the end's own included, whose stat block prints several, within those
    sizes.

  The GameMaster is asked once, privately (`determine_sizes`, a forced tool on the context it just
  read), for those tokens alone. The Sojourner is never asked. Code applies the rule: the verdict,
  the Prone effect and the record. A story token with a stated size counts as a living creature.
- **Code owns the rest.** A size is never proposed: `bystander_sizes` and `bystanders` on a proposal
  are discarded. The map and the token's ref are stamped on each answer. An answer that is absent,
  malformed, for a token not listed, given twice, or outside the listed sizes is the pass's typed
  failure; it never becomes a default and never names a token.
- **Remembered where it belongs.** The Turn that resolves the end commits each new size to the
  story's coordination as a `size` event (migration 0064). The remembered size holds for that token
  on that map for as long as the token keeps the ref it was stated for. Bound to an instance since,
  the instance's own size governs. It lives outside the encounter, so it outlasts one, and replay
  rebuilds it (CLAUDE.md invariant 11). A remembered size is reused and never asked again; a
  different one refuses. A refused Turn commits nothing, so the next one asks again. A Turn that
  pauses carries the answer on its persisted `end_turn`, so the resume, which has no GameMaster
  pass, judges on it without a second question. The preflight refuses first any resumed end a
  size would still decide.
- **A real instance is read, not guessed.** Each `end_turn` on a map names the story's creature and
  character instances standing on it (`bystanders`, code-owned, set before anything is read and kept
  with the Turn). They are read like the fight's roster, so their own size and life decide, and
  their revisions are rechecked at commit. A token whose ref names no instance of the story stays
  unknown and refuses, fail closed.
- **Private.** The size and its basis are backend and GameMaster only. No party surface, Writer
  view, log line or error names the token, its size or the basis. The record's shared-space
  provenance names no creature (unchanged). A refusal where a hidden creature shares the space
  keeps 15b-55's generic words.
- **Not changed.** No instance is created, no token is bound and no initiative place is given: ADR-015
  Decision 12 stands, and the story token stays a position. Turning it into a game creature remains
  `join_encounter`'s `TokenBinding`. The clause read (C31, exact), the landing hold and 15b-55 are
  unchanged. Prompt v60: `docs/prompts/rpg_adjudication.md`, "When a creature's size is asked of
  you". The adapter version is not bumped by this note: the `15b-d20-35` move of the C31 version
  note above is unmerged and covers this branch's runtime. Whether this deserves its own bump is
  for review.

**Parity.** Given the same inputs and dice seeds, play with the map view open and closed produces
identical revisions, ledger events and outcomes. Opening the view reads the player view only.

**Acceptance this Group serves (#211).** 13, the goblin and mill door in both directions; 14,
ordinary and committed moves (the Pounce that takes a hit and asks "keep going?", the Pounce stopped
by a readied door-close, a Trampling Charge that a readied attack hits and that completes its route,
the swerved Gore); 15, a route the Sojourner chooses when refinement leaves the outcome open.

**Rationale.**

- Every new piece reuses an existing shape: the decision snapshot (15b-35), the ledger (15b-34),
  `SubjectReference` and `TurnBoundEnd` (15c), the mapper revision's `sequence_id` (M1). Nothing new
  is invented where a shape already exists.
- Validating the trigger in code keeps the Reaction economy a trust-relevant rail (CLAUDE.md invariant
  10) rather than a model judgment, while the record's own prose-bound applicability stays the
  GameMaster's where the source leaves it to context.
- A continuation that is reassessed, not replayed, is the only way a readied door-close or a dropped
  mover can change the rest of a move.
- The mapper stays a helper: it answers geometry and stores what a delivered Turn staged. Sojourn
  adjudicates every rule (Owner, 2026-11-27: "The mapper is a helper only, it does not adjudicate").

---

## Inherited ADR-015 Decisions (not reopened)

Per the governing spec, Issue 15b does not reopen:

- the dedicated RPG adjudication pass (ADR-015 Fork A / Decision 2);
- code-owned trust-relevant mechanics (ADR-015 Decision 3);
- code-applied sheet effects outside Extractor proposals (ADR-015 Fork B);
- the existing delivery transaction and rollback discipline (ADR-015 Decision 1);
- stored-snapshot authority over later live-state drift;
- Writer visibility filtering (ADR-015 Decision 5);
- the core pipeline and disposition taxonomy (ADR-015 Decision 10, generalized per Group 13 above, not
  replaced);
- deferred cancellation and rewind semantics (Group 14 above).

---

## Roll Instruction Contract (shapes)

Architectural sketches; equivalent repository-native shapes are acceptable if they preserve these fields
and invariants.

```python
class RollPurpose(str, Enum):
    ATTACK = "attack"
    SAVING_THROW = "saving_throw"
    ABILITY_CHECK = "ability_check"
    SKILL_CHECK = "skill_check"
    DAMAGE = "damage"
    HEALING = "healing"
    DURATION = "duration"
    CONTESTED = "contested"


class DiceSelectionRule(str, Enum):
    SUM_ALL = "sum_all"
    KEEP_HIGHEST = "keep_highest"
    KEEP_LOWEST = "keep_lowest"


class RollContribution(str, Enum):
    ADD = "add"
    SUBTRACT = "subtract"


class RollTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    term_id: UUID
    count: int
    sides: int
    selection_rule: DiceSelectionRule
    keep_count: int | None = None
    contribution: RollContribution = RollContribution.ADD
    label: str | None = None
```

Required validation: bounded positive `count`/`sides`; `keep_count` only for keep operations;
`1 <= keep_count <= count`; adapter approval for supported dice/operations; no arbitrary formula
execution.

```python
class RollInstructionSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    instruction_id: UUID
    instruction_revision: int
    purpose: RollPurpose
    terms: tuple[RollTerm, ...]
    modifier_components: tuple[RollModifierComponent, ...]
    display_expression: str
    display_label: str
    dc: int | None = None
    source_rule_refs: tuple[str, ...]
    adjustment_options: tuple["RollAdjustmentOption", ...]
    sequence_id: UUID
    step_id: UUID
```

`dc` (Round 5) is the code-verified difficulty/target value for checks that compare `total` against one —
attack vs. AC, save vs. DC, skill check vs. DC — verified at the Proposal-to-Instruction Boundary the same
way purpose, modifier, and target are; it is `None` for rolls with no compare-outcome, such as damage or
duration. `dc` is backend-only and never appears in `PlayerRollInstructionView`, the same non-leak rule
`ability_id` follows on `PlayerAdjustmentOptionView` (Group 5). This closes a completeness gap in the final
`rpg_roll_audit` projection (Group 15, 15b-34) — see **Final Audit Projection** below — not a new roll
mechanic; it is required propagation of 15b-34, not a Group 2 reopening.

`RollModifierComponent` carries `modifier_id`, `label`, `value`, `visibility` (`PLAYER_VISIBLE`/`HIDDEN`),
`source_kind`, `source_reference`. Player-visible projections (`PlayerRollTermView`,
`PlayerModifierView`, `PlayerAdjustmentOptionView`, `SequenceProgressView`,
`PlayerRollInstructionView`) omit every backend-only field, per Group 5 above — `ability_id` in
particular never appears in `PlayerAdjustmentOptionView`.

---

## Mechanical Decision Contract

Per 15b-35. Architectural sketch; an equivalent repository-native shape is acceptable if it preserves
these fields and invariants — the same disclaimer that governs the Roll Instruction Contract above.

```python
class MechanicalDecisionOptionSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    option_id: str
    player_visible_label: str
    source_rule_ref: str | None = None
    provisional_effects_json: str


class MechanicalDecisionSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    decision_id: UUID
    decision_revision: int
    prompt: str
    options: tuple[MechanicalDecisionOptionSnapshot, ...]
    source_rule_refs: tuple[str, ...]
    sequence_id: UUID
    step_id: UUID
```

Required validation: at least one option; every `option_id` unique within a snapshot; adapter approval for
supported decision kinds — no arbitrary option execution, mirroring `RollTerm`'s "no arbitrary formula
execution" constraint.

`option_id`, `player_visible_label`, and `prompt` are the only fields that ever reach a player-facing view.
`source_rule_ref` and `provisional_effects_json` are backend-only, per Group 5 — parity with `ability_id`
never appearing in `PlayerAdjustmentOptionView`.

`PendingMechanicalDecisionView` (player-visible) gains `decision_revision: int`, mirroring
`PlayerRollInstructionView.instruction_revision`:

```python
class PendingMechanicalDecisionView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    decision_request_id: UUID
    sequence_id: UUID
    decision_revision: int
    interaction_phase: Literal[RpgInteractionPhase.PENDING_MECHANICAL_DECISION]
    prompt: str
    options: tuple[MechanicalDecisionOption, ...]
```

Submission mirrors the roll submission shapes' stale-revision guard:

```python
class MechanicalDecisionSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    decision_request_id: UUID
    expected_decision_revision: int
    option_id: str
```

`ResolvedSequenceStep` gains two fields alongside its existing roll-shaped ones, so a `MECHANICAL_DECISION`
step carries the same stored authority a roll step does:

```python
decision_snapshot: MechanicalDecisionSnapshot | None
accepted_option_id: str | None
```

For `MECHANICAL_DECISION` steps, `decision_snapshot`/`accepted_option_id` are populated and the
roll-shaped fields (`instruction_snapshot`, `submitted_term_results`, `derived_term_results`, etc.) are
`None`/empty; for roll-kind steps the reverse holds. Validating a decision submission (option membership,
`decision_revision` staleness) and reconstructing its later audit/event row (15b-34) both read only from
the stored `MechanicalDecisionSnapshot` — never from live adapter or Character Sheet state.

---

## Action-Resolution Sequence

```python
class ActionResolutionStatus(str, Enum):
    ACTIVE = "active"
    READY_FOR_NARRATION = "ready_for_narration"
    COMPLETED = "completed"


class SequenceInteractionKind(str, Enum):
    ROLL = "roll"
    DECISION = "decision"
    NONE = "none"
```

`ActionResolutionSequence` persists `sequence_id`, `story_id`, `session_id`, `node_id`, `character_id`,
`originating_turn_id`, `status`, `current_interaction_kind`, current pending roll/decision request IDs,
`resolved_steps`, `projected_state_json`, `provisional_effects_json`, timestamps. Repository-native
normalization is permitted, but identity, status, and uniqueness constraints must not be hidden inside one
opaque JSON blob.

`session_id` (Round 5) is required so RPG session identity survives on the durable sequence itself: without
it, deriving final audit rows after a blocked/failed narration and resume would have to re-read mutable
`RpgSessionState` rather than reconstruct from durable mechanical records, and `AI_ROLL`/`HIDDEN_ROLL`
events have no `PendingRollRequest` row to recover it from. `ReadyActionResolutionBundle` gains the same
field for the same reason — see Issue #127's **Ready Bundle** section.

```sql
CREATE UNIQUE INDEX uq_unresolved_action_resolution_per_story
ON action_resolution_sequences(story_id)
WHERE status IN ('active', 'ready_for_narration');
```

This follows the existing partial-unique-index pattern used by active pending rolls
(`persistence/orm/rpg.py:65-72`).

`resolved_steps` is the sequence's own provisional working view of accepted steps — it supports gating,
projection, and resume without a second read. It is not the durable audit record: append-only mechanical
provenance for every accepted step lives in the action-resolution event ledger below (15b-34), independent
of whatever normalized or JSON-backed shape `resolved_steps` itself takes.

---

## Action-Resolution Event Ledger

Per 15b-34. Architectural sketch; an equivalent repository-native shape is acceptable if it preserves
append-only enforcement, atomic commit with sequence advancement, and the fields below.

The event is a common envelope carrying only genuinely common fields — event/sequence/step identity, event
order, kind, provenance, provisional effects, and timestamp — plus a kind-discriminated `payload`. This is
required propagation of 15b-34 and 15b-35, not a new decision: rolls, adjustments, and mechanical decisions
are different authority shapes (a bounded dice result, a revised instruction, a chosen decision option) and
a single roll-shaped record cannot carry decision identity without either fabricating a roll `instruction_id`
for a decision or losing `decision_id`/`decision_revision` entirely.

```python
class RollEventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    kind: Literal[
        ResolvedStepKind.PLAYER_ROLL, ResolvedStepKind.AI_ROLL, ResolvedStepKind.HIDDEN_ROLL
    ]
    instruction_snapshot: RollInstructionSnapshot
    submission_source: RollSubmissionSource | None
    pending_roll_request_id: UUID | None
    raw_input_json: str | None
    aggregate_input_json: str | None
    derived_selections_json: str
    subtotal: int | None
    total: int
    outcome: Literal[
        "success", "failure", "critical_success", "critical_failure", "undetermined"
    ]
    gm_cheating_at_roll: bool


class AdjustmentEventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    kind: Literal[ResolvedStepKind.ADJUSTMENT] = ResolvedStepKind.ADJUSTMENT
    resulting_instruction_snapshot: RollInstructionSnapshot
    accepted_adjustment_option_id: str


class MechanicalDecisionEventPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    kind: Literal[ResolvedStepKind.MECHANICAL_DECISION] = ResolvedStepKind.MECHANICAL_DECISION
    decision_snapshot: MechanicalDecisionSnapshot
    accepted_decision_option_id: str


class ActionResolutionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    event_id: UUID
    sequence_id: UUID
    step_id: UUID
    story_id: UUID
    session_id: UUID
    character_id: UUID
    event_order: int
    kind: ResolvedStepKind
    mechanical_provenance: str
    provisional_effects_json: str
    created_at: datetime
    payload: RollEventPayload | AdjustmentEventPayload | MechanicalDecisionEventPayload
```

`story_id`, `session_id`, and `character_id` (Round 5) are stable identity carried directly on every event,
regardless of kind — genuinely common fields, not roll-specific ones, since every event belongs to exactly
one story/session/character. This is what lets a `RollEventPayload`-carrying event supply
`rpg_roll_audit.story_id`/`session_id`/`character_id` on its own: final audit construction never needs to
join `ActionResolutionSequence` or `RpgSessionState` for these values (see **Final Audit Projection**
below).

Required cross-field invariants: `kind` and `payload.kind` agree — `PLAYER_ROLL`/`AI_ROLL`/`HIDDEN_ROLL`
require `RollEventPayload`; `ADJUSTMENT` requires `AdjustmentEventPayload`; `MECHANICAL_DECISION` requires
`MechanicalDecisionEventPayload`; no other kind/payload combination is constructible. A
`MechanicalDecisionEventPayload` carries no `instruction_id`, `instruction_revision`, or other roll-instruction
field — a decision event never fabricates a roll identity. A `RollEventPayload` carries no `decision_snapshot`
or `accepted_decision_option_id` — a roll event never carries decision fields. `accepted_adjustment_option_id`
and `accepted_decision_option_id` are `str`, matching `option_id`'s type on `RollAdjustmentOption` and
`MechanicalDecisionOptionSnapshot`; neither is ever `UUID`. `MechanicalDecisionEventPayload.decision_snapshot`
carries the complete immutable `MechanicalDecisionSnapshot`, including `decision_id` and `decision_revision`,
so a `MECHANICAL_DECISION` event never depends on `ActionResolutionSequence.resolved_steps` or other mutable
sequence state to reconstruct its accepted authority.

`RollEventPayload.pending_roll_request_id` (Round 5) is required (non-null) for `kind == PLAYER_ROLL` — the
Sojourner always submits against a real `PendingRollRequest` row — and null for `AI_ROLL`/`HIDDEN_ROLL`,
which have no player-facing pending-roll row to link. It is never reconstructed later from
`PendingRollRequest`; the event is the sole source once written, so it survives the pending row's own
mutation-in-place lifecycle. `RollEventPayload.gm_cheating_at_roll` (Round 5) is a snapshot of the session's
`gm_cheating` config taken at roll-acceptance time — the same "immutable once set" snapshot the shipped
`ResolvedAdjudicationRecord.gm_cheating_at_roll` already takes, moved onto the durable event so final audit
construction never re-reads live `RpgSessionState`.

Only `RollEventPayload`-carrying events (`PLAYER_ROLL`, `AI_ROLL`, `HIDDEN_ROLL`) ever produce a final
`rpg_roll_audit` row. `ADJUSTMENT` and `MECHANICAL_DECISION` events remain append-only mechanical
provenance and are never forced into `rpg_roll_audit`'s roll-shaped columns.

`RollEventPayload.total` and `RollEventPayload.outcome` are non-null for every accepted `PLAYER_ROLL`,
`AI_ROLL`, or `HIDDEN_ROLL` event (Round 6, correcting a P1: Codex, PR #128, "Require non-null roll totals
in audit projection") — matching the shipped `ResolvedAdjudicationRecord.total: int` and its non-null
bounded `outcome` (`models/rpg.py:137-149`), which the Final Audit Projection below writes directly into
the existing non-null `rpg_roll_audit.total`/`outcome` columns. `outcome` uses the same repository-native
bounded set `ResolvedAdjudicationRecord` and `WriterAdjudicationView` already use —
`"success"`/`"failure"`/`"critical_success"`/`"critical_failure"`/`"undetermined"` — not a new vocabulary.
Only `RollInstructionSnapshot.dc` remains nullable: when a roll has no compare-outcome target (damage,
healing, duration), `dc` is `None` and the event's `outcome` is the already-shipped `"undetermined"` value,
never a null outcome or an invented sixth value. Hidden-roll events retain complete internal `total`, `dc`
(via `instruction_snapshot`), and `outcome` authority — identical in shape to a player or AI roll event;
`ResolvedAdjudicationRecord`'s docstring already establishes that redaction happens only in the
Writer-facing view, not the internal record (`models/rpg.py:14-15, 160-161`), and this ADR does not reopen
that boundary. `WriterAdjudicationView.total`/`dc`/`outcome` stay `None` for `HIDDEN` visibility exactly as
shipped — this is existing, unchanged Group 5 (15b-16, 15b-17) behavior, restated here only to make explicit
that it is unaffected by the event payload becoming non-null.

### Audit Contract

Three layers now exist, and none of them stand in for another:

- **`ActionResolutionSequence` state** (`resolved_steps`, `projected_state_json`,
  `provisional_effects_json`) is provisional operational state. It advances as the sequence advances and
  carries no independent audit weight.
- **The action-resolution event ledger** is immutable pre-delivery mechanical provenance. Once written, an
  event is never updated or deleted; it durably records that a specific mechanical outcome was accepted,
  but it is not sheet, canon, or delivered-result authority on its own.
- **`rpg_roll_audit`** remains the sole final delivered-result audit, semantically unchanged from ADR-015:
  non-null `turn_id`, written only inside the final delivery transaction. At successful narration, final
  `rpg_roll_audit` rows are derived from the corresponding `RollEventPayload`-carrying event-ledger rows —
  this promotes already-durable provenance into the delivered-result record, it does not duplicate
  authority. `ADJUSTMENT` and `MECHANICAL_DECISION` events are never derived into `rpg_roll_audit`; they
  remain append-only mechanical provenance only.

### Final Audit Projection

Per 15b-34 (Round 5, required propagation — not a new decision): the immutable-event-to-final-audit
contract is field-complete. Every `rpg_roll_audit` column other than the two DB/transaction-supplied
identities below is sourced from a single `RollEventPayload`-carrying event's envelope, payload, or
embedded `RollInstructionSnapshot` — never from `ActionResolutionSequence`, `RpgSessionState`,
`PendingRollRequest`, adapter, or Character Sheet state.

| `rpg_roll_audit` column | Source |
|---|---|
| `global_sequence` | DB-generated (SQLite rowid); not sourced from the event. |
| `turn_id` | The final delivery transaction's provisional `turn_id` (ADR-015 Decision 1); not sourced from the event. |
| `story_id` | `event.story_id` (envelope). |
| `session_id` | `event.session_id` (envelope). |
| `character_id` | `event.character_id` (envelope). |
| `check_label` | `payload.instruction_snapshot.display_label`. |
| `visibility` | Derived from `event.kind`: `PLAYER_ROLL` → `RollVisibility.PLAYER`; `AI_ROLL` → `RollVisibility.SHOWN`; `HIDDEN_ROLL` → `RollVisibility.HIDDEN` — the same three-way distinction `ResolvedStepKind`'s roll values already encode, so no separate field is needed. |
| `expression` | `payload.instruction_snapshot.display_expression` (display text only, per 15b-3 — never audit authority in its own right). |
| `raw_rolls_json` | The flat per-die values reconstructed from `payload.derived_selections_json` when `raw_input_json` is complete; `"[]"` (never fabricated) for aggregate-only physical reports — see below. |
| `modifiers_json` | Serialized `payload.instruction_snapshot.modifier_components`. |
| `total` | `payload.total` (non-null — Round 6). |
| `dc` | `payload.instruction_snapshot.dc` (new field; `None` when the check has no compare-outcome target — the only nullable field in this row group). |
| `outcome` | `payload.outcome` (non-null — Round 6; `"undetermined"` when `dc` is `None`). |
| `source` | Derived from `event.kind`: `PLAYER_ROLL` → `"player"`; `AI_ROLL` → `"ai"`; `HIDDEN_ROLL` → `"hidden"`. |
| `gm_cheating_at_roll` | `payload.gm_cheating_at_roll` (new field). |
| `sheet_effects_json` | `event.provisional_effects_json` (envelope). |
| `created_at` | `event.created_at` (envelope) — the roll's own acceptance timestamp, not the final-delivery commit timestamp. |
| `sequence_id` | `event.sequence_id` (envelope). |
| `step_id` | `event.step_id` (envelope). |
| `pending_roll_request_id` | `payload.pending_roll_request_id` (new field; non-null for `PLAYER_ROLL`, null for `AI_ROLL`/`HIDDEN_ROLL`). |
| `instruction_id` | `payload.instruction_snapshot.instruction_id`. |
| `instruction_revision` | `payload.instruction_snapshot.instruction_revision`. |
| `instruction_schema_version` | `payload.instruction_snapshot.schema_version`. |
| `instruction_snapshot_json` | Serialized `payload.instruction_snapshot` in full. |
| `submission_source` | `payload.submission_source`. |
| `raw_values_complete` | `true` when `payload.raw_input_json` carries complete per-term raw values (inline UI, physical raw report, or `BACKEND_DICE_SERVICE` — the backend dice service always knows every die); `false` for aggregate-only physical reports. |
| `contest_resolution_json` | Serialized `payload.contest_resolution` (Group 17; Phase 2 reconciliation). Non-null only on the contest-completing roll's row; nullable source, nullable destination. |

**Aggregate-only physical-report projection:** when `RollEventPayload.raw_input_json` is null and
`aggregate_input_json` carries the reported aggregate (15b-15), the payload records no per-die values —
`derived_selections_json` reflects that no raw selection was derived (an empty/no-op structure, never
invented die values), `total` is the reported aggregate as validated by code (still non-null — an
aggregate-only report supplies a total by definition), and `outcome` is derived from `total` vs `dc` exactly
as for a raw submission, or `"undetermined"` when `dc` is `None`; `outcome` is never null here either. At
final-audit projection, `raw_rolls_json` becomes `"[]"` — an honest "no raw dice recorded" value, not a
fabricated one — and `raw_values_complete = false` is the authoritative flag a consumer must check before
treating `raw_rolls_json` as complete per-die provenance.

**Sibling check (Round 6):** every other column in the table above was compared, destination nullability
against source nullability. `total` and `outcome` were the only `NOT NULL` `rpg_roll_audit` columns fed by a
then-nullable source; no other column has that direction of mismatch. `dc` is the sole intentionally
nullable destination, fed by the equally nullable `RollInstructionSnapshot.dc` — consistent by design, not a
contradiction. Every other `NOT NULL` destination (`story_id`, `session_id`, `character_id`, `check_label`,
`visibility`, `expression`, `raw_rolls_json`, `modifiers_json`, `source`, `gm_cheating_at_roll`,
`sheet_effects_json`, `created_at`) is already fed by a non-null envelope/payload/snapshot field or a
derivation that always produces a value. The nine nullable `rpg_roll_audit` columns added for legacy-row
compatibility are fed by sources of equal or narrower nullability, which is always safe. This check found no
further contradiction and does not broaden the contract beyond the `total`/`outcome` correction above.
`total`, `outcome`, `modifiers_json`, and every other projected column remain fully authoritative regardless
of `raw_values_complete`; only per-die granularity is missing, consistent with 15b-15's "never fabricates
raw dice for an aggregate-only report."

### Transaction Lifecycle

Two transaction boundaries apply, and Phase 2 must not conflate them:

1. **Intermediate transaction** (new, per 15b-34): committing an accepted roll, adjustment, or mechanical
   decision writes one action-resolution event and advances the sequence (status,
   `current_interaction_kind`, pending request IDs, `resolved_steps`) atomically. Invalid, stale, rejected,
   or duplicate submissions commit neither. This transaction has no provider call, no settlement, and adds
   no `PipelineDisposition` value (Group 10, 15b-27/15b-28) — extended by this decision, not contradicted.
2. **Final delivery transaction** (ADR-015 Decision 1, unchanged): on successful `orchestrate_rpg_resume`,
   the outer 12c transaction derives `rpg_roll_audit` rows from the event ledger's `RollEventPayload`-carrying
   rows only, applies sheet effects,
   marks the sequence `completed`, and commits all of it together with the delivered Turn. On block
   (Output Safety, Contradiction, provider refusal, pipeline error), the existing 12c rollback removes the
   Turn, the derived `rpg_roll_audit` rows, and the sheet mutations — exactly as ADR-015 Decision 1 already
   specifies. It does **not** remove the previously committed `ready_for_narration` sequence or its event
   ledger; those were committed by the intermediate transaction, not the final one, and survive.
3. **Delivery checkpoint** (Group 18, accepted, 15b-50): for a sequence that carries a move
   continuation or a Reaction, each delivered Turn that reaches a pause applies and projects the events
   accepted since the previous checkpoint, with the same rollback as item 2. Its final delivery then
   applies only the events after the last checkpoint. Other sequences are unchanged.

### Narration Readiness and Recovery

- **Success:** `orchestrate_rpg_resume` derives final audit rows from the immutable events, applies
  effects, completes the sequence, and commits with the delivered Turn (final delivery transaction above).
- **Blocked, refused, or failed narration:** the final Turn, `rpg_roll_audit` rows, sheet effects, and
  sequence completion roll back per ADR-015 Decision 1. The previously committed `ready_for_narration`
  sequence and its event ledger are preserved untouched. A later resume attempt against that sequence
  reuses exactly the recorded mechanics — it does not authorize rerolling, re-deciding, or regenerating a
  different outcome (continuation of 15b-33). An identical-facts retry of the same resume attempt is
  idempotent against the same event ledger, not a second independent roll.

This is audit completeness and transaction correctness, not anti-cheat or fairness enforcement (Group 5,
15b-17 still governs that boundary).

---

## Revised PendingRollRequest

> **Recorded Owner Decision 15b-36 governs this section's migration shape.** The eight legacy columns are
> dropped under the empty-table cutover, with the fail-before-destruction guard; see the note under Group
> 12. Where the text below preserves them as nullable, it is superseded.

The shipped row's actual primary-key/column names differ from an earlier draft of this section, which a
Codex review of this document (round 1) caught: the persisted row's identity column is `request_id`, not
`pending_roll_request_id`; there is no `consumed_at` column (only `consumed_turn_id`); `source_proposal_ref`
and `schema_version` are shipped columns this table previously omitted; and `session_id` carries no
foreign key today. The corrections below apply to both this ADR and the governing Issue #127 spec, which
carried the same error in its own "Revised Row" sketch and column table — this was a specification defect,
not solely an ADR transcription error.

### Column Disposition

`pending_roll_requests` remains one physical SQLite table with one fixed column set for every row — SQLite
has no mechanism for a table to carry different columns per row, and no wording below may be read as
implying otherwise (Round 5, correcting a specification defect: Codex, PR #128, "Specify a table-level
v1/v2 migration shape"). "Retire after backfill" in the table means retired from `schema_version = 2`
reads, writes, and authority — it does not mean the column is physically dropped. Every retired column
stays present and nullable so historical `schema_version = 1` rows keep their populated, authoritative
legacy data undisturbed; physical column removal is a future cleanup only after v1 compatibility ends, and
is out of scope for Issue 15b. See the physical migration shape below the versioning rule for how the
existing `NOT NULL` legacy text columns become nullable without data loss.

| Shipped field (`models/rpg.py:184-221`) | Disposition |
|---|---|
| `request_id` | Retain as the persisted row's identity (primary key). Public submission DTOs and the new `rpg_roll_audit` linkage column may still name this `pending_roll_request_id` — that name remains legitimate at the DTO/audit layer; this table is not a mandate to rename it there. |
| `story_id` | Retain. |
| `session_id` | Retain **as shipped** — this column carries no foreign key today, and this ADR does not add one. |
| `character_id` | Retain with existing FK behavior. |
| `originating_turn_id` | Retain. |
| `visibility` | Retain; player-visible reads continue to depend on it. |
| `status` | Retain and preserve all four enum values (`pending`, `consumed`, `cancelled`, `expired`) — `cancelled`/`expired` stay dormant per Group 3. |
| `created_at` | Retain. |
| `consumed_turn_id` | Retain, nullable, for historical consumed rows. New deterministic consumption (15b-25) creates no narrative Turn, so new rows normally leave this null — it is not backfilled with a synthetic value. |
| `source_proposal_ref` | Retain as internal provenance. This is the smallest safe disposition absent a specified lossless migration destination for this field. |
| `schema_version` | Retain the column; **bump the value for the materially revised row contract** rather than silently calling both the legacy and new row shapes version 1 — see the versioning rule below. |
| `adapter_context_hash` | Retain as an internal drift diagnostic; non-authoritative, non-public. |
| `roll_expression` | Retire after backfill; derive display text from the structured snapshot. |
| `expected_value_shape` | Retire after backfill; derive from structured terms. |
| `visible_modifier_total` | Retire after backfill; derive from visible modifier components. |
| `visible_modifier_breakdown_json` | Retire after backfill; derive from structured modifier components. |
| `check_label` | Retire after backfill; replace with `purpose` and `display_label`. |
| `player_facing_instruction` | Retire after backfill; replace with the public instruction projection. |
| `visible_modifier_note` | Retire after backfill; replace with player-visible modifier labels. |
| `hidden_modifier_present` | Retire after backfill; internal code derives hidden-modifier existence from `ModifierVisibility.HIDDEN`, never exposed publicly. |

New fields required on new rows: `sequence_id`, `step_id`, `instruction_id`, `instruction_revision`,
`instruction_schema_version`, `instruction_snapshot_json`. Legacy consumed rows may retain nullable
sequence/instruction linkage, provenance (`source_proposal_ref`), and row-version information exactly as
shipped.

**`schema_version` versioning rule (Round 5 — corrects a specification defect, not a new decision):**
`schema_version` identifies which *field family is authoritative* for a row, not which columns physically
exist on it — every row has the same physical column set. The eight legacy display/derivation columns
(`roll_expression`, `expected_value_shape`, `visible_modifier_total`, `visible_modifier_breakdown_json`,
`check_label`, `player_facing_instruction`, `visible_modifier_note`, `hidden_modifier_present`) and the six
structured v2 columns (`sequence_id`, `step_id`, `instruction_id`, `instruction_revision`,
`instruction_schema_version`, `instruction_snapshot_json`) are both physically present, nullable, on every
row; each family is populated only for the rows that need it:

- `schema_version = 1` (legacy row shape): the eight legacy columns are populated and authoritative; the
  six structured columns are null.
- `schema_version = 2` (revised row shape): the six structured columns are populated and authoritative; the
  eight legacy columns may be null — they are not backfilled with synthetic legacy values — and are never
  read as authoritative for that row regardless of whatever value, if any, physically remains in them.

A row's `schema_version` reflects which family is authoritative, not merely its creation order: rows
created by `ActionResolutionService.start_sequence` are `schema_version = 2` with legacy columns left null;
legacy pending rows the migration backfills into a real `ActionResolutionSequence` (Migration item 6) become
`schema_version = 2` once backfilled — their original legacy column values may remain physically present
from the original insert, but code must not read them as authoritative once `schema_version = 2`; legacy
*consumed* rows that are not backfilled with real structured data (Migration item 7) remain
`schema_version = 1`, with their legacy columns populated and authoritative and their structured columns
null. No row is ever silently relabeled version 1 after gaining a structured instruction, and no row is
labeled version 2 without one.

**Physical migration shape (Round 5):** five shipped legacy columns are currently `NOT NULL`
(`check_label`, `player_facing_instruction`, `expected_value_shape`, `roll_expression`,
`persistence/orm/rpg.py:96-109`; and `hidden_modifier_present`, `persistence/orm/rpg.py:116-118` — it
carries `server_default="0"`, but must still widen to nullable rather than silently default to `False`,
which would read as an authoritative "no hidden modifier" claim on a `schema_version = 2` row that actually
has one) and must become nullable so `schema_version = 2` rows can leave them null rather than fabricating
legacy content. SQLite cannot alter a column's `NOT NULL` constraint in place, so Phase 2's migration uses
the standard SQLite rebuild-copy shape for this table: wrap the rebuild in `PRAGMA foreign_keys=OFF` /
`PRAGMA foreign_keys=ON`; create a new table with the full target column set (the five legacy columns above
widened to nullable, plus the six new nullable structured columns) and the same outgoing foreign keys —
`character_id` (`RESTRICT`), `originating_turn_id` (`CASCADE`), `consumed_turn_id` (`SET NULL`),
`story_id` (`CASCADE`) — reproduced verbatim, not merely implied; copy every existing row across unchanged;
drop the old table; rename the new table into place; recreate the `uq_pending_roll_requests_story_active`
partial unique index verbatim; and run `PRAGMA foreign_key_check` before commit. No row is dropped or
truncated by this step; it only widens nullability and adds columns. The deterministic-expression backfill
(Migration items 3, 6, 7) runs after the rebuild, against the now-nullable structured columns. Physical
removal of the five legacy columns is out of scope for Issue 15b — see the Column Disposition note above.

If Phase 2 source inspection identifies a compatibility consumer of a retired field that cannot be
migrated cleanly, that is a stop-and-flag event against 15b-25, not a reason to retain a second authority.

---

## Errors (typed, additive)

```text
PENDING_ROLL_NOT_FOUND
PENDING_ROLL_NOT_PLAYER_VISIBLE
PENDING_ROLL_ALREADY_CONSUMED
PENDING_ROLL_REVISION_MISMATCH
PENDING_ROLL_TERM_MISMATCH
PENDING_ROLL_INVALID_VALUE
PENDING_ROLL_INVALID_AGGREGATE
ACTION_SEQUENCE_NOT_FOUND
ACTION_SEQUENCE_ALREADY_COMPLETED
ACTION_SEQUENCE_STATE_CONFLICT
ACTION_ADJUSTMENT_NOT_ALLOWED
ACTION_ADJUSTMENT_INELIGIBLE
MECHANICAL_DECISION_INVALID
MECHANICAL_DECISION_REVISION_MISMATCH
SEQUENCE_NOT_READY_FOR_NARRATION
```

Exact names follow repository conventions; validation precedes atomic consumption in every case.

---

## Consequences

- `RollPurpose`, `DiceSelectionRule`, `RollContribution`, `RollTerm`, `ModifierVisibility`,
  `RollModifierComponent`, `RollInstructionSnapshot`, `RpgInteractionPhase`, `PlayerRollTermView`,
  `PlayerModifierView`, `PlayerAdjustmentOptionView`, `SequenceProgressView`,
  `PlayerRollInstructionView`, `MechanicalDecisionOption`, `PendingMechanicalDecisionView`,
  `ActionResolutionAdvanceResult`, `RollAdjustmentTiming`, `RollAdjustmentOption`,
  `ActionResolutionStatus`, `SequenceInteractionKind`, `ActionResolutionSequence`,
  `DerivedRollTermResult`, `ResolvedStepKind`, `RollSubmissionSource`, `ResolvedSequenceStep`,
  `ReadyActionResolutionBundle`, `PlayerRollTermResult`, `RawPlayerRollSubmission`,
  `PhysicalAggregateRollSubmission`, `ActionResolutionEvent`, `RollEventPayload`, `AdjustmentEventPayload`,
  `MechanicalDecisionEventPayload`, `MechanicalDecisionOptionSnapshot`, `MechanicalDecisionSnapshot`,
  `MechanicalDecisionSubmission` are added (Phase 2).
- `PendingMechanicalDecisionView` gains `decision_revision`; `ResolvedSequenceStep` gains
  `decision_snapshot` and `accepted_option_id` (Phase 2; 15b-35).
- `ActionResolutionSequence` and `ReadyActionResolutionBundle` gain `session_id`; `RollInstructionSnapshot`
  gains `dc`; `ActionResolutionEvent`'s common envelope gains `story_id`/`session_id`/`character_id`;
  `RollEventPayload` gains `pending_roll_request_id` and `gm_cheating_at_roll` (Phase 2; Round 5, required
  propagation of 15b-34 — see **Final Audit Projection** above). `RollEventPayload.total` and `.outcome`
  become non-null, `outcome` typed to the shipped bounded set (Phase 2; Round 6, required propagation of
  15b-34, correcting a P1 insert-failure risk against the existing non-null `rpg_roll_audit` columns).
- *(Superseded by recorded Owner Decision 15b-36, which is the empty-table cutover with the
  fail-before-destruction guard; see the Group 12 note. The bullet below is kept as history.)*
- `PendingRollRequest` is revised per the Column Disposition table above (Phase 2, migration). The five
  currently-`NOT NULL` legacy columns (`check_label`, `player_facing_instruction`, `expected_value_shape`,
  `roll_expression`, `hidden_modifier_present`) widen to nullable via a SQLite rebuild-copy migration,
  alongside the six new nullable structured columns — one physical table, two nullable field families, no dropped
  columns or rows (Phase 2, migration; Round 5, required propagation of 15b-30).
- `action_resolution_sequences` table added with the partial unique index above (Phase 2, migration).
- `action_resolution_events` table added as an append-only ledger (DB-layer UPDATE/DELETE triggers, same
  pattern as `rpg_roll_audit`), keyed by `sequence_id`/`step_id`/event order, committed atomically with
  sequence advancement, requiring no backfill (Phase 2, migration; 15b-34).
- `rpg_roll_audit` gains nullable columns: `sequence_id`, `step_id`, `pending_roll_request_id`,
  `instruction_id`, `instruction_revision`, `instruction_schema_version`, `instruction_snapshot_json`,
  `submission_source`, `raw_values_complete` (Phase 2, migration). Every column's source is now named in
  **Final Audit Projection** above (Round 5). Existing append-only UPDATE/DELETE triggers must be preserved
  or recreated verbatim if SQLite forces table reconstruction.
- `ActionResolutionService` added (`start_sequence`, `apply_adjustment`, `consume_roll`,
  `submit_decision`, `get_ready_bundle`) — never returns `OrchestrationResult`, never invokes the
  pipeline (Phase 2).
- `OrchestratorService.orchestrate_rpg_resume(...)` added (Phase 2).
- `orchestrate_turn`'s pending-roll intercept, `player_reported_total`, `consume_player_roll(...)`, and
  `chosen_die_range` are removed, along with their tests (Phase 2, per 15b-25).
- Product API routes for pending-interaction read, roll submission, adjustment, mechanical decision, and
  resume are added under CRD Issue 19 conventions; OpenAPI/TypeScript contracts regenerate (Phase 3).
- `known_unknowns.md`'s "Pending-roll rewind/cancel policy" entry is updated to note 15b's explicit
  non-resolution (this PR).

---

## Seams

| CRD Issue | Relationship |
|---|---|
| 2 / 2a | Character Sheet remains authoritative persistent mechanical state. |
| 3 | Reuse repository, migration, transaction, and partial-unique-index patterns. |
| 5a / 5b | Rules Package remains mechanical canon; ingestion is unchanged. Group 17 (proposed) adds the creature-skill candidate C9 (schema 22) and the authored contest supplement S1 through the existing acceptance and override mechanisms. |
| 8 | Context Builder remains stable-prefix owner; intermediate operations build no model context. Resume uses a code-owned continuation frame and the ready bundle. |
| 9 | Writer receives ordered existing `WriterAdjudicationView` records at the narration boundary. |
| 10 / 11 | Extractor and Contradiction run only for final narrative output. |
| 12c | Orchestrator remains sole pipeline owner; core ordering, Safety, dispositions, and delivery transaction remain authoritative. |
| 13 | Only provider-backed Turns participate in entitlement settlement. |
| 14a / 14b | Provider routing and Safety capability policy are reused unchanged. |
| 15 | ADR-015 authority boundaries remain; this ADR supersedes the narrow player-roll representation and consume path only — see the supersession table above. |
| 18 | Intermediate mechanical interactions are not retrieval-memory content. |
| 19 | Owns app construction, route conventions, current-node resolution, story lock, access-path helper, settlement wiring, error envelope, and generated contracts. |
| 19b | Downstream consumer of the completed public API contract; its implementation remains outside this issue. |
| #211 (mapper) | Group 18 (accepted 2026-11-28): the mapper answers geometric queries and stores the revision a delivered Turn staged, including the `sequence_id` of a paused action; Sojourn adjudicates every trigger, Reaction and continuation. |

---

## Known Unknowns Touched

- **Pending-roll rewind/cancel policy** (open, surfaced during CRD Issue 15): explicitly preserved as
  deferred by 15b-33; not resolved here. See the accompanying `known_unknowns.md` edit.
- **Exact FastAPI route shapes** (open, CRD Issue 19): Phase 3 adds concrete RPG roll-lifecycle routes
  under existing Issue 19 conventions; this ADR does not resolve the broader route-shape unknown, only
  commits Phase 3 to following whatever conventions Issue 19 already established.

- **Contests (representation "untouched" group) and contest action cost** (Group 17, proposed): the
  accepted corpus still types no contest; the generic procedure comes from the authored supplement S1,
  not from the representation union. The initiating effort's action is accounted under SRD 5.2.1 and
  the 15c economy. One product policy is surfaced, not decided: never accepting a GameMaster-declared
  costless contest in an active turn.

- **Encounter-state ownership** (Group 18; resolved 2026-11-28): the Owner accepted 15b-48, which makes
  15c's extended `TurnCoordination` the owner. Recorded as resolved in `known_unknowns.md`.
- **Pending-roll rewind/cancel policy** (Group 18; not touched): the Owner replaced the held action
  with a route choice (15b-47), an ordinary pending interaction, so Group 18 withdraws nothing and the
  policy stays deferred as written.

No other listed Known Unknown is touched or resolved by this document.
