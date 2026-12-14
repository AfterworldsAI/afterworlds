# CRD Issue 15d: AC1 contributor comparison (saves, creature damage, turn start, zero HP)

#231 acceptance criterion 1 asks for a comparison that catches an omitted
contributor even when the runtime list never named it. This document covers
that comparison for one batch: saves, creature damage, turn start
(`begin_turn`) and zero HP, including prose and bystanders. It records the
findings the comparison makes against the code on the selected C21.

It is milestone-1 evidence for this batch only. It does not complete AC1 or
milestone 1. Checks, attacks, falls and Initiative are carried over from
their existing evidence and not re-compared (see the carry-over section). It
does not claim the comparison is exhaustive and closes no inventory row.

* Catalogue: `tests/pipeline/rpg/ac1_contributors.json`.
* Comparison and controls: `tests/pipeline/rpg/test_ac1_contributor_comparison.py`.

## Method

**1. Source scan.** The scan is checked in as phrase patterns over the pinned
SRD 5.2.1 markdown (`docs/sources/community/dnd-5e-srd-markdown`). It covers:

* `classes.md`, `feats.md` and `character-origins.md`, every line;
* `monsters-A-Z.md` and `animals.md`, only the trait entries of each stat
  block's **Traits** section.

The patterns match saving-throw, D20 Test, 0-Hit-Point, start/end-of-turn,
resistance and halving language. They produce 237 hits: 97 from character
files and 140 from creature traits. Each hit carries a reviewed disposition.
It either points to a contributor row or gives a reason it isn't one, such as
the holder's own DC, an effect forcing another creature's save, the attack
path or spellcasting. The test fails on:

* a new hit nobody has reviewed;
* a reviewed hit the scan no longer finds;
* a row whose quote is missing from its cited source line.

Creature hits are reviewed by trait name, and every member line stays listed.

**2. Contributor rows.** There are 60 rows. Each probe builds a subject that
holds the contributor (*applicable*) and a paired subject that does not need
it (*inapplicable*). It then drives the real seam or route:

* `saves.prepare`;
* `lifecycle.prepare` for a dying subject;
* `damage.preflight` + `take_damage`;
* a creature attack, weapon attack or Acid Breath through
  `D20RulesSystemAdapter.resolve_roll`;
* `begin_turn` through `resolve_roll`;
* `aura_route`: a whole adjudication through `RpgAdjudicationPassService`,
  with an aura holder among the story's characters. It uses the service's own
  save discovery (`savers()` plus `bystanders.zero_hp_savers`) and its aura
  check. It covers a dying character's turn-start death save, a creature's
  turn start, and the zero-HP save a bite brings (Relentless Rage, Undead
  Fortitude);
* `bystanders.check_auras`.

Paladin, Warlock, Fighter and Ranger below-level cases are Human. The
character builder's default Elf would answer Fey Ancestry on a Charmed save
before the feature under test.

The classifier judges each result only by the row's own names and by whether
the result changed. The outcome is one of:

* `refused_naming`: refused, naming the contributor;
* `refused_other`: refused for another reason, which the row's `masked_by`
  must name;
* `executed`: the contributor is named in the result, or damage or Hit Points
  changed;
* `silent`.

The test asserts that each probe's outcome equals the reviewed one. Where a
case has `shows`, the result must also contain that text. For example, a
Troll's turn start must show `"result": "died"` when suppressed and
`"result": "regenerated"` when not, so the right outcome class with the
wrong result also fails.

**3. Rules.** An applicable `silent` result is an omission. An inapplicable
`refused_naming` is an over-refusal. Every row with either must carry a
`finding` and an `owner`. Each finding's owner is its #231 family and
milestone, followed by the code seam.

No expectation is read from `SAVE_CONTRIBUTORS`, `SAVE_CONTRIBUTING_TRAITS`,
`DEATH_SAVE_CONTRIBUTORS`, `bystanders.AURAS`, `bystanders.ZERO_HP_AURAS`,
`damage.ZERO_HP_HELD` or any other runtime list.

**4. Grouped creature rows.** Some rows group creature traits:

* Magic Resistance (34 members);
* Undead Fortitude (Zombie and Ogre Zombie);
* Regeneration (Oni, Shield Guardian, Troll and Troll Limb);
* Death Burst/Death Throes;
* Evasion;
* Bloodied Frenzy.

For these, the test also requires that the number of selected-binding
templates typing the entry equals the number of scanned members. An untyped
member is therefore visible.

## Controlled negatives

