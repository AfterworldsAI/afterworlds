# CRD Issue 15d (#231): raw candidate C23, Retaliation and rerolls

**Status: raw candidate, for review only.**
- Schema 35 is minted on the branch (`9d95955e…3f6a04`). The native SIMULATED preview is in `../native-c23/`.
- Nothing is accepted, recorded or published.
- The base is the **recorded C22** oracle (`srd-5-2-1-corpus-8781d4e0-a3b-c22.json`, sha256 `294a6e72…9f26`, schema 34).

## Files

| File | SHA-256 | Role |
| --- | --- | --- |
| `c23.json` | `db0db97641aee1937f53bb05fc896aa06c75b1fa40ad41b24290e6a12d99ea29` | Raw candidate |
| `derive_c23.py` | `c894a55e851a26add02223f4a9df6bff0d2a01847b26d1ba9fb389817cfff420` | Deriver (stdlib) |
| `reviewed.json` | `914a7647b4d6602fd88530ed319d06ee3fa275d6676b34626122a5a5748bcce3` | Readings, rulings, deferrals, missing authority |
| `validate_c23.py` | `f5f282a870a9f978b36355346c1a4db647392daeff377515def27402044ada77` | Independent validator (stdlib) |
| `validation.json` | `2b157cc4c49a25d7604050506934e99e10cdd825f7d91f4ed7f5855dca58a5c6` | 29 checks pass; 29 seeded mutations refused |

## Contents: 7 facts on 4 components in 3 batches

| Component | Batch | Facts | Source |
| --- | --- | --- | --- |
| `classes.barbarian.path_of_the_berserker.retaliation/retaliation` (stays `mixed`, beside its `progression_entry`) | `classes` | `action_economy {reaction}`; `action_allowance {attack_roll, 1, owning_effect}`; `damage_triggered_attack {from_creature_within_ft: 5, range_class: melee, made_with: [weapon, unarmed_strike]}` | `classes.md`:365 |
| `character_origins.halfling/luck` | `character-origins-feats` | `die_reroll {context: d20_test, on_face: 1, must_use_new_roll: true}` | `character-origins.md`:291 |
| `play.d20_tests/heroic_inspiration` | `checks-actions-rests` | `die_reroll {context: null, on_face: null, must_use_new_roll: true}`; `resource_expenditure {heroic_inspiration, expended: true}` | `playing-the-game.md`:419 |
| `play.d20_tests/rerolls` | `checks-actions-rests` | `advantage_die_alteration_limit {at_most_dice: 1, roller_chooses: true}` | `playing-the-game.md`:413 |

Three of the four components move from `prose_bound` to `mixed`. Two lines stay prose:
- `playing-the-game.md`:419's first sentence, the GM award;
- the :415 example.

C19 had deferred :413 and :419. C23 supersedes that deferral by name.

## Schema delta (schema 35, minted)

**New families (3):**
- `damage_triggered_attack`
- `die_reroll`
- `advantage_die_alteration_limit`

**New vocabulary member (1):** `ExpendableResource.heroic_inspiration`. Schema 6's introduction row for that vocabulary is frozen to its two original members, following the `CoverDegree` precedent.

**Not added:** no new vocabulary, no value object, no field on an accepted family, no component key.

**Reused, as accepted:**
- `action_economy` and `action_allowance`, exactly the Opportunity Attack's facts for the same words;
- `resource_expenditure`;
- `RangeClass`, `AttackMadeWith` (Rage Damage's), `RollContext.D20_TEST`.

**Placement and relational rules** (`validation.py`):
- `damage_triggered_attack` sits on a species, class feature or feat, beside a Reaction `action_economy` and one `attack_roll` allowance.
- `advantage_die_alteration_limit` sits only on a general rule, at most once.
- Spending Heroic Inspiration sits beside a `die_reroll`.

The runtime reads `action_economy` and `action_allowance` by record key (`economy.py`, `rage.py`), never by scanning the family. The native preview moves no governing set and no fingerprint (`../native-c23/reports/c23-preview.json`, `selection`).

## Authority

- **Every typed value is parsed from its printed line.** `validate_c23.py` re-reads the lines by its own route.
- **Owner Decision A** (14 Dec 2026, Retaliation when hidden) is quoted as relayed in `rulings`. It is runtime behaviour, and no fact states sight, awareness or concealment. Retaliation prints no sight requirement, unlike the Opportunity Attack.
- **The Owner's 14 Dec instruction** settles three readings, each quoted word for word in `rulings`. All three are runtime behaviour; no fact changes.
  - Damage from an attributable creature, including effects and damage against Temp HP, triggers Retaliation.
  - Luck can reroll a 1 on either die before the kept result is determined.
  - The Heroic Inspiration cost stands as proposed.
- **Missing authority: the Unarmed Strike** (`missing_authority`). Its definition, effect choice and Damage option (`rules-glossary.md`:1493, :1495, :1497) were asked for where possible.
  - Every span of the record is accepted in `actions-pilot`, anchored at `51d72a0e…f014`.
  - That proposal is not on disk (the native builder proves this), so nothing of it is typed. It stays `prose_bound`.

## Native preview prerequisites (verified)

The three accepted proposals to excise are on disk, and each identity matches the recorded C22 anchor:

| Batch | Proposal | Identity | Rendered SHA-256 |
| --- | --- | --- | --- |
| `checks-actions-rests` | `native-c19/preview/checks-actions-rests-C19-PROPOSAL.json` | `85077446…49e5` | `0d505a28…35f6` |
| `character-origins-feats` | `native-c22/preview/character-origins-feats-C22-PROPOSAL.json` | `0fc722d1…43f2` | `2bd43df5…95ec` |
| `classes` | `native-c22/preview/classes-C22-PROPOSAL.json` | `561a7651…7996` | `961940a1…252b` |

## Reproduce

```
python review-15d-m1/candidate-c23/derive_c23.py
python review-15d-m1/candidate-c23/validate_c23.py
```
