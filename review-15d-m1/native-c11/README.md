# CRD Issue 15d M1 (#231): C11 creature Initiative, subclass gain levels and created-creature turns, native SIMULATED preview (review packet)

The Owner accepted the exact preview at `e7594a3` for recording on December 5, 2026. This page preserves the preview-stage evidence. The recorded successor and its recertification are documented in the [C11 recording receipt](../recording-c11/README.md).

## In plain words

This is a trial run for the Owner to review. Nothing here is accepted, recorded, published or switched on.

The C11 update takes the raw candidate in `../candidate-c11/` (reviewed source correspondence at `f1fc72e`) and the Owner's decisions of 5 December 2026 (`OWNER-DECISION-2026-12-05.md`). It runs them through the same machinery a real acceptance would use, on a private copy. That shows what the result would be and that nothing else changes.

- **What is added:** 413 facts.
  - **336 creature Initiative entries,** one per stat block. 332 hold the printed modifier and score exactly as printed. 4 (the Animated Object, Otherworldly Steed, Giant Insect and Draconic Spirit) record that the stat block prints none.
  - **58 subclass feature gain levels,** as accepted-family `progression_entry` facts.
  - **19 created-creature turn placements,** one on each creating effect.
- **What is new in the format:** two fact families, `creature_initiative` and `created_creature_turn`. Together they make schema 24. Everything already accepted reads exactly the same under it (`verify_lift`, all six collections).
- **What was proven:**
  - The copy was built twice and came out byte-for-byte identical.
  - Each changed component holds exactly the candidate's facts, and nothing else in the Rules Package changed.
  - Seven deliberately wrong versions were each refused.
  - `main` still selects accepted C10. Every operation C10 certifies still certifies on it.
- **The 19 placements show the distinct routes:**

  | Placement | Effects |
  | --- | --- |
  | After the creator | 14 |
  | On the creator's turn | 1 (Simulacrum) |
  | Shares the creator's count | 1 (Find Steed, with its two branches) |
  | Inherits the original's count | 2 (Black Pudding and Ochre Jelly Splits, by the Owner's ruling) |
  | Rolls its own Initiative | 1 (Find Familiar) |

**This is a simulation only.** It is not an Owner acceptance, recording, publication, activation or supersession. Schema 24 exists only on this branch, and C10 stays the accepted successor at schema 23. `SUPERSEDED_ORACLE_SHA256`, `CERTIFIED_RELEASE`, `MANIFEST.in`, `pyproject.toml`, the mapper and the selector are untouched. The preview oracle and the five rendered proposals live in the git-ignored `preview/`; their digests are pinned below and in the builder (`CONSTRUCTED`).

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate C11 (`f1fc72e`) | `c11.json` `96fc4d7f…d92f`; correspondence `66469d22d3a026f2f38641da6d1a525adcd49ff4e4225116b745e0fde9a948a7`; inventory `6d0a07c4fe024812618404b6d4d63dc7d511683c7409949010a8bfc9e957a5a5`. Read only; not edited |
| Base: accepted C10 successor | `srd-5-2-1-corpus-8781d4e0-a3b-c10.json`, `ebaf532c…59d3`, read only |
| Schema | `5d-representation-schema-24`, `59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5`; lift `5d-lift-schema-23-to-24` from schema 23, `22c9ba0a…5461` |
| Builder | `build_c11_preview.py`, `534e808e6b9b203d8b498af074c774a46f9da24e5d9149cd6d7fe0a349b5f740` (all three reports are from this builder) |
| Preview oracle file | `srd-5-2-1-corpus-8781d4e0-a3b-c11-PREVIEW.json`, `78ff3c6ef9fae804d67d2cfe96e5dfd03e8d7d56654b18103ee865a83c894676` (45,699,705 bytes) |
| Oracle identity | `9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740` |
| Projection | `b6f63629-5934-50cb-b5fd-169681743dba`, payload hash `278ea0c421717ec639c638f8ec2f5a40aa8cf9b3f07b4fb79904e7bfb76f8b44` |
| Lifted C10 projection under the schema-24 build | `40eafcf2-fcb9-5808-9950-524af95dbb39` |

