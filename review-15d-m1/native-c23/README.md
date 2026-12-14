# CRD Issue 15d (#231): C23 native SIMULATED preview (review packet)

**Status: built, simulation only. It awaits Codex review and recording authorization.**
- The full native build passed on recorded C22, and so did the independent delta check.
- Nothing here is accepted, recorded, selected, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - CRD Issue 15d C23 native preview; not an Owner acceptance or authorization`.

C23 types Berserker Retaliation's trigger and attack, Halfling Luck, the Heroic Inspiration reroll and its cost, and the one-die rule for rerolls and replacements under Advantage or Disadvantage. Schema 35 is new.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c23-PREVIEW.json` (git-ignored), 46,066,131 bytes |
| Preview SHA-256 | `ca269dcb6241d92fcd0efa4c6218102e6cb807944c7702b9aaece14a873efd2e` |
| Oracle identity | `bc5393703348e8b2aca72dad09531a77fb7841974eda8c54a48cc52842430f44` |
| Projection | `3ced5593-0c85-5475-b475-c3d8ac598201` |
| Payload hash | `b5ee643043de8f579514924bd13e6933f90cf3c9aafb08c0355b7c27accde6d7` |
| Schema | `5d-representation-schema-35`, `9d95955e87f0f208d591bd47a725fa09747159b07b635b9cfadddae0c23f6a04` |
| Lifts | recorded C22's, plus `5d-lift-schema-34-to-35` |

## What it builds

It runs the C22 chain on top of **recorded C22** (schema 34). The raw candidate is `../candidate-c23/c23.json`, SHA-256 `db0db976…a29`. See `../candidate-c23/README.md`: 29 checks pass and 29 seeded mutations are refused.

**Added:** 7 facts on 4 components in 3 batches.

| Batch | Component | Facts | Source |
| --- | --- | --- | --- |
| `checks-actions-rests` | `play.d20_tests/heroic_inspiration` | `die_reroll {context: null, on_face: null, must_use_new_roll: true}`; `resource_expenditure {heroic_inspiration, expended: true}` | `playing-the-game.md`:419 |
| `checks-actions-rests` | `play.d20_tests/rerolls` | `advantage_die_alteration_limit {at_most_dice: 1, roller_chooses: true}` | `playing-the-game.md`:413 |
| `character-origins-feats` | `character_origins.halfling/luck` | `die_reroll {context: d20_test, on_face: 1, must_use_new_roll: true}` | `character-origins.md`:291 |
| `classes` | `classes.barbarian.path_of_the_berserker.retaliation/retaliation` | `action_economy {reaction}`; `action_allowance {attack_roll, 1, owning_effect}`; `damage_triggered_attack {5 ft, melee, [weapon, unarmed_strike]}` | `classes.md`:365 |

**Handling:**
- Three components move from `prose_bound` to `mixed`.
- Retaliation was already `mixed` (its level-10 `progression_entry`) and gains its 3 facts.

**Provenance:** 7 `CONTEXTUAL` claims, one per fact, each on its own component's span. There are 7 expected rules, one per component and family. The spans are pinned in the builder (`SPANS`).

**Not typed: the Unarmed Strike (missing authority).**
- Every one of the 12 `glossary.unarmed_strike` spans is accepted in `actions-pilot`, whose recorded anchor is `51d72a0e…f014`.
- The two on-disk `actions-pilot` proposals have identities `86d51bf7…` and `62594095…`, and the private store has no proposals table. So the batch cannot be excised natively.
- The report's `unarmed_strike_authority` proves this with project code. All five components are byte-identical in the preview.

