# CRD Issue 15d (#231): C16 successor recording and recertification

## In plain words

On 8 December 2026 Codex approved C16 for recording. **Codex is the approver, not the Owner.** Codex acted under the Owner's standing delegation (*"You can approve future recordings of verified SRD data."*, the Owner's own words of 2026-12-07). This folder records that approval and what was done under it:

- C16 types the XP each creature's stat block prints: 336 `creature_experience_points {experience_points, in_lair}` facts, one per creature profile, in four batches (`spell-descriptions` 4, `magic-items` 2, `animals` 95, `monsters` 235). The data format moves from schema 27 to schema 28.
- Every game operation was checked again against the new file. No governing set or fingerprint moved, as the approved packet predicted. Every creature's template digest moved, because each profile gained one fact, and no other record's did.
- Nothing reads the new facts yet, so no behaviour changed (`recert/behaviour-matrix.json`).

The previous file (C15) is kept exactly as it was and is no longer selected. Publication and activation are separate from recording.

## Approval

`codex-approval-2026-12-08.md` (`41373651…b97f`) and `codex-approval.json` hold:

- Codex's exact approval sentence and the Owner's delegation sentence, each quoted;
- the approved commit `d51179ea` (on `crd-15d/creature-xp-preview`; its later commit `263f4bb6` is outside the approval);
- the exact identities;
- the Archmage addendum, carried by digest;
- what the approval permits and does not permit.

Before the receipt was written, these were checked in this checkout against the committed packet: `c16.json` `98a0be63…2e9e`, builder `ff49936f…240f` equal to the report's `builder_sha256`, `delta_check.py` `2a0086bc…9708`, `stage_c11_proposals.py` `503d955f…35e9`, packet report `ec644eec…92e0` and delta report `e5629736…0036` both naming preview `28ab5f74…228f`, schema 28 `bc74d62b…432d`, addendum `98fe27b7…b258`, and the base, recorded C15, `f7e14a75…3595`. The recording branch is `d51179ea` plus only the C15 audit fix `7b431e10` (one test file).

Codex reported that it checked the native preview pin, an independent 336-profile inventory and the delta. Those are Codex's checks and are not repeated here.

## What the recording carries

- **Archmage.** The stat block prints 8,000 XP, and that is the payout (`../native-c16/ARCHMAGE-XP-ADDENDUM.md`). The CR/XP table's CR 12 cell prints 8,400. Both printed values are kept; the fact types 8,000. The frozen "undecided" text inside `c16.json` is superseded by the addendum, not edited.
- **In lair.** 27 stat blocks print an in-lair XP. Both printed values are typed. SRD 5.2.1 defines no lair, and nothing here decides when a creature is in one.

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c16.json`. Codex ran it (started 13:04:37 UTC), reading the reviewed preview and the private inputs in place and read-only, after the recorder verified every pin. The recorder is unchanged from `b1e687aa`.

- **Real file:** SHA-256 `6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5`, 45,961,001 bytes, recorded `2026-12-08T13:04:37Z`. The file on disk hashes to the value in `recorded-followup.json` (`8384701f…4d0d`). The preview's digest `28ab5f74…` stays the simulation's.
- **Built on:** the C15 successor `f7e14a75…3595`, unchanged and now superseded by digest.
- **Method:** the packet builder's `chain`, run with real evidence. Nothing was rebuilt. In anchor order, each of the four batches was excised against the proposal it was last accepted from (three from C11, `monsters` from C12), and its approved C16 proposal accepted natively: `spell-descriptions` `421092fa…8a3a`, `magic-items` `9ac01e7d…9dde`, `animals` `5cd4afd2…807b`, `monsters` `fef7951e…1b85`. Reviewer `Codex (under Owner delegation)`. The lift `5d-lift-schema-27-to-28` is recorded after C15's lifts.
- **Identities equal to the approved packet:** oracle `7a305841…d37a`, projection `ef142713-f553-5673-8cc7-8317c0947081`, payload `02cecf77…62f1`, schema 28 `bc74d62b…432d`.
- **Only difference from the reviewed SIMULATED preview:** acceptance evidence (`reviewer`, `accepted_at`, `rule`) on the four batches: 4 batch rules, 7,364 record rows, 1,121 review-unit rows. No SIMULATION residue.
- **The 20 untouched batches:** their batch, record, review-unit and anchor rows equal C15's, in order.
- **Native checks:** `validate_candidate` 0 findings; persist → reconstruct → re-identify clean; the read-only publication gate passes in a private store copy.
- **After the run:** C15, G1 and the predecessor are byte-identical to their pins (`f7e14a75…`, `2ccbaeba…`, `def7caa1…`).
- **Result:** `recorded-followup.json`, as written by the recorder.

The script is write-once. A rerun rebuilds the file from its recorded time and must match byte for byte; a verify run writes `verify-rerun/recorded-followup.verify.json` and never overwrites the follow-up:

```
python review-15d-m1/recording-c16/record_successor.py \
  --preview <reviewed native-c16/preview> --inputs <private inputs> \
  --proposals <preview>/inputs/proposals <C12 native preview>
