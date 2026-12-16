# CRD Issue 15d (#231): C23 native SIMULATED preview (review packet)

**Status: amended and rebuilt, simulation only. It awaits Codex review and recording authorization.**
- The full native build passed on recorded C22, and so did the independent delta check.
- Nothing here is accepted, recorded, selected, published or switched on.
- The acceptance evidence is labelled `SIMULATION ONLY - CRD Issue 15d C23 native preview; not an Owner acceptance or authorization`.

C23 types:
- Berserker Retaliation's trigger and attack;
- Halfling Luck;
- the Heroic Inspiration reroll and its cost;
- the one-die rule for rerolls and replacements under Advantage or Disadvantage;
- the Unarmed Strike's reach, effect choice and Damage attack;
- Gift of the Depths' Swim Speed.

Schema 35 is new. It was amended in place before any recording.

**Superseded (never recorded):**
- the first C23 preview, `ca269dcb…efd2e` (identity `bc539370…0f44`);
- its schema hash `9d95955e…3f6a04`;
- the evidence in `006718c1` and `d84302a4`.

## Preview identity

| | Value |
| --- | --- |
| Preview file | `preview/srd-5-2-1-corpus-8781d4e0-a3b-c23-PREVIEW.json` (git-ignored), 46,073,431 bytes |
| Preview SHA-256 | `5b6490d5a10561ef437c59506da886c68c3a451cd390af0c077d3a0d8741626c` |
| Oracle identity | `a289372023ab9c6f2d0fd6d1e6b44dc98426cc62587c61e0693fe3f4453e20c7` |
| Projection | `4e35ede4-abc9-50bb-8e96-cb8a4942b8b1` |
| Payload hash | `4337fa0878647ccda418a8fa3a432b1c74dacc74cf9927d0a75e564b5b80a69b` |
| Schema | `5d-representation-schema-35`, `be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787` |
| Lifts | recorded C22's, plus `5d-lift-schema-34-to-35` |

## What it builds

It runs the C22 chain on top of **recorded C22** (schema 34).

The raw candidate is `../candidate-c23/c23.json`, SHA-256 `885336f1…0fd3`. See `../candidate-c23/README.md`: 30 checks pass and 41 seeded mutations are refused.

**Added:** 11 facts on 8 components in 5 batches, in the base's anchor order.

| Batch | Component | Facts | Source |
| --- | --- | --- | --- |
| `actions-pilot` | `glossary.unarmed_strike/definition` | `attack_reach {melee, 5}` | `rules-glossary.md`:1493 |
| `actions-pilot` | `glossary.unarmed_strike/effect_choice` | `effect_option_choice [damage_option, grapple_option, shove_option]` | `rules-glossary.md`:1495 |
| `actions-pilot` | `glossary.unarmed_strike/damage_option` | `formula_attack {strength, +PB, bludgeoning, 1 + strength}` | `rules-glossary.md`:1497 |
| `class-option-catalogues` | `classes.warlock.eldritch_invocation_options.gift_of_the_depths/gift_of_the_depths` | `speed_grant {swim, equal_to_speed}` | `classes.md`:9040 |
| `checks-actions-rests` | `play.d20_tests/heroic_inspiration` | `die_reroll {context: null, on_face: null, must_use_new_roll: true}`; `resource_expenditure {heroic_inspiration, expended: true}` | `playing-the-game.md`:419 |
| `checks-actions-rests` | `play.d20_tests/rerolls` | `advantage_die_alteration_limit {at_most_dice: 1, roller_chooses: true}` | `playing-the-game.md`:413 |
| `character-origins-feats` | `character_origins.halfling/luck` | `die_reroll {context: d20_test, on_face: 1, must_use_new_roll: true}` | `character-origins.md`:291 |
| `classes` | `classes.barbarian.path_of_the_berserker.retaliation/retaliation` | `action_economy {reaction}`; `action_allowance {attack_roll, 1, owning_effect}`; `damage_triggered_attack {5 ft, melee, [weapon, unarmed_strike]}` | `classes.md`:365 |

