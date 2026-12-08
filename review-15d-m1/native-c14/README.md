# CRD Issue 15d (#231): C14 Character Advancement table, native SIMULATED preview (review packet)

## In plain words

This is a trial run for the Owner to review. **Nothing here is accepted, recorded, published or switched on.** Recorded C13 is still the selected Rules Package, at schema 25.

The raw candidate in `../candidate-c14/` types the SRD's Character Advancement table: for each level 1 to 20, the Experience Point total that reaches it and that level's Proficiency Bonus. This packet runs its 20 facts through the same machinery a real acceptance would use, on a private copy, to show exactly what the result would be.

- **What is added:** 20 facts on one component (`character_creation.level_advancement` › `character_advancement`), exactly as `c14.json` states them. The full table is in `../candidate-c14/README.md`.
- **What else moves with them:** 20 provenance claims, 1 expected rule, and that component goes from `prose_bound` to `mixed`.
- **The format moves:** schema 25 → 26 (one new family, `character_advancement_row`, no vocabulary), recorded as the verified lift `5d-lift-schema-25-to-26`. Everything accepted under an older schema reads unchanged.
- **What is not added:** anything that awards XP or grants a level. The glossary gives the award to the Game Master; C13 already holds that entry as prose with the reason `gamemaster_latitude`, and it is untouched. The SRD sources state no other way to level ("milestone" does not occur), so none is typed.
- **What was proven:**
  - The build ran to completion three times in separate processes from the committed builder: twice in this worktree and once from nothing in a clean export of commit `449c1cd`. The preview, the proposal, the report and the delta report came out byte-for-byte identical each time. (Two earlier runs that stopped on builder mistakes produced the same preview bytes; see "How it was run" and "The preservation check that failed".)
  - Replaying the batch with nothing added gives back recorded C13 exactly.
  - Eight deliberately wrong versions were each refused by native validation.
  - The preview stages, reconstructs and passes its own publication gate in a private store. C13 is refused against the preview, and the preview against C13.
  - A separate standard-library script, which shares no code with the builder, confirms the preview is C13 plus exactly these rows.
  - C13 is still the only selected successor, and every operation that certifies on it still does.

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate | `c14.json`, `225ba4b0821a2e522a9c4fe13d5a5d5be7bdaaafa48c72c6c1966575ec17749d` (commit `aff0685`, read only) |
| Schema-26 code | commit `2232b2f` on this branch |
| Builder | commit `449c1cd`; `build_c14_preview.py`, `7cff82ef5d82a24cf05205519b933bb5271662cb0dac729b0ebe566b35daca7d` |
| Base: recorded C13 successor | `srd-5-2-1-corpus-8781d4e0-a3b-c13.json`, `61dd5661957c01d6688dfe85336a3f590817b7280be0f5ef7c74ab31a891b433`; oracle identity `f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c`; projection `9b87c94e-e818-5e4f-9e2a-04f0271c427f`. Read only |
| Schema | `5d-representation-schema-26`, `af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948` (from schema 25, `caf90084…c99e`) |
| Report | `reports/c14-preview.json`, `61c62df0d199534e2f1fd69341b9b83ad9b0cd2363f2b337a43c34d46cea18ae` |
| Independent delta report | `reports/c14-delta.json`, `bfdc17e48669d3593fbd8b6c009e35f23c4fbf4a91405846229d22507663b3b2` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c14-PREVIEW.json`, `94154f5d68e5209ea795897c0cebac303de90adf5d013e1389273f30f71a2f16` (45,575,598 bytes) |
| **Preview oracle identity** | `a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210` |
| Preview projection | `0c04114b-1e10-5eca-807c-176a5e0c124a`, payload hash `a902c8738f06efc6b96be63c7345b1c0d5de0f3f50b03394f2f71f2d7f9fc867` |

The preview oracle and the rendered proposal live in the git-ignored `preview/`. Their digests are in the report, which is committed.

## The one touched batch

| Batch | Accepted proposal (identity; declared schema) | C14 proposal identity | Rendered SHA-256 | Facts / claims / rules |
| --- | --- | --- | --- | --- |
| `character-creation-foundations` | `5caebb52…a5ae`; schema 25 | `019b80189ee7784ab3b4e8f23ba74a55ff4a9c57ca265261911a249849810a9e` | `57d5c7a396780a8aa5176bf71126f8a9dde3b6af7701946452027f27580a1191` | 20 / 20 / 1 |

The accepted proposal is the one C13 was recorded from: the C13 packet's rendered output, pinned by rendered digest (`e4ef239c…31ae`) and equal in identity to that batch's schema anchor in C13, as `../recording-c13/record_successor.py` pins it. The batch is excised and re-accepted under SIMULATED evidence. The other 23 batches are not touched.

**Replay control.** The same excise and accept, with the accepted proposal redeclared at schema 26 and no fact added, gives recorded C13 lifted to schema 26: the same oracle identity (`3a2470df…50fb`), and every part of the file outside the acceptance evidence equal. So the excise-and-accept step itself changes nothing.

Each claimed span is found, not hardcoded. Of the component's three bound spans, exactly one holds the table, and each fact's whole printed row (`<tr> <td>5</td> <td>6,500</td> <td>+3</td> </tr>`) occurs in it exactly once. The whole row is matched because `<td>1</td>` alone also occurs inside later rows. All 20 claims sit on that span (`3dcecf53-…`), with one expected rule for the family in its review unit.

## Complete source matching

Asserted by the builder with its own patterns, independent of the candidate's validator (`sweep` in the report):

- **Character Advancement rows:** 20 printed rows in the SRD sources, equal to the candidate's 20 lines.
- **"XP" / "Experience Point":** 369 lines. 336 are creature stat-block lines; the other 33 are exactly the candidate's `left_prose_bound` list. None is typed: the table's cells are bare numbers.
- **"milestone":** 0 occurrences.
- Every number is re-read from its three quoted lines and compared with the fact, and with a copy of the table typed by hand in the builder.

## What changed between C13 and the preview

Asserted by the builder (`preservation` in the report) and again by `delta_check.py`.

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly one differs, only by its 20 facts (9,259 → 9,279) and its handling |
| Provenance | 52,007 → 52,027: the 20 new claims; none removed |
| Review units | one changed (`character-creation-foundations/level_advancement`), only by the one added rule |
| Obligations | one record changed: `character_creation.level_advancement` gains `character_advancement_row` in its typed families. The component stays in its prose list because it is `mixed`, as C13's own mixed components do |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Schema | 25 → 26 |
| Lift list | C13's ten, plus exactly `5d-lift-schema-25-to-26` (verified over all six collections) |
| Acceptance rows of the other 23 batches | identical, in order |
| Acceptance rows of the touched batch | re-issued under SIMULATED evidence, same counts and order: the batch row differs only in `rule` and `proposal_identity`; its 152 record rows and 11 review-unit rows only in `reviewer` and `accepted_at`; its anchor names the C14 proposal at schema 26 and moves to the end of the anchor order |

A control shows the comparison detects a dropped fact.

### Independent delta check (`delta_check.py`)

Standard library only. It imports no project code, nothing from the builder and nothing from the candidate. It reads recorded C13, the preview, and the SRD table, which it parses a third time for itself. It asserts every row of the table above and that SIMULATED evidence appears on the touched batch only. Result: all checks passed on preview `94154f5d…2f16`.

It compares components, review units and obligations by key. The serialized file keeps components in a canonical order that reads their content, so the changed component is not at its old position; every other component is in its old order.

## What the recorded rules say

Computed from the preview's own bytes (`native.advancement_cases`), not from the candidate file:

| Check | Result |
| --- | --- |
| The 20 rows equal the hand-typed copy of the SRD table | yes |
| Levels 1 to 20, each once; thresholds rise strictly | yes |
| Level reached at 0, 299, 300, 899, 900 XP | 1, 1, 2, 2, 3 |
| Level reached at 6,499 and 6,500 XP | 4, 5 |
| Level reached at 64,000 XP | 10 |
| Level reached at 354,999, 355,000 and 1,000,000 XP | 19, 20, 20 |
| Every threshold reaches its own level, and one XP less does not | yes, for levels 2 to 20 |
| At 1,000 XP (level 3), XP still needed for level 4 | 1,700 |
| Row bonus equals the accepted "Level or CR" band bonus, levels 1 to 20 | yes |

**The delivered reader, unchanged.** No runtime or mapper file is edited and nothing reads the new rows yet. `checks.proficiency_bonus`, which reads C13's accepted bands, returns the same twenty bonuses on C13 and on the preview, and they equal the rows'.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Wrong versions refused**, with the refusing findings recorded in the report:

  | Wrong version | Refused for |
  | --- | --- |
  | Level 5 threshold changed to 6,000 | the claim names an undeclared element; the changed fact has no provenance |
  | Level 5 bonus changed to +2 | the same two findings |
  | Level 5 stated a second time on another component | "level 5 is stated 2 times … a release states a level at most once" |
  | A level 21 row added | the fact has no provenance |
  | Level 1 threshold of −1 | "below its least source-valid value 0" |
  | Level 1 made level 0 | "below its least source-valid value 1" |
  | Component left `prose_bound` while holding its rows | "prose_bound handling with typed facts" |
  | Level 5 row without its claim | the fact has no provenance |

- **Stage, reconstruct, gate:** in a private copy of the release store, persist → reconstruct → re-identify is clean for the preview and for C13 lifted to schema 26. Each passes its own publication gate; each is refused against the other.

## Older schemas

- `verify_lift` passes for 25 → 26 on recorded C13 over all six collections. C13 lifted to 26 has the same representation, and records exactly that one lift.
- C13 as committed is legal under schema 25 and under schema 26.
- Every schema a C13 batch is anchored at has a registered lift path to 26.
- The accepted proposal (declared at 25) is legal under 26 before any fact is added.
- Declared at schema 25, the preview has 20 violations and each of the 20 new facts is refused; at schema 26 it has none.

## C13 remains selected

- `committed_inputs_for` still returns recorded C13, byte for byte, declaring schema 25 under the schema-26 build. C13 is not superseded and is the release's only claimant.
- `CERTIFIED_RELEASE` is C13's projection `9b87c94e-…`. The preview's projection is different and is not in the committed oracle directory. The committed oracle files and the selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`) are bound by digest in the report and unchanged by the run.
- Every executable operation certifies on C13 except `contest`, which refuses `missing_authority` by design (no overrides in this check). Every operation refuses on the preview with `incompatible_certification`.

