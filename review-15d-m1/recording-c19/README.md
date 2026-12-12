# CRD Issue 15d (#231): C19 recording, selection and recertification

## Status

**Recorded, selected and recertified on 12 December 2026 (UTC), with the commit not pushed.** Publication proof, runtime-fixture migration, the inventory and the remaining CI are coordinated by Codex with peers, and none of them is done here.

### Approval

Codex gave this approval under the Owner's delegation; it is quoted exactly in `codex-approval-2026-12-11.md`, with its SHA-256 `54862b41…` in `codex-approval.json`:

> I approve C19 at commit 0087018d5bb8e7632cd5b1d1ebff9a12bf641328 for recording under schema 31 with preview SHA-256 d8415e0e4d78a98b307ae07fb0462eee8a19c0de437380f95371d84d44bf57a1.

### Recorded

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c19.json`, SHA-256 `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7` |
| Oracle identity | `245a05a4…0007` |
| Schema | `5d-representation-schema-31`, lift `5d-lift-schema-30-to-31` |
| Projection | `4b8a3123-4f46-55f8-9692-fa6e31a940ae`, payload hash `b3e751bf…a173` |
| Comparison with the preview (`record.out.txt`) | Only evidence fields differ: 3 batch rules, 1,325 record rows and 76 review-unit rows, all in the touched batches |
| Untouched batches | All 21 equal C18 |
| Native checks | `validate_candidate` found nothing, the reconstruction is byte-identical, the re-identified projection matches, and the publication gate passed on a private store copy |
| Verify rerun (`verify-rerun/`) | Byte-identical, same results. It wrote only `recorded-followup.verify.json` |

### Selection

- `oracle.py` supersedes C18 `970426d2…`.
- `CERTIFIED_RELEASE` names `4b8a3123…`.
- `MANIFEST.in` and `pyproject.toml` ship C19 and exclude C18.
- `oracles/README.md` is updated.

### Recertification

Run on the real head (`recert/run.out.txt`, `recert/governing-components.json`):

- **Moved operations:** exactly `knockout_recovery`, `rest` and `stable_recovery`, as expected. Their pins are now:
  - `knockout_recovery` and `stable_recovery`: `a5d3c3c9…`
  - `rest`: `8b02095b…`

  The first run (`recert/run1.out.txt`) refused, asking for the re-pin.
- **Changed components:** 14.
- **Moved record templates:** 7, namely:
  - `character_origins.elf` and `character_origins.human`;
  - `classes.barbarian.rage` and `classes.barbarian.unarmored_defense`;
  - `glossary.long_rest` and `glossary.short_rest`;
  - `play.d20_tests`.

**Manifest version:** kept at `15b-manifest-12` and `15b-d20-16`. This follows the C12 precedent. The versions were introduced on this unpublished branch (`origin/main` has `-11` and `-15`), so no published fingerprint moved under them.

**Behaviour matrix** (`recert/matrix.out.txt` and `recert/behaviour-matrix.json`):

- The added facts equal the candidate's, and none was removed.
- New-family facts went from 0 to 14.
- Only the three moved operations read a changed component.
- `c19_variant` equals the recorded facts.

### Guard fixes made against valid evidence

The user authorized these changes. Each has a test in `tests/test_guard.py`.

1. **Sentence pattern.** `VERB` now also accepts Codex's first-person wording, `I approve C19`.
2. **Approved reports.** The packet and delta reports are now read from the approved commit (`guard.committed_bytes`), not from disk. A peer's native rerun had deleted `../native-c19/reports/c19-preview.json` from the working tree. That file is still deleted there, and `git checkout 0087018d -- review-15d-m1/native-c19/reports/c19-preview.json` restores it. The builder, `delta_check.py` and `candidate-c19/c19.json` are still bound on disk, at the commit and by digest.
3. **Behaviour-matrix readers.** `READERS` now includes `services/dnd5e_state/validation.py`, the sheet's base Armor Class choice committed in `5258a21a` (#231) after preparation.

### Incident

The first recording attempt refused: `candidate-c19/c19.json` differed from its approved digest. A peer had edited the candidate's prose after approval. The peer reverted the edit; the correction remains in history as `85acfb46` and goes to Codex separately. The recording then ran on the approved bytes.

### Not run here

The full suite, pip-audit, the inventory regeneration, the publication proof, CI and Codex review were not run. The focused diagnostics (`scripts/run_focused_tests.py`) are not acceptance evidence.

## Preparation record (11 December 2026)

Everything below describes the tooling as it was prepared before approval. The step lists remain accurate, apart from the guard fixes listed above.

Claude Code built this tooling on 11 December 2026, while the C19 native proof was still running. The C19 packet (`../native-c19/`) was still being edited by a peer at that point: the builder was uncommitted, `delta_check.py` was untracked, and `reports/` did not exist. So no packet digest is written into the code. Every one of them is an input taken from the approval.

Codex is the approver, not the Owner. Codex acts under the Owner's standing delegation: *"You can approve future recordings of verified SRD data."* (the Owner's own words of 2026-12-07, `../recording-c14/owner-acceptance-2026-12-07.md`).

## What is here

| File | Role |
|---|---|
| `guard.py` | Standard library only. Fails closed on the approval, the receipt, the commit binding, the packet and delta reports, and write-once. It raises `Refused`, which is a `SystemExit`; it does not use `assert`, so `-O` cannot weaken it. |
| `record_successor.py` | The C18 recorder adapted to C19's three batches (`checks-actions-rests`, `character-origins-feats`, `classes`), on the exact recorded C18 (`970426d2…`, schema 30) with the 30 → 31 lift. |
| `recert/governing_components.py` | Compares C19 with C18 per executable operation. Writes the evidence first, then refuses unless it agrees with the approved packet and the manifest is re-pinned. |
| `recert/behaviour_matrix.py` | Diffs the facts on the touched records against the candidate, lists the delivered readers (expected `READERS`: `defense.py`, `rage.py` and `rest.py`), lists the operations that read a changed component, and checks that the diagnostic `c19_variant` equals the recorded facts. |
| `tests/test_guard.py` | 74 synthetic cases covering `guard.py`, the pure `compare` and `untouched_equal_prior`, the recert `problems()` checks, and a no-approval run of `main()`. Nothing real is read or written. |

**Never executed.** No genuine approval exists yet, so everything in `main()` after `load_approval` has never run on real inputs: the commit binding on this repository, the builder import, `construct`, the native checks, and both recert `main()`s. Their first run is the real one.

## Fail-closed order (`record_successor.py`)

1. **The approval copy and its receipt** (`guard.load_approval`). Both must be in this folder.
   - The approver must be `Codex (under Owner delegation)` with `approver_is_owner: false`.
   - The receipt must quote exactly two things, in order: the delegation, then the acceptance sentence.
   - Codex's wording changed with every recording from C15 to C18, so `guard.check_sentence` does not require one fixed form. It checks what the sentence must say:
     - it begins `Codex ACCEPTS|accepts|approves C19`;
     - it says `for recording` and `schema 31`;
     - it contains no `not`, `reject…`, `refus…`, `unless` or `except`;
     - it names exactly one 64-hex digest, the approved preview, and exactly one 40-hex commit, the approved commit.

     If Codex's real sentence omits the commit, ask Codex to name it. Do not edit the quotation.
   - The receipt's SHA-256 must equal the copy's.
   - Every digest and commit in the copy must be stated in the receipt.
   - A missing approval refuses here, before the builder is imported and before any private input is read.
2. **Branch and commit binding** (`guard.bind_to_commit`).
   - The current branch must be the copy's `recording_branch`.
   - The approved commit must be in this branch's history.
   - Five files must match their approved digests and be byte-identical at that commit and on disk: the builder, `delta_check.py`, `reports/c19-preview.json`, `reports/c19-delta.json` and `candidate-c19/c19.json`. A peer edit made after approval refuses.
3. **The builder's predecessor constants** (`guard.check_packet`).
   - Recorded C18's digest, oracle identity and projection, the three accepted proposals, schema 31 and the lift are checked against the packet and the copy.
   - The packet must not have run with uncommitted `src/afterworlds/ingestion/` code, and its checkout head must be an ancestor of the approved commit.
   - The delta report must name the preview and C18.
   - The acceptance rows to re-issue come from the packet's preservation proof.
4. **Then the pins:** the private store and leaves, the three accepted proposals, the preview and the three rendered C19 proposals.
5. **Write-once recording.** The file is opened with `xb`. An existing successor switches to verify mode and must be byte-identical. The record run's follow-up is created once, and a verify run writes only `verify-rerun/`.

**Additions over C18.** The recorder refuses if the packet ran with uncommitted `src/afterworlds/ingestion/` code, or if the packet's checkout head is not an ancestor of the approved commit. The builder itself records dirty paths without asserting on them.

**Recovery (inherited from C18).** The native checks run after the successor is written. If one fails, an unvalidated successor is left in the oracle directory and there is no `recorded-followup.json`. A rerun would enter verify mode and still never create the follow-up. To recover:

1. Confirm the file is untracked.
2. Delete it.
3. Fix the cause and rerun in record mode.

## Follow-up, in order, once Codex explicitly approves the final native packet

1. **Write the receipt and its machine copy from Codex's actual words.** Never use a template or a paraphrase.
   - `codex-approval-YYYY-MM-DD.md` quotes, as `> ` lines and in this order, only the Owner's delegation and Codex's sentence. It also states every digest in the copy.
   - `codex-approval.json` has these keys (see `guard.REQUIRED`):
     - `approver`, `approver_is_owner`, `approval_sentence`, `owner_delegation` and `approved_on`;
     - `receipt` (repository-relative), `receipt_sha256`, `approved_commit`, `approved_branch` and `recording_branch`;
     - `approved_packet_report_sha256`, `approved_delta_report_sha256`, `approved_builder_sha256`, `approved_delta_check_sha256`, `c19_sha256` and `reviewed_preview_sha256`;
     - `proposals` and `replaced_proposals`, each as `{batch: {rendered_sha256, proposal_identity}}` in the order `checks-actions-rests`, `character-origins-feats`, `classes`;
     - `schema`, `lift`, `oracle_identity`, `projection` and `projection_payload_hash`;
     - `prior_oracle`, `prior_oracle_sha256` (`970426d2…`) and `successor_oracle`;
     - the `permits`, `does_not_permit` and `boundary` text, as in `../recording-c18/codex-approval.json`.

   If Codex's approval includes an addendum (as C18's elapsed-time addendum did), pin it in `record_successor.py` before running.
2. **Run the recorder** from the repository root with the builder's own private inputs:

   ```text
   venv/Scripts/python.exe review-15d-m1/recording-c19/record_successor.py \
     --approval review-15d-m1/recording-c19/codex-approval.json \
     --preview review-15d-m1/native-c19/preview --inputs PRIVATE_DIR \
     --rests CHECKS_ACTIONS_RESTS_PROPOSAL --origins ORIGINS_C13_PROPOSAL \
     --classes CLASSES_C18_PROPOSAL
   ```

   Keep its output as `record.out.txt`, then rerun it once for `verify-rerun/`.
3. **Selection** (not done here). In `oracle.py`, add C18's `970426d2…` to `SUPERSEDED_ORACLE_SHA256`. Name the C19 projection in `capability.py` `CERTIFIED_RELEASE`. Then update `MANIFEST.in` and `pyproject.toml` (ship C19, exclude C18) and `oracles/README.md`.
4. **Recertification.** Run `recert/governing_components.py`. It writes `governing-components.json` first.
   - Re-pin every operation listed in `pins_differing_from_evidence` from its `fingerprint`. `rage` and `rest` are expected to move.
   - Decide the manifest version. Precedent: C11 bumped it when a published fingerprint moved, and C12 kept it for a version that had not been published. Report that decision.
   - Rerun until it passes.
   - Then run `recert/behaviour_matrix.py`.
5. **Tests.**
   - Move `test_certification.py`, `test_oracle_succession.py` and `test_committed_accepted_authority.py` onto C19, with C18 superseded.
   - Retire `c19_variant` in `tests/pipeline/rpg/test_rage_combat.py` and `test_rage_election_sequence.py` in favour of the recorded store. Do this only after `behaviour_matrix.py` has passed, because it reads the variant.
6. **Inventory.** Run `scripts/srd_inventory.py generate`, then rebind (`../recording-c16/inventory/rebind.py`), `check --baseline origin/main`, and the stale control (`../recording-c16/inventory/stale_control.py`).
7. Write the recording README and run the gates on the final head. Run the focused diagnostics with `scripts/run_focused_tests.py`; they are not acceptance evidence.

## Boundary

The recording, selection and recertification are committed locally and not pushed. No publication or activation exists for C19. Nothing was written to `native-c19/`, to `candidate-c19/` or to the inventory.
