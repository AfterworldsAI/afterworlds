# CRD Issue 15d (#231) — M2 testing plan and CI budget

Planning only. **A selection is never a gate.** The gate is the full CI run on the integrated candidate's final head:
* 12 pytest shards and the gate job, which runs the collection equality check, the SRD inventory development check over the shards' outcomes, the transition check, coverage, Black, Ruff, mypy and pip-audit ([ci.yml](../../../.github/workflows/ci.yml));
* the frontend job;
* the Playwright E2E projects;
* Codex review.

Figures come from `m2_prep.py budget` on the pinned evidence. **Actual** means read from the CI outcome files. **Estimate** means computed and not observed.

## Evidence used, and its guards

| Run | PR | Stamp commit | Nodes | Use |
|---|---|---|---|---|
| 52085932698 | #266 (green) | `62bba595` | 20,259 | primary: durations, membership |
| 52050526584 | #265 (green) | `d03314a6` | 20,125 | prior: out-of-sample backtest only |

* **Same tree, verified.** #266's stamp commit `62bba595` (GitHub's merge commit, not in the local store) and the merged base `98469ace` have the same tree `c5caee66` and the same parents (`08caa06a`, `b232f570`). This was verified on 27 December 2026 against GitHub's commit page and `git rev-parse 98469ace^{tree}`. The pins keep short references: `base_commit`, `base_tree`, `stamp_commit`.
* **`check` reports two classes:**
  * **STALE (fails).** Pins or evidence no longer describe their inputs:
    * a foreign, mixed, duplicated or partial shard set (refused before anything else);
    * the base's tree is not `base_tree`;
    * the inventory header has moved from the pinned binding;
    * an area prefix matches no M2 row;
    * a run node, unmeasured test or unrun linked proof with no local edit to explain it;
    * a broken link, anchor or row id in this folder's docs.
  * **DRIFT (reported, never fails).** Local work since the base: paths changed (commits, edits, untracked), plus run nodes, test files and linked proofs that those edits explain. Their seconds are the base's, or there are none.
* **On the clean base:** 0 stale. All 20,259 run nodes and 3,774 linked proofs match. The only drift is the untracked build file `frontend/tsconfig.tsbuildinfo`.
* **Prior run:** 14 current files postdate it, so it is never used for selection.
* **Raw artifacts** stay in the untracked `.claude-pr/` scratch and are read in place. Nothing is copied.

## Shard balance (actual)

**Summed test durations** (node setup + call + teardown, from the outcome files; `m2_prep.py budget`):

| Run | Least | Most | Mean | Max/mean | Spread |
|---|---|---|---|---|---|
| #266 | 2,117 s (shard 1) | 4,047 s (shard 3) | 3,270 s | 1.24 | 1,929 s |
| #265 | 2,370 s (shard 1) | 4,621 s (shard 3) | 3,424 s | 1.35 | 2,252 s |

**Wall-clock, run 52085932698** (GitHub job times, verified by the reviewer on 27 December 2026; not in the outcome files):

| Job | Start–end (UTC) | Wall | Summed tests | Rest of job |
|---|---|---|---|---|
| shard 1 (shortest) | 09:09:31–09:48:12 | 38 min 41 s | 2,117 s | 204 s |
| shard 3 | 09:09:31–10:20:22 | 70 min 51 s | 4,047 s | 204 s |
| shard 9 (longest) | 09:09:32–10:21:34 | 72 min 2 s | 3,928 s | 394 s |
| workflow | 09:08:53–10:36:31 | 87 min 38 s | — | ~15 min after the last shard |

* **Not the critical path.** Shard 3 has the most summed test time, but shard 9 was the longest job. Install and collection ("rest of job") differ by job, so summed durations rank shards only approximately. The critical path is the longest shard job plus the ~15 min gate and downstream tail.
* **Assignment check.** The current `scripts/ci_test_shards.py` assignment equals #266's actual shard membership.

## Forecast quality (estimates)

* **Current `WEIGHTS`, applied to the current tree:** 3,869 s on every shard (perfectly balanced on paper).
  * Error per shard against #266 actual: +500 +1752 +413 −179 +374 +642 +755 +92 +954 −61 +1175 +767.
  * Mean absolute error: 639 s.
* **Backtest, out of sample.** `WEIGHTS` refreshed from #265's outcomes, predicting #266's assignment:
  * mean absolute error 484 s;
  * worst shard 1,388 s.
* **Refreshing from #266 and rebalancing** gives an in-sample 3,211 s per shard. Do not credit it: the backtest shows run-to-run variation of the same order as the gain.
* **Ceiling.** Perfect balance of summed test time at #266's mean (3,270 s) would cut the most-loaded shard by at most 777 s (4,047 → 3,270 s). Allowing 204–394 s of per-job overhead, the longest job would be about 58–61 min instead of 72 min. That saves about 11–14 min of the 87 min 38 s workflow; the ~15 min tail is unchanged. Expect less.
* **Weight drift.** 60 files differ from `WEIGHTS` by more than 30% and more than 60 s. Each comparison uses one unit: listed files in `WEIGHTS`' store-credited unit, unlisted files by raw seconds. The largest is `test_recording_chain_reference_routes.py`: 3,195 s → 1,450 s.
* **Store users.** Files naming `g1_store` take 12% of node seconds. That detection is a text match and over-includes, for example `tests/test_ci_test_shards.py`, as its docstring allows.