**Finding for a later recording.** No operation's governing set moves, and every governing fingerprint under the preview equals its manifest pin. Exactly one record has a changed component (`character_creation.level_advancement`). A recording would move `CERTIFIED_RELEASE` and that record's template digest; it must recompute this on its own head.

## Scope questions for the Owner

No rule interpretation had to be decided to build this. Two scope choices are stated so they can be changed:

1. **The Game Master's award authority stays prose** (`glossary.experience_points`, reason `gamemaster_latitude`, as accepted in C13). The alternative is to type it as a fact. That needs a second new family, touches a second batch, and gives a different preview and digest. Under this preview, code has typed thresholds but no typed statement of who awards XP; it must keep treating an award as the Game Master's act.
2. **"Level" is total character level.** The Multiclassing sentences that say so (:895, :905) stay prose. The alternative is to type that reading as its own fact, as C13 did for multiclass Hit Points.

## How it was run

- **Private inputs**, digest-checked, never edited and not in the repository:
  - the `character-creation-foundations` proposal C13 was recorded from (rendered `e4ef239c…31ae`), read in place from the C13 packet's private export;
  - the release store `rel/afterworlds.db` (`9b427fff…c6f9`) and `rel/leaves.json` (`700b502b…42f7`).
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet, used in place and unchanged (pinned).
- **Runs, each a separate process in this worktree:**
  1. Stopped in the native proofs with an import-order error in the builder. It had already written the preview and proposal.
  2. Reproduced both byte for byte, ran every proof, and stopped on one wrong expectation in the builder's own assertions (it expected a `mixed` component to leave the obligation's prose list). No output was written.
  3. From the committed, corrected builder (`449c1cd`): preview and proposal identical to run 1's, `ALL PROOFS PASSED`, 1,105 s, report written.
  4. Same command again: preview, proposal and report each "identical to existing", `ALL PROOFS PASSED`, 1,135 s.
  5. **Clean export.** `git archive` of `449c1cd` (2,762 entries) was unpacked into an empty directory and the builder and `delta_check.py` were run there, with that tree's `src` first on the path. It held no output of any earlier run, so all four files were written fresh: `ALL PROOFS PASSED`, 1,643 s, then "all checks passed". The preview (`94154f5d…2f16`), the proposal (`57d5c7a3…1191`), the report (`61c62df0…18ae`) and the delta report (`bfdc17e4…b3b2`) are byte-identical to the worktree's. The two scripts in the export hash the same as the committed ones.
