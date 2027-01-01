# CRD Issue 15d (#231) M1: hands-on Owner playtest

This makes M1 playable by hand. It replaces the hand-queued route in
`../m1-playtest/README.md`, "Hands-on in the built app".

This note:
* accepts nothing and closes no inventory row;
* publishes and activates nothing, and contacts no live provider;
* makes no production code, route or frontend source change. The browser
  test and its server are test tooling only.

## What it is

`play.py` runs the story from #256's playtest
(`tests/ingestion/mechanical/test_m1_playtest_on_published_release.py`) as a
game you play. Steps 13–15 then build a second character through the
GM-led conversation, with your own background increase, and repair an
unrecorded increase on its sheet (#265). The runner
is `tests/ingestion/mechanical/m1_owner_play.py`.

* **The real app.** `create_app`, with the production provider resolver,
  readiness and binding, served by uvicorn on `127.0.0.1`. It runs over a
  disposable copy of the published store of the certified release
  (`capability.CERTIFIED_RELEASE`; C27 on 26 December, C29 on 31
  December) in a temp directory.
  The runner prints the projection it is bound to at the end. The built
  frontend is served too, when `frontend/dist` exists.
* **Scripted, in-process only:**
  * the provider transport. The runner queues the setup Writer's sheet and
    the GameMaster's proposal for each step, and code still validates them.
    For the second character, the setup Writer is `scripts/e2e_gm_led.py`:
    it builds the sheet only from the labelled choices you type, and asks
    again for anything missing or not offered;
  * the backend dice. You choose the d20 faces. Every other die shows 2,
    except the level-2 Hit Point die when you choose "rolled";
  * an in-memory keyring and a synthetic key.

  There is no network, no live key and no user store.
* **Your actions.** Every player and GameMaster action is an HTTP request to
  the served app. The runner sends it, or, in browser mode, you send it from
  the built app. That covers the whole of setup, every turn, every repair
  and the level up.
* **Readable results.** The scripted Writer narrates the code-authored
  result lines it is handed, such as "Bite: rolled 19, — success. You took
  5 damage (rolled 6; Resistance applied)". These lines appear in the
  transcript, so you can see each roll's outcome in the browser.
* **Test-only seeding.** Three steps (3, 11 and 15) seed a legacy sheet (`_save`, marked
  `TEST-ONLY SEEDING`), because no product route can store those faults.
  They write only to the temp store.
* **Checks.** After each step the runner prints:
  * what your own surfaces show (sidebar, sheet);
  * the code-authored lines handed to the Writer;
  * PASS or FAIL against #256's scripted numbers.

  A step whose choice you changed is shown but marked "not checked". The
  runner computes no rules.

## Quick start: double-click

1. In File Explorer, open `review-15d-m1\m1-owner-play` and double-click
   **`play-m1.cmd`**.
2. A console window opens. It checks the project's `venv` and the built
   app. Then it builds a fresh published store, which takes a few minutes,
   and starts the playtest.
3. At the first question, type `b` and press Enter to play in the browser,
   then open <http://127.0.0.1:8015>. Or press Enter to play in the
   console.
4. Follow each prompt. Press Enter to keep the default.
5. At the end, the window shows the result and waits for a key, so you can
   read it.

The launcher installs nothing and uses no network.
* If it says the built app is missing, you can still play in the console.
  For the browser, close the window, run `npm --prefix frontend run build`
  once from the repository root, and double-click again.
* If it says the `venv` is missing, the project's Python environment has
  not been set up (see the root `CLAUDE.md`).
* If the result is FAILED, scroll up in the window: each failed check is
  listed by name.

## Run it from a terminal

From the repository root:

```powershell
venv\Scripts\python.exe review-15d-m1/m1-owner-play/play.py
```

* The first run builds the published store, which takes a few minutes. To
  reuse a built store, pass `--store path\to\store.db` (or set
  `CRD21_G1_STORE`). The store is copied first and never written.
* Press Enter to keep a default. Any other answer is your own choice.
* Without `frontend/dist/index.html`, the first prompt offers terminal play
  only (Enter or `t`) and repeats on any other answer.

### Play in the browser

1. Build the app once: `npm --prefix frontend run build`.
2. Run `play.py` as above and answer `b` to the first prompt.
3. Open <http://127.0.0.1:8015> (`--port` changes the port).
4. Do what each terminal prompt says in the app, then press Enter. The
   terminal has already queued the GameMaster's reply and the dice.
   * **Create.** "Create an RPG story" means **Back to stories**, then
     Title `Deep`, Mode RPG, Character name `Brom`, and **Create**.
   * **Setup messages.** Type the quoted text, or anything else, into
     "What do you do?" and **Submit**. The scripted GameMaster reads each
     message as the sheet that step proposes.
   * **Confirm world, Use this Rules Package, Accept character, Save
     configuration and Complete setup** are buttons in the setup panel.
   * **Turns.** Send any message. If you press Enter before it reaches the
     GameMaster, the prompt asks again.
   * **Sheet actions.** Use **Review repair** then **Confirm repair**.
     For the level up, select **Fixed value** under Fighter level 2, then
     **Review Fighter level 2** and **Confirm level**.
   * **Second character (step 13).** Create the story `Sage` with
     character name `Ilse`. Type each quoted setup line exactly, labels
     included (`Class: wizard. Background: sage.` and so on): the scripted
     GameMaster reads only labelled choices. Type the same increase you
     answer in the terminal; in step 15, tick the same one on the sheet.
     Otherwise the runner's expected numbers do not apply.
5. Reload only when a prompt says "Reload the app". That happens after
   each of the three server restarts and after the step 11 seed, which
   changes the sheet behind the open page. After the last restart, open
   the story `Sage`. Otherwise, stay on the page: each turn refreshes the
   sidebar and the sheet, including after the step 3 seed.

The runner sends three things over HTTP, because the app's own buttons
refuse to send them:
* Accept for the three faulty sheets (two in step 1, one in step 13). The
  button is disabled, and the server must also return `422`.
* The repeated level-up confirm, which must return `409`.
* The over-level confirm, which must return `422`.

### Automated browser run

`frontend/e2e/m1-owner-play.spec.ts` plays the whole story in the built app
with Playwright, at the defaults. It goes through
`scripts/e2e_m1_play_server.py`. That server runs this same runner in
browser mode and answers its prompts over a loopback control port, 8008,
instead of Enter. The app itself is served on port 8007.

The test does every player action in the browser, on one page. Like the
Owner, it reloads only where a prompt says so, four times in all. It
checks what the page shows:
* the setup panel's named faults and the disabled Accept, for both
  characters;
* the second character's sidebar `HP 8 / 8` after the last restart;
* the open-increase refusal alert, the sheet pick and its repair, and the
  check that then plays;
* the narrated roll results;
* the sidebar HP after each step, including after both restarts;
* the Tactical Mind refusal alert (M1 only: the spec still expects it, so
  on C28+ it fails at turn 6; see Limits);
* the repair and level-up reviews.

The test fails if any of the runner's own checks does not pass.

```powershell
venv\Scripts\activate              # the server runs `python`
npm --prefix frontend run build
$env:CRD21_G1_STORE = "path\to\store.db"   # optional: skip the store build
npm --prefix frontend run e2e -- --config playwright.m1-owner-play.config.ts
```

The test has its own Playwright config, so it is not part of the default
`npm run e2e` suite or CI. See the limits below.

## Walkthrough (defaults)

| # | Step | Your choice (default) | What you should see |
|---|---|---|---|
| 1 | Create a Dwarf Fighter 1 | proposal 1, then 2, then 3 | (1) Setup names "maximum 11 is not the 12" and the missing Dwarven Resilience Poison Resistance; Accept returns `422`; nothing stored. (2) An invented Swim Speed and Fire Resistance are each named as not granted by their source; `422`. (3) The legal sheet is accepted and setup completes: in play, bound to the certified release; sidebar "Brom, Fighter 1, HP 12/12" |
| 2 | Athletics check at Fighter 1 | d20 12 | Writer: "Strength (Athletics) check: rolled 11, vs DC 15, — failure" |
| 3 | Legacy sheet without Poison Resistance | y | Sheet grant problem on `damage_responses` |
| 4 | Fight an Archmage and a Venomous Snake | d20 2, 20, 1 | Archmage rolls its printed +7 (1 → 8). Writer: initiative and acting order (snake first) |
| 5 | The snake's Bite | d20 15 | Hit. 6 rolled, 5 taken (Poison halved from the typed grant; Piercing whole). Sidebar HP 12 → 7. Then the GameMaster ends the fight |
| 6 | Repair the omitted grant | (terminal or sheet **Repair**) | The preview writes nothing; the confirm clears the grant problem and stores Poison Resistance |
| 7 | 300 XP, then Level up | fixed | Level 2, maximum 20, current HP still 7. A repeated confirm returns `409`; at the fresh revision `422` (900 XP needed) |
| 8 | The same Athletics check at Fighter 2 | d10 4, then `use` | **Tactical Mind offered (C28+).** The d20 (12: 11) fails; the roll panel asks "The check fails. Expend a use of Second Wind for Tactical Mind…", never the total or DC; nothing stored yet. Use: the d10 4 makes 15, Writer "rolled 15, vs DC 15, — success"; one Second Wind use expended (stored); the record names `classes.fighter.tactical_mind`. (M1, C25–C27: refused naming it, no die; see Runs) |
| 9 | Fight a Giant Ape | d20 11, 9 | Brom 11 + 2 = 13, ape 9 + 5 = 14 (printed); ape first |
| 10 | Restart the server, reload, end the fight | — | Same sidebar, sheet and stored order; the fight ends on the restarted app |
| 11 | Legacy maximum 30, no Hit Point evidence | y | Named, asking for levels 1 and 2. Evidence (level 1, fixed): preview 30 → 20, confirm |
| 12 | Restart again | — | The repaired sheet is identical |
| 13 | A second character: Sage Wizard 1, GM-led | `+2 strength and +1 wisdom`, then `+2 constitution and +1 intelligence` | Without an increase the GameMaster asks for it; nothing is proposed. The off-list Strength pick is asked again with the Sage's options. A proposal that records +2 Strength from the Sage anyway is named at `ability_adjustments`; Accept `422`; nothing stored. Your Constitution pick is proposed and accepted: maximum 8 (d6 + Constitution 15's +2; the Sage's documented +2 Intelligence would give 7). Sidebar "Ilse, Wizard 1, HP 8/8" |
| 14 | Restart; open Sage | — | Same sheet; stored maximum 8 with Constitution 13 + 2 from the Sage |
| 15 | Legacy sheet: the Sage's increase unrecorded (seeded) | y, then `+2 Constitution and +1 Intelligence` | The sheet names maximum 8 as not the build's 7 and offers the Sage's seven increases. An Intelligence (Investigation) check is **refused, no Turn, no die**: "…character_origins.sage/ability_scores gives an ability score increase the sheet does not record, and intelligence is one it may raise; make the choice on the sheet first". A Charisma (Persuasion) check, which the increase cannot raise, plays. Tick the increase, **Review sheet changes**, **Confirm repair**: maximum 8, current HP 8 unchanged, no problems. The same Investigation check now plays: rolled 15 (12 + Intelligence 16's +3) vs DC 10 |

