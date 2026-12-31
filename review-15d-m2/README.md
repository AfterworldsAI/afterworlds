# #231 M2 (CRD Issue 15d, martial party): review index

**Status: open.** M2 stays open until three things happen: it is integrated (one milestone PR, CI, Codex review), the Duet dependencies below are delivered, and the Owner has playtested it. Nothing here is accepted. Every test result named below is a focused local diagnostic, not acceptance or full-gate evidence. The work is on branch `crd-15d/m2-martial-party`. Use `git log` and `git status` to see what is committed.

## Binding

* **Selected release: C29**, schema 41, projection `a79a4d5d-4490-53f1-8bd1-ae890ea198fa`.
  * It is recorded locally in commit `7d40fa2d` ([recording-c29/](recording-c29/), [native-c29/](native-c29/)).
  * C29 adds only typed creature Senses to C28 ([recording-c28/](recording-c28/), [native-c28/](native-c28/), [c28-source/](c28-source/)).
  * No operation pin moved. The C28 projection is refused as superseded.
* **Rogue 3.** Rogue 3 (Thief) is now verified in the recorded rules, Jumper included ([native-c28/README.md](native-c28/README.md)).
* **Versions.** `15b-manifest-25` / `15b-d20-34` are proposed, pending merge, in a version note in [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md). Codex reviewed that note for technical consistency with the verified recording. It is not an Owner-approved version change, and it changes no decision.
* **Prompt.** `rpg_adjudication` is v57 (v56, plus a Retaliation offer's engine-added Unarmed Strike ways and `retaliation.target_save`). This branch changes it from `main`, so it is part of the M2 change.

## Current implementation (what the code does; not a support claim beyond its tests)

* **One hero per Sojourner (OD-M2-1).** The GameMaster runs classed companions, each with its own persistent sheet: `companion_bind`, `companion_release`, `companion_resume`, `companion_advance` (`services/companions.py`). A companion levels through the same `rpg_sheet.advance` legality as the hero, and the GameMaster answers its choices.
* **XP policy B.** An encounter's XP is pooled and split equally among the helpers, companions included. The player sees only the hero's share (`encounter_rewards.py`).
* **Grappled by several sources (decision A, [grapple/decision.md](grapple/decision.md)).** Each grapple is checked on its own, and the Disadvantage applies once.
* **Lay on Hands (Owner ruling).** The player picks from a fixed list of legal amounts. Curing Poisoned is a separate 5-point choice that restores no Hit Points (`recovery.lay_on_hands`).
* **Armor on checks (R-ARMOR).** Worn armor is read from typed facts.
  * Untrained armor gives Disadvantage on Strength and Dexterity checks, Initiative included.
  * Armor with the Stealth flag affects Stealth only.
  * A Shield changes no check, and an unrelated ability never reads armor.
* **Flight.** An RPG-side consumer exists (`pipeline/rpg/flight.py`, the `FlightGeometry` protocol), but **nothing binds it in production**, so spoken flight is refused by name. All map geometry belongs to Claude Duet (#211); see [flight/](flight/).

## Owner route harness

[m2-owner-play/](m2-owner-play/README.md) plays `preparation/turns/owner-route.md` on one story, "M2 Ford", with the same party from creation through level 2 and a server restart.

* **Terminal run.** The latest run on C29 (local log `.claude-pr/m2-owner/run29e.log`; not in the repo) passed 102 checks with none failed and none blocked. It includes four events beyond the route's first pass:
  * Oska's Rage and his Hit Point Die at a Short Rest;
  * Second Wind;
  * Wren helping Oska;
  * the Potion of Healing, drunk in combat, where the rules allow it.
* **Alternate camp roster.** E2 uses six Goblin Warriors, keeping the same 300 XP. The Goblin Boss's refusal is kept as a regression.
* **Regression test.** `tests/ingestion/mechanical/test_m2_owner_play.py` pins these checks. It skips unless C29 is selected.
* **Browser proof.** The browser proof is written ([m2-owner-play/e2e_server.py](m2-owner-play/e2e_server.py), `frontend/e2e/m2-owner-play.spec.ts`, `frontend/playwright.m2-owner-play.config.ts`) but **not yet run**. Make no claim that it passes until a run is verified.
* **Levels 3–5.** Levels 3–5 are covered by product tests, not by this route.

## Known gaps (confirmed)

* **Duet geometry.** There is no live flight, teleport, drag, hazard or map sight. Each waits on Duet geometry.
* **Goblin Boss (deferred M4).** A Goblin Boss's Redirect Attack (a Reaction answering an attack roll) is refused before any die. It is an M4 creature-Reaction gap, deferred to milestone 4.
* **The Net.** Destroying a Net, and throwing at objects, are refused by name: no attack on an object is executed (`pipeline/rpg/thrown.py`, the gear notes; `docs/prompts/rpg_adjudication.md`). Freeing a creature from a Net is refused while its escape cost is untyped.
* **Casting and other holds.** Casting (M3) and the other named holds stay refused by name; the dated snapshot in [proposals/README.md](proposals/README.md) lists them.
* **Companions in the app.** The app has no player surface that lists companions; only the transcript shows them.

## Remaining dependencies

1. **Duet (#211).**
   * The flight geometry binding ([flight/duet-interface.md](flight/duet-interface.md) §8).
   * The drag, teleport, sight and hazard handoffs in [flight/](flight/).
   * Each is proposed, not agreed. Acceptance needs live delivered Turns from both sides.
2. **Owner amendments, still proposed** ([proposals/companion-amendments.md](proposals/companion-amendments.md)):
   * M-2 (ADR-015b actor);
   * 15b-44;
   * the ADR-015c classed-companions amendment;
   * M-3 (2b companion create);
   * M-4 (the #211 boundary, now narrowed by flight).
3. **Version note.** The ADR-015b M2 version note is proposed, pending merge.
4. **Inventory.** `docs/architecture/issue-15d-srd-inventory/` is regenerated locally and still under review.
5. **Legacy diagnostics.** Some lane tests and fixtures still assume earlier releases. These diagnostics are unresolved; each lane migrates its own.
6. **Not yet run:**
   * the browser proof;
   * the full gates;
   * CI;
   * Codex review of the integrated head.
7. **Owner playtest** on the integrated head.

## Historical (kept as written)

* [preparation/](preparation/) is the reviewed preparation (`3317ccd6`) and describes the base. It is not current.
* [proposals/](proposals/) and [recovery-c28/](recovery-c28/) are snapshots from their date. [proposals/README.md](proposals/README.md) still lists work as "not started" that later landed.