| Test | Bypass | The comparison reports |
| --- | --- | --- |
| `test_dropping_a_feature_from_the_runtime_list_is_reported_as_an_omission` | `saves.SAVE_CONTRIBUTORS` loses `classes.rogue.evasion` | `rogue_evasion[0] applicable save: expected refused_naming, observed silent (an omitted contributor)` |
| `test_dropping_a_species_trait_from_the_runtime_list_is_reported` | `SAVE_CONTRIBUTING_TRAITS` loses Dwarven Resilience | the same message for `dwarven_resilience[0]` |
| `test_bypassing_regeneration_is_reported` | `damage.regeneration` reads nothing, then `ZERO_HP_HELD` also loses the Troll | First, the untyped-binding hold still refuses the Troll (`regeneration[0]` refused, not silent), and the Oni's turn start (`regeneration[8]`) is an omission. With the hold also removed, `regeneration[0]` is an omission: a club drops the Troll to plain monster death |
| `test_bypassing_the_zero_hp_hold_is_reported` | `ZERO_HP_HELD` loses the Vampire | `misty_escape[0]` is an omission |
| `test_bypassing_zero_hp_save_discovery_is_reported` | `bystanders.zero_hp_savers` finds nobody | `aura_of_protection[3]` (a dying subject's death save) and `undead_fortitude[4]` (a Zombie's save) are omissions: an ally's aura named in range is skipped |
| `test_an_unreviewed_source_line_is_reported` | a new contributor sentence is added to `classes.md` | one unreviewed source hit |

## What was measured

* Branch: `crd-15d/creature-uses-and-saves`, on `47436fba`, plus this
  change's `adapter.py` fix.
* Selected binding: C21 (schema 33, release `5.2.1-corpus.8781d4e0-a3b`),
  projection `cb7617d4-474c-57bb-8582-445d6d544202`, read through
  `selected_index()`. No C21 simulation or facts patch is used.
* **Prerequisite not yet committed.** At this measurement the C21 recording
  was still outside the branch's commits:
  * the untracked oracle
    `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c21.json`;
  * changes to `oracle.py`, `oracles/README.md` and `capability.py` (the
    certification sets);
  * `damage.py`: `_regains_at_zero` certifies `begin_turn`.

  Without them `selected_index()` selects C20, and the Danger Sense,
  Regeneration, gain-level and discovery expectations fail. Once the
  recording is committed this paragraph no longer applies.
* The other probed files (`saves.py`, `bystanders.py`, `service.py`,
  `defense.py`, `checks.py`, `grants.py`, `falls.py`) matched `HEAD`.
* Run as focused diagnostics only (`scripts/run_focused_tests.py`). This is
  neither acceptance nor full-gate evidence.

**Current status (13 December 2026, supersedes the prerequisite above).**
* *C21 is committed.* `ed964964` records and selects C21, and with it the
  `begin_turn` certification in `damage._regains_at_zero`. The
  `adapter._resolve_edge` fix is `46660ffc`.
* *Re-run on the committed selection.* On `ed964964`,
  `venv/Scripts/python.exe scripts/run_focused_tests.py --check
  tests/pipeline/rpg/test_ac1_contributor_comparison.py
  tests/pipeline/rpg/test_ac1_contributor_comparison.py` reported
  `130 passed in 39.54s`. That is focused diagnostics only, with no simulation
  or facts patch.
* *Findings and owners unchanged.* The findings and owners below are
  unchanged. The batch's current status, inventory state and open points are
  in `issue-15d-srd-playability.md`, "C21: current status (13 December 2026)".
* *Not claimed.* No row closes, and AC1 and milestone 1 are still incomplete.

## Changes since the C20 run

* **Subclass gain levels.** `saves._held_keys`, `checks._features` and
  `defense._held_features` now read the feature's typed gain level
  (`grants.gained_by`).
  * The over-refusals recorded on C20 are gone. Human Devotion Paladins 3 and
    5 roll their Charmed save, and a Devotion Paladin 3 rolls every save.
    Fiend Warlocks 3 and 5 roll. Champions 3 and 8 roll their death save. A
    Hunter 3 bitten by a wolf rolls the attack (Defensive Tactics is gained
    at 7).
  * The holds return at their gain levels: Aura of Devotion at 7, Holy
    Nimbus at 20, Dark One's Own Luck at 6, Survivor at 18.
