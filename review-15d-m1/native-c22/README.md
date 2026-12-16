# CRD Issue 15d (#231): C22 native SIMULATED preview (review packet)

**Status: built, simulation only. It awaits Codex review and recording authorization.**
- The full native build passed on recorded C21, and so did the independent delta check.
- Nothing here is accepted, recorded, selected, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - CRD Issue 15d C22 native preview; not an Owner acceptance or authorization`.

C22 adds the M1 sheet grants for Speed, Resistance and AC. Every grant carries typed authority: `standing`, `conditional` or `rest_selected`. Schema 34 is new.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c22-PREVIEW.json` (git-ignored), 46,061,204 bytes |
| Preview SHA-256 | `483d21b0d5b815a0490c87272d2da9f3fdcd89fe0f4ce6b2d4f7a4912f23f3f4` |
| Oracle identity | `1488245319fca0bf34ac5330798d2146e7251902f3315706bb8745ee066ab572` |
| Projection | `b5bfe933-af4c-502d-aa38-b0f195b356df` |
| Payload hash | `b4031e08ad9e3a8ac563bcb5466abf1e188984e634020a97b7ea4004b704163e` |
| Schema | `5d-representation-schema-34`, `296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d` (mint `c80b62dd`) |
| Lifts | recorded C21's, plus `5d-lift-schema-33-to-34` |

## What it builds

It runs the C21 chain on top of **recorded C21** (schema 33). The raw candidate is `../candidate-c22/c22.json`, SHA-256 `b88a11ed…3c84`. See `../candidate-c22/README.md`: 33 checks pass and 26 seeded mutations are refused.

**Added:** 55 facts on 23 components in 2 batches.

| Batch | Components | Facts | Claims | Expected rules |
| --- | --- | --- | --- | --- |
| `character-origins-feats` | 14 | 26 | 26 | 15 |
| `classes` | 9 | 29 | 34 | 10 |

The facts by family:
- 13 `speed_grant`
- 3 `speed_increase`
- 36 `damage_response_grant`: 19 standing, 1 conditional, 16 rest-selected
- 1 `condition_save_advantage`
- 2 of the accepted `unarmored_armor_class` (1 → 3 in the release)

**Handling:**
- 19 components move from `prose_bound` to `mixed`.
- 4 components were already `mixed` and keep their facts:

  | Component | Facts before | Facts after |
  | --- | --- | --- |
  | Nature's Ward | 1 | 5 |
  | Draconic Resilience | 3 | 4 |
  | Elemental Affinity | 1 | 6 |
  | Fiendish Resilience | 1 | 13 |

**Provenance:**
- There are 60 `CONTEXTUAL` claims: one per fact and source span, on spans bound to the fact's own component.
- Table cells are re-read but never claimed. This covers the Draconic Ancestors, Nature's Ward and Monk Features tables.
- Elemental Affinity's facts are each claimed on both of its sentences, :8609 and :8611.
- The 25 span sets are pinned in the builder (`SPANS`).

