# CRD Issue 15d (#231): C20 native SIMULATED preview (review packet)

**Status: built, simulation only, awaiting Codex review and recording authorization.**
- The full native build passed on recorded C19, and so did the independent delta check.
- Nothing here is accepted, recorded, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - … not an Owner acceptance or authorization`.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c20-PREVIEW.json` (git-ignored), 46,003,600 bytes |
| Preview SHA-256 | `42038ae33a1d53d52e489a6ac6e6d967afdc064208ae857902e4d5175dad0f63` |
| Oracle identity | `fe756d960fddb9b90646dce35acc80589d7b499a3f60a36d9af35aee682b16a6` |
| Projection | `2729ced4-726a-51d0-9b10-0d5f44f70fc5` |
| Payload hash | `a7f575f083ec6097fd58150275028317e946e2fef3aed3db145875df6fecadc5` |
| Schema | `5d-representation-schema-32`, `0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25` (commit `1713af3`) |
| Lifts | recorded C19's, plus `5d-lift-schema-31-to-32` |

## What it builds

It uses the C19 chain on top of **recorded C19** (schema 31). The raw candidate is `../candidate-c20/c20.json`: SHA-256 `576cd96b1dbfe600b15be54a8159c7618c716efa816df9cd494ecf30b36dccc9`, passing `V01`-`V33`.

- **Added:** 5 facts on 3 components in 2 batches:
  - `combat-damage-breaking`: `hit_point_ceiling` on `play.damage_and_healing/receiving_healing`;
  - `classes`: `zero_hit_point_save_option` on `relentless_rage/relentless_rage`; `feature_use_restoration`, `effect_duration_replacement` and `effect_ends_early_replacement` on `persistent_rage/persistent_rage`.
- **Handling:** the 3 components move `prose_bound` → `mixed`.
- **Moves with them:** 6 `CONTEXTUAL` provenance claims (one per fact and span; Relentless claims :315 and :317) and 5 expected rules (one per component and family).
- **Control:** the same chain with nothing added gives recorded C19 lifted to 32 (identity `e7b944e2…c6a`).

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c19.json` | SHA-256 `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7`, identity `245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007`, projection `4b8a3123-4f46-55f8-9692-fa6e31a940ae`, schema 31 `a7a29f4e…234c` |
| Accepted `combat-damage-breaking` | `combat-damage-breaking-PROPOSAL.json` (15c native packet), rendered `b079df28332cb88ec6276a441c39709d5dfa0422ae8810a6aca3c695baee0ebd`, identity `75ce69ce7e2e5da48743dcb24c066540b90bdf9a116ba84e78959759be5cea7d`, schema 19 |
| Accepted `classes` | `classes-C19-PROPOSAL.json` (C19 packet), rendered `88b54e94a58c3bb82b12d70531ac78c3e18a6d6f961186d99830515054dd4af8`, identity `de3ef5ac0959fc10172b3c284da1bea215c7f6748adbaf7b18bfc9ef17c93e49`, schema 31 |
| Native scripts | `.claude/review-notes/issue-15b-c9-native/scripts/common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

Each anchor's proposal identity in recorded C19 equals the accepted identity above.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `combat-damage-breaking` | `132778a77a6b23d8f3af695bb8fa8fb59606f994602bdf544f39e77300102ae7` | `b03a21245759f961be3bb212d5a26d2ec076a56a54402ce2d39ec60084bafe61` |
| `classes` | `739fb26bf0b39abdbdb52805e7e056ac2003feaf67df27fdfb2caf651bd747f1` | `3df2e34515c919c5457d2ab6e2d1567f7b3064c02ec06a07717956f41edbdd0d` |

## What the run proves (`reports/c20-preview.json`)

- **Native validation:** `validate_candidate` finds nothing.
- **Malformed variants:** 20, each refused for its named reason. They cover:
  - each family placed on the wrong record kind;
  - a second fact of one family;
  - a reference naming its own record, a component without the family it changes, a general rule, or a missing component;
  - a Hit Point multiple of a non-class;
  - resets out of rest order;
  - DC 0;
  - each fact dropped;
  - the save option without its claims.
- **Schema declaration:** declared at 31, the preview has 7 violations; every new-family fact is refused under 31 and admitted under 32. Every C19 fact on its own component is admitted under both.
- **Round trip and gates:**
  - The preview and C19-lifted both stage, reconstruct byte-identical and re-identify.
  - Each passes its own publication gate and is refused against the other's oracle.
- **Selection:**
  - Recorded C19 stays the selected, certified successor byte for byte under the schema-32 build.
  - The preview certifies nothing (`incompatible_certification`, expected until recording).
  - Under the current `capability.py`, no executable operation's governing set or fingerprint moves. Runtime governance of the new facts is the runtime peers' work, so a recording must recompute this on its own head.
  - `records_with_changed_components` is exactly the three touched records.
