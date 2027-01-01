# CRD Issue 15d — recording C29 (schema 41), #231 M2

**Status: recorded, verified and selected (local); not committed.** Not published, activated or certified; no merge authority. The runtime adapter is not approved.

* **Recorded at** `2026-12-31T11:41:07Z` (31 Dec, 03:41 Pacific). **Codex ran the recorder**, using the isolated copy of the private inputs, through `.claude-pr/m2-rec29/run_c29.py`.
* **Successor:** `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c29.json`, `c9e8568306df99c6dc792ccdcaf6a16b99a5102a03bd1b172da01b8d345033f1`, 46,760,285 bytes.
* **Follow-ups:**
  * `recorded-followup.json` (`b505e9bf…`, mode record);
  * `verify-rerun/recorded-followup.verify.json` (`edbb7a4b…`, mode verify).
  * They are equal in every field but `mode`.
* **Native checks:**
  * `validate_candidate` found 0 findings;
  * reconstruction gave `[]` with an identical payload;
  * projection `a79a4d5d-4490-53f1-8bd1-ae890ea198fa` = re-identified = approved;
  * payload `ebb63e76…` = approved;
  * the publication gate passed.
* **Comparison with the reviewed preview:** no differences outside acceptance. Only the four touched batches' rule (4), and records' and review-unit records' reviewer and time (7364 and 1121), differ. The 20 untouched batches equal C28's in batches, records, review-unit records and schema anchors. C28 is unchanged (`344bb8a8…`).
* **Checked independently** by `check_followup.py` in this folder (store-free; see "Reproduce" below): all 18 checks are true, run by Codex and again by the recording session.
* **Selection:** C28 was added to `SUPERSEDED_ORACLE_SHA256`; `oracle.py` is now `2d1bb89e1b7b417713dd121b72a5869ff94214d4ed0b3b5b3fe2be78f5454e35`. Packaging, README and pins moved, and the schema-41 controls and `tests/ingestion/mechanical/test_c29_schema41_facts.py` were added.
* **Expected and owned elsewhere (at the time of recording; historical):** `capability.CERTIFIED_RELEASE` still names recorded C28 (`23788f18-…`), and the approval excludes the runtime adapter. So runtime suites gated on certification refuse with `incompatible_certification` until the certification lane moves it to `a79a4d5d-…` under its own authority. *Since then, `CERTIFIED_RELEASE` names C29; for current status see [../README.md](../README.md).*

## Authority

`codex-approval-2026-12-31.md` (receipt, `e9ef22e0…`) and its machine copy `codex-approval.json` (`67a7ff12…`). Both are bound by digest and unchanged since the recording. Codex approved local recording and selection, under the Owner's standing delegation to record verified SRD data:

* preview `c77e83740c7b8b5351d21a9ec9eda06b52857bb53897a962358e2174155ec6dd`;
* oracle identity `45dd60b7435451ac28a0b497bc5f7e581b6631937f55f1905aead1a454e82e3e`;
* schema 41 (`6dd5c8e0…`) at `b2bad9b25ccf2a8e70d901423c543b30ce393c07`.

The approval covers the data only: the verified C29 printed creature senses, 309 grants in 257 stat blocks. Not the runtime adapter, publication, activation, gameplay acceptance or merge. Not personal Owner approval.

Codex's sentence names five digests in order (preview, identity, raw, SUPPLEMENT, delta). Two verbatim phrases of it are exempt from the hedge check, once each: the scope disclaimer (`guard.PERSONALS[3]`) and `46/46 refused on C29` (`guard.FACTS`).

## Native evidence: three reports, together

The builder's asserted report was never written and is not claimed.

| Report | SHA-256 | Notes |
| --- | --- | --- |
| raw `preview/c29-preview.unasserted.json` | `85ba0d75f50e8b6a7478941d431f62ae8520f5c9b8ce6a18b79943b54a5bd967` | run on `ec968d34`; label SIMULATION; its selection alone fails (C27 certified release) |
| SUPPLEMENT `reports/c29-supplement-85ba0d75f50e.json` | `69c741f4322427c5c67b19dabd265f9ad178c8f40ceef65c9e502da3d54707e1` | `verify_c29_report.py` `22ffd70b…`; original `assert_selection` passed on the M2 C28 snapshot |
| delta `reports/c29-delta.json` | `0988c66a27b1596684b69e1e3ca922bc60b4f0f7c8a334bbb5dd8a47861eaf50` | all checks passed |

`guard.check_packet` checks all three against each other and the approval. `native_run_is_this_source` requires `ec968d34` to be an ancestor of `b2bad9b2`, with every change between them inside `review-15d-m2/native-c29/`. The preview is not rerun; the recorder rebuilds the successor from the reviewed bytes and compares.

## Order followed (the C28 precedent)

1. Land schema 41: the packet's `schema41.patch` applied to the three HEAD files had to equal the builder's `SANDBOX_PINS`.
2. Record with `record_successor.py` (write-once), then rerun it in verify mode, which writes `verify-rerun/`.
3. Select C29: superseded C28 is added to `SUPERSEDED_ORACLE_SHA256`, and packaging, README and pins move.
4. Move the schema-41 test controls and add `tests/ingestion/mechanical/test_c29_schema41_facts.py`.

## Reproduce (checked-in commands, from the repository root)

Store-free, for any reader:

```
python -I -B review-15d-m2/recording-c29/check_followup.py
python scripts/run_focused_tests.py review-15d-m2/recording-c29/tests/test_guard.py
python scripts/run_focused_tests.py tests/ingestion/mechanical/test_oracle_succession.py tests/ingestion/mechanical/test_c29_schema41_facts.py tests/ingestion/mechanical/test_schema_version_legality.py
```

These are focused diagnostics (coverage off), not full-gate evidence. Run the guard tests on their own, because their module names collide with recording-c28's.

With a copy of the private inputs (`PRIVATE_DIR`): the recorder finds the successor already written, so it runs in **verify** mode. It writes only `verify-rerun/`.

```
python -X utf8 review-15d-m2/recording-c29/record_successor.py --approval review-15d-m2/recording-c29/codex-approval.json --preview review-15d-m2/native-c29/preview --inputs PRIVATE_DIR --accepted BATCH=PATH ...
```

`--accepted` takes the four touched batches' last-accepted renders, as listed in `review-15d-m2/native-c29/BUILD.md`. Two of them (spell-descriptions and animals, the C16 renders) are scratch copies at `.claude-pr/m2-builder29/`.

## Files

* `guard.py`: approval, receipt, commit, three-report and write-once checks.
* `record_successor.py`: the recorder.
* `check_followup.py`: store-free check of the two follow-ups against the approval and the bytes on disk.
* `codex-approval-2026-12-31.md`, `codex-approval.json`: the receipt and approval copy.
* `recorded-followup.json`, `verify-rerun/recorded-followup.verify.json`: the recording's follow-ups.
* `tests/test_guard.py`: 135 guard tests (focused diagnostics).
