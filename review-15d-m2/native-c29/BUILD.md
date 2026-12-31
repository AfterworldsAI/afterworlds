# C29 builder and independent delta (#231 M2, printed creature senses)

Builder-lane files in this packet:
* `build_c29_preview.py`, the native builder;
* `delta_check.py`, the independent comparison;
* `sandbox.py`, which builds and checks the schema-41 sandbox;
* `verify_c29_report.py`, the supplement verifier, and its `reports/c29-supplement-*.json`;
* `selection_snapshot.py` (`54e4876c…`), which builds and checks the M2 adapter snapshot the verifier's selection check runs on;
* this `BUILD.md` and `.gitignore`.

Of the git-ignored `preview/`, only the raw report `preview/c29-preview.unasserted.json` (`85ba0d75…`) is tracked: Codex force-adds it in place (`git add -f`). It is not moved, and no pin that reads it changes. The preview, the C29 proposals and the unasserted supplement stay untracked. `schema41.patch` has the exact `.gitattributes` rule `-text -whitespace`, as `schema40.patch` does.

The senses lane owns `candidate/` and the rest of the packet (see `README.md` and `.claude-pr/m2-senses/progress.md`). Scratch work and focused tests are in `.claude-pr/m2-builder29/`.

## Status (31 Dec 2026)

**Finalized on the C28 check-in `ec968d34fd33b95de1664fe73dbec57a35af7216`** (C28 recorded, verified and selected under schema 40).

* **Native (Codex, at `ec968d34`):** `--dry` and the full run passed every builder assertion but `assert_selection`, and the real delta passed. The builder's asserted report was **not** written. See "Supplement".
* **Supplement (31 Dec, store-free):** `verify_c29_report.py` (`22ffd70b…`) printed `ALL SUPPLEMENT PROOFS PASSED` and wrote `reports/c29-supplement-85ba0d75f50e.json` (`69c741f4…`, LF). The original `assert_selection` passes on the pinned M2 snapshot.
* **Not done:** recording, approval, landing the M2 adapter with schema 41, and selection on a landed head. Nothing was committed, no private input or store was read, and no C28 bytes changed.
* **Candidate:** the senses lane has moved `real-1` into `candidate/`. Its files are byte-equal to real-1: `c29.json` `434f172d…`, `span_leads.json` `bf6e820e…`, `reviewed.json` `d38f8a15…`, `passive_perception.json` `4ee9777d…`. The builder reads it by default.

## Inputs (pinned, all LF)

| Input | SHA-256 |
| --- | --- |
| `REV` (sandbox source) | `ec968d34fd33b95de1664fe73dbec57a35af7216` |
| Base: recorded C28, `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c28.json` (committed in `REV`; the working copy is equal) | `344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6` (46,546,246 bytes). Oracle identity `2b0287d3…`, projection `23788f18-67cd-53aa-97e4-139bf47a3a4d`. Both `recording-c28/recorded-followup.json` (`be3cdf03…`) and `verify-rerun/recorded-followup.verify.json` (`ac7af7b0…`) state all three |
| `schema41.patch` | `9470c90e5c3420bf7dd2d5bcb2bd0772d8162855784827fa0d4dfe726ca7272b`. Schema 41 is `6dd5c8e0…`, lift `5d-lift-schema-40-to-41` |
| Sandbox: the three files the patch changes (`SANDBOX_PINS`) | `projection.py` `e3b4853d1dca4cc65de613d2b73abc544fd48f0927c12201d50f85cb00ade847`; `representation.py` `4910082d40d84b4e53a49c87e41bdd866039f7c4cf0ea53d558e6237d98086db`; `schema_lift.py` `66ea84250f4b86790717fffdc2f4ca6287f31d8bce39c82ad43e9bc2d230aa79` |
| Candidate `c29.json` / `span_leads.json` (senses `real-1`) | `434f172d25fb272d07a6a0f52fb34cf7b12af1e29a90fc076fbef9541a16b2cf` / `bf6e820ec9b7982540fb349d55c8a08bda4b47ad6b3196baf1608a420b5780f3` |
| Prior candidates kept byte-identical (tracked) | C27 `f5f9b52f…`; C28 `review-15d-m2/native-c28/candidate/c28.json` `8f67d580…` |
| C28 delta, imported by the C29 delta | `255f71ab…` (tracked, LF) |
| `common.py`, `excise.py` (tracked) | `20761dc0…`, `80a177b3…` |

