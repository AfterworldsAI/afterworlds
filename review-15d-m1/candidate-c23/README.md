# CRD Issue 15d (#231): raw candidate C23, Retaliation, rerolls, the Unarmed Strike and Gift of the Depths

**Status: raw candidate, amended before recording, for review only.**
- Schema 35 is minted on the branch and was amended in place before any recording (`be0a9e57…a5787`; the superseded `9d95955e…3f6a04` was never recorded). The native SIMULATED preview is in `../native-c23/`.
- Nothing is accepted, recorded or published.
- The base is the **recorded C22** oracle (`srd-5-2-1-corpus-8781d4e0-a3b-c22.json`, sha256 `294a6e72…9f26`, schema 34).

## Files

| File | SHA-256 | Role |
| --- | --- | --- |
| `c23.json` | `885336f1190d057c8ff5dc5a5b00ff3d3e3ea59f29481794e5570a9aa71e0fd3` | Raw candidate |
| `derive_c23.py` | `590951dfa51805707b1c989532e687b4cfab3bffd95dcf11e95c5f69db938878` | Deriver (stdlib) |
| `reviewed.json` | `3549164409c649014312c8f58f6370ae23c006db52e9d0e5b0a4a41aaf013104` | Readings, the Owner decision, Codex determinations, deferrals, recovered authority |
| `validate_c23.py` | `809a29612abbd911257a4470b7357d05a6966afb946ec77f069f09fa538a9c6d` | Independent validator (stdlib) |
| `validation.json` | `562001554bcb6f6158ea23734591134ab131713f0d4e92af15ca785a0ad3d7e0` | 30 checks pass; 41 seeded mutations refused |

## Contents: 11 facts on 8 components in 5 batches

