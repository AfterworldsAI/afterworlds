# C25 recording (#231): recorded and selected in the worktree

## Status (2026-12-18 Pacific)

- **Approval.** Codex approved the C25 preview and its source readings under the Owner's standing delegation. The Owner did not approve it personally.
  - Receipt: `codex-approval-2026-12-18.md`.
  - Machine copy: `codex-approval.json` (`f40917df…5ba9`), with `approver_is_owner` false.
- **Done in the worktree** on `crd-15d/m1-inspiration-c25`: C25 is recorded, verified and selected.
- **Not done:** no Git writes, pushes, publication or activation.
- **Belongs to the capability worker:** `CERTIFIED_RELEASE`, governing pins and certification. Coordination is in `.claude-pr/m1-award-scratch/cert.md`.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json`, SHA-256 `f0bb90a4…d54c`, recorded 2026-12-19T04:38:11Z (2026-12-18 Pacific) |
| Base | recorded C24 `b7216657…acdb` (projection `6f4cce5b-…`, schema 36). It is now superseded by digest and kept byte for byte. |
| Identity / projection | `64c513fe…4482` / `bca371d8-c6cb-56de-a846-c5a08bf1e119` (payload `7a32ab40…d5b4`) |
| Schema | `5d-representation-schema-37` (`10d8d40c…93ac`), lift `5d-lift-schema-36-to-37` |
| Approved preview | `97e3e382…df86`. It is a simulation and is preserved, git-ignored, in `../native-c25/preview/`. |
| Packet | `../native-c25/` with `../candidate-c25/`. It ran on base `fb8428f3` and was never committed. |
| Touched batches | `checks-actions-rests` (C23 `5a0c4b65…` → `404efcc4…`) and `classes` (C24 `226387df…` → `abc143bb…`) |

## What C25 types

C25 types 8 facts on 6 components, using the seven families new in schema 37:

| Component | Family |
| --- | --- |
| The GameMaster's Heroic Inspiration award | `heroic_inspiration_award` |
| Aura of Protection (three facts) | `feature_aura`, `aura_save_bonus` and `aura_benefit_exclusivity` |
| Aura Expansion | `aura_size_replacement` |
| Aura of Courage and Aura of Devotion | `aura_condition_immunity` |
| Mindless Rage | `condition_immunity_while_active` |

- There is no applicability.
- Four `prose_bound` components move to `mixed`. Aura of Devotion and Mindless Rage were already `mixed`.
- The award keeps its `gamemaster_latitude` prose.
- Only the touched batches' reviewer, time and rule differ from the preview. The other twenty-two batches' rows equal C24's.

## How C25 differs from the C24 process

**The packet is uncommitted.** The run had no Git writes, so `guard.bind_to_digests` replaces C24's `bind_to_commit` and `committed_bytes`.

- `HEAD` must be the approved commit `fb8428f3`, which is also the packet's `checkout.head`.
- The builder, the delta check, the schema patch, raw C25 and both reports must each equal the digest pinned in the approval copy. The receipt states every one of those digests.

**The packet digests are the recording session's own record.** Codex's sentence names only the preview, the oracle identity, schema 37 and the base revision.

**The sentence has two parts the C24 guard did not admit.**

- It names two digests, preview then oracle identity, in that order.
- Its disclaimer has a leading comma.

`guard.check_sentence` admits exactly that, and any other negation still refuses. `tests/test_guard.py` covers both directions, plus digest binding, write-once and the recorder refusing before import (91 tests).

**The rule wording changes.** The recorded rule calls the packet "uncommitted … run on base fb8428f3 … bound by on-disk SHA-256" rather than "at" a commit.

## Schema 37 in `src`

Before recording, `.claude-pr/m1-award-scratch/land_schema37.py` landed the approved patch's four files: `representation.py`, `projection.py`, `schema_lift.py` and `validation.py`.

- Each file was checked equal to HEAD first.
- Each was then copied from the sandbox the builder pins (`SANDBOX_PINS`).
- `../native-c25/apply_patch.py` with `schema37.patch` reproduces the sandbox from a fresh export of HEAD.

The recorder checks the four files against `SANDBOX_PINS` before importing the builder. After both runs, rerunning `land_schema37.py` reported each file "already landed" at its pin.

## Evidence

**`record.out.txt` and `recorded-followup.json` (`b29cf7a9…e5f6`): the record run.**

- Every pin matched, and `validate_candidate` reported 0 findings.
- Reconstruction was clean: the payload was identical and the projection re-identified as the same.
- The publication gate passed on a private store copy.
- Evidence changed only on the two touched batches: 2 batch rules, 1,153 records and 43 review-unit records.

**`verify-rerun/`: the same command in verify mode against the recorded file.** It writes nothing but its own follow-up.

- Files: `recorded-followup.verify.json` (`084d7ecd…cee`) and `verify.out.txt`.
- The successor SHA is the same, `f0bb90a4…d54c`.

The 23 prior oracle files were hashed before the run (`.claude-pr/m1-award-scratch/oracles-before.json`) and after it. They are byte-identical.

## Selection

These changes select C25 (`.claude-pr/m1-award-scratch/select_c25.py`):

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C24 `b7216657…`.
- `MANIFEST.in` and `pyproject.toml` ship C25 and exclude C24.
- `oracles/README.md` is updated.
- The publication, packaging, selector, succession, committed-authority, subclass-refusal and XP-advancement pins move to C25.
- The selected-release pins move to C25: `movement_support.py`, `test_creature_reward_family`, `test_initiative_roster` and `test_sunlight_determination`.

## Schema 37 test controls

These are the historical lift controls:

- `_schema_pins` (current schema 37; unminted schema 38; crossing 36 → 37).
- The bounded oracle's lift chain and schema.
- The lift lists in `test_character_origins_feats_proposal` and `test_reference_alternatives`.
- `EXPECTED_SCHEMA_HASH`.
- The schema-version pins in rounds 7 and 9 and in schema 12.
- `test_schema_version_legality`: schema 36 refuses the C25-only families, schema 37 admits them, and `(schema 36, its hash)` is a recognized contract.
- `test_fact_families`.

`test_subclass_refusal_at_authority_seams` audits the new tuple field `ConditionImmunityWhileActiveFact.conditions`, reaching it through the recorded Mindless Rage fact.

`tests/ingestion/mechanical/test_aura_and_award_facts.py` covers the payload boundary for the new families: round trip, schema 36 refusing them and 37 admitting them, wrong shapes, and placement.

## Certification (2026-12-19)

The capability worker moved `capability.CERTIFIED_RELEASE` to `bca371d8-…` and re-pinned `AWARD_FINGERPRINT`. This folder did not make that change; see `.claude-pr/m1-award-scratch/cert.md`.

That note reports both runtime blockers addressed in the working tree:

- the award accepts the field-less fact and certifies first;
- `auras.py` now checks release authority.

`tests/pipeline/rpg/test_auras.py`'s fixture fix remains with the auras worker.

## Formatting-only change after recording

After both runs, Black reformatted one dict entry in `src/.../representation.py`: a parenthesised wrap became one line. The evidence is in `black-representation.json`.

- The AST is identical, and the schema-37 version and hash are unchanged.
- The selected oracle identity is `64c513fe…` and the projection is `bca371d8-…`, both unchanged.
- The file's SHA-256 moves `5bcdb376…` → `ad836794…`.
- `../native-c25/schema37.patch` and the builder's `SANDBOX_PINS` are left as approved. A future rerun of `record_successor.py` would therefore refuse at the representation pin. Apply the patch to HEAD and Black-format the result to reproduce the tree.

## Boundary

These are not edited here:

- `capability.py`: `CERTIFIED_RELEASE`, versions, fingerprints, manifest and `GRANT_BASELINE`;
- the governing and certification pins (`tests/pipeline/rpg/test_certification*`);
- AC1;
- the inventory migration and `test_srd_inventory.py`;
- the runtime and its tests.

These stay unchanged: the prior oracles, the C24 evidence, the C25 candidate, the native packet and `schema37.patch`.

`.gitattributes` marks `schema37.patch` `-text -whitespace`, as it does for C24's patch.
