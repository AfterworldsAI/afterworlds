# M2 verification lane (CRD Issue 15d, #231)

**Planning only.** This lane covers test selection, the CI budget and evidence freshness for one integrated M2 candidate. It is not product code, a suite file, inventory, certification or acceptance evidence. M1 is not accepted: the Owner's M1 play is planned for 29 December 2026 at the earliest, and no M2 family is delivered before recorded acceptance.

| File | What it is |
|---|---|
| [m2-test-plan.md](m2-test-plan.md) | Economical testing plan; shard balance (actual summed durations and wall-clock) and forecast quality (estimates) |
| [m2_prep.py](m2_prep.py) | Offline tool: `check`, `gaps [--rows AREA]`, `select --area/--changed/--from-git [--list] [--nodes]`, `areas`, `budget` |
| [m2_areas.json](m2_areas.json) | Area map (inventory row prefixes, source modules, extra tests, frontend files) and short-reference pins (base `98469ace`, tree `c5caee66`, inventory binding, CI runs) |

## Run (from the repository root, Python 3.12, standard library only)

```bash
python review-15d-m2/preparation/verification/m2_prep.py check
python review-15d-m2/preparation/verification/m2_prep.py select --from-git --list
python review-15d-m2/preparation/verification/m2_prep.py select --area class.rogue --nodes
python review-15d-m2/preparation/verification/m2_prep.py gaps --rows class.rogue
python review-15d-m2/preparation/verification/m2_prep.py budget
```

* **Reads:**
  * the working tree;
  * `docs/architecture/issue-15d-srd-inventory/inventory.json`;
  * `scripts/ci_test_shards.py`, imported and never modified (`budget` swaps `WEIGHTS` in memory only);
  * the pinned CI outcome files under the untracked `.claude-pr/m1-styles-scratch/evidence-*`, read in place and never copied.
* **Side effects:**
  * It writes nothing, and bytecode writing is off.
  * It runs no test and makes no network call.
  * It makes only read-only git queries: `rev-parse`, `diff --name-only`, `ls-files`.
* **After local M2 edits:**
  * `select --from-git` selects from every path changed since the base, untracked new tests included.
  * `check` reports local work as DRIFT and fails only on STALE pins or evidence. See the [test plan](m2-test-plan.md#evidence-used-and-its-guards).

## Other lanes (not repeated here)

| Concern | Lane |
|---|---|
| Scope and milestone triage of the M2-tagged rows (above level 5, Paladin and Ranger spellcasting) | [../inventory/](../inventory/README.md) |
| Party and control model (OD-M2-1), and which M2 tests to write | [../turns/test-design.md](../turns/test-design.md) |
| Successor facts; builds and creation | [../authority/](../authority/m2-plan.md), [../builds/](../builds/README.md) |

Area ids follow `../inventory/triage.json` where one exists. Items found here that were not seen in those lanes:

1. **Primal Knowledge readings block M2's Barbarian checks.** Two readings are still unconfirmed by the Owner: recall only in a no-roll Turn, and the depth-tier wording. The architecture doc says they will block "once Barbarian checks execute" ([issue-15d-srd-playability.md:5422](../../../docs/architecture/issue-15d-srd-playability.md#L5422)). They are already surfaced; they need an answer before that work.
2. **M1-guarded rows are M2 playability work.** A guarded refusal stays open, so `gaps` and `select` count each area's still-open M1 rows (for example `classes.rogue.sneak_attack`). Their linked proofs are selected with the area.
3. **`REVIEWED_LEVELS` level-1 entries are multiclass entry only** ([`advancement.py:154`](../../../src/afterworlds/pipeline/rpg/advancement.py#L154)). They are not an M2 creation gap.

## Validation performed (27 December 2026)

* **`check` on the base: 0 stale.**
  * All 20,259 #266 nodes and 3,774 linked proofs match the checkout.
  * The docs' links, anchors and row ids resolve.
  * The only drift is the untracked `frontend/tsconfig.tsbuildinfo`.
* **In-memory controls** (no files touched), all passed:
  * a wrong inventory pin, a wrong base tree, a foreign evidence stamp, and a test file missing with no local edit each give STALE (or are refused);
  * the same file removed by a local edit, and a new untracked test, give DRIFT only;
  * `select --from-git` with an edited `rest.py` and `test_rest.py` pulls area `rests-healing` and marks the edited test `*`.
* **Earlier negative control** on the document check: a broken link, a past-end anchor and an unknown row id were each reported.

## Limits

* **Static selection.**
  * Imports are read by AST. Plugins, `pytest_plugins` strings, subprocess entry points (the e2e servers) and fixtures outside imported modules are invisible to it.
  * A `conftest.py` change selects its whole directory.
  * Callers more than one hop away are not counted.
* **Edited tests keep the base's seconds.** A new test is unmeasured until the next pinned run.
* **Wall-clock is not in the outcome files.** The job times in the test plan were read from GitHub by the reviewer.
* **`gaps` is inventory bookkeeping, not behavior.** Scope decisions belong to `../inventory/triage.json`.
