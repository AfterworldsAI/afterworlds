# M2 proposal: C28 successor and schema 40 shape (CRD Issue 15d, #231)

**Status: shape proposal for Codex review before any candidate data, schema patch or recording.** Nothing here is drafted in `representation.py`, minted or recorded. No recording happens until the Owner's review. The process after approval is the C27 one ([`../../review-15d-m1/native-c27/README.md`](../../review-15d-m1/native-c27/README.md)): candidate JSON with derive and validate → schema patch in a sandbox → native preview by the user against the private store → `delta_check` → Codex approval → recording → schema landing with the recording → certificate rebind → inventory rebind.

* **Base:** C27 (`5d-representation-schema-39`, oracle `919da727…`), projection `25e1654b…`, adapter `15b-d20-33`, manifest `15b-manifest-24`.
* **Scope source:** [`../preparation/authority/data/proposed-facts.json`](../preparation/authority/data/proposed-facts.json) P1-01…P2-08 and [`readiness.json`](../preparation/authority/data/readiness.json). Ids below are those.
* **One successor.** Everything here goes into one C28 unless review finds a concrete semantic dependency that forces a split. P0-01 and P0-02 need no C28 (implemented on this branch; see [`README.md`](README.md)).
* **Rule for every new fact:** it names its play need (the consumer below) and its source line. Existing families are reused where their meaning already holds; a widening is preferred to a new family; a new family is proposed only where no existing family can say the clause without changing its meaning.

## 1. Reuse with no schema change (data only)

| Id | Component(s) | Fact | Consumer |
| --- | --- | --- | --- |
| P1-05 | `classes.fighter.second_wind/second_wind` | `FeatureUsesFact` (Second Wind column, Short Rest regains one, Long Rest all — the Rage pattern) and `ActionEconomyFact(bonus_action)` | new `second_wind` operation |
| P1-06 | `classes.fighter.action_surge/action_surge` | `FeatureUsesFact` (Action Surge column; Short or Long Rest) | `economy` turn action instances |
| P2-01 | `classes.monk.monks_focus/*` | `FeatureUsesFact` on Focus Points; `ActionEconomyFact(bonus_action)` per option | Flurry, Patient Defense, Step of the Wind |
| P2-07 | `classes.monk.uncanny_metabolism` | `FeatureUsesFact` (once per Long Rest) plus the existing restoration-on-Initiative shape Persistent Rage uses | Initiative operation |
| P2-08 | `equipment.adventuring_gear.potion_of_healing`, `…healers_kit` | `HealingFact(dice=2d4, flat_amount=2)`, `ActionEconomyFact(bonus_action)`; the kit's ten uses as an item-use count | item use (D4 item-use CAS); the kit's stabilize already executes through first aid |

## 2. Widenings of existing families (schema 40, backward compatible)

Each new field defaults so every C27 fact keeps its key (the post-schema-3 convention `ConditionLevelFact.cause_scoped` uses).

| Id | Family | Widening | Why the existing shape cannot say it |
| --- | --- | --- | --- |
| P1-01 | `ActionAllowanceFact` | `AllowanceScope.ATTACK_ACTION_ON_OWN_TURN`; `replaces: str \| None` (the allowance it stands instead of: `glossary.attack/attack_roll`) | "You can attack twice instead of once whenever you take the Attack action on your turn": the scope is the Attack action on your own turn (so a Readied attack stays 1), and "instead of" must not stack with the base count. Holds 3 and 4 later (Fighter 11, 20). Five components, one per class. |
| P1-05 | `HealingFact` | `plus_class_level: str \| None` (class record) | Second Wind: "1d10 plus your Fighter level". `flat_amount` is a constant. |
| P1-06 | `ActionAllowanceFact` | `excluding: tuple[str, ...]` (action records the extra action may not be: `glossary.magic`) | Action Surge: "one additional action except the Magic action". |
| P1-03 | `ProgressionEntryFact` → sibling `DieProgressionEntryFact(level, entitlement_key, die)` | a level-indexed **die** column (`martial_arts`: d6 ×4, then d8) | `ProgressionEntryFact.quantity` is a count; a die size is a second dimension, which its docstring forbids smuggling. |
| P1-02 | `ProgressionEntryFact` | data: `sneak_attack` column, quantity = number of d6 (1,1,2,2,3 … 10) on `classes.rogue/progression` | none — the column is a count, like Rage Damage. Listed here because it lands with P1-02's new family. |
| P2-05 | critical-hit rule | `CriticalRangeFact(minimum_natural: int)` on `classes.fighter.champion.improved_critical` — or a `minimum_natural` field on the existing critical-hit rule fact if review prefers | "Your attack rolls can score a Critical Hit on a roll of 19 or 20." |

