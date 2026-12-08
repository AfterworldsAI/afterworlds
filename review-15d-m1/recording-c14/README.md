# CRD Issue 15d (#231): C14 successor recording and recertification

## In plain words

On 7 December 2026 the Owner accepted C14 for recording: *"Have Claude Code CLI record C14 at ee894b31 under schema 26 and recertify the affected behavior."* This folder records that acceptance and what was done under it:

- C14 adds the SRD's Character Advancement table: 20 facts, one per level 1 to 20, each giving the Experience Point total that reaches the level and its Proficiency Bonus. The data format moves from schema 25 to schema 26.
- Every game operation was checked again against the new file. No governing set or fingerprint moved, as the accepted packet predicted.
- Nothing reads the new rows yet, so no behaviour changed. The before-and-after comparison is in `recert/behaviour-matrix.json`.

The previous accepted file (C13) is kept exactly as it was and is no longer selected. Release deployment is separate from recording.

## Acceptance

`owner-acceptance-2026-12-07.md` (`e6220ee4…083c`) and `owner-acceptance.json` hold:

- the Owner's exact message;
- the accepted commit `ee894b31` (the reviewed head of `crd-15d/advancement-authority`);
- the exact identities;
- what the acceptance permits and does not permit.

The same message gives a standing permission for future recordings of verified SRD data. It widens nothing in this recording.

The accepted packet (`../native-c14/`, preview file `94154f5d…2f16`) was verified before recording and is reused unchanged. Accepting it also accepts the packet's two scope choices: the Game Master's XP award stays prose, and "level" is total character level.

**Provenance correction.** An earlier draft of the receipt quoted the Codex implementation handoff as the Owner's words. The successor recorded under that draft (`f1e0f53e…54ae`) carried the handoff's text in its acceptance rule. It was discarded before any commit, its run's logs are not evidence, and the successor was recorded again under the corrected receipt. The receipt states this.

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c14.json`:

- **Real file:** SHA-256 `dfbf56ea0e2c9b1f0f0240dae5bf069622f2c0e8bc8bdf9e6589158f082b015e`, 45,573,765 bytes, recorded `2026-12-08T02:56:22Z`. The preview's own digest `94154f5d…` stays the simulation's.
- **Built on:** the C13 successor `61dd5661…b433`. It is unchanged and is now superseded by digest.
- **Method:** the packet builder's `accept`, run with real evidence. Nothing was rebuilt.
  - The one touched batch, `character-creation-foundations`, is excised against the proposal C13 was recorded from (a pinned private copy, `e4ef239c…31ae`).
  - Its accepted C14 proposal (`019b8018…0a9e`, rendered `57d5c7a3…1191`) is then accepted with native `accept_proposal`.
  - The lift `5d-lift-schema-25-to-26` is recorded after C13's lifts.
- **Identities equal to the accepted packet:** oracle `a05cedfb…3210`, projection `0c04114b-1e10-5eca-807c-176a5e0c124a`, payload `a902c873…c867`, schema 26 `af15dc59…2948`.
- **Only difference from the reviewed SIMULATED preview:** acceptance evidence on the one batch: 1 batch rule, 152 record rows and 11 review-unit rows. No SIMULATION residue remains.
- **The 23 untouched batches:** their batch, record, review-unit and anchor rows equal C13's, in order.
- **Native checks on the recording:**
  - `validate_candidate` reports 0 findings;
  - persist → reconstruct → re-identify is clean;
  - its read-only publication gate passes in a private store copy.
- **Result:** `recorded-followup.json`.

The script is write-once. A rerun rebuilds the file from its recorded time and must match byte for byte:

```
python review-15d-m1/recording-c14/record_successor.py --inputs <private inputs> --proposal <Foundations C13 proposal>
```

**Carried from the packet, not rerun.** The recording's representation and projection payload equal the packet's, so these checks do not depend on the acceptance evidence:

- the eight malformed-input refusals;
- the cross-oracle refusals;
- the replay control;
- the preservation proof;
- the older-schema proofs;
- the source sweep;
- the advancement cases;
- the independent `c14-delta.json`.

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C13's digest, so C14 is the release's only claimant. `MANIFEST.in` and `pyproject.toml` exclude C13 from distributions and ship C14. `CERTIFIED_RELEASE` moves to `0c04114b-…`.

**The staged schema incompatibility is removed.** With the schema-26 code committed and schema-25 C13 still selected, the publication gate refused the selected release (`schema_mismatch`, `semantic_validation`; 13 failures in `test_accepted_release_publication.py`, recorded in `../native-c14/README.md`). Selecting the recorded schema-26 C14 removes it: C13 is skipped by digest and is never compared with the build's schema. The test run is listed under Checks.

## Recertification

### Governing components

`recert/governing_components.py` diffs every executable operation's governing components on the selected C14 against the superseded C13. Results are in `recert/governing-components.json`; output is in `recert/run.out.txt`.

- **23 executable operations.** No governing set moved, and every fingerprint equals its pin. The script asserts this.
- **Versions.** Manifest `15b-manifest-10` and adapter `15b-d20-10` stay: no fingerprint moved and adapter code is unchanged.
- **Components changed:** exactly 1 (`character_creation.level_advancement/character_advancement`). One record template digest moves (`character_creation.level_advancement`, not a creature), so a certificate made for it on C13 is stale on C14. The other 1,846 keep theirs.
- **`contest`** is governed by the Owner-adopted S1 component, applied in memory. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`):
  - every operation certifies on C14;
  - C13 and earlier refuse every operation with `incompatible_certification`, and C13 with S1 also refuses the contest;
  - only that one template is stale from C13.