- **Where the export was.** The session may not write outside this worktree, so the export directory was inside the git-ignored `preview/`, and it was deleted after the comparison. It is a separate tree holding only committed files, and the builder asserts that the `afterworlds` it imports is under its own tree's `src`. It is not a separate machine or a separate Python installation.
- The report holds no times, process ids or paths.

## The preservation check that failed

Run 2 stopped in the builder's preservation proof (`assert_preserved`). No output was written by that run, and the preview bytes were not at fault.

- **What failed.** The builder expected `character_advancement` to leave its record's `prose_bound_components` once it held typed facts. The preview keeps it there.
- **Cause.** The builder's expectation was wrong. `RecordObligation` documents the list as the components "whose accepted handling is `PROSE_BOUND` or `MIXED`", and `derive_obligations` in `oracle.py` builds it from exactly those two handlings. A `mixed` component still carries governing prose.
- **Checked against recorded C13.** All 1,621 `mixed` components in recorded C13 are in their record's prose list, and none of its 67 `structured` components is. The preview has 1,622 and 67, the one extra being this component.
- **Fix** (commit `449c1cd`). The builder now asserts the component is in the list. `delta_check.py` asserts more: the obligation is unchanged except that its family list gains `character_advancement_row`. No source file, no accepted input and no byte of the preview changed; runs 1 to 5 all give preview `94154f5d…2f16`.