| Batch | Accepted proposal → C11 proposal identity | Rendered SHA-256 | Components / facts / claims / rules | Handling moves |
| --- | --- | --- | --- | --- |
| animals | `6e238950…` → `57442df9041428a59e44dfd72c19edde37a6a657b8dd8709cd2ddc82446068e2` | `26416b00fabeab51db1d6efbff20cb316beff81846c53a48e756dfc4b3b8b20c` | 95 / 95 / 95 / 95 | 0 |
| classes | `536c569f…` (15c, schema 19) → `ad670f974e94dd70432c995972113606a43e6a988587231791a7a8efe6d4cf16` | `771948ad990807671777c9690d9dcb93b494018e5812cf44b6114507028b6637` | 58 / 58 / 58 / 58 | 57 |
| magic-items | `c1f2309c…` → `cde88861804a72672f21f084678150e39b93f0dd53a777a8be1ef2ae1b04aaac` | `bcb89f27efaf5b1e3e1f80dba544b01c07389e8d4bad603bf78d07ca49a89dd1` | 10 / 10 / 10 / 10 | 8 |
| monsters | `6b0a66d7…` → `4ad18d1527ebc1607ae9e623ad3b29f78b2e2298ae9f88eccf3abfe0ca976765` | `0074a60a67a841bb971f757d80794fe1b331121da7332372fdd6519c81e2dffe` | 239 / 239 / 239 / 239 | 2 |
| spell-descriptions | `7233013a…` → `e02aa0f1d7332afc4fd64e65f9d562cdc70e71d7b22cc72435cf13a0b49b8b47` | `397040778ee010d43892f7a4524a0f82149d7202788251290b6bffd34971b7cb` | 11 / 11 / 11 / 11 | 6 |

The five batches are excised and re-accepted in the C10 anchor order, under SIMULATED evidence. Each new fact gets one contextual provenance claim on the span it is read from, and one expected rule.