```

**Carried from the packet, not rerun** (the representation and projection payload equal the packet's): the malformed-input refusals, the schema-27 refusals, the reward cases, the cross-oracle refusals, the replay control, the preservation proof, the older-schema proofs, the source sweep, and the independent `c16-delta.json`.

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C15's digest, so C16 is the release's only claimant. `MANIFEST.in` and `pyproject.toml` exclude C15 from distributions and ship C16. `CERTIFIED_RELEASE` moves to `ef142713-…`.

## Recertification

### Governing components

`recert/governing_components.py` → `recert/governing-components.json` (`2b6f8294…504d`):

- **23 executable operations.** No governing set moved, and every fingerprint equals its pin. The script asserts this.
- **Versions.** Manifest `15b-manifest-10` and adapter `15b-d20-10` stay.
- **Components changed:** 336, one on each creature record, the packet's count. Their 336 record template digests move, exactly the 336 creature templates; the other 1,511 records keep theirs.
- **`contest`** is governed by the Owner-adopted S1 component, applied in memory. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`): every operation certifies on C16; C15 and earlier refuse every operation with `incompatible_certification`, and C15 with S1 also refuses the contest; exactly the 336 creature templates are stale from C15. The tests that assumed creature digests hold on the selected release (C12 from C11, C15 from C14) now compare against the superseded C15, where that still holds.

### Behaviour, C15 against C16

`recert/behaviour_matrix.py` → `recert/behaviour-matrix.json` (`0cc3a231…50cd`):

| Check | C15 | C16 |
| --- | --- | --- |
| New-family facts | none | 336, equal to the reviewed candidate `c16.json` |
| Every other fact on the 1,005 components of the 336 creature records | — | identical |
| Modules under `src/` outside ingestion naming the new fact type | — | none |

No runtime or mapper reader of these facts is added.

### Nested-field audit

The schema-27 witnesses from `7b431e10` (`ClassPrimaryAbilityFact.all_of` and `.any_of`, the Rogue's and Fighter's `core_traits`) are kept, now read from C16. Schema 28 adds no tuple field (`experience_points` is an integer and `in_lair` a nullable integer), so the audited list needs no new entry; the inventory test passes on C16.

## Source-to-play inventory

Regenerated with `scripts/srd_inventory.py generate`; linked proofs re-bound with `inventory/rebind.py`.

- **What changed:** the header binding (file, digest, projection, schema 28); 336 creature component rows gain `creature_experience_points` and a new digest. No handling moved.
- **What did not change:** 5,803 rows, none added or retired. Dispositions stay 5,801 `open` and 2 `guarded_refusal`.
- **Re-bound proofs:** all 31 linked tests pass on this head; the two guarded refusals' proofs (neither on a moved row) are re-bound to the new projection.
- **Check:** `check --baseline origin/main` exits 0.
- **Stale-input control** (`inventory/stale_control.py HEAD`, run when `HEAD` was `fb6fa033`; rerun with `fb6fa033`): the C15-bound inventory is refused against C16 with 678 errors: 4 header fields, 2 proofs not bound to the current projection, 336 stale digests and 336 stale fact lists.

## Checks

Focused diagnostics only (coverage off, run on the tree committed as `336f7428`; its `src/` and `tests/` are unchanged since): Black, Ruff and mypy (`src/`) clean. Passed: `test_certification.py` 197; Initiative roster, inventory, sunlight, sheet legality and sheet revision 122; authority seams (nested audit) 829; both packaging tests 3 (wheel and sdist ship C16, not C15); schema-28 facts, accepted inputs, publication, committed authority, oracle and succession 516. On `3700eaa3` (same `src/` and `tests/`): the movement tests outside `tests/api` 178; the rest of `tests/pipeline/rpg` and `tests/services/dnd5e_state` 1,377 passed, with 2 failures and 3 errors all in `test_lease_recovery.py`, whose child processes import the shared interpreter's `afterworlds` from another checkout (`No module named 'afterworlds.services.dnd5e_state'`). Those are environmental, not C16 results, and are not counted as passed. No C15 creature template digest is stored anywhere in the repository (Wolf, Adult Red Dragon and Archmage checked). detect-secrets 1.5.0 passes on every file changed since the C15 recording (`51ebf3d4`); pre-commit is not installed in this checkout, so the baseline was updated with `merge_secrets_baseline.py`. Not run here: the full suite with coverage, `pip-audit`, `tests/api` (`httpx2` is missing from the shared interpreter), CI. Full pull-request checks, CI, publication and activation are Codex's.

## Boundary

Local repository authority only. No push, PR, merge, publication or activation. No reader of the new facts; nothing awards, divides or adds XP, and nothing decides "in lair". S1 is not recorded. #231 stays open, and gameplay credit stays subject to its proof and playtest requirements.