Reproduce, from a checkout of `449c1cd` or later on this branch with Python 3.12 and the project's dependencies:

```
python review-15d-m1/native-c14/build_c14_preview.py --inputs <private inputs> --proposal <Foundations C13 proposal>
python review-15d-m1/native-c14/delta_check.py
```

`<private inputs>` holds `rel/afterworlds.db` and `rel/leaves.json`. `--dry` runs the source sweeps and span matching only. Outputs are write-once: with the committed report present, a rerun fails unless it reproduces it exactly.

## Checks

All measured on `449c1cd`, whose tracked files this packet commit does not change.

- **black, ruff:** clean on the changed source, the changed tests and the four packet scripts. **mypy `src/`:** clean (354 files).
- **Focused tests (diagnostics only, serial):** the new `test_character_advancement_facts.py`, `test_hit_point_facts.py` and every touched schema test file, with reference alternatives, character origins and schema-6 succession: 2,973 passed.
- **C13 isolation tests (diagnostics only):** `test_oracle.py`, `test_oracle_succession.py`, `test_certification.py`, `test_sheet_legality.py` and `test_srd_inventory.py`: 287 passed. These read the selected release, which is still recorded C13.
- **Expected failures while schema 26 has no recorded successor (diagnostics only).** `test_accepted_release_publication.py`: 13 failed, 14 passed, the same split as schema 25 before C13 was recorded (`../native-c13/README.md`). The gate refuses the committed C13 artifact (declared at schema 25) under the schema-26 build: publication is `INCOMPLETE` with the categories `schema_mismatch` and `semantic_validation`, and the runtime then answers `UNPUBLISHED`. The thirteenth failure is a refusal test that now also sees `schema_mismatch`. Only this file was measured; other tests that publish the certified release will fail the same way. They go green when C14 is recorded, not before. This is not fixed here: the ways to make it pass are a recording or a change to the gate's schema contract, and both are outside this packet.
- **Scope.** `git diff --name-only 1378b1dd HEAD` lists only the two C14 packet directories, four files under `src/afterworlds/ingestion/mechanical/` (`projection.py`, `representation.py`, `schema_lift.py`, `validation.py`) and schema tests with their bounded fixture. `oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`, the committed oracle files and every runtime and mapper file are not in it.
- **detect-secrets:** the hook flags the SHA-256 digests in the two report files (43 lines). `.secrets.baseline` was left untouched, as for C13, so they need baseline entries before any push.
- **Not run:** the full repository suite and coverage gate, pip-audit and Graphify.

## Owner acceptance

The decision is whether to accept this exact simulated C14 package for recording. Its file SHA-256 is `94154f5d68e5209ea795897c0cebac303de90adf5d013e1389273f30f71a2f16` and its oracle identity is `a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210`.

Accepting it also accepts the candidate's readings as stated in the pinned `c14.json`, including the 33 Experience Point clauses left as prose and the two scope choices above.

## Not done (held)

Owner acceptance, recording a C14 successor, landing schema 26 on `main`, any selector, active-release or publication change, recertification, inventory regeneration, any runtime or mapper reader of the rows, push, PR or merge.
