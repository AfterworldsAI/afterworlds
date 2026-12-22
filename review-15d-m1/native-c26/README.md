# CRD Issue 15d (#231): C26 native SIMULATED preview (review packet)

**Status: built, simulation only. It awaits Codex review under delegated authority, then Owner review. No recording is authorized.**
- The full native build passed on recorded C25 (5,161 s), and so did the independent delta check.
- Nothing here is accepted, recorded, selected, published or switched on. Shared `src/` and `tests/` are untouched: schema 38 lives only in a sandbox copy of `src`.
- The acceptance evidence is labelled `SIMULATION ONLY - CRD Issue 15d C26 native preview; not an Owner acceptance or authorization`.

C26 types:
- the four Fighting Style feats (category and prerequisite; Archery, Defense, Great Weapon Fighting, Two-Weapon Fighting effects);
- the features that grant one: Fighter 1, Paladin 2, Ranger 2, and Champion 7 Additional Fighting Style, with the Fighter's replacement;
- the Paladin's Blessed Warrior and the Ranger's Druidic Warrior cantrip options, with their cantrip swaps;
- the Troll's Loathsome Limbs: its trigger, the limb, Exhaustion and regrowth.

Its 4/Day, the limb's turn and the X/Day Long Rest regain stay their accepted C20 and C21 facts. Schema 38 is new. The contract peers build on is `../../.claude-pr/m1-styles-scratch/contracts.md`, revision 3.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c26-PREVIEW.json` (git-ignored), 46,119,421 bytes |
| Preview SHA-256 | `0256ded80d4f3b7c429f2d2b7057b136ead7000901d58133cbffa523a0f37815` |
| Oracle identity | `b9d65f1020bf12e8e188989f7bd63e806463ec59dfde6246c533ee39069b3b70` |
| Projection | `e2a302e9-ace9-542f-93cb-ba29ed6a16ca` |
| Payload hash | `3e873eed6a2f26b17a047435c0afaaed90cd3b9030585f4f7609d3ef2977a35d` |
| Schema | `5d-representation-schema-38`, `b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29` |
| Lifts | recorded C25's, plus `5d-lift-schema-37-to-38` |

## What it builds

It runs the C25 chain on top of **recorded C25** (schema 37). The raw candidate is `candidate/c26.json`:
- `derive_c26.py` writes it (stdlib), reading the pinned SRD files, recorded C25 and the C25 candidate;
- `reviewed.json` holds the readings, left prose, deferrals and the superseded deferral;
- `validate_c26.py` re-reads every value by its own route: 27 checks pass and 44 seeded mutations are refused (`validation.json`).

**Added:** 15 facts on 15 components in 3 batches, in the base's anchor order (monsters, character-origins-feats, classes).

| Batch | Component | Fact | Source |
| --- | --- | --- | --- |
| `character-origins-feats` | `feats.{archery,defense,great_weapon_fighting,two_weapon_fighting}/category` | `fighting_style_feat {}` | `feats.md`:87, :93, :99, :105 |
| `character-origins-feats` | `feats.archery/archery` | `weapon_attack_roll_bonus {2, ranged}` | :89 |
| `character-origins-feats` | `feats.defense/defense` | `armored_armor_class_bonus {1, [light, medium, heavy]}` | :95 |
| `character-origins-feats` | `feats.great_weapon_fighting/great_weapon_fighting` | `damage_die_floor {2, 3, melee, two hands, [two_handed, versatile], optional}` | :101 (both sentences) |
| `character-origins-feats` | `feats.two_weapon_fighting/two_weapon_fighting` | `extra_attack_ability_damage {of: equipment.weapons.light/light}` | :107 |
| `classes` | `classes.fighter.fighting_style/fighting_style` | `fighting_style_feat_choice {1, its progression, replaceable}` | `classes.md`:4715, :4717 |
| `classes` | `classes.paladin.fighting_style/fighting_style`, `classes.ranger.fighting_style/fighting_style` | `fighting_style_feat_choice {1, …, not replaceable}` | :5578, :6362 |
| `classes` | `classes.fighter.champion.additional_fighting_style/additional_fighting_style` | `fighting_style_feat_choice {1, …, not replaceable}` | :4803 |
| `classes` | `classes.paladin.fighting_style/blessed_warrior` | `fighting_style_cantrip_option {instead_of the feature, 2, classes.cleric, classes.paladin, charisma, swap}` | :5580 |
| `classes` | `classes.ranger.fighting_style/druidic_warrior` | `fighting_style_cantrip_option {…, 2, classes.druid, classes.ranger, wisdom, swap}` | :6364 |
| `monsters` | `monsters.troll.troll/traits` | `creature_limb_severance {Loathsome Limbs, trait, end_of_turn, any turn, Bloodied, slashing 15, 1 limb, becomes monsters.troll.troll_limb, in its space, 1 Exhaustion per missing limb, regrows on next HP regain}` | `monsters-A-Z.md`:17246 |