**Handling:**
- Seven components move from `prose_bound` to `mixed`.
- Retaliation was already `mixed` (its level-10 `progression_entry`) and gains its 3 facts.
- Grapple stays `mixed` as accepted, and Shove stays `prose_bound`.

**Provenance:** 13 `CONTEXTUAL` claims. That is one per fact and span: the Damage attack's three sentences are three spans. There are 11 expected rules, one per component and family. The spans are pinned in the builder (`SPANS`).

**Recovered inputs, no pickle.**
- The `actions-pilot` and `class-option-catalogues` proposals are the recovered files that the candidate's `recovered_authority` names.
- Each is pinned by rendered digest and loaded from JSON with `load_proposal(path, expected_identity=<recorded C22's anchor>)`.
- The report's `recovered_authority` proves the pin, the identity and the declared schema for all three recovered batches. It also proves that every Unarmed Strike span is accepted in `actions-pilot` and every Gift span in `class-option-catalogues`.
- `rules-glossary-completion` is proved but not typed. The glossary Heroic Inspiration twin is not needed and stays byte-identical.

**Control:** the same chain with nothing added gives recorded C22 lifted to 35 (identity `e4401fbe…0301`). Its representation equals recorded C22's.

## Bound inputs

| Input | Value |
| --- | --- |
| Base `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c22.json` | SHA-256 `294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26`, identity `1488245319fca0bf34ac5330798d2146e7251902f3315706bb8745ee066ab572`, projection `b5bfe933-af4c-502d-aa38-b0f195b356df`, schema 34 `296300d2…aa5d` |
| Accepted `actions-pilot` (recovered) | `actions-pilot-RECOVERED-8781d4e0-a3b-PROPOSAL.json`, rendered `be243936b025d7dda8ef60c13e6e8c1f9940dda03963adb31f1ff15139291ff6`, identity `51d72a0e059958dd33b2912e14c628aad6c2a9c02f1af8f070b7d3dcd33cf014`, schema 15 |
| Accepted `class-option-catalogues` (recovered) | `class-option-catalogues-RECOVERED-8781d4e0-a3b-PROPOSAL.json`, rendered `b4f6f226b013c9271d59afa4247bc021ba5a591cce88353185a58c0ffcb6884d`, identity `6d11f46a95c5a03d519be29ccaea43895ede4930d678116c7b0615e9a24236c2`, schema 16 |
| Accepted `checks-actions-rests` | `checks-actions-rests-C19-PROPOSAL.json` (C19 packet), rendered `0d505a283611c9dd79ac8494730bf51aab6f050785c307ee93418f29f13a35f6`, identity `850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5`, schema 31 |
| Accepted `character-origins-feats` | `character-origins-feats-C22-PROPOSAL.json` (C22 packet), rendered `2bd43df59ecab64abb90e2f10769fb3595bd80ffb491f70f873673ff33e695ec`, identity `0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2`, schema 34 |
| Accepted `classes` | `classes-C22-PROPOSAL.json` (C22 packet), rendered `961940a15ba5683b59b73114cfb1ac0bbb63269eb99a3ccbbc162482452be52b`, identity `561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996`, schema 34 |
| Recovered, proved only: `rules-glossary-completion` | rendered `d184f15cfbe9e2d30fdc611f5030527d9e8c31261273842babd5f71a9ce9b2ec`, identity `38dc2df713e64a8da6a7713f19b4ecb4ce58fbd47303de2c68d2b9195b2db34f`, schema 16 |
| Private inputs | store `9b427fff…c6f9`, leaves `700b502b…42f7` |
| Native scripts | `.claude/review-notes/issue-15b-c9-native/scripts/common.py` `20761dc0…`, `excise.py` `80a177b3…`, used in place and unchanged |

In recorded C22, each anchor's proposal identity equals the accepted identity above. All five accepted proposals are legal under schema 35.

## New proposals (preview only)

