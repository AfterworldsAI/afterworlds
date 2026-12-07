# CRD Issue 15d (#231): C13 successor recording and recertification

## In plain words

On 7 December 2026 the Owner accepted C13 for recording: *"Accept C13 at 822b6540 for recording under schema 25 and recertify the affected behavior."* This folder records that acceptance and what was done under it:

- C13 adds 43 facts that state how a character's Hit Point maximum is built: each class's Hit Point Die and level 1 amount, the gain at later levels (rolled or fixed, minimum 1 either way), the multiclass rule, the Constitution rule, Dwarven Toughness and Draconic Resilience. The data format moves from schema 24 to schema 25.
- Every game operation was checked again against the new file. No fingerprint moved, as the accepted packet predicted.
- The Hit Point maximum check now reads these facts from the recorded file. Behaviour was compared before and after (`recert/behaviour-matrix.json`).

The previous accepted file (C12) is kept exactly as it was and is no longer selected. Nothing is pushed, merged, published or switched on.

## Acceptance

`owner-acceptance-2026-12-07.md` (`ae8007fd…`) and `owner-acceptance.json` hold the Owner's words, relayed in the task that assigned this recording, the accepted commit `822b6540`, the exact identities, and what the acceptance permits and does not permit. The accepted packet (`../native-c13/`, preview file `ceea2a2c…cd7e`, verified before recording) is reused unchanged. Items D2 to D5 of `../candidate-c13/DECISION-EVIDENCE.md` are not answered by it.

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c13.json`:

- **Real file:** SHA-256 `61dd5661957c01d6688dfe85336a3f590817b7280be0f5ef7c74ab31a891b433`, 45,563,603 bytes, recorded `2026-12-07T13:28:41Z`. The preview's own digest `ceea2a2c…` stays the simulation's.
- **Built on:** the C12 successor `9feca735…44c8`, unchanged and now superseded by digest.
- **Method:** the packet builder's chain with real evidence; nothing was rebuilt. Each of the three touched batches (`character-creation-foundations`, `character-origins-feats`, `classes`) is excised against the proposal it was last accepted from (pinned private copies), then its accepted C13 proposal is accepted with native `accept_proposal`. The lift `5d-lift-schema-24-to-25` is recorded after C12's lifts.
- **Identities equal to the accepted packet:** oracle `f3bd8e5a…776c`, projection `9b87c94e-e818-5e4f-9e2a-04f0271c427f`, payload `bfa9f208…1d8e`, schema 25 `caf90084…c99e`, and the three proposal identities.
- **Only difference from the reviewed SIMULATED preview:** acceptance evidence on the three batches: 3 batch rules, 1,352 record rows and 80 review-unit rows. No SIMULATION residue remains.
- **The 21 untouched batches:** their batch, record, review-unit and anchor rows equal C12's, in order.
- **Native checks on the recording:** `validate_candidate` reports 0 findings; persist → reconstruct → re-identify is clean; its read-only publication gate passes in a private store copy.
- **Run:** `record.out.txt`, `record.err.txt`, `record.exit.txt` (`exit 0`, 431 s). Result: `recorded-followup.json`.
- **Write-once rerun** (`verify-rerun/`, exit 0, 486 s): rebuilt from its own recording time, byte-identical. Its follow-up equals the recording's apart from `mode`.

Rerun:

```
PYTHONIOENCODING=utf-8 PYTHONPATH=src python review-15d-m1/recording-c13/record_successor.py --inputs <private inputs>
```

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C12's digest, so C13 is the release's only claimant. `MANIFEST.in` and `pyproject.toml` exclude C12 from distributions and ship C13.

**The staged schema incompatibility.** With the schema-25 code committed and schema-24 C12 still selected, the build refused its own selected release (`SCHEMA_MISMATCH`). Selecting the recorded schema-25 C13 removes it: C12 is skipped by digest and is never compared with the build's schema. Publication and selection of the real file are tested in `tests/ingestion/mechanical/test_accepted_release_publication.py`, `test_oracle_succession.py`, `test_committed_accepted_authority.py` and `test_packaging.py`.

## Recertification

`recert/governing_components.py` diffs every executable operation's governing components on the selected C13 against the superseded C12 (`recert/governing-components.json`, output in `recert/run.out.txt`).

- **23 executable operations.** No governing set moved and every fingerprint equals its pin. The script asserts this.
- **Versions.** Manifest `15b-manifest-10` and adapter `15b-d20-10` stay: no fingerprint moved and adapter code is unchanged. `CERTIFIED_RELEASE` moves to `9b87c94e-…`.
- **Components changed:** 18 (the twelve `classes.*/core_traits`, four `character_creation` components, `character_origins.dwarf/dwarven_toughness` and Draconic Resilience). 17 record template digests move, none of them a creature's, so a certificate made for one of those 17 on C12 is stale on C13. The other 1,830 keep theirs.
- **`contest`** is governed by the Owner-adopted S1 component, applied in memory. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`): every operation certifies on C13; C12 and earlier refuse every operation with `incompatible_certification`; only the 17 templates are stale from C12.

