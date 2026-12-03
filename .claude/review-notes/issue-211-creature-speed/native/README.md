# #211 M2b3c — C10 creature Speeds, native SIMULATED preview (review packet)

## In plain words

This is a trial run for the Owner to review. Nothing here is accepted, recorded, published or switched on.

The Rules Package (the repo's ingested SRD 5.2.1) does not yet hold how fast each creature moves. The C10 candidate reads every creature's printed Speed and records it. This packet takes that candidate and runs it through the same machinery a real acceptance would use, on a private copy, to show what the result would be and that nothing else changes.

- **What is added:** 606 speeds on 336 creatures. Every creature gets its walking Speed, and any Burrow, Climb, Fly or Swim Speed its stat block prints.
- **What is new in the format:** five optional notes on a speed, for the cases the old format could not say: the creature can hover; the speed belongs to one form (such as a werewolf's wolf form); it belongs to one summoned variant; it needs a minimum spell level; or the GameMaster picks one of the listed speeds. Adding them makes a new format version, called schema 23. Everything already accepted reads exactly the same under it.
- **What was proven:** the copy was built twice and came out byte-for-byte identical. Each creature holds exactly the speeds the candidate lists for it. Nothing else in the Rules Package changed. Eight deliberately wrong versions were each refused. The game on `main` still uses the current accepted Rules Package (called C9), and every game operation it certified still certifies.
- **What the Owner decided on 1 December 2026:** all 29 printed special speeds are typed and none is held back. Hover records only what the stat block prints; whether a hovering creature falls when Paralyzed, Unconscious or killed is the GameMaster's call.
- **One reading to check:** the succubus's Shape-Shift entry says its Fly Speed is available only in its true form. The candidate records its Humanoid form as walking 30 ft. with no Fly Speed.

**This is a simulation only.** It is not an Owner acceptance, recording, publication, activation or supersession. This is the review branch `review/c10-creature-speed-preview`, not a PR. Schema 23 exists only here; `main` stays on accepted C9 at schema 22. `SUPERSEDED_ORACLE_SHA256`, `CERTIFIED_RELEASE`, `MANIFEST.in` and `pyproject.toml` are untouched. The preview oracle and the four rendered proposals live in the git-ignored `preview/`; their digests are pinned below and in the builder (`CONSTRUCTED`).

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate C10 | `c10.json` `91cb481a…`; correspondence `5a238253…`; inventory `f51cf5bb…` (`../candidate-c10/`), unchanged |
| Prior: recorded C9 successor | `srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json`, `01729b53…`, read only |
| Schema | `5d-representation-schema-23`, `22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461`; lift `5d-lift-schema-22-to-23` from schema 22, `b073cd4f…` |
| Preview oracle file | `srd-5-2-1-corpus-8781d4e0-a3b-c10-PREVIEW.json`, `b8dd7a3a51b8e22dcb78da3e1b265f03c87caff3b9a262c190f84ae7fdcf36b7` (45,391,417 bytes) |
| Oracle identity | `ae38e83c8718ee88cd4c2644d1b00f7e9b723cfa84d8e32c04b35fac39b2c0f6` |
| Projection | `7670c4b3-6ec0-51a7-b4c4-481858459af5`, payload hash `618a06684cb32bcb6df14998d3f2992bb37d45cd325d8d45b1e55941192c427b` |
| Verification report | `reports/c10-verification.json`, `dfc7bca088fff67cf92bc7ad8bbd2192f815f2547dcf2ba294eb662856e3bbb1` |
| Packet report | `reports/c10-packet.json`, `683f3d8b247739e6cbc02b689e0f8c8ec67560794245e58172075743c708739a` |

| Batch | Accepted C9 proposal → C10 proposal identity | Rendered SHA-256 | Components / facts / claims / rules |
| --- | --- | --- | --- |
| spell-descriptions | `2f296a37…` → `7233013a264d3d1588d747ac5e6e2b3ed6a1a82d7d1edc7a4e1b9d13e41a865b` | `bfca393667f054dc30594c7a58a7da919f58295ae09ab575b6e78f1e163d3019` | 4 / 9 / 9 / 4 |
| magic-items | `b5412d4b…` → `c1f2309c71fa7ffa3a859d45248bf419bc9c6647b4634400e9ed9387caa2ba50` | `0d1e5df71af2f954556acb20a552b7b0fd3b64299db86a9e1d0aea8c283568c3` | 2 / 4 / 4 / 2 |
| monsters | `6445a5b1…` → `6b0a66d7fe85af2365c35491ae8141fa6cd8150c0bfc4d5053339a4a8a01f877` | `4aa791847cb33d9909d9b558c37c6157199e6ff0c74fdec4814a18eaa3fa04c6` | 235 / 429 / 429 / 239 |
| animals | `3c6fa542…` → `6e2389500d55402f96796230d770e42d5d0646285c551d107adcdc236ec28bc4` | `c9e9c90b65b50914d1c59706aa06d694bef7484fa32f02440bb9bb4a8ea6b665` | 95 / 164 / 164 / 95 |

The four are excised and re-accepted in the C9 anchor order, under SIMULATED evidence dated `2026-12-01T00:00:00Z`.

## Counts

| By mode | Speeds | | By schema-23 field | Speeds |
| --- | --- | --- | --- | --- |
| walk | 349 | | hover | 18 |
| fly | 116 | | form | 21 |
| swim | 65 | | variant | 1 |
| climb | 55 | | minimum spell level | 1 |
| burrow | 21 | | GameMaster's choice | 2 |
| **total** | **606** | | | |

- **29 special speeds, 42 facts.** The Owner's 29 are printed entries (hover 17, form 9, GameMaster's choice 1, spell level 1, variant 1). One printed entry can cover several speeds, so they are typed as 42 facts carrying a schema-23 field. None is held.
- **340 expected rules, not 606.** An expected rule names a component, a fact family and the source line. Speeds read from one line share one rule: 336 Speed lines plus 4 Shape-Shift lines.
- Because one rule covers a whole line, a rule alone could not notice one speed dropped from a shared line. The preservation proof therefore also checks that each of the 336 components holds exactly the speeds `c10.json` lists for it (its row facts plus its Shape-Shift facts): 606 compared, all equal, and a Goblin Warrior with one speed removed is detected.

## The 16 Shape-Shift speeds

Sixteen speeds (Imp 5, Quasit 6, Succubus 1, Vampire 4) come from the creature's Shape-Shift entry, not its Speed line. They are recorded on the creature's profile like every other speed, and they cite the Shape-Shift entry printed under the creature's actions as context.

These are the first fact claims in the Rules Package to cite a span that belongs to a sibling component of the same record. The checker admits them, for these reasons:

- `_validate_provenance` checks a fact claim only for an existing span and an admissible role, and a contextual claim is admitted on substantive and supporting-authority spans. All four spans are substantive.
- Chunk coverage applies only to prose-binding claims, not fact claims.
- Authoring already reads spans owned elsewhere as contextual.
- The sibling keeps its single primary claim on the span.
- The sibling holds no `creature_speed` fact, so `_validate_duplicated_fact_authority` does not apply.

| Creature | Sibling component | Span | Speeds |
| --- | --- | --- | --- |
| Imp | actions | `d5961109…` | 5 |
| Quasit | actions | `f7f7dccd…` | 6 |
| Succubus | bonus_actions | `b8877892…` | 1 |
| Vampire | bonus_actions | `b2ee3487…` | 4 |

The same is recorded in `reports/c10-packet.json` under `preservation.sibling_components`. No binding, span or sibling component changes: for each of the four, the proof shows its facts, bindings and claims identical before and after, the span keeping every prior claim and gaining only that creature's contextual speed claims.

## Inputs: read-only reuse, private copies

Copied to `../c10-native-work/inputs/` and digest-checked before use:

- the four accepted C9 proposals (rendered digests pinned in the builder as `ACCEPTED`);
- the release store `rel/afterworlds.db` (`9b427fff…`) and `leaves.json` (`700b502b…`). The store is only ever copied into temporary directories and never opened in place;
- `scripts/common.py` (`20761dc0…`) and `excise.py` (`80a177b3…`), unchanged from the C9 native packet.

The candidate files and the schema-23 patch were not edited to make anything fit.

## Evidence

| Run | What ran | Result |
| --- | --- | --- |
| 1, builder `47eded43…` | `--twice`: four proposals built, chained with SIMULATED evidence, recording the `22→23` lift; built a second time | Byte-identical both times. Every proof passed; the run then stopped on one assertion of mine that expected exactly 14 operations (20 now exist). The assertion was corrected to the statement under "Sequencing"; no proof or output changed |
| 2 | `--verify-existing` | Stopped by the computer for low memory, part-way. Not a proof result; discarded |
| 3, builder `e3e36b90…` | `--verify-existing` (796 s) | `ALL PROOFS PASSED`. Re-derived the four proposals and found them identical to the constructed bytes, then ran preservation, native and sequencing proofs |
| 4, builder `b2414f1e…` (committed) | `--finish-report` (45 s) | `PACKET PROOFS PASSED`. Preservation recomputed and equal to run 3's; native and sequencing results carried under source-segment identity guards |

The committed builder differs from run 3's only by the two pins of run 3's report (`VERIFIED`, `CARRIED_CODE`); run 4 refuses if any carried code segment has moved. `reports/c10-preview.json` is run 1's report: it comes from the run that stopped on the operation-count assertion and predates the per-component speed check, which runs 3 and 4 include.

**Lift.** `verify_lift` proves every accepted payload is byte-identical under schema 22 and schema 23, over all six collections (components, prose bindings, provenance, records, references, relationships). C9 lifted to 23 has an unchanged representation.

**Preservation** (recomputed in run 4):

- untouched acceptance, review-unit and anchor rows are identical and in order;
- the lift list is unchanged except that exactly `22→23` is added;
- spans, bindings, records, relationships, references, policy and resolutions are unchanged;
- the touched review units change only by 340 added `creature_speed` rules;
- 336 components changed, each only by added `creature_speed` facts: 606 added, 0 before;
- each of those components' speed facts equals its `c10.json` facts exactly;
- 606 provenance claims added (50,942 → 51,548), one contextual claim per speed, none removed;
- no handling changes;
- the four Shape-Shift sibling components are unchanged;
- every collection delta equals the proposal delta.

**Native proofs** (run 3):

- `validate_candidate` returns 0 findings;
- each wrong version is refused with the matching finding:
  - a changed Speed figure;
  - hover on a walking Speed;
  - two conditions on one speed;
  - the same mode twice in one form;
  - a GameMaster's choice of only one speed;
  - a speed on a component that is not a creature;
  - a Shape-Shift speed claimed as primary on the sibling's span (conflicting primary claims);
  - a schema-22 declaration holding a hover fact (the whole preview declared at schema 22 has 43 violations; at schema 23, none);
- persist → reconstruct → re-identify is clean for the preview and for lifted C9, in a private store copy;
- the preview's own publication gate passes;
- lifted C9 is refused against the preview, and the reverse.

**Sequencing** (run 3):

- `main` still selects C9 at schema 22, and its projection `3703faf5-8b51-5c3f-b28c-b378b005f7bf` is the certified release;
- 20 executable operations now exist. The 14 from the C9 packet still certify on C9. 19 of the 20 certify on C9;
- `contest` refuses `missing_authority`. This is by design: it needs the Owner-adopted S1 component, and this check runs with no overrides. It is not a schema effect;
- the preview projection is not `CERTIFIED_RELEASE`, and every operation refuses on it. So schema 23 can land only together with a recorded C10 successor and recertification.

| Operation | In the C9 packet | On C9 | On the preview |
| --- | --- | --- | --- |
| `begin_turn` | yes | certified | incompatible_certification |
| `contest` | no | missing_authority | incompatible_certification |
| `creature_attack` | yes | certified | incompatible_certification |
| `creature_move` | no | certified | incompatible_certification |
| `creature_save_effect` | yes | certified | incompatible_certification |
| `creature_species` | yes | certified | incompatible_certification |
| `death_saving_throw` | yes | certified | incompatible_certification |
| `decline_reaction` | no | certified | incompatible_certification |
| `difficulty_check` | yes | certified | incompatible_certification |
| `end_encounter` | no | certified | incompatible_certification |
| `end_turn` | yes | certified | incompatible_certification |
| `fixed_dc_check` | yes | certified | incompatible_certification |
| `initiative` | yes | certified | incompatible_certification |
| `knockout_recovery` | yes | certified | incompatible_certification |
| `leave_encounter` | no | certified | incompatible_certification |
| `stabilize` | yes | certified | incompatible_certification |
| `stable_recovery` | yes | certified | incompatible_certification |
| `start_encounter` | no | certified | incompatible_certification |
| `tool_check` | yes | certified | incompatible_certification |
| `weapon_attack` | yes | certified | incompatible_certification |

The six operations added since the C9 packet are `contest`, `creature_move`, `decline_reaction`, `end_encounter`, `leave_encounter` and `start_encounter`.

## Checks

- Tests on the patched build: 1,701 passed.
- black and ruff: clean on the builder and the patched files.
- mypy: the builder is clean. One error remains, in the unchanged C9 `issue-15b-c9-native/scripts/common.py:92` (`no-any-return`), which this packet imports and pins by digest and so leaves as it is. `mypy src/` (the repo's gate) is clean on the patched source. Tests are outside that gate: run on its own, the patch's new test file shows 4 errors of its own plus the test folder's usual missing-stub errors, as untouched test files do. The patch was not edited.
- detect-secrets: no findings in the builder, this README, or the patched source and tests. It does flag SHA-256 digests, which are not secrets, in the three JSON reports here and in two lines the patch adds to `tests/ingestion/mechanical/data/bounded_oracle.json` (the schema 22 and 23 hashes). JSON cannot carry an allowlist comment, and the C9 packet's reports are flagged the same way; `.secrets.baseline` was left untouched.

## Reproduce

Run from this checkout, with `src` first on `PYTHONPATH`:

```
venv/Scripts/python.exe .claude/review-notes/issue-211-creature-speed/native/build_c10_preview.py --inputs ../c10-native-work/inputs --twice            # construction
venv/Scripts/python.exe .claude/review-notes/issue-211-creature-speed/native/build_c10_preview.py --inputs ../c10-native-work/inputs --verify-existing  # native proofs
venv/Scripts/python.exe .claude/review-notes/issue-211-creature-speed/native/build_c10_preview.py --inputs ../c10-native-work/inputs --finish-report    # packet report
```

`--verify-existing` needs several gigabytes of free memory and about 13 minutes.

## Not done (held)

- Owner acceptance of this packet.
- Recording a C10 successor.
- Landing schema 23 on `main`.
- Recertifying the operations.
- Any publication, activation, PR or merge.