Then review the protected and open rows (read-only):
`python review-15d-m1/m1-integrated-play/priority_rows.py`.

**Choices to try.**
* A Bite d20 of 1 misses.
* "rolled" Hit Points at level 2 throws your chosen d10, and step 11
  repairs with that same roll as evidence.
* Skipping a seed skips its repair.
* Picking the legal proposal first skips the refusals.
* An invalid answer is asked again.
* In step 13, any increase the Sage offers is accepted (for example
  `+1 constitution and +1 intelligence and +1 wisdom`, or the Sage's own
  `+2 intelligence and +1 wisdom`, which gives maximum 7). Anything else
  is asked again. The restart check compares the sheet with itself, so it
  still applies.

The checks for a changed step become "not checked", and the following steps
read fresh values from the app. If a turn the story needs is refused (for
example, the snake not acting first in step 4), the runner prints the
refusal and ends the story.

## Automated verification

`tests/ingestion/mechanical/test_m1_owner_play.py` runs the same runner with
the default answers. That is the same uvicorn-served app, the same HTTP
requests and the same checks. It fails on any FAIL, any unanswered or unused
prompt, or a changed default.

```powershell
$env:CRD21_G1_STORE = "path\to\store.db"   # optional: skip the store build
venv\Scripts\python.exe -m pytest --no-cov -q tests/ingestion/mechanical/test_m1_owner_play.py
```

