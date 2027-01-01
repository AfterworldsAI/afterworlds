# #231 M2 (CRD Issue 15d, martial party): review index

**Status: open.** Nothing here is accepted. M2 stays open until all of these happen:

* the current batch is integrated and its PR head passes the full gates, CI and Codex review;
* live flight on Duet's merged geometry has passed the Owner's and the joint flight tests;
* the Owner has playtested it.

Every test result named below is a focused local diagnostic, not acceptance or full-gate evidence.

The first M2 batch (C30, the martial party, flight on #267's geometry) merged to `main` as #268 (`5d59a8f5`). The current batch is the combined M2 PR after #268, on branch `crd-15d/m2-party-continuity`. It is not merged. Use the PR and `git log` to see what it contains.

## Current batch: C31 (the combined PR after #268; selected, no live activation)

### Release

* **Selected and certified: C31.** It is not published to, or activated in, any live store.
  * Schema 43, projection `89a0913e-2c1d-5c0c-a9ad-f3fdb9884120`, oracle file `srd-5-2-1-corpus-8781d4e0-a3b-c31.json` (sha `5c662d23…`).
  * Codex recorded it on 2027-01-01T07:48:41Z, approving it under the Owner's delegation for verified SRD data. The receipt is [recording-c31/codex-approval-2026-12-31.md](recording-c31/codex-approval-2026-12-31.md). That is not personal Owner approval, publication, activation, gameplay acceptance or merge.
  * C30 (`b3f831e1…`) is superseded in `oracle.py` and excluded from the package. `capability.CERTIFIED_RELEASE` names C31, so a story bound to C30 is refused on its projection.
* **What C31 changes.** C31 is C30 plus one typed clause: `play.combat/ending_in_occupied_space` (`playing-the-game.md`:1015) gains the trigger `ends_turn_in_occupied_space` and its "unless Tiny or larger" exception.
  * Schema 43 adds that trigger and lets it establish the "other creature" for its own component. This is Owner decision A (31 Dec), recorded in ADR-005d Decision 4 and narrowing the Known Unknown "Counterpart establishment outside transport". Other establishing structures stay unresolved.
  * Against C30, 1 rule, 163 records and 5 review units changed. Of 3956 components, only this one moved.
  * No component schema id, template digest, operation, fall, award, grapple, flight or S1 pin moved.
* **Controls.** Each native negative control fires exactly its own finding, untruncated ([native-c31/controls/](native-c31/controls/)).
* **Versions.** The manifest and adapter versions, and the reason each moved, are recorded in the [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md) version note and `capability.py`. They are not repeated here. The note is not an Owner-approved version change.
* **Prompt.** `docs/prompts/rpg_adjudication.md` states the GameMaster's role (below). Its own header records its version.

### What this batch adds (code; not a support claim beyond its tests)

* **Ending a turn in another creature's space** (`pipeline/rpg/shared_space.py`).
  * **Timing.** A creature ending its **own** turn in a space with another living creature has the Prone condition unless it is Tiny or larger than that creature. It is applied at its own `end_turn`, on the map as that turn leaves it, not on landing or entry and not on another creature's turn. A creature that moved clear owes nothing.
  * **Sizes.** Each creature is judged on its true size (`grapple.sizes_of`), never its token footprint.
  * **Sizes the GameMaster establishes** (Owner decision A, 1 Jan 2027: "Have the GM privately establish and remember the bystander's size when needed"; ADR-015b 15b-56).
    * **When it asks.** The verdict can turn on a size nothing typed settles: a token the story placed with no creature instance, or a stat block that prints more than one size (the sharer's or the subject's own). The engine then asks the GameMaster once, before any die, in a private clarification (`determine_sizes`). It lists only those tokens and only the sizes that could decide.
    * **What the answer must be.** Each answer goes on the `end_turn` it decides; the map and token ref are code-owned. An answer that is missing, malformed, for a token not asked, given twice, or outside the listed sizes is the pass's typed failure, naming no token.
    * **Remembered.** The Turn's commit records the size in the story's coordination as a `size` event (migration 0064). It applies to that token on that map while the token keeps its ref, and it survives the end of an encounter. A remembered size is reused and never asked again, and it cannot change.
    * **Pauses and refusals.** A paused sequence resumes on the answer it carries. A refused Turn commits nothing, so the next Turn asks again.
    * **Privacy.** The Sojourner is never asked. Records, views, the Writer, logs and error texts name no token, size or basis. The engine applies the Prone.
  * **Sharers.** The engine reads these sharers as Turn subjects (`_load_sharers`) and rechecks them at commit:
    * the encounter's order;
    * every creature or character instance of the story standing on the Turn's map (`_name_bystanders`; the list is code-owned and kept with the proposals, so a resume reads the same ones).

    A story token counts as a living creature. An unreadable instance fails closed before any die. A token whose ref names no instance of the story stays unknown and refuses (`MISSING_STATE`) where it would decide.
  * **Before any die.** An end that could only refuse later is refused before any die (`shared_space.preflight`). That includes a resume that would owe the Prone while later operations resolve without it (`LATER`).
  * **Hidden sharers.** A hidden sharer is never named: the refusal reads as the generic movement refusal (15b-55).
  * **Certification.** Every judged end records its status under `ending_in_occupied_space`. The clause is read exactly per use, because `component_schema_id` does not hash `applies_when` or qualifiers.
  * **Under C30** a shared end refuses by name.
* **Flight.** The full status is [flight/duet-interface.md](flight/duet-interface.md) §7.
  * **The fall's die is the mover's.** In a player-rolled story a shown hero fall is the Sojourner's die, and their reroll of it is theirs too. The foe's dice, hidden or backend dice, and walking falls are unchanged.
  * **No "keep going?" after a grounding hit,** on the announce Turn or on resume (`MoveContinuation.aloft`).
  * **Held fall.** At a resumed move's final delivery, a fall that asks a question (the die, a reroll, Slow Fall, Relentless Rage) is held (`hold_fall`). That Turn becomes a checkpoint that narrates the hit and the question. A failed narration keeps nothing new and draws no die. The retry asks the same question, and the answer applies the fall once. Codex reviewed this intermediate hold against ADR-015b 15b-34; it is not an Owner decision.
  * **Shared landing.** On C31 a landing in another creature's space is left to the faller's own turn end. The one order still held is listed under Limitations.
* **GameMaster choices (OD-M2-1, A-41).** Every choice of a classed companion is the GameMaster's, asked in the same adjudication when its rule offers it, never of the Sojourner.
  * **Relentless Endurance (G1).** An Orc companion's Relentless Endurance is now the GameMaster's to take or decline, shown or hidden. It is reached through a creature's attack, a save effect and a Deflect Attacks redirect.
    * A companion bound `monster` dies outright at 0 Hit Points, so it holds none. One bound `monster` but treated as a character keeps it.
    * Where the GameMaster can't be asked (an interrupted move), or the sheet is unregistered, the earlier refusal stands, before any die.
    * The use returns on a Long Rest.
  * **Rest answers.** A companion's rest answers (Hit Point Dice, optional changes) are the GameMaster's, and a refusal now says "the GameMaster decides", not "ask the player".
  * **Tests.** `tests/pipeline/orchestrator/test_m2_companion_relentless_endurance_turn.py`, 17 cases.
* **Owner route to level 5** ([m2-owner-play/](m2-owner-play/README.md)). A terminal-only `extended` mode plays the same party from level 1 to 5 (`play.py --to-level-5`; the test is opt-in with `M2_EXTENDED_ROUTE=1`, about 35 minutes), with two server restarts. It covers:
  * the player's Champion, level-4 feat and player-rolled level-5 Hit Point die;
  * the GameMaster's `companion_advance` (Thief, Berserker and Primal Knowledge);
  * Extra Attack, Uncanny Dodge (the GameMaster's) and Improved Critical.
  * E6 now strikes Oska with the Ogre again, exercising G1: a Critical Hit leaves him at 1 Hit Point and the use is spent, then restored on the next Long Rest.
  * Oska's level-1 class skills now follow the build (Perception and Survival), because the generic cohort repeated the background's Athletics.

### Milestone snapshot (focused local evidence; not acceptance)

The GameMaster-established sizes above are now implemented: ADR-015b 15b-56, with prompt v60 stating the clarification. The snapshot in the next list predates that change and is kept as recorded. The current evidence after it follows.

**Current evidence, after the bystander-size change:**

* **Owner route, browser.** On a disposable copy of the C31 store, upgraded to migration 0064, the quick route in the built app gave 126 checks passed, 0 failed and 0 blocked.
* **Bystander sizes.** After the "when needed" fix, Codex independently checked the G8 and H8 cases:
  * G8: no size is asked where Medium Wren already decides the Prone;
  * H8: the size is asked where the bystander alone decides.
* **Inventory.** The row `play.combat/ending_in_occupied_space` now links 139 tests. The row remains open.

**Earlier snapshot (before the bystander-size change):**

* **Release.** The C31 recording was verified after selection, and the native gate verification passed.
* **Certification.** Adapter `15b-d20-35` with manifest `15b-manifest-25` was certified against C31. This is a certification record, not acceptance.
* **Store.** A C31 play store was built for the Owner route. The route only ever plays disposable copies of it.
* **Owner route, terminal.** `tests/ingestion/mechanical/test_m2_owner_play.py` passed 10 of 10 on the C31 store. This covered the quick route and the extended route to level 5 (`M2_EXTENDED_ROUTE=1`), both server restarts, G1 at E6, and Oska's corrected skills.
* **Owner route, browser.** The quick route in the built app gave 126 checks passed, 0 failed and 0 blocked on C31. The extended route is terminal only.
* **Shared space.** The shared-space regression set passed 1753 tests.
* **Not claimed.** No overall pass is claimed. Still required:
  * the full gates, pip-audit, the inventory development check, CI, and Codex review on the combined PR's final head;
  * the Owner's flight test and the joint live flight tests with Duet;
  * the Owner's playtest (see Status).

### Limitations (supported behaviour: each refuses by name and keeps nothing)

1. **A fall that asks, at a pause that already asks** (an announce Turn, or a resumed later pause) is refused: one pause carries one question.
2. **A fall whose cause predates the Turn, which asks a question, on a Turn whose records change the flier's Hit Points,** is refused before any die.
   * In a player-rolled story every such fall asks (the die is the Sojourner's).
   * A Turn that changes no Hit Points lands the flier and asks.
3. **Shared landing: the one order still held** (`_shared_landing_held`). When the release types the rule (C31), a flight-loss fall is held only when all of these are true:
   * The Turn's records already contain an `end_turn` whose subject is the Sojourner's own character.
   * The fall lands after those records. A fall resolved first, before the records, is never held for this.
   * That end was therefore judged before the landing. The Turn is refused with the generic movement refusal (15b-55), and the precise reason is logged.
   * Even then it is held only where the landing would owe the Prone:
     * a living creature shares the landing space;
     * the faller isn't dead and isn't Prone after the Turn's records;
     * the faller isn't Tiny;
     * the faller isn't provably larger than each creature there by its token.

   Under a release that doesn't type the rule (C30), every such landing is held.
4. **Shared space on resume.** A resumed Turn end that would owe the Prone while later operations in the same delivery resolve without it is refused before any die, on the Turn that starts the move.
5. **Shared space, sizes and several moves.**
   * A size the GameMaster can't establish is never defaulted, and the Turn refuses where it would decide. Examples are a sharer whose token ref names no instance of the story, or an instance that can't be read.
   * Where several of a Turn's moves could bring creatures into one space, the engine judges each single move landed and all of them landed, not every combination. An end that some combination leaves unsettled refuses, fail closed.
6. **No mount binding.** Nothing binds a rider to its mount: the ridden-steed fact names only the steed, and a ridden mount's turn is refused. So no Mounted Combat exception exists, and a rider sharing its mount's space is judged like any other creature at its own turn end. A trait that lets a creature share or stop in another's space (Swarm, Air Form) is not a Prone immunity; the general rule applies.
7. **G2, the Bugbear Warrior's Light Hammer** (deferred to M4). It is a creature special and is not executable; its attack is refused before any die.

## Historical: the C30 batch (#268, merged; kept as written except where marked)

### Binding (C30)

* **Release then selected: C30** (superseded by C31 above), schema 42, projection `47a65e5a-ddde-50d2-9429-46f00ee1d200`: [recording-c30/](recording-c30/), [native-c30/](native-c30/).
  * C30 is C29 under the schema-only lift `5d-lift-schema-41-to-42`: 113 manifest rows now render their enumeration. No fact or acceptance changes. No component schema id, template digest, operation, fall, award, grapple, flight or S1 pin moved, so it stays within the single M2 bump. Only the projection changed, and a store bound to C29 is refused on its projection.
  * C29 (schema 41, `a79a4d5d-…`) is recorded in commit `7d40fa2d` ([recording-c29/](recording-c29/), [native-c29/](native-c29/)). It added only typed creature Senses to C28 ([recording-c28/](recording-c28/), [native-c28/](native-c28/), [c28-source/](c28-source/)); the C28 projection is refused as superseded.
* **Rogue 3.** Rogue 3 (Thief) is now verified in the recorded rules, Jumper included ([native-c28/README.md](native-c28/README.md)).
* **Versions.** `15b-manifest-25` / `15b-d20-34` were proposed in a version note in [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md). They are on `main` since #268, and the combined PR supersedes them (above). Codex reviewed that note for technical consistency with the verified recording. It is not an Owner-approved version change, and it changes no decision.
* **Prompt.** `rpg_adjudication` was v58 in this batch: the Fighter's half-Speed moves (Remarkable Athlete, Tactical Shift). It has since moved on (above).

### Implementation in the C30 batch (still what the code does, unless the C31 batch above changes it; not a support claim beyond its tests)

* **One hero per Sojourner (OD-M2-1).** The GameMaster runs classed companions, each with its own persistent sheet: `companion_bind`, `companion_release`, `companion_resume`, `companion_advance` (`services/companions.py`). A companion levels through the same `rpg_sheet.advance` legality as the hero, and the GameMaster answers its choices.
* **XP policy B.** An encounter's XP is pooled and split equally among the helpers, companions included. The player sees only the hero's share (`encounter_rewards.py`).
* **Grappled by several sources (decision A, [grapple/decision.md](grapple/decision.md)).** Each grapple is checked on its own, and the Disadvantage applies once.
* **Lay on Hands (Owner ruling).** The player picks from a fixed list of legal amounts. Curing Poisoned is a separate 5-point choice that restores no Hit Points (`recovery.lay_on_hands`).
* **Armor on checks (R-ARMOR).** Worn armor is read from typed facts.
  * Untrained armor gives Disadvantage on Strength and Dexterity checks, Initiative included.
  * Armor with the Stealth flag affects Stealth only.
  * A Shield changes no check, and an unrelated ability never reads armor.
* **The Fighter's half-Speed moves (AC3; prompt v58).** After a Critical Hit (Remarkable Athlete, Champion 3) or Second Wind (Tactical Shift, Fighter 5), the holder is asked Move or Stay; a companion's choice is the GameMaster's. The move is up to half the Speed and provokes no Opportunity Attacks (`pipeline/rpg/athlete.py`). Limits:
  * **On a map,** the squares are named before the die, and an eligible operation that names neither a route nor an advance decline is refused before any die.
  * **The route takes no proposal** of the five-roll bound. But an operation with squares must be the Turn's last, so with Extra Attack, a later attack goes in the next Turn, or the earlier attacks decline the move.
  * **Not offered** on a hidden roll (the move would reveal the hit, as Withdraw's `withdraw.py:207`), on a Reaction's attack, or on a Grapple or Shove. Each record names why.
  * **Off the map,** the distance is half the walking Speed. No turn movement is spent, as with Withdraw.
* **Flight.** Duet's #267 geometry is merged into this branch (`dd672a30`, reconciled in `13538755`). The RPG consumer (`pipeline/rpg/flight.py`, the `FlightGeometry` protocol) is bound in production through `SpatialTurnService.flight_geometry`, so a Sojourner with a Fly Speed flies through the Turn on the map. A hero's flight is certified by `capability.certify_flight` (the pinned `flight` set; [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md) version note). Evidence is bounded to the hero lane's phase 5 (31 Dec): focused live-store tests in `tests/pipeline/orchestrator/test_flight_live_turn.py`. ADR-015b 15b-50 alone decides when a flier's fall lands: on the Turn that narrates the hit that grounds it, at every delivery.
  * **Ordinary Turn.** A hit or a save brings the flier down after its damage.
  * **A move's pause.** The fall lands on that paused Turn, as one more operation of the sequence.
  * **A resumed move's later pause, or its final delivery.** The fall lands there too, including a later grounding hit after a hit the Sojourner kept going past.
  * **Dice.** The fall's die is drawn once. On a resumed delivery it is put on the sequence's ledger before narration, so a failed narration keeps nothing else and the retry reuses the die. The fall is applied and audited once, and the rest of the flight lapses.
  * **Ending the flight.** A save that ends it (a Ghast's Claw → Paralyzed) makes the flier fall. A flier killed outright falls as a corpse, with no die and no Prone, and flies no more.

  * *Superseded in part by the C31 batch:* the fall's die is now the mover's (the Sojourner's in a player-rolled story), and a resumed fall that asks is held to a checkpoint.

  All map geometry belongs to Claude Duet (#211). The interface is [flight/duet-interface.md](flight/duet-interface.md) (§7 has the current status and holds); the Large Form footprint is proposed in [flight/large-form-interface.md](flight/large-form-interface.md).
* **Sight for one attack (PR #268 Codex P2).** Uncanny Dodge, Dodge, Redirect Attack and the hit-defense shortcut all read the attack's own resolved sight (`vision.attack_sight`). A `sees_attacker` statement that contradicts it is refused before any die, without saying which way; where vision is untyped, each keeps its earlier reading (`tests/pipeline/rpg/test_m2_attack_sight_readers.py`).
* **Invisible Stalker.** With C29's senses, an attack on it by an attacker who can't see it rolls with computed Disadvantage (no longer the M1 refusal); its own attack has Advantage where the target can't see it, but its Wind Swipe still refuses. Its creature-XP hold (`unapplied_defense`, from the historical C16 screening) stands until the held templates are reviewed, so a kill of it still pays nothing.
* **Long Rest (AC3).** A delivered Long Rest restores Hit Points and also ends temporary Hit Points, ends a maximum's reduction, regains spent Hit Point Dice and ends a reduced ability score, keeping raises. The result survives a fresh read of the store, and a replayed finish is refused. Untyped, a reduced score refuses by name and writes nothing. These are focused tests on C29; the node list is in `.claude-pr/m2-owner/rest-ac3.md`. Spell slots (M3) and Exhaustion from dehydration or malnutrition (M4) are not built here.
* **Adjudication output budget.** The main adjudication ask allows 4096 output tokens, room for a companion bind's complete sheet. The four short clarification asks keep 512. An answer the provider cuts off at its limit is refused before anything it names is applied. The details are in the playability doc's M2 section.

### Owner route harness (C30 evidence)

[m2-owner-play/](m2-owner-play/README.md) plays `preparation/turns/owner-route.md` on one story, "M2 Ford", with the same party from creation through level 2 and a server restart.

* **Current evidence (C30, integrated working tree on a disposable store, 31 Dec, Pacific).** Both local logs are under `.claude-pr/m2-owner/`, not in the repo.
  * **Terminal:** 105 checks passed, none failed, unchecked or blocked (`terminal-integration30.log`).
  * **Browser:** 126 checks passed in the built app, none failed, unchecked or blocked (`browser-integration30.log`). The Playwright spec passed.
  * The only refusal in either run is the expected Goblin Boss refusal (E2-HOLD).
  * They supersede the C29 integrated runs (`terminal-integration.log`, `browser-integration.log`, 31 Dec 14:03–14:09, with the #267 integration, the half-Speed moves, the Goliath work and the phase-4 flight edits present), the merged-#267 runs (`terminal267.log`, `browser267.log`) and the pre-merge runs (`run29f.log`, `browser29d.log`), all with the same counts.
  * Both runs include four events beyond the route's first pass:
    * Oska's Rage and his Hit Point Die at a Short Rest;
    * Second Wind;
    * Wren helping Oska;
    * the Potion of Healing, drunk in combat, where the rules allow it.
  * The browser spec ([m2-owner-play/e2e_server.py](m2-owner-play/e2e_server.py), `frontend/e2e/m2-owner-play.spec.ts`, `frontend/playwright.m2-owner-play.config.ts`) enters the terminal's default dice and choices. The runner confirms each one against the server's record of accepted rolls and choices. A person playing in the browser keeps their own dice, which leaves those checks unchecked.
  * The route itself plays no flight; flight is covered by its own tests and still needs the Owner's and the joint flight tests.
  * Nobody on the route reaches Champion (Fighter 3) or Tactical Shift (Fighter 5). The half-Speed moves never apply there, so these runs are not invalidated by them.
* **Alternate camp roster.** E2 uses six Goblin Warriors, keeping the same 300 XP. The Goblin Boss's refusal is kept as a regression: it is refused before any die and nothing is recorded, and the party is never told the hidden cause.
* **Regression test.** `tests/ingestion/mechanical/test_m2_owner_play.py` pins these checks. *Now re-pinned to C31* (projection `89a0913e-…`; the C31 result is in the snapshot above).
* **Levels 3–5.** *Superseded:* the extended route now plays them (the C31 batch above).
* **M2 stays open** (see Status).

### Known gaps (C30 batch; each reconciled against the current code)

* **Map work beyond flight.** Flight is live (above). There is no teleport, drag, hazard or map sight yet; they wait on their Duet handoffs.
* **Flight holds.** Each refuses the Turn and keeps nothing.
  * **Ending a turn in another creature's space.** *Lifted on C31* (above), except for the unsupported order. C29 and C30 had only a bare `play.combat/ending_in_occupied_space` fact with no typed trigger, so every fall from lost flight that would owe that Prone was held. The player read only the generic movement refusal (15b-55).
  * **A fall that would ask its own question at a pause or a resumed delivery.** *Narrowed by the C31 batch:* at a resumed move's final delivery it is now held to a checkpoint, and the player's die is theirs. Still refused: two questions at one pause (Limitations 1 above).
  * **A loss whose cause predates the Turn** (Draconic Flight running out between Turns) falls on the next Turn. That Turn is refused if it also changes Hit Points; in a player-rolled story that is now every such fall that asks (Limitations 2 above).
  * **Draconic Flight on a corpse** is left to its own end, since nothing typed ends a timed trait on death; it gives no flight.
* **Hiding the player's own roll.** *Closed in the contract (prompt v58).*
  * The code refuses before any die a hidden melee attack by the acting character (`rpg/service.py` `_decisions_offered`) and a hidden hero Second Wind (`athlete.py`).
  * The prompt also says their ordinary ranged attacks are shown, hidden only for an outcome beyond their notice, which then offers no move. No code check enforces that ranged rule; it rests on the GameMaster.
* **Goblin Boss (deferred M4).** A Goblin Boss's Redirect Attack (a Reaction answering an attack roll) is refused before any die. It is an M4 creature-Reaction gap, deferred to milestone 4.
* **The Net.** Escaping a Net is typed and tested: a check against the Net's typed DC frees the creature (`pipeline/rpg/thrown.py`, `net_escape`; `tests/pipeline/orchestrator/test_m2_gear_turns.py`). Destroying a Net, and throwing at objects, are still refused by name: no attack on an object is executed (the gear notes; `docs/prompts/rpg_adjudication.md`).
* **Survival.** The survival gear's hazards (malnutrition, dehydration, extreme cold) are deferred to M4 (prep `inventory/m2-scope-findings.md`, S-survival-gear). This includes the Exhaustion they cause.
* **Casting and other holds.** Casting (M3) and the other named holds stay refused by name; the dated snapshot in [proposals/README.md](proposals/README.md) lists them.
* **Companions in the app.** The app has no player surface that lists companions; only the transcript shows them.
* **G1, Orc Relentless Endurance on a companion** (found by the party route at E6). *Fixed in the C31 batch* (above).
* **G2, the Bugbear Warrior's Light Hammer.** A creature special, deferred to M4 (Limitations 7 above).

### Remaining dependencies (updated for the C31 batch)

1. **Duet (#211).**
   * Flight: #267's geometry is merged and bound ([flight/duet-interface.md](flight/duet-interface.md)).
   * Still needed from Duet's API: a Large Form footprint ([flight/large-form-interface.md](flight/large-form-interface.md)), map teleport, and the remaining geometry (drag, sight, hazard). Those handoffs in [flight/](flight/) are proposed, not agreed.
   * Acceptance needs the Owner's flight test and joint live flight tests with Duet.
2. **Owner amendments, still proposed** ([proposals/companion-amendments.md](proposals/companion-amendments.md)):
   * M-2 (ADR-015b actor);
   * 15b-44;
   * the ADR-015c classed-companions amendment;
   * M-3 (2b companion create);
   * M-4 (the #211 boundary, now narrowed by flight).
3. **Version note.** The ADR-015b version note records the combined PR's versions. It is not Owner-approved.
4. **Inventory.** The SRD inventory's C31 rebind, including the row `play.combat/ending_in_occupied_space`, belongs to the combined PR. *History:* the C30 regeneration named oracle `b3f831e1…`. [inventory/README.md](inventory/README.md) still describes the C29 regeneration.
5. **Required before merge:** the full gates, CI, and Codex review on the combined PR's final head.
6. **Owner playtest** on that head.

### Boundary

* **#268 (merged)** carried the live party (one hero, classed companions, XP policy B), the C28/C29 rules on C30, and live flight on #267's merged geometry.
* **The combined PR after #268** carries:
  * C31's typed clause and its runtime, with the GameMaster-established sizes (above);
  * the flier's own fall die and the held fall;
  * G1;
  * the extended route.
* **The Duet #211 boundary.** All map geometry, storage, queries and UI are Duet's. This PR makes no mapper edits and consumes only existing mapper APIs (`heights.sharing_space`, `Snapshot`, `MapFlight`). The remembered sizes live in the RPG coordination, not on the map.
  * Still Duet's, and not carried: a Large Form footprint ([flight/large-form-interface.md](flight/large-form-interface.md)), map teleport, creature and companion flight, and the remaining geometry (drag, 3D sight, hazard).

M2 acceptance stays open (see Status).

### Older material (kept as written)

* [preparation/](preparation/) is the reviewed preparation (`3317ccd6`) and describes the base. It is not current.
* [proposals/](proposals/) and [recovery-c28/](recovery-c28/) are snapshots from their date. [proposals/README.md](proposals/README.md) still lists work as "not started" that later landed.