**Handling:**
- 13 components move from `prose_bound` to `mixed`.
- The Champion feature (its `progression_entry` 7) and the Troll's traits were already `mixed`, and they gain their facts.

**Provenance:** 16 `CONTEXTUAL` claims, one per fact and span (the Fighter's fact cites two paragraphs, which are two spans). There are 15 expected rules, one per component and family. The spans are pinned in the builder (`SPANS`).

**Superseded deferral:** C25's `not_in_this_candidate` deferral of `monsters-A-Z.md`:17246 ("Troll Loathsome Limbs (beyond its typed 4/Day)", deferred to the M2 combat engine) is superseded by name. The reason is the #231 M1 instruction for working Loathsome Limbs.

**Control:** the same chain with nothing added gives recorded C25 lifted to 38 (identity `dfce745c…1478`). Its representation equals recorded C25's.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c25.json` | SHA-256 `f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c`, identity `64c513fe…4482`, projection `bca371d8-c6cb-56de-a846-c5a08bf1e119`, schema 37 `10d8d40c…93ac` |
| Accepted `monsters` | `monsters-C21-PROPOSAL.json` (C21 packet), rendered `6dc16a56…bad1`, identity `6362b43f…b1dd`, schema 33 |
| Accepted `character-origins-feats` | `character-origins-feats-C24-PROPOSAL.json` (C24 packet), rendered `f4319619…0d8a`, identity `ad3f739b…28b0`, schema 36 |
| Accepted `classes` | `classes-C25-PROPOSAL.json` (C25 packet), rendered `2bd1ed58…c640`, identity `abc143bb…fdb4`, schema 37 |
| Private inputs | store `9b427fff…c6f9`, leaves `700b502b…42f7` |
| Native scripts | `common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

In recorded C25, each anchor's proposal identity equals the accepted identity above. All three accepted proposals are legal under schema 38.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `monsters` | `7120c62e45e3d6d45052b930ac7124c89e7b7c31729a107febb28e7e14ebe71e` | `a3d5e3c97b9bce7982af5580425fb18aa5f877f84d7c4bca0e9dcffd6f3a41da` |
| `character-origins-feats` | `ea68ce34859c4cd3136ba3ec7230b8a5226268e708c9ee3c321cae2aff2e79da` | `2eb8bf2954d5b7413f52bdfa70ccb840c417c915f2c726a992b297379d6af360` |
| `classes` | `141320dcfc174877baf2e2e733904cf641246010b462ead8f34074f8b182359c` | `4eb51724573877dc03041f5d777342cd1d5ff9b92236787ce8a39641a269a3bb` |

## What the run proves (`reports/c26-preview.json`)

**Native validation.** `validate_candidate` finds nothing.

**Malformed variants.** There are 44, and native validation refuses each for its named reason:
- **Placement:** a feat family on a class feature, general rule or creature; a feature family on a feat or general rule; the limb fact on a class feature.
- **References:**
  - Two-Weapon Fighting naming a rule with no `light_extra_attack`, or no component;
  - an option `instead_of` another record's choice, itself, no component, or a dropped choice;
  - an option's list or class not being a class;
  - the limb becoming a feat;
  - the limb on another entry or section, or with the entry's `creature_entry_usage` dropped.
- **Shape:** zero bonus, faces, count, cantrips, threshold, limbs or Exhaustion; Defense with no armor or out of order; GWF counting 2 as 2, or properties reversed.
- **Repetition:** the category, the Fighter's choice and the limb fact each stated twice.
- **Dropped families:** the category, Archery, GWF, the Ranger's choice, Druidic Warrior's option and the limb fact, each caught by its expected rule.
- **Missing claims:** category, choice, option and limbs without their claims.

**Schema declaration.**
- Declared at 37, the preview is refused with 15 violations. Each of the 15 schema-38 family facts is refused under 37 and admitted under 38.
- Every C25 fact (8) is admitted under both.

**Feature cases** (read back from the preview):
- Each fact is as printed.
- Two-Weapon Fighting names the Light rule's `light_extra_attack`.
- Each option is instead of its own feature's choice, and names class records.
- The choices gain at levels 1, 2, 2 and 7.
- The limb becomes a creature, and the entry's accepted uses are 4/Day.

**Round trip and gates.**
- The preview and C25-lifted (`54dc79d0-4f70-5548-bbab-ac04a6c24886`) both stage, reconstruct byte-identical and re-identify.
- Each passes its own publication gate and is refused against the other's oracle.

**Selection** (`selection` in the report):
- Recorded C25 stays the selected, certified successor byte for byte under the schema-38 build.
- The preview certifies nothing (`incompatible_certification`, expected until recording).
- `governing_sets_moved` and `fingerprints_moved` are both empty.
- `records_with_changed_components` is exactly the 9 touched records.
- The delivered readers see 20 → 35 facts on those records and the Light rule: the 15 added, and nothing else.

**Untouched:**
- the committed oracle files;
- every pin;
- every other fact;
- the Light rule, the X/Day rule, the Troll Limb, the three classes' progressions, Rage and the general rule used as a probe.

## Independent delta (`delta_check.py`, `reports/c26-delta.json`)

The check uses the standard library only and imports no project code or candidate. It parses all 15 facts again by section from `feats.md`, `classes.md` and `monsters-A-Z.md`.

It asserts that the preview is recorded C25 plus exactly those facts, with:
- the 13 handling moves;
- the references resolved;
- the Troll's accepted 4/Day unchanged;
- 16 claims on spans bound to their own components;
- 15 expected rules;
- obligations gaining only their families;
- every other fact untouched;
- 3,956 components before and after;
- provenance 52,515 → 52,531.

Rerunning it reproduces the report byte for byte, which was checked several times, including after the packet was Black-formatted.

## Sandbox

`schema38.patch` is the four-file diff of the sandbox against `ee8e56a7` (#258's merge):
- `representation.py`: the 8 families, their minimums, two shape rules (Defense's armor order; GWF's property order and `treated_as > faces_at_most`), and the schema-38 introductions;
- `projection.py`: `SCHEMA_38_VERSION` and its key and version sets;
- `schema_lift.py`: `SCHEMA_38_HASH` and the 37→38 lift;
- `validation.py`: placement (feat, class feature, creature; at most once per component) and the relational rules (`instead_of`, class records, `of` holding `light_extra_attack`, `becomes` a creature, beside the same entry's `creature_entry_usage`).

No vocabulary member and no field on an accepted family is added. `FeatCategory` is unchanged, so `grants._check_feat_source` admits no style feat.

To rebuild it:
1. Run `python review-15d-m1/native-c26/export_sandbox.py SANDBOX_SRC`. This is a read-only git export of `src/afterworlds` at `ee8e56a7`.
2. Run `python review-15d-m1/native-c26/apply_patch.py SANDBOX_SRC`.

`make_patch.py --check EMPTY_DIR` runs both steps and proved the result equals the sandbox the build used, file for file (471 files, none differing). The builder also proves that only the four pinned files differ from `ee8e56a7`'s blobs.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c26_preview.py` | `4e59040ba3f0d12d99fc98dc7001fa5d7e01df2d916d08bc4d31801891be64b3` (equals the report's `builder_sha256`) |
| `reports/c26-preview.json` | `2730cdab62db5c030541fe2cd8931fdeeb6f847c557e682b33f755581c7e0596` |
| `delta_check.py` | `dbabaa3d4f066a751da895798a67ed1c6f850c91b1eb6db70beb40384d56047d` |
| `reports/c26-delta.json` | `f6ec090d22433c72968cf8534067e5c9bc07fc6f4f8c6efec4a305ebd93cb893` |
| `schema38.patch` | `0612ba1f2da3d165a0bfee1b23a1edb9ca91a0af9b3b4fcb86bce0174c0d635e` |
| `apply_patch.py` | `fe85323288755c25017b4324ac82eda71b5fb5358b4e7015cd3e858073337fec` |
| `export_sandbox.py` | `fc7e8e77863c1719d3fb28a45021876bdfeb45c65b71170f6c41e3bfb42c7fae` |
| `make_patch.py` | `2a0ddf8a83304c5cf32272de5b4da9ed6ec1350c40d070c004bd03d9517d11b7` |
| `.gitignore` | `08f97607d2a8d07f5579fe1362b14c1a98ba2c756c7f6623cd26a3c88376db79` |
| `candidate/c26.json` | `3480efd519e36e4dcf409250c292e361554ca80ac3c6782d6dc3347e55638181` |
| `candidate/derive_c26.py` | `b620a4b65af34189488a49037f9d436ca76430e87103fdd61fd339f8e0000cf4` |
| `candidate/reviewed.json` | `7d3cca4309ac26522d803a14735f369df30c177f0f813221958b1208725825ed` |
| `candidate/validate_c26.py` | `a424d50b825c584cdf9d56d64d7c5b4beeee2c9e85f36ee5b5069fced9aafcb5` |
| `candidate/validation.json` | `34a375aa98c56597da82e9ddb9b12e87997a642996b55d60de39edf3377d188b` |

## Known consequence if schema 38 enters the shared tree before recording

As with C23 to C25: under a schema-38 build, recorded C25 (schema 37) no longer publishes. The gate reports `schema_mismatch`, so store-backed suites fail setup until C26 is recorded at schema 38. C25 lifted to 38 passes its own gate at `54dc79d0-…`, but that is not the certified projection.

The runtime peers' readers of these families therefore need `schema38.patch` and the C26 recording to land together.

## The tree the proof ran on

- HEAD `ee8e56a7`. The sandbox is that revision's committed `src/afterworlds` plus the patch.
- The report's `checkout` block lists runtime peers' uncommitted edits under `src/afterworlds/` (`pipeline/rpg/`, `services/`, `models/`, `api/`, including the new `fighting_style.py` and `troll_limbs.py`) and their tests. None is under `ingestion/` or is a selector file, and the sandbox imports none of them.
- `selection` imports `tests/services/dnd5e_state/builders.py` from the working tree, as C25 did.

## Reproduce

```
python review-15d-m1/native-c26/candidate/derive_c26.py
python review-15d-m1/native-c26/candidate/validate_c26.py
python review-15d-m1/native-c26/build_c26_preview.py --inputs PRIVATE_DIR \
    --sandbox SANDBOX_SRC --monsters MONSTERS_C21_PROPOSAL \
    --feats FEATS_C24_PROPOSAL --classes CLASSES_C25_PROPOSAL
python review-15d-m1/native-c26/delta_check.py
```

`--dry` stops after the pins, the sandbox proof, the sweep, the candidate's round trip, the span search and the anchors. Every output is write-once, and a rerun must reproduce it byte for byte.
