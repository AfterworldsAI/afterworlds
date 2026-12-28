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

## M1 contributors batch (13 December 2026; local, `crd-15d/m1-contributors`)

This section adds to the record above and supersedes "Priority findings on
other paths" for the paths it compares. It closes no milestone and activates
nothing. The runtime is `15b-d20-18` on C21. The catalogue now has 91 rows,
303 dispositioned scan hits and 212 probe cases: 19 executed, 83 refused
naming the contributor, 11 refused by another named refusal (`masked_by`),
and 99 silent.

**Paths now compared.** Checks (ability, skill, tool and raw Strength),
attacks against the character and by it, damage (character and creature
sources, breaths and poison riders), falls, Initiative and encounter order,
and `begin_turn`. A `begin_turn` probe goes through `adapter.resolve_roll`,
which reaches the resolution guard with no preflight.

**Scan additions.** The `character_rolls` scan gained `\bStrength checks?\b`
and `\btakes? damage\b|\bdamage (you|it) takes?\b`. Every new hit has a
disposition. `classes.md:9068` (a Warlock invocation) takes the new reason
`unrecorded_invocation`.

**Guards added or now proven (refused by name before any die or write).**
Sneak Attack and Monk Unarmored Defense already refused. This batch proves
them (and narrows the Monk's refusal), and adds the rest. The full list of
damage-route species and items is in the commit message.

| Contributor | Path and guard |
| --- | --- |
| Dwarven Resilience, Shadowy Form | Damage of the resisted type, and poison riders on a creature's attack |
| Goliath giant ancestry | Damage when Stone's Endurance or Storm's Thunder could answer (Storm's Thunder only when the recorded ancestry is `storm_giant`, character-origins.md:273); an unrecorded ancestry refuses |
| Orc Relentless Endurance | Damage to an Orc above 0 Hit Points (holder-wide, see below) |
| Halfling Luck | Every D20 Test the Halfling rolls, Initiative included |
| Stroke of Luck | Death saves and the checks it can turn; inapplicable on Initiative |
| Sneak Attack | The Rogue's weapon attacks |
| Remarkable Athlete, Thief's Reflexes | Initiative and encounter entry |
| Heroic Rally | The Champion 18's Bloodied turn start |
| Monk Unarmored Defense | AC while unarmored and without a Shield |
| Slow Fall, Ring of Feather Falling | A fall onto the holder, before any fall effect (the move's die is the mapper's; the Turn writes nothing) |
| Retaliation, Cutting Words | A creature's damage roll against the holder (Reactions) |

**Over-refusals removed.** `checks._beyond` drops held contributors whose
source cannot reach the check:
* Reliable Talent needs a skill or tool;
* Jack of All Trades needs a skill;
* Indomitable Might and Large Form need Strength;
* Large Form is not held before level 5;
* Powerful Build is held only while the Goliath is Grappled;
* Remarkable Athlete is held only on Initiative or Athletics;
* Peerless Skill, Tactical Mind and Stroke of Luck are not held on
  Initiative;
* Wild Shape is held only in a form.

Monk Unarmored Defense is inert in armor or behind a Shield
(classes.md:5072). An armored or shielded Monk's AC now plays from the armor,
or from 10 + Dexterity when untrained with a Shield.

**Delivered Turns.** `tests/pipeline/orchestrator/test_m1_contributor_turns.py`
runs the real adjudication pass. Fiendish Resilience damage, Sneak Attack,
Thief's Reflexes Initiative and Heroic Rally at 3 Hit Points each fail the
Turn closed, shown or hidden, with:
* the contributor named (shown only);
* no die and no revision change;
* no audit row and no encounter.

The file also covers:
* a Wizard 3 playing the same Turns;
* a Fighter 2 entering an encounter;
* a venomous snake's poison rider against a Dwarf, refused before any die;
* a breath on a Dragonborn with no recorded resistance;
* a fall onto a Slow Fall Monk.

A Bloodied Champion's mid-Turn resolution guard is not reachable in a
delivered Turn, since a delivered Turn begins at most one actor turn. The
`resolve_roll` probes cover it.

**Controlled negatives.** New pairs prove that the comparison detects each
omission:
* Large Form refuses a level 5 Goliath's Strength check, and is silent at
  level 3 and on Initiative;
* Powerful Build refuses while Grappled and is silent otherwise;
* Stroke of Luck refuses on a death save and a raw Strength check, is masked
  by Reliable Talent on Acrobatics and by Sneak Attack on a weapon attack,
  and is silent on Initiative;
* Storm's Thunder refuses for a recorded `storm_giant` ancestry and is
  silent for `fire_giant`;
* Retaliation refuses at Berserker 10 and is silent at 9.

**Still outstanding (each with its owner in the catalogue).**
* *M1.* Heroic Inspiration: a holder's save is offered no reroll, and it is
  not guarded (Human Resourceful sets it on every Long Rest). Heroic Warrior
  depends on that row. Relentless Endurance and Dark One's Blessing are
  guarded holder-wide, so their inapplicable cases refuse.
* *Proposed M4, silent:* Superior Defense, start-of-turn bystander auras
  (Ghast and others), creature start-turn triggers (Berserk, Barbed Hide),
  damage side effects (Bound, Freeze, Aversion to Fire), Multiple Heads,
  Death Burst and Death Throes, Greater Magic Resistance, Aura of Authority
  and creature Evasion.

**Limits.** This adds to the limits above.
* Druid 2 Wild Shape has no probe in a form.
* Initiative probes cover the contributors named here. They are not a
  witness for the 336 creature Initiative profiles (see the playability
  document).

## C22 runtime batch (13 December 2026; `crd-15d/m1-contributors`)

This adds to the M1 contributors batch and supersedes its rows where they
differ. It runs on the selected C22 release (schema 34), with the runtime at
`15b-d20-18`. Earlier published runs straddled the schema-34 mint and are
stale, so they are not evidence for this state. The capability, inventory and
AC code in `defense.py` belong to the AC2 peer; this batch leaves them
unchanged. It closes no milestone and activates nothing.

The catalogue has 91 rows, 303 dispositioned hits and 230 probe cases:
* 26 executed;
* 82 refused naming the contributor;
* 10 refused by another named refusal;
* 112 silent.

**Now executed on the C22 typed facts.**

| Contributor | Runtime |
| --- | --- |
| Dwarven Resilience | A save to avoid Poisoned rolls with Advantage (`saves._condition_saves`). Poison damage takes Resistance, on the seam and through a creature's bite. |
| Draconic Ancestry, Fiendish Legacy | Resistance for the recorded option only (`defense.grant_responses`). An unrecorded option still refuses the types it could reach. |
| Boon of the Night Spirit (Shadowy Form) | Resistance within Dim Light or Darkness (Magical Darkness counts as Darkness). No Resistance in Bright Light. Psychic and Radiant are never covered. |
| A recorded damage response | It plays when a held standing typed grant from its own source explains it. AC2 validates the entry. Otherwise it still refuses. |
| Speed grants (`spatial_turn.granted_speeds`) | Fast Movement (+10 unless in Heavy armor), Unarmored Movement by Monk level (none in armor or with a Shield), Roving (+10, plus Climb and Swim equal to Speed) and Climber (Climb equal to Speed). |

**Night Spirit with unknown light.** When the route carries no light (a save
effect or a fall), or only obscurement (Heavily Obscured states no light), the
damage refuses before any die and names `boon_of_the_night_spirit`. The light
is never guessed.

**Holder-wide refusals narrowed where they cannot apply.**
* *Attunement.* Items that require attunement act only when attuned to the
  holder (`defense.active_items`, `falls`). Ring of Resistance needs no
  attunement. An unattuned Armor of Resistance or Ring of Feather Falling
  now plays.
* *Missile items.* Gloves of Missile Snaring and the Shield of Missile
  Attraction answer only a ranged attack's damage, a creature's or a
  character's (a thrown weapon counts as ranged). They are silent on melee
  and on falls.
* *Spent Reactions.* Reaction answers (Retaliation, Cutting Words, Storm's
  Thunder, the Gloves) are skipped once the encounter records the target's
  Reaction as spent (`damage.reaction_gone`).
* *Relentless Endurance.* An Orc above 0 Hit Points refuses only when the
  damage's most, less its Temporary Hit Points, could drop it to 0
  (`damage.most_damage`: a creature attack's dice doubled for a possible
  Critical Hit, or a save effect's failure damage). Damage that can never
  drop it now rolls. An actual drop to 0 still refuses at the seam.
  Preflight reads the Turn's starting Hit Points. So when an earlier
  operation of the same Turn can already damage an Orc above 0 Hit Points,
  a later damaging operation on it refuses before any die and needs a later
  Turn (`adapter.relentless_targets`).
* *Speed.* A granted increase or relational Speed is held, not added, when
  the sheet records a Speed that AC2 legality finds its sources don't grant
  (`SPEED_UNVALIDATED`). This catches a recorded walk Speed that already
  folds the increase in.
* *Monk Unarmored Defense.* The Monk 2 control in `deflect_attacks` is now
  silent, because the AC2 typed base runs it.

**Controlled negatives.**
* With `saves._condition_saves` bypassed, the Dwarf's save is refused by the
  trait hold. With the hold also dropped, it is reported as an omission.
* With `defense.grant_responses` bypassed, the Dwarf's Poison and the Night
  Spirit's Fire in Darkness are reported as omissions.

**Evidence.** All runs are focused only, with no coverage and not the full
suite:
* `test_ac1_contributor_comparison.py`: 196 passed.
* `test_c22_grant_runtime.py`: 17 passed. It covers:
  * Speeds, and the hold for an unvalidated recorded Speed;
  * the explained recorded response;
  * the Orc's most at preflight and at the seam, and `most_damage`;
  * through the adjudication service: a Brown Bear's Multiattack refused by
    Retaliation until the encounter records the Reaction spent, and its
    second hit on an Orc refused before any die (a Human takes both);
  * `relentless_targets`, which counts an Orc above 0 Hit Points and no
    other target;
  * the attunement list pinned to `magic-items.md` type lines.
* `test_m1_contributor_turns.py`: a Venomous Snake's bite against a Dwarf
  now plays on a delivered Turn. Its d20 is real, so the test asserts the
  Turn rolls, not the Resistance; the seam probes show the Resistance.
* Final source, focused files:
  * AC1, turns, creature attacks and effects, falls, saves and damage
    lifecycle: 273 passed;
  * `test_c22_grant_runtime.py` and `test_relentless_fall_turn.py`: 43
    passed;
  * `test_adjudication_service.py`: 13 passed;
  * selected `test_certification.py` nodes (the C22 successor, the
    Regeneration begin, the C22 AC base override, an unrelated override): 5
    passed.
* Run before the last service and adapter edit, which changed only the
  same-Turn Orc guard:
  * movement conditions, trait legality, weapon attacks and save discovery:
    243 passed;
  * Rage combat and spatial turns: 128 passed.
* Not run: the rest of `test_certification.py` (it outran 600 seconds),
  `test_rage.py`, `test_rage_turn.py` and `test_spatial_claims.py`.

Black, Ruff and mypy pass on the touched files. Full CI is left to Codex.

**Remaining cases (each still refuses by name before any die, unless marked
otherwise).**
* *Over-refusal: Multiattack on an Orc.* A second damaging operation on an
  Orc in one Turn refuses even where the total cannot drop it: a Brown
  Bear's Bite (at most 19) and Claw (at most 11) against 40 Hit Points. A
  running per-target total of the most fed into preflight would remove it.
* *Orc in a fall.* Falls skip preflight. A lethal fall refuses at the seam
  after the mapper's fall die, and the Turn writes nothing. A survivable fall
  plays (probed: 7 damage against 2 and 20 Hit Points).
* *Ranged weapon attack.* The `attacks.py` range class reaching the missile
  items has no test of its own. The seam is covered through `preflight`
  (AC1 `magic_items` rows).
* Rest-selected grants (Fiendish Resilience, Nature's Ward): no sheet
  records the selection.
* Elemental Affinity: its chosen type is a class-side option that no sheet
  records.
* Untyped damage contributors still in the lists: Goliath Stone's Endurance,
  and Superior Hunter's Defense.
* Magic items on saves and death saves remain blanket.
* The saves to *end* Poisoned have no route here.
* Relentless Endurance refuses on a route that does not know its most: a
  character's weapon attack (`attacks.py`), or a damage term with runtime
  addends.
* `ADAPTER_VERSION` stays `15b-d20-18` and the capability inventory is
  unchanged, although runtime behaviour changed. Both are for their owner to
  update.
* A spent Reaction is known only where the route carries coordination. The
  Reaction contributors to AC (Uncanny Dodge, Deflect Attacks, Cutting Words
  on the attack roll) are the AC2 peer's and are unchanged.
* Night Spirit refuses on falls and on save effects, which carry no light.
* A grant with a qualifier or condition holds the move (`GRANT_HELD`) or
  refuses the damage.
* Heroic Inspiration and Halfling Luck rerolls are left to the Owner.

### Integration correction (14 December 2026)

**Published Relentless hidden hits.** The three published cases
(`test_a_hidden_hit_asks_relentless_at_once_and_reveals_nothing_hidden`)
failed because the Turn never paused for Relentless Rage. The published
Barbarian 11 is a Berserker; the SRD has no other Barbarian subclass, so
every Barbarian 11+ holds Retaliation. The M1 Reaction guard
(`damage.preflight`) refused the goblin's hidden Scimitar before any die,
since Retaliation could answer it. A seam probe reproduced the refusal:
it names Retaliation, and plays once the Reaction is spent.

*Review-loop boundary (14 December 2026): incorrect cross-rule authority.*
A first correction exempted Retaliation from a hidden source. It cited
Owner ruling A and ADR-015b 15b-42 for that. Neither supports it:
* Ruling A governs only the Relentless question.
* 15b-42 governs Opportunity Attacks.
* Retaliation (classes.md:365) states no sight requirement.
* A hidden roll is a privacy setting, not a finding about what the reactor
  perceives.

That exemption is removed from code, tests and the catalogue. Its
published passes below are superseded.

The guard (`damage.preflight`) now holds an eligible Reaction before any
die, shown or hidden. A Reaction is ruled out, and the damage plays, only
when one of these is true:
* the Reaction is spent in the encounter;
* a condition keeps the target from taking Reactions: Incapacitated, typed
  `ActionRestrictionFact(reaction)`, read through `conditions.cannot_act`,
  which Unconscious includes;
* for Retaliation only, the selection states the creature is not within 5
  feet (`target_within_5_feet` is `False`), its own trigger.

Only the two attack routes carry the distance. A save effect states none,
so it holds whenever the Reaction is open.

The published Relentless cases now use a genuinely unavailable Reaction:
the goblin's hidden Shortbow from beyond 5 feet. They keep every
confidentiality assertion. A separate published case holds the eligible
one: a hidden Scimitar within 5 feet, Reaction unspent.
* It fails with the refusal's kind only (#231 AC6).
* Nothing is rolled, asked, applied or spent.
* No public view names the goblin, the attack or Retaliation.

Boundaries:
* *Why before any die, not after the Relentless answer.* Whether the
  survivor could still react depends on the dice: a failed or declined
  Relentless leaves it down at 0, Unconscious. Holding after the answer
  would strand a rolled attack, a rolled save and a spent use, with no path
  to finish them. It would also need the player-facing Reaction decision
  path that doesn't exist yet. So the hold also covers hits that would
  have ended with the target down. That is conservative, not a waiver.
* *Privacy.* A hidden hit with an eligible Reaction fails the Turn, and the
  player sees only `adjudication pass failed: [unsupported_capability]`.
  The cause stays on the backend. The failure itself tells the player that
  something was refused that Turn. A privacy-preserving way to offer the
  Reaction is pending; no policy is invented here.
* *Sibling audit (false inference "hidden roll, so unseen source").* No
  other Reaction guard used it:
  * The Opportunity Attack sight rule keys on the mover's recorded
    Invisible condition (`spatial_turn.py`, `_character_pause`): already
    safe.
  * `service.py` reads visibility only to withhold refusal detail and
    record privacy: already safe.
  * The AC-side Reactions (`defense.py`, the AC2 peer's) don't read
    visibility: out of scope.
  * The hidden-roll branches at `adapter.py:1336` and `attacks.py:1757`
    are the actor's own choices, not Reactions: out of scope.
* Cutting Words, the Gloves and Storm's Thunder stay guarded as before.
  They gain only the spent and incapacitated rules, which apply to every
  Reaction.

**Night Spirit on a character's weapon attack.** The selection's
`target_light` now reaches `preflight` and each `take_damage` call (a hit,
the knockout choice, Graze). A Night Spirit target takes Resistance in Dim
Light and none in Bright Light. A save effect carries no light, so it
still refuses consistently.

**Speed held before every priced move.** `spatial_turn.price_character`
backs both the API wiring and the orchestrator. It now holds every move
(`speed_hold`), not only when a feature changes Speed, when:
* AC2 legality finds a recorded Speed its sources don't grant, or omits
  one they grant (`trait_legality.failures`, path `speeds`).
* Worn armor's typed `strength_minimum` is above the adjusted Strength.
  The "reduce Speed by 10 feet" text (equipment.md:455) is prose-bound on
  C22 (`equipment.armor.strength` types no fact), so it is held, not
  applied. *To confirm:* this is a behaviour change. Such a wearer moved at
  full Speed before; now every move is held, where the SRD would allow it
  at 10 feet less.

Reachability and valid play:
* Setup refuses new faulty sheets (`rpg_setup` runs `trait_legality`), so
  a faulty sheet reaches pricing only when it was stored before that
  check. Such a sheet is not refused at load.
* The hold names sheet review, which offers each faulty entry's removal
  and adds a determined omission.
* A sheet with no walking Speed still can't be priced, as before.
* A valid sheet moves. C21 and earlier bindings are not judged, so they
  are not held.
* On C22 only species grant a recorded Speed, and no writer after setup
  (level gain included) changes the species or recorded Speeds. So a valid
  sheet can't become faulty later. Orchestrator movement turns built with
  species, Speed or armor overrides: 102 passed.
* `service._can_continue` asks only whether a mover mid-move still has a
  walking Speed. Its move was priced through `price_character` before any
  step, and neither the Speeds nor the armor change mid-move.
* Armor probe on the selected release: Chain Mail requires 13, Plate and
  Splint 15. Other armor, including Ring Mail, requires none. No mithral
  `equipment.armor` record exists.

**Dwarf delivered damage, deterministic.** With the dice pinned to d20 15,
d4 3 and d6 6, the Venomous Snake's Bite against a Dwarf Wizard 3 is
audited as rolled 11 and taken 8 (5 Piercing plus 3 of 6 Poison), with
`resistance`. The sheet records the drop (`max(0, current - 8)`).

**Evidence after the boundary correction (focused).**
* The AC1 `retaliation` row's silent cases: Reaction spent, Incapacitated,
  not within 5 feet. Its guard text no longer cites the ruling or 15b-42.
* `test_c22_grant_runtime.py`:
  * a hidden bear Multiattack on an unspent Berserker refuses before any
    die, with the detail withheld and Retaliation on the backend cause;
    spent, it rolls;
  * Incapacitated or Unconscious Berserker and Lore Bard targets are not
    held.
* `test_m1_contributor_turns.py` gains a `damage-retaliation` case: shown
  and hidden fail closed before any die, the hidden one with its kind only.
* Relentless/Persistent Rage, Relentless fall turn, Rage combat, AC1, C22
  runtime, M1 turns, creature attacks and effects, weapon attacks: 573
  passed.
* Rage turn, Rage, Persistent Rage settlement: 79 passed.
* Published (`test_relentless_persistent_rage_on_published_release.py`):
  the three Relentless cases on the hidden Shortbow beyond 5 feet, and the
  held eligible Scimitar case, in one run: 4 passed. No source changed
  during the run.
* Black, Ruff and mypy are clean on the touched files.

**Evidence of the first correction (superseded where it rests on the hidden
exemption).**
* The AC1 `retaliation` row gained a hidden-source case (since removed) and
  a not-within-5-feet case. `test_ac1_contributor_comparison.py`: 196
  passed.
* `test_c22_grant_runtime.py` and `test_weapon_attacks.py`, rerun after
  the last `attacks.py` edit: 148 passed.
* `test_c22_grant_runtime.py`: 29 passed.
* `test_m1_contributor_turns.py`: 9 passed.
* The three published hidden-hit cases
  (`test_relentless_persistent_rage_on_published_release.py`, one
  parameter per run: `succeeded`, `failed`, `declined`): 1 passed each.
  Rerun together after the last AC1 edit, with `test_c22_grant_runtime.py`:
  32 passed. *Superseded:* those passes relied on the removed hidden
  exemption (the hidden Scimitar). A peer session's `spatial_turn.py`/`defense.py` edit
  (`speed_authorities`, 01:42) may have landed during that run. C22 runtime,
  M1 turns, orchestrator spatial turns and movement conditions, rerun after
  it: 80 passed.
* AC1, creature attacks and effects, weapon attacks: 346 passed (before
  the last `attacks.py` edit; the weapon-attack file was rerun above).
* Movement conditions, spatial turns, falls: 56 passed.
* Relentless and Persistent Rage, Relentless fall turn, Rage combat: 187
  passed.
* Spatial claims, saves, damage lifecycle, adjudication service: 48 passed.
* Movement and creature moves: 114 passed.
* API pipeline wiring: 5 passed.
* Black, Ruff and mypy are clean on the touched files.

**Remaining.**
* A creature hit within 5 feet (or at an unstated distance) of a Berserker
  10+ whose Reaction is open is held before any die, shown or hidden. There
  is no executable Retaliation and no privacy-preserving decision path for
  it. So Relentless Rage from such a hit is reachable only once the
  Reaction is unavailable.
* Magic armor (a `magic_items` record such as Armor of Resistance) is not
  read for its base armor's Strength requirement, because `_worn_armor`
  reads only `equipment.armor` records. Such a wearer is priced at full
  Speed.
* Untouched: the AC-side Reactions (the AC2 peer's).
* `target_within_5_feet: false` is the GameMaster's statement. Code checks
  it against positions only at an interruption point.

## C23 (14 December 2026)

This supersedes the sections above where they differ. The comparison runs on
the selected release, now C23. For the binding, the Owner decisions and the
engineering readings, see "C23 current status" in
`issue-15d-srd-playability.md`. No catalogue count is restated here.

* *Halfling Luck and Heroic Inspiration* execute as rerolls (`rerolls.py`).
  Their rows expect `executed`, with the reroll in the roll record, and
  their evidence is `test_reroll_turn.py`. This supersedes:
  * the M1 batch's Halfling Luck guard (every D20 Test, Initiative
    included);
  * the M1 batch's Heroic Inspiration item under "Still outstanding";
  * the C22 batch's "left to the Owner".
* *Brave.* The "Halfling, by Luck" masking under "Findings" no longer
  applies: where C23 types Luck, saves no longer refuse for it
  (`saves.py`). Brave refuses only a save to avoid the Frightened condition,
  and its inapplicable save rolls.
* *Retaliation.* The catalogue's seam probe carries no offer, so it still
  refuses by name; its spent, Incapacitated and not-within-5-feet cases
  roll. In play, a creature's attack or save effect carries the GameMaster's
  offer and the player chooses (`test_retaliation.py`,
  `test_retaliation_turn.py`). The Integration correction's "Remaining"
  hold (an open-Reaction Berserker held before any die, shown or hidden) is
  superseded, except where the offer cannot be carried:
  * a creature's Opportunity Attack on the moving character;
  * a committed move's own effect;
  * an Unarmed Strike's Grapple or Shove.

  Cutting Words, Storm's Thunder and the Gloves stay guarded.
* *Orc.* The M1 table's "above 0 Hit Points (holder-wide)" was already
  narrowed by the C22 batch; C23 leaves that narrowing unchanged.
* *Initiative.* The M1 limit that no probe witnesses the 336 profiles is
  superseded by `test_printed_initiative.py`. It drives all 332 printed
  profiles through `resolve_roll`. The 4 unprinted ones are placed by their
  creating spells only as stored creatures with a recorded origin; nothing
  in play casts those spells.
* *Catalogue text predating C23's recording.* The `retaliation` guard still
  says its evidence runs on an in-memory variant "until C23 is recorded", and
  the `heroic_warrior` finding still says no roll reads Heroic Inspiration.
  Both are for the catalogue's owner to update.
* *Still outstanding (examples):* Stroke of Luck, Dark One's Blessing
  (holder-wide), Goliath Stone Giant or unrecorded ancestry, the other M1
  and C22 guards above, and the proposed M4 silent rows. Heroic Warrior's
  case stays `silent`: begin_turn gives no Heroic Inspiration, though a held
  one now rerolls.

## C24 batch (16 December 2026)

This supersedes the sections above where they differ. The comparison runs
on the selected C24 (schema 36, projection
`6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`), after the C24 runtime changes
(Champion and Order checks, falls, the WS-D guards, Orc Relentless
Endurance, Dark One's Blessing, start-turn aura roster discovery and the
hidden-roll preferences). It closes no row and activates nothing.

**Catalogue.** 93 rows, 309 dispositioned hits, 274 probe cases: 41
executed, 95 refused naming the contributor, 9 refused by another named
refusal, 129 silent.

**Scan addition.** `character_rolls` gained `\(\w[\w' ]*\) checks?\b`
(skill-named checks). Thaumaturge (classes.md:2176) and Magician
(classes.md:3450) matched no earlier pattern, so the comparison could not
see them; they are now rows. The four other new hits are Jack of All
Trades' example (its row), Druidic's DC (new reason
`check_dc_definition`), Fast Hands (`other_family`: action economy) and Use Magic
Device scrolls (`spellcasting`).

**Probe additions.** `weapon_attack` takes `weapon` and `ability` (a
Finesse dagger); `begin_turn` takes `in_combat` (a tracked encounter's
order) and `answer`; `fall` takes `encounter` and `answer` (a decision
source answering the player's question); a character takes `pick` (a
recorded option such as an Eldritch Invocation). New cases are appended,
so index-addressed controls keep their meaning.

**Row changes from the runtime guards.**

| Row | Now | Source |
| --- | --- | --- |
| `sneak_attack` | Dagger (Finesse) refuses; Fighter with the same dagger and a Rogue's Club roll | classes.md:6966 |
| `stroke_of_luck` | A Rogue 20's Club attack refuses naming it (no longer masked); Rogue 19 rolls | classes.md:7050 |
| `goliath_attack` | Fire (and unrecorded) refuse; Cloud rolls | character-origins.md:263-269 |
| `multiple_heads`, `death_burst` | Guarded; conservative over-holds kept as findings (Hydra below its maximum; a holder under character treatment) | monsters-A-Z.md:9763, :10982 |
| `absorption` | Guarded below the maximum; at it the typed Immunity executes | monsters-A-Z.md:6285 |
| `aura_of_protection` | A dying Paladin's own death save rolls: the aura is inactive while Incapacitated | classes.md:5623 |
| `aura_of_authority`, `start_turn_bystander_auras` | Holders are found on the encounter roster as well as among the Turn's subjects. With the range unstated, the GameMaster is asked (`auras_in_range`, naming no combatant) before any die; a named holder refuses; stated out of range, the Turn runs. Residual finding: outside an encounter only the Turn's subjects are seen | monsters-A-Z.md:9519, :6748 |
| `greater_magic_resistance` | A forced save refuses (magic-ness unrecorded); over-hold kept as a finding | monsters-A-Z.md:13797 |
| `creature_evasion` | Executed | monsters-A-Z.md:543 |
| `creature_start_turn_triggers` | Guarded (Berserk; Barbed Hide by evidence) | monsters-A-Z.md:1163 |
| `damage_side_effects` | Freeze and Aversion to Fire guarded; Bound and Confer Fire Resistance stay findings | monsters-A-Z.md:15129 |
| `gift_of_the_protectors` | Probed through a recorded pick: refuses when the damage can drop the holder | classes.md:9050 |
| `dark_ones_blessing` | A hit that cannot drop its target rolls; a lethal one refuses until `target_is_enemy` is stated; no Fiend Patron rolls. The bystander clause stays an open finding | classes.md:9682 |
| `thaumaturge`, `magician` | New rows. Religion/Nature and Arcana refuse naming the Order (C24: the role is not recorded on the probe); History and a Wizard roll. Execution is witnessed in the Champion/Order tests, not here | classes.md:2176, :3450 |

**Row changes from C24's typed facts (observed on the selection).**

| Row | Now | Source |
| --- | --- | --- |
| `remarkable_athlete` | Initiative executed (Advantage); Athletics masked by Tactical Mind | classes.md:4797 |
| `heroic_warrior` | Old case relabelled inapplicable (outside combat). In combat: asked, `gained` or `declined`, both executed; Champion 9 and already inspired, silent. A hidden turn start never asks: the stored `heroic_warrior_hidden_turn` decides (witnessed in the hidden-preference tests, not probed here) | classes.md:4807 |
| `heroic_rally` | Executed | classes.md:4819 |
| `slow_fall` | Outside an encounter: used (taken 0) or declined (taken 7), both executed. In an encounter, or with no reader or decision source: refused by name (open finding) | classes.md:5117 |
| `ring_of_feather_falling` | Executed (20-foot fall, no damage) | magic-items.md:3568 |
| `relentless_endurance` | A wolf's bite on the acting Orc: used (1 Hit Point, use spent) or declined, both executed; a Human, silent. The bare damage seam carries no offer, so its cases still refuse (open finding for routes without an offer) | character-origins.md:323 |
| `dark_ones_blessing` | With `target_is_enemy`: an enemy kill gains Temporary Hit Points; a non-enemy records `not_an_enemy` | classes.md:9682 |

**Order role.** The bonus applies when the sheet proves the role: one
extra cantrip cited as the role's, a level-0 `cantrip_known` on the class's
bound spell list (`checks._role_recorded`). Neither the setup writer nor the
prompt asks the GameMaster to cite the role, so a sheet without it refuses
`MISSING_STATE` ("record the role") and has no repair route. This is open
for the setup owner.

The earlier `unrecorded_invocation` reason was stale (invocations are
recorded as choices); `classes.md:9068` now takes `familiar_damage_held`.
The Aboleth's Mucus Cloud (`monsters-A-Z.md:77`) is an end-of-turn trigger
(`end_turn`). The Limits entry "invocations are not recorded" is
superseded.

**New controlled negatives.** `test_bypassing_the_inactive_aura_switch_is_reported`
(with `bystanders.settled_incapacitated` bypassed, the Paladin's death save
refuses naming the aura again, so its silence is the switch's) and
`test_bypassing_creature_evasion_is_reported` (with `_evasion` unread, the
Assassin's case is an omission), and `test_dropping_the_order_bonuses_is_reported`
(with `ORDER_CHECK_BONUSES` empty, both Order rows' first cases are
omissions). `test_dropping_an_attack_contributor_is_reported` now drops
Sneak Attack from a real Finesse attack. Two controls are re-seated for
C24 (run on C24 only): the fall control also bypasses `falls._slow_fall`
and `falls._descent`, and the turn-start control also bypasses
`champion._rally`, because once typed the executor, not the untyped guard,
applies.

**Regression tests updated with the guards.**
* `test_creature_clauses.py`: the Gibbering Mouther Turn is now refused
  first by Gibbering, at the wizard's turn start. A second parameter
  bypasses only that hold and still asserts the zero-HP refusal before any
  die.
* `test_save_contributor_discovery.py`: a dying Paladin's own death save
  rolls (classes.md:5623). With the inactive-aura switch bypassed, the hold
  naming the aura returns.
* `test_m1_contributor_turns.py`: the delivered Sneak Attack case uses a
  Finesse dagger, and Heroic Rally's former fail-closed case is replaced by
  `test_a_bloodied_champion_18_rallies_as_its_turn_begins`.

**Evidence (focused diagnostics only, C24).** The comparison, its
controls and the M1 contributor Turns pass on the C24 binding, together
with the Order evidence (`test_order_cantrip_evidence.py`) and the falls
and Fiend seam suites. See "C24 current status" in
`issue-15d-srd-playability.md`.

**Not run:** the full suite, coverage, pip-audit, detect-secrets and CI.

## M1 protections (17 December 2026; `crd-15d/m1-protections`)

This supersedes the C24 batch where they differ. It is still the selected
C24 (no new release). The runtime is adapter `15b-d20-20`, manifest
`15b-manifest-16` (`-19`/`-15` are on `main` from #252). It closes no row
and activates nothing. Runtime detail and limits:
`review-15d-m1/m1-fall-drop/README.md`. Certification and inventory:
`review-15d-m1/m1-protections/README.md`.

**Catalogue.** 93 rows (unchanged), 280 probe cases (+6): 42 executed, 97
refused naming the contributor, 9 refused by another named refusal, 132
silent. The hits are unchanged.

**Probe addition.** `bystander_drop`: a wolf's bite drops a goblin, with an
optional Fiend Warlock holder and the GameMaster's `near` statement
(`enemies_within_10_feet`). The `fall` probe now runs the move's pre-die
seam (`falls.fall_preflight`, `slow_fall_ready`) before the die.

| Row | Now | Source |
| --- | --- | --- |
| `dark_ones_blessing` | Someone else's drop: unstated, refused before any die naming the feature, not the holder or the goblin; stated within 10 feet, executed (`within_10_feet`, `gained`); stated none, or no Fiend Patron, silent. Each named holder is certified for the operation under its own binding: a changed no-stacking rule refuses before any die (weapon, bite, breath, Retaliation), and a holder stated out of range is not read (`test_fiend_c24.py`). Residual findings: a non-acting holder already holding another source's Temporary Hit Points refuses (no route asks that player); the 10-foot statement is not cross-checked against the map (#211) | classes.md:9682 |
| `gift_of_the_protectors` | A fall's damage that can drop the holder refuses before the fall's die (falls had skipped the damage preflight); a fall that cannot drop it lands | classes.md:9050 |
| `slow_fall` | In a tracked encounter, still refused, now before the fall's die; through the Turn the summary is generic (a hidden pit) and the cause is logged. The open finding stays: not safely supported in M1 (the move commits coordination in the same Turn) | classes.md:5117 |

The C24 batch's "falls bypass the prose preflight" residual (listed in the
playability doc's C24 status) is closed for the Turn's character. The guard
reads the sheet before adjudication, so a same-Turn record that lowers Hit
Points first can still refuse after the die; the Turn fails closed either
way.

**Evidence (focused diagnostics only).** Runtime runs:
`review-15d-m1/m1-fall-drop/results.md`. The inventory refresh runs every
linked ID in the test files changed since `fdf3e992`, the AC1 comparison test
among them; its final run, with the seven holder-binding IDs, ran 296 with
none failing (`review-15d-m1/m1-protections/README.md`). **Not run:** the full suite,
coverage, pip-audit, detect-secrets and CI.

## M1 combat completion (18 December 2026; `crd-15d/m1-playtest-readiness`)

This supersedes the M1 protections section where they differ. Still the
selected C24, with no new release, manifest or adapter version. It closes no row
and activates nothing. Detail: `review-15d-m1/m1-playtest-combat/README.md`.

**Catalogue.** 94 rows (+1), 309 hits (unchanged), 302 probe cases (+22): 43
executed, 111 refused naming the contributor, 6 refused by another named
refusal and 142 silent. The only applicable-silent case left is
`superior_defense[0]` (an unoffered optional activation, M4 proposed).
`damage_side_effects[0]` damaged the Shield Guardian itself, which Bound never
changes; it is now `inapplicable`, and the row's real paths are recorded as
`not_probed` (see Residual findings).

**Probe additions.** `creature_attack` takes `selection` (further selection
facts: a ranged entry's band, `hostiles_within_5_feet`). `aura_route` takes a
saver `struck_by` (attacker, entry, selection), so an ally's no-save condition
reaches the service's aura check.

| Row | Now | Source |
| --- | --- | --- |
| `aura_of_devotion` | Isolated. The holder's Charmed save names it beside Aura of Protection (a save refusal now names every relevant contributor). A Sprite's Enchanting Bow, which charms with no save, refuses before any die on a Devotion Paladin 7 and on an ally the GameMaster names in its aura. Before this batch both were charmed silently. A Paladin 6 is charmed; out of range, or with a Paladin 6 holder, no question is asked | classes.md:5978 |
| `aura_of_protection` | Holder's own save on the delivered route: a Ghoul's Claw save on a Paladin 6 refuses before any die; Paladin 5 rolls. Bonus not executed: C24 types nothing for it | classes.md:5625 |
| `aura_of_courage` | An Oni's Nightmare Ray (Frightened on a hit, no save) refuses before any die on a Paladin 10 and on an ally the GameMaster names in its aura; a Paladin 9, or a holder out of range, lets the ray run | classes.md:5635 |
| `mindless_rage` | The Sprite's charm on a raging Berserker 6 refuses before any die; not raging, it is charmed. A Rage entered earlier in the Turn is seen by the later preflight (`adapter.preview_effects`) | classes.md:361 |
| `loathsome_limbs` (new; hit was `-end_turn`) | Guarded by a Slashing cap, before the die and on the rolled hit: Slashing runs only on a Troll at its maximum with a bound under 15 (a Critical Hit counted), so the Slashing a turn executes stays under 15; other damage is never held by it. A second damaging operation on a Troll in one Turn needs a later turn (`prose_holds.state_held`). Recorded over-hold with finding and owner (case 7; see Residual findings) | monsters-A-Z.md:17246 |
| `heroic_inspiration` | Evidence now lists the Resourceful gain tests (`test_rest.py`, the published-release Rage tests). The GameMaster's award has no route | rules-glossary.md |
| `holy_nimbus`, `survivor_defy_death` | Named beside Aura of Protection and Indomitable; they were masked | classes.md:5988, :4817 |

**Controlled negatives.** `test_dropping_aura_of_devotion_is_reported`: with
it dropped from the save contributors, the Charmed save still refuses
through Aura of Protection but stops naming it. With its Immunity also dropped,
the Sprite charms the holder and the ally; both are reported as omissions. Also
`test_bypassing_loathsome_limbs_is_reported`.

**Residual findings.** For a forced save, the aura check still uses every
aura (`bystanders.AURAS`), not those relevant to the save. This is moot while
Aura of Protection refuses; once it executes, an ally's non-Charmed save near a
Devotion Paladin would over-refuse. The Immunities are code-held, because C24
types none. Loathsome Limbs over-holds, for want of a per-turn Slashing record.
A d8 or larger Slashing weapon never runs against a Troll, and a d6 one runs
only with a modifier of +2 or less. After any damage, all Slashing is held
until the Troll regenerates to its maximum. Owner: `#231` combat engine (an M2
successor's per-turn record). Bound (damage to the amulet's wearer) and Confer
Fire Resistance (the Nightmare's rider) change another subject's damage, and
no state or GameMaster fact names a wearer or rider. The `auras_in_range`
contract does not cover them, so guarding them is a prompt-contract change for
the orchestrator owner; it was not built here. The dying Champion 10
case is verified as refused before the death save, naming Indomitable (a death
save is a saving throw).

**Evidence (focused diagnostics only).** See the README. **Not run:** the full
suite, coverage, pip-audit, detect-secrets and CI.

## M1 AC1 reconciliation after peer integrations (18 December 2026)

This reconciles the catalogue with the peers' integrations (falls, fall
certification, bystander damage, priority defenses, and the AC2 subclass
check). It still uses the selected C24, on adapter `15b-d20-21` and manifest
`15b-manifest-17` (the batch's certification change). The "M1 combat
completion" section's "no new … manifest or adapter version" holds for that
slice alone. This section closes no row and activates nothing.
Node IDs are kept. Cases are only appended, except where a case is relabelled
in place below. It supersedes the section above where they differ, and it
replaces that section's Bound/Confer residual.

**Catalogue.** 94 rows, 309 hits, 326 probe cases (+24):
* 46 executed;
* 122 refused naming the contributor;
* 9 refused by another named refusal;
* 149 silent.

**No applicable case is silent.**

Four inapplicable cases still refuse by name, as recorded over-holds with a
finding and an owner: `loathsome_limbs[7]`, `relentless_endurance[3]`,
`death_burst[3]` and `greater_magic_resistance[1]`.

**Probe additions** (`test_ac1_contributor_comparison.py`):
* **`fall` takes `encounter_read`.** It is the stored encounter the Turn
  commits against: the mover in or out of its Initiative order, with the
  Reaction free or `spent`. The probe hands it to `falls.slow_fall_ready`
  (before the die) and to `falls.fall_record`, as the Turn does.
* **`shared_damage` is new.** It runs Bound or Confer Fire Resistance through
  `RpgAdjudicationPassService` with the peers' rig
  (`test_shared_damage._play`). The holder is stored in the story and the Turn
  never names it.
  * Routes: weapon attack, creature attack (a Bite, or Fire Hooves) and
    creature save effect.
  * The GameMaster's `auras_in_range` is either named, empty or unstated.
  * The refusal deliberately names nothing, because it reaches the player. The
    probe therefore **attributes it by removal**: the same Turn, without the
    holder's `SHARED_DAMAGE` entry, must roll. Otherwise the refusal is
    someone else's and is classified `refused_other`.
* **The subject spec takes `focus_expended`**, which spends Focus Points from
  the class counter.

| Row | Now | Source |
| --- | --- | --- |
| `slow_fall` | **Executed in a tracked encounter.** Cases 5–9 run with the Turn's coordination read (`falls.reaction_spent_in`, m1-playtest-falls). <br>• Asked and used: the Reaction is recorded spent, `rule:glossary.reaction` is in its authorities, and the 7 damage is reduced to 0. <br>• Declined: the full 7. <br>• Reaction already spent: `not_offered` and the full 7, with no question. <br>• Mover outside the Initiative order: refused by name before the die. <br>• Monk 3: lands in full. <br>Case 3 (no read handed) stays as the unreadable control. The earlier "cannot read or spend the Reaction" finding is removed. | classes.md:5117 |
| `damage_side_effects` | **Bound and Confer Fire Resistance are guarded** (`prose_holds.check_shared_damage`, m1-playtest-bystanders). Cases 4–14: <br>• A named holder, or an unstated list, refuses before any die on all three routes. <br>• These run: an empty list, damage to the holder itself, Piercing beside a named nightmare, and Acid beside a nightmare. <br>`not_probed` is removed. Execution stays open (package successor). Damaging falls are guarded for Bound too, before the fall's die, by `prose_holds.fall_shared` from `orchestrator._fall_guarded` on both move paths. That guard is witnessed in `tests/pipeline/orchestrator/test_shared_damage_fall_turn.py` (m1-playtest-bystanders, follow-up 2), not by an AC1 probe case. | monsters-A-Z.md:15129, :12322 |
| `superior_defense` | **Guarded**, previously silent (`adapter.refuse_superior_defense`, below). <br>• Case 0 and its appended cases: an eligible Monk 18 (Open Hand) refuses before any die, by name, at preflight and resolution. This holds in and out of an encounter, and at exactly 3 Focus Points left. <br>• Silent: a Monk 17; a Monk 18 with 2 Focus Points left; Incapacitated; Stunned. <br>• Dying: the death save refuses for Disciplined Survivor; Superior Defense is not named. | classes.md:5173 |
| `stroke_of_luck` | **Subjects record the Thief** (a Rogue 20 must record a subclass, #231 AC2). <br>• Every applicable case still refuses by name. <br>• On an attack, Stroke of Luck is named first, ahead of Sneak Attack (the guard text is corrected). <br>• Initiative (case 5) cannot fail, so Stroke of Luck is not named there; it is now `refused_other`, masked by Thief's Reflexes. <br>Evidence: `test_m1_priority_defenses.py`. | classes.md:7050 |
| `studied_attacks`, `superior_critical` | **Subjects record the Champion.** The attack refusal now names every contributor (`attacks.py`), as saves already did. <br>• A Champion 13 names Improved Critical and Studied Attacks. <br>• A Champion 15 also names Superior Critical (`superior_critical[0]`, previously `refused_other`). <br>• Controls: a Champion 12 names only Improved Critical, and a Champion 14 names no Superior Critical. | classes.md:4775, :4811 |
| `relentless_rage` | **The Barbarian 11 records the Berserker.** <br>• Case 0 states the damage source is not within 5 feet, so Retaliation cannot answer and the non-raging drop is ordinary. <br>• Within 5 feet, or unstated, Retaliation refuses by name (probe-verified). | classes.md:315 |
| `night_spirit`, `defensive_tactics`, `stones_endurance`, `storms_thunder`, `goliath_attack` | **Evidence only:** `tests/pipeline/orchestrator/test_m1_priority_defenses.py` (Shadowy Form, Hunter, Goliath Turn witnesses). | |

**Superior Defense guard** (`adapter.refuse_superior_defense`, called from
`_refuse_turn_start_features` beside Heroic Rally):
* **Source** (classes.md:5173): "At the start of your turn, you can expend 3
  Focus Points ... for 1 minute or until you have the Incapacitated condition."
* **C24 types none of it.**
* **When it refuses:** an eligible character's turn start. Eligible means the
  character holds the feature, is not Incapacitated (which would end the
  effect at once), and has 3 Focus Points left, or a Focus counter the guard
  cannot read.
* **Why refuse:** the activation is the player's choice, and no route offers
  it. Starting the turn without it would play a wrong turn.

**Controlled negatives (new):**
* `test_bypassing_shared_damage_is_reported`:
  `damage_side_effects[4, 5, 6, 7, 10, 11]` are reported as omissions.
* `test_bypassing_superior_defense_is_reported`: `[0, 1, 2]` are reported as
  omissions.
* `test_dropping_studied_attacks_is_reported`: the attack still refuses (for
  Improved Critical) but stops naming Studied Attacks.
* `test_the_encounter_slow_fall_turns_on_the_read`: told the Reaction is spent,
  the "used" case is no longer offered.

**Residual findings.**
* **Superior Defense is refused, not executed.** Every eligible Monk 18 turn
  start refuses. Executing it needs a typed fact, a turn-start offer (prompt
  contract) and an active-effect record. A standing preference, like
  Persistent Rage's, would need a sheet field (sheets owner).
* **Initiative evidence for Stroke of Luck.** A legal Rogue 20 is a Thief, so
  Initiative evidence for Stroke of Luck stays masked by Thief's Reflexes.
* **Shared-damage refusals name nothing.** They are attributed by removal, not
  by text.
* **Falls and shared damage.** A damaging fall within 60 ft of a living
  Shield Guardian's token (any route square) is refused before the die, not
  executed. Measuring the whole route can over-refuse. The `fall` probe has no
  Bound case; the evidence is `test_shared_damage_fall_turn.py` (m1-playtest-bystanders).
* **Unchosen Fiend Warlock bystanders.** A Warlock 3+ with no subclass, or a
  foreign one, now counts as a possible Dark One's Blessing holder
  (`fiend.may_hold`, `test_unchosen_fiend_bystander.py`). The
  `dark_ones_blessing` row's probe cases do not enumerate it.
* **Other rows unchanged.** Other catalogue rows with class subjects of level 3
  or higher and no recorded subclass were not changed here, because their
  probes still match. They are not legal sheets, but no AC2 refusal reaches
  them on the probed paths.

**Evidence (focused diagnostics only).** The AC1 comparison,
`test_shared_damage.py` and `test_m1_priority_defenses.py`: **270 passed**.
The probe-versus-catalogue diff reports no mismatches. **Not run:** the full
suite, coverage, pip-audit, detect-secrets, CI and the inventory check.

## C25 (19 December 2026; `crd-15d/m1-inspiration-c25`)

This moves the comparison onto the selected, recorded C25 (schema 37,
projection `bca371d8-c6cb-56de-a846-c5a08bf1e119`, adapter `15b-d20-22`,
manifest `15b-manifest-18`). C25 types Aura of Protection (with Aura
Expansion), Aura of Courage, Aura of Devotion and Mindless Rage, and the
GameMaster's Heroic Inspiration award. It supersedes the sections above
where they differ, closes no row and activates nothing. The inventory
migration is `review-15d-m1/m1-c25-inventory/`.

**Probe changes** (`test_ac1_contributor_comparison.py`). They widen what a
probe reports; they do not change what it runs.
* **The Aura of Protection bonus is reported** wherever a provenance carries
  it: a save, a death save (`prepared.aura`), a creature attack's save, and
  the records of `aura_route`. An Undead Fortitude or Relentless Rage save
  nests it under `breakdown`.
* **`_save` reports `immune_to`.** These are the conditions the save would
  impose that `defense.condition_immune` keeps off. A typed Immunity acts
  where the condition is applied, not on the roll.
* **`rider`.** A case names the condition its hit applies. The result has
  changed only when that condition did not land *and* the record says it met
  an Immunity. A miss, a target killed outright, or damage changed by another
  feature (Rage's Resistance) cannot pass for the Immunity.
* **`aura_route` takes `answer`.** This is the player's answer to an offered
  question: the Relentless Rage save is never made for the player.

**Fixture changes.**
* Undead Fortitude cases 4–6 use 5 Hit Points. At 15 the bite left the Zombie
  standing, so no save was reached.
* Aura of Courage's struck allies have 40 Hit Points. Otherwise the Nightmare
  Ray killed the Wizard 3 outright.

| Row | Now (C25) | Was (C24) |
| --- | --- | --- |
| `aura_of_protection` | Cases 0, 3, 6, 7 executed, each showing the bonus (`"aura_of_protection": 1` or `[1]`). Case 2 (the dying holder's own death save) stays silent: the aura is inactive while its holder is Incapacitated | refused naming it |
| `aura_of_courage` | Executed: case 0 (`immune_to` Frightened), case 2 (Oni Nightmare Ray, no save) and case 4 (a named ally). Case 1 is silent (it imposes nothing) | refused naming it |
| `aura_of_devotion` | Executed: case 0, case 3 (Sprite bow on the holder) and case 5 (on a named ally). New case 8: an ally's non-Charmed save beside a Devotion Paladin 7 takes the bonus and does not refuse (the feared over-refusal does not occur) | refused naming it |
| `mindless_rage` | Executed: case 0 (`immune_to` Frightened) and case 2 (a Charmed rider on a raging Berserker), judged on the rider | refused naming it |
| `relentless_rage` | Case 1 executed with the named Paladin's bonus, the player answering the offered save | refused before any die |
| `undead_fortitude` | Cases 4 and 5 (Zombie, Ogre Zombie) executed with the bonus; case 6 (out of range) is plain | refused before any die |
| `heroic_inspiration` | No new case. The award is a gain, not a contributor, and is linked as evidence (`test_heroic_inspiration_award_turn.py`, `test_heroic_inspiration_award_on_published_release.py`) | award had no route |

**Controlled negatives.**
* `test_bypassing_the_inactive_aura_switch_is_reported`: it now also bypasses
  `auras.active`. Case 2 is reported as `executed`.
* `test_dropping_aura_of_devotion_is_reported`: it also drops
  `auras.IMMUNITY`. Cases 0, 3 and 5 are reported as omissions.
* `test_bypassing_the_aura_bonus_is_reported` (new): with `auras.save_bonus`
  returning none, these are reported as omissions:
  * Protection cases 0, 3, 6 and 7;
  * Relentless Rage case 1;
  * Undead Fortitude cases 4 and 5.
* `test_bypassing_the_typed_immunities_is_reported` (new): with `auras.immune`
  returning false, these are reported as omissions:
  * Courage cases 0, 2 and 4;
  * Devotion cases 0, 3 and 5;
  * Mindless Rage cases 0 and 2.
* `test_untyping_the_auras_restores_the_refusals_by_name` (new): with
  `auras.typed` returning false, every executed aura case refuses again by
  name. Execution is therefore C25's typing, not a fixture that merely stops
  refusing.

**Residual findings.**
* **Provenance gap (runtime owner).** A no-save hit met by an Immunity records
  `rider {"condition": "immune", "result": "applied"}`. It does not say whose
  Immunity. Courage and Devotion are attributed by the paired cases and the
  bypass controls.
* **Range (#211).** `auras_in_range` is the GameMaster's statement. It is not
  cross-checked against the map, and it is one list per operation.

**Evidence (focused diagnostics only).**
* The comparison matches all 89 case-bearing rows on C25.
* All six aura controls pass, as do the earlier controls re-run here.
* **Not run:** the linked inventory suite, the full suite, coverage, CI and
  the inventory check.

## M1 contributor precision (20 December 2026; `crd-15d/m1-contributors-and-repair`)

The integrated PR on `0eecdc10` (#257 merged), still on the recorded C25,
with adapter `15b-d20-25` and manifest `15b-manifest-18`. Evidence:
`review-15d-m1/m1-precision/README.md`. It supersedes the sections above
where they differ, closes no row and activates nothing. Results are focused
diagnostics, not CI, full gates, Codex review or acceptance.

**Over-holds: three of the four are narrowed.** The 18 December list named
`loathsome_limbs[7]`, `relentless_endurance[3]`, `death_burst[3]` and
`greater_magic_resistance[1]`. Each was checked against SRD 5.2.1.

| Row | Now | Source |
| --- | --- | --- |
| `greater_magic_resistance` | Only effects the source labels magical refuse (`prose_holds.MAGICAL_EFFECTS`: the Sphinx of Valor's three Roars and the copper dragons' Giggling Magic). Case 1 (a breath) is now silent, and the Rakshasa saves as usual. New case 2 (Third Roar) refuses by name; case 3 (the same Roar on an Ogre) is silent. A `magic_scan` gives each of the 97 magic-mentioning lines on save-forcing creatures a disposition, and a new labelled line fails until reviewed | monsters-A-Z.md:13797, :16154; rules-glossary.md:1062 |
| `relentless_endurance` | A character's weapon attack on an Orc passes its damage bound (`attacks._most`, doubled for Vulnerability). New case 7 (an Orc at 20 HP, Club bound 8) is silent and rolls; case 8 (3 HP) refuses by name before any die. Case 3 is relabelled applicable: it stays the fail-closed control for an unknown bound, and no production route reaches it | character-origins.md:323 |
| `death_burst` | Under character treatment a holder dies only by Massive Damage or a third death-save failure. Case 3 is now silent (it falls Unconscious). New cases 4 (Massive Damage possible) and 5 (death save with one failure) refuse by name; case 6 (no failure) is silent | monsters-A-Z.md:11315; playing-the-game.md:1215–1239 |
| `loathsome_limbs` | **Unchanged; case 7 is still an over-hold.** "15+ Slashing during that turn" needs a per-turn Slashing record for a creature that is not acting. That record is new persistence and a new event shape, outside a contributor gate. The proposed design is in the precision note | monsters-A-Z.md:17246 |

**Controls (new):**
* `test_a_precision_refusal_rolls_no_die`: (relentless_endurance, 8),
  (death_burst, 4), (death_burst, 5) and (greater_magic_resistance, 2) roll
  no die.
* `test_unbounding_the_weapon_attack_restores_the_orc_over_refusal`,
  `test_ignoring_the_treatment_restores_the_burst_over_hold`,
  `test_bypassing_the_dying_burst_guard_is_reported`.
* `test_a_new_magical_label_is_reported`,
  `test_dropping_a_magical_effect_is_reported`,
  `test_labelling_the_breath_magical_holds_it_again`.

**Delivered witnesses** (`test_prose_holds.py`, service Turns): a Rakshasa
saves against a breath (110 → 104), a character strikes an Orc it cannot
drop, and a character-treated Death Burst holder ends at 0 HP, Unconscious.

**Residual findings.**
* **Same family, not assigned here:** ordinary Magic Resistance (34
  holders) still refuses every save, and Relentless Endurance still refuses
  on a Multiattack's second operation. Each is recorded in its row's
  finding.
* **For future routes:** a character spell or magic-item route must call
  `refuse_magic_resistance`. Neither route exists today. `MAGICAL_EFFECTS` is
  a code-side hold list reviewed against the source, not a Rules Package
  fact. Executing the automatic success needs typed authority.
* The two simulated-Vulnerability Orc cases are diagnostics, because no
  typed character grant gives Vulnerability.

**Evidence (focused diagnostics only).** Two runs, 475 and 525 passed;
`mypy src/` clean (380 files). **Not run here:** the full suite, coverage,
pip-audit, CI and Codex review. The inventory links are listed in
`review-15d-m1/m1-repair-inventory/README.md`.

## C26 combat styles (22 December 2026; `crd-15d/m1-combat-styles`)

The comparison now runs on the selected, recorded C26 (schema 38, projection
`e2a302e9-ace9-542f-93cb-ba29ed6a16ca`, adapter `15b-d20-26`, manifest
`15b-manifest-19`; base `ee8e56a7`). C26 types Loathsome Limbs and the four
Fighting Style feats. This section supersedes the ones above where they
differ, closes no row and activates nothing. Whether a guarded row closes on
C26 is the Owner's decision. The inventory coordination note is
`.claude-pr/m1-styles-scratch/ac1.md`. Results are focused diagnostics, not
CI, full gates, Codex review or acceptance.

**Probe changes** (`test_ac1_contributor_comparison.py`):
* **Conditions.** A condition may be `[condition, level]` (Exhaustion), and
  creatures take `conditions` too.
* **Creature state.** A creature may carry `slashing`
  (`[turn instance, Slashing taken]`) and `spent` (usage counters).
* **`_dying`** keeps the character's other conditions. `_death_save`
  reports `exhaustion`.
* **`feat_source`** names the feature a feat was taken through (a Fighting
  Style feature).
* **`_weapon_attack`** takes `faces` (the damage dice), `two_handed`, and
  `extra` with `other_hand`: Light's extra attack, both weapons held.
* **New `end_turn` probe.** A wolf's turn (instance 9) ends through the
  adapter, with the subject read by the Turn. It reports the record's
  modifiers and the creatures it creates.

**Source scan.** A new `attack_outcomes` scan covers the target's Armor
Class and the damage dealt. It added 11 hits, each with a disposition:
* `feats.md:95`, `:101` and `:107` get new rows.
* `classes.md:2210`, `:3535`, `:6416` and `:7668` take `-spellcasting`.
* The base-AC lines (`classes.md:260`, `:5072`, `:8572`) get
  `base_armor_class`, an evidence row for the AC2 base Armor Class tests.
* **Rage Damage (`classes.md:244`)** was missing from the catalogue. It was
  already executed, so no claim reopens. It is now the `rage_damage` row.

| Row | Now (C26) | Was (C25) |
| --- | --- | --- |
| `loathsome_limbs` | Cases 0–7 keep their positions and are now executed: Slashing is tallied for its turn (`turn_slashing`) on the damage seam and the Longsword route. Case 4 (10 Slashing at the maximum) is relabelled **applicable**, because it now counts toward 15. Case 7's recorded over-hold is lifted. New end-of-turn cases 8–13 use source boundaries (`monsters-A-Z.md:17246`; Bloodied, `rules-glossary.md:269`). Case 8 severs at 15 Slashing and 47 of 94 HP (`missing_limbs` 1, 3 uses left, a Troll Limb created). Cases 9–12 are silent: 14 Slashing, 48 HP (not Bloodied), an earlier turn's tally, and 4/Day spent. Case 13 (Exhaustion 5 from elsewhere) still severs and does not kill: this is the runtime's reading, Regeneration's "dies only if" over Exhaustion's death (`troll_limbs` docstring). It is unreachable in play | guarded (held before any die), over-hold on case 7 |
| `archery` | Case 0 (a Wizard citing Archery to its class) still refuses by name. That is now a **sheet boundary**, an illegal pick, not a guarded gap. New case 2: a Fighter 1 holding it through its Fighting Style shows `"archery": 2` on a Shortbow. Case 3 (the same Fighter's Club) is silent | refused by name (untyped) |
| `defense` (new) | A Fighter in Chain Mail is attacked against AC with `"defense": 1`. Unarmored it is silent | no row |
| `great_weapon_fighting` (new) | A Greatsword with faces 1, 2 shows `"damage_counted": [3, 3]`. A two-handed Longsword with face 2 shows `[3]`. The one-handed Longsword is silent | no row |
| `two_weapon_fighting` (new) | Light's extra attack with a Dagger adds +2 Dex (`"rolled": 5` from face 3). An ordinary Dagger attack is silent | no row |
| `rage_damage` (new) | A raging Barbarian 1's Strength attack adds +2 (`"rolled": 5` from face 4, Str −1). A raging Dexterity attack and a non-raging one are silent | no row |
| `exhaustion_d20` (new, blanket row on `rules-glossary.md:780`) | The reduction is shown as `"exhaustion": -2 × level` on: a check (−4), a cumulative save (levels 1 + 2 = −6), Initiative, a death save, the character's attack and a Troll's save. The target's Exhaustion does not change the attack (silent). Level 6 refuses by name | no row (every exhausted D20 Test refused) |

**Controlled negatives:**
* **`test_bypassing_loathsome_limbs_is_reported`** (same node, now two steps).
  * With `troll_limbs.severance` unread, the C25 hold re-arms by name on cases 0, 2, 3, 6 and 7 (the C25 expectations, kept). Case 4 and the severance (case 8) are reported as omissions.
  * With `prose_holds.refuse_limbs` also bypassed, cases 0 and 2 are omissions.
* **`test_bypassing_the_fighting_styles_is_reported`** (new). With `attacks.fighting_style` and `defense.fighting_style` bypassed:
  * these are omissions: `archery[2]`, `defense[0]`, `great_weapon_fighting[0]` and `[1]`, and `two_weapon_fighting[0]`;
  * the Wizard's illegal pick (`archery[0]`) is also reported, because the reader is what refuses it.
* **`test_bypassing_the_exhaustion_reduction_is_reported`** (new). With `d20_reduction` bypassed in `attacks`, `checks` and `saves`, all six executed routes are omissions, and the level-6 refusal is reported.

**Old hold tests switched to C26, with the C25 assertion kept as an
untyped control:**
* `test_prose_holds.py`:
  * The Troll leaves `test_a_second_hit_on_a_held_target_needs_a_later_turn`.
  * `test_two_hits_on_a_typed_troll_roll` is new.
  * `test_an_untyped_troll_still_needs_a_later_turn` is new. It patches `severance` and asserts the same "needs a later turn" refusal.
* `test_m1_contributor_turns.py::test_a_longsword_on_a_troll_and_loathsome_limbs`:
  * The three typed parameters now roll through the real pass.
  * Three `untyped-*` parameters keep the C25 outcomes: the Longsword fails closed before any die, naming Loathsome Limbs, and the Sickle rolls.

**Earlier masks checked.**
* `archery[0]` would have passed unchanged on C26 while proving nothing. Hence the legal-holder cases and the control's separate assertion.
* The old Loathsome Limbs control passed vacuously on C26, because `refuse_limbs` is no longer reached. Hence step one.
* A one-handed Longsword with face 1 read as executed only because the damage was absorbed. The case uses face 2.

**Residual.**
* No row closes here.
* Exhaustion has no delivered-Turn witness.
* No creature-attack AC1 case shows Defense. Its route is witnessed in `test_fighting_style_play.py`.
* `rage_damage` has no bypass control of its own.

**Evidence (focused diagnostics only).** One process ran:
* the comparison module, whole;
* five `test_prose_holds.py` nodes;
* the six Longsword Turn parameters.

The result was 260 passed and 2 failed. The failures were an evidence path and case 13's reviewed outcome. Both were corrected and the three Loathsome Limbs nodes rerun: 3 passed.

**Not run:** the full suite, coverage, mypy, the inventory check, CI and Codex review.

## M1 playability batch (22 December 2026; `crd-15d/m1-playability-evidence`)

Base `4625fc4f` (#259 merged), on the selected C26 (projection
`e2a302e9-…`), with the runtime peer's uncommitted engine changes in the
shared tree (`attacks.py`, `defense.py`, `saves.py`, `orc.py`,
`service.py`, `mastery_legality.py`, `fighting_style.py`, `encounters.py`,
`order_roles.py`). Evidence: `review-15d-m1/m1-ac/README.md`. This section
supersedes the ones above where they differ, closes no row and activates
nothing. Results are focused diagnostics, not CI, full gates, Codex review or
acceptance.

### Coverage statement (what the comparison can and cannot catch)

This answers the M1 item "AC1 recurrence protection" (playability doc, M1
outstanding item 3). It replaces "Limits" above where they differ.

**Source side: 8 scans, 359 reviewed hits** (228 to rows, 131 to reasons). A
new hit, or a reviewed hit the scan no longer finds, fails
`test_every_source_hit_has_a_reviewed_disposition`.

| Scan | Files and sections | What it matches |
| --- | --- | --- |
| `character`, `character_rolls`, `fixed_increases`, `attack_outcomes`, `weapon_mastery` | `classes.md`, `feats.md` and `character-origins.md`, every line | Phrase families: saves and D20 Tests; 0 Hit Points; turn start; resistance and halving; checks, attacks, Initiative, falls and damage taken; fixed score increases; AC and damage dice; mastery properties (new) |
| `creature_traits` | `monsters-A-Z.md` and `animals.md`, **Traits** entries | Saves; 0 HP and death; turn start and end; resistance, regaining and damage thresholds |
| `creature_reactions` (new) | the same two files, **Reactions** entries | **Every entry (22)**, whatever its wording. A first phrase filter missed Protective Magic's *Shield* and Split, so it was dropped |
| `creature_defense_lines` (new) | the same two files: every Resistances, Immunities and Vulnerabilities line | **By complement, not by phrase.** Any line holding anything but a plain list of the 13 damage types and 15 conditions is a hit, so new qualifying wording cannot slip past (`test_a_new_qualified_defense_line_is_reported`) |

**Typed parity.** Each grouped creature row also requires that the selected
binding types every scanned member. This now includes Legendary Resistance
(32 = 32, `typed_entries`; the "entry names vary" limit was wrong) and the
four conditional defenses (`test_every_conditional_defense_line_is_typed`).

**Runtime side.** There are 108 rows, 101 with cases, giving 410 probes over
22 probe kinds. A probe is classified by the row's own names and by whether
the result changed, never by a runtime list.

**What it cannot catch:**
* **Character prose that avoids every pattern.** The phrase scan's recall is
  unmeasured. Its misses so far were found late: Halfling Luck, Stroke of
  Luck, Uncanny Dodge, Rage Damage (C26) and, here, Weapon Mastery.
* **Creature Traits wording outside the four families.** Traits are not
  matched for attack-roll or AC wording.
* **Unscanned creature sections.** These are Actions, Bonus Actions and
  Legendary Actions.
  * A creature's own action reaches play only through its executed entries,
    which the roster and the creature-attack tests govern.
  * A Legendary or Bonus Action that changes *another* roller's numbers would
    be missed.
* **Plain defense lists.** These are read as typed facts and are not compared
  clause by clause. The comparison checks only that non-plain lines are typed
  and read.
* **Blanket coverage only.** Spells, magic items and `equipment.md` are not
  scanned. They are covered by the blanket rows: an active effect or magic item
  refuses on saves.
* **Classification.** An applicable `silent` result on an optional choice means
  "never offered". Only the row's review says it should have been.
* **Not compared here.** Initiative and the Invisible Stalker's standing
  condition belong to the profile peer.

### Newly changed combat behaviors, compared

| Row | Cases (new) | Source |
| --- | --- | --- |
| `legendary_resistance` | Case 1: a DC 2 save that no face fails is silent and rolls. Case 2: the same save Paralyzed (an automatic failure) refuses by name. Case 0 keeps its refusal | monsters-A-Z.md:75; playing-the-game.md:393 |
| `relentless_endurance` | New `orc_multiattack` probe: a Brown Bear's Bite then Claw in one service Turn on a non-acting Orc. Case 9 (40 HP) is silent and rolls. Case 10 (25 HP) refuses by name. The stale "a second operation needs a later turn whatever the bounds" is removed | character-origins.md:323 |
| `weapon_mastery_choice` (new) | The new `masteries` knob sets the chosen kinds exactly. Refused by name: a Fighter's Club and a Barbarian's Handaxe that the open pick could cover. Silent: a covered Dagger, a complete choice, and a Barbarian's Longbow (Melee kinds only) | classes.md:4729, :264 |
| `conditional_creature_defense` (new) | Refused by name: Half-Dragon Fire, and Charmed on the Vampire Familiar. Silent: Half-Dragon Slashing, a Club on the Archmage and on the Familiar (both refused before this change), Prone, and a Club on the Rakshasa. The Archmage Club spends Protective Magic's uses; case 11 shows its mask. **Over-holds, recorded with an owner:** the Archmage's Charmed with no Mind Blank in effect, and the Rakshasa's Piercing from a wielder not under Bless or from no weapon | monsters-A-Z.md:8955, :10877, :13787, :17503 |
| `improved_critical` | Silent: a wolf's Bite on a Champion 3, and a Champion 3's save | classes.md:4793 |
| `archery` | Paladin 2 and Ranger 2 Longbow shots through their own style feature show `"archery": 2`. A Paladin's Club is silent | feats.md:89 |
| `defense` | Sibling route: Defense taken through a Fighter 4's Ability Score Improvement shows `"defense": 1`. The same pick on a Cleric 4, who has no Fighting Style feature, refuses by name (a sheet boundary, as `archery[0]`) | feats.md:95, :87; classes.md:288 |

**Mastery scan dispositions.** The 11 hits divide as follows:
* 7 go to `weapon_mastery_choice`;
* Tactical Master (`classes.md:4767`) is `-optional_activation`. It is not
  offered (M2 Fighter execution), and today every Fighter 9 attack refuses on
  the Champion's Improved Critical first;
* 3 Long Rest swaps take the new reason `-choice_swap`.

### Newly found contributors (reopened claims)

The new `creature_reactions` scan found creature Reactions with no runtime
name. These are **unoffered options**: the GameMaster's source-given choice
is foreclosed and the delivered result is always the "Reaction not used"
branch. They are not wrong numbers on that branch, though that branch is also
the player-favorable one. Both are witnessed on the `weapon_attack` seam,
not in a delivered Turn.

**`protective_magic` (guarded; recheck, 22 December).** The combat peer added
a scoped guard. `damage.preflight` calls `prose_holds.refuse_hit_reaction`
on an attack roll's hit against the Lich, the Mage or the Archmage
(`HIT_REACTIONS`; `monsters-A-Z.md`:10715, :10817, :10912; *Shield*,
`spells.md`:4913).
* **Refused by name before any die** (cases 0–2): the Archmage with no uses
  recorded, the Mage with one of 3 left, and the Lich.
* **Silent where no Reaction can answer**, each showing the damage dealt:
  * all three uses spent (case 3);
  * the Archmage Incapacitated (case 4);
  * damage with no attack roll (case 5).
* **Underlying defense stays inspectable.** `conditional_creature_defense[2]`
  now spends the Archmage's uses, so its Club still shows that the Charmed
  Immunity changes no damage. New case 11 records the mask (`refused_other`,
  masked by Protective Magic) with the Reaction available.
* **Control.** `test_bypassing_the_protective_magic_guard_is_reported`
  empties `HIT_REACTIONS`. Cases 0 and 1 become omissions, cases 3–5 are
  unchanged, and case 11's mask is reported as lifted.
* **Not claimed.** The hold covers any hit, not only one within *Shield*'s
  +5 margin. Counterspell, the other half of the entry, needs a spell route
  (M3).

**`creature_attack_reaction`** (13 holders), **open in M1**:
* **(a) AC added after a hit: witnessed.** This covers Parry ×7, Riposte and
  Whirlwind of Sand.
  * Case 0: a Club totalling 18 against a Knight's AC 18 lands its damage.
    Parry (+2) could have made it miss.
  * Case 1, a total of 20, is silent: Parry cannot change that hit.
* **(b) Not witnessed.** These are other shapes:
  * Redirect Attack changes the target;
  * Reflexive Antennae is a consequence on a hit;
  * Protection protects a bystander, the amulet wearer;
  * Deflect Missile reduces ranged damage.

**`split`.** A Club that Bloodies the Ochre Jelly deals its damage, and
nothing divides the jelly. On the Black Pudding, Corrosive Form masks it,
because its weapon hits already refuse.

**`burst_of_ingenuity`.** The Sphinx of Wonder may add 2 to a check or save
within 30 feet. It is not probed and is recorded as a presumed omission.

**Other Reactions.** Unnerving Gaze is `-forces_target_save`; Shriek and
Pursuit are `-other_family`.

**Classification (no Owner tradeoff needed).** `creature_attack_reaction`,
`split` and `burst_of_ingenuity` are pre-existing gaps and stay **open in
M1**. Under #231, a newly discovered contributor reopens the affected claims
until resolved (AC1). M1 needs a witnessed correct result or a precise,
tested refusal before any incorrect result or mutation. Each row carries its
`#231 M1` owner and seam. The recorded `silent` expectation flips visibly
when a guard or decision route lands. None were fixed here: there were no
engine edits in this session.

### Controlled negatives (new)

* `test_bypassing_legendary_resistance_is_reported`: the save override is
  unread, and cases 0 and 2 are reported as omissions.
* `test_bypassing_the_conditional_defenses_is_reported`: the conditional fact
  is unread. Cases 0 and 4 are reported as omissions, and the three over-holds
  change, also reported.
* `test_bypassing_the_unmade_mastery_guard_is_reported`: cases 0 and 4 are
  reported as omissions.
* `test_unsumming_the_orc_bounds_is_reported`: with a zero bound, case 10 is
  an omission. With an unknown bound, case 9 refuses again, an over-refusal.
* `test_bypassing_the_fighting_styles_is_reported` now also requires the
  Paladin, Ranger and ASI cases.
* `test_a_new_qualified_defense_line_is_reported`.

**Legendary Resistance narrowing, checked.** `saves.prepare` adds Exhaustion
and Aura of Protection before it judges whether a face can fail. `saves.roll`
rolls the prepared expression unchanged, and no `src/` caller alters a
prepared save's modifier. A Bane-like die penalty would arrive as an active
effect, which `refuse_contributors` already refuses.

**ASI route (recheck).** `grants.fighting_style` now reads
`fighting_style.through_feat_choice_rests_on`. `defense[2]` (a Fighter 4's
Ability Score Improvement) now also shows the new provenance:
`source:classes.fighter.ability_score_improvement` and
`source:classes.fighter.fighting_style`. `defense[3]` (a Cleric 4) still
refuses naming `feats.defense`.

**Evidence (focused diagnostics only).** The final run passed the whole
comparison module in one process on the settled files (see the README for
the count and hashes). Black and Ruff are clean on the test file. The
catalogue now holds 359 hits (228 to rows, 131 to reasons) and 108 rows, 101
with cases, giving 410 probes.

**Not run:** the full suite, coverage, mypy, the inventory check, CI and Codex
review.

## M1 creature Reactions (23 December 2026; `crd-15d/m1-creature-reactions`)

Base `51525934`, uncommitted, with the peers' uncommitted engine work in the
shared tree: `hit_reactions.py` (m1-hit), `split.py` (m1-split), the
Marilith's Reactive (`taken_in_turn`, m1-reactive), `burst.py` (m1-burst) and
the v50 GameMaster contract (m1-contract). Evidence:
`review-15d-m1/m1-reactac/README.md`. This section supersedes "Newly found
contributors" above for these rows. It closes no row and activates nothing.
Results are focused diagnostics, not CI, full gates, Codex review or
acceptance.

### Source membership

* **New scan `creature_reaction_economy`.** It reads every **Traits** entry
  that names a Reaction. It finds exactly two: the Marilith's Reactive
  (`monsters-A-Z.md`:11143) and the Hydra's Reactive Heads (:9765). Neither
  had a disposition before, because no earlier scan read Reaction economy.
  Each now has its own row (`reactive`, `reactive_heads`).
* **Members are probed.** Rows marked `members_probed` must have an
  applicable case for every holder the scan finds. The holder's stat block
  is placed from the source by `_stat_blocks`, so the runtime tables are
  never read (`test_every_member_of_a_reaction_row_is_probed`). This covers
  `creature_attack_reaction` (13 holders), `split` (2), `protective_magic`
  (3), `burst_of_ingenuity`, `reactive` and `reactive_heads`. The negative
  control drops the Rust Monster's cases and the check names it.

### Rows (each stays open; guarded unless noted)

| Row | Cases | What the comparison now sees |
| --- | --- | --- |
| `creature_attack_reaction` | 34: 17 applicable, 17 inapplicable | **Guarded** (was silent). All six own shapes refuse by name before any die: Parry ×7, Riposte, Whirlwind of Sand, Redirect Attack, Reflexive Antennae and Deflect Missile, each pinned by `shows`. **Protection** (the bystander) refuses through the service, named or unstated, attributed by removal. Inapplicable: a ranged shot at Parry or Riposte, a melee hit on Deflect Missile, a spent Recharge or Reaction, an Incapacitated holder, an empty list, a breath (no attack roll), the guardian itself. **Masks kept:** Redirect Attack's sight exclusions are masked on the route by its own sight rule (`refused_other`), and their underlying observation is a seam case. With both live, Bound refuses before Protection (`refused_other`). **Over-hold:** case 1 (a total Parry cannot turn) refuses, because the refusal precedes the die |
| `reactive` (new) | 9 | **Guarded.** A Marilith spent on an earlier or unrecorded turn, or holding a Ready, refuses its Opportunity Attack offer (attributed to Reactive by removal), and its Parry holds. Spent this turn, it is passed over and the hit lands. Unspent, it is offered. An ordinary creature's spent Reaction is passed over (control) |
| `reactive_heads` (new) | 4 | **Guarded** (a peer guard landed during this batch, `reactions.EXTRA_OPPORTUNITY`). The first run of this probe found the omission: a Hydra whose one Reaction is recorded spent was passed over silently, although Reactive Heads gives it an extra Opportunity-Attack-only Reaction per head beyond one. It now refuses the offer before any die, attributed by removal. Silent: unspent (offered) and Incapacitated. Over-hold: no state records its heads |
| `split` | 10 | **Guarded** (was silent). A Club that could Bloody the jelly, Slashing at full Hit Points, and Lightning on the Black Pudding all refuse by name. The pudding's weapon hit stays masked by Corrosive Form, and the Lightning save effect is its underlying observation. Inapplicable: a bound that cannot Bloody, a spent Reaction, under 10 HP, Incapacitated, and Acid on the pudding (the Immunity changes it, not Split) |
| `burst_of_ingenuity` | 13 (was `not_probed`) | **Guarded**, through the service with the sphinx stored and unnamed. Refused, attributed by removal: a named check, an unstated check (asked), a bystander's save, the sphinx's own save, its own Initiative as combat starts, and a start beside it when named. Silent: stated empty (check and start), both uses spent (check, own save, own Initiative), Incapacitated, and an attack beside it. **A fresh Sphinx of Wonder cannot start a delivered encounter** until both uses are recorded spent, which bears on the 336-profile M1 exit |
| `damage_side_effects` | unchanged | The Bound probe now keeps Protection's entry out, so its attack-roll cases still measure Bound (see the dependency below) |

### Controlled negatives (new)

Each bypass asserts that exactly the expected cases change:
* `test_bypassing_the_own_hit_reactions_is_reported` (`OWN` emptied): every
  own-shape applicable case becomes an omission and case 1's over-hold is
  lifted. The Marilith's Parry cases on `reactive` follow.
* `test_bypassing_protection_is_reported` (`BYSTANDER` emptied): Protection's
  applicable cases become omissions. Bound's row is unchanged.
* `test_bypassing_reactive_is_reported` (`EVERY_TURN` emptied): every
  applicable `reactive` case becomes an omission.
* `test_bypassing_reactive_heads_is_reported` (`EXTRA_OPPORTUNITY`
  emptied): the spent Hydra cases become omissions again. `reactive` is
  unchanged.
* `test_bypassing_split_is_reported`: cases 0 and 8 become omissions. Case
  1 lands on the jelly's Slashing Immunity and reads `executed`, which is
  still reported.
* `test_bypassing_burst_is_reported` (`TEMPLATES` emptied): every applicable
  case becomes an omission.
* `test_bypassing_shared_damage_is_reported` keeps its six omissions
  unchanged.
* **No die.** `test_a_precision_refusal_rolls_no_die` gains nine
  adapter-route cases: the four non-Parry own shapes and two Parry cases,
  the Marilith's Parry, and two Split cases.

### Found and surfaced (not fixed: outside these files)

1. **Hydra Reactive Heads** was silently omitted at
   `reactions.opportunity_triggers`. A peer's guard closed that during this
   batch, and the row records the guarded result.
2. **Protection depends on Bound's table.** The service finds a stored
   guardian only through `prose_holds.SHARED_DAMAGE` (`service.py`
   `_shared_holders`). Removing or executing Bound's entry would silence
   Protection's story-wide discovery.
3. **Pre-die over-holds** remain: Parry and its kin, Protective Magic,
   Reactive, Reactive Heads and Split. Executing any of them needs a typed
   GameMaster Reaction decision route.
4. **Burst blocks a fresh sphinx's own Initiative** in a delivered
   encounter (`burst_of_ingenuity[9]`). This is a precise refusal, not the
   printed result, for one of the 336 profiles.

**Counts.** There are 9 scans and 361 reviewed hits (230 to rows, 131 to
reasons). There are 110 rows, 104 with cases, giving 477 probes over 25
probe kinds. The new probe kinds are `hit_reaction_seam`, `opportunity` and
`burst`.

## C27 Reaction choices (24 December 2026; `crd-15d/m1-reaction-choices`)

Base `08ffd5e7` (#261 merged), uncommitted, with the peers' uncommitted
Reaction-choice seam in the shared tree. Binding: C27 (schema 39, projection
`25e1654b-2db5-5d8a-b340-f0a060407f29`), adapter `15b-d20-29`, manifest
`15b-manifest-21`. C27 was approved by Codex under the Owner's standing
delegation; it is not a personal Owner approval. Evidence:
`review-15d-m1/m1-choice-ac1/README.md`. This section supersedes the rows
above for `creature_attack_reaction`, `reactive` and `burst_of_ingenuity`.
It closes no row and activates nothing.

**Status: focused diagnostics only.** On the recorded, selected C27 every
case of the four Reaction rows matched, and the AC1 file passed. These are
not CI, full gates, Codex review or acceptance; see the README for details.

### What the comparison expects on C27

| Row | Executes (take, decline, or a pause for the player) | Retained holds (refused before any die) |
| --- | --- | --- |
| `creature_attack_reaction` | Parry ×7: the GameMaster is asked after the d20 and before any damage die, only where the bonus can turn the hit. Covered answers: take (a miss), decline and inapplicable (no weapon held). Each case's face comes from the source AC and bonus. Each `shows` pins the source-printed bonus and the raised AC. Nothing is asked for a hit the bonus cannot turn (case 1; the C26 pre-die over-hold is lifted), a natural 20 (34), or a miss (35) | Riposte, Whirlwind of Sand, Redirect Attack, Reflexive Antennae, Deflect Missile and Protection |
| `reactive` | A Reaction spent on an earlier turn is renewed by C27's typed allowance. Its Opportunity Attack is offered (an offer to a spent creature is recorded as a change, since the general rule offers none). Its Parry is asked. With a Ready held, the Opportunity Attack is offered and a take keeps the Ready (`coordination.react`) | A record naming no turn |
| `burst_of_ingenuity` | With production wiring (sequences on) and a scripted `decide_reaction`, the GameMaster takes or declines on a check, on a bystander's save and on the sphinx's own save. The Sojourner's familiar in the sphinx's form pauses the Turn for the player (case 13) | Initiative (start and join; its total reads no bonus yet), an unstated range, unrecorded uses and sequences off. In the runtime, but not probed here: contests, death and fall saves, and two holders on one roll |

**Initiative Burst is guarded, not playable.** A Sphinx of Wonder with a use
left still cannot start a delivered encounter. This bears on the 336-profile
M1 exit.

### Detection independent of the runtime

Membership and expectations come from the source scan and the catalogue,
never from `hit_reactions.OWN`, `burst.TEMPLATES`, `EVERY_TURN` or the C27
facts. The bypass tests cover each layer:

* **The name tables.** Emptying `OWN` makes every own-shape case an
  omission, the executed Parry cases included.
* **The typed responses.** `test_untyping_the_reaction_responses_restores_the_holds`
  makes `reaction_choices.executable` return nothing. Every expected take,
  decline or pause is then reported as refused. The pre-die Parry over-hold
  also returns, and is reported for cases 1, 34 and 35.
* **Reactive.** `test_untyping_reactive_restores_the_holds` removes the typed
  allowance alone. The two renewals and the kept Ready are then reported as
  refused.
  `test_bypassing_reactive_is_reported` removes both the allowance and the
  name, and every applicable case becomes an omission.

The precision no-die list now holds only the retained holds.

## C27 Reaction resolution (25 December 2026; `crd-15d/m1-reaction-resolution`)

Base `87864fde` (#262 merged), uncommitted, with the peers' uncommitted
Reaction-resolution engine in the shared tree. The binding is still C27, and
no new release is minted. The runtime reads adapter `15b-d20-30` and manifest
`15b-manifest-22` from `capability.py`. This section supersedes the C27
section above for `burst_of_ingenuity`. It closes no row and activates
nothing. All results are focused diagnostics only. They are not CI, full
gates, Codex review or acceptance.

### Rules read (SRD 5.2.1)

* Burst (`monsters-A-Z.md`:15976) answers "an ability check or a saving
  throw". A contest's check is an ability check. Initiative is a Dexterity
  check (`playing-the-game.md`:891).
* A shared Initiative roll gives "each member of the group ... the same
  Initiative" (:891). A take on one member's roll therefore moves every
  member's entry.
* SRD 5.2.1 has no same-name rule for creature traits. "Combining Spell
  Effects" (`spells.md`:252) covers spells only. Two sphinxes' takes add +4.
* "When you take a Reaction, you can't take another one until the start of
  your next turn" (`playing-the-game.md`:695). A holder may take Burst
  before its own turn starts later in the same Turn.

None of these is ambiguous, so no Owner tradeoff is flagged.

### What the comparison expects now

All probes run through `RpgAdjudicationPassService` with production wiring
(sequences on). Each GameMaster answer is scripted through the forced
`decide_reaction`. A take is pinned by the total its consumer reads: the
check's total, each Initiative entry, or the contest side. That total is
compared against a declined run (`moved`). So a record that states +2 while
the order or the comparison ignores it fails the comparison.

| Executes (case) | Precise refusal before any die (case) |
| --- | --- |
| Its own Initiative, taken and declined (17, 18) | Range unstated: its own Initiative beside another roller (9), a check (1) |
| Another's Initiative, per roller (19) | One `auras_in_range` naming for several rollers: a start (11), a contest (27) |
| A shared roll answered through its second member, +2 on both entries (21) | A second holder with unrecorded uses holds the whole roll (30); unrecorded uses (14) |
| A wolf joining beside it (22), and its own join (24) | Sequences off (15) |
| A contest side, per roller (25) | **Retained hold:** a dying character's turn-start death save (31) |
| Two holders on one check, +4 (28); a second Incapacitated, +2 (29) | |
| A check taken before the holder's own turn starts later in the same Turn (34; pair 35 without it). The earlier hold on that shape is lifted | |

Inapplicable controls stay silent:
* both uses spent on per-roller Initiative (20);
* the joining sphinx's Reaction already spent in the fight (23);
* a contest stated empty (26);
* a death save stated empty (32);
* the earlier spent, Incapacitated, empty and attack cases.

Case 33 (its own Initiative, then the same Turn begins its own turn) is
masked by the general rule that a turn edge after a start comes in a later
Turn, before any Burst question.

**Limit: `moved` is a sum.** It is taken over every total of the Turn's
records. Cases 19, 22 and 25 therefore show that the takes added 2, but not
which roller's total moved. The notes give the expected roller, and the
per-roller placement is proven in `test_initiative_burst.py` and
`test_burst_contests.py`.

The contest cases bind the S1 contest authority in memory, as the contest's
own tests do (`test_contests.s1_index`). They are the only probes here that
do so. The sphinx is on the selected C27.

### Controlled negatives (new or widened)

* `test_bypassing_burst_is_reported` (`burst.TEMPLATES` emptied): every
  applicable case without a stated per-roller range becomes an omission. A
  case that states `reaction_coverage` for the sphinx is refused by the
  range's own check instead ("cannot answer"). That is reported and is not
  silent. The masked case 33 is unchanged.
* `test_untyping_the_reaction_responses_restores_the_holds` now includes the
  new executed cases. Each is reported refused by name.
* `test_narrowing_the_answerable_operations_restores_the_holds`: with
  `contest`, `start_encounter` and `join_encounter` removed from
  `service._ANSWERABLE`, exactly the contest and Initiative takes and
  declines are reported refused.
* `test_a_total_that_ignores_the_take_is_reported`: with each Initiative die's
  bonus zeroed, the record still states the take. Every Initiative take then
  fails on its `moved` value, even though its outcome class stays `executed`.
  With a contest die's bonus zeroed, the sequence's own replay check raises
  (`not reproduced`) and the Turn fails closed.
* `test_a_burst_refusal_rolls_no_die`: no die is drawn before any expected
  Burst refusal that runs with sequences on.
* Removal attribution drops the stated per-roller range along with the
  template, so a per-roller refusal is attributed to Burst.

### Proven elsewhere, not probed here

* **Parry across a renewing turn start.** In one delivery, the holder's own
  `begin_turn` falls between two attacks. The Knight is asked once in each
  legal window, and both answers commit (`reactions.renew_in_run`,
  `post_roll_spent`). This is proven on delivered Turns in
  `test_parry_window_turns.py`, which the `creature_attack_reaction` row now
  cites. Its probes run one attack each, so no case moved.
* **A sphinx entering as a newcomer** takes Burst on its own entry
  Initiative on a delivered Turn (`test_initiative_burst_turn.py`). The
  probes here use a stored sphinx through the service.

### Not moved

* **Fall saves** (`burst.fall`) stay held and are not probed here.
* **The 336-profile Initiative exit** belongs to the playability document.
  This section shows only that a Sphinx of Wonder with a use left can now
  start, or join, an encounter through the service.

**Evidence.** `test_ac1_contributor_comparison.py`: 306 passed, through
`scripts/run_focused_tests.py` (focused diagnostics only). Black and Ruff
are clean on the file. The runtime files it depends on were byte-identical
before and after the run.

## C27 Reaction coverage (25 December 2026; `crd-15d/m1-reaction-coverage`)

Base `fa3aab04` (#263 merged), uncommitted, with the peers' uncommitted
coverage changes in the shared tree. The binding is still C27. The runtime
reads adapter `15b-d20-31` and manifest `15b-manifest-23` from
`capability.py`. This section supersedes the "C27 Reaction resolution"
section for `burst_of_ingenuity`, and the earlier `split` text in the M1
playability batch section. It also records the row text corrected for
`creature_attack_reaction` (Protection), `protective_magic`,
`start_turn_bystander_auras` and `aura_of_authority`. It closes no row and
activates nothing.
All results are focused diagnostics only. They are not CI, full gates,
Codex review or acceptance.

### Rules read (SRD 5.2.1, read for this section)

* Burst (`monsters-A-Z.md`:15976) answers when "the sphinx or another
  creature within 30 feet makes an ability check or a saving throw".
* The `initiative` operation is "a Dexterity check"
  (`playing-the-game.md`:891).
* First aid is "a successful DC 10 Wisdom (Medicine) check" (:1243, and
  :1203 for knocking out).
* A Death Saving Throw is a saving throw (:1231). "When you roll a 1 on
  the d20 ... two failures. If you roll a 20 on the d20, you regain 1 Hit
  Point" (:1237), so the naturals read the face. The +2 counts toward "10
  or higher" (:1233).

None of this is ambiguous, so no Owner tradeoff is flagged.

**ADR text.** ADR-015b's 15b-53 amends only contests and the start and
join of Initiative, at `-22`/`-30`. The three routes above are covered by
the proposed amendment 15b-54, which awaits Codex review and Owner
acceptance.

### Burst: what moved

| Case | Before | Now |
| --- | --- | --- |
| 31: a dying Fighter's turn-start death save, the sphinx named, taken | retained hold before any die | executed: asked after the d20, `"moved": 2` against a declined run |
| 36 (new): the same, declined | not probed | executed: asked by name, `"reactions": [null]` |
| 37 (new): the `initiative` operation alone, taken | not probed (held in the runtime) | executed: `"moved": 2` |
| 39 (new): first aid (`stabilize`) on a dying wolf, taken | not probed (held in the runtime) | executed: `"moved": 2` |
| 32, 38, 40: the same three stated empty | 32 silent | silent: nothing asked |

The service admits these operations only while their certificates govern
the Reaction-answer rules (`service._ANSWERABLE_ONCE_CERTIFIED`, read
against `capability._ANSWERING_OPERATIONS`). The probe adds two routes to
`_burst`: `initiative_check` and `first_aid`. Neither name ends in
"initiative", so neither is read as an encounter start.

**Retained Burst holds:**

* falls (`burst.fall`), including Relentless Rage's save, not probed here;
* a GameMaster Burst in a Turn whose move triggers a Reaction, not probed
  here.

### Controlled negatives (`test_ac1_burst_turn_rolls.py`, new)

* `test_narrowing_the_certified_operations_restores_the_holds`: with
  `service._ANSWERABLE_ONCE_CERTIFIED` emptied, exactly cases 31, 36, 37 and
  39 are reported, each with "expected executed, observed refused_naming".
  The stated-empty pairs and every other case are unchanged. The control
  narrows the service map, not `_ANSWERING_OPERATIONS`. Narrowing the
  capability set would move the pins, so the refusal would come from the
  certificate, not the hold.
* `test_a_restored_hold_comes_before_any_die` (31, 37, 39): the restored
  hold draws no die from the refused Turn.
* `test_a_total_that_ignores_the_take_is_reported`:
  * the death save, with `lifecycle.request`'s `bonus` zeroed: case 31 is
    reported as not showing `"moved"`, though its outcome class stays
    `executed`. This is the silent wrong outcome before `lifecycle.roll`
    read the take;
  * `checks.request` zeroed: the same for cases 37 and 39.
* The existing `test_bypassing_burst_is_reported` (`burst.TEMPLATES`
  emptied) now also reports the new applicable cases as omissions.
  `test_a_burst_refusal_rolls_no_die` no longer parametrizes case 31.

### Split: the resolution backstop

`split.after_damage` checks the damage each creature-damage route rolled,
before anything is written. It covers a weapon hit and its Graze, a creature
attack and a save effect.

* `test_either_split_guard_alone_keeps_every_case` (new): with either
  `before_damage` or `after_damage` passed over, `compare("split")` is
  unchanged. Each guard alone catches every case here.
* `test_bypassing_split_is_reported` now removes both guards. Only then do
  cases 0 and 8 become omissions, and case 1 still reads `executed` on the
  jelly's Slashing Immunity.

An addend that beats the bound is not probed here. It is witnessed per route
in `test_m1_split_backstop.py` and, on a delivered Turn, in
`test_split_backstop_on_published_release.py`. Both are now in the row's
evidence.

### Row text corrected to the tree (no case moved)

* **Protection** (`creature_attack_reaction`). The service now finds a
  stored guardian through `prose_holds.SHARED_DAMAGE` or
  `hit_reactions.BYSTANDER`, so it no longer depends on Bound's table. 5 ft
  is still approximated by 60 ft. The map never lifts a hold: a short-lived
  map-based lift was withdrawn because C27 types no Protection reach.
  `hit_reactions.refuse` takes no map, so a named guardian 5–60 ft away
  stays held.
* **Protective Magic.** Only a recorded condition rules it out. A projected
  one no longer silences it.
* **The map checks.** The production orchestrator now passes the scene's
  map (`placement`). Against it, `aura_reach.check_map`, `check_burst` and
  `check_bound` refuse before any die (`INVALID_SELECTION`, naming no
  creature) a stated range the map contradicts. This includes a `[]`
  beside an in-reach Gibbering Mouther, or an in-reach Hezrou along a line
  Total Cover does not block. An unread creature is never treated as
  beyond reach.
  * Evidence: seam and pass-level tests in `test_m1_protection_reach.py`,
    and delivered Turns for Burst in
    `tests/pipeline/orchestrator/test_m1_aura_map_turn.py` (including a
    hidden sphinx and a moved hero).
  * The probes here pass no map, so none of them is probed.
  * `[]` beside the Ghast, Sea Hag, Pit Fiend, an ally captain or
    Protection's wearer cannot be falsified by the map.

### Not probed here

These are cited in the row instead:

* a familiar on a death save;
* a creature under character treatment on a death save;
* a hidden death save;
* a familiar's question before a creature's later move (refused,
  `test_burst_turn_rolls.py`);
* the retained fall and GameMaster-after-move holds.

Delivered Turns (lane-reported, focused diagnostics; not rerun here):
* the death save and the `initiative` operation, in
  `test_burst_turn_rolls_turns.py`, including the third success going
  Stable after the recovery d4 (that test's assertion is fixed);
* first aid with a take and a decline after reload, in
  `test_burst_first_aid_turns.py`.

**Inventory.** The inventory is being rebound to `15b-d20-31` /
`15b-manifest-23` by the inventory lane. Confirm the counts below against
that rebind.

**Counts.** There are 9 scans and 361 reviewed hits (230 to rows). There are
110 rows, 104 with cases, giving 507 probes over 25 probe kinds.
`burst_of_ingenuity` has 41 cases.

## M1 integrated review (26 December 2026; `crd-15d/m1-integrated-review`)

This section describes the uncommitted tree from `cb0f884b` (#264 merged),
at `15b-manifest-24` / `15b-d20-32` on C27. The catalogue
(`ac1_contributors.json`) and the comparison test are unchanged from
`cb0f884b`. The section edits no case and closes no row. Its results are
focused diagnostics on a moving tree, not CI.

### What the comparison sees now

* **The open-increase guard** (`pipeline/rpg/open_increases.py`).
  * **What it does.** Attacks, AC, checks, saves, auras, Champion, Fiend and
    the spatial turn now read ability scores through it. While a
    background's or feat's increase is unrecorded, any roll or value that
    reads an ability the increase may raise is refused (`MISSING_STATE`)
    before any die.
  * **What it is not.** It refuses before any contributor applies, so it is
    not a contributor itself. It does change applicable cases whose probe
    character holds such a feat without recording its increase.
* **The run.** `test_ac1_contributor_comparison.py`, with the new M1
  focused files: 429 passed, 1 failed. The failure is
  `test_the_code_matches_the_reviewed_outcome[night_spirit]`.
  * **Why.** Its probe character holds Boon of the Night Spirit and records
    no increase. The feat gives "Increase one ability score of your choice by
    1" (`feats.md`:169), so the target's AC (Dexterity) and every other read
    refuse.
  * **The verdict.** The guard is correct per the SRD. The probe is
    incomplete.
  * **The same cause outside AC1:**
    * `tests/pipeline/rpg/test_c22_grant_runtime.py::test_a_weapon_attack_reads_a_night_spirit_targets_light`
      (2 cases);
    * the Shadowy Form priority-finding witness,
      `tests/pipeline/orchestrator/test_m1_priority_defenses.py::test_shadowy_form_halves_by_light_but_never_psychic_or_radiant`
      (4 cases).
* **Disclosure, the readied-door ledger and the Giant Fly.** None of these
  moves a case.
  * The comparison calls `adjudicate` directly, so it still reads the precise
    refusal. The party-facing rewording happens only in the orchestrator.
  * No contributor changed.

### Text that no longer matches the implementation (edits needed; not made here)

These are edits for the AC1 catalogue and test owner.

1. **`night_spirit` probe.** Record the Boon's +1, on an ability that changes
   no case (for example Charisma), so the row still tests Shadowy Form.
   Make the same fixture change in the two sibling tests above.
2. **New controlled negative.** One case should hold an increase-bearing
   feat with the increase unrecorded and expect `refused_naming`. Its pair
   should record the increase and expect the row's outcome. Without it,
   removing the guard is not detected.
3. **The Archmage's Charmed** (`ac1_contributors.json`:6702, and the
   `conditional_creature_defense` row in "M1 playability batch" above). The
   case calls it "an over-hold: no Mind Blank is in effect". The stat block
   casts Mind Blank "before combat" (`monsters-A-Z.md`:10900), and no
   production route records a spell effect on a creature. So an empty effect
   record cannot show that Mind Blank is absent, and the hold is the correct
   answer. Relabel the note. The outcome is unchanged.
4. **Charmed reachability.** The Sprite's Enchanting Bow
   (`monsters-A-Z.md`:16330) imposes Charmed. The case could be added to
   `conditional_creature_defense`, refused by name on the Archmage and the
   Familiar and silent on a goblin. Its evidence is
   `tests/pipeline/rpg/test_m1_combat30.py`. This is optional.
5. **`burst_of_ingenuity` finding** (`ac1_contributors.json`:6636). It
   still says first aid is "service level only". First aid is delivered,
   with a take and a decline after reload, in
   `tests/pipeline/orchestrator/test_burst_first_aid_turns.py`.

The 25 December follow-up on the `creature_attack_reaction` Protection
wording no longer applies. The catalogue no longer contains "no attack
route passes tokens".

### AC1 catalogue and test edits since made (26 December 2026, same tree)

These edits supersede "edits needed; not made here" for items 1, 2, 3 and 5,
and for the catalogue-unchanged statement at the top of this section. No
contributor, refusal or `src` file changed. No case outcome changed except
the two new cases and the Archmage's role.

1. **`night_spirit` probe.** The subject is now a Wizard 19 that takes the
   Boon through `classes.wizard.epic_boon` (the Epic Boon level). The old
   Wizard 3 had a class source with no component, and a recorded increase
   cannot bind to that (`grants._facts`). Cases 0–6 record the Boon's +1 on
   Charisma, which no case reads. The probe records it through the sheet's
   own pick path (`feat_legality.edited`, the new `increase` key of
   `_character`). Their outcomes are unchanged.
2. **Open-increase negative and its pair.**
   * Case 7 is case 0 with the increase unrecorded. It is refused by name
     before any die and shows "make the choice on the sheet first".
   * Case 8 is case 4 with the increase unrecorded. It is the nonbearing
     control: damage reads no score, so it still takes Resistance (taken 3).
   * `test_bypassing_the_open_increase_guard_is_reported` makes
     `open_increases.refuse_open_increase` a no-op. Exactly one difference
     is reported: case 7 executes.
3. **The Archmage's Charmed** (`conditional_creature_defense[6]`). The case
   is now `applicable`, and its note and the row's finding call it a correct
   hold (`monsters-A-Z.md`:10900). The outcome (`refused_naming`) is
   unchanged. `test_bypassing_the_conditional_defenses_is_reported` now
   also requires case 6 to be reported as an omission.
4. **The Sprite's Enchanting Bow case** (optional) was not added.
5. **`burst_of_ingenuity`.** The finding no longer says first aid is
   "service level only". It cites `test_burst_first_aid_turns.py` (taken and
   declined on a reloaded, delivering Turn), which is added to the row's
   evidence.

Run (focused diagnostics, `--no-cov`):
`test_ac1_contributor_comparison.py` and `test_ac1_burst_turn_rolls.py`,
315 passed. This is not CI or full-gate evidence.

The two sibling witnesses outside AC1 (`test_c22_grant_runtime.py`,
`test_m1_priority_defenses.py`) are not edited here.
`test_m1_priority_defenses.py` already builds a Wizard 19 through the shared
`_character`, so it can pass `"increase": "charisma"` with
`"feat_source": ["classes.wizard.epic_boon", "epic_boon"]`.

## M1 owner play and legality (`crd-15d/m1-owner-play-and-legality`)

Release C27, `15b-manifest-24` / `15b-d20-33`, from `08caa06a` (#265 merged).
No row closes. The PR records its CI run.

**What moved.** The new open-maximum guard (`pipeline/rpg/open_maximum.py`,
called from `damage.preflight`) refuses, before any die, damage that could
kill by a Hit Point maximum an open Constitution increase may raise
(`character-creation.md`:810; `playing-the-game.md`:1219). Like the
open-increase guard, it is not a contributor, but it changes `night_spirit`.
* **The subject.** A Wizard 19 at 7/7 Hit Points.
* **When the guard holds.** It compares the hit's most *after Resistance*
  with what the hit would need to reach the stored maximum: 7 left plus 7.
* **The Boon's +1** (`feats.md`:169) is unrecorded in cases 7–9 and recorded
  on Charisma in every other case.

The cases:
* **Case 7** (the Wolf's Bite in Dim Light, `refused_naming`). The Bite reads
  the target's AC (Dexterity), which the open increase may raise. So
  `open_increases` refuses it before any die, naming the Boon. Its critical
  most is 2d6 + 2 = 14 (`animals.md`:6918), which Resistance halves to 7.
  That cannot reach the stored maximum, so `open_maximum` does not hold it.
* **Case 8** (case 4 with the increase unrecorded, `"most": 6`, executed).
  Damage reads no ability score, and 6 cannot reach the maximum. So it still
  takes Resistance: taken 3.
* **Case 9 (new; `"most": 28`, `refused_naming`).** Resistance halves 28 to
  14, which reaches the maximum (massive damage, `playing-the-game.md`:1219).
  The unrecorded +1 may raise that maximum (`character-creation.md`:810), so
  the damage is refused before any die, naming the Boon. A most of 14 would
  take 7 and would not be held.
* **Case 10 (new).** Case 9 with the increase recorded. It is executed and
  takes 3, so the hold in case 9 comes only from the open increase.

**Controls.**
* **New: `test_bypassing_the_open_maximum_guard_is_reported`.** It makes
  `open_maximum.before_damage` a no-op. Exactly one difference is reported:
  case 9 executes.
* **`test_bypassing_the_open_increase_guard_is_reported`.** It makes
  `open_increases.refuse_open_increase` a no-op, and nothing else.
  * Exactly one difference is reported: case 7 executes. This also shows
    that `open_maximum` does not hold the Bite after Resistance.
  * Case 9 stays held, because `open_maximum` reaches the refusal through
    its own import. The control above covers it on its own.
  * Earlier, this control also bypassed `open_maximum` and expected case 9
    as a second difference. That only held while the guard read the Bite's
    most before Resistance.

**Feat qualification.** No AC1 probe reaches it: sheet legality is not on a
contributor path. The `grappler` probe, a Wizard 3, is an illegal sheet. It
tests only the play hold, and its outcome did not move.