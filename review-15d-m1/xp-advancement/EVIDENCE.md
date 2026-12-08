# CRD Issue 15d (#231) — Experience award and level gain: verification evidence

Branch `crd-15d/xp-advancement` (carries sheet repair PR #241, unmerged, and
recorded C14 PR #242, merged), working tree on 8 December 2026. Design and
unsupported cases: `docs/architecture/issue-15d-srd-playability.md`, "Player
sheet repair and gaining a level" and "Surfaced for the Owner". This is
focused evidence, not acceptance or full-gate evidence.

## Environment caveats

* The shared `python` imports another checkout's `afterworlds`; tests ran with
  `-o pythonpath="src . ..."` so this tree's code was imported. Child
  processes a test spawns (`sys.executable -c ...`) do not inherit that, so
  `tests/operations/test_compaction.py` (6) and two
  `tests/services/dnd5e_state/test_lease_recovery.py` tests fail here by
  importing the other checkout. Neither module is touched by this change.
* `tests/api` needs `httpx2`, which is not installed here. An out-of-repo
  shim (`%TEMP%/aw_httpx2_shim/httpx2.py`, aliasing `httpx`) was put on the
  path. Not part of the change.
* No frontend toolchain: `npm ci` was denied in this session, so `vitest`,
  `tsc`, `eslint`, `prettier` and `openapi-typescript` could not run.

## Run (final tree)

| Check | Result |
|---|---|
| `python -m black --check src/ tests/` | 841 files unchanged |
| `python -m ruff check src/ tests/` | all checks passed |
| `python -m mypy src/` | no issues |
| `pytest --no-cov` on `tests/services/dnd5e_state`, `tests/persistence`, `tests/api/test_rpg_sheet_routes.py`, `test_remote_isolation.py`, `test_remote_fencing.py`, `tests/operations/test_disposal_registry.py` | 581 passed, 3 failed: the two lease-recovery child-process tests (environment, above) and `test_every_story_or_turn_bearing_table_is_registered` on `rpg_sheet_corrections` only, which PR #241's `c273d066` registers (left to that PR) |
| Disposal negative control | with the `rpg_sheet_advancements` registry line removed, `test_terminal_disposal_removes_the_advancement_log` fails (3 rows left); restored, it passes |
| `pytest --no-cov` on `tests/pipeline/rpg`, `tests/pipeline/orchestrator`, `tests/models` | see "Wider suite" |

## Schema

`frontend/src/api/schema.ts` is **not regenerated** with
`npm run generate-api-types` (npm denied). The current app's OpenAPI was
dumped with `scripts/dump_openapi_schema.py` (which imports this tree's
`src`), and `schema.ts` was edited by hand to match: `RpgDieRequestDTO`,
`RpgLevelOfferDTO.rolled_by` (replacing `rolled_allowed`),
`RpgSheetAdvanceRequest.roll`, `RpgSheetViewDTO.die_request`. A scripted
comparison found every OpenAPI path and schema name in `schema.ts`, and the
same property names on all 121 object schemas. Types and ordering were not
compared by tool; run `npm run check-api-types-drift` before review.

## Wider suite

| Run | Result |
|---|---|
| `pytest --no-cov tests/pipeline/rpg` | 1509 passed |
| `pytest --no-cov tests/pipeline/orchestrator tests/models` | 801 passed, 1 skipped |

A first attempt running all three directories at once was stopped at the
20-minute background limit with no result, and was rerun in two parts.

## Not run

* Full `pytest` with coverage (the 80% gate), `pip-audit`, `detect-secrets`.
* Frontend `vitest`, `tsc`, `eslint`, `prettier`, schema drift check.
* Graphify refresh.
