# CRD Issue 15d (#231): C25 native SIMULATED preview (review packet)

**Status: built, simulation only. It awaits Owner review; no recording is authorized.**
- The full native build passed on recorded C24 (1,928 s), and so did the independent delta check.
- Nothing here is accepted, recorded, selected, published or switched on. Shared `src/` and `tests/` are untouched: schema 37 lives only in a sandbox copy of `src`.
- The acceptance evidence is labelled `SIMULATION ONLY - CRD Issue 15d C25 native preview; not an Owner acceptance or authorization`.

C25 types:
- the GameMaster's Heroic Inspiration award (the permission only);
- the Aura of Protection: its Emanation, its bonus and one-aura-at-a-time;
- Aura Expansion;
- Auras of Courage and Devotion;
- Mindless Rage.

Schema 37 is new.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c25-PREVIEW.json` (git-ignored), 46,092,892 bytes |
| Preview SHA-256 | `97e3e38220680c1194017dc91cb729ec98c74eb845eef6dc853168d146bdbf86` |
| Oracle identity | `64c513fe2938d4d81082920d8be920fad0c11b181a6a8094b71780369b1c4482` |
| Projection | `bca371d8-c6cb-56de-a846-c5a08bf1e119` |
| Payload hash | `7a32ab40d427a60b065e7e389d1b47595d65172bed0375470b676557cd22d5b4` |
| Schema | `5d-representation-schema-37`, `10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac` |
| Lifts | recorded C24's, plus `5d-lift-schema-36-to-37` |

## What it builds

It runs the C24 chain on top of **recorded C24** (schema 36). The raw candidate is `../candidate-c25/c25.json`, SHA-256 `3435a957…1974`. See `../candidate-c25/README.md`: 28 checks pass and 44 seeded mutations are refused.

**Added:** 8 facts on 6 components in 2 batches, in the base's anchor order.

| Batch | Component | Facts | Source |
| --- | --- | --- | --- |
| `checks-actions-rests` | `play.d20_tests/gaining_heroic_inspiration` | `heroic_inspiration_award` | `playing-the-game.md`:423 |
| `classes` | `classes.paladin.aura_of_protection/aura_of_protection` | `feature_aura {10, incapacitated}`; `aura_save_bonus {charisma, 1}`; `aura_benefit_exclusivity {1, beneficiary_chooses}` | `classes.md`:5623, :5625, :5627 |
| `classes` | `classes.paladin.aura_expansion/aura_expansion` | `aura_size_replacement {of: aura_of_protection, 30}` | `classes.md`:5647 |
| `classes` | `classes.paladin.aura_of_courage/aura_of_courage` | `aura_condition_immunity {frightened, aura: aura_of_protection}` | `classes.md`:5635 |
| `classes` | `classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion` | `aura_condition_immunity {charmed, aura: aura_of_protection}` | `classes.md`:5978 |
| `classes` | `classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage` | `condition_immunity_while_active {[charmed, frightened], while_active: classes.barbarian.rage/rage}` | `classes.md`:361 |

**Handling:**
- Four components move from `prose_bound` to `mixed`: the award, the Aura of Protection, Aura Expansion and Aura of Courage.
- Aura of Devotion and Mindless Rage were already `mixed` (their `progression_entry` 7 and 6) and gain their facts.
- The award keeps its accepted `gamemaster_latitude` reason: whether and why to award stays prose.

**Provenance:** 8 `CONTEXTUAL` claims, one per fact, each on one span (the two-sentence facts sit in one span each). There are 8 expected rules, one per component and family. The spans are pinned in the builder (`SPANS`).

**Control:** the same chain with nothing added gives recorded C24 lifted to 37 (identity `0adf6c66…4efb`). Its representation equals recorded C24's.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c24.json` | SHA-256 `b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb`, identity `2752ad8155c9e087826e71159c284065aa4a1e6da35220aacde08d7adc28f367`, projection `6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`, schema 36 `4b003105…7c57952` |
| Accepted `checks-actions-rests` | `checks-actions-rests-C23-PROPOSAL.json` (C23 packet), rendered `d421e77317e92a10b6a21dfde7a12f35056ec581cb761aa8cca4b5ff70046060`, identity `5a0c4b652a3299e521adcae800eb978aff2689edd5325021b7f454ad0da5381f`, schema 35 |
| Accepted `classes` | `classes-C24-PROPOSAL.json` (C24 packet), rendered `e2bb7b778e6fa280be59c47469d4207c0674f1a93bde7ff602eb0fd77fa5b435`, identity `226387df83c85316030a0716522f6fc00ac349d19122eb62d9e8c513d83857ec`, schema 36 |
| Private inputs | store `9b427fff…c6f9`, leaves `700b502b…42f7` |
| Native scripts | `.claude/review-notes/issue-15b-c9-native/scripts/common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

In recorded C24, each anchor's proposal identity equals the accepted identity above. Both accepted proposals are legal under schema 37.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `checks-actions-rests` | `404efcc46db6dc641cb9f67058e5a0e69fc46879e750634149cb4a24bfa79cdd` | `b8530841447b4ce215a47320dce45bb439f423e2502480876ed7751c0696dfc0` |
| `classes` | `abc143bbe3b5e5199008ba32d38cfdc3b9bcef1e0cd3ffd18a0e9be8de73fdb4` | `2bd1ed584d677b776e2db2c8621dcfd57cb1d6e229a6761c2ae5645b183bc640` |

## What the run proves (`reports/c25-preview.json`)

**Native validation.** `validate_candidate` finds nothing.

**Malformed variants.** There are 31, and native validation refuses each for its named reason:
- **Placement:** the award on a class feature; the aura, Expansion, Courage and Mindless Rage on a general rule; the bonus or the exclusivity on a feature with no `feature_aura`, or left alone when the aura is dropped.
- **References:** Expansion naming Courage or no component; Courage naming Rage (no `feature_aura`); Mindless Rage waiting on no component, on a general rule, or on itself.
- **Shape:** a 0-foot aura or Expansion; a bonus minimum of 0; `at_most` 0; Mindless Rage's conditions reversed or repeated.
- **Repetition:** the award, the aura and Devotion's immunity each stated twice.
- **Dropped families:** the award, the bonus, the exclusivity, Devotion's immunity and Mindless Rage's, each caught by its expected rule.
- **Missing claims:** the award, the aura and Mindless Rage without their claims.

**Schema declaration.**
- Declared at 36, the preview is refused with 8 violations. Each of the 8 schema-37 family facts is refused under 36 and admitted under 37.
- Every C24 fact (12) is admitted under both.

**Feature cases** (read back from the preview):
- Each fact is as printed.
- All three aura references resolve to the one component holding `feature_aura`.
- Mindless Rage's `while_active` equals accepted Relentless Rage's.
- The award keeps `gamemaster_latitude`.
- The Heroic Inspiration limit and reroll are unchanged.

**Round trip and gates.**
- The preview and C24-lifted (`4aa0786c-b7da-5a39-8a16-fb7b7fab1340`, payload `f920e8b3…f9ba`) both stage, reconstruct byte-identical and re-identify.
- Each passes its own publication gate and is refused against the other's oracle.

**Selection.**
- Recorded C24 stays the selected, certified successor byte for byte under the schema-37 build.
- The preview certifies nothing (`incompatible_certification`, expected until recording).
- `governing_sets_moved` and `fingerprints_moved` are both empty.
- `records_with_changed_components` is exactly the 6 touched records.
- The delivered readers see 32 → 40 facts on those records and Rage: the 8 added, and nothing else.
- No selector file changed during the run (`capability.py` `eed19eb4…`, `oracle.py` `6d684a09…`).

**Sweep.**
- Typed lines: 7 in `classes.md` and 1 in `playing-the-game.md`.
- Lines typed in part (the rest stays prose): `playing-the-game.md`:423 and `classes.md`:5623.
- C24's left prose is kept whole, and no earlier left-prose line is typed.
- C19's deferral of :423 and :425, and C17's of :361, are superseded by name.
- Only the standing 15d default ruling applies. There are no Owner decisions, no Codex determinations and no recovered authority.

**Untouched:**
- the committed oracle files;
- every pin;
- every other fact;
- Rage, Relentless Rage, the Heroic Inspiration reroll and limit, Smite of Protection, Holy Nimbus, Superior Defense and the general rule used as a probe.

## Independent delta (`delta_check.py`, `reports/c25-delta.json`)

The check uses the standard library only and imports no project code or candidate. It parses all 8 facts again by section from `playing-the-game.md` and `classes.md`.

It asserts that the preview is recorded C24 plus exactly those facts, with:
- the 4 handling moves;
- Devotion and Mindless Rage keeping their `progression_entry`;
- the award keeping `gamemaster_latitude`;
- every aura reference resolving to the one component holding `feature_aura`;
- Mindless Rage's `while_active` equal to Relentless Rage's;
- 8 claims on spans bound to their own components;
- 8 expected rules;
- obligations gaining only their families;
- every other fact untouched;
- 3,956 components before and after;
- provenance 52,507 → 52,515.

## Sandbox

`schema37.patch` is the four-file diff of the sandbox against `fb8428f3`:
- `representation.py`: the 7 families, their invariants and the schema-37 introductions;
- `projection.py`: `SCHEMA_37_VERSION` and its key and version sets;
- `schema_lift.py`: `SCHEMA_37_HASH` and the 36→37 lift;
- `validation.py`: placement, the beside rule and the reference rules.

To rebuild it:
1. Export `src/afterworlds` at `fb8428f3` with read-only git (`git ls-tree` plus `git cat-file --batch`) into a scratch directory SANDBOX_SRC, so that it holds `afterworlds/`.
2. Run `python review-15d-m1/native-c25/apply_patch.py SANDBOX_SRC`. This is a stdlib applier that matches every context and removed line exactly, and is equivalent to `patch -p2` run inside SANDBOX_SRC.

This route was run: a fresh export plus `apply_patch.py` equals the sandbox the build used, file for file (467 files, none differing). `patch` itself was not run, because it was not permitted in this session. The builder proves that only the four pinned files differ from `fb8428f3`'s blobs.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c25_preview.py` | `d35bd4634e2a4e762f3496e47da10d8dbdd052ed5da4712b877a463cfe82261d` (equals the report's `builder_sha256`) |
| `reports/c25-preview.json` | `dc8ba4e684cc2fcc1852c1d65d34dba1b0353de58fb0b5e31007b2a329b1b744` |
| `delta_check.py` | `467c2862dc185bcddc287850a643e5c81c469717de05a00bb3c5838bef85672f` |
| `reports/c25-delta.json` | `afb53cf56d5a58dd358ac786f0a4eb481db91ab8f7ce6e8820cab7c5098e11e9` |
| `schema37.patch` | `4e34f4169bd6e3942a1aa530d2e1da1aff1f49f9685ba41db461b356c6651757` |
| `apply_patch.py` | `b502ce05377bfdc138c8dee9bc31618a3e9e4c067e31a4b51dee49b853a1c427` |
| `.gitignore` | `08f97607d2a8d07f5579fe1362b14c1a98ba2c756c7f6623cd26a3c88376db79` |

## Known consequence if schema 37 enters the shared tree before recording

As with C23 and C24: under a schema-37 build, recorded C24 (schema 36) no longer publishes. The gate reports `schema_mismatch`, so store-backed suites fail setup until C25 is recorded at schema 37. C24 lifted to 37 passes its own gate at `4aa0786c-…`, but that is not the certified projection.

## The tree the proof ran on

- HEAD `fb8428f3`. The sandbox is that revision's committed `src/afterworlds` plus the patch.
- The report's `checkout` block lists runtime peers' uncommitted edits under `src/afterworlds/models/`, `pipeline/rpg/` and `services/dnd5e_state/`, and their new tests. None is a selector file, and none is under `src/afterworlds/ingestion/`. The sandbox imports none of them.

## Reproduce

```
python review-15d-m1/native-c25/build_c25_preview.py --inputs PRIVATE_DIR \
    --sandbox SANDBOX_SRC --checks CHECKS_C23_PROPOSAL --classes CLASSES_C24_PROPOSAL
python review-15d-m1/native-c25/delta_check.py
```

`--dry` stops after the pins, the sandbox proof, the sweep, the candidate's round trip, the span search and the anchors. Every output is write-once, and a rerun must reproduce it byte for byte.
