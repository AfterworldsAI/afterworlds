# C22 recording (#231): recorded and selected

**Status (2026-12-13).** Codex approved C22 under the Owner's standing delegation. The receipt is `codex-approval-2026-12-13.md`; its machine copy is `codex-approval.json`, with `approver_is_owner` false. C22 is recorded, selected and recertified locally. Not committed, pushed, published or activated.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c22.json`, SHA-256 `294a6e72…9f26`, 46,058,768 bytes, recorded 2026-12-14T04:15:36Z |
| Base | recorded C21 `53e9da06…5832` (projection `cb7617d4-…`, schema 33), now superseded by digest |
| Identity / projection | `14882453…b572` / `b5bfe933-af4c-502d-aa38-b0f195b356df` (payload `b4031e08…163e`) |
| Schema | `5d-representation-schema-34`, lift `5d-lift-schema-33-to-34` |
| Approved packet | `../native-c22/` at `fb95b3ea`; reviewed preview `483d21b0…f3f4` (a simulation, preserved) |
| Touched batches | `character-origins-feats` (C19 `6f4d4c4e…` → `0fc722d1…`), `classes` (C21 `237d3c2d…` → `561a7651…`) |

C22 types 55 sheet grants on 23 components of nineteen species, feat and class feature records: 36 `damage_response_grant`, 13 `speed_grant`, 3 `speed_increase`, 1 `condition_save_advantage` (all four families new in schema 34) and 2 `unarmored_armor_class` (C19's family: the Monk's and Draconic Resilience's bases). Each grant carries typed authority (standing, conditional or rest-selected). There is no applicability. The 19 handling moves land on `mixed`.

Only the touched batches' reviewer, time and rule differ from the preview. The other twenty-two batches' rows equal C21's.

## Evidence

- `record.out.txt`, `recorded-followup.json` (`becde09d…`): the record run. Every pin matched, `validate_candidate` reported 0 findings, reconstruction was clean (identical payload, reidentified projection) and the publication gate passed.
- `verify-rerun/`: the same command in verify mode against the recorded file. The successor SHA is the same.
- `recert/diagnostic-variant-input.json` (`9db6e3b3…`): frozen while C21 was still selected, from `test_trait_legality:c22_index`.
- `recert/behaviour-matrix.json` with `matrix.out.txt` (`3f653b5d…`).
- `recert/governing-components.json` with `governing.out.txt` (`79f45a8d…`). This is the data-only run: no governing set or fingerprint moved with the data.
- `recert/placements-rerun/governing-components.json` (`6b5752b3…`) with `recert/governing-placements.out.txt`. This is the same script, rerun beside the data-only run after the START/JOIN change below. It records the four placement rows in `start_encounter` and `join_encounter` (identical on C21 and C22). Its `begin_turn` pin is superseded by the next run.
- `recert/steed-rerun/governing-components.json` (`ada5a243…`) with `recert/governing-steed.out.txt`: rerun again after `begin_turn` gained Find Steed's effect. Every current pin equals the evidence, and recertification passed.

## Focused tests (diagnostics, `--no-cov`; not full gates)

- Batch A, before the certification change: 1779 passed, 1 failed (`test_oracle_succession`'s family count). After the fix, that test passes alone.
- After the certification change:
  - `test_certification.py`: 377 passed;
  - combat entry, published-release entry and sunlight, encounters, printed Initiative, created-creature turn, roll-source certification and the certificate's version test: 113 passed.
- After the steed and grant changes (2026-12-14), only the affected tests:
  - `test_certification.py -k "steed or turn_start or placement or c22 or superseded_c10 or superseded_c9_successor_is or superseded_c8_successor_is or every_executable or begin_turn"`: 99 passed;
  - the new `test_c22_grant_certification.py`, plus `test_c22_grant_runtime`, `test_created_creature_turns`, orchestrator `test_created_creature_turn`, `test_ac1_contributor_comparison`, `test_rage_target_provenance` and `test_movement_conditions`: 315 passed.
- After the grant baseline (2026-12-14): `test_c22_grant_certification.py` (with the removed-grant negatives and positives), the baseline drift pin, `test_c22_grant_runtime`, `test_rage_target_provenance`, `test_movement_conditions` and `test_ac1_contributor_comparison`: 277 passed.

## Selection

These changes select C22:

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C21 `53e9da06…`;
- `capability.CERTIFIED_RELEASE` names `b5bfe933-…`;
- `MANIFEST.in` and `pyproject.toml` ship C22 and exclude C21;
- `oracles/README.md`;
- the publication, packaging, selector and succession test pins.

`test_oracle_succession`: C22 reuses C19's `unarmored_armor_class` family, so the check "each schema's new families hold nothing else" now also counts the reviewed facts of later candidates in an earlier candidate's families. C22's own check is unchanged.

## Certification (`capability.py`)

**Initiative placements (`.claude-pr/initiative-m1-scratch/certificate.md`).** `start_encounter` and `join_encounter` read C11's created-creature turn on `spells.{animate_objects,find_steed,giant_insect,summon_dragon}/effect` (`created_turns.placement`). These four join `_ENCOUNTER_PROCEDURE`:
- Their shared fingerprint moves `1d5a47f9…` → `7e97c9a9…8100`, computed under C22. That fingerprint was published under `15b-manifest-13` on `origin/main`, so `MANIFEST_VERSION` is `15b-manifest-14`.
- The inputs and effects wording comes from the certificate's §4. The `EXCLUSIONS` line is narrowed to placements beyond the four.
- Recomputed per superseded successor (not inferred), START and JOIN differ from the pin only before C11 (C8–C10). They join `MOVED_BY_C11`.

**A steed's turn start (certificate addendum, D2 a).** `begin_turn` reads Find Steed's placement for a steed's own turn (`created_turns.own_turn`, from `adapter._edge_subject` after it certifies `begin_turn` under the steed's binding):
- `spells.find_steed/effect` governs `begin_turn` only, not `_TURN_PROCEDURE`, which `end_turn` shares.
- The fingerprint moves `56bb5622…` → `fb05ee38…2055`, computed under C22 and equal to the addendum's value. It stays in the same unpublished `15b-manifest-14`.
- On C11 it equals the pin; on C10 it differs, so `begin_turn` joins `MOVED_BY_C11`.
- The BEGIN_TURN inputs and effects carry the addendum's wording. START's inputs carry the corrected steed sentence and the sustaining-effect clause, and its effects carry the unridden steed. JOIN is unchanged.
- Tests:
  - Find Steed governs `begin_turn` but not `end_turn` or the death save, and no other placement governs `begin_turn`.
  - An override of it, or one omitting its placement fact, refuses `begin_turn` with `INCOMPATIBLE_CERTIFICATION`; `end_turn` stays certified.
  - A binding without it is `MISSING_AUTHORITY`.
  - Another spell's override leaves `begin_turn` certified.

**C22 consumers (dispositions).** No C22 component joins a shared set, since each is per-subject authority.

| Consumer | Reads C22? | Disposition |
|---|---|---|
| Armor Class (`defense._character_ac`) | yes: `unarmored_armor_class` on `classes.monk.unarmored_defense`, `…draconic_resilience` | already safe. `certify_template` certifies every typed base held (`source:<record>`), and an override refuses with `INCOMPATIBLE_CERTIFICATION`. New negative: `test_an_override_of_a_c22_armor_class_base_refuses_the_target` |
| Damage to a character, from any attack, fall or save effect (`defense.grant_responses`) | yes: `damage_response_grant` on the species and the features and feats held | **patched.** It certified a grant only where the grant applied; now it certifies every record whose grant it reads, before the type, option and light filters. Negatives: Night Spirit in Bright Light; Dwarven Resilience on Fire damage. A record carrying no grant (a house-ruled Rage, not raging) stays playable. Digests are not added to the record's provenance (`grant_responses` returns responses only) |
| Saves (`saves._condition_saves`) | yes: `condition_save_advantage` (Dwarven Resilience) | **patched.** It certified only when the Advantage applied, though executing the trait lifts its hold. Now it certifies each executed trait the save reads (its hold relevant or its fact applying). Negative: a retargeted Advantage on a Poisoned save refuses; a Dexterity save without conditions stays uncertified |
| Speed (`spatial_turn.price_character`) | yes: recorded `speeds` sources; `speed_increase` / `speed_grant` of held features; worn armor | **patched.** New `speed_authorities` certifies each recorded Speed's source, each held record typing a Speed fact (even where it is inert) and the worn armor. An override holds the move with `SPEED_OVERRIDDEN`; a missing record holds it as unvalidated. Negatives: Fast Movement, applying and inert in Plate; a species source; worn Chain Mail. An unheld feature's override still prices. Moves carry no certificate, so the digests are checked, not recorded |
| Initiative, checks (`checks.py`, `encounters.py`, `created_turns.py`) | no C22 component (their Goliath and Halfling keys are other components) | already safe: reads none. Their C11 placements are governed (START, JOIN, BEGIN_TURN above) |

**An override that removes a held grant (closed 2026-12-14).** Classification: AC5 already settles that deleting a governing input invalidates certification, and the accepted dependency list belongs to capability certification. No Owner Decision is needed.

`capability.GRANT_BASELINE` lists, per family, each component the certified release types the grant on and how many facts it carries. `require_grant_baseline` compares a reader's held records against it and refuses with `INCOMPATIBLE_CERTIFICATION` when the effective count differs. That covers a grant an override removed (marked, or a bare removal with no trace) and one an override added.

| Defect-family sibling (a typed per-subject grant folded in, nothing left to certify once it's removed) | Disposition |
|---|---|
| Damage `grant_responses`: `damage_response_grant`, species and held features | **patched**: baseline checked before any grant is read |
| Move `speed_authorities` → `price_character`: `speed_increase`, `speed_grant`, held features | **patched**: the move is held (`SPEED_OVERRIDDEN`) |
| Species Speed (recorded `speeds` sources) | already safe: `speed_hold` holds a recorded Speed its source no longer grants (`trait_legality.failures`) |
| AC `_character_ac`: `unarmored_armor_class` | already safe: a held base in `ARMOR_CLASS_CONTRIBUTORS` with no typed base refuses (an armored Monk's base is inert either way) |
| Saves `_condition_saves`: `condition_save_advantage` | already safe: an unexecuted trait falls back to its `SAVE_CONTRIBUTING_TRAITS` hold |
| Recorded damage responses `_explained` | already safe: a removed grant no longer explains the entry, which refuses |

Records outside the baseline are never compared: a house-ruled Rage on a Barbarian who isn't raging stays playable, including with Rage's own Resistance removed. `test_the_grant_baseline_is_exactly_the_selected_releases` pins the baseline to the selected release, component by component, in both directions, so a later recording that moves a grant fails it.

## Boundary

- These belong to peers and are not edited here:
  - inventory (`docs/architecture/issue-15d-srd-inventory/inventory.json` still binds C21 and `15b-manifest-13`, with the old `EXCLUSIONS` text);
  - `test_srd_inventory.py`'s C21 pins;
  - the in-memory C22 overlays in `test_trait_legality` and `test_base_armor_class_legality`.
- Patched in peer-owned runtime files at the user's direction (2026-12-14): `defense.py`, `saves.py` and `spatial_turn.py`, certification only.
- `docs/architecture/issue-15d-srd-playability.md` still describes C21 and `-13`.
- The C21 evidence, the candidate and the native packet are unchanged. Not committed or pushed.
