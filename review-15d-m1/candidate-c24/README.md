# CRD Issue 15d (#231): raw candidate C24, Champion turn features, Order check bonus, Slow Fall, Dark One's Blessing, Relentless Endurance and the Ring of Feather Falling

**Status: raw candidate, for review only.**
- Schema 36 is **not** in the shared tree. It lives in a sandbox copy of `src` for the native preview (`../native-c24/schema36.patch` applied to HEAD `9f4438ed`). In the shared tree, recorded C23 stays selected.
- Nothing is accepted, recorded or published.
- The base is the **recorded C23** oracle (`srd-5-2-1-corpus-8781d4e0-a3b-c23.json`, SHA-256 `feef6b38…224c`, schema 35).

## Files

| File | SHA-256 | Role |
| --- | --- | --- |
| `c24.json` | `d9ae6ce36ae9487e82a94f1b0fc019f3b969af94a482afedbb1bf808e869310f` | Raw candidate |
| `derive_c24.py` | `b9c1858c9ffeb42ff4ff72630efc27373b87d155876da0878322e0c0095b74e9` | Deriver (stdlib) |
| `reviewed.json` | `0e510b16f5921c2b314ddb053d04ae22b430b4359ecf33622ccf7f70ba78eebe` | Readings, left prose, deferrals, superseded deferrals and recovered authority |
| `validate_c24.py` | `c18c3388572212170a34f704bdbff3309d6efe43cb701456d2be54ba3c61fcc7` | Independent validator (stdlib) |
| `validation.json` | `2041ad1e8b32b3aa0c5a65b733a0f211c711030c53e52f01c4a46ec5fa9ee843` | 26 checks pass; 46 seeded mutations refused |

## Contents: 12 facts on 9 components in 3 batches

