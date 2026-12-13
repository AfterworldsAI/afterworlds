# C21 recording (#231): prepared, not approved

**Status (2026-12-13).** Tooling only. There is no approval, so nothing is recorded, selected or pinned. The native packet (`../native-c21/`, built by the native engineer) has not run yet. Nothing here changes authority until Codex approves the final packet.

C21 is `../candidate-c21/c21.json`, on recorded C20 (`a2977e16…b389`, projection `70905440-…`, schema 32). It adds:

- Danger Sense: an Advantage fact, applying unless the holder has the Incapacitated condition;
- `creature_regeneration` (new in schema 33) on the Troll, Troll Limb, Oni and Shield Guardian.

| | |
|---|---|
| Schema | `5d-representation-schema-33` (`e0e41bb7…8024`, as the native engineer reports), lift `5d-lift-schema-32-to-33` |
| Touched batches | `monsters`, then `classes` (C20's anchor order) |
| Replaced proposals | `monsters`: C16 `monsters-C16-PROPOSAL.json` (`a2636219…`, identity `fef7951e…`, schema 28). `classes`: the C20 packet's `classes-C20-PROPOSAL.json` (`26e551c9…`, identity `423de9a4…`, schema 32). |
| Native packet | `build_c21_preview.py`, `delta_check.py`, `reports/c21-preview.json`, `reports/c21-delta.json` (delta key `recorded_c20_sha256`), `preview/{monsters,classes}-C21-PROPOSAL.json` |

## What the approval must supply

The recording reads two inputs. Claude Code writes both from Codex's actual words once Codex approves. Neither may be written before that.

**1. Receipt `codex-approval-YYYY-MM-DD.md` in this folder.**
- It contains exactly two `> ` quotation lines, in this order:
  1. the Owner's delegation, *You can approve future recordings of verified SRD data.* (the Owner's own message of 2026-12-07, `../recording-c14/owner-acceptance-2026-12-07.md`);
  2. Codex's approval sentence, verbatim.
- The sentence must:
  - be Codex accepting or approving C21, in the third person or Codex's own first person ("I approve C21 …");
  - say `for recording` and `schema 33`;
  - name exactly one 64-hex digest, the reviewed preview's, and exactly one 40-hex commit, the approved one;
  - carry no hedge (`not`, `reject…`, `refus…`, `unless`, `except`).
- The receipt states every digest and identity of the copy, and its `approved_branch`, `projection`, `lift` and `summary`.

**2. Machine copy `codex-approval.json` in this folder.**
- It has the keys `guard.REQUIRED`, shaped as `../recording-c20/codex-approval.json`, with these differences:
  - `c21_sha256`;
  - `prior_oracle` is `…-c20.json`;
  - `successor_oracle` is `…-c21.json`;
  - `schema` is the schema-33 pair;
  - `proposals` and `replaced_proposals` are keyed `monsters`, `classes`.
- `approver` is `Codex (under Owner delegation)` and `approver_is_owner` is `false`.
- Sources are recorded as quoted: `approval_sentence_source` and `owner_delegation_source`. A task handoff is not the Owner's statement.

The approved commit must contain `../native-c21/` (the builder, delta check and both reports) and raw `c21.json`, and must be in the recording branch's history.

## Run order (after approval only)

1. **Freeze the runtime variants, while C20 is still selected and before any fixture is retired.** Name every live in-memory C21 variant:

   ```
   python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; sys.argv[1:] = ['tests.pipeline.rpg.test_danger_sense:c21_variant', '<regeneration variant>']; runpy.run_path('review-15d-m1/recording-c21/recert/freeze_variant_input.py', run_name='__main__')"
   ```

   It writes `recert/diagnostic-variant-input.json` once. The file holds canonical added facts, applicability and handling per component, plus each variant module's SHA-256. The behaviour matrix rebuilds the variant from recorded C20 by path and never imports a test fixture. A dry run on 2026-12-13 of `test_danger_sense:c21_variant` against selected C20 gave exactly the candidate's Danger Sense fact, `applies_when` and `mixed` handling.