| Batch | Identity | Rendered SHA-256 |
| --- | --- | --- |
| `actions-pilot` | `30f0358b885ab002db2061bff30d4aa3190d360751a8beddf7b7655e3861c988` | `42d69d97108d9db892c021d96307a88e5e172dfce76a209b08b2e481c58e4781` |
| `class-option-catalogues` | `f251bfdda8d19c5d03cccf481bd208575e0c8939544cc47eb119875d0475bcc3` | `d35fcc923a4d3525fab63a2f2e0230505d9350c03acdbc52c43a2362ab274fbe` |
| `checks-actions-rests` | `5a0c4b652a3299e521adcae800eb978aff2689edd5325021b7f454ad0da5381f` | `d421e77317e92a10b6a21dfde7a12f35056ec581cb761aa8cca4b5ff70046060` |
| `character-origins-feats` | `6f1c977886bc33ef3a3e079694ed9800cae7c730cb8209b7c7dfa8093ea2c211` | `39043135d9bf2a94b1cb344d4bdaa39a0a489970f37bd639ae31bc630b8404d1` |
| `classes` | `8a4242b9242c5f0f2d46d83d0cb521159ccee3cb31ce392ca9ad4bd4bfb3b273` | `110359f77c56dc2529c934e79bc1ec6b2552c5f8ee8dfd08aba4c1be7b72bd96` |

## What the run proves (`reports/c23-preview.json`)

**Native validation.** `validate_candidate` finds nothing.

**Malformed variants.** There are 29, and native validation refuses each for its named reason. The 17 earlier ones are kept, and 12 are new:
- **Placement:** the Unarmed Strike's reach or Damage attack on a class feature; Gift's Swim Speed on a general rule.
- **Shape:** reach 0; damage base −1; an effect choice of one option, or one naming a component the record does not have.
- **Repetition:** the Damage attack stated twice.
- **Dropped families:** the Damage attack, the effect choice and Gift's Swim Speed, each caught by its expected rule.
- **Missing claims:** the reach without its claims.

**Schema declaration.**
- Declared at 34, the preview is refused with 8 violations. Each of the 7 schema-35 family facts is refused under 34 and admitted under 35.
- The `heroic_inspiration` spend is refused under 34 and admitted under 35.
- Retaliation's reaction and one attack, and Gift's `speed_grant`, are admitted under both. So is every C22 fact (55).

**Feature cases** (read back from the preview):
- Retaliation's reaction and one attack equal the accepted Opportunity Attack's, fact for fact.
- The Unarmed Strike's three facts are as printed, and the effect choice names only components of its own record.
- Gift's Swim Speed equals Roving's accepted Swim Speed fact.
- The Heroic Inspiration limit holds only `heroic_inspiration_limit`, unchanged.

**Round trip and gates.**
- The preview and C22-lifted (`f19ca6f5-f575-5dc4-9121-a352ada21681`, payload `31b38817…b321`) both stage, reconstruct byte-identical and re-identify.
- Each passes its own publication gate and is refused against the other's oracle.

**Selection.**
- Recorded C22 stays the selected, certified successor byte for byte under the schema-35 build.
- The preview certifies nothing (`incompatible_certification`, expected until recording).
- `governing_sets_moved` and `fingerprints_moved` are both empty.
- `records_with_changed_components` is exactly the 5 touched records.
- The delivered readers see 19 → 30 facts on those records and the Opportunity Attack: the 11 added, and nothing else.
- No selector file changed during the run (`capability.py` `ede21e8e…`, `oracle.py` `2262fa75…`).

**Sweep.**
- Typed lines: 1 in `character-origins.md`, 2 in `classes.md`, 2 in `playing-the-game.md`, 3 in `rules-glossary.md`.
- Lines typed in part (the rest stays prose): `playing-the-game.md`:419, `rules-glossary.md`:1493, `classes.md`:9040.
- C22's left prose is kept whole, and no earlier left-prose line is typed.
- C19's deferral of :413 and :419, and C22's Gift of the Depths deferral, are superseded by name.
- The one Owner decision is named as relayed.
- The three Codex determinations are named as determinations and never as rulings.
- No missing authority remains.