- **Untouched:**
  - committed oracle files and selector files (`oracle.py`, `capability.py` `a9afb17b…`, `MANIFEST.in`, `pyproject.toml`);
  - every pin;
  - every other fact in the release;
  - the named siblings: Rage's components, the class table, and the damage-and-healing rules beside the ceiling, including the floor `hit_point_bound`.

## Independent delta (`delta_check.py`, `reports/c20-delta.json`)

The check uses the standard library only and imports no project code. It re-parses :315, :317, :329, :331 and :1205 itself. It asserts that the preview is recorded C19 plus exactly the five printed facts, the three handling moves, the 6 claims on spans bound to their own components, the 5 expected rules, and obligations gaining only their families, with every other fact untouched.

Report SHA-256: `7c1bb01a7c3aa2c7c0e8e121237240ea803c93e23091da83121593af63ca03b2`, reproduced byte for byte after the script was formatted.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c20_preview.py` | `c7100f6b0369675ef203bd26da0ee8f6023de8edae15de808ce8b04e4088f87a` (equals the report's `builder_sha256`) |
| `reports/c20-preview.json` | `02f46cabaf60b6d6db6b3b38f41aa72e0129d919eae05841e75f3f475849bf74` |
| `delta_check.py` | `6cadc4bee7d187ff6d7ce691fd02ba5bac2efa022d95a29fb8d4a12e205e38ba` |
| `reports/c20-delta.json` | `7c1bb01a7c3aa2c7c0e8e121237240ea803c93e23091da83121593af63ca03b2` |

The first full run stopped on one builder assertion, so no report was written. A self-check counted every release fact equal to any C19 payload, which came to 76 because Resistance payloads recur on other records; it was meant to count only C19's 17 on C19's own components. The count was fixed and the builder formatted, and the rerun reproduced the preview and both proposals byte for byte and passed every proof. The candidate then gained its `:1205` prose row (`c20.json` `b1f12fc9…` → `576cd96b…`; no fact changed). The report pins the candidate, so it was removed and rebuilt; the final run again reproduced the preview and both proposals byte for byte.

## Known branch consequence until recording

Under the schema-32 build, recorded C19 (schema 31) no longer publishes. The publication gate reports `schema_mismatch`: "candidate declares representation schema '5d-representation-schema-31', build implements '5d-representation-schema-32'". Store-backed suites that publish C19 therefore fail setup with `INCOMPLETE` on this branch. This follows from the gate's schema-binding check reproduced above, and it clears when C20 is recorded at schema 32. Running on `19483560` (before the mint) is no workaround, because the runtime that reads these facts imports the schema-32 classes. Until recording, the only route is a test-only fixture that publishes C19 lifted to 32: its own gate passes, at projection `735c8c14-10ba-587d-8e5d-12c10da5f9cd`, but it is not the certified projection.

The 27 test modules that publish through the committed oracle (`g1_store` or `publish_from_committed_oracle`) are expected to fail and were **not run** here. They are under `tests/ingestion/mechanical/` unless a path is given:

- `test_accepted_release_publication`, `test_accepted_inputs`, `test_publication`, `test_packaging`, `test_source_release_readiness`;
- `test_delivery_checkpoints`, `test_crd21_rpg_startup`, `test_crd21_rpg_spine`, `sequence_stack.py`;
- `test_bounded_d20_on_published_release`, `test_rage_on_published_release`, `test_rage_election_sequence`;
- `test_creature_reward_on_published_release`, `test_creature_reward_family_on_published_release`, `test_xp_advancement_on_published_release`;
- `test_ooc_anomaly_questions`, `test_ooc_diagnostic_billing`;
- `test_sunlight_at_entry_on_published_release`, `test_sunlight_at_roll_sequences`, `test_srd_state_on_published_release`;
- `test_rpg_actions_on_published_release`, `test_route_choice_sequence`;
- `test_combat_entry_on_published_release`, `test_combat_entry_correction_on_published_release`;
- `test_action_resolution_lifecycle`, `test_action_resolution_on_published_release`;
- `tests/test_quarantine_5c_5d.py`.

Some of these may only partly depend on publication.

## The tree the proof ran on

The final proof ran at `efcf858`, with the uncommitted candidate correction and a peer's uncommitted runtime edits under `src/afterworlds/pipeline/rpg/` present (listed in the report's `checkout` block). No file under `ingestion/` or among the selector files was modified, and `capability.py` stayed `a9afb17b…`. The `checkout` block therefore names `efcf858`, not the packet commit that holds this report, and will not reproduce literally at that commit.

## Reproduce

```
python review-15d-m1/native-c20/build_c20_preview.py --inputs PRIVATE_DIR \
    --damage COMBAT_DAMAGE_BREAKING_PROPOSAL --classes CLASSES_C19_PROPOSAL
python review-15d-m1/native-c20/delta_check.py
```

`--dry` stops after pins, sweep, round trip, span search and anchors. Every output is write-once; a rerun must reproduce it byte for byte.
