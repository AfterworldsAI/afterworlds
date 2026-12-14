# C21 recording (#231): recorded and selected

**Status (2026-12-13).** Codex approved C21 under the Owner's standing delegation. The receipt is `codex-approval-2026-12-13.md`; its machine copy is `codex-approval.json`, with `approver_is_owner` false. C21 is recorded, selected and recertified locally. Not pushed, published or activated.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c21.json`, SHA-256 `53e9da06…5832`, 46,007,871 bytes, recorded 2026-12-13T18:33:57Z |
| Base | recorded C20 `a2977e16…b389` (projection `70905440-…`, schema 32), now superseded by digest |
| Identity / projection | `41729362…d479` / `cb7617d4-474c-57bb-8582-445d6d544202` (payload `04d13ecc…ec67`) |
| Schema | `5d-representation-schema-33` (`e0e41bb7…8024`), lift `5d-lift-schema-32-to-33` |
| Approved packet | `../native-c21/` at `10e5308b`; reviewed preview `09fe1562…083b` (a simulation, preserved) |
| Touched batches | `monsters` (C16 `fef7951e…` → `6362b43f…`), `classes` (C20 `423de9a4…` → `237d3c2d…`) |

C21 adds five facts:

- Danger Sense: an Advantage on Dexterity saves, applying unless the Barbarian has the Incapacitated condition. Its component moves to `mixed`.
- `creature_regeneration` (new in schema 33) on the Troll, Troll Limb, Oni and Shield Guardian.

Only the touched batches' reviewer, time and rule differ from the preview. The other twenty-two batches' rows equal C20's.

## Evidence

- `record.out.txt`, `recorded-followup.json`: the record run. Results:
  - every pin matched;
  - `validate_candidate` reported 0 findings;
  - reconstruction was clean, with an identical payload and the reidentified projection;
  - the publication gate passed.
- `verify-rerun/`: the same command run again in verify mode against the recorded file.
- `recert/diagnostic-variant-input.json` (`2d76c1fa…`): frozen while C20 was still selected, before any fixture was retired. It holds:
  - `test_danger_sense:c21_variant`: an index variant, with facts, `applies_when` and handling;
  - `test_regeneration:C21@traits`: a monkeypatched dictionary. Only its injected facts are recorded and compared.
- `recert/governing-components.json` with `governing.out.txt`; `recert/behaviour-matrix.json` with `matrix.out.txt`.

## Selection

These changes select C21:

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C20 `a2977e16…`;
- `capability.CERTIFIED_RELEASE` names `cb7617d4-…`;
- `MANIFEST.in` and `pyproject.toml` ship C21 and exclude C20;
- `oracles/README.md`;
- the test pins listed in the commit.

`capability.py` also changes what `begin_turn` governs, requested by the Regeneration runtime. It now covers `_RECOVERY_AT_ZERO`, the death-save counters (`death_saving_throws`) and `falling_unconscious` that a regain at 0 reads. Prone after Unconscious (`glossary.unconscious/remains_prone`) was already governed for every operation through `CONDITION_RECORDS`.

`damage._regains_at_zero` now certifies `begin_turn` instead of the temporary `death_saving_throw` shortcut. Only `begin_turn`'s fingerprint moved (`87e613c6…` → `56bb5622…`). That fingerprint was published under `15b-manifest-12` on `main`, so `MANIFEST_VERSION` is `15b-manifest-13`.

## Boundary

- These belong to peers and are not edited here: inventory (`inventory/`, `test_srd_inventory.py`), gameplay test migration, and retiring the variants.
- The C20 evidence (`../recording-c20/`), the candidate and the native packet are unchanged. Not pushed.
