# #231 M2 (CRD Issue 15d, martial party): review index

**Status: open.** M2 stays open until three things happen: it is integrated (one milestone PR, CI, Codex review), live flight on Duet's merged geometry has passed the Owner's and the joint flight tests, and the Owner has playtested it. Nothing here is accepted. Every test result named below is a focused local diagnostic, not acceptance or full-gate evidence. The work is on branch `crd-15d/m2-martial-party`. Use `git log` and `git status` to see what is committed.

## Binding

* **Selected and certified release: C30**, schema 42, projection `47a65e5a-ddde-50d2-9429-46f00ee1d200`. It is recorded, selected and certified locally only (31 Dec, Pacific; not committed, published or activated): [recording-c30/](recording-c30/), [native-c30/](native-c30/). The recording README is a snapshot from before certification moved.
  * C30 is C29 under the schema-only lift `5d-lift-schema-41-to-42`: 113 manifest rows now render their enumeration. No fact or acceptance changes. No component schema id, template digest, operation, fall, award, grapple, flight or S1 pin moved, so it stays within the single M2 bump. Only the projection changed, and a store bound to C29 is refused on its projection.
  * C29 (schema 41, `a79a4d5d-…`) is recorded in commit `7d40fa2d` ([recording-c29/](recording-c29/), [native-c29/](native-c29/)). It added only typed creature Senses to C28 ([recording-c28/](recording-c28/), [native-c28/](native-c28/), [c28-source/](c28-source/)); the C28 projection is refused as superseded.
* **Rogue 3.** Rogue 3 (Thief) is now verified in the recorded rules, Jumper included ([native-c28/README.md](native-c28/README.md)).
* **Versions.** `15b-manifest-25` / `15b-d20-34` are proposed, pending merge, in a version note in [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md). Codex reviewed that note for technical consistency with the verified recording. It is not an Owner-approved version change, and it changes no decision.
* **Prompt.** `rpg_adjudication` is v58: the Fighter's half-Speed moves (Remarkable Athlete, Tactical Shift). The v57 entry (a Retaliation offer's engine-added Unarmed Strike ways and `retaliation.target_save`) stays in its history. This branch changes the prompt from `main`, so it is part of the M2 change.

