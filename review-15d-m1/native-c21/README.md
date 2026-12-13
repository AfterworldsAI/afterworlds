# CRD Issue 15d (#231): C21 native SIMULATED preview (review packet)

**Status: built, simulation only, awaiting Codex review and recording authorization.**
- The full native build passed on recorded C20, and so did the independent delta check.
- Nothing here is accepted, recorded, selected, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - CRD Issue 15d C21 native preview; not an Owner acceptance or authorization`.

C21 combines Danger Sense (Codex-confirmed) with creature Regeneration (`creature_regeneration`, new in schema 33).

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c21-PREVIEW.json` (git-ignored), 46,023,687 bytes |
| Preview SHA-256 | `09fe1562f9ca17723f4748be2a79230a60bf69532a1eee9f2bd52ba4c5e1083b` |
| Oracle identity | `4172936257551740de1b0956fd866e7b0c2ec70e9b307cd8a3a80c37a24ed479` |
| Projection | `cb7617d4-474c-57bb-8582-445d6d544202` |
| Payload hash | `04d13eccb97f9bcb515b48f1d20afee335425b581e55294885875187dcecec67` |
| Schema | `5d-representation-schema-33`, `e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024` (commit `4ce92198`) |
| Lifts | recorded C20's, plus `5d-lift-schema-32-to-33` |

## What it builds

It uses the C20 chain on top of **recorded C20** (schema 32). The raw candidate is `../candidate-c21/c21.json`, SHA-256 `16c8add100c884e88fda0a8d2f31449fdacf7227c6f47b511704b4a7a9b689b8`. It passes 43 numbered checks, and 33 seeded mutations are refused (`validation.json` `34c3db7e…`).

- **Added:** 5 facts on 5 components in 2 batches:
  - `classes`: `advantage` on `classes.barbarian.danger_sense/danger_sense` (Dexterity saving throw, subject; `classes.md`:270).
    - It applies only while the Barbarian is not Incapacitated: a `condition_state` term on `incapacitated`, `negated: true`. That term is the one recorded on Dodge.
    - This is the release's 42nd `advantage` fact, up from 41.
  - `monsters`: `creature_regeneration` on the traits of:

    | Creature | Line | Regains | Minimum HP | Suppressed by | Death override |
    | --- | --- | --- | --- | --- | --- |
    | Troll | :17248 | 15 | none | acid, fire (next turn) | yes |
    | Troll Limb | :17329 | 5 | none | acid, fire (next turn) | yes |
    | Oni | :12637 | 10 | 1 | — | no |
    | Shield Guardian | :15131 | 10 | 1 | — | no |

    "Minimum HP 1" means the creature must have at least 1 Hit Point to regenerate.
- **Handling:**
  - 4 components move `prose_bound` → `mixed`.
  - `monsters.troll.troll/traits` was already `mixed`. It keeps `created_creature_turn` and `creature_entry_usage` and gains the third family.
- **Moves with them:**
  - 5 `CONTEXTUAL` provenance claims, one per fact and span. The spans are:

    | Fact | Span |
    | --- | --- |
    | Danger Sense | `b2802e05-488a-5e70-8835-153bc81d8def` |
    | Troll | `803a159d-c49b-52df-bd2b-361f0d31c2fc` |
    | Troll Limb | `d18b8f3b-be74-55d5-82ae-5c7b215dd820` |
    | Oni | `b3337905-3858-5528-88e9-222919244767` |
    | Shield Guardian | `a1f1484f-2cfd-5a76-abf4-4827576d646e` |

  - 5 expected rules, one per component and family.
- **Control:** the same chain with nothing added gives recorded C20 lifted to 33 (identity `e8518a06…65ed`). Its representation equals recorded C20's.

### Troll at 0 Hit Points (resolved, no new fact)

Codex resolved this reading using `playing-the-game.md`:1209 and :1227:
- If the Troll does not die outright, it is Unconscious until it regains Hit Points.
- The death override applies only on the Troll's own turn, at 0 Hit Points, when it fails to regenerate. It sets aside immediate death and death from Death Saving Throw failures.
- Start-of-turn regeneration or death leaves no living creature at 0 Hit Points that would make a Death Saving Throw.

