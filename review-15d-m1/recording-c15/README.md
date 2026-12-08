# CRD Issue 15d (#231): C15 successor recording and recertification

## In plain words

On 8 December 2026 Codex approved C15 for recording. **Codex is the approver, not the Owner.** Codex acted under the Owner's standing delegation (*"You can approve future recordings of verified SRD data."*, the Owner's own words of 2026-12-07). This folder records that approval and what was done under it:

- C15 types who may take a level in a new class: each class's Primary Ability (12 `class_primary_ability` facts, one per class `core_traits`) and the Multiclassing rule (one `multiclass_prerequisite`: at least 13 in the primary ability of the new class and of the current classes). The data format moves from schema 26 to schema 27.
- Every game operation was checked again against the new file. No governing set or fingerprint moved, as the approved packet predicted.
- Nothing reads the new facts yet, so no behaviour changed (`recert/behaviour-matrix.json`).

The previous file (C14) is kept exactly as it was and is no longer selected. Publication and activation are separate from recording.

## Approval

`codex-approval-2026-12-08.md` (`8a91e6b9…702a`) and `codex-approval.json` hold:

- Codex's exact approval sentence and the Owner's delegation sentence, each quoted;
- the approved commit `7fa8d956` (on `crd-15d/multiclass-prerequisites`; its later commit `39a217bc` is outside the approval);
- the exact identities;
- what the approval permits and does not permit.

Before the receipt was written, the approval was checked against the committed packet: preview `831dd70c…deb1`, schema 27, builder `16eb65ce…eb35` equal to the report's `builder_sha256`, the delta report naming the same preview, `c15.json` equal to its pin.

The candidate's source readings stay undecided: how a printed "or" row meets the rule (kept as `any_of`; the preview's `or_reading` cases), "and" rows as `all_of`, and the scope of "current classes".

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c15.json`. Codex ran it (started 10:04:21 UTC) with the private inputs copied into the git-ignored `../native-c15/preview/`, after verifying every pin.

- **Real file:** SHA-256 `f7e14a750e78110f67ae6a9eab98c1d679afb13077ee6d64a904bee1b0d53595`, 45,600,936 bytes, recorded `2026-12-08T10:04:21Z`. The file on disk hashes to the value in `recorded-followup.json`. The preview's digest `831dd70c…` stays the simulation's.
- **Built on:** the C14 successor `dfbf56ea…015e`, unchanged and now superseded by digest.
- **Method:** the packet builder's `chain`, run with real evidence. Nothing was rebuilt. In anchor order, `classes` then `character-creation-foundations` were excised against the proposals they were last accepted from (classes from C13, `99c61983…aff8`; Foundations from C14, `57d5c7a3…1191`), and their approved C15 proposals (`52e9acde…dbe7`, `4aadfa18…11cf`) accepted natively. Reviewer `Codex (under Owner delegation)`. The lift `5d-lift-schema-26-to-27` is recorded after C14's lifts.
- **Identities equal to the approved packet:** oracle `817e97bf…04d6`, projection `82d3eacc-a0b8-5110-98eb-d747789e942b`, payload `c0abb944…d1d0`, schema 27 `66c262b0…bf9c`.
- **Only difference from the reviewed SIMULATED preview:** acceptance evidence (`reviewer`, `accepted_at`, `rule`) on the two batches: 2 batch rules, 1,180 record rows, 47 review-unit rows. No SIMULATION residue.
- **The 22 untouched batches:** their batch, record, review-unit and anchor rows equal C14's, in order.
- **Native checks:** `validate_candidate` 0 findings; persist → reconstruct → re-identify clean; the read-only publication gate passes in a private store copy.
- **Result:** `recorded-followup.json`.

The script is write-once. A rerun rebuilds the file from its recorded time and must match byte for byte:

```
python review-15d-m1/recording-c15/record_successor.py --inputs <dir> --classes <file> --foundations <file>
```

**Carried from the packet, not rerun** (the representation and projection payload equal the packet's): the sixteen malformed-input refusals, the schema-26 refusals, the entry cases, the cross-oracle refusals, the replay control, the preservation proof, the older-schema proofs, the source sweep, and the independent `c15-delta.json`.

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C14's digest, so C15 is the release's only claimant. `MANIFEST.in` and `pyproject.toml` exclude C14 from distributions and ship C15. `CERTIFIED_RELEASE` moves to `82d3eacc-…`.

## Recertification

### Governing components

`recert/governing_components.py` → `recert/governing-components.json`:

- **23 executable operations.** No governing set moved, and every fingerprint equals its pin. The script asserts this.
- **Versions.** Manifest `15b-manifest-10` and adapter `15b-d20-10` stay.
- **Components changed:** exactly the 13 the packet names. Their 13 record template digests move (12 classes and `character_creation.multiclassing`, no creature); the other 1,834 keep theirs.
- **`contest`** is governed by the Owner-adopted S1 component, applied in memory. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`): every operation certifies on C15; C14 and earlier refuse every operation with `incompatible_certification`, and C14 with S1 also refuses the contest; only those 13 templates are stale from C14.

### Behaviour, C14 against C15

`recert/behaviour_matrix.py` → `recert/behaviour-matrix.json`:

| Check | C14 | C15 |
| --- | --- | --- |
| New-family facts | none | 13, equal to the approved packet's |
| Every other fact on the 12 classes, their 12 multiclass grant records and Multiclassing | — | identical |
| `hit_point_rules` | — | equal |
| The 27 Hit Point cases (23 sheets, 4 revisions) | as recorded in `../recording-c14/recert/` | identical outcome for every case |
| Modules under `src/` outside ingestion naming the new fact types | — | none |

No runtime or mapper reader of these facts is added.

## Source-to-play inventory

Regenerated with `scripts/srd_inventory.py generate`; linked proofs re-bound with `inventory/rebind.py`.

- **What changed:** the header binding (file, digest, projection, schema 27); 13 component rows gain their new family and a new digest; `character_creation.multiclassing/prerequisites` moves `prose_bound` → `mixed`.
- **What did not change:** 5,803 rows, none added or retired. Dispositions stay 5,801 `open` and 2 `guarded_refusal`.
- **Re-bound proofs:** all 31 linked tests pass on this head; the two guarded refusals' proofs are re-bound to the new projection.
- **Check:** `check --baseline origin/main` exits 0.
- **Stale-input control** (`inventory/stale_control.py HEAD`): the C14-bound inventory is refused against C15 with 33 errors: 4 header fields, 2 proofs not bound to the current projection, and 13 stale digests, 13 stale fact lists and 1 stale handling.

## Checks

Focused selection, publication and certification tests: see the commit and PR record. Full pull-request checks, CI, publication and activation are Codex's.

## Boundary

Recording installs local repository authority only. S1 is not recorded. Shared-runtime publication and activation are separate. #231 stays open, and gameplay credit stays subject to its proof and playtest requirements.

Still open: a product path that checks multiclass entry; how a printed "or" row qualifies (a source reading, not decided); the earlier D2 to D5 items; every other AC2 field.