### Behaviour, C13 against C14

Evidence: `recert/behaviour_matrix.py`, `behaviour-matrix.json` and `matrix.out.txt`.

No delivered code reads the new rows, so the affected behaviour is whatever reads the same records. Each case ran on both recorded files:

| Check | C13 | C14 |
| --- | --- | --- |
| Character Advancement rows on the component | none | 20, levels 1 to 20 |
| `checks.proficiency_bonus`, levels 1 to 20 | 2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,6,6,6,6 | the same, and equal to the rows' bonuses |
| `hit_point_rules` | — | equal to C13's |
| The C13 recording's 27 Hit Point cases (23 sheets, 4 revisions) | as recorded in `../recording-c13/recert/` | identical outcome for every case |

No runtime or mapper reader of the thresholds is added. Awarding XP stays the Game Master's act: it is prose with the reason `gamemaster_latitude`, and nothing typed grants XP or a level.

## Source-to-play inventory

Regenerated with `scripts/srd_inventory.py generate`, keeping the reviewed fields (`inventory/generate.*`). The generate step prints its output path; that path is this checkout's absolute location, not evidence.

- **What changed:**
  - the header binding: file, digest, projection, schema 26;
  - one component row, `character_creation.level_advancement/character_advancement`, gains `character_advancement_row` and a new digest, and moves `prose_bound` → `mixed`.
- **What did not change:** 5,803 rows, none added or retired. Dispositions stay 5,801 `open` and 2 `guarded_refusal`. No row closes.
- **Re-bound proofs**: all 31 tests linked by the two guarded refusals pass on this head, and their proofs are re-bound to the new projection.
- **Check:** `check --baseline origin/main` exits 0.
- **Stale-input control**: the C13-bound inventory at `ee894b31`, checked against C14, is refused with 9 errors:
  - 4 header fields;
  - 2 proofs not bound to the current projection;
  - the one changed row's stale digest, facts and handling.

## Checks

The accepted-release publication suite passed all 27 tests on the recorded C14, including the 13 that failed on the preview branch. The native publication gate and reconstruction results are in `recorded-followup.json`. The full pull-request checks are tracked in [PR #242](https://github.com/AfterworldsAI/afterworlds/pull/242).

## Boundary

Recording installs local repository authority only. S1 is not recorded. Shared-runtime publication and activation are separate operations. #231 stays open, and gameplay credit stays subject to its proof and playtest requirements.

Still open:

- a product path that reads the thresholds;
- any typed statement of who awards XP;
- the earlier D2 to D5 items;
- every other AC2 field.