* **Zero-HP save discovery.** The service now asks for an ally's aura on
  every zero-HP save the Turn can bring:
  * a dying character's turn-start death save;
  * a raging Barbarian 11's Relentless Rage save;
  * both Zombies' Undead Fortitude save.

  With a Paladin 6 named in range, each refuses before any die. Named out of
  range, or held by a Paladin 5 (no aura yet), it rolls. A raging Barbarian 3
  has no Relentless Rage, so it rolls.

  Under character treatment, a dying wolf's turn-start death save is asked.
  A dying Troll's turn start is settled by its Regeneration instead: it makes
  no death save, so a named aura asks nothing and no die is rolled. (Under
  monster treatment a downed Troll is not dying at all, so it cannot test
  this.)
* **Danger Sense** executes on C21: a Barbarian 2's Dexterity save has
  Advantage.
* **Regeneration** executes for all four creatures on C21:
  * Troll and Troll Limb dropped to 0 fall Unconscious
    (`unconscious_regenerating`) instead of dying.
  * A slashing hit on a Troll at 84 rolls; the C20 any-amount refusal is
    gone.
  * Fire marks the Troll's next turn suppressed.
  * At turn start, a downed Troll regains 15 and wakes. Suppressed, it dies.
    The Troll Limb regains 5. The Oni and the Shield Guardian regain 10.
  * An Oni or Shield Guardian held at 0 under character treatment does not
    regenerate ("if it has at least 1 Hit Point") and makes its death save.
    The record keeps both the Regeneration read (`below_minimum`) and the
    save, and any Recharge d6 rolled first (see "Turn-start record").
* **Undead Fortitude** executes for both the Zombie and the Ogre Zombie.

## Findings

These are source-to-code results from the comparison on C21. "Priority"
marks a #231 starting finding still open on this path. The owner of each is
the #231 family and milestone recorded in the catalogue.

The milestone is the issue's own only for priority findings, which are M1.
Every other milestone is proposed: M2, M3 or M4 by the level, creature or
item scope the issue gives each milestone. Engineering triage may move
them. The test fails if any finding or unprobed row lacks a `#231` owner.

**Silent wrong answers (applicable, neither applied nor refused).**

| Row | What happens | #231 family / milestone |
| --- | --- | --- |
| `dwarven_resilience` | Poison damage to a Dwarf is taken in full, on the seam and through a creature attack (priority 1) | Character defenses and derived state / M1 priority |
| `night_spirit` | Shadowy Form gives no Resistance in Dim Light, though the route carries the target's light (priority 2) | Conditional resistance / M1 priority |
| `heroic_rally` | A Bloodied Champion 18 starts its turn without the healing (priority) | Roll alterations, bystanders and turn triggers / M1 priority |
| `heroic_inspiration`, `stroke_of_luck` | A held Heroic Inspiration or a Rogue 20's Stroke of Luck is never offered on a save (priority) | Roll alterations, bystanders and turn triggers / M1 priority |
| `relentless_endurance`, `stones_endurance` | The Orc drops to 0, and the Goliath takes the hit, with no use/decline offered (priority) | Damage, falls and zero-HP triggers / M1 priority |
| `dark_ones_blessing` | A Fiend Warlock 3's kill grants no Temporary Hit Points (priority: kill benefits) | Damage, falls and zero-HP triggers / M1 priority |
| `superior_hunters_defense` | Masked on attacks by Defensive Tactics (from Ranger 7); never offered on non-attack damage (priority caveat on Defensive Tactics) | Character defenses and derived state / M1 priority |
| `dragonborn_resistance`, `tiefling_resistance` | The species Resistance is not read; the ancestry or legacy choice it needs is not asked for | Character defenses and derived state / M2 |
| `natures_ward`, `elemental_affinity`, `fiendish_resilience` | The feature's Resistance is not read; the type choice it needs is not asked for | Character defenses and derived state / M4 |
| `magic_items` (damage) | Saves and death saves refuse equipped or attuned magic items, but damage does not: a Ring or Armor of Resistance is ignored | Character defenses and derived state / M4 |
| `mindless_rage` | A raging Berserker 6 saves normally against Frightened, so a failure can frighten it despite its Immunity | Character defenses and derived state / M4 |
| `indomitable_might` | A Barbarian 18's Strength save keeps a total below its Strength score | Roll alterations, bystanders and turn triggers / M4 |
| `superior_defense` | The optional activation is never offered at turn start | Roll alterations, bystanders and turn triggers / M4 |
| `creature_evasion` | An Assassin succeeding on a half-damage Dexterity save takes half, not none. Its Evasion is typed | Damage, falls and zero-HP triggers / M4 |
| `death_burst` | Killing a Mephit or the Balor resolves no Death Burst/Death Throes. They are typed | Damage, falls and zero-HP triggers / M4 |
| `multiple_heads` | A Hydra taking 25+ damage loses no head | Damage, falls and zero-HP triggers / M4 |
| `absorption` | Partly executed: the damage is absorbed as Immunity, but the golem regains no Hit Points | Damage, falls and zero-HP triggers / M4 |
| `damage_side_effects` | Bound, Freeze, Aversion to Fire, Corrosive Form and Confer Fire Resistance are prose and not read | Damage, falls and zero-HP triggers / M4 |
| `aura_of_authority` | A Hobgoblin Captain saves without its Advantage, and creature-held auras are never discovered for allies | Roll alterations, bystanders and turn triggers / M4 |
| `start_turn_bystander_auras` | `begin_turn` never asks for Stench, Fear Aura, Gibbering, Vile Appearance or Mucus Cloud. These are typed | Roll alterations, bystanders and turn triggers / M4 |
| `creature_start_turn_triggers` | Berserk and Barbed Hide are prose and not read at turn start | Roll alterations, bystanders and turn triggers / M4 |
| `greater_magic_resistance` | Prose. Silent, which matters only against a magical effect | Roll alterations, bystanders and turn triggers / M4 |

