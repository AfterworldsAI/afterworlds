# C27 recording (#231): recorded and selected in the worktree

## Status (2026-12-24 Pacific)

- **Approval.** Codex approved the C27 preview and its source readings on 2026-12-24 Pacific, under the Owner's standing delegation. The Owner did not approve it personally.
  - Receipt: `codex-approval-2026-12-24.md` (`b70b591e…a568`).
  - Machine copy: `codex-approval.json` (`6e8bbab8…b5cc`), with `approver_is_owner` false.
- **Done in the worktree** on `crd-15d/m1-reaction-choices` at `08ffd5e7`: schema 39 has landed, and C27 is recorded and selected.
- **Not done:** no Git writes, pushes, publication or activation.
- **Belongs to the cert session:** `CERTIFIED_RELEASE`, governing pins and certification. Coordination is in `.claude-pr/m1-styles-scratch/record27.md` and `cert27.md`.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json`, SHA-256 `919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b`, 46,113,819 bytes |
| Recorded | 2026-12-25T06:55:56Z (22:55, 24 Dec Pacific) |
| Base | recorded C26 `66910f56…9440` (projection `e2a302e9-…`, schema 38). It is now superseded by digest and kept byte for byte. |
| Identity | `aff0d9f988f4789263ffae7fa2c6e3f8360455087bc9f3ba30dc16dc500cab7f` |
| Projection | `25e1654b-2db5-5d8a-b340-f0a060407f29` |
| Payload | `d80a8a4b3f6e5b30d8e1378e4de51fde0118e7125f871bac41100ffef3ba12a6` |
| Schema | `5d-representation-schema-39` (`439ea111…0171`), lift `5d-lift-schema-38-to-39` |
| Approved preview | `e68703b4…07f1`. It is a simulation and is preserved, git-ignored, in `../native-c27/preview/`. |
| Touched batch | `monsters` (C26 `7120c62e…` → `e06a5cc7…`) |

C27 types 9 facts on 9 components: the seven Parry Reactions, the Sphinx of Wonder's Burst of Ingenuity and the Marilith's Reactive; see `../native-c27/README.md`. The 7 Parry components move from `prose_bound` to `mixed`. The Sphinx's reactions and the Marilith's traits were already `mixed`.

## Native reproduction reused, not rerun

The user ran the native build in this checkout: `--dry`, then the full build, then `delta_check.py`, all passing. It wrote `../native-c27/reports/c27-preview.json` (`915e2654…28dc4ae`) and `c27-delta.json` ("all checks passed").

Before anything was mutated, `.claude-pr/m1-styles-scratch/c27rec/write_approval.py --check` verified:

- `HEAD` and the branch are as approved, and the report is the one the user reported;
- the report's builder digest equals the builder on disk;
- the preview, identity, schema, projection and payload are as approved, and the preview's own gate passed;
- `validate_candidate` found nothing; the base is recorded C26;
- the proposal is as approved, by identity and by rendered digest on disk, and the C26 proposal it replaces is on disk;
- the sandbox proof holds: only the four pinned files differ from `08ffd5e7`;
- no uncommitted ingestion code was in the run; committed oracles and pins were unchanged by it;
- the delta report says "all checks passed".

## How it differs from C26

**One touched batch**, given as one `--accepted` proposal: `native-c26/preview/monsters-C26-PROPOSAL.json`, the proposal recorded C26's `monsters` was accepted from.

**Paths.** The raw candidate is inside the packet: `native-c27/candidate/c27.json`. The delta key is `recorded_c26_sha256`.

**Unchanged from C26:** the guard, the sentence form, binding by digest and write-once.
- `guard.py`, `record_successor.py` and `tests/test_guard.py` are C26's with the names moved on (`.claude-pr/m1-styles-scratch/c27rec/derive_recorder.py`), plus docstring edits and the guard's schema number.
- `tests/test_guard.py`: 91 passed. Its synthetic fixtures keep three batches; the guard is generic in them.

**Sandbox.** The recorder imports the builder with `--sandbox src`: the shared `src` with schema 39 landed, its four files held to `SANDBOX_PINS`. The shared `src` also holds peers' uncommitted non-ingestion edits, as for C26; the construction imports only ingestion and persistence modules. The packet itself ran on a pristine export of `08ffd5e7` plus the patch.

## Schema 39 in `src`

`.claude-pr/m1-styles-scratch/c27rec/land_schema39.py` replaced `representation.py`, `projection.py`, `schema_lift.py` and `validation.py`.
- Each was first checked equal to its `08ffd5e7` blob.
- Each was copied from the packet's proven sandbox, whose files equal the builder's `SANDBOX_PINS`.
- Black, Ruff and mypy strict are clean on the four files.

## Evidence

**`record.out.txt` and `recorded-followup.json`: the record run.**
- Every pin matched.
- Compared with the preview, evidence changes only on `monsters`: 1 batch rule, 3,139 records and 414 review-unit records.
- The 23 untouched batches equal C26's, in order.
- `validate_candidate` found 0 findings; reconstruction was clean; the projection re-identified as `25e1654b-…`.
- The publication gate passed on a private store copy.

**`verify-rerun/`: the same command in verify mode, run after selection.** It rebuilt the successor from its recorded time byte for byte (`919da727…`), with the same comparison, 0 findings, clean reconstruction, projection `25e1654b-…` and the publication gate passing.

**Prior oracles.** The 25 prior oracle files were hashed before landing (`.claude-pr/m1-styles-scratch/c27rec/oracles-before.json`, equal to the packet run's list) and after the record run. They are byte-identical.

The private input directory is passed only as an argument; the logs name it `PRIVATE_DIR`.

## Selection

`.claude-pr/m1-styles-scratch/c27rec/select_c27.py`:
- `oracle.SUPERSEDED_ORACLE_SHA256` adds C26 `66910f56…`;
- `MANIFEST.in` and `pyproject.toml` ship C27 and exclude C26;
- `oracles/README.md` is updated;
- the selector, succession, packaging, publication, committed-authority, subclass-refusal and XP-advancement pins move to C27;
- the selected-release pins move to C27: `movement_support.py`, `test_initiative_roster`, `test_creature_reward_family` and `test_sunlight_determination`.

## Schema 39 test controls

`.claude-pr/m1-styles-scratch/c27rec/edit_controls39.py`:
- `_schema_pins`: current schema 39, unminted 40, crossing 38 → 39;
- the bounded oracle's lift chain and schema;
- the lift lists in `test_character_origins_feats_proposal` and `test_reference_alternatives`;
- `EXPECTED_SCHEMA_HASH`;
- the rounds 7 and 9 and schema 12 version pins;
- `test_schema_version_legality`: 38 refuses the C27-only families, 39 admits them, and `(schema 38, its hash)` is a recognized contract;
- `test_fact_families`;
- by hand after landing, `test_subclass_refusal_at_authority_seams`: its audit reported `CreatureRollBonusReactionFact.rolls` as new, so the field joins the audited list and the Sphinx's `reactions` joins the accepted sources.

New: `tests/ingestion/mechanical/test_reaction_response_facts.py` covers the payload boundary of the three schema-39 families: round trip, 38 refusing and 39 admitting, wrong shapes, unknown fields, creature-only placement, and Burst beside its own entry's usage.

## Boundary

Not edited here:
- `capability.py`, including `CERTIFIED_RELEASE` (the cert session moved it to `25e1654b-…` after selection);
- `test_certification*`, AC1 and the inventory (`test_srd_inventory.py`);
- the runtime and its tests, including `test_inspiration_award.py`, `test_m1_c25_regressions.py`, `test_burst_of_ingenuity.py` and `tests/services/dnd5e_state/test_m1_sheet_legality_repairs.py`. Their owners triaged their C26 pins; what remains names C26 as C26;
- the ADR, the frontend and the player/GM turn tests.

Unchanged: the prior oracles, the C26 evidence, the native C27 packet (only its README status) and `schema39.patch`.
