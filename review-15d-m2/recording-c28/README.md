# CRD Issue 15d — recording C28 (schema 40), #231 M2

**Status: recorded, verified and selected (local); committed by Codex in `ec968d34`.** Not published, activated or certified; no merge authority.

* **Recorded at** `2026-12-31T06:50:07Z` (30 Dec, 22:50 Pacific). **Codex ran the recorder**, using the isolated read-only copy of the private inputs.
* **Successor:** `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c28.json`, `344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6`, 46,546,246 bytes.
* **Follow-ups:**
  * `recorded-followup.json` (`be3cdf03…`, mode record);
  * `verify-rerun/recorded-followup.verify.json` (`ac7af7b0…`, mode verify).
  * They are equal in every field but `mode`.
* **Native checks:**
  * `validate_candidate` found 0 findings;
  * reconstruction gave `[]` with an identical payload;
  * projection `23788f18-67cd-53aa-97e4-139bf47a3a4d` = re-identified = approved;
  * payload `094c28af…` = approved;
  * the publication gate passed.
* **Comparison with the reviewed preview:** no differences outside acceptance. The 12 untouched batches equal C27's in batches, records, review-unit records and schema anchors. C27 is unchanged (`919da727…`).
* **Checked independently** by `check_followup.py` in this folder (store-free; see "Reproduce" below): all 17 checks are true. Codex also checked the recording and verify independently (23:54).
* **Selection:** C27 was added to `SUPERSEDED_ORACLE_SHA256`; `oracle.py` is now `b756e5581a1d6bd88a3866e87179694406dc719b20a7dda071ee3ea9defc3552`. Packaging, README and pins moved, and the schema-40 controls and `tests/ingestion/mechanical/test_c28_schema40_facts.py` were added. Schema 40, the recording, selection and controls are all in `ec968d34`.
* **Expected and owned elsewhere:** runtime suites refuse with `incompatible_certification` until the certification lane moves `CERTIFIED_RELEASE` to `23788f18-…`.

## Authority

`codex-approval-2026-12-30.md` (receipt, `38ad7fa0…`) and its machine copy `codex-approval.json` (`1371985c…`). Codex approved, under the Owner's standing delegation to record verified SRD data:

* preview `e5bc63b33351ddecbce218e8370f0e270ea6cb8ea8cf8c03d1208d38293c0582`;
* oracle identity `2b0287d389f3ca24d15be53ac7437c41678ba94fcbd6bab3e173ae8f3a001688`;
* schema 40 (`c983d73c…`) at `b9850449a01771832dcb7f6d463fd16a7355d1e0`.

The approval covers the verified 270 facts and 14 qualifier groups only. Excluded: the statement that creature senses were already typed in C27, which C29 corrects. Not personal Owner approval, publication, activation, gameplay acceptance or merge authority.

## Native evidence: three reports, together

The builder's asserted report was never written and is not claimed.

| Report | SHA-256 | Notes |
| --- | --- | --- |
| raw `c28-preview.unasserted.json` | `a7a86bb84366918b313b0aa57f272eff92d1be0c27bd56a2782d65375b7ac5c4` | run on `f13b049b`; label SIMULATION |
| SUPPLEMENT `c28-supplement-a7a86bb84366.json` | `3104ae406ba5f2f3b6806b35180ee86ee5f6a86fdf5b457713f18159202621fb` | `verify_c28_report.py` `cdff8fcb…`; all assertions passed |
| delta `c28-delta.json` | `75f88453df4b1eacd6eea84ce6af70f6d24b6ea6b7f60e3bca9261dc011b4e98` | all checks passed |

`guard.check_packet` checks all three against each other and the approval. `native_run_is_this_source` requires `f13b049b` to be an ancestor of `b9850449` with every change between them inside `review-15d-m2/native-c28/`. The 4-hour preview is not rerun; the recorder rebuilds the successor from the reviewed bytes and compares.

## Order followed (the C27 precedent)

1. Land schema 40. The packet's `schema40.patch`, applied to the six HEAD files, had to equal the builder's `SANDBOX_PINS`.
2. Record with `record_successor.py` (write-once), then rerun it in verify mode, which writes `verify-rerun/`.
3. Select C28: superseded C27 is added to `SUPERSEDED_ORACLE_SHA256`, and packaging, README and pins move.
4. Move the schema-40 test controls and add `tests/ingestion/mechanical/test_c28_schema40_facts.py`.

The result of every step is in `ec968d34`.

## Reproduce (checked-in commands, from the repository root)

Store-free, for any reader:

```
python -I -B review-15d-m2/recording-c28/check_followup.py
python scripts/run_focused_tests.py review-15d-m2/recording-c28/tests/test_guard.py
python scripts/run_focused_tests.py tests/ingestion/mechanical/test_oracle_succession.py tests/ingestion/mechanical/test_c28_schema40_facts.py tests/ingestion/mechanical/test_schema_version_legality.py tests/ingestion/mechanical/test_committed_accepted_authority.py
```

These are focused diagnostics (coverage off), not full-gate evidence.

With a read-only copy of the private inputs (`PRIVATE_DIR` holding `rel/afterworlds.db` and `rel/leaves.json`): the recorder finds the successor already written, so it runs in **verify** mode. It rebuilds the successor from the reviewed preview, requires the same bytes and native results, and writes only `verify-rerun/`.

```
python -X utf8 review-15d-m2/recording-c28/record_successor.py --approval review-15d-m2/recording-c28/codex-approval.json --preview review-15d-m2/native-c28/preview --inputs PRIVATE_DIR --accepted BATCH=PATH ...
```

`--accepted` takes all 12 batches. They are the `P...` list in `review-15d-m2/native-c28/BUILD.md` ("`--proposal`" there), so the recorder reads exactly the renders the native run used. The preview is git-ignored and must be the reviewed `e5bc63b3…` bytes.

Until the certification lane moves `CERTIFIED_RELEASE` to projection `23788f18-67cd-53aa-97e4-139bf47a3a4d`, runtime suites refuse with `incompatible_certification`. That is expected, and it belongs to the certification lane.

## Files

* `guard.py`: approval, receipt, commit, three-report and write-once checks.
* `record_successor.py`: the recorder.
* `check_followup.py`: store-free check of the two follow-ups against the approval and the bytes on disk.
* `recorded-followup.json`, `verify-rerun/recorded-followup.verify.json`: the recording's follow-ups.
* `tests/test_guard.py`: 81 guard tests (focused diagnostics: pass).
