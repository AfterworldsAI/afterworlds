# CRD Issue 15d (#231): C20 native SIMULATED preview (review packet)

**Status: built, simulation only, awaiting Codex review and recording authorization.**
- The full native build passed on recorded C19, and so did the independent delta check.
- Nothing here is accepted, recorded, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - … not an Owner acceptance or authorization`.

**Revision 2** adds Feral Instinct's Initiative Advantage (`classes.barbarian.feral_instinct/feral_instinct`, `classes.md`:300). It reuses the accepted `advantage` family, so the schema is unchanged. Revision 1's preview `42038ae3…`, identity `fe756d96…`, projection `2729ced4-726a-51d0-9b10-0d5f44f70fc5`, `classes` proposal `739fb26b…` and both reports are superseded. The `combat-damage-breaking` proposal was regenerated and is **byte-identical** to revision 1's: the write-once emit compared it against the kept file.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c20-PREVIEW.json` (git-ignored), 46,004,394 bytes |
| Preview SHA-256 | `4789da01eb84730270d4327e05ba04049d5ac0095afad2866f6eeee97d00518b` |
| Oracle identity | `67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860` |
| Projection | `70905440-dfe9-593e-a927-e3cef67b3df0` |
| Payload hash | `7f5459352db2891cd5a53f59026a808c1898fe503fc20b98e091418e0f3127a1` |
| Schema | `5d-representation-schema-32`, `0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25` (commit `1713af3`) |
| Lifts | recorded C19's, plus `5d-lift-schema-31-to-32` |

## What it builds

It uses the C19 chain on top of **recorded C19** (schema 31). The raw candidate is `../candidate-c20/c20.json`: SHA-256 `4ecaca8de003fe5ddde457da590069c1149c3a6a90db22d594f63bbdef36bd3e`, passing `V01`-`V37`.

- **Added:** 6 facts on 4 components in 2 batches:
  - `combat-damage-breaking`: `hit_point_ceiling` on `play.damage_and_healing/receiving_healing`;
  - `classes`:
    - `zero_hit_point_save_option` on `relentless_rage/relentless_rage`;
    - `feature_use_restoration`, `effect_duration_replacement` and `effect_ends_early_replacement` on `persistent_rage/persistent_rage`;
    - `advantage` (Initiative, subject) on `feral_instinct/feral_instinct`. This is the release's 41st `advantage` fact, up from 40, and it is byte-identical to the one on `glossary.invisible/surprise`.
- **Handling:** the 4 components move `prose_bound` → `mixed`.
- **Moves with them:** 7 `CONTEXTUAL` provenance claims (one per fact and span; Relentless claims :315 and :317; Feral claims :300 on span `4a6cffd0-b0aa-5c55-bf86-109fb1a69e35`) and 6 expected rules (one per component and family).
- **Control:** the same chain with nothing added gives recorded C19 lifted to 32 (identity `e7b944e2…c6a`, unchanged from revision 1).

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
| `combat-damage-breaking` | `132778a77a6b23d8f3af695bb8fa8fb59606f994602bdf544f39e77300102ae7` (unchanged) | `b03a21245759f961be3bb212d5a26d2ec076a56a54402ce2d39ec60084bafe61` (unchanged) |
| `classes` | `423de9a4eea0bd1d1584ee84b2c8ed458cf39680fdf8e31f6a14251bc78263ee` | `26e551c95deefead1def9ae2dbafffe604f7677225fd5b77bbc171bd60b4ba3e` |

## What the run proves (`reports/c20-preview.json`)

- **Native validation:** `validate_candidate` finds nothing.
- **Malformed variants:** 22, each refused for its named reason. They cover:
  - each family placed on the wrong record kind;
  - a second fact of one family;
  - a reference naming its own record, a component without the family it changes, a general rule, or a missing component;
  - a Hit Point multiple of a non-class;
  - resets out of rest order;
  - DC 0;
  - each fact dropped, including Feral's `advantage`;
  - the save option without its claims, and Feral's `advantage` without its claims.
- **Schema declaration:**
  - Declared at 31, the preview has 7 violations. Every new-family fact (5) is refused under 31 and admitted under 32.
  - Feral's reused `advantage` fact is admitted under both, as is every C19 fact on its own component (17).
- **Feature cases:** Feral's payload is read back from the preview and is a fact recorded on `glossary.invisible/surprise`.
- **Round trip and gates:**
  - The preview and C19-lifted (`735c8c14-10ba-587d-8e5d-12c10da5f9cd`) both stage, reconstruct byte-identical and re-identify.
  - Each passes its own publication gate and is refused against the other's oracle.