**Turn-start record (audit gap found and fixed).** The comparison found that
a creature's turn start which reads its Regeneration and then rolls a death
save kept only the death save's provenance. The case was an Oni or Shield
Guardian held at 0 under character treatment, and the Regeneration result
(`below_minimum`) was lost.

`adapter._resolve_edge` now merges the Regeneration record into the
death-save provenance. A Recharge d6 rolled first was already kept there
(fa22acff, proven in `test_creature_effects.py`). The earlier report that
Recharge was also lost was wrong: the Oni has no spent Recharge entry, so
its list was empty. No die changes: only the save's d20 is rolled, with the
same result. Proof:

* `test_a_turn_start_death_save_keeps_its_regeneration_record` (Oni and
  Shield Guardian);
* the `regeneration` cases, which must show both `below_minimum` and
  `death_saving_throw`.

**Over-refusals (inapplicable, refused naming the contributor).**

* `magic_resistance`: refuses every save of a Magic Resistance creature,
  including against nonmagical effects (Roll alterations, bystanders and turn
  triggers / M4).
* `monk_evasion`: refuses Dexterity saves that have no half-damage clause;
  the save seam is not told the effect's damage (Roll alterations, bystanders
  and turn triggers / M4, proposed).

**Protected (refused before any die, naming the contributor; open for final
playability).** These are guarded refusals, not findings. This comparison
assigns them no owner. They stay open through their inventory rows, which
the final release check counts.

* Aura of Protection, both on the holder's own saves and as an ally's aura on
  zero-HP saves. This is the #231 priority finding "external aura discovery
  omits the start-turn death save", now a precise tested refusal; the bonus
  itself is not executed.
* Aura of Courage.
* Indomitable and Disciplined Survivor.
* Both Evasions on the save.
* Dark One's Own Luck from Warlock 6, and Boon of Fate.
* Dwarven Resilience, Fey Ancestry, Gnomish Cunning, Brave and Halfling Luck
  on saves.
* Magic items on saves and death saves.
* Deflect Attacks and Uncanny Dodge.
* Legendary Resistance.
* Misty Escape, held by `ZERO_HP_HELD` until typed.

Each is paired with an inapplicable case that rolls, except where an earlier
refusal masks the pair:

* Monk 2, by Unarmored Defense;
* Halfling, by Luck;
* Paladin 7, 10 and 20, by Aura of Protection;
* Champion 18, by Indomitable.

**Executed.**

* Rage's Strength-save Advantage and B/P/S Resistance.
* Danger Sense.
* Bloodied Frenzy.
* Undead Fortitude (both Zombies).
* Regeneration (all four creatures), recorded beside a death save that
  follows it.
* Relentless Rage (its published proofs, listed in the row).

## Limits

* The scan is phrase-based over five files.
  * Spells and magic items are covered only by blanket rows: an active effect
    refuses on saves, and a magic item refuses on saves and death saves but
    not on damage. The scan does not read their texts, and no cast operation
    exists.
  * Entries whose wording avoids the patterns are not found. The review added
    `D20 Test` and `halve` after missing Halfling Luck, Stroke of Luck and
    Uncanny Dodge.
* Legendary Resistance's entry names vary by uses per day, so it has no
  typed-member parity check. Only one dragon is probed.
* Grouped creature rows probe representatives. The other members share the
  shape, are listed, and for typed groups pass the parity check. Undead
  Fortitude and Regeneration probe every member.
* Rows not probed, each with a `#231` owner (milestone proposed):
  * `bardic_inspiration` (M3): no state records a granted die;
  * `gift_of_the_protectors` (M4): invocations are not recorded;
  * `engulf_save` (M4): no Engulf operation.
