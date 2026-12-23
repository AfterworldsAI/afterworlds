# C26 recording (#231): recorded and selected in the worktree

## Status (2026-12-21 Pacific)

- **Approval.** Codex approved the C26 preview and its source readings on 2026-12-20 Pacific, under the Owner's standing delegation. The Owner did not approve it personally.
  - Receipt: `codex-approval-2026-12-20.md` (`f4a7ec0f…a34c`).
  - Machine copy: `codex-approval.json` (`dd2eb5b1…c47a`), with `approver_is_owner` false.
- **Done in the worktree** on `crd-15d/m1-combat-styles` at `ee8e56a7`: schema 38 has landed, and C26 is recorded and selected.
- **Not done:** no Git writes, pushes, publication or activation.
- **Belongs to the cert session:** `CERTIFIED_RELEASE`, governing pins and certification. Coordination is in `.claude-pr/m1-styles-scratch/record.md` and `cert.md`.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c26.json`, SHA-256 `66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440`, 46,105,887 bytes |
| Recorded | 2026-12-21T10:32:36Z (02:32, 21 Dec Pacific) |
| Base | recorded C25 `f0bb90a4…d54c` (projection `bca371d8-…`, schema 37). It is now superseded by digest and kept byte for byte. |
| Identity | `b9d65f1020bf12e8e188989f7bd63e806463ec59dfde6246c533ee39069b3b70` |
| Projection | `e2a302e9-ace9-542f-93cb-ba29ed6a16ca` |
| Payload | `3e873eed6a2f26b17a047435c0afaaed90cd3b9030585f4f7609d3ef2977a35d` |
| Schema | `5d-representation-schema-38` (`b919a86f…3f29`), lift `5d-lift-schema-37-to-38` |
| Approved preview | `0256ded8…7815`. It is a simulation and is preserved, git-ignored, in `../native-c26/preview/`. |
| Touched batches | `monsters` (C21 `6362b43f…` → `7120c62e…`), `character-origins-feats` (C24 `ad3f739b…` → `ea68ce34…`) and `classes` (C25 `abc143bb…` → `141320dc…`) |

C26 types 15 facts on 15 components; see `../native-c26/README.md`. 13 components move from `prose_bound` to `mixed`. The Champion feature and the Troll's traits were already `mixed`.

## Native reproduction reused, not rerun

The native peer's second run used the Black-formatted builder (`4935b163…895e`). It wrote `../native-c26/reports/c26-preview.json` (`dd145618…6131`) at 00:55:58 PST on 21 Dec.

Before anything was mutated, `.claude-pr/m1-repair-scratch/c26rec/write_approval.py --check` verified the following:

- `HEAD` and the branch are as approved.
- The report's builder digest equals the builder on disk.
- The preview, identity, schema, projection and payload are as approved, and the preview's own gate passed.
- `validate_candidate` found nothing.
- The base is C25.
- The three proposals are as approved, by identity and by rendered digest on disk.
- The sandbox proof holds: only the four pinned files differ from `ee8e56a7`.
- No uncommitted ingestion code was in the run.
- The delta report (`f6ec090d…`) says "all checks passed".

Compared with the superseded first report (unformatted builder), only `builder_sha256` and the checkout's list of peers' dirty files differ.

## How it differs from C25

**Three touched batches.** They are given as three `--accepted` proposals:
- `native-c21/preview/monsters-C21-PROPOSAL.json`;
- `native-c24/preview/character-origins-feats-C24-PROPOSAL.json`;
- `native-c25/preview/classes-C25-PROPOSAL.json`.

**Paths.**
- The raw candidate is inside the packet: `native-c26/candidate/c26.json`.
- The delta key is `recorded_c25_sha256`.

**Unchanged from C25:** the guard, the sentence form, binding by digest and write-once.
- `guard.py`, `record_successor.py` and `tests/test_guard.py` are C25's with the names moved on.
- `tests/test_guard.py`: 91 passed.

**Sandbox.** The recorder imports the builder with `--sandbox src`. This is the shared `src` with schema 38 landed, and its four files were held to `SANDBOX_PINS`.
- The shared `src` also holds peers' uncommitted non-ingestion edits, as it did for C25. The construction imports only ingestion and persistence modules.
- The packet itself ran on a pristine export of `ee8e56a7` plus the patch.

## Schema 38 in `src`

`.claude-pr/m1-repair-scratch/c26rec/land_schema38.py` replaced the four files: `representation.py`, `projection.py`, `schema_lift.py` and `validation.py`.
- Each was first checked equal to its `ee8e56a7` blob.
- Each was copied from a pristine sandbox (`export_sandbox.py` + `apply_patch.py`) whose files equal the builder's `SANDBOX_PINS`.
- The patched files were already Black- and Ruff-clean, so C25's post-record pin drift does not recur.

## Evidence

**`record.out.txt` and `recorded-followup.json`: the record run.**
- Every pin matched.
- The comparison with the preview shows evidence changes only on the three touched batches: 3 batch rules, 4,339 records and 483 review-unit records.
- The 21 untouched batches equal C25's, in order.
- `validate_candidate` found 0 findings.
- Reconstruction was clean, and the projection re-identified as `e2a302e9-…`.
- The publication gate passed on a private store copy.

**`verify-rerun/`: the same command in verify mode.** See the results below.

**Prior oracles.** The 24 prior oracle files were hashed before the landing and after the record run (`.claude-pr/m1-repair-scratch/c26rec/oracles-before.json`). They are byte-identical.

## Selection

`.claude-pr/m1-repair-scratch/c26rec/select_c26.py` made these changes:

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C25 `f0bb90a4…`.
- `MANIFEST.in` and `pyproject.toml` ship C26 and exclude C25.
- `oracles/README.md` is updated.
- The selector, succession, packaging, publication, committed-authority, subclass-refusal and XP-advancement pins move to C26.
- The selected-release pins move to C26: `movement_support.py`, `test_initiative_roster`, `test_creature_reward_family` and `test_sunlight_determination`.

## Schema 38 test controls

`.claude-pr/m1-repair-scratch/c26rec/edit_controls38.py` made these changes:
- `_schema_pins`: current schema 38, unminted 39, crossing 37 → 38.
- The bounded oracle's lift chain and schema.
- The lift lists in `test_character_origins_feats_proposal` and `test_reference_alternatives`.
- `EXPECTED_SCHEMA_HASH`.
- The rounds 7 and 9 and schema 12 version pins.
- `test_schema_version_legality`: 37 refuses the C26-only families, 38 admits them, and `(schema 37, its hash)` is a recognized contract.
- `test_fact_families`.

New: `tests/ingestion/mechanical/test_fighting_style_and_limb_facts.py` covers the payload boundary of the 8 schema-38 families:
- round trip;
- 37 refusing them and 38 admitting them;
- wrong shapes;
- placement.

## Boundary

These are not edited here:
- `capability.py`, including `CERTIFIED_RELEASE` (still C25's `bca371d8-…` until the cert session moves it);
- `test_certification*`;
- the inventory and `test_srd_inventory.py`;
- the runtime and its tests, including `test_inspiration_award.py` and `test_m1_c25_regressions.py`, which pin the C25 projection;
- the frontend.

These stay unchanged: the prior oracles, the C25 evidence, the native C26 packet and `schema38.patch`.