**Control:** the same chain with nothing added gives recorded C22 lifted to 35 (identity `f60f2522…a04c`), and its representation equals recorded C22's.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c22.json` | SHA-256 `294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26`, identity `1488245319fca0bf34ac5330798d2146e7251902f3315706bb8745ee066ab572`, projection `b5bfe933-af4c-502d-aa38-b0f195b356df`, schema 34 `296300d2…aa5d` |
| Accepted `checks-actions-rests` | `checks-actions-rests-C19-PROPOSAL.json` (C19 packet), rendered `0d505a283611c9dd79ac8494730bf51aab6f050785c307ee93418f29f13a35f6`, identity `850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5`, schema 31 |
| Accepted `character-origins-feats` | `character-origins-feats-C22-PROPOSAL.json` (C22 packet), rendered `2bd43df59ecab64abb90e2f10769fb3595bd80ffb491f70f873673ff33e695ec`, identity `0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2`, schema 34 |
| Accepted `classes` | `classes-C22-PROPOSAL.json` (C22 packet), rendered `961940a15ba5683b59b73114cfb1ac0bbb63269eb99a3ccbbc162482452be52b`, identity `561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996`, schema 34 |
| Private inputs | store `9b427fff…c6f9`, leaves `700b502b…42f7` |
| Native scripts | `.claude/review-notes/issue-15b-c9-native/scripts/common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

In recorded C22, each anchor's proposal identity equals the accepted identity above. All three accepted proposals are legal under schema 35.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `checks-actions-rests` | `b3ab690eb7124ade88aa4b37c6939b3784d73b413bc086fd41fa8abb63bcb568` | `06a1c24b5ce46d5fd554a3284b95acd81bb016390d431fa1ca6c6fc1022f7b7b` |
| `character-origins-feats` | `5f0856b21fcdb4f6b3f3e7f6a33520abfcb995575e8c2f4e4eea53de08b6ae69` | `9daf44c14ac909aad74395d4e4947f845680c5958ef5cd54a0b4db557ba1023f` |
| `classes` | `1e5b930a2cbe31bd5a4ab88e91b8da02eaa9ca7f5c70f19d01a55b58e2df4f79` | `e05433258e74910fbde9bf80a5de0bbbeaa4a1d662804bc80f46c8520ca17314` |

## What the run proves (`reports/c23-preview.json`)

**Native validation.** `validate_candidate` finds nothing.

**Malformed variants.** There are 17, and native validation refuses each for its named reason:
- **Placement:** Retaliation's trigger on a general rule; the one-die limit on a species.
- **Pairing:** Retaliation's trigger without its Reaction, or without its one attack; spending Heroic Inspiration without its reroll; the limit stated twice.
- **Shape:** 0 feet; the means reversed; Luck on face 21 or without its d20; a limit of 0 dice.
- **Dropped families:** the trigger, Luck's reroll, the Heroic Inspiration cost and the limit, each caught by its expected rule.
- **Missing claims:** Luck and the trigger without their claims.

**Schema declaration.**
- Declared at 34, the preview is refused: each schema-35 family fact is refused under 34 and admitted under 35.
- The `heroic_inspiration` spend is refused under 34 and admitted under 35.
- Retaliation's reaction and one attack (the Opportunity Attack's shape) are admitted under both, and so is every C22 fact (55).

**Feature cases** (read back from the preview):
- Retaliation's reaction and one attack equal the accepted Opportunity Attack's, fact for fact.
- The Heroic Inspiration limit holds only `heroic_inspiration_limit`, unchanged.
- The Unarmed Strike components stay as accepted: four `prose_bound`, Grapple `mixed`.

**Round trip and gates.**
- The preview and C22-lifted (`f5170d44-50b6-5698-b5b6-6ef99bf85ddc`, payload `479db8b0…f543`) both stage, reconstruct byte-identical and re-identify.
- Each passes its own publication gate and is refused against the other's oracle.

**Selection.**
- Recorded C22 stays the selected, certified successor byte for byte under the schema-35 build.
- The preview certifies nothing (`incompatible_certification`, expected until recording).
- `governing_sets_moved` and `fingerprints_moved` are both empty.
- `records_with_changed_components` is exactly the 3 touched records.
- The delivered readers see 18 → 25 facts on those records and the Opportunity Attack: the 7 added, and nothing else.
- No selector file changed during the run (`capability.py` `ede21e8e…`, `oracle.py` `2262fa75…`).

**Sweep.**
- Typed lines: 1 in `character-origins.md`, 1 in `classes.md`, 2 in `playing-the-game.md`. Only `:419` is typed in part; its first sentence (the GM award) stays prose.
- C22's left prose is kept whole, and no earlier left-prose line is typed.
- C19's deferral of :413 and :419 is superseded by name.
- The deferred rerolls and replacements, the one-die reading, the Owner's rulings and the Unarmed Strike's missing authority are named.

**Untouched:**
- the committed oracle files;
- every pin;
- every other fact;
- the Opportunity Attack, the Heroic Inspiration limit, the glossary's Heroic Inspiration, all five Unarmed Strike components, Rage Damage and the general rule used as a probe.

## Independent delta (`delta_check.py`, `reports/c23-delta.json`)

The check uses the standard library only and imports no project code or candidate. It parses all 7 facts again from `classes.md` (under `#### Level 10: Retaliation`), `character-origins.md` (under `### Halfling`) and `playing-the-game.md`.