Without `CRD21_G1_STORE`, it builds the store fresh through the existing
`g1_store` fixture.

## C29 run (31 December 2026, #231 M2)

On C28 and later Tactical Mind executes (`pipeline/rpg/tactical.py`), so
step 8 no longer refuses: it is offered after the failed d20 and, at the
defaults, used. The runner asks two new prompts, `tactical-d10` (default 4)
and `tactical-mind` (`use`); in browser mode the choice is the Owner's in
the roll panel (`browser-tactical-mind`), and a kept roll makes step 8 "not
checked".

* **The test, on a disposable copy of the C29 store**
  (`.claude-pr/m2-owner/store29`): 2 passed, 201 s. A focused diagnostic
  on a moving tree, not a gate.
* **The runner at the defaults:** 83 checks passed, 0 failed.

The sections below are M1's evidence, against C25, unchanged.

## Runs

All runs are focused diagnostics on base `5d2d3a96` (#256), against C25.

* **The test, uncached:** 1 passed, 727.8 s.
* **The test, on a cached store:** 1 passed, 160 s.
* **`play.py`, every prompt at its default:** 49 checks passed, 0 failed.
* **`play.py` with choices.** The choices were:
  * the legal sheet first;
  * a Bite d20 of 1;
  * an invalid answer, which was asked again;
  * rolled Hit Points with a d10 of 3.

  Result: 29 passed, 0 failed, 12 not checked. The Bite missed, so HP
  stayed 12. The maximum was 17, and it stayed 17 after the repair.
* **`play.py` with initiative 20 2 1:** the app refused the snake's Bite
  ("character … is next in the Initiative order"), and the story ended
  cleanly. Result: 0 failed.

**Moving tree.** Other sessions were editing tracked files under `src/`,
shared tests and docs in the same worktree during these runs. This slice
edited none of them. No run is bound to a stable tree, so rerun on the
integrated head.

**Not exercised then.** The browser path. See "Browser runs" below.

## Browser runs (20 December 2026)

These are focused diagnostics on base `0eecdc10` (#257), against C25. The
cached store was copied from `.claude-pr/m1-damage-scratch/store/store.db`.
It was checked first: migration head `0060`, the certified projection
`bca371d8-…` published and active, and no characters.

**Final files.** These two runs used the final runner, spec, config and
server:
* **Shipped config through `npm run e2e`, cached store:** 1 passed in 2.0
  min. Runner checks: 47 passed, 0 failed, 0 not checked. There were exactly
  3 reloads, all of them prompted.
* **Terminal path (`test_m1_owner_play.py`), cached store:** 1 passed in
  134 s.

**Earlier revision.** These runs reloaded the page before every action:
* **Store built fresh (no `CRD21_G1_STORE`):** 1 passed in 9.1 min,
  including the build. Runner checks: 47 passed, 0 failed. The runner's
  docstring was edited while this run was live; the code it ran was
  unchanged.
* **The same revision, cached store:** 1 passed.

**Honest-path finding.** With reloads limited to the prompts, steps 1–10
passed but step 11 failed. The runner's test-only seed changed the sheet
behind the open page, so the sidebar still read `7 / 20`, not `7 / 30`.
That step's prompt now tells the Owner to reload. No product path can
store that fault, so it is not an app defect.

**Moving tree.** Other sessions had uncommitted edits in this worktree
during these runs. These included `tests/services/dnd5e_state/builders.py`,
which the runner imports, and other shared tests. This slice edited none of
them, so rerun on the integrated head.

**Not exercised:**
* `play.py` itself in browser mode, by a human. Only the launcher's call
  of the same `run()` ran, with prompts answered over the control port.
* Any non-default choice in the browser.
* Full repository gates and CI.

The first browser runs found these blockers, all fixed here:
* **The browser player could not see any roll result.** The scripted Writer
  echoed the player's words, and the code-authored lines reached only the
  terminal. It now narrates them.
* **Character creation and setup were runner-only in browser mode.** The
  Owner could watch setup but could not create a character in the app. In
  browser mode, every setup action is now the Owner's.
* **All browser prompts shared one key** (`browser`), so nothing could tell
  which action was wanted. Each now has its own key: `browser-turn`,
  `browser-setup`, `browser-repair-grant`, `browser-level-up`,
  `browser-repair-maximum` and so on. There is also a `browser-reload`
  prompt after each restart.
* **Step 8's refusal was unchecked in browser mode**, because the
  refusal's body reaches only the browser. The Playwright test now asserts
  the alert naming `classes.fighter.tactical_mind`.

No production code or frontend source changed.

## Limits

* **The browser regression predates C28.** `frontend/e2e/m1-owner-play.spec.ts`
  still expects turn 6 refused naming Tactical Mind, and answers no
  `browser-tactical-mind` prompt. It needs the same update; not run here.

* **The browser regression is not in CI.** The runner imports `pytest`, and
  the CI e2e job installs only `pip install -e .`. Adding the test to CI
  would need two changes: the dev extras in that job, and a third store
  build (minutes) beside the `rpg-dice` and `crd21-spine` servers. That is
  a decision for the shared suite, not this note.

* The GameMaster and setup Writer are scripted. No live-prompt evidence
  exists, and no store is authorized for live play.
* The Writer is scripted. It narrates only the code-authored lines it is
  handed (the "Handed to the Writer" lines), not prose. The #256
  Writer-summary fixes merged in #257. The runner prints the damage sentence
  and checks the damage numbers and Hit Points.
* Repair on the player path still serves only legacy sheets, so the three
  seeds (steps 3, 11 and 15) remain test-only.
* The sheet's legend for an open increase reads "…: choose 1 ability score
  increase proficiency". The increase is not a proficiency. The cause is in
  `RpgSheetPanel.tsx`: the non-proficiency key list lacks `feat_legality:`.
  That is frontend source, not changed here.
* Everything #256's walkthrough lists as "Not reachable in a playtest today"
  remains so.
