# M2 Owner route: hands-on runner (#231)

One story, **"M2 Ford"**, played on the **selected release** (`capability.CERTIFIED_RELEASE`: C31 today, schema 43, projection `89a0913e-…`, certified locally only), following `../preparation/turns/owner-route.md`. That document's plan and `route.json` are unchanged; its "As played" section records where this runner departs from them.

**This is not M2 acceptance.**
* The runner reports what the selected release does today.
* Each step the release refuses is marked **BLOCKED**, quoting the refusal word for word.
* A run with any blocked step ends `ROUTE NOT COMPLETE` and exits 1.
* This route plays no flight. Flight is live on Duet's merged #267 geometry and covered by its own tests; it still needs the Owner's and the joint flight tests ([../README.md](../README.md)). M2 stays open through them.

## Current evidence (local logs, not acceptance)

Both current runs used the integrated working tree on the selected C30, on a disposable store (31 Dec, Pacific). The quick route stops at level 2, so nobody on it reaches Champion (Fighter 3) or Tactical Shift (Fighter 5). The extended route (below) reaches both, but it never offers Tactical Shift's half-Speed move. All logs are under `.claude-pr/m2-owner/`, not in the repo.

**Extended route to level 5, on C31 (1 Jan, party lane):** `venv/Scripts/python.exe -m pytest --no-cov -rA tests/ingestion/mechanical/test_m2_owner_play.py`, with `M2_EXTENDED_ROUTE=1` and `M2_OWNER_STORE`/`CRD21_G1_STORE` pointing at `.claude-pr/m2-owner/store31/store.db` (copied, never written). Result: **10 passed in 2,201 s**, including `test_the_extended_route_reaches_level_5_and_survives_two_restarts` (it passed; it was not skipped) and the quick route. The log is `.claude-pr/m2-next/party/pytest-c31.log`. The test's transcript assertions (every check passes, nothing blocked) cover E6's Relentless Endurance, Oska's planned skills and both restarts.

**Earlier extended runs (31 Dec, C30, disposable copies), superseded by C31:** these logs are in `.claude-pr/m2-next/party/`. `run6.log` resumed from a level-2→3 checkpoint of the same route and played through RS2. Its one failure and its one blocked step were both runner checks, fixed since. `run7.log` replays A5 to RS2: 49 checks passed, none failed, none blocked. `run8.log` is a whole run from a fresh copy of the C30 fixture, through RS2: **374 checks passed, none failed or unchecked, 0 blocked steps**. The extended test's assertions hold on its transcript (checked with `assert_log.py`; the test's opt-in couldn't be set in that session). All three runs are C30 (projection `47a65e5a-…`), and all three came before G1's fix and the level-1 skill change.

* **Terminal (C30):** `terminal-integration30.log` reports 105 checks passed, none failed or unchecked, and 0 blocked steps.
* **Browser (C30):** `browser-integration30.log` reports 126 checks passed in the built app, none failed or unchecked, and 0 blocked steps; the Playwright spec passed.
* The one refusal in each log is E2-HOLD, the expected Goblin Boss refusal.
* **Historical (C29), superseded:** `terminal-integration.log` and `browser-integration.log` (31 Dec 14:03–14:09, the same integrated edits, the same counts), and before them the merged-#267 runs (`terminal267.log`, `browser267.log`). They are kept as receipts of C29 play.
* **Still to run:** the full gates, CI and Codex review on the milestone PR's head, and the Owner's playtest.

## Running it

Double-click `play-m2.cmd`, or run:

    venv\Scripts\python.exe review-15d-m2/m2-owner-play/play.py [--port 8025] [--store path\to\store.db] [--to-level-5]

* **`--to-level-5`** plays the quick route, then continues the same story to level 5 (about 35 minutes, terminal defaults). Without it the quick route is unchanged.

* **Store.**
  * Without `--store` (or `M2_OWNER_STORE`), the runner first builds a published store of the selected release. This takes about 15 minutes.
  * The runner always plays on a temporary copy.
* **What runs.**
  * The real app is served on 127.0.0.1:8025.
  * The GameMaster is scripted.
  * Only the companions' and foes' dice are scripted.
  * There is no network, no live provider and no user store.
* **Which window.** Every prompt names the window to act in:
  * `[THIS WINDOW]`: answer here, in the terminal.
  * `[BROWSER]`: do it in the app at http://127.0.0.1:8025, in the story "M2 Ford", then press Enter here.
* **Not M1.** It has its own port (8025; M1 uses its own), its own story title and its own prompt keys. Close any M1 playtest window first, so you don't type into the wrong one.
* **The story.**
  * Play only in "M2 Ford".
  * If a message reaches another story, the runner stops and names that story.
  * If "M2 Ford" is deleted while the runner waits, the runner also stops by name, never with a crash.
