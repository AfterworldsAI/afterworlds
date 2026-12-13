# C21: Danger Sense and monster Regeneration (CRD Issue 15d, #231)

**Status: raw candidate, derived from recorded C20. Nothing is accepted, recorded, installed or switched on. No native preview has been built yet (see "Not yet done").**

- `c21.json` SHA-256 `1fd00c0b04c4f25e4b7cdf61542f053d11733a6073a86c40e96982a9b7c8c404`.
- Derived from recorded C20 `a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389` (identity `67a18826…e860`, projection `70905440-dfe9-593e-a927-e3cef67b3df0`, schema 32).
- `validate_c21.py` passes all 42 numbered checks and refuses all 33 seeded mutations. Output `validation.json` SHA-256 `806e9bfa7d3541a676cbb278133139063d8c25234f4596a822d27f77e8ab6ab7`.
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
- `creature_regeneration` is a new family, so this candidate targets **schema 33**. No schema-32 family states an entry-keyed, turn-start regain with damage-type suppression and a death override.
- It reuses only accepted vocabularies.
- Danger Sense alone needs no schema change.

## Already typed in C20, not edited

- **Creature Recharge and X/Day.**
  - Reset rules: `usage_limit_rule` on `monsters.parts_of_a_stat_block/limited_usage` (`monsters.md`:429, :431, :433).
  - Entries: 86 Recharge and 59 X/Day `creature_entry_usage` facts.
  - Every printed heading reconciles to one of them with its values, except Cloaker Phantasms (:3897) and Night Hag Nightmare Haunting (:12241). Both cast spells and are left open.
- **Undead Fortitude:** `zero_hit_point_save` on both zombies.

## For the reviewer

The full set is in `c21.json` under `readings_to_check` and `not_in_this_candidate`.

- **Open, material, for Codex** (`troll_at_zero_hit_points_before_its_turn`): what is a Troll or Troll Limb at 0 Hit Points before its next turn?
  - Options: (a) no condition; (b) treated as Unconscious; (c) its actions refused without a condition.
  - The runtime engineer proposes (c). No state is typed.
- **Danger Sense's "unless":** typed as applicability, not termination, unlike Dodge (`rules-glossary.md`:756). `glossary.magic/long_casting` is the precedent for a mixed component with `applies_when`.
- **Left open:**
  - Troll Loathsome Limbs (only its usage is typed);
  - Vampire Misty Escape;
  - creature Spellcasting N/Day lists;
  - Cloaker Phantasms and Night Hag Nightmare Haunting usage, which could ride the schema-33 mint if Codex wants them.

## Not yet done

1. **The schema-33 mint and the combined native preview and delta.**
   - Minting in the shared tree makes recorded C20 fail the publication gate, so peers' published-route suites would fail until recording.
   - The planned isolation (a separate worktree that lands the mint only with recording) could not be created from this session.
2. **Committing these files.** Git staging was refused in this session.

## Reproduce

```
python review-15d-m1/candidate-c21/derive_c21.py     # 5 facts, 1 applicability, 4 handling moves, recorded base
python review-15d-m1/candidate-c21/validate_c21.py   # all 42 numbered checks passed; 33 seeded mutations refused
```