## The sandbox (`sandbox.py`, `576c6ea7…`)

The sandbox is export(`REV`) + `schema41.patch`, and nothing else. The frozen-inc13 `schema40.patch` and the senses lane's `base40`/`sandbox-src` are no longer read; schema 40 now comes from `REV` itself.

* `build EMPTY_DIR`:
  1. exports `REV`'s committed `src/afterworlds` from git blobs only (`ls-tree` + `cat-file`), so no working-tree file can reach it;
  2. applies the pinned patch, where every hunk must match exactly;
  3. asserts that exactly the three files differ from `REV`, each at its pin, with no CRLF.
* `check DIR` rebuilds in a temporary directory and requires `DIR` to be identical, file for file.

Built here: `.claude-pr/m2-builder29/sandbox-c29` has 486 files. The 3 files differing from `REV` are the three pins, and the tree digest is `95ad3a65186a67480486068ccf708caaf9c674af2e2357451edcdbefff5264cc` (SHA-256 of the sorted path→digest JSON). The three patched digests also equal the pre-selection `sandbox-src`'s, so the patch applies unchanged on the checked-in schema 40. At `REV`, `persistence.py` and `validation.py` equal the old sandbox's. `oracle.py` is `REV`'s selected one (`b756e558…`), with C27 superseded.

## Renders (local inputs, not in git)

As for C28, the four accepted proposals are local, git-ignored outputs of earlier native builds. The builder reads each only through `--proposal BATCH=PATH` and checks it three ways:
* its rendered SHA-256 against `RENDER_PINS`;
* its proposal identity against recorded C28's anchor (`load_proposal(expected_identity=…)`);
* its schema.

To obtain one:
1. Take it from the machine that ran that native build, or re-run that packet's native builder.
2. Put it at the path below.
3. Check its digest against both receipts.

| Batch | Identity (schema) | Rendered SHA-256 | Produced by / local path | Receipts (tracked) |
| --- | --- | --- | --- | --- |
| monsters | `e06a5cc7b069ba3b2ec904d773ceb927540419b1a2f7403cd801ccc45d1cfb11` (39) | `d26257da94534fbe1a628dde78dcc8c115e2829d84b0b466819cf11568f5a0fb` | the C27 native build: `review-15d-m1/native-c27/preview/monsters-C27-PROPOSAL.json` | `review-15d-m1/native-c27/reports/c27-preview.json` (`rendered_proposal_sha256`); `review-15d-m1/recording-c27/codex-approval.json` (`rendered_sha256`) |
| magic-items | `73da17054257643daba3ecc76579a001ccc41d165f3a5802da0bfbe921deaee8` (36) | `2fb0d9cc42b8f70ddcc97a64df83c991e05cf8ebf018c4079043419968832580` | the C24 native build: `review-15d-m1/native-c24/preview/magic-items-C24-PROPOSAL.json` | `review-15d-m1/native-c24/reports/c24-preview.json`; `review-15d-m1/recording-c24/codex-approval.json` |
| animals | `5cd4afd2db45c3265db83b73e9b635a6d9efd82429bbb76ac4eef23d08af807b` (28) | `c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6` | the C16 native build (its own home is `review-15d-m1/native-c16/preview/`); supplied here as `.claude-pr/m2-builder29/animals-C16-PROPOSAL.json` | `review-15d-m1/native-c16/reports/c16-preview.json`; `review-15d-m1/recording-c16/codex-approval.json` |
| spell-descriptions | `421092fa93310355f95d459385d6840fe64fde5613d4a6d7dc19e237cbb08a3a` (28) | `3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d` | as animals: `.claude-pr/m2-builder29/spell-descriptions-C16-PROPOSAL.json` | as animals |