* Rows proven by other tests:
  * `staggering_blow`: the active-effect refusal;
  * `sunlight`: its own tests;
  * `relentless_rage`: its published proofs;
  * Undead Fortitude's Radiant and Critical Hit exclusions:
    `test_undead_fortitude.py`;
  * Danger Sense's Incapacitated exclusion: `test_danger_sense.py`.
* A `silent` optional reaction means "never offered". The row's review, not
  the probe, says it should have been.
* The aura route proves the refusal and the roll. The aura's bonus is not
  executed anywhere, so no case can show it applied.
* Seam probes stand for every route calling that seam. Route probes are used
  where an earlier route refusal could mask the seam: creature attacks for
  Dwarf, Goliath, Night Spirit, Deflect Attacks, Uncanny Dodge and the Hunter.
  Weapon attacks are used for creature zero HP, and the service route for
  aura discovery.
* Out of this batch, with dispositions on their hits: end-of-turn triggers
  (Fire Aura, Heat Aura, Loathsome Limbs), healing, falls, attack-roll and
  check contributors, Concentration, and the after-death narrative traits.

## Priority findings on other paths (carried over, not re-compared)

The 23 priority findings are M1 rows in
`docs/architecture/issue-15d-srd-inventory/inventory.json` (milestone `M1`,
owner `crd-15d`). The 12 on this batch's paths are compared above:

* Dwarven Resilience, Goliath, Orc and Shadowy Form;
* Heroic Rally, Aura of Protection and Aura of Devotion;
* Defensive Tactics, Stroke of Luck and Heroic Inspiration;
* Troll and Zombie.

Halfling Luck is probed on saves only. The other paths keep the status their
inventory rows record:

| Inventory row | Path | Status in the inventory | Existing tests |
| --- | --- | --- | --- |
| `classes.cleric.divine_order/thaumaturge`, `classes.druid.primal_order/magician` | checks | Protected (guarded refusal), with proof | `tests/pipeline/rpg/test_order_check_bonus.py` (`test_a_check_the_bonus_can_change_is_refused_before_any_die`, `test_an_unrelated_intelligence_skill_still_rolls`, …) |
| `classes.barbarian.unarmored_defense/unarmored_defense` | attack AC | Witnessed on C20, with proof | `tests/pipeline/rpg/test_rage_combat.py` (`test_armor_worn_makes_unarmored_defense_inert_whatever_the_choice`, `test_a_shield_keeps_unarmored_defense`, …) |
| `classes.monk.unarmored_defense/unarmored_defense` | attack AC | Open | `test_rage_combat.py::test_monk_unarmored_defense_still_refuses` |
| `character_origins.halfling/luck` | attacks | Open (missed on attacks) | none on attacks |
| `classes.rogue.sneak_attack/sneak_attack` | attacks | Open (refused; can mask Stroke of Luck) | none found |
| `classes.fighter.champion.remarkable_athlete/remarkable_athlete`, `classes.rogue.thief.thiefs_reflexes/thiefs_reflexes` | Initiative and encounter order | Open | none found |
| `glossary.falling/fall_damage`, `classes.monk.slow_fall/slow_fall`, `magic_items.ring_of_feather_falling/ring_of_feather_falling` | falls | Open (protected versus ordinary falls) | `tests/pipeline/rpg/test_falls.py` covers the ordinary fall only |

Two related guards changed on these paths and are proven by their own tests,
not re-compared here:

* Check contributors are now gained by level (`test_save_contributor_discovery.py`,
  `test_a_check_contributor_is_held_from_its_gain_level`).
* A fall's Relentless Rage save now checks auras from the map (40a0b5d2,
  `bystanders.fall_auras`). Since `39fac22d`, `falls.py` has gained only
  `relentless_asked`; nothing reads Slow Fall or Ring of Feather Falling.

The inventory statuses above were read from `inventory.json`, which is
unchanged since `39fac22d`. "None found" means a search of test names under
`tests/` found no test for that finding. It is not a proof that none exists.

## Maintenance

`ac1_contributors.json` is hand-maintained. It was first generated by a
session script that is not kept. Edit the JSON directly; the test enforces
its shape.

* When a guard or execution lands, the matching probe changes outcome and the
  test fails. Update the row's `expect`, `shows` and `finding` in the same
  change, which keeps the reopened or closed claim visible.
* A new scanned source line fails the test until it is given a disposition.
* A new contributor found elsewhere becomes a new row; per AC1, it reopens
  the affected claims.
