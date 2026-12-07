# CRD Issue 15d (#231): C12 successor recording and recertification

## In plain words

On 6 December 2026 the Owner accepted C12 for recording: *"Accept C12 at ea6e5e7 for recording under schema 24. Have Claude Code CLI record it, recertify the affected behavior, and fix the missing sunlight determination."* This folder records that acceptance and what was done under it:

- C12 adds three facts: the "Disadvantage while in sunlight" rule of the Shadow, the Vampire Spawn and the Vampire, in the form C11 already uses for five other creatures. The data format (schema 24) is unchanged.
- Every game operation was checked again against the new file. No fingerprint moved, as the accepted packet predicted.
- Behaviour was compared before and after for the three creatures (`recert/behaviour-matrix.json`).

The previous accepted file (C11) is kept exactly as it was and is no longer selected. Nothing is merged, published or switched on.

## Acceptance

`owner-acceptance-2026-12-06.md` (`1d37d849…`) and `owner-acceptance.json` hold the Owner's words, relayed in the task that assigned this recording, the accepted commit `ea6e5e7`, the exact identities, and what the acceptance permits and does not permit. The accepted packet (`../native-c12/`, preview file `fb7b9a54…f39c`) is reused unchanged. Text added to the candidate's decision evidence after `ea6e5e7` is not part of the acceptance.

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c12.json`:

- **Real file:** SHA-256 `9feca7350006653deb6c022c5badacbf528e836c7709c7a432a553bd2fda44c8`, 45,537,852 bytes, recorded `2026-12-06T22:29:09Z`. The preview's own digest `fb7b9a54…` stays the simulation's.
- **Built on:** the C11 successor `787e3068…28af`, unchanged and now superseded by digest.
- **Method:** the packet builder's chain with real evidence; nothing was rebuilt. The one touched batch, `monsters`, is excised against the C11 proposal it was last accepted from (pinned private copy), then the accepted C12 proposal (identity `41e7e0dd…79fe`, rendered `ac402ec0…c93c`) is accepted with native `accept_proposal`. No lift is recorded.
- **Identities equal to the accepted packet:** oracle `11a613a5…f444`, projection `1093cf94-6d8c-5cf5-8573-ef7025bd6fa6`, payload `6180b771…601d`, and the proposal identity.
- **Only difference from the reviewed SIMULATED preview:** acceptance evidence on the `monsters` batch: 1 batch rule, 3,139 record rows and 414 review-unit rows. No SIMULATION residue remains.
- **The 23 untouched batches:** their batch, record, review-unit and anchor rows equal C11's, in order.
- **Native checks on the recording:** `validate_candidate` reports 0 findings; persist → reconstruct → re-identify is clean; its read-only publication gate passes in a private store copy.
- **Run:** `record.out.txt`, `record.err.txt`, `record.exit.txt` (`exit 0`, 440 s). Result: `recorded-followup.json`.
- **Write-once rerun** (`verify-rerun/`, exit 0, 458 s): rebuilt from its own recording time, byte-identical. Its follow-up equals the recording's apart from `mode`.

Rerun:

```
PYTHONIOENCODING=utf-8 PYTHONPATH=src python review-15d-m1/recording-c12/record_successor.py --inputs <private inputs>
```

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C11's digest, so C12 is the release's only claimant. `MANIFEST.in` and `pyproject.toml` exclude C11 from distributions and ship C12.

## Recertification

`recert/governing_components.py` diffs every executable operation's governing components on the selected C12 against the superseded C11 (`recert/governing-components.json`, output in `recert/run.out.txt`).

- **23 executable operations.** No governing set moved and every fingerprint equals its pin. The script asserts this.
- **Versions.** Manifest `15b-manifest-10` and adapter `15b-d20-10` stay: this unpublished branch introduced them. `CERTIFIED_RELEASE` moves to `1093cf94-…`.
- **Components changed:** 3 (`monsters.shadow.shadow/traits`, `monsters.vampires.vampire/traits`, `monsters.vampires.vampire_spawn/traits`). Those three template digests move, so a creature certificate made for them on C11 is stale on C12. The other 333 keep theirs.
- **`contest`** is governed by the Owner-adopted S1 component, applied in memory. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`): every operation certifies on C12; C11 and earlier refuse every operation with `incompatible_certification`; only the three templates are stale from C11.

### Behaviour, C11 against C12 (`recert/behaviour_matrix.py`, `behaviour-matrix.json`, `matrix.out.txt`)

Run through the real adapters on both recorded files, for the three templates:

| Roll | C11 | C12 |
| --- | --- | --- |
| Initiative | in sunlight or ambiguous: refused; out of sunlight: rolls | needs a sunlight finding; Disadvantage in sunlight, none out of it |
| Shadow saving throw | rolls 1d20, sunlight ignored | finding says sunlight: Disadvantage (`monsters.shadow.shadow/Sunlight Weakness`); says none: 1d20; **no finding: refused (`missing_state`)** |
| Contest check (all three) | rolls, sunlight ignored | same three outcomes as the Shadow's save |
| Vampire saving throw | refused (`unsupported_capability`) | unchanged |
| Vampire Spawn saving throw | rolls | unchanged (its fact covers attack rolls and ability checks only) |
| Being attacked | rolls | unchanged |

**Follow-up (review remediation, later rolls).** The outcomes above stand at the consumers measured. What supplies the exposure changed: a saving throw or contest check now takes the GameMaster's determination carried by its own operation (`RollProposal.sunlight`), made for where and when the roll happens, and never the entry finding read back. The `no_finding` rows are an operation with no determination; the adjudication pass obtains one before the Turn is prepared, in a tracked fight or out of one, so play no longer refuses there. The matrix was rerun on that change: 19 refusal `detail` strings moved (the wording of the same `missing_state` refusal), no outcome moved. See `docs/architecture/issue-15d-srd-playability.md`, "Sunlight at later rolls".
| Own attacks | not on the roster | unchanged |

The bold cell is the one place a roll that was made is now refused. It was a wrong roll before (sunlight ignored). The finding comes from the tracked encounter; see `docs/architecture/issue-15d-srd-playability.md`, "Sunlight at combat entry" and Owner item 7.

## Source-to-play inventory

Regenerated with `scripts/srd_inventory.py generate`, keeping the reviewed fields:

- **What changed:** the header binding (file, digest, projection); three `traits` rows gain `creature_roll_modifier` and a new digest (the Shadow's handling moves `prose_bound` → `mixed`); three profile rows read Initiative `sunlight` instead of `sunlight_guarded`.
- **What did not change:** 5,803 rows, none added or retired. Dispositions: 5,801 `open` and 2 `guarded_refusal`.
- **Re-bound proofs** (`inventory/rebind.out.txt`): all 31 tests linked by the two guarded refusals pass on this head; their proofs are re-bound to the new projection.
- **Check:** `check --baseline origin/main` exits 0 (`inventory/check.*`).
- **Stale-input control** (`inventory/stale-control.out.txt`): the C11-bound inventory, checked against C12, is refused with 15 errors.

## Boundary

Recording installs local repository authority only. S1 is not recorded. No push, merge, publication, activation or shared-runtime change. #231 stays open; gameplay credit stays subject to its proof and playtest requirements.