## 3. New families (schema 40)

Sketches name fields and validator invariants, not final code.

* **P1-02 `ConditionalExtraDamageFact`** (Sneak Attack). `dice_from` (component + column key), `die` (d6), `frequency` (`once_per_turn`), `weapon_requirement` (`any_of`: property Finesse, range class Ranged), `damage_type` (`weapon`), `eligibility`: `any_of` [`advantage_on_the_roll`, `all_of` [`ally_within_ft(5, of=target, not_incapacitated)`, `no_disadvantage`]], `optional` (True). Invariant: `critical_damage` doubling applies to these dice through the existing `CriticalDamageFact` (no second rule). Consumer: `attacks` (apply/decline after a hit, before damage; R-SA-1 hidden preference; R-SA-2 ally from #211 geometry or clarification/refusal before any die).
* **P1-03 `WeaponSetFact`** (Monk weapons: Simple Melee, and Martial Melee with Light) and **`AbilitySubstitutionFact`** (`from`: Strength, `to`: Dexterity, `rolls`: attack, damage, Grapple/Shove DC; `optional`; `while`: unarmed or only set weapons, no armor, no Shield). Martial Arts' bonus Unarmed Strike is a Bonus Action grant gated only by the Martial Arts conditions (unarmed or only Monk weapons, no armor, no Shield). **Corrected in review:** it has no Attack action prerequisite (SRD 5.2.1 Martial Arts, "You can make an Unarmed Strike as a Bonus Action"); the earlier "after the Attack action" was the 2014 rule. Consumer: `attacks` (lifts the holder-wide Martial Arts guard).
* **P1-04 `UnarmedStrikeOptionFact`** (Grapple, Shove). `option` (grapple | shove), `save` (`any_of` Strength, Dexterity; the target chooses), `dc` (8 + Strength modifier + Proficiency Bonus; Dexterity under P1-03's substitution), `target_max_size_steps` (1: "no more than one size larger than you", `rules-glossary.md`:1499, :1501), `requires_free_hand` (grapple), `on_failure` (Grappled with the escape DC | push 5 ft or Prone, the shover chooses). Escape: a check against the DC (Athletics or Acrobatics), costing an action. The size limit is a counterpart relation: typing it needs the validator widening `known_unknowns.md` tracks as "Counterpart establishment outside transport" — implementation of an existing rule, not a policy question. Consumer: lifts `attacks.py:359-366`; the push is #211 forced movement; the drag is the grapple link (D4).
* **P1-05 `FailedCheckBonusFact`** (Tactical Mind). `die` (d10), `cost` (one use of the Second Wind counter), `refund_if_still_failed` (True). Consumer: checks (R-TM-1: only an actual failed check; a contest loss is not offered; R-TM-2 hidden preference; R-TM-3 GameMaster for a companion). Not a contest input (R-TM-1).
* **P1-07 `RestBenefitFact`** on `glossary.long_rest/benefits` and `glossary.short_rest/benefits`: `kind` ∈ {`regain_all_hit_point_dice`, `restore_hit_point_maximum`, `restore_ability_scores`, `end_temporary_hit_points`}; and **`HitPointDiceSpendFact`** on `glossary.hit_point_dice`: `one_at_a_time` (True), `adds` (Constitution modifier), `minimum` (1). Consumer: `rest.py` (lifts the four Long Rest refusals beside P0-01, and the Short Rest spend through fixed one-die spend/stop decisions, R-HPD). Fingerprints `rest` and `stabilize` move.
* **P2-02 `ProximityRequirementFact`** (`within_ft`, `of`: target | enemy-of-target | ally) for Help's "within 5 feet" clauses; Hide and Dodge are otherwise typed. Help's possibility stays the GameMaster's final say (EX-11), with a reachable decision. Consumer: new Help, Dodge and Hide operations; sight from #211.
* **P2-03 `ElectiveAttackRiderFact`** (Reckless Attack, Frenzy, Stunning Strike, Cunning Strike, Open Hand Technique): `when` (first attack on your turn | on hit), `cost` (none | Focus Point | Sneak Attack dice), `effect` (reused facts: `AdvantageFact`, damage dice, save + `ConditionEffectFact`, forced movement), `duration`. One family with reused effect payloads, not one family per feature.
* **Steady Aim (corrected in review): pre-attack, not a rider.** A Bonus Action taken before the attack, only if the Rogue hasn't moved this turn; it gives Advantage on the next attack roll this turn and sets Speed to 0 until the end of the turn. The candidate types it as `UnmovedThisTurnRequirementFact` plus the existing Advantage and Speed facts, read by a turn-scoped benefit (D4), never as an on-attack choice.
* **P2-04 `DamageReductionReactionFact`** (Uncanny Dodge: halve one attack's damage; Deflect Attacks: when an attack's damage includes Bludgeoning, Piercing or Slashing, reduce the attack's **total** damage by 1d10 + Dexterity + Monk level, redirect for 1 Focus Point when reduced to 0). **Corrected in review:** the damage types only qualify the attack; the reduction then applies to the whole total, not to the B/P/S part alone (the candidate's `damage_includes_any_of` + `reduces_total_damage`). C27's Parry family is creature-only and keeps its meaning. Consumer: lifts the holder-wide defense guards for Rogue 5 and Monk 3.
* **P2-05 `JumpAbilityFact`** (`ability`: Dexterity, `instead_of`: Strength, `optional`) on `classes.rogue.thief.second_story_work/jumper`. See §5: its consumer is in `movement.py`.
* **P2-05** Hunter's Prey options (Colossus Slayer, Horde Breaker) and Sacred Weapon: reuse `ConditionalExtraDamageFact` / `ElectiveAttackRiderFact` payloads where they fit; Divine Sense (corrected in review) has fixed effects, not a GameMaster-attested reveal: for 10 minutes, the location and creature type of every Celestial, Fiend or Undead within 60 feet, and any consecrated or desecrated place within 60 feet; it ends early if the Paladin has the Incapacitated condition (the candidate's `CreatureDetectionFact`). Only which creatures are within range is a scene fact (#211).
* **P3-02 Lay on Hands** (Owner ruling, as written): `FeatureUsesFact`-like pool (5 × Paladin level, Long Rest refill) and a cure option (Poisoned, cost 5, restores nothing). No numeric parameter: each legal amount is a fixed option on the existing decision protocol (15b-35). Consumer: new operation (LOH-1…9 vectors).

## 4. Recertification and pins (lower bound)

* Fingerprints that move: `rest` (P1-07; P0-01 already reads `glossary.exhaustion` at runtime), `stabilize` (P2-02), `weapon_attack` (P1-01, P1-02, P1-03, P2-05), checks (`difficulty_check`, `fixed_dc_check`, `tool_check` for P1-05; not `contest`).
* `glossary.attack/attack_roll` is an input of seven operations: confirm the shared allowance reader before claiming the other six unchanged.
* Release pins: the 13 files naming the C27 oracle plus `test_certification.py` and `test_c27_release.py`.
* Every certificate rebinds to the C28 projection; the manifest and adapter versions move once for the integrated candidate (C28 consumers and the companion operations together).

## 5. Boundaries surfaced, not decided

1. **Jumper — resolved by #231 (review).** RPG-side consumers in `movement.py`, `spatial_turn.py` and `creature_moves.py` of unchanged #211 queries are in M2 scope; mapper app changes are not. The native worker owns the C28 Jumper fact and schema; the companion worker owns the movement consumer. Until the runtime Jumper and its tests land, advancement **keeps Rogue 3 (Thief) held by name** ([`advancement.HELD_SUBCLASS_FEATURES`](../../src/afterworlds/pipeline/rpg/advancement.py)) and nothing credits the Thief. Lifting the hold is one entry removed, with the movement test.
2. **Counterpart validation widening** for Grapple/Shove size (Known Unknown "Counterpart establishment outside transport"): implementation, no policy.
3. **Deft Explorer's two languages (Ranger 2) are prose in C27.** P0-02 admits Ranger 2 (the Expertise half is offered) and names the languages in the gain's record as not recorded (`advancement.UNRECORDED_ACQUISITIONS`), as M1 already does for other prose acquisitions. A typed language-choice fact would let them be offered; it is not proposed here because no M2 consumer reads languages.
4. **Not in C28:** spell casting, slots, prepared spells, species spells (M3, OD-2); levels 6–20 (M4).

## What Codex is asked to check

* Each widening is backward compatible and changes no C27 fact key.
* No new family duplicates an existing family's meaning (especially `ActionAllowanceFact`, `HealingFact`, `CriticalDamageFact`, Parry).
* Each new fact names its consumer and source line, and no fact asserts a GameMaster judgment the source leaves open.
* The §5 boundaries are surfaced, not resolved in data.