| Component | Batch | Facts | Source |
| --- | --- | --- | --- |
| `classes.fighter.champion.remarkable_athlete/remarkable_athlete` (stays `mixed`, beside its `progression_entry`) | `classes` | `advantage {initiative}` (Feral Instinct's accepted fact, byte for byte); `advantage {ability_check, strength, athletics}` | `classes.md`:4797 |
| `classes.fighter.champion.heroic_warrior/heroic_warrior` (stays `mixed`) | `classes` | `heroic_inspiration_turn_gain {during_combat: true}` | `classes.md`:4807 |
| `classes.fighter.champion.survivor/heroic_rally` | `classes` | `turn_start_hit_point_regain {base: 5, adds_modifier: constitution, while_bloodied: true, minimum_hit_points: 1}` | `classes.md`:4819 |
| `classes.cleric.divine_order/thaumaturge` | `classes` | `ability_check_bonus {intelligence, [arcana, religion], modifier: wisdom, minimum: 1}` (two sentences, two sources) | `classes.md`:2176 |
| `classes.druid.primal_order/magician` | `classes` | `ability_check_bonus {intelligence, [arcana, nature], modifier: wisdom, minimum: 1}` (two sentences, two sources) | `classes.md`:3450 |
| `classes.monk.slow_fall/slow_fall` | `classes` | `action_economy {reaction}`; `fall_damage_reduction {reduced_by: 5 × classes.monk}` | `classes.md`:5117 |
| `classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing` (stays `mixed`) | `classes` | `kill_temporary_hit_points {modifier: charisma, plus_level: 1 × classes.warlock, minimum: 1, also_others_within_ft: 10}` (two sentences, two sources) | `classes.md`:9682 |
| `character_origins.orc/relentless_endurance` | `character-origins-feats` | `zero_hit_point_alternative {hit_points: 1}`; `uses_until_rest {uses: 1, regained_on_finishing: [long_rest]}` | `character-origins.md`:323 |
| `magic_items.ring_of_feather_falling/ring_of_feather_falling` | `magic-items` | `slowed_descent {feet_per_round: 60}` | `magic-items.md`:3568 |

Six components move from `prose_bound` to `mixed`. Three that were already `mixed` gain facts.

Clauses that stay prose:
- `classes.md`:4797's flavour ("Thanks to your athleticism,").
- `classes.md`:4799, the move after a Critical Hit. No C24 runtime reads it, because Improved Critical still refuses every Champion attack.
- `classes.md`:4807's first sentence.
- `classes.md`:2176 and :3450, the extra cantrip (spellcasting, #231 M3).
- `character-origins.md`:323, "not killed outright", which defers to the Instant Death rules.
- `magic-items.md`:3568, "When you fall while wearing this ring,". Falling is the family's trigger. Wearing the ring and attuning to it are the runtime's to check; `falls.py` already reads worn and attuned items.

Deferrals superseded by name:
- C19 and C23 `not_in_this_candidate` `classes.md`:4807 (Heroic Warrior).
- C20 `not_in_this_candidate` `character-origins.md`:323 (Relentless Endurance).

## Schema delta (schema 36, `4b003105…7c57952`)

**New families (8).** Each is a frozen dataclass whose docstring says why no accepted family fits:
- `heroic_inspiration_turn_gain`: `heroic_inspiration_gain` requires a rest in `on_finishing`, and widening it would change an accepted family. "without it" is this trigger's own condition, not the limit's.
- `turn_start_hit_point_regain`: `healing` states dice or a flat amount, with no modifier term and no trigger. `creature_regeneration` is a stat block's fixed amount, with its suppression.
- `ability_check_bonus`: `CreatureSkillBonus` is a stat block's printed flat total; `derived_quantity` is a time quantity.
- `fall_damage_reduction`: `damage_modification` is a factor on Falling's own record ("halved"), not an amount another feature subtracts.
- `slowed_descent`: a descent rate with no fall damage at all. `fall_damage_reduction` subtracts an amount.
- `zero_hit_point_alternative`: `zero_hit_point_save_option` is a save against a DC while an effect is active; `zero_hit_point_save` is a stat-block clause with a damage-plus DC.
- `uses_until_rest`: `feature_uses` takes its count from a class table column; `usage_limit_rule`'s kinds are stat-block notations; `resource_recovery`'s `resource_key` is a bare string nothing resolves.
- `kill_temporary_hit_points`: Temporary Hit Points are not healing (`healing`). The family does not say who counts as an enemy, or whether Temporary Hit Points already held are kept or replaced. The name abbreviates the trigger, reducing an enemy to 0 Hit Points; it does not require death.

**Not added:** no vocabulary, no vocabulary member, no value object, no field on an accepted family. `ClassLevelMultiple`, `RollSpec`, `AbilityScore`, `Skill`, `RestKind` and `ActionCost` are reused.

**Placement and relational rules** (`validation.py`):
- The five class-feature families each sit only on a class feature, at most once per component.
- `zero_hit_point_alternative` and `uses_until_rest` sit on a species, class feature or feat.
- `slowed_descent` sits only on a magic item, at most once per component.
- `fall_damage_reduction.reduced_by` and `kill_temporary_hit_points.plus_level` must count a class record of this release. This is the same check as `zero_hit_point_save_option.hit_points_on_success`.
- Invariants:
  - every count, base, minimum, distance and rate is at least 1;
  - a check bonus names each skill of its ability once, in skill order;
  - rests are named once, in rest order.

## Authority

- **Every typed value is parsed from its printed line.**
  - `validate_c24.py` re-reads each line by its own route: whole-file searches, each checked under its own heading.
  - `native-c24/delta_check.py` parses the facts a third time, from sections, and gets the same 12 facts.
- **Batches** come from recorded C23's own acceptance records of each component's bound spans. The batches are `classes`, `character-origins-feats` and `magic-items`.
  - The Ring also binds four `equipment` spans, which C24 does not touch.
  - Its typed sentence is the one `magic-items` span as long as that line. The validator finds this span independently, and the native builder claims the same span, `1f99be4b…`.
- **Accepted proposals:**
  - `classes` and `character-origins-feats`: the C23 packet's rendered proposals.
  - `magic-items`: last changed by C16. Its accepted render, `magic-items-C16-PROPOSAL.json` (SHA `3ceccf5c…a4a0`, identity `9ac01e7d…9dde`, schema 28), sits in the C16 packet's write-once `preview/` in another checkout. It is listed under `recovered_authority`.
  - Each identity equals recorded C23's schema anchor. The C16 SHA and identity also match `native-c16/reports/c16-preview.json` and `recording-c16/codex-approval.json`.
- **Rulings:** only the standing 15d default (follow the SRD; prefer the player-favorable reading where there is no real tradeoff). There are no Owner decisions and no Codex determinations in this candidate.

## Readings to check (`reviewed.json`)

1. Remarkable Athlete's Initiative Advantage reuses Feral Instinct's accepted fact. Athletics is a second `advantage` on the same roll vocabulary.
2. "whenever you start your turn without it" is the family's own meaning. Giving the Heroic Inspiration away is the accepted limit's business.
3. "at least 1 Hit Point" is `minimum_hit_points: 1`; "Bloodied" follows the glossary.
4. "(minimum of +1)" and "(minimum bonus of +1)" both give `minimum: 1`.
5. Slow Fall states only the amount. When it applies relative to Resistance is the general damage-order rule, read at runtime.
6. Dark One's Blessing does not type "an enemy", or whether Temporary Hit Points already held are kept or replaced. The scene decides who is an enemy; the general Temporary Hit Points rule covers the second.
7. "Once … until you finish a Long Rest" is `uses_until_rest {1, [long_rest]}`.
8. The Ring is one `slowed_descent` fact, which covers both the descent rate and no fall damage. Wearing and attunement stay the runtime's.
9. `kill_temporary_hit_points` names its trigger: reducing an enemy to 0 Hit Points.

## Not in this candidate

- Stroke of Luck (`classes.md`:7050, :7052) and Thief's Reflexes (:7094): their exact refusals stay.
- Goliath Giant Ancestry, Stone's Endurance and Storm's Thunder (`character-origins.md`:261, :271, :273): their exact refusals stay. The runtime can narrow the attack-side refusal without new authority.
- Sneak Attack (`classes.md`:6966, :6968): execution is M2. The runtime narrows its refusal to Finesse or Ranged weapon attacks.

## Reproduce

```
python review-15d-m1/candidate-c24/derive_c24.py     # writes c24.json
python review-15d-m1/candidate-c24/validate_c24.py   # writes validation.json
```

The validator reads the C16 magic-items render from its absolute path in the other checkout (`PROPOSALS` in `validate_c24.py`). If that file is moved, the check `accepted_proposals_of_all_three_batches_are_on_disk_and_anchored` fails by name.