### Behaviour, C12 against C13 (`recert/behaviour_matrix.py`, `behaviour-matrix.json`, `matrix.out.txt`)

The affected behaviour is the Hit Point maximum check (`pipeline/rpg/sheet_legality.py`), which now reads its rules from the binding (`hit_point_rules`). Run on both recorded files, 27 cases:

| Sheet | C12 | C13 |
| --- | --- | --- |
| Any Hit Point maximum (26 cases) | not established (`missing_authority`) | judged, as below |
| Fighter 1, Constitution +1, maximum 11 | — | legal |
| The same with maximum 99 | — | `inconsistent`, expected 11 |
| The same with no evidence | — | `missing_state` at `hit_point_gains` |
| A d10 gain recorded as 11 | — | `bound_exceeded` |
| Rolled 1 with modifier −4: gain is 1 | — | legal at 3, `inconsistent` at 2 |
| Fixed 4 with modifier −4: gain is 1 | — | legal at 3, `inconsistent` at 2 |
| Fighter 1 / Wizard 1 and Wizard 1 / Fighter 1 | — | legal at 16 and 14 (level 1 amount from the first class only) |
| Dwarf (Dwarven Toughness) | — | counted from character level 1; omitting it is `inconsistent` |
| Draconic Sorcerer levels 1 to 6 | — | nothing at Sorcerer levels 1 and 2; 3 at level 3, then 1 a Sorcerer level; counted by Sorcerer level in a multiclass |
| Advance Fighter 1 → 2, fixed | refused | legal at 18; an invented 30 is `inconsistent` |
| Repair that changes the maximum to 99 | refused | `inconsistent`, expected 11 |
| Revision that leaves Hit Points alone | legal | legal |

The two gain minimums (Owner Decision of 7 December 2026) and the held-grant timing come from the recorded facts, not from code: the tests compare the rules read from C13 with the candidate's values (`tests/pipeline/rpg/c13_rules.py`) and run the same cases (`tests/pipeline/rpg/test_sheet_legality.py`).

**Setup under C13.** `rpg_setup.validate_candidate` now judges a new character's Hit Point maximum. A candidate without `hit_point_gains` is not established (`missing_state`). The setup prompt does not ask the GameMaster for that evidence: the line was withdrawn pending D2 (whether a die result the Sojourner reports counts as a recorded roll). This is an open product gap, not decided here.

## Source-to-play inventory

Regenerated with `scripts/srd_inventory.py generate`, keeping the reviewed fields:

- **What changed:** the header binding (file, digest, projection, schema 25); 18 component rows gain their Hit Point fact families and a new digest; five of them move `prose_bound` → `mixed`.
- **What did not change:** 5,803 rows, none added or retired. Dispositions: 5,801 `open` and 2 `guarded_refusal`. No row closes: the rows wait on a product path that creates or advances a sheet with the evidence.
- **Re-bound proofs** (`inventory/rebind.out.txt`): all 31 tests linked by the two guarded refusals pass on this head; their proofs are re-bound to the new projection.
- **Check:** `check --baseline origin/main` exits 0 (`inventory/check.*`).
- **Stale-input control** (`inventory/stale-control.out.txt`): the C12-bound inventory, checked against C13, is refused with 47 errors.

## Boundary

Recording installs local repository authority only. S1 is not recorded. No push, merge, publication, activation or shared-runtime change. #231 stays open; gameplay credit stays subject to its proof and playtest requirements. Open: D2 to D5; the setup prompt; a product entry point for advancement and repair; whether a sheet may hold its subclass (gain level and activation); every other AC2 field.
