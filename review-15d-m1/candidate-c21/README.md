# C21: Danger Sense and monster Regeneration (CRD Issue 15d, #231)

**Status: raw candidate, revision 2 (Codex rulings of 13 Dec 2026 applied), derived from recorded C20. Codex confirmed the combined scope. Nothing is accepted, recorded, installed or switched on. The native SIMULATED preview is in `../native-c21/`.**

- `c21.json` SHA-256 `16c8add100c884e88fda0a8d2f31449fdacf7227c6f47b511704b4a7a9b689b8`. Revision 1 (`1fd00c0b…`, committed in `f1311b61`) is superseded; no fact, applicability or handling changed, only the rulings in `readings_to_check` and `not_in_this_candidate`.
- Derived from recorded C20 `a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389` (identity `67a18826…e860`, projection `70905440-dfe9-593e-a927-e3cef67b3df0`, schema 32).
- `validate_c21.py` passes all 43 numbered checks and refuses all 33 seeded mutations. It writes `validation.json` with LF line endings, so the file's SHA-256 equals the committed blob's: `34c3db7e36969043f184b501c15b6b39b8103237a12fda1937b6662600c0ac68`.
- The validator shares no code with `derive_c21.py`. It reads fixed line numbers and compares against hand-written payloads. It also re-derives the creature-usage reconciliation from the printed stat blocks.

## What it types

| Component | Fact | Source |
| --- | --- | --- |
| `classes.barbarian.danger_sense/danger_sense` | `advantage {roll: {ability: dexterity, actor: subject, context: saving_throw}, state: advantage}`. This is the accepted family, byte-identical to the fact on `glossary.dodge/dodge_benefits`. | `classes.md`:270 |
| same, component `applies_when` | `Applicability {kind: condition_state, condition: incapacitated, negated: true}` | `classes.md`:270, "unless you have the Incapacitated condition" |
| `monsters.troll.troll/traits` | `creature_regeneration {hit_points 15, minimum_hit_points null, suppressed_by [acid, fire], suppressed_turn next, death_only_if_starts_turn_at_zero_without_regenerating true}` | `monsters-A-Z.md`:17248 |
| `monsters.troll.troll_limb/traits` | the same, with `hit_points 5` | :17329 |
| `monsters.oni.oni/traits` | `creature_regeneration {hit_points 10, minimum_hit_points 1, suppressed_by [], suppressed_turn null, death_only… false}` | :12637 |
| `monsters.shield_guardian.shield_guardian/traits` | the same as the Oni | :15131 |

Every Regeneration fact also carries `entry "Regeneration"`, `section trait`, `subject self`, `at start_of_turn` and `turn_of source`.

**Batches.**
- `classes`: Danger Sense.
- `monsters`: the four Regeneration facts. This batch's accepted proposal is the C16 `monsters-C16-PROPOSAL.json`: identity `fef7951e…1b85`, rendered `a2636219…7cb`, schema 28. It is on disk only at `D:/AI/Claude/15d-creature-xp-preview/afterworlds/review-15d-m1/native-c16/preview/`.

**Handling.**
- Four components move from `prose_bound` to `mixed`: Danger Sense, Troll Limb, Oni and Shield Guardian.
- The Troll's `traits` is already `mixed`, holding Loathsome Limbs' 4/Day usage and `created_creature_turn`. It keeps those and gains the fact (`facts_added_to_mixed`).

**Schema.**
- `creature_regeneration` is a new family, so this candidate targets **schema 33** (hash `e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024`, lift `5d-lift-schema-32-to-33`, committed in `4ce92198`). No schema-32 family states an entry-keyed, turn-start regain with damage-type suppression and a death override.
- It reuses only accepted vocabularies.
- Its invariants refuse suppressing damage out of order, suppression without its turn (or the reverse), and a death override on a regeneration gated above 0 Hit Points. Placement allows it only on a creature, at most once per component.
- Danger Sense alone needs no schema change.

## Already typed in C20, not edited

- **Creature Recharge and X/Day.**
  - Reset rules: `usage_limit_rule` on `monsters.parts_of_a_stat_block/limited_usage` (`monsters.md`:429, :431, :433).
  - Entries: 86 Recharge and 59 X/Day `creature_entry_usage` facts.
  - Every printed heading reconciles to one of them with its values, except Cloaker Phantasms (:3897) and Night Hag Nightmare Haunting (:12241). Both cast spells and are left open.
- **Undead Fortitude:** `zero_hit_point_save` on both zombies.

## For the reviewer

The full set is in `c21.json` under `readings_to_check` and `not_in_this_candidate`.

- **Troll at 0 Hit Points, resolved by Codex** (`troll_at_zero_hit_points_before_its_turn`). A Troll or Troll Limb at 0 Hit Points does not die instantly. By `playing-the-game.md`:1209 and :1227 it has the Unconscious condition until it regains any Hit Points. This rule is already recorded on `play.damage_and_healing/falling_unconscious`, so no condition is typed on the Regeneration facts. The validator holds the printed lines and both recorded rules.
- **The death override** (`regeneration_death_override`). The Troll's last sentence sets aside instant death and death from Death Saving Throw failures. At the start of its turn the Troll either dies (suppressed) or regains its Hit Points. No living creature is left at 0 Hit Points to make a Death Saving Throw. The Oni and Shield Guardian print no override, so Monster Death applies to them.
- **Danger Sense's "unless":** typed as applicability, not termination (Dodge, `rules-glossary.md`:756, is a termination). `glossary.magic/long_casting` is the precedent for a mixed component with `applies_when`. Approved by Codex.
- **Left open:**
  - Troll Loathsome Limbs (only its usage is typed);
  - Vampire Misty Escape;
  - creature Spellcasting N/Day lists;
  - Cloaker Phantasms and Night Hag Nightmare Haunting usage. Codex: "Keep spellcasting cases open."

## Reproduce

```
python review-15d-m1/candidate-c21/derive_c21.py     # 5 facts, 1 applicability, 4 handling moves, recorded base
python review-15d-m1/candidate-c21/validate_c21.py   # all 43 numbered checks passed; 33 seeded mutations refused
```