**Handling moves (73).** A component holding typed facts can't stay `prose_bound`, so each component that gains its first fact moves from `prose_bound` to `mixed`:
- 57 subclass feature components (College of Lore's Bonus Proficiencies is already `mixed`);
- 14 creating-effect components;
- the Black Pudding and Ochre Jelly `reactions` components, which hold Split.

The preservation proof checks that the handling changes are exactly these.

## The 19 turn placements

The builder sweeps every SRD source file for placement wording and requires the sweep to equal this table and the candidate's typed routes (`sweep_equals_turn_clauses`, `candidate_typed_equals_turn_clauses`, no disagreements). Each quote is checked against the source line.

| Effect | Source | Placement |
| --- | --- | --- |
| Animate Objects | `spells.md`:406 | `after_creator` |
| Find Familiar | `spells.md`:2296 | `own_roll` |
| Find Steed | `spells.md`:2315 | `shares_creator_count`, ridden and Incapacitated branches |
| Giant Insect | `spells.md`:2750 | `after_creator` |
| Simulacrum | `spells.md`:5009 | `on_creator_turn` ("acts on your turn in combat") |
| Summon Dragon | `spells.md`:5275 | `after_creator` |
| True Polymorph, Object into Creature | `spells.md`:5674 | `after_creator` |
| Bag of Tricks | `magic-items.md`:970 | `after_creator` |
| Bowl of Commanding Water Elementals | `magic-items.md`:1225 | `after_creator` |
| Brazier of Commanding Fire Elementals | `magic-items.md`:1245 | `after_creator` |
| Censer of Controlling Air Elementals | `magic-items.md`:1390 | `after_creator` |
| Elemental Gem | `magic-items.md`:1939 | `after_creator` |
| Figurine of Wondrous Power | `magic-items.md`:2094 | `after_creator` |
| Staff of the Python | `magic-items.md`:4526 | `after_creator` |
| Stone of Controlling Earth Elementals | `magic-items.md`:4615 | `after_creator` |
| Black Pudding, Split | `monsters-A-Z.md`:1936 | `inherits_creator_count` (Owner's ruling) |
| Ochre Jelly, Split | `monsters-A-Z.md`:12494 | `inherits_creator_count` (Owner's ruling) |
| Treant, Animate Trees | `monsters-A-Z.md`:17176 | `after_creator` |
| Troll, Severed Limb | `monsters-A-Z.md`:17246 | `after_creator` |

- **The 15 plus 4.** The Owner's D1 A named 15 clauses. The audit at `f1fc72e` and this sweep both find 19.
  - The two source-verified additions are recorded as printed: Simulacrum `on_creator_turn` and True Polymorph `after_creator`.
  - The two Splits print "acts on its Initiative". The SRD wording is quoted unchanged; the executable reading `inherits_creator_count` is the Owner's ruling: "Use the original creature's Initiative count for both Splits."
- **Pact of the Chain** inherits Find Familiar's clause and gets no fact of its own.
- **True Polymorph.** The fact's span is the Object into Creature paragraph. The fact sits on the spell's `effect` component, which carries no option selector, so "only the Object into Creature option" is shown by the span and the fact contract, not by a typed selector.

**Semantic branch cases** (`native.turn_branch_cases`, all 19 resolved from the recorded facts over ridden × Incapacitated):

| Find Steed | Not Incapacitated | Incapacitated |
| --- | --- | --- |
| not ridden | tie on the caster's count, ordered by the Ties rule | immediately after the caster, acting independently |
| ridden | controlled-mount rule | immediately after the caster, acting independently |

Every other effect resolves to its single placement in all four cases. That includes Simulacrum `on_creator_turn`, which is distinct from `after_creator`, and the Splits `inherits_creator_count`, which is distinct from Find Steed's `shares_creator_count`.

## Inputs: read-only reuse, private copies

These were copied to `D:/AI/Claude/issue-15d-c11-native-work/inputs/` and digest-checked before use:
- the four accepted C10 proposals and the accepted 15c classes proposal (rendered digests pinned as `ACCEPTED`);
- the release store `rel/afterworlds.db` (`9b427fff…`), which is only ever copied into temporary directories;
- `leaves.json` (`700b502b…`);
- `scripts/common.py` (`20761dc0…`) and `excise.py` (`80a177b3…`), unchanged from the C9 native packet.

Logs are in `D:/AI/Claude/issue-15d-c11-native-work/logs/`. The candidate files were not edited.

## Evidence

| Run | What ran | Result |
| --- | --- | --- |
| 2 (bootstrap, `CONSTRUCTED` empty) | `--twice` | `ALL PROOFS PASSED` (1,371 s); produced the digests now pinned |
| 3, builder `534e808e…` | `--twice` with `CONSTRUCTED` pinned | `ALL PROOFS PASSED` (1,524 s); byte-identical both times and equal to the pins. `reports/c11-preview.json` `ca699e953878b98dd09c51fc6e4140cf645fdf03b1e7bbb2d925c3873972110d` |
| 4, same builder | `--verify-existing` (1,119 s, started after #232 was merged into this branch) | `ALL PROOFS PASSED`. Re-derived the five proposals identical to the constructed bytes; preservation, native and sequencing proofs re-run. `reports/c11-verification.json` `e9461e756daae8aae22ba8be7efbc229ae406e34974a668771b629651fb3ed45` |
| 5, same builder | `--finish-report` (53 s) | `PACKET PROOFS PASSED`. Preservation recomputed and equal to run 4's; sequencing in runs 3 and 4 identical. `reports/c11-packet.json` `d29803ae46c87e169bfe5b7f665efc598b6c2552a366a974a2041db0630db4fb` |

**Lift.** `verify_lift` proves every accepted payload byte-identical under schema 23 and schema 24 over components, prose bindings, provenance, records, references and relationships. C10 lifted to 24 has an unchanged representation.

**Preservation:**
- Untouched acceptance, review-unit and anchor rows are identical and in order.
- The lift list gains exactly `23→24`.
- Records, relationships, references, prose bindings and spans are identical; component count is 3,956 before and after.
- 413 components changed, and they are exactly the candidate's components. Each changed only by added C11 facts (336 + 58 + 19; none of these families existed before), equal per component to the candidate. Dropping one Initiative fact is detected.
- Provenance grows by 413 (51,548 → 51,961), one contextual claim per added fact; none removed.
- Touched review units change only by the 413 added expected rules.

**Native proofs:**
- `validate_candidate`: 0 findings.
- Each wrong version is refused:
  - a changed Initiative modifier (the Archmage);
  - a modifier without a score;
  - Initiative on a non-creature component;
  - two Initiative facts on one profile;
  - a turn placement on a creature profile;
  - a Find Steed branch on an `after_creator` placement;
  - a level-14 subclass feature typed at level 3.
- Declared at schema 23, the preview has 374 violations, and every new fact is refused; at schema 24 it has none.
- Persist → reconstruct → re-identify is clean for the preview and for lifted C10 in a private store copy.
- The preview's own publication gate passes. Lifted C10 is refused against the preview, and the reverse.

**Sequencing:**
- `main` still selects C10 at schema 23 (projection `7670c4b3-6ec0-51a7-b4c4-481858459af5`, the certified release).
- 22 executable operations exist. All certify on C10 except `contest`, which refuses `missing_authority` by design (it needs the Owner-adopted S1 component, and this check runs with no overrides).
- The preview is not `CERTIFIED_RELEASE`, and every operation refuses on it with `incompatible_certification`.
- **Finding: `creature_attack` needs recertification at recording.** Its governing set includes `spells.find_familiar/effect` (`_CREATURE_TYPES`, `capability.py`:252), which gains the Find Familiar turn fact, so its manifest fingerprint moves (`sequencing.governing_sets_moved == ["creature_attack"]`). Every other operation's governing set and fingerprint are unchanged. `creature_species` uses `_CREATURE_TYPES[:-1]` and is unaffected.
- `AuthorityIndex.progression(class_key)` reads only the class record, so the 58 subclass entries don't change what it returns.

## Checks

- **Tests (schema-24 patch, this worktree, serial; no xdist in this venv):** the new `test_creature_initiative_facts.py` and every touched test file (schema legality, invariant closure, schema identity, review rounds 7 and 9, schema 12, reference alternatives, character origins): 1,677 passed. The only error in that run is the one lifecycle test added as a probe, `test_a_player_contest_draws_the_counterpart_inside_the_accepting_write`: publishing C10 (`7670c4b3…`) under the schema-24 build is `INCOMPLETE`, the expected failure below.
- **Expected failures while schema 24 lands without a recorded successor.** `test_accepted_release_publication.py` has 13 failures and 14 passes. The gate refuses the committed C10 artifact (declared at schema 23) under the schema-24 build with `SCHEMA_MISMATCH`, so its publication fixture publishes nothing, and the runtime answers `UNPUBLISHED`. Tests that resolve the certified release (for example in `test_action_resolution_lifecycle.py`) error the same way. `../candidate-c11/schema-24-delta.md` states this ordering: schema code lands only with a recorded successor. These tests go green when C11 is recorded, not before. The full 6,769-test mechanical folder was not run to completion (a serial run takes many hours).
- **black and ruff:** clean on the patched source, tests and builder.
- **mypy:** `mypy src/` (the repo gate) is clean, at 346 files. Under `--strict` the builder shows two nits, `fact_target_key(*key, …)` arity at line 568 and an unannotated `Counter` at line 730. They are left as they are because `--finish-report` binds all three reports to this exact builder digest. The new test file shows only the test folder's usual untyped-decorator errors.
- **detect-secrets:** no findings in the builder, this README, the decision record, or the patched source and tests (new hash lines carry `pragma: allowlist secret`). It flags SHA-256 digests, which are not secrets, in the JSON reports and in the schema 23 and 24 hashes added to `tests/ingestion/mechanical/data/bounded_oracle.json`. As in the C10 packet, `.secrets.baseline` was left untouched.

## Reproduce

Run from this checkout with `src` first on `PYTHONPATH`:

```
python review-15d-m1/native-c11/build_c11_preview.py --inputs <private inputs> --twice            # construction
python review-15d-m1/native-c11/build_c11_preview.py --inputs <private inputs> --verify-existing  # native proofs
python review-15d-m1/native-c11/build_c11_preview.py --inputs <private inputs> --finish-report    # packet report
```

## Limitations

- Graphify refresh was requested and denied, so it was not run.
- The independent placement verifier checked all 19 facts against the simulated package and their source spans. For True Polymorph, the cited span limits the timing rule to the Object into Creature option. The package has no typed selector for that option. A future spell implementation must identify which option created a new combatant before applying the fact. See `verify_placement_decisions.json`.

## Owner acceptance

The decision is whether to accept this exact simulated C11 package for recording. Its file SHA-256 is `78ff3c6ef9fae804d67d2cfe96e5dfd03e8d7d56654b18103ee865a83c894676` and its oracle identity is `9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740`.

The packet includes the printed Simulacrum and True Polymorph clauses, the approved Find Steed and Split interpretations, and the printed Initiative values for Archmage, Gray Ooze and Invisible Stalker. Recording requires landing schema 24 with the recorded successor and recertifying the affected operations. Gameplay credit remains subject to the separate Issue 15d proof and playtest requirements.

## Not done (held)

- Owner acceptance, recording a C11 successor, landing schema 24 on `main`, recertification, any selector, active-release or publication change, product credit, PR or merge.