**Recommendation.** Inside the M2 candidate, refresh `WEIGHTS` once from the latest green run with the existing `ci_test_shards.py --weights …` command. This is a reviewed data change, not done here. Do not tune further: the measurable gain is small next to noise. The large lever is fewer full runs.

## Minimizing full runs and waiting

1. **One integrated candidate, one CI run per push.** `cancel-in-progress` restarts the whole matrix on every push. Batch work locally, and batch each Codex round's fixes into one push.
2. **Before any push** (cheap, local): Black, Ruff and mypy on the changed files, then `m2_prep.py check`.
3. **Per iteration** (focused diagnostics only, never acceptance):

   ```bash
   python review-15d-m2/preparation/verification/m2_prep.py select --from-git --list
   python scripts/run_focused_tests.py --check <changed .py files> <tier-1 test files or node ids>
   ```

   * **`--from-git`** takes every path changed since the base, including commits, staged and unstaged edits, deletions and untracked new files (`--changed` adds paths by hand).
   * **Markers on `--list`:** `*` means the file was edited since the base, so its seconds are the base's; `?` means it is unmeasured (new).

   * **Tier 1** every time: the area's tests and the files of its linked proofs. A changed `src/` path pulls in the areas that list it.
   * **Tier 2** when the changed module's own behavior changed: test modules that import it directly (AST, including test helpers).
   * **Shared callers** (`service.py`, `adapter.py`, …) are flagged `WIDE`.
   * **Tests reached only one hop away** through another `src` module are counted, not selected. Listing them with `--list` (`R`) is all the tool does; CI runs them.
   * **Store-using files** are left to CI unless the change is theirs. A local session pays one store build (~378 s, `STORE_SECONDS`) before their own seconds.
   * **Never run locally:** the full suite, the SRD inventory development check (`DEV_CHECK` in ci.yml, which needs every linked proof's outcome), or the nested recording-chain modules.
4. **Per area, before the candidate:** `m2_prep.py select --area <id>` gives the area's focused set, and `m2_prep.py areas` prints all twelve. Current tier-1 cost from #266 durations:

   | Area | Tier 1 files | Tier 1 seconds | Tier 2 files | Tier 2 seconds | One hop, not selected |
   |---|---|---|---|---|---|
   | class.barbarian | 28 | 1,922 | 35 | 1,220 | 174 files |
   | class.fighter | 15 | 138 | 20 | 1,175 | 188 |
   | class.monk | 15 | 2,007 | 44 | 446 | 158 |
   | class.rogue | 13 | 104 | 57 | 2,448 | 157 |
   | class.paladin | 8 | 81 | 39 | 1,212 | 133 |
   | class.ranger | 8 | 81 | 43 | 1,309 | 98 |
   | origins | 74 | 1,716 | 23 | 416 | 119 |
   | equipment | 0 | 0 | 41 | 2,670 | 211 |
   | actions | 2 | 32 | 74 | 1,451 | 175 |
   | rests-healing | 13 | 881 | 27 | 343 | 150 |
   | sheet | 1 | 30 | 62 | 2,028 | 177 |
   | party | 0 | 0 | 23 | 798 | 154 |

   * **Seconds** are #266 CI node seconds. A local Windows run differs and is not measured here.
   * **Tier 1 includes the area's still-open M1 rows' linked proofs.** For example, Monk tier 1 includes `test_certification.py`.
   * **Expensive repeats.** Tiers 1 and 2 repeatedly include `test_certification.py` (1,118 s), `test_roll_source_certification.py` (424 s) and `test_order_check_bonus.py` (348 s). Run them when the manifest or capability fingerprints change (every candidate does), not on every iteration.
5. **Frontend.**
   * Run the vitest files listed by `select` when a player surface or an API shape changes. `npm run check-api-types-drift` follows any DTO change.
   * The CI E2E projects run anyway. Run `rpg-dice` locally only when an RPG route changes.
   * The Owner runner spec has its own config and is **not** in a CI project (`frontend/playwright.config.ts` lists none for `m1-owner-play.spec.ts`). Run the M2 equivalent once on the final candidate.

## Placing new M2 tests (cost rules)

What to test is designed in [../turns/test-design.md](../turns/test-design.md). That covers vectors, pairs and the AC6 path witnesses W1–W7. This section only keeps them cheap.

* **Seam and delivered-Turn tests** go in `tests/pipeline/rpg/` and `tests/pipeline/orchestrator/`, without `g1_store`. These are the light tiers, runnable locally.
* **Published-release (`g1_store`) proof**, only where the binding itself must be shown. Extend an existing store-using module, or add one new M2 module, rather than several: each store-using module first in its shard adds a ~378 s build there, and every such file is CI-only in practice.
* **AC1 recurrence.** Extend the existing `test_ac1_contributor_comparison.py` pattern rather than adding a parallel harness. It is already a tier-1 file for most areas.
* **Link each new proof node** to its inventory rows. On the next pin, `check` confirms every link ran.

## After M2's first green CI

1. Download that run's `coverage-shard-*` artifacts into untracked scratch.
2. Point `pins.evidence.primary` at them, and move the old primary to `prior`.
3. Set `base_commit` and `base_tree` to the head that run tested (same tree), and `inventory_header` to its binding.
4. Rerun `check`.

Until then, local M2 work shows as DRIFT. A moved inventory header, or any difference not explained by a local edit, shows as STALE.