| Component | Batch | Facts | Source |
| --- | --- | --- | --- |
| `classes.barbarian.path_of_the_berserker.retaliation/retaliation` (stays `mixed`, beside its `progression_entry`) | `classes` | `action_economy {reaction}`; `action_allowance {attack_roll, 1, owning_effect}`; `damage_triggered_attack {from_creature_within_ft: 5, range_class: melee, made_with: [weapon, unarmed_strike]}` | `classes.md`:365 |
| `character_origins.halfling/luck` | `character-origins-feats` | `die_reroll {context: d20_test, on_face: 1, must_use_new_roll: true}` | `character-origins.md`:291 |
| `play.d20_tests/heroic_inspiration` | `checks-actions-rests` | `die_reroll {context: null, on_face: null, must_use_new_roll: true}`; `resource_expenditure {heroic_inspiration, expended: true}` | `playing-the-game.md`:419 |
| `play.d20_tests/rerolls` | `checks-actions-rests` | `advantage_die_alteration_limit {at_most_dice: 1, roller_chooses: true}` | `playing-the-game.md`:413 |
| `glossary.unarmed_strike/definition` | `actions-pilot` | `attack_reach {range_class: melee, reach_feet: 5}` | `rules-glossary.md`:1493 |
| `glossary.unarmed_strike/effect_choice` | `actions-pilot` | `effect_option_choice {options: [damage_option, grapple_option, shove_option]}` | `rules-glossary.md`:1495 |
| `glossary.unarmed_strike/damage_option` | `actions-pilot` | `formula_attack {attack_ability: strength, adds_proficiency_bonus: true, damage_type: bludgeoning, damage_base: 1, damage_ability: strength}` (three sentences, three sources) | `rules-glossary.md`:1497 |
| `classes.warlock.eldritch_invocation_options.gift_of_the_depths/gift_of_the_depths` | `class-option-catalogues` | `speed_grant {mode: swim, feet: null, equal_to_speed: true, chosen: null}` (Roving's accepted Swim Speed, fact for fact) | `classes.md`:9040 |

Seven of the eight components move from `prose_bound` to `mixed`. Lines that stay prose:
- `playing-the-game.md`:419's first sentence (the GM award) and the :415 example;
- `rules-glossary.md`:1493's first sentence (punch, kick, headbutt);
- `classes.md`:9038 (the prerequisite), :9040's water breathing, and :9042 (*Water Breathing* once per Long Rest).

Grapple and Shove (`rules-glossary.md`:1499, :1501) are not typed here (`not_in_this_candidate`).

Deferrals superseded by name: C19's :413 and :419, and C22's Gift of the Depths (`classes.md`:9040), whose batch proposal was unavailable then.

## Schema delta (schema 35, amended before recording)

**New families (6):**
- `damage_triggered_attack`, `die_reroll`, `advantage_die_alteration_limit`;
- `attack_reach`, `effect_option_choice`, `formula_attack`: the Unarmed Strike's. No accepted shape fits. The accepted `damage_roll_rule` (`fixed_amount_adds_modifier: false`) would lose "+ Strength", and `weapon_range_class` would make the Unarmed Strike a weapon.

**New vocabulary member (1):** `ExpendableResource.heroic_inspiration`.

**Not added:** no new vocabulary, no value object, no field on an accepted family, no component key.

**Reused, as accepted:** `action_economy` and `action_allowance` (the Opportunity Attack's facts for the same words); `resource_expenditure`; `speed_grant` (C22's, as Roving and Climber); `RangeClass`, `AttackMadeWith`, `RollContext`, `AbilityScore`, `DamageType`, `MovementMode`.

**Placement and relational rules** (`validation.py`):
- `damage_triggered_attack` sits on a species, class feature or feat, beside a Reaction `action_economy` and one `attack_roll` allowance.
- `advantage_die_alteration_limit` sits only on a general rule, at most once.
- Spending Heroic Inspiration sits beside a `die_reroll`.
- `attack_reach`, `effect_option_choice` and `formula_attack` sit only on a glossary rule, each at most once per component. An `effect_option_choice` names at least two distinct options, each another component of the same record.

## Authority

- **Every typed value is parsed from its printed line.** `validate_c23.py` re-reads the lines by its own route.
- **Owner decision** (14 Dec 2026, `rulings.retaliation_when_hidden`, paraphrased as relayed, not the Owner's own words): offer Retaliation, with the DM judging extraordinary continuing concealment, and preserve ambush and plot secrets. This is runtime behaviour, and no fact states sight, awareness or concealment.
- **Codex SRD/engineering determinations, NOT Owner decisions** (`determinations`):
  - damage from an attributable creature, including its effects and damage against Temp HP, triggers Retaliation;
  - Luck can reroll a 1 on either die before the kept result is determined;
  - the Heroic Inspiration cost is represented as proposed.

  All three are runtime behaviour or representation choices, and no fact changes.
- **Correction:** commit `d84302a4` (its message and this packet as committed then) labelled those three determinations "Owner instruction". That was wrong. This amendment corrects the packet, and the validator now refuses any attribution of them to the Owner.
- **Recovered authority** (`recovered_authority`): the accepted proposals of `actions-pilot`, `class-option-catalogues` and `rules-glossary-completion` were recovered into `.claude-pr/recover23-scratch/out/`. Each loads from JSON with `expected_identity` set to recorded C22's schema anchor, so no pickle is read.

  | Batch | Anchored identity | Schema | Rendered SHA-256 | Typed here |
  | --- | --- | --- | --- | --- |
  | `actions-pilot` | `51d72a0e…f014` | 15 | `be243936…1ff6` | yes |
  | `class-option-catalogues` | `6d11f46a…36c2` | 16 | `b4f6f226…884d` | yes |
  | `rules-glossary-completion` | `38dc2df7…f34f` | 16 | `d184f15c…b2ec` | no: the glossary Heroic Inspiration twin is not needed, because the runtime reads `play.d20_tests` and a twin would grant the reroll twice |

## Native preview inputs (verified)

The five accepted proposals to excise are on disk, and each identity matches the recorded C22 anchor:

| Batch | Proposal | Identity | Rendered SHA-256 |
| --- | --- | --- | --- |
| `actions-pilot` | `.claude-pr/recover23-scratch/out/actions-pilot-RECOVERED-8781d4e0-a3b-PROPOSAL.json` | `51d72a0e…f014` | `be243936…1ff6` |
| `class-option-catalogues` | `.claude-pr/recover23-scratch/out/class-option-catalogues-RECOVERED-8781d4e0-a3b-PROPOSAL.json` | `6d11f46a…36c2` | `b4f6f226…884d` |
| `checks-actions-rests` | `native-c19/preview/checks-actions-rests-C19-PROPOSAL.json` | `85077446…49e5` | `0d505a28…35f6` |
| `character-origins-feats` | `native-c22/preview/character-origins-feats-C22-PROPOSAL.json` | `0fc722d1…43f2` | `2bd43df5…95ec` |
| `classes` | `native-c22/preview/classes-C22-PROPOSAL.json` | `561a7651…7996` | `961940a1…252b` |

## Reproduce

```
python review-15d-m1/candidate-c23/derive_c23.py
python review-15d-m1/candidate-c23/validate_c23.py
```
