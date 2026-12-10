# CRD Issue 15d (#231): C18 Rage entry restriction, native SIMULATED preview (review packet)

**Status: prepared, not run.** Nothing here is accepted, recorded, published or switched on. No preview, proposal or report exists. The builder refuses a full build until recorded C17 exists and the constants below are bound.

## What it will build

The C17 single-batch chain (`../native-c17/`), on top of **recorded C17** (schema 29):
- **Added:** one fact, `effect_entry_restriction {refused_while_wearing: heavy}`, on `classes.barbarian.rage/rage`, beside C17's `action_economy {cost: bonus_action}` (classes.md:236, "if you aren't wearing Heavy armor").
- **Moves with it:** one `CONTEXTUAL` claim and one expected rule. Both sit on the entry span `b95bbb21-…`, the span C17's `action_economy` is claimed on. The span is found by needle search, then held to that id. There is no handling move, because `rage/rage` is already `mixed`.
- **Format:** schema 29 → 30, recorded as the lift `5d-lift-schema-29-to-30` (commit `8811b6de`).
- **Control:** the same excise and accept with nothing added gives recorded C17 lifted to 30.

Both `build_c18_preview.py` and the independent, standard-library-only `delta_check.py` assert:
- only `rage/rage` changes, and only by the one fact;
- C17's nine facts are kept byte-identical;
- `effect_ends_early {dons_armor: heavy}` stays on `rage/duration`;
- provenance and expected rules each grow by one;
- only `classes.barbarian.rage`'s obligations change, gaining just `effect_entry_restriction`;
- the lifts are C17's plus exactly 29 → 30;
- the other 23 batches' acceptance rows are identical.

The builder also checks:
- **Feature cases:** entry is refused for Heavy armor and allowed for Light and Medium. The restriction sits beside the Bonus Action entry. The donning end is separate, on another component and in another family.
- **Malformed variants (8), each refused by `validate_candidate`:**
  - the restriction made Medium;
  - the restriction moved to `rage/duration`;
  - a second restriction;
  - the restriction on `glossary.dash`;
  - the restriction without its claim;
  - wearing collapsed into donning (the restriction removed);
  - C17's donning end dropped;
  - C17's entry made an Action.
- **Older schemas:** the preview declared at 29 is refused, and `verify_lift` 29 → 30 passes on recorded C17.
- **Store and selection:** stage, reconstruct and gate run as in C17. Recorded C17 must remain the selected successor.

## Remaining inputs (bind after C17 is recorded)

These were the sentinel constants in `build_c18_preview.py`, each `"TO-BIND-AFTER-C17-RECORDING"`, bound from the recording's own artifacts (commit `b1454de0`, `../recording-c17/recorded-followup.json`):
- `BASE_SHA256` = `cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3`. This differs from the preview file `c4a2c82f…`.
- `BASE_ORACLE_IDENTITY` = `b231e9d1…8d1d`, equal to the preview's, because the identity excludes acceptance evidence.
- `BASE_PROJECTION` = `e43087f2-c27a-5508-83e5-9b1fd6081252`, which is `CERTIFIED_RELEASE[2]`.
- `C18_SHA256` = `0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e`, from `derive_c18.py` run on the merged head `b6f3e083`. `validate_c18.py` passes 16 checks, including `base_is_the_recorded_c17`.

Re-checked read-only before binding: recorded C17 differs from the approved preview only in `acceptance` (`batches`, `records`, `review_unit_records`). The classes anchor is `8656fa03…`, the proposal file is `b9e6a3ff…`, and the store pins are unchanged.

| Constant | Value and source |
| --- | --- |
| `BASE_SHA256` | SHA-256 of the committed `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c17.json` |
| `BASE_ORACLE_IDENTITY` | `oracle_identity` of recorded C17, from the recording's receipt (as `../recording-c16/recorded-followup.json` was for C16) |
| `BASE_PROJECTION` | recorded C17's projection UUID, which is `CERTIFIED_RELEASE[2]` in `capability.py` after recording |
| `C18_SHA256` | SHA-256 of `../candidate-c18/c18.json`, once `derive_c18.py` and `validate_c18.py` have run on recorded C17 and the result is committed |

Also check these again before the run:
- **Accepted `classes` proposal:** `classes-C17-PROPOSAL.json`, rendered `b9e6a3ff…6ff2`, identity `8656fa03…4b22`, schema 29. The builder asserts that recorded C17's `classes` anchor names this identity. If the recording re-issued the proposal, that assertion fails, and `ACCEPTED` must be rebound to the proposal recorded C17 actually anchors. The proposal is read in place from `D:/AI/Claude/15d-repair-review/afterworlds/review-15d-m1/native-c17/preview/`.
- **Store:** `D:/AI/Claude/issue-15d-c11-native-work/inputs/rel`. The builder pins `afterworlds.db` (`common.STORE_SHA256`, `9b427fff…`) and `leaves.json` (`700b502b…42f7`) exactly as C17 did. Recording C17 may or may not change the store, so check the pins again first.
- **Native scripts:** `common.py` and `excise.py` are pinned to the C17 digests.

## How to run (after binding)

```
python review-15d-m1/native-c18/build_c18_preview.py --inputs <private inputs> --classes <classes-C17-PROPOSAL.json>
python review-15d-m1/native-c18/delta_check.py
```

**Dry mode (usable now):** `--dry --candidate <dry c18 json outside the packet>` parses the candidate, sweeps Rage and Primal Knowledge, and runs the span search and fact addition on the accepted C17 proposal. It needs no recorded base. A `dry_run_base` candidate is refused outside `--dry`. `--candidate` is refused without `--dry`.

Outputs are write-once. The preview and proposal go to the git-ignored `preview/`; the reports go to `reports/`.

## What has run (preparation only, not evidence)

- **Format, lint, compile:** `black`, `ruff check` and `py_compile` pass on both scripts.
- **Refusals:**
  - Without `--dry`, the builder exits with `refusing to build: BASE_SHA256, BASE_ORACLE_IDENTITY, BASE_PROJECTION, C18_SHA256 still 'TO-BIND-AFTER-C17-RECORDING'`.
  - `--candidate` without `--dry` is refused.
- **`--dry`** against the dry-run candidate (`c18-tmp/c18-dry.json`, derived from the approved C17 preview) passed:
  - The candidate's pins, the store pins and the accepted C17 proposal (rendered `b9e6a3ff…`, identity `8656fa03…`, schema 29) all matched.
  - The sweep found 16 feature lines, all accounted for. The lines pairing Rage with Heavy armor are 236, 250 and 331.
  - The needle hit exactly one span, `b95bbb21-…`, the span C17's entry is claimed on.
  - The span search added 1 fact, 1 claim and 1 rule (in `classes/barbarian`), with no handling move. The C17 proposal is legal under 30.
- **`delta_check.py`:** compile-checked only. It needs recorded C17 and the preview.

## Not done (held)

- Recording C17.
- `c18.json`.
- The full build and the delta check.
- Acceptance, recording, selector, publication, any runtime reader, push.