It asserts that the preview is recorded C22 plus exactly those facts, with:
- the 3 handling moves;
- Retaliation keeping its `progression_entry`;
- Retaliation's reaction and one attack equal to the Opportunity Attack's;
- 7 claims on spans bound to their own components;
- 7 expected rules;
- obligations gaining only their families;
- the `heroic_inspiration` spend going 0 → 1;
- the named siblings and the `actions-pilot` anchor unchanged;
- every other fact untouched;
- 3,956 components before and after;
- provenance 52,482 → 52,489.

The delta report's SHA-256 is `155c55b0df553db823afff07b0687c5bef77095600df0daa44f62cae8883a139`.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c23_preview.py` | `7e87fe924d88da3d041275e09a140a5207e4d48595c41c4b98cf86d9258180ea` (equals the report's `builder_sha256`) |
| `reports/c23-preview.json` | `3f48b259a1b0b071f2e5fe096074c040e1ea771fe4f9187260bd42f95d95cdfe` |
| `delta_check.py` | `d1b68db48edbd1c67c0bb33563a8d2982c2e60a07719c3d389870af660d0900f` |
| `reports/c23-delta.json` | `155c55b0df553db823afff07b0687c5bef77095600df0daa44f62cae8883a139` |
| `.gitignore` | `08f97607d2a8d07f5579fe1362b14c1a98ba2c756c7f6623cd26a3c88376db79` |

All packet files are LF. The build took 2,017 s.

## Known branch consequence until recording

Under the schema-35 build, recorded C22 (schema 34) no longer publishes. The publication gate reports `schema_mismatch` for a candidate that declares schema 34 when the build implements schema 35. Store-backed suites that publish C22 therefore fail setup on this branch until C23 is recorded at schema 35. This is the same temporary mismatch every earlier mint produced.

C22 lifted to 35 passes its own gate at `f5170d44-50b6-5698-b5b6-6ef99bf85ddc`, but that is not the certified projection.

## The tree the proof ran on

- HEAD `f06432e3`, with the schema-35 mint (`representation.py`, `validation.py`, `projection.py`, `schema_lift.py`) and its test pins uncommitted. They were then committed unchanged as `006718c1`, before this packet.
- The report's `checkout` block lists peers' uncommitted runtime edits under `src/afterworlds/api/`, `models/`, `pipeline/` and `services/`, and tests under `tests/pipeline/` and `tests/services/`. None is a selector file, and none is under `src/afterworlds/ingestion/`.

## Reproduce

```
python review-15d-m1/native-c23/build_c23_preview.py --inputs PRIVATE_DIR \
    --checks CHECKS_C19_PROPOSAL --origins ORIGINS_C22_PROPOSAL \
    --classes CLASSES_C22_PROPOSAL
python review-15d-m1/native-c23/delta_check.py
```

`--dry` stops after the pins, the sweep, the candidate's round trip, the span search, the anchors and the Unarmed Strike authority proof. Every output is write-once, and a rerun must reproduce it byte for byte.
