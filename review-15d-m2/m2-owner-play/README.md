# M2 Owner route: hands-on runner (#231)

One story, **"M2 Ford"**, played on the **selected release** (`capability.CERTIFIED_RELEASE`: C30 today, schema 42, projection `47a65e5a-…`, certified locally only), following `../preparation/turns/owner-route.md`. That route document is read only; this runner does not change it.

**This is not M2 acceptance.**
* The runner reports what the selected release does today.
* Each step the release refuses is marked **BLOCKED**, quoting the refusal word for word.
* A run with any blocked step ends `ROUTE NOT COMPLETE` and exits 1.
* This route plays no flight. Flight is live on Duet's merged #267 geometry and covered by its own tests; it still needs the Owner's and the joint flight tests ([../README.md](../README.md)). M2 stays open through them.

## Current evidence (local logs, not acceptance)

Both current runs used the integrated working tree on the selected C30, on a disposable store (31 Dec, Pacific). Nobody on the route reaches Champion (Fighter 3) or Tactical Shift (Fighter 5), so the half-Speed moves are never offered here. All logs are under `.claude-pr/m2-owner/`, not in the repo.

* **Terminal (C30):** `terminal-integration30.log` reports 105 checks passed, none failed or unchecked, and 0 blocked steps.
* **Browser (C30):** `browser-integration30.log` reports 126 checks passed in the built app, none failed or unchecked, and 0 blocked steps; the Playwright spec passed.
* The one refusal in each log is E2-HOLD, the expected Goblin Boss refusal.
* **Historical (C29), superseded:** `terminal-integration.log` and `browser-integration.log` (31 Dec 14:03–14:09, the same integrated edits, the same counts), and before them the merged-#267 runs (`terminal267.log`, `browser267.log`). They are kept as receipts of C29 play.
* **Still to run:** the full gates, CI and Codex review on the milestone PR's head, and the Owner's playtest.

## Running it

Double-click `play-m2.cmd`, or run:

    venv\Scripts\python.exe review-15d-m2/m2-owner-play/play.py [--port 8025] [--store path\to\store.db]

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

**Where the events are legal.** The product decides, and the runner only asks where the rules allow. A Potion out of combat is refused (`healing_item` takes the drinker's own Bonus Action, on its turn), so it is drunk on Brakka's turn in E2. A rest is never started while combat runs. Second Wind and the Potion are used only while Brakka is hurt. Each event the fight ends before is reported **BLOCKED** ("the fight ended before its turn") and is never skipped silently. On C30, as on C29, all of them play. Levels 3–5 are covered by product tests, not by this route.

**What you can't see yet.** The app has no player surface that lists companions. Only the transcript tells you that Wren and Oska joined. The runner confirms the bind through a labelled backend read. This is product work outside this runner.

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
    set M2_OWNER_STORE=D:\...\afterworlds\.claude-pr\m2-owner\store30\store.db
    npm --prefix frontend run e2e -- --config playwright.m2-owner-play.config.ts

The store must be a built store of the selected release (C30 today); play on a superseded release's store, such as `store29`, is refused by certification on its projection. The store is copied, never written.

## Pending previews

A pending candidate cannot be served behind the app without stubbing its binding or certificates, and this runner never does that. Preview behaviour stays at rig level as **fixture diagnostics only**, never selected play. Once a candidate is recorded and selected, this runner plays it. The scripted test pins the route's outcome on C30 (carried over from C29: C30 moved no fact) and skips on any other selection until someone re-pins it.

## Files

* `play.py`, `play-m2.cmd`: the launchers.
* `tests/ingestion/mechanical/m2_owner_play.py`: the runner.
* `tests/ingestion/mechanical/m2_owner_sheets.py`: the three level-1 sheets, built from `../preparation/builds/vectors.json`.
* `tests/ingestion/mechanical/test_m2_owner_play.py`: the same runner with scripted answers. It pins today's delivered steps, each event check and the blocked set. It is a focused diagnostic.
* `e2e_server.py`, `frontend/e2e/m2-owner-play.spec.ts`, `frontend/playwright.m2-owner-play.config.ts`: the browser proof.