* **Dice.** The story uses `player_rolls`, so the hero's d20 is yours:
  * in terminal mode, type the face you rolled;
  * in browser mode, enter it in the app's roll panel.
* **Heroic Inspiration.** After the Long Rest, Brakka holds Heroic Inspiration (Human, Resourceful). The next d20 then offers a reroll. The default keeps the roll.

## The route today (selected release)

| Step | What happens | Today |
| --- | --- | --- |
| C1 | Brakka (Human Criminal Fighter 1) is created through GM-led setup, choosing starting equipment option A (Chain Mail worn, Greatsword wielded). The GameMaster binds Wren (Halfling Criminal Rogue 1, Leather Armor worn) and Oska (Orc Soldier Barbarian 1), each with option A. | Delivered. Maximum HP is 12 / 10 / 14, as the builds give, and each member holds its chosen items. |
| E1 | Ford ambush: 3 Goblin Warriors and a Giant Frog. You roll Initiative and keep 15 (Alert). The GameMaster keeps Wren's. Each turn is taken in the stored order: your greatsword (your dice), Wren's shortsword, Oska's greataxe, Goblin C's Scimitar on you, and the Frog's Bite on Oska. Oska enters a **Rage** on his first turn. | Delivered. Rage spends one use; the Frog's Bite lowers raging Oska's Hit Points. All four foes are killed and each member gains 66 XP (`basis: creatures`). |
| SR1 | Short Rest: Brakka spends **Hit Point Dice** while below maximum, then Oska rests as its own subject (the GameMaster spends **Oska's Hit Point Die** while he is hurt). | Delivered. Both heal; the rest returns one Rage. Second Wind is still unspent here. |
| X1 | Brakka climbs the mill wall (your d20, DC 15). The GameMaster has Wren pick the cellar lock. | Delivered. |
| E2-HOLD | Expected refusal, kept as a regression: the party attacks a lone Goblin Boss. | The attack is refused before any die. The precise cause is its Redirect Attack Reaction, an existing M4 creature-Reaction gap (#231 milestone 4). The GameMaster ends that encounter and no XP is awarded. |
| POT | The GameMaster grants the camp's **Potion of Healing** to Brakka (`item_grant`). | Delivered; Brakka holds it (backend read). |
| E2 | Goblin camp, **alternate roster**: six Goblin Warriors (6 × 50 = 300 XP), replacing the route's Goblin Boss (200) and 2 Warriors (Codex review, 31 Dec 03:21). **Wren Helps Oska** against a goblin, and Oska's attack uses it. Goblin F hits Brakka. Brakka then uses **Second Wind** (your d10; default 1) and, on a later turn, drinks the **Potion** as his Bonus Action. | +100 each, the same as the route's camp. The Help effect is held on the foe for Oska, then spent by his attack. Second Wind heals and spends its use. The Potion heals and is used up. The party, thresholds and order are unchanged. |
| LR1 | Long Rest: Brakka (gains Heroic Inspiration), then Oska. | Delivered. Hit Points are restored and the Second Wind use returns. A Long Rest's other restorations (temporary Hit Points, a reduced maximum, spent Hit Point Dice, a reduced score) are proved in product tests, not on this route. |
| E3, E4, E5 | Wolf pack, Goblin scouts, Frog in the reeds. | +100, +33 and +16: totals 266, 299 and 315. |
| Q1 | At 299 XP, no level is offered and Level up is refused naming 300 and 299. | Delivered on C30 (and earlier on C29). |
| A2F, A2R/A2B | Level 2: Brakka (fixed, max 20), Wren (rolled, max 13), Oska (fixed, max 23). | Delivered on C30 (and earlier on C29). |
| RS1 | Restart the server over the same store, reload, then climb again. | Delivered. The sidebar, all three stored sheets, the companions and the transcript are identical, and play continues. Heroic Inspiration is offered, kept and still held. |

**Where the events are legal.** The product decides, and the runner only asks where the rules allow. A Potion out of combat is refused (`healing_item` takes the drinker's own Bonus Action, on its turn), so it is drunk on Brakka's turn in E2. A rest is never started while combat runs. Second Wind and the Potion are used only while Brakka is hurt. Each event the fight ends before is reported **BLOCKED** ("the fight ended before its turn") and is never skipped silently. On C30, as on C29, all of them play. Levels 3–5 are played only with `--to-level-5` (below).

## To level 5 (`--to-level-5`)

After RS1 the story follows owner-route.md's itinerary: Long Rests LR2–LR11, encounters E6–E22 and the level-ups A3, A4 and A5. Each Goblin Boss is replaced by a Dire Wolf worth the same 200 XP, because the Boss's Redirect Attack is the M4 gap above. Then comes E23, a road patrol after the ledger that the level-5 party plays, and finally RS2. Every encounter is settled by `experience_award` (`basis: creatures`, policy B). The three members' totals run 465, 665, … 6,728, then 6,911. No sheet is seeded and no award is invented.

| Step | What happens |
| --- | --- |
| E6 | The Ogre attacks Oska at full HP (23). The attack is resolved, where before G1's fix it was refused before any die. The foe's scripted dice make it a Critical Hit for 36, which drops him to 0. The GameMaster takes **Relentless Endurance** (`[Companion choice]`, never the Sojourner): Oska stays at 1 HP and the use is spent. LR3 restores it. |
| A3 | Brakka takes **Champion** (the player's choice). From the `next_level` offer its own request shows, the GameMaster levels Wren (**Thief**) and Oska (**Berserker**, Hit Points rolled, Primal Knowledge **Animal Handling** as the build plans). Maximum HP is 28 / 20 / 29, as the builds give. |
| E10 | Brakka's 19 is a **critical success** (Improved Critical) and the damage becomes 4d6. **Remarkable Athlete's** move is offered and taken. Oska enters a Rage and attacks recklessly, and his hit rolls **Frenzy's** dice (stored records). |
| E11, E17, E20 | With a Hobgoblin Captain in the fight, the GameMaster states `auras_in_range: []` on the party's attacks, because Aura of Authority covers only the Captain's allies. |
| E12 | Brakka uses **Action Surge** (the player's y/n): the use is spent and two Greatsword attacks land in one Turn. |
| A4 | Brakka picks a Weapon Mastery, then takes the **Grappler** feat and +1 Strength on the sheet (`repair`). The GameMaster takes Wren's ASI (Dex +2) and Oska's ASI (Str and Con +1) plus his new mastery. Maximum HP is 36 / 27 / 42. |
| A5 | Brakka rolls his own Hit Point Die (`rolled`). The stored die request **survives a server restart** and is then answered with 7. The companions reach level 5. Maximum HP is 45 / 34 / 52. |
| E23 | **Extra Attack** for Brakka and Oska (two attacks in one Attack action). The Hobgoblin hits Wren and the GameMaster takes **Uncanny Dodge**: 5 damage becomes 2 (roll audit). |
| RS2 | Restart, reload: the same sidebar and sheets, all three at level 5 with 6,911 XP each, the companions still bound, and a climb is delivered. |

**Level-1 skills as bound.** `m2_owner_sheets` takes skill picks from the test builders' legal cohort, not the builds, with one exception: a class pick that would repeat another source's skill takes the build's picks.
* **Oska:** Perception and Survival (class, as planned) beside the Soldier's Athletics and Intimidation. The cohort had given him Athletics a second time. SRD 5.2.1 allows a repeat, but it gains nothing (`playing-the-game.md` 474).
* **Brakka:** Acrobatics and Animal Handling (class); Sleight of Hand and Stealth (Criminal); Arcana (Skillful); Athletics, Deception and History (Skilled).
* **Wren:** Acrobatics, Athletics, Deception and Insight (class); Sleight of Hand and Stealth (Criminal); Expertise in Acrobatics and Athletics.

Brakka's and Wren's sets repeat nothing but differ from the builds' plan. `owner-route.md`'s "As played" section lists both.

**A limitation kept on this route (G2, M4):** the Bugbear Warrior never attacks, because its **Light Hammer** is refused as "prints mechanics not executed here", a creature special scheduled for M4. The party still fights and defeats the Bugbears (E13, E21). G1 (Orc Relentless Endurance) is fixed and played at E6.

**What you can't see yet.** The app has no player surface that lists companions. Only the transcript tells you that Wren and Oska joined. The runner confirms the bind through a labelled backend read. This is product work outside this runner.

## Alternate party: "M2 Vale" (`--party vale`)

    venv\Scripts\python.exe review-15d-m2/m2-owner-play/play.py --party vale [--to-level-5]
    review-15d-m2\m2-owner-play\play-m2.cmd --party vale

The same runner and XP ledger (E1–E5, then E6–E23 with `--to-level-5`) are played by the builds' other martial classes, in their own story "M2 Vale". The "M2 Ford" route and its pins are unchanged.
* **Sorrel (hero).** Sorrel is a Wood Elf Sage Monk, created through GM-led setup. You make the origin choice (Wood Elf lineage) yourself, and Accept offers **Unarmored Defense**, which is chosen.
* **Tova and Kesh (companions).** Tova is a Dwarf Acolyte Paladin (Chain Mail, Shield, Longsword). Kesh is a Dragonborn Soldier Ranger (Studded Leather, Longbow and arrows). The GameMaster binds both.

What the route checks (stored records and backend reads):
* **Level 1 to the first rest.**
  * Tova's Lay on Hands pool is full at bind.
  * In E1, before any rest, Tova heals Sorrel from that pool.
  * Sorrel makes Martial Arts' bonus Unarmed Strike with Dexterity and the Martial Arts die.
  * Each shot of Kesh's longbow spends one of Kesh's own arrows.
* **Rests.**
  * SR1 spends Hit Point Dice.
  * LR1 restores Hit Points, the Lay on Hands pool and Sorrel's Focus.
* **Level 2.**
  * Sorrel advances through the advance endpoint.
  * Tova takes Defense and Kesh takes Archery, each with a Fighting Style feat, not the Warrior option.
  * The party then restarts and reloads at level 2.
* **With `--to-level-5`.** Each feature below is checked at its first legal turn:
  * Flurry of Blows (E6);
  * Deflect Attacks, the Open Hand topple, Sacred Weapon and Colossus Slayer (E10 onwards);
  * Extra Attack and Stunning Strike (E23).

  The route then restarts and reloads once more, at level 5. That makes two restarts in all: one at level 2 and one at level 5.

Files:
* `tests/ingestion/mechanical/m2_alt_sheets.py`: the builds.
* `m2_alt_play.py`: the route, a subclass of the M2 runner.
* `test_m2_alt_play.py`: the tests.
  * The quick route (about 5 minutes) runs on C31.
  * The level-5 run is opt-in with `M2_ALT_EXTENDED=1`.

The quick route passed locally on 2 Jan, on the shared tree and a copy of the configured C31 store. The level-5 run then passed on a C31 copy migrated to 0065: 386 checks passed, none failed and none blocked, in 928 s. Both are focused diagnostics, not acceptance.

Kesh has 20 arrows, and C31 does not recover spent ammunition after a fight (it keeps that source rule without executing it). Kesh therefore shoots the longbow only on the first turn of E1, E6, E10 and E23, and for Colossus Slayer's shot. Otherwise Kesh strikes with the scimitar from starting equipment. The route never resupplies arrows.

## Automated browser proof

Following M1's precedent (`frontend/e2e/m1-owner-play.spec.ts`), `frontend/e2e/m2-owner-play.spec.ts` plays this route in the **built** app. `e2e_server.py` serves the runner in browser mode on 8027, with M1's loopback control channel on 8028. The spec then does the player's part:

* creating the story;
* sending every setup message and Turn;
* confirm world, the package, Accept, Player rolls, Complete;
* the hero's own dice in the roll panel;
* the panel's choices and "Narrate the resolved action";
* the level up and the reload.

Each roll prompt names the terminal's default (`faces …`, `choose …` or `narrate`), so the browser enters the same dice the terminal would. The runner's checks must all pass with nothing blocked.

    npm --prefix frontend run build
    set M2_OWNER_STORE=D:\...\afterworlds\.claude-pr\m2-owner\store31\store.db
    npm --prefix frontend run e2e -- --config playwright.m2-owner-play.config.ts

The store must be a built store of the selected release (C31 today); play on a superseded release's store, such as `store30`, is refused by certification on its projection. The store is copied, never written.

## Pending previews

A pending candidate cannot be served behind the app without stubbing its binding or certificates, and this runner never does that. Preview behaviour stays at rig level as **fixture diagnostics only**, never selected play. Once a candidate is recorded and selected, this runner plays it. The scripted test pins the route's outcome on C31 (C30 plus the turn-end shared-space clause; the route shares no space at a turn's end) and skips on any other selection until someone re-pins it. The extended test also skips unless `M2_EXTENDED_ROUTE=1`.

## Files

* `play.py`, `play-m2.cmd`: the launchers.
* `tests/ingestion/mechanical/m2_owner_play.py`: the runner.
* `tests/ingestion/mechanical/m2_owner_sheets.py`: the three level-1 sheets, built from `../preparation/builds/vectors.json`.
* `tests/ingestion/mechanical/test_m2_owner_play.py`: the same runner with scripted answers. It pins today's delivered steps, each event check and the blocked set. It is a focused diagnostic.
* `e2e_server.py`, `frontend/e2e/m2-owner-play.spec.ts`, `frontend/playwright.m2-owner-play.config.ts`: the browser proof.