The general rule is already recorded and unchanged (`play.damage_and_healing/falling_unconscious`), so C21 types no condition. The Oni and the Shield Guardian keep Monster Death.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c20.json` | SHA-256 `a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389`, identity `67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860`, projection `70905440-dfe9-593e-a927-e3cef67b3df0`, schema 32 `0019fd65…ec25` |
| Accepted `monsters` | `monsters-C16-PROPOSAL.json` (C16 packet), rendered `a263621947942fa8d1086e8ed48d2ad1be3682084175e863fee1af8702feb7cb`, identity `fef7951e573265916f2650e3d7942c50ce7b5b03e71f6d420889f58df7ff1b85`, schema 28 |
| Accepted `classes` | `classes-C20-PROPOSAL.json` (C20 packet), rendered `26e551c95deefead1def9ae2dbafffe604f7677225fd5b77bbc171bd60b4ba3e`, identity `423de9a4eea0bd1d1584ee84b2c8ed458cf39680fdf8e31f6a14251bc78263ee`, schema 32 |
| Private inputs | store `9b427fff…c6f9`, leaves `700b502b…42f7` |
| Native scripts | `.claude/review-notes/issue-15b-c9-native/scripts/common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

Each anchor's proposal identity in recorded C20 equals the accepted identity above. Both accepted proposals are legal under schema 33.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `monsters` | `6362b43fced5015afe7724c9d2bf33faad143f5da85067706fba687957d0b1dd` | `6dc16a561459b1689e9afd141af438b0e3cfacd17db92b3d1a11a2e68329bad1` |
| `classes` | `237d3c2dfdb94e827c53ee05dca824b24243fccbc6e583dc0f265a142054e66e` | `a4e92acb5dd7e090d8c9408432cdba2915eb1286600e3ac42e294ff705292273` |

## What the run proves (`reports/c21-preview.json`)

- **Native validation:** `validate_candidate` finds nothing.
- **Malformed variants:** 14, each refused for its named reason. They cover:
  - Regeneration placed on a general rule (`monster_death`) or on a class feature;
  - a second Regeneration on one component;
  - suppressing damage types out of order;
  - suppression without its turn;
  - a death override gated on Hit Points above 0;
  - regaining 0 Hit Points;
  - each of the four Regenerations dropped, and Danger Sense's `advantage` dropped;
  - the Troll's Regeneration without its claims, and Danger Sense's `advantage` without its claims.
- **Applicability probes** (reported, not asserted): if Danger Sense's applicability is dropped or not negated, native validation reports no finding. The independent delta check pins the term instead (see below).
- **Schema declaration:**
  - Declared at 32, the preview has 4 violations: each new-family fact is refused under 32 and admitted under 33.
  - Danger Sense's reused `advantage` fact is admitted under both, as is every C20 fact (6).
- **Feature cases:** each payload is read back from the preview.
  - The Danger Sense fact is one already recorded on Dodge.
  - `falling_unconscious` and `monster_death` are unchanged.
- **Round trip and gates:**
  - The preview and C20-lifted (`8ca2e26b-cc26-5b1f-9f5f-7b767e3abf20`, payload `8f4fe4eb…`) both stage, reconstruct byte-identical and re-identify.
  - Each passes its own publication gate and is refused against the other's oracle.
- **Selection:**
  - Recorded C20 stays the selected, certified successor byte for byte under the schema-33 build.
  - The preview certifies nothing (`incompatible_certification`, expected until recording).
  - Under the current `capability.py` (`8bf6e90b…`), no executable operation's governing set or fingerprint moves: `governing_sets_moved` and `fingerprints_moved` are both empty.
  - Runtime governance of Regeneration and Danger Sense belongs to the runtime peers. A recording must recompute this on its own head.
  - `records_with_changed_components` is exactly the five touched records.
- **Sweep:**
  - The two feature lines are each typed or left as prose.
  - C20's prose is kept whole.
  - The Troll reading is resolved.