All four paths are git-ignored (`preview/` in each packet's `.gitignore`) or under `.claude-pr/`. The real-1 candidate names the two C16 paths above, and the builder pins every path the candidate states.

## The builder (`build_c29_preview.py`, `fde96363…`)

It is a copy of `../native-c28/build_c28_preview.py` (`1dfa893e…`, unchanged there), edited only where C29 differs:

* **Schema and lift.** Schema 41 on base 40, lift 40→41. `NEEDING_41 = 106` (82 Blindsight, 17 Truesight and 7 unimpeded grants) is asserted under 40.
* **Base.** `RECORDED_BASE` is recorded C28. Its copies in the sandbox and in the shared `src/` are both pinned. The candidate must state `dry_run_base: false`.
* **Batch per lead span.** Each lead span must be accepted in its component's batch and bound to that component alone. The 62 animal headers with grants bind spans in both `animals` and `monsters`, which C28's one-batch rule would refuse.
* **Exact drop controls.** There are 13, judged on native validation's exact findings:
  * for monsters, animals and spell-descriptions: a single grant, each grant of a pair in turn, and both grants of the pair;
  * for magic-items, which has no pair: a single grant.

  One grant of two is compared as an exact list. With the whole family gone, the comparison is by set, because C28's supplement showed repeated rule findings. The family-missing wording must hold exactly when no grant is left.
* **Schema 41 malformed set and payload refusals.** These cover:
  * the unimpeded flag on another sense or on a removal;
  * a removal carrying a range;
  * a zero range;
  * a lost exception;
  * a moved grant;
  * the undecodable payloads.
* **Selection.** The builder asserts the exact set of changed records, and that no qualifier or applicability moved. The sandbox's `oracle.py` is `REV`'s selected one, so the selection checks see C28 as the selected, unsuperseded release.
* **Other.**
  * Every C27 and C28 candidate fact is kept byte-identical.
  * No qualifiers, moves, structured components, kept reasons or source corrections.
  * The simulated-base mode is retired.

## The delta (`delta_check.py`, `c82065da…`)

It reuses the C28 delta for the whole comparison, then adds:
* the printed senses, parsed from the SRD;
* `claims_on_own_spans`: every sense claim sits on a span its header alone binds.

`BASE_SHA256` is `344bb8a8…`. `NEW`, `LIFT` and `UNIMPEDED` come from schema 41. Since the store-free runs below, it changed only in a comment.

## Evidence (store-free, focused; none of it is native evidence)

| Check | Result | Output (scratch, `.claude-pr/m2-builder29/`) |
| --- | --- | --- |
| `rev_base.py` | The committed C28 blob at `REV` is `344bb8a8…`, LF, and equal to the working copy. Both C28 receipts state the base's sha, identity and projection | stdout |
| `sandbox.py build sandbox-c29` | 486 files; exactly the 3 pinned files differ from `REV`; every hunk exact; no CRLF | stdout (proof above) |
| `rev_files.py` and `patched_digests.py` | At `REV`, only `oracle.py` moved from the pre-selection sandbox (selection). The patched digests equal the pre-selection pins | stdout |
| `align_c29.py real-1/candidate` (on the same base bytes) | The delta's `configure()` holds. 309/309 grants on 257 components equal `434f172d`. All 309 lead spans are exclusive and in their batch | `align-c29-real.json` |
| `probe_owners.py` (the four renders) | The digests and anchor identities match recorded C28. All 257 headers are declared once, in their batch, and equal the base | `probe-owners-real.json` |
| `delta_pairs.py` (delta `eead1f3b…`, comment-only diff to now) | The delta passed the scratch preview (`c77e8374…`). Four pair seeds (one grant, the other, both, ranges swapped, each removed with its claims and rules) were all refused | `delta-pairs.json` |
| Builder `--offline` on the stand-in sandbox (`sandbox-real`: the pre-selection `sandbox-src` + the C28 oracle) | Exit 0: untouched replay equals C28 lifted to 41, 106 need 41, preservation all true | `offline-c29-real.out` `20e4fce7…` |
| Builder `--offline` on the finalized `sandbox-c29` (`run_offline_final.py`) | **Exit 0**, on the packet's `candidate/` (`434f172d…`). The sandbox proof shows 486 files, `only_the_pinned_files_differ` and `pinned_files_match` both true. All lead and batch flags are true. The four renders loaded with none refused. The untouched replay equals C28 lifted to 41. 106 grants need 41; no variant went unrefused; the 5 payload refusals held. The scratch preview was rebuilt "identical to existing" (`c77e8374…`), with no preservation flag false. The store was never read | `offline-c29-final.out` |
| `test_build_c29.py` (`9d63b701…`) | **15 passed** (171 s), on the packet's `candidate/` and `sandbox-c29`. They cover: the sandbox proof against `REV`; `sandbox.py check` equal to a fresh build; the gates (`frozen-1` refused, the full run needing `--inputs`, a moved candidate refused); the batch rule and exclusivity; all four drop kinds; exact expected findings for every grant of all 52 pairs, both grants together, and all 205 single grants; the payload refusals; and that the needle is gone | pytest |
| Lint | Black, Ruff and mypy `--strict` are clean on the builder, the delta and `sandbox.py` | — |

**Not proven yet:**
* The span search: `--dry` requires found == lead. The four leads placed by ownership and length (Will-o'-Wisp, Worg, Wraith, Winter Wolf) are confirmed only there.
* Native validation, the drop controls' exact findings, persistence, the gates and selection. These run in the full run only.

## Commands for Codex

**1. Check the inputs are LF and at their pins.**

```
git ls-files --eol review-15d-m2/native-c29
```

Every tracked file must show `i/lf w/lf`, except `schema41.patch`, which shows `-text` from its exact `.gitattributes` rule. Then hash:
* `build_c29_preview.py` `fde96363…`;
* `delta_check.py` `c82065da…`;
* `sandbox.py` `576c6ea7…`;
* `verify_c29_report.py` `22ffd70b…` and `selection_snapshot.py` `54e4876c…`;
* `preview/c29-preview.unasserted.json` `85ba0d75…`, the tracked raw report;
* `schema41.patch` `9470c90e…`;
* `candidate/c29.json` `434f172d…`;
* `candidate/span_leads.json` `bf6e820e…`;
* the four renders above;
* the base `344bb8a8…`.

**2. Build the sandbox and prove it.**

```
venv\Scripts\python.exe -I review-15d-m2/native-c29/sandbox.py build SANDBOX_SRC
```

`SANDBOX_SRC` must be an empty or new directory. Pass condition: exit 0, `differing_from_rev` lists exactly the three files at the three pins above, and `tree_sha256` is `95ad3a65…`. Alternatively, check this lane's copy:

```
venv\Scripts\python.exe -I review-15d-m2/native-c29/sandbox.py check .claude-pr/m2-builder29/sandbox-c29
```

The builder also asserts this at the start of `--dry` (`sandbox_proof` against `REV`).

**3. `--dry` on the finalized packet.** This step needs the private store. It runs the pins, the sandbox proof, the sweep, the round trip, the span search and the anchors, and writes nothing:

```
venv\Scripts\python.exe -I review-15d-m2/native-c29/build_c29_preview.py --sandbox SANDBOX_SRC --dry --inputs PRIVATE_DIR --proposal monsters=review-15d-m1/native-c27/preview/monsters-C27-PROPOSAL.json --proposal magic-items=review-15d-m1/native-c24/preview/magic-items-C24-PROPOSAL.json --proposal animals=.claude-pr/m2-builder29/animals-C16-PROPOSAL.json --proposal spell-descriptions=.claude-pr/m2-builder29/spell-descriptions-C16-PROPOSAL.json
```

Pass condition: exit 0, `"spans_pinned": true`, and no `span_search_problems`. The candidate is the packet's `candidate/`, the default.

**4. Full run (after the dry run passes).** The same command without `--dry`. It writes the git-ignored `preview/` and `reports/c29-preview.json`, both write-once. The full run made on 31 Dec wrote no `reports/c29-preview.json`: see "Supplement". Then run the delta on that preview, which writes `reports/c29-delta.json`:

```
venv\Scripts\python.exe -I review-15d-m2/native-c29/delta_check.py
```

Pass condition: `all checks passed`.

## Supplement: the native run and the selection check (`verify_c29_report.py`)

**What Codex ran.** Builder `fde96363…` ran on `sandbox-c29` at `ec968d34`. The `--dry` and full native runs completed, and `assert_control`, `assert_preserved`, `assert_older` and `assert_native` passed. It wrote the raw report `preview/c29-preview.unasserted.json` (`85ba0d75…`) and the preview `c77e8374…`. The independent delta passed (`reports/c29-delta.json` `0988c66a…`). The run stopped at `assert_selection`, so **the builder's asserted `reports/c29-preview.json` does not exist and is not claimed.** The builder, raw report, preview, proposals and delta are unchanged, and the 95-minute native build is not rerun.

**Why `assert_selection` failed, and why that is not a C29 defect.**
* `ec968d34` commits recorded C28, with C27 superseded in `oracle.py` `b756e558…`.
* Its committed adapter is still C27's: `capability.py` `a048694a…` has `CERTIFIED_RELEASE` = C27's projection `25e1654b-…`. So the REV adapter refuses both C28 (`23788f18-…`) and the preview with `incompatible_certification` on all 25 of its operations.
* Three lines of `assert_selection` state that C28 is certified, and those three fail. The adapter that certifies C28 is the uncommitted M2 working-tree adapter.

**What the verifier proves.** It reads no store and no private input.

* **A. The raw report, as run on the REV adapter:**
  * Integrity: the builder, raw report, preview and the four C29 proposals; the delta report and `delta_check.py`; the `sandbox-c29` tree `95ad3a65…` and the sandbox proof; committed oracles; the selector files, which equal both the report and REV's blobs; store pins compared as strings only; the source renders; the batch derivation; the sweep; the lifts.
  * The builder's own functions are re-run: `assert_control`, `assert_preserved`, `assert_older` and `assert_native`, plus the final checks (sandbox, pins, oracles and selectors unchanged by the run; schema 41).
  * Every `assert_selection` line except the three certification lines is asserted as written. In their place, the verifier states the raw certification as it is:
    * it recomputes the committed C27 oracle's projection, which equals the REV adapter's `CERTIFIED_RELEASE` (`25e1654b`);
    * C27 certifies 24 operations plus `contest` `missing_authority` without S1, and 25/25 with S1. The code asserts only "no `incompatible_certification`"; the exact counts are in the supplement;
    * C28 and the preview are each refused 25/25.
  * **Nothing here claims the REV adapter certifies C28.**
* **B. The original `selection()` and `assert_selection`, unchanged, on the M2 snapshot:**
  * They run in a child process whose package is the snapshot, with the tree pinned at `d23b7d01…`.
  * The pinned preview is loaded, not rebuilt.
  * The supplement additionally asserts:
    * C28 certifies 45 operations; `contest` is `missing_authority` without S1 and certified with the Owner-accepted S1 (`c232a786…`), 46/46;
    * the preview is refused `incompatible_certification` 46/46, with or without S1. So C28 vs C29 is blocked: C29 cannot be selected under the adapter certified for C28;
    * no governing set or fingerprint moved;
    * readers, the 257 records, qualifiers [28, 28] and applicability all equal the raw report.
  * The live test helpers it imports (`tests/__init__.py`, `tests/services/__init__.py`, `tests/services/dnd5e_state/__init__.py`, `builders.py`) must equal REV's blobs.
* **Output.** The unasserted supplement goes to `.claude-pr/m2-builder29/supplement/`. Only after every assertion passes is the write-once `reports/c29-supplement-<raw12>.json` written. It is labelled SUPPLEMENT: it is not the builder's asserted report, not a recording and not an acceptance.

**The snapshot recipe** (`selection_snapshot.py`, stdlib). It is checked in here as a copy of the scratch script with the same logic, the sandbox module read from this directory, and the overlay, tree and capability digests pinned so that `build` fails on any other overlay or result:

```
snapshot = export(ec968d34) + adapter-m2-overlay.json + schema41.patch
```

* **Overlay** `b9952bc3…`: 89 files (55 modified, 34 added, none deleted), captured byte-exact from Codex's selection diagnostic copy `.claude-pr/m2-scratch/selection29-local` (the adapter as Codex reviewed it).
  * The overlay excludes the three schema files, which the patch supplies, and Codex's `diagnostic.json`.
  * Eight overlay files are CRLF, as Codex ran them.
* **Snapshot:** 520 files; 92 differ from REV (the overlay plus the three schema-41 files, at the sandbox's pins); capability `addf274f…`; tree `d23b7d01…`.
* **Drift:** the live working tree has since moved past the overlay. By the last check, 6 adapter files differed (`adapter.py`, `attacks.py`, `checks.py`, `damage.py`, `encounters.py`, `fiend.py`), and the count was still rising. `capability.py` is unchanged.
  * So the snapshot is evidence for the adapter as diagnosed, **not for the live tree or any future commit.**
  * A recording must re-run selection on its own landed head.

```
venv\Scripts\python.exe -I review-15d-m2/native-c29/selection_snapshot.py build .claude-pr/m2-builder29/adapter-m2-overlay.json SNAPSHOT_SRC
venv\Scripts\python.exe -I review-15d-m2/native-c29/selection_snapshot.py check .claude-pr/m2-builder29/adapter-m2-overlay.json SNAPSHOT_SRC
venv\Scripts\python.exe -I review-15d-m2/native-c29/verify_c29_report.py --sandbox SANDBOX_SRC --snapshot SNAPSHOT_SRC --candidate-dir review-15d-m2/native-c29/candidate --proposal monsters=review-15d-m1/native-c27/preview/monsters-C27-PROPOSAL.json --proposal magic-items=review-15d-m1/native-c24/preview/magic-items-C24-PROPOSAL.json --proposal animals=.claude-pr/m2-builder29/animals-C16-PROPOSAL.json --proposal spell-descriptions=.claude-pr/m2-builder29/spell-descriptions-C16-PROPOSAL.json
```

`SNAPSHOT_SRC` must be an empty or new directory. `build` and `check` must print `tree_sha256` `d23b7d01…`, and the verifier must print `ALL SUPPLEMENT PROOFS PASSED`. The verifier is unchanged, so it reads the overlay only at its pinned path, `.claude-pr/m2-builder29/adapter-m2-overlay.json` (`b9952bc3…`). Supply it there. `capture SOURCE OVERLAY` re-derives an overlay from a copy of the adapter, but Codex's diagnostic copy is the only source that yields `b9952bc3…`.

**Evidence, 31 Dec:**

| Check | Result |
| --- | --- |
| `sandbox.py check sandbox-c29` | identical to a fresh build, tree `95ad3a65…` |
| `selection_snapshot.py check` (scratch copy, then the checked-in copy `54e4876c…`) | both identical to a fresh build: 520 files, 92 differing from `REV`, tree `d23b7d01…`, capability `addf274f…` |
| Verifier, child only (`--selection-only`) | `ORIGINAL assert_selection PASSED` |
| Verifier, full | `ALL SUPPLEMENT PROOFS PASSED` in 492 s (integrity 87 s, REV certification 160 s) |
| Supplement | `reports/c29-supplement-85ba0d75f50e.json` `69c741f4322427c5c67b19dabd265f9ad178c8f40ceef65c9e502da3d54707e1` |
| Lint | Black, Ruff and mypy `--strict` (`--follow-imports=silent`) clean on the verifier and the snapshot script |

The first full attempt failed on a bug in the verifier's own snapshot-versus-REV comparison: empty `__init__.py` blobs were read as differing. It now compares against the builder's `_head_tree()`. No assertion was loosened.

**Authority boundaries.**
* The raw report is the REV adapter's evidence (C27 certified).
* The snapshot's selection is evidence about **uncommitted** M2 code as Codex diagnosed it.
* Neither is the builder's asserted report, a recording, an approval or a selection change.
* Before a C29 recording, someone must still:
  * land the M2 adapter and schema 41 together on a commit, and re-run selection there, including `UNMINTED_SCHEMA_VERSION` → `-42` and the controls;
  * obtain Codex/Owner approval;
  * build the recording guard (the C28 precedent with 3 sandbox pins instead of 6, plus this supplement as a third report).

## Dependencies after check-in

* **Code** the builder, the delta and `sandbox.py` run is tracked and LF:
  * `common.py` and `excise.py`;
  * `tests/services/dnd5e_state/builders.py`;
  * `../native-c28/delta_check.py`;
  * the C27 and C28 candidates;
  * `REV`'s committed blobs.

  Nothing is imported from `.claude-pr/`. No clean-checkout run has been made.
* **The verifier** additionally reads the snapshot (rebuilt by `selection_snapshot.py`) and, at its pinned path, `.claude-pr/m2-builder29/adapter-m2-overlay.json`. It writes its unasserted copy to `.claude-pr/m2-builder29/supplement/`.
* **Data** that stays local, each pinned by digest:
  * the four renders above;
  * `adapter-m2-overlay.json` (`b9952bc3…`, about 4 MB), which Codex retains privately as a **required supplied input**, like the renders. It is not in git, and it is the one snapshot input that cannot be rebuilt from git.

  `--offline` alone writes `.claude-pr/m2-builder29/offline/`.

## Not carried over from C28

* **The `{family}_dropped` needle.** It cannot hold when a second grant remains, and 52 headers carry two. C29 uses the exact drop controls instead.
* **Selection by `component_schema_id` alone.** That measure ignores qualifiers. C29 asserts the record set and that qualifiers and applicability are unchanged.
