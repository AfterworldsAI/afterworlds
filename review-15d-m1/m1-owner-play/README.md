# CRD Issue 15d (#231) M1: hands-on Owner playtest

This makes M1 playable by hand. It replaces the hand-queued route in
`../m1-playtest/README.md`, "Hands-on in the built app".

This note:
* accepts nothing and closes no inventory row;
* publishes and activates nothing, and contacts no live provider;
* makes no production code or route change.

## What it is

`play.py` runs the story from #256's playtest
(`tests/ingestion/mechanical/test_m1_playtest_on_published_release.py`) as a
game you play. The runner is `tests/ingestion/mechanical/m1_owner_play.py`.

* **The real app.** `create_app`, with the production provider resolver,
  readiness and binding, served by uvicorn on `127.0.0.1`. It runs over a
  disposable copy of the published C25 store in a temp directory. The built
  frontend is served too, when `frontend/dist` exists.
* **Scripted, in-process only:**
  * the provider transport. The runner queues the setup Writer's sheet and
    the GameMaster's proposal for each step, and code still validates them;
  * the backend dice. You choose the d20 faces. Every other die shows 2,
    except the level-2 Hit Point die when you choose "rolled";
  * an in-memory keyring and a synthetic key.

  There is no network, no live key and no user store.
* **Your actions.** Every player and GameMaster action is an HTTP request to
  the served app. The runner sends it, or, in browser mode, you send it from
  the built app.
* **Test-only seeding.** Two steps seed a legacy sheet (`_save`, marked
  `TEST-ONLY SEEDING`), because no product route can store those faults.
  They write only to the temp store.
* **Checks.** After each step the runner prints:
  * what your own surfaces show (sidebar, sheet);
  * the code-authored lines handed to the Writer;
  * PASS or FAIL against #256's scripted numbers.

  A step whose choice you changed is shown but marked "not checked". The
  runner computes no rules.

## Run it

From the repository root:

```powershell
venv\Scripts\python.exe review-15d-m1/m1-owner-play/play.py
```

* The first run builds the published store, which takes a few minutes. To
  reuse a built store, pass `--store path\to\store.db` (or set
  `CRD21_G1_STORE`). The store is copied first and never written.
* Press Enter to keep a default. Any other answer is your own choice.
* **Browser mode is untested.** It was never run, because the frontend was
  not built here. Without `frontend/dist/index.html`, the first prompt
  offers terminal play only (Enter or `t`) and repeats on any other answer.
  With it built (`cd frontend; npm run build`), choose `b` there to act in
  the browser at <http://127.0.0.1:8015> (`--port` changes the port).
* In browser mode, the terminal queues the GameMaster for the next step and
  waits. Send any message, or use **Level up** / **Repair** on the sheet,
  then press Enter. If you press Enter before any message reaches the
  GameMaster, it asks again.
* Setup proposals, Accept attempts and the stale/over-level probes are
  always sent by the runner. In browser mode you can watch the setup panel
  name the faults.

## Walkthrough (defaults)

| # | Step | Your choice (default) | What you should see |
|---|---|---|---|
| 1 | Create a Dwarf Fighter 1 | proposal 1, then 2, then 3 | (1) Setup names "maximum 11 is not the 12" and the missing Dwarven Resilience Poison Resistance; Accept returns `422`; nothing stored. (2) An invented Swim Speed and Fire Resistance are each named as not granted by their source; `422`. (3) The legal sheet is accepted and setup completes: in play, bound to C25; sidebar "Brom, Fighter 1, HP 12/12" |
| 2 | Athletics check at Fighter 1 | d20 12 | Writer: "Strength (Athletics) check: rolled 11, vs DC 15, — failure" |
| 3 | Legacy sheet without Poison Resistance | y | Sheet grant problem on `damage_responses` |
| 4 | Fight an Archmage and a Venomous Snake | d20 2, 20, 1 | Archmage rolls its printed +7 (1 → 8). Writer: initiative and acting order (snake first) |
| 5 | The snake's Bite | d20 15 | Hit. 6 rolled, 5 taken (Poison halved from the typed grant; Piercing whole). Sidebar HP 12 → 7. Then the GameMaster ends the fight |
| 6 | Repair the omitted grant | (terminal or sheet **Repair**) | The preview writes nothing; the confirm clears the grant problem and stores Poison Resistance |
| 7 | 300 XP, then Level up | fixed | Level 2, maximum 20, current HP still 7. A repeated confirm returns `409`; at the fresh revision `422` (900 XP needed) |
| 8 | The same Athletics check at Fighter 2 | — | **Refused, no Turn:** names `classes.fighter.tactical_mind`. No die, sheet unchanged |
| 9 | Fight a Giant Ape | d20 11, 9 | Brom 11 + 2 = 13, ape 9 + 5 = 14 (printed); ape first |
| 10 | Restart the server, reload, end the fight | — | Same sidebar, sheet and stored order; the fight ends on the restarted app |
| 11 | Legacy maximum 30, no Hit Point evidence | y | Named, asking for levels 1 and 2. Evidence (level 1, fixed): preview 30 → 20, confirm |
| 12 | Restart again | — | The repaired sheet is identical |

Then review the protected and open rows (read-only):
`python review-15d-m1/m1-integrated-play/priority_rows.py`.

**Choices to try.**
* A Bite d20 of 1 misses.
* "rolled" Hit Points at level 2 throws your chosen d10, and step 11
  repairs with that same roll as evidence.
* Skipping a seed skips its repair.
* Picking the legal proposal first skips the refusals.
* An invalid answer is asked again.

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
venv\Scripts\python.exe scripts/run_focused_tests.py --check tests/ingestion/mechanical/m1_owner_play.py tests/ingestion/mechanical/test_m1_owner_play.py
```

Without `CRD21_G1_STORE`, it builds the store fresh through the existing
`g1_store` fixture.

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

**Not exercised.** The browser path, because `frontend/dist` was not built
here.

## Limits

* The GameMaster and setup Writer are scripted. No live-prompt evidence
  exists, and no store is authorized for live play.
* The Writer is scripted and does not narrate. The "Handed to the Writer"
  lines are its input. This integrated branch includes both #256
  Writer-summary fixes and their regression tests. They stay unchecked on
  #231 until merged. The runner prints the damage sentence and checks the
  damage numbers and Hit Points.
* Repair on the player path still serves only legacy sheets, so the two
  seeds remain test-only.
* Everything #256's walkthrough lists as "Not reachable in a playtest today"
  remains so.