- **Selection:**
  - Recorded C19 stays the selected, certified successor byte for byte under the schema-32 build.
  - The preview certifies nothing (`incompatible_certification`, expected until recording).
  - Under the current `capability.py`, no executable operation's governing set or fingerprint moves (`governing_sets_moved` and `fingerprints_moved` are both empty). Runtime governance of the new facts, including Feral Instinct on Initiative, is the runtime peers' work, so a recording must recompute this on its own head.
  - `records_with_changed_components` is exactly the four touched records.
- **Untouched:**
  - committed oracle files and selector files (`oracle.py` `36531ff5…`, `capability.py` `a9afb17b…`, `MANIFEST.in`, `pyproject.toml`);
  - every pin;
  - every other fact in the release;
  - the named siblings: Rage's components, the class table, and the damage-and-healing rules beside the ceiling, including the floor `hit_point_bound`.

## Independent delta (`delta_check.py`, `reports/c20-delta.json`)

The check uses the standard library only and imports no project code. It re-parses :300, :315, :317, :329, :331 and :1205 itself. It asserts that the preview is recorded C19 plus exactly the six printed facts, with:

- the four handling moves;
- the 7 claims, on spans bound to their own components;
- the 6 expected rules;
- obligations gaining only their families;
- every other fact untouched.

For Feral Instinct, it also asserts that the reused `advantage` family was already recorded (40 → 41), and that `glossary.invisible/surprise` holds the identical payload and did not change.

The delta report's SHA-256 is `a4da0be42f6e7de1fb645e392175badd23aae718bc3e9c811bfefd4d1511e06b`.

- After revision 1's report was deleted, a report with these bytes was already present when this packet's first run came to write it. Its origin is not established.
- Both of this packet's runs reproduced it byte for byte ("identical to existing").

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c20_preview.py` | `33bdee45ef3056747b46306ebc202d45db1bfa1277a5ef11aef66608ca16c94c` (equals the report's `builder_sha256`) |
| `reports/c20-preview.json` | `8a8216df39477e30496498ee60ada4643cb5fb1ad131e8a79fa4618243710421` |
| `delta_check.py` | `b09c7b5a4475f19dee9bd16c36c7c689c7a35e1fc21cf431bfcaf67ce9f172cd` |
| `reports/c20-delta.json` | `a4da0be42f6e7de1fb645e392175badd23aae718bc3e9c811bfefd4d1511e06b` |

The `classes` proposal origin now names Feral Instinct. The `combat-damage-breaking` origin keeps revision 1's wording so that its proposal stays byte-identical.

Revision 2 was built twice:

1. The first build wrote the preview, the `classes` proposal and report `4976fa59…` at `555ddca`. That report was committed in `93ff834`.
2. The candidate's ruling metadata was then corrected (`c20.json` `09cffc49…` → `4ecaca8d…`; no fact changed). Because the report pins the candidate, only the report was removed.
3. The rebuild at `93ff834` reproduced the preview, both proposals and the delta report byte for byte (write-once "identical to existing"), and wrote the report above.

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

The final proof ran at `93ff834` (revision 2's first packet commit).

- **Uncommitted, not in the `checkout` block:** the corrected candidate files (`c20.json`, `reviewed.json`, `validate_c20.py`, `validation.json`). The `checkout` block lists only uncommitted paths under `src/` and `tests/`. The candidate is bound instead by the report's pins (`c20.json` `4ecaca8d…`), and the builder by `builder_sha256`.
- **Listed in the `checkout` block:** peers' uncommitted runtime edits:
  - `src/afterworlds/models/dnd5e_state.py`;
  - `src/afterworlds/pipeline/orchestrator/service.py`;
  - files under `src/afterworlds/pipeline/rpg/` (among them `rage.py`, `rest.py`, `checks.py`, `falls.py`);
  - tests under `tests/pipeline/`.
- No file under `ingestion/` or among the selector files was modified, and `capability.py` stayed `a9afb17b…`.
- The `checkout` block therefore names `93ff834`, not the packet commit that holds this report, and will not reproduce literally at that commit.

## Reproduce

```
python review-15d-m1/native-c20/build_c20_preview.py --inputs PRIVATE_DIR \
    --damage COMBAT_DAMAGE_BREAKING_PROPOSAL --classes CLASSES_C19_PROPOSAL
python review-15d-m1/native-c20/delta_check.py
```

`--dry` stops after pins, sweep, round trip, span search and anchors. Every output is write-once; a rerun must reproduce it byte for byte.