## Current implementation (what the code does; not a support claim beyond its tests)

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

  All map geometry belongs to Claude Duet (#211). The interface is [flight/duet-interface.md](flight/duet-interface.md) (§7 has the current status and holds); the Large Form footprint is proposed in [flight/large-form-interface.md](flight/large-form-interface.md).
* **Sight for one attack (PR #268 Codex P2).** Uncanny Dodge, Dodge, Redirect Attack and the hit-defense shortcut all read the attack's own resolved sight (`vision.attack_sight`). A `sees_attacker` statement that contradicts it is refused before any die, without saying which way; where vision is untyped, each keeps its earlier reading (`tests/pipeline/rpg/test_m2_attack_sight_readers.py`).
* **Invisible Stalker.** With C29's senses, an attack on it by an attacker who can't see it rolls with computed Disadvantage (no longer the M1 refusal); its own attack has Advantage where the target can't see it, but its Wind Swipe still refuses. Its creature-XP hold (`unapplied_defense`, from the historical C16 screening) stands until the held templates are reviewed, so a kill of it still pays nothing.
* **Long Rest (AC3).** A delivered Long Rest restores Hit Points and also ends temporary Hit Points, ends a maximum's reduction, regains spent Hit Point Dice and ends a reduced ability score, keeping raises. The result survives a fresh read of the store, and a replayed finish is refused. Untyped, a reduced score refuses by name and writes nothing. These are focused tests on C29; the node list is in `.claude-pr/m2-owner/rest-ac3.md`. Spell slots (M3) and Exhaustion from dehydration or malnutrition (M4) are not built here.
* **Adjudication output budget.** The main adjudication ask allows 4096 output tokens, room for a companion bind's complete sheet. The four short clarification asks keep 512. An answer the provider cuts off at its limit is refused before anything it names is applied. The details are in the playability doc's M2 section.

## Owner route harness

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
* **Regression test.** `tests/ingestion/mechanical/test_m2_owner_play.py` pins these checks. It skips unless C30 is selected; the outcome pinned on C29 carries over, since no fact moved.
* **Levels 3–5.** Levels 3–5 are covered by product tests, not by this route.
* **M2 stays open** until the milestone PR's head passes the full gates, CI and Codex review, flight passes the Owner's and the joint tests, and the Owner has playtested it.

## Known gaps (confirmed)

* **Map work beyond flight.** Flight is live (above). There is no teleport, drag, hazard or map sight yet; they wait on their Duet handoffs.
* **Flight holds (open).** Each refuses the Turn and keeps nothing.
  * **Ending a turn in another creature's space** (SRD `playing-the-game.md`:1015: Prone unless Tiny or larger) is an M2 dependency. C29 has only a bare `play.combat/ending_in_occupied_space` fact, with no typed trigger. A fall from lost flight that would owe that Prone is held: the faller isn't Prone, dead or Tiny, and isn't provably larger than the creature there. The player reads only the generic movement refusal (15b-55), since the creature may be unseen; the precise reason is logged.
  * **A fall that would ask its own question at a pause or a resumed delivery** is refused: the Sojourner's own die in player-rolls mode, a reroll offer, Slow Fall or Relentless Rage.
  * **A loss whose cause predates the Turn** (Draconic Flight running out between Turns) falls on the next Turn. That Turn is refused if it also changes Hit Points.
  * **Draconic Flight on a corpse** is left to its own end, since nothing typed ends a timed trait on death; it gives no flight.
* **Hiding the player's own roll (open).** The prompt says only that the acting character's own *melee* attacks are never hidden. Neither the prompt nor code stops the GameMaster hiding the player's own ranged attack or Second Wind, and a hidden roll withholds Remarkable Athlete or Tactical Shift. The intent is that these are shown, so the GameMaster can't arbitrarily hide an eligible choice. This is not yet in the contract.
* **Goblin Boss (deferred M4).** A Goblin Boss's Redirect Attack (a Reaction answering an attack roll) is refused before any die. It is an M4 creature-Reaction gap, deferred to milestone 4.
* **The Net.** Escaping a Net is typed and tested: a check against the Net's typed DC frees the creature (`pipeline/rpg/thrown.py`, `net_escape`; `tests/pipeline/orchestrator/test_m2_gear_turns.py`). Destroying a Net, and throwing at objects, are still refused by name: no attack on an object is executed (the gear notes; `docs/prompts/rpg_adjudication.md`).
* **Survival.** The survival gear's hazards (malnutrition, dehydration, extreme cold) are deferred to M4 (prep `inventory/m2-scope-findings.md`, S-survival-gear). This includes the Exhaustion they cause.
* **Casting and other holds.** Casting (M3) and the other named holds stay refused by name; the dated snapshot in [proposals/README.md](proposals/README.md) lists them.
* **Companions in the app.** The app has no player surface that lists companions; only the transcript shows them.

## Remaining dependencies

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
3. **Version note.** The ADR-015b M2 version note is proposed, pending merge. It names C30 under the same `-25` / `-34`, and the hero's flight certificate with no further bump.
4. **Inventory.** `docs/architecture/issue-15d-srd-inventory/` is regenerated locally and still under review (not committed). Its header now names C30 (oracle `b3f831e1…`, schema 42), by the inventory lane. [inventory/README.md](inventory/README.md), its evidence record, still describes the C29 regeneration. 342 unique test nodes (162 new lane witnesses and the 180 already linked to the changed rows) passed on the working tree; that is focused evidence, not acceptance.
5. **Legacy diagnostics.** Some lane tests and fixtures still assume earlier releases. These diagnostics are unresolved; each lane migrates its own.
6. **Not yet run:**
   * the full gates;
   * CI;
   * Codex review of the integrated head.
7. **Owner playtest** on the integrated head.

## Boundary of the M2 PR

One substantial milestone PR carries:

* the live party (one hero, classed companions, XP policy B) and the C28/C29 rules above, on the selected C30;
* live flight on #267's merged geometry, with evidence bounded to phase 5 (falls at every delivery, and the shared-landing hold).

It does not carry, and these stay with later work:

* Duet's API for a Large Form footprint ([flight/large-form-interface.md](flight/large-form-interface.md)), map teleport and the remaining geometry;
* the typed end-of-turn sharing trigger (ending a turn in another creature's space), which needs it in subsequent native data. Until then the shared landing is held (Known gaps).

M2 acceptance stays open (see Status).

## Historical (kept as written)

* [preparation/](preparation/) is the reviewed preparation (`3317ccd6`) and describes the base. It is not current.
* [proposals/](proposals/) and [recovery-c28/](recovery-c28/) are snapshots from their date. [proposals/README.md](proposals/README.md) still lists work as "not started" that later landed.