2. **Record:**

   ```
   python review-15d-m1/recording-c21/record_successor.py --approval review-15d-m1/recording-c21/codex-approval.json --preview review-15d-m1/native-c21/preview --inputs D:/AI/Claude/issue-15d-c11-native-work/inputs --accepted monsters=D:/AI/Claude/15d-creature-xp-preview/afterworlds/review-15d-m1/native-c16/preview/monsters-C16-PROPOSAL.json --accepted classes=review-15d-m1/native-c20/preview/classes-C20-PROPOSAL.json
   ```

   Then run the same command again. The second run is verify mode: it writes only `verify-rerun/`. Keep `record.out.txt` and `verify-rerun/verify.out.txt`.

   The refusal order is in `record_successor.py`: approval → branch and commit binding → builder constants and pins → private inputs → write-once.

3. **Select.** These are C20's selector changes, moved on by one release:
   - `oracle.SUPERSEDED_ORACLE_SHA256` adds C20's `a2977e16…`;
   - `capability.CERTIFIED_RELEASE` names the C21 projection;
   - `MANIFEST.in` and `pyproject.toml` ship C21 and exclude C20;
   - `oracles/README.md`.

   Move these test pins to C21:
   - `tests/ingestion/corpus/test_packaging.py`;
   - `tests/ingestion/mechanical/`: `test_oracle`, `test_accepted_inputs`, `test_packaging`, `test_oracle_succession` (identity, schema 33, lifts, the five facts, the applicability and the four handling moves), `test_committed_accepted_authority`, `test_accepted_release_publication`, `test_xp_advancement_on_published_release`, `test_subclass_refusal_at_authority_seams`;
   - `tests/pipeline/rpg/`: `test_certification` (`MOVED_BY_C21`, C20 superseded and refused, `C21_RECORDS`), `test_sunlight_determination`, `test_initiative_roster`, `test_creature_reward_family`, `movement_support`, `c13_rules`.

   Also check the published-route pins added since C20 (`test_undead_fortitude_on_published_release`, the creature-usage modules), since C21 moves `monsters`.

4. **Recertify:**
   - `recert/governing_components.py`: changed components and moved templates must equal the packet's, and no moved governing set may change outside them.
   - `recert/behaviour_matrix.py`: checks that
     - the added facts, `applies_when` and handling changes equal the candidate's, and nothing was removed;
     - new-family facts go from 0 to 4;
     - `READERS` matches;
     - the frozen variant equals the recording.

   `component_schema_id` does not read `applies_when`, so the matrix checks it directly.

5. **Only after step 4,** the runtime engineer retires `c21_variant` and the other variants.

## Tests

`tests/test_guard.py` uses synthetic inputs only. It covers:
- the approval, receipt and sentence;
- commit binding and reports read from the commit;
- every packet mismatch;
- write-once;
- the recorder refusing before it imports the builder;
- `--accepted`;
- evidence-only comparison;
- the recertification and matrix refusals;
- the variant rebuild and freeze, including refusing a removed fact.

```
python scripts/run_focused_tests.py --check review-15d-m1/recording-c21/guard.py review-15d-m1/recording-c21/tests/test_guard.py
```

## Open before approval

- **Native packet.** `delta_check.py` and the reports do not exist yet. The packet's new keys are `native.applicability_probes_findings`, `preservation."file.components.applicability_set"` and `already_mixed_kept_their_facts`. The recorder carries them from the packet and does not recheck them.
- **Shared tree.** The schema-33 mint is uncommitted. The guard refuses a packet run with uncommitted `src/afterworlds/ingestion/` code, so the mint must be committed before the packet run Codex approves.
- **`READERS`** is the observation of 2026-12-13: `damage.py` names `CreatureRegenerationFact`; `saves.py` and `advancement.py` name Danger Sense's record. The Regeneration runtime is still being written, so re-review on the recording head.
- **Regeneration variant.** No in-memory Regeneration variant exists yet. If the runtime cases add one, name it at step 1.
- **Codex's material question.** `troll_at_zero_hit_points_before_its_turn` (`../candidate-c21/README.md`) is for Codex. It does not block this tooling.

## Boundary

These paths belong to peers and are not edited here:
- `inventory/`;
- the candidate (`../candidate-c21/`) and native packet (`../native-c21/`);
- `src/`, selectors and test pins.

The C20 evidence (`../recording-c20/`) is unchanged. Not pushed.