**Untouched:**
- the committed oracle files;
- every pin;
- every other fact;
- the Opportunity Attack, the Heroic Inspiration limit, the glossary's Heroic Inspiration, Roving, the Unarmed Strike's Grapple and Shove, Rage Damage and the general rule used as a probe.

## Independent delta (`delta_check.py`, `reports/c23-delta.json`)

The check uses the standard library only and imports no project code or candidate. It parses all 11 facts again from `classes.md`, `character-origins.md`, `playing-the-game.md` and `rules-glossary.md` (under `#### Unarmed Strike`).

It asserts that the preview is recorded C22 plus exactly those facts, with:
- the 7 handling moves;
- Retaliation keeping its `progression_entry`;
- Retaliation's reaction and one attack equal to the Opportunity Attack's;
- Gift's Swim Speed equal to Roving's;
- the effect choice naming components of its own record;
- 13 claims on spans bound to their own components (one per fact, three for the Damage attack);
- 11 expected rules;
- obligations gaining only their families;
- the `heroic_inspiration` spend going 0 → 1;
- recorded C22's anchors for the two recovered batches equal to the recovered identities;
- every other fact untouched;
- 3,956 components before and after;
- provenance 52,482 → 52,495.

The delta report's SHA-256 is `878961851d6dc8fe246fc42e94eb97a50fa435d4f66cde37c8bedec20190edda`.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c23_preview.py` | `975d8995b4ecb7d6a56d7f6c498bce921f0e47e0ae6836cd7034733f42345abb` (equals the report's `builder_sha256`) |
| `reports/c23-preview.json` | `4b9fa56e94bc0f35e228fef5baaf8648bfeca34962e3ccf019e3902828693a0d` |
| `delta_check.py` | `ed6b75a36b5442f8a71462b340877057a17db63aba8a6375f938c7a81784dd35` |
| `reports/c23-delta.json` | `878961851d6dc8fe246fc42e94eb97a50fa435d4f66cde37c8bedec20190edda` |
| `.gitignore` | `08f97607d2a8d07f5579fe1362b14c1a98ba2c756c7f6623cd26a3c88376db79` |

All packet files are LF. The build took 2,456 s.

## Attribution correction

Commit `d84302a4` (its message, and this packet and the candidate as committed then) called three readings "Owner instruction". They are Codex SRD/engineering determinations, not Owner decisions:
- the Retaliation damage source, including Temp HP;
- Luck on either die;
- the Heroic Inspiration cost representation.

The only Owner decision in C23 is the relayed Retaliation-when-hidden decision. The candidate's validator now refuses any attribution of the three determinations to the Owner.

## Known branch consequence until recording

Under the schema-35 build, recorded C22 (schema 34) no longer publishes. The publication gate reports `schema_mismatch` for a candidate that declares schema 34 when the build implements schema 35. Store-backed suites that publish C22 therefore fail setup on this branch until C23 is recorded at schema 35.

C22 lifted to 35 passes its own gate at `f19ca6f5-f575-5dc4-9121-a352ada21681`, but that is not the certified projection.

## The tree the proof ran on

- HEAD `1dd08a8b` (the amended schema 35, committed).
- The report's `checkout` block lists peers' uncommitted runtime edits under `src/afterworlds/api/`, `models/`, `pipeline/` and `services/`, and tests under `tests/pipeline/`, `tests/services/` and `tests/ingestion/mechanical/` (two `test_relentless_*` files). None is a selector file, and none is under `src/afterworlds/ingestion/`.

## Reproduce

```
python review-15d-m1/native-c23/build_c23_preview.py --inputs PRIVATE_DIR \
    --checks CHECKS_C19_PROPOSAL --origins ORIGINS_C22_PROPOSAL \
    --classes CLASSES_C22_PROPOSAL
python review-15d-m1/native-c23/delta_check.py
```

The two recovered proposals are read from the repo-relative paths in the candidate's `recovered_authority`. Those paths are under `.claude-pr/recover23-scratch/out/`, outside this packet, and are pinned by digest.

`--dry` stops after the pins, the sweep, the recovered-authority proof, the candidate's round trip, the span search and the anchors. Every output is write-once, and a rerun must reproduce it byte for byte.