**Control:** the same chain with nothing added gives recorded C21 lifted to 34 (identity `751b3f20…a8fc`), and its representation equals recorded C21's.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c21.json` | SHA-256 `53e9da063932f0674273df3538e9b0cdb670a449675fbbd354b6a0f63e135832`, identity `4172936257551740de1b0956fd866e7b0c2ec70e9b307cd8a3a80c37a24ed479`, projection `cb7617d4-474c-57bb-8582-445d6d544202`, schema 33 `e0e41bb7…8024` |
| Accepted `character-origins-feats` | `character-origins-feats-C19-PROPOSAL.json` (C19 packet), rendered `ef110cc40fdb86733323591bba87200cb6baf1df4c7f572bf446f418f331ba70`, identity `6f4d4c4e58d709d673fd2cf4eb0fad990ffabfb51dbbfe82658d4cd52465f34c`, schema 31 |
| Accepted `classes` | `classes-C21-PROPOSAL.json` (C21 packet), rendered `a4e92acb5dd7e090d8c9408432cdba2915eb1286600e3ac42e294ff705292273`, identity `237d3c2dfdb94e827c53ee05dca824b24243fccbc6e583dc0f265a142054e66e`, schema 33 |
| Private inputs | store `9b427fff…c6f9`, leaves `700b502b…42f7` |
| Native scripts | `.claude/review-notes/issue-15b-c9-native/scripts/common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

In recorded C21, each anchor's proposal identity equals the accepted identity above. Both accepted proposals are legal under schema 34.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `character-origins-feats` | `0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2` | `2bd43df59ecab64abb90e2f10769fb3595bd80ffb491f70f873673ff33e695ec` |
| `classes` | `561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996` | `961940a15ba5683b59b73114cfb1ac0bbb63269eb99a3ccbbc162482452be52b` |

## What the run proves (`reports/c22-preview.json`)

### Native validation

`validate_candidate` finds nothing.

### Malformed variants

There are 21 malformed variants, and native validation refuses each one for its named reason:

- **Placement:** a `speed_grant` or `condition_save_advantage` placed on a general rule, and a grant placed on a creature.
- **Speed shape:**
  - feet together with `equal_to_speed`;
  - Walk `equal_to_speed`;
  - Speed 0;
  - an increase stating both feet and a column.
- **Authority:**
  - a `conditional` grant without its illumination;
  - a `standing` grant in darkness;
  - Night Spirit made `standing`;
  - a `rest_selected` grant without `chosen` or without its rests.
- **Choice:** `chosen` naming no component of the release, and an option not in lower snake case.
- **Dropped families:** a species Speed, Fast Movement, Night Spirit, the Poisoned save and Monk Unarmored Defense, each dropped and caught by its expected rule.
- **Missing claims:** Night Spirit and Wood Elf without their claims.

### Schema declaration

- Declared at 33, the preview has 91 violations: each of the 53 schema-34-family facts is refused under 33 and admitted under 34.
- The 2 reused `unarmored_armor_class` facts are admitted under both schemas, and so is every C21 fact (5).

### Feature cases

These are read back from the preview:
- **Authority:** 19 standing, 1 conditional and 16 rest-selected grants.
- **Night Spirit:** all damage except psychic and radiant, in dim light or darkness.
- **Dwarven Resilience:** Resistance to poison and Advantage on saves against Poisoned.
- **Dragonborn:** 10 grants, all keyed to `draconic_ancestry`.
- **Fiendish Resilience:** every damage type except force.
- **Speed:**
  - Wood Elf: walk 35;
  - Climber: climb equal to Speed;
  - Fast Movement: not in heavy armor;
  - the Monk column runs 10/15/20/25/30 at levels 2/6/10/14/18.
- **Rage:** none of Rage's components holds a grant.

### Round trip and gates

- The preview and C21-lifted (`cd8f4521-27ae-5b7b-a65c-5519ad503046`, payload `d8bbf21d…1e27`) both stage, reconstruct byte-identical and re-identify.
- Each passes its own publication gate and is refused against the other's oracle.

### Selection

- Recorded C21 stays the selected, certified successor byte for byte under the schema-34 build.
- The preview certifies nothing (`incompatible_certification`, expected until recording).
- With nothing else added, `governing_sets_moved` and `fingerprints_moved` are both empty.
- `records_with_changed_components` is exactly the 19 touched records.
- The delivered readers see the 39 → 94 facts on those records and Rage, the 55 added and nothing else.
- **`capability.py` caveat:**
  - `capability.py` was a peer's uncommitted working copy during this run, SHA-256 `8e304963…7d34`. The governing-set and fingerprint results are relative to that copy.
  - The run did not change any selector file (`oracle.py` `63d6c6e5…`, `capability.py`, `MANIFEST.in`, `pyproject.toml`).
  - A recording must recompute selection on its own head.

### Sweep

- 15 typed lines in `character-origins.md`, 10 in `classes.md` and 1 in `feats.md`.
- 7 lines are typed in part, with their other clauses left as prose in C22's own entries: `character-origins.md` :222, :355, :361, :367 and `classes.md` :4469, :8572, :8611.
- No line that an earlier candidate left as prose is typed.
- C21's left prose is kept whole.
- The deferrals and the no-Initiative reading are named.

### Untouched

- committed oracle files;
- every pin;
- every other fact in the release;
- the named siblings: Rage (`rage` and `damage_resistance`), Barbarian Unarmored Defense, Draconic Ancestry, Elf Trance and Monster Death.

## Independent delta (`delta_check.py`, `reports/c22-delta.json`)

The check uses the standard library only and imports no project code or candidate. It parses all 55 facts again from `character-origins.md`, `classes.md` and `feats.md`, including:
- the species Speed lines under their `####` headings;
- the Elven Lineages, Draconic Ancestors, Fiendish Legacies and Nature's Ward tables;
- the Monk Features Unarmored Movement column;
- each feature sentence.

