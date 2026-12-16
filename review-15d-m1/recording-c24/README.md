# C24 recording (#231): recorded and selected in the worktree

## Status (2026-12-16)

- **Approval.** Codex approved C24 under the Owner's standing delegation; the Owner did not approve it personally.
  - Receipt: `codex-approval-2026-12-16.md`.
  - Machine copy: `codex-approval.json` (`fdd19e7c…6ca3`), with `approver_is_owner` false.
- **Done in the worktree** on `crd-15d/m1-combat-contributors`: C24 is recorded, verified and selected.
- **Not done:** no Git writes, pushes, publication or activation.
- **Recertification** belongs to the capability engineer and is not part of this folder.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c24.json`, SHA-256 `b7216657…acdb`, recorded 2026-12-16T07:06:43Z |
| Base | recorded C23 `feef6b38…224c` (projection `4e35ede4-…`, schema 35). It is now superseded by digest and kept byte for byte. |
| Identity / projection | `2752ad81…f367` / `6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57` (payload `008be184…bd97`) |
| Schema | `5d-representation-schema-36` (`4b003105…7952`), lift `5d-lift-schema-35-to-36` |
| Approved packet | `../native-c24/` at `d16b6780`. The reviewed preview `ad7fa0f4…` is a simulation and is preserved. The schema patch is `schema36.patch` (`5493d062…`). |
| Touched batches | `magic-items` (C16 `9ac01e7d…` → `73da1705…`), `character-origins-feats` (C23 `6f1c9778…` → `ad3f739b…`), `classes` (C23 `8a4242b9…` → `226387df…`) |

## What C24 types

C24 types 12 facts on 9 components.

Nine facts use the eight families new in schema 36:

- Heroic Warrior: `heroic_inspiration_turn_gain`.
- Heroic Rally: `turn_start_hit_point_regain`.
- Thaumaturge and Magician: `ability_check_bonus`.
- Slow Fall: `fall_damage_reduction`.
- Dark One's Blessing: `kill_temporary_hit_points`.
- The Orc's Relentless Endurance: `zero_hit_point_alternative` and `uses_until_rest`.
- The Ring of Feather Falling: `slowed_descent`.

Three facts use accepted families:

- Remarkable Athlete's two Advantages (`advantage`).
- Slow Fall's Reaction (`action_economy`).

There is no applicability. Six `prose_bound` components move to `mixed`; the other three were already `mixed`.

Only the touched batches' reviewer, time and rule differ from the preview. The other twenty-one batches' rows equal C23's.

## Schema 36 in `src`

Before recording, `.claude-pr/c24-scratch/land_schema36.py` landed the approved patch's four files: `representation.py`, `projection.py`, `schema_lift.py` and `validation.py`.

- Each file was checked equal to HEAD first.
- Each was then copied byte for byte from the sandbox the builder pins.
- `verify_patch.py` confirms that the patch applied to HEAD reproduces the four pinned files.

The recorder checks the shared `src` against the builder's `SANDBOX_PINS`, reading them with `guard.builder_sandbox_pins`. It then runs the approved builder with `--sandbox <repo>/src`.

## Evidence

**`record.out.txt` and `recorded-followup.json` (`d6bba4ce…2a3d`): the record run.**

- Every pin matched, and `validate_candidate` reported 0 findings.
- Reconstruction was clean: the payload was identical and the projection re-identified as the same.
- The publication gate passed.
- Evidence changed only on the three touched batches: 3 batch rules, 2,539 records and 340 review-unit records.

**`verify-rerun/`: the same command in verify mode against the recorded file.**

- Files: `recorded-followup.verify.json` (`ec482e81…e8fe`) and `verify.out.txt`.
- The successor SHA is the same.

## Selection

These changes select C24:

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C23 `feef6b38…`.
- `MANIFEST.in` and `pyproject.toml` ship C24 and exclude C23.
- `oracles/README.md` is updated.
- The publication, packaging, selector, succession, committed-authority, subclass-refusal and XP-advancement pins move to C24.
- The selected-release pins move to C24: `movement_support.py`, `test_creature_reward_family`, `test_initiative_roster` and `test_sunlight_determination`.

`capability.CERTIFIED_RELEASE` names `6f4cce5b-…`. The capability engineer switched it, coordinated through `.claude-pr/c24-scratch/recorded.md`.

## Schema 36 test controls

These are the historical lift controls:

- `_schema_pins` (current schema 36; unminted schema 37; crossing 35 → 36).
- The bounded oracle's lift chain.
- The lift lists in `test_character_origins_feats_proposal` and `test_reference_alternatives`.
- `EXPECTED_SCHEMA_HASH`.
- The schema-version pins in rounds 7 and 9 and in schema 12.
- `test_schema_version_legality`: schema 35 refuses the C24-only families, schema 36 admits them, and `(schema 35, its hash)` is a recognized contract.
- `test_fact_families`.

These are the tuple-field controls:

- `test_subclass_refusal_at_authority_seams` audits the two new tuple fields: `AbilityCheckBonusFact.skills` and `UsesUntilRestFact.regained_on_finishing`.
- It reaches them through the recorded Thaumaturge and Relentless Endurance facts.

`tests/ingestion/mechanical/test_combat_contributor_facts.py` covers the payload boundary for the new families: round trip, schema 35 refusing them and 36 admitting them, wrong shapes, and placement.

## Approval wording

The relayed sentence reads: "I, Codex, approve C24 preview COMMIT SHA256 PREVIEW under schema 36 using Owner standing delegation, not personal Owner approval. Record and select this C24 …".

`guard.py` admits this form in three parts:

- the "I, Codex," opening;
- the "Record and select this C24" directive;
- that one disclaimer, verbatim and once.

Any other negation still refuses. `tests/test_guard.py` covers both directions.

## Boundary

The capability engineer owns these, and they are not edited here:

- `capability.py`, its manifest and fingerprints, and `GRANT_BASELINE`;
- `tests/pipeline/rpg/test_certification*` and `test_bounded_checks`' manifest version;
- recertification;
- runtime work;
- the inventory and `test_srd_inventory.py`.

These stay unchanged: the C23 evidence, the C24 candidate, the native packet and `schema36.patch`.

`.gitattributes` marks `schema36.patch` `-text -whitespace`, so `git diff --check` does not flag the single-space blank context lines that unified diffs carry. The file's bytes are unchanged.