- **Untouched:**
  - committed oracle files and selector files (`oracle.py` `bda7ef6b…`, `capability.py`, `MANIFEST.in`, `pyproject.toml`);
  - every pin;
  - every other fact in the release;
  - the named siblings: Dodge, the Barbarian progression, Limited Usage, both Zombies' traits, and every `play.damage_and_healing` rule (0 Hit Points, death saves, falling Unconscious, maximum of 0, massive damage, monster death, healing).

## Independent delta (`delta_check.py`, `reports/c21-delta.json`)

The check uses the standard library only and imports no project code. It re-parses `classes.md`:270 and each Regeneration line, located under its `### ` heading. It asserts that the preview is recorded C20 plus exactly the five printed facts, with:

- the four handling moves, and the Troll's existing families kept;
- the 5 claims, on spans bound to their own components;
- the 5 expected rules;
- obligations gaining only their families;
- every other fact untouched (`advantage` 41 → 42);
- 3,956 components before and after, and provenance 52,417 → 52,422.

For Danger Sense, it also asserts:
- the `advantage` payload is Dodge's recorded Dexterity-save advantage;
- the applicability is Dodge's recorded `incapacitated` term with `negated: true`.

The delta report's SHA-256 is `e28443c7b6b1fb50cd2a73f8362854cb3c97b549b7d0a16b2be28bc75c01e502`.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c21_preview.py` | `0f4e22f1a845931e01efa3d03cb8ace35d01217ec80d3a0b5830f2898dc0f84c` (equals the report's `builder_sha256`) |
| `reports/c21-preview.json` | `58487cf3213c2b951a649b074311b49e630372164f5de3d2820f1ead67898da7` |
| `delta_check.py` | `bac1b86177f3b3fe2a563ede062bac0834fcb7842aa125f11097cf8a8b1bd951` |
| `reports/c21-delta.json` | `e28443c7b6b1fb50cd2a73f8362854cb3c97b549b7d0a16b2be28bc75c01e502` |
| `.gitignore` | `08f97607d2a8d07f5579fe1362b14c1a98ba2c756c7f6623cd26a3c88376db79` |

All packet files are LF.

The first full build was stopped at the 10-minute background limit before it wrote a report. The second build reproduced the preview and both proposals byte for byte (write-once "identical to existing"), and then wrote the report above. It took 1,404 s.

## Known branch consequence until recording

Under the schema-33 build, recorded C20 (schema 32) no longer publishes. The publication gate reports `schema_mismatch` for a candidate that declares schema 32 when the build implements schema 33. Store-backed suites that publish C20 therefore fail setup on this branch until C21 is recorded at schema 33.

- This is the temporary mismatch the Owner expected.
- The same 27 publishing modules listed in `../native-c20/README.md` are affected.
- None of them were run here, and no extra published builds were made.
- C20 lifted to 33 passes its own gate at `8ca2e26b-cc26-5b1f-9f5f-7b767e3abf20`, but that is not the certified projection.

## The tree the proof ran on

The final proof ran at `ff2d2e73`, which is after the mint in `4ce92198`. That satisfies the rule that native evidence must come from clean ingestion code at or after `4ce92198`.

- **Since then:** `git diff ff2d2e73 HEAD` shows no change to any of these:
  - `src/afterworlds/ingestion/`;
  - `capability.py`, `MANIFEST.in` or `pyproject.toml`;
  - `candidate-c21/`;
  - the SRD sources;
  - the native scripts.
- **Listed in the `checkout` block:** peers' uncommitted runtime edits, under:
  - `src/afterworlds/models/`;
  - `src/afterworlds/pipeline/rpg/`;
  - `src/afterworlds/services/dnd5e_state/effects.py`;
  - tests under `tests/pipeline/` and `tests/ingestion/mechanical/*_on_published_release.py`.
- No file under `ingestion/` or among the selector files was modified.

## Reproduce

```
python review-15d-m1/native-c21/build_c21_preview.py --inputs PRIVATE_DIR \
    --monsters MONSTERS_C16_PROPOSAL --classes CLASSES_C20_PROPOSAL
python review-15d-m1/native-c21/delta_check.py
```

`--dry` stops after the pins, the sweep, the candidate's round trip, the span search and the anchors. Every output is write-once; a rerun must reproduce it byte for byte.