It asserts that the preview is recorded C21 plus exactly those facts, with:
- the 19 handling moves;
- the 4 already-mixed components keeping their families;
- 60 claims on spans bound to their own components;
- 25 expected rules;
- obligations gaining only their families;
- Rage's `damage_resistance` still holding only `damage_response`;
- every other fact untouched (`unarmored_armor_class` 1 → 3);
- 3,956 components before and after;
- provenance 52,422 → 52,482.

The delta report's SHA-256 is `7ee09fe267d565498f9b06204dd2b755d89cf5cfa768ee7355610758b7ee89b8`.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c22_preview.py` | `71ebd3d5cfe13b7381eaa0c7c7cf863798109a700f49a11e27164c5f65f09917` (equals the report's `builder_sha256`) |
| `reports/c22-preview.json` | `382ab1f7a44d66d9dff41e5d066a96b53e0d0b5bb55e3a1460d66c5356c2c0ea` |
| `delta_check.py` | `c0dca7370ddeafa60abf93cc3a655aebb8291cb0309aaa583a1e0bf5de68c8ae` |
| `reports/c22-delta.json` | `7ee09fe267d565498f9b06204dd2b755d89cf5cfa768ee7355610758b7ee89b8` |
| `.gitignore` | `08f97607d2a8d07f5579fe1362b14c1a98ba2c756c7f6623cd26a3c88376db79` |

All packet files are LF. The build took 2,247 s.

## Known branch consequence until recording

Under the schema-34 build, recorded C21 (schema 33) no longer publishes. The publication gate reports `schema_mismatch` for a candidate that declares schema 33 when the build implements schema 34. Store-backed suites that publish C21 therefore fail setup on this branch until C22 is recorded at schema 34. This is the same temporary mismatch the C21 mint produced.

C21 lifted to 34 passes its own gate at `cd8f4521-27ae-5b7b-a65c-5519ad503046`, but that is not the certified projection.

## The tree the proof ran on

The proof ran at `c80b62dd`, the mint.

- **After it:** `bb199402` changed only the import order in two test modules, and `fb95b3ea` added this packet and `candidate-c22/README.md`. `git diff --stat c80b62dd HEAD -- src/afterworlds/ingestion review-15d-m1/candidate-c22 tests/ingestion` shows only those three files.
- **Unchanged since then:** `src/afterworlds/ingestion/`, the candidate data, the SRD sources and the native scripts.
- **Listed in the report's `checkout` block:** peers' uncommitted runtime edits under `src/afterworlds/api/`, `pipeline/rpg/` (including `capability.py`) and `services/`, and tests under `tests/pipeline/` and `tests/services/`.
- No file under `src/afterworlds/ingestion/` was modified. A peer has since edited `tests/ingestion/mechanical/test_relentless_persistent_rage_on_published_release.py`, a publishing test that this build does not run.

## Reproduce

```
python review-15d-m1/native-c22/build_c22_preview.py --inputs PRIVATE_DIR \
    --origins ORIGINS_C19_PROPOSAL --classes CLASSES_C21_PROPOSAL
python review-15d-m1/native-c22/delta_check.py
```

`--dry` stops after the pins, the sweep, the candidate's round trip, the span search and the anchors. Every output is write-once, and a rerun must reproduce it byte for byte.
