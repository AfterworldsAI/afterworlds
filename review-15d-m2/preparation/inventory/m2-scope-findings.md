# M2 scope reconciliation: findings (CRD Issue 15d, #231)

**Status.** Planning only. This works from merged #266 (`98469ace`), with
the inventory bound to C27, adapter `15b-d20-33` and manifest
`15b-manifest-24`. M1 is not accepted; the Owner's M1 play is
planned for 29 December at the earliest. Nothing here moves a tag, changes a disposition or credits a
row.

**Reproduce.** Run
`python -B review-15d-m2/preparation/inventory/m2_inventory.py summary`.
Every number below comes from that output, the `records` command, or the
generated CSV. The rules are in [triage.json](triage.json); see the
[README](README.md).

## Evidence classes (the strongest applies)

| Class | Meaning | M2-scope rows |
| --- | --- | ---: |
| `guard` | `guarded_refusal` with linked proof whose binding and digest match the header. The tests are not run here. The guard protects play; it does not make the row playable. | 44 |
| `linked-open` | Proof is linked, but the row is `open`. That is partial evidence, with no credit. | 43 |
| `cert-input` | The row is an input to a manifest operation's certificate fingerprint. That is a dependency of bounded execution, not proof of this rule. | 278 |
| `code-mention` | The id appears as a string literal in production code. That is a lead, not execution. | 118 |
| `none` | No join found. This is a gap unless a lexical miss hides a reference. | 804 |

The total is 1,287 rows. No row is undecided: the former review queue is
resolved below. No inventory row is `playable` today (88 guarded, 5,715
open).

## Reconciliation (checked)

- All 5,803 ids (1,847 records and 3,956 components) appear exactly once.
  This is checked against the C27 oracle, whose digest equals the header's.
  No id is missing, duplicated, unknown or orphaned. Every anchor is a line
  of the pinned SRD.
- **M2 tag partition.** The partition covers all 1,960 M2-tagged rows. The
  tool enforces that every M2-tagged row has one of these deltas:

  | Delta | Rows |
  | --- | ---: |
  | `in` | 1,158 |
  | `partial` | 118 |
  | `out:M3` | 74 |
  | `out:M4` | 610 |

- **M2 scope after triage:** 1,287 rows. These are 1,276 M2-tagged rows
  (`in` plus `partial`) and 11 rows tagged M1. By scope, 1,169 are M2 and
  118 are `split`.

## Former queue: resolved by direct dependency

The 157 M2-tagged rows of `Q-senses-light` and `Q-gear` were not Owner
policy questions. Each is now placed by whether an M2 path uses it. #211
owns geometry (radii, line of sight and areas). M4 keeps the remaining
general senses and the use of goods.

| Former item | Rows | `in` | `partial` | `out:M3` | `out:M4` |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q-senses-light | 30 | 25 | 5 | 0 | 0 |
| Q-gear | 127 | 54 | 73 | 0 | 0 |
| **Total** | **157** | **79** | **78** | **0** | **0** |

Three changes outside the former queue follow from the same reading:

- **Casting gear** (13 rows) moved from `out:M3` to `partial`
  (S-casting-gear).
- **The three `equipment.coins` rows** moved from `out:M4` to `in`, because
  purchase at creation needs Coin Values.
- **The `dwarf`, `orc` and `dragonborn` records** moved from `partial` to
  `in`, now that Darkvision is M2.

**Senses and light → M2.** The rules are `senses-light`,
`exploration-senses`, `species-darkvision` and `stat-block-senses`. They
cover Darkvision, Tremorsense, Bright and Dim Light, Darkness, and Heavily
and Lightly Obscured. They also cover the Vision and Light section, species
Darkvision and the stat-block Senses line. Each is read by an M2 path:

- **Hide** needs Heavily Obscured or cover, and no line of sight
  (rules-glossary.md:873).
- **Sight-based Perception** has Disadvantage in Dim Light (turns lane
  M2-EXP-05).
- **Passive Perception** decides whether a hidden character is found
  (M2-HID-05).
- **Species traits:** Darkvision (character-origins.md:158) and
  Stonecunning's Tremorsense (character-origins.md:176) are level-1 traits.

Today, attacks in Darkness refuse (builds lane,
`species_status_rules.darkvision`).

**Starting loadout includes purchase.** Character creation lets starting
coins "be immediately spent on equipment from 'Equipment'"
(character-creation.md:179). What is available to buy is the GM's call
(character-creation.md:849). So every item that can be bought has an M2
loadout share: cost, weight and recording it on the sheet. Its use belongs
to the milestone of its effect. The packages are at classes.md:35, :4536,
:4857, :5247, :6026 and :6802, and at character-origins.md:39, :47, :55
and :63.

| Rule | Area | Rows | Scope | Basis |
| --- | --- | ---: | --- | --- |
| `gear-ammo`, `gear-ammo-rules` | ammunition | 14 | M2 | Arrows, Bolts, Bullets, Needles, the Quiver and the Ammunition rule (equipment.md:776). Arrows and a Quiver are in the Fighter B, Ranger A, Rogue A and Soldier A packages. |
| `gear-m2-use`, `gear-book`, `gear-oil`, `gear-light` | gear.m2-use | 21 | M2 | Package items with an everyday action, check or attack: Crowbar (equipment.md:1396), Ball Bearings (:1308), Caltrops (:1352), Rope (:1624), Holy Water (:1496), Torch (:1672), Bell, Book (:1336), Oil (:1564–1568), and Lamp, Hooded Lantern, Candle and Tinderbox. |
| `gear-loadout`, `gear-table`, `coins` | gear.loadout | 22 | M2 | Package contents that only affect loadout or capacity, plus the weight-and-cost table and Coin Values (equipment.md:5, :7). |
| `gear-survival`, `gear-survival-record` | gear.loadout | 5 | split | Rations, Bedroll, Blanket, Waterskin (S-survival-gear). |
| `gear-healing` (unchanged) | rests-healing | 5 | M2 | Potion of Healing and Healer's Kit (Soldier A; M2-POT-01, M2-KIT-01). |
| `gear-casting` | gear.casting | 13 | split | Holy Symbol (Paladin A, Acolyte A), Druidic Focus (Ranger A), Arcane Focus, Component Pouch, Spell Scroll and Wand (S-casting-gear). |
| `gear-goods` | goods | 68 | split | No M2 package holds these and no M2 path uses their effect; they are bought at creation (S-creation-purchase). This includes the Bard, Warlock and Wizard package contents. |

The `gear-goods` negative was searched, not assumed:

- The turns, builds and progression lanes name none of these items.
- Thieves' Tools (equipment.md:762) says "Pick a lock (DC 15)" without
  naming the Lock item.
- Tool Craft lines that name goods are crafting, which is M4.

## Paladin and Ranger spell entitlement (split from casting)

The progression lane's rows `m2p.paladin.1.prepared_spells_sheet` and
`m2p.ranger.1.prepared_spells_sheet` are M2 obligations. Advancement
refuses Paladin and Ranger levels 2–5 for "prepared spells", so without
them no Paladin or Ranger can reach the martial capabilities that M2
requires. The triage had put `classes.{paladin,ranger}.spellcasting`
wholly in M3; that was wrong for the sheet half, which is now split.

| Row (Paladin and Ranger each) | Scope | Basis |
| --- | --- | --- |
| `….spellcasting` (record) | split, derived from its components | — |
| `….spellcasting/prepared_spells_of_level_1` | split | Count by level, list membership, a level that has slots, always-prepared grants not counted (classes.md:5558–5562, :6327–6331) |
| `….spellcasting/spell_slots` | split | Which slot levels exist bounds the legal choices (classes.md:5556, :6325) |
| `….spellcasting/spellcasting`, `changing_your_prepared_spells`, `spellcasting_ability`, `spellcasting_focus` | M3 | Casting, the Long Rest swap, the ability and the focus |

M2 keeps the spell entitlement through valid martial advancement. It
refuses an impossible submitted spell choice by name and stores nothing,
and it grants no spell silently. M3 owns actual casting. Flag
IR-spell-list-data covers one dependency. Judging membership reads the
spell-list rows, which stay M3, so the reads must be data-only. No
always-prepared grant may be stored without its source.

This moved 6 rows from `out:M3` to `partial` (2 records and 4 components).
`crosscheck.py` now reports both matrix rows and both spellcasting rows as
NOTE (`triage split`) instead of MISMATCH. Its remaining MISMATCHes are all
`[status]` rows owned elsewhere.

## Clause splits (M2 share and deferred share)

Each split states both shares in [triage.json](triage.json), and `check`
enforces that both are present.

| Split | Rows by rule | M2 share | Deferred |
| --- | ---: | --- | --- |
| S-pr-progression | 2 | Martial columns at levels 1–5 | M3: spell slots, prepared spells and Favored Enemy. M4: levels 6–20 |
| S-pr-spell-entitlement | 4 | Spell entitlement kept through martial advancement; impossible choices refused by name; no silent grant | M3: casting, slot spending and regaining, Long Rest swap, ability and focus |
| S-species-lineage | 2 | Choice and non-spell level-1 effects (character-origins.md:210, :222, :355) | M3: cantrips and the level 3 and 5 spells |
| S-magic-initiate | 6 | Taking the feat (Acolyte, Sage) and its legality | M3: its cantrips and level 1 spell |
| S-creature-senses | 5 | A printed Blindsight or Truesight where it decides an M2 attack, Hide or Search; otherwise a refusal by name | M4: Truesight against illusions, shape-shifters and the Ethereal Plane, and other general uses |
| S-casting-gear | 13 | Holding and carrying, as package contents or as a purchase at creation | M3: use as a focus or pouch, and casting from a scroll or wand |
| S-creation-purchase | 68 | Buying at creation, carrying and recording | M4: use effects. The Entertainer's and Scholar's Packs are also M3 class package contents |
| S-survival-gear | 5 | Loadout and carrying | M4: malnutrition, dehydration and extreme cold |

There are 105 rows by rule. Another 13 records are derived as mixed,
which makes the 118 `partial` rows.

## Implementation review flags

M2 owns these rows. Each flag names a clause to confirm during
implementation; none is an open scope question.

| Flag | Rows | Check |
| --- | ---: | --- |
| IR-creation-purchase | 85 | A purchase checks cost against coins at Coin Values rates and records the item and its weight. GM availability (character-creation.md:849) is a contextual fact or a named refusal. Buying grants no use effect beyond the item's milestone. |
| IR-spell-list-data | 4 | M2 reads the spell-list rows (M3) only as data, to judge list membership and spell level. No always-prepared grant is stored without its source (classes.md:5558, :5562, :6327, :6331). |
| IR-creature-senses | 5 | List each M2 attack, Hide and Search outcome that a printed Blindsight or Truesight changes. Every other clause refuses by name (rules-glossary.md:265, :1479; playing-the-game.md:758). |
| IR-book-topic | 2 | The packages fix the topic: prayers for the Acolyte, history for the Sage. The +5 needs an accurate nonfiction Book that the character consults, and a check about its topic. "About its topic" must be a GM contextual fact or a named refusal, never an automatic bonus (equipment.md:1336). |
| IR-oil-space | 1 | Dousing a space (equipment.md:1566) needs a burning area from #211, or else a named refusal. The douse-a-creature attack (:1564) stays executable. |

## Findings

The M2 tag comes from `provisional_milestone`
([srd_inventory.py:223](../../../src/afterworlds/pipeline/rpg/srd_inventory.py)).
It ignores class level and returns `"M2"` for every kind it does not name.
Findings F1–F3 follow from that.

| Id | Finding | Rows | Basis |
| --- | --- | ---: | --- |
| F1 | **Martial features of level 6+ are tagged M2.** M4 closes levels 6–20. Seventeen of these rows are guarded, including Relentless Rage, Indomitable, Evasion, Reliable Talent and Aura of Courage. Their guards stay; delivering them is M4 work. | 156 | `#### Level N:` source line; #231 M2 ("level 1–5") and M4 ("levels 6–20") |
| F2 | **Paladin and Ranger casting is tagged M2.** This covers the casting clauses of Spellcasting (the sheet entitlement is split; see above), the spell lists, Paladin's Smite (*Divine Smite* always prepared), Favored Enemy (*Hunter's Mark*), Faithful Steed, the Oath spells and Hunter's Lore. It also covers the Blessed Warrior and Druidic Warrior options. M2 takes only "the martial capabilities of Paladin and Ranger". | 32 | classes.md:5552, :5584, :5617, :5933, :6321, :6341, :6740, :5580, :6364 |
| F3 | **The fall-through puts non-M2 families under M2.** The families: creatures (369), comprising 178 monster family grouping records with each component heading-only, and 13 creature-only rows (legendary actions, creature spellcasting, Telepathy, creature gear); economy and services (32); crafting (12); magic-item rules and attunement (12); hazards and curses (21); travel and mounts (8); the spellcasting glossary (32); spell-only areas (8); species spells (2). | 496 | #231 M3/M4 text; the `why` of each rule |
| F4 | **M2 work tagged M1.** These are the M1 priority findings on level 1–5 martial or species features: Sneak Attack, both Unarmored Defense features, Slow Fall, Remarkable Athlete, Dwarven Resilience, Giant Ancestry, Halfling Luck, Relentless Endurance, fall damage and Heroic Inspiration. Ten are guarded. The guards stand while M1 is unaccepted, and M2 delivers the behavior. | 11 | `delta = into:M1` |
| F5 | **Rows whose clauses reach past level 5 stay open for complete v1.** See the table below. | 20 | `higher_levels` |
| F6 | **Level gains admitted for 6 of 24 martial gains at levels 2–5.** `REVIEWED_LEVELS` admits Barbarian 2 and 3, Fighter 2 and 5, and Rogue 2 and 5. Missing are Barbarian 4–5, Fighter 3–4, Monk 2–5, Rogue 3–4, and Paladin and Ranger 2–5. Its entries for Monk 1 and Barbarian 1 are reachable "only as a new class" (multiclass entry). How level-1 creation reaches these classes was not examined here (the setup gate; the progression lane). | 71 `related` | [advancement.py:146–222](../../../src/afterworlds/pipeline/rpg/advancement.py) |
| F7 | **Mixed records.** 31 records with an M2 share have components that differ. Fourteen differ in scope, for example `classes.paladin`, `classes.paladin.spellcasting`, `classes.ranger`, `play.combat`, `play.exploration`, `monsters.parts_of_a_stat_block` and `equipment.adventuring_gear`. Seventeen are all-M2 in scope but differ in tag or disposition, for example `classes.rogue.sneak_attack`, `character_origins.dwarf` and `feats.grappler`. A record cannot close over an open component. Of the other 351 mismatches, 335 are creature profiles by design, with M1 Initiative on the record and M4 components. | 31 | `records` |

### F5: per-level evidence notes, no early closure

The inventory closes a row only as a whole
([issue-15d-srd-playability.md:200](../../../docs/architecture/issue-15d-srd-playability.md),
"Not modelled yet"). These rows therefore stay `open` (or guarded) until
complete v1.

M2 delivers their level 1–5 behavior. For each level it adds an evidence
note that names the level, the table value and the test. It does not close
the row.

The scan reads only the first line of each span, so 20 is a floor. Class
progression tables are not scanned.

| Row | Tag, disposition | Gained at | Beyond 5 | Evidence today |
| --- | --- | ---: | --- | --- |
| `character_origins.dragonborn/breath_weapon` | M2 open | 1 | 11, 17 | none |
| `classes.barbarian.rage/rage` | M2 guarded | 1 | table | guard |
| `classes.barbarian.rage/rage_damage` | M2 guarded | 1 | table | guard |
| `classes.barbarian.weapon_mastery/weapon_mastery` | M2 open | 1 | table | linked-open |
| `classes.barbarian.ability_score_improvement/…` | M2 open | 4 | 8, 12, 16 | none |
| `classes.fighter.second_wind/second_wind` | M2 open | 1 | table | none |
| `classes.fighter.weapon_mastery/weapon_mastery` | M2 open | 1 | table | linked-open |
| `classes.fighter.action_surge/action_surge` | M2 open | 2 | 17 | none |
| `classes.fighter.ability_score_improvement/…` | M2 open | 4 | 6, 8, 12, 14, 16 | linked-open |
| `classes.monk.martial_arts/martial_arts_die` | M2 open | 1 | table | none |
| `classes.monk.monks_focus/monks_focus` | M2 open | 2 | table | none |
| `classes.monk.ability_score_improvement/…` | M2 open | 4 | 8, 12, 16 | none |
| `classes.paladin.channel_divinity/channel_divinity` | M2 open | 3 | 11 | none |
| `classes.paladin.ability_score_improvement/…` | M2 open | 4 | 8, 12, 16 | none |
| `classes.paladin.spellcasting/prepared_spells_of_level_1` | M2 open (split) | 1 | table | none |
| `classes.ranger.spellcasting/prepared_spells_of_level_1` | M2 open (split) | 1 | table | none |
| `classes.ranger.ability_score_improvement/…` | M2 open | 4 | 8, 12, 16 | none |
| `classes.rogue.expertise/expertise` | M2 open | 1 | 6 | linked-open |
| `classes.rogue.ability_score_improvement/…` | M2 open | 4 | 8, 10, 12, 16 | none |
| `classes.rogue.sneak_attack/sneak_attack` | M1 guarded | 1 | table | guard |

The Breath Weapon level comes from character level, so the tool derives no
class level for it. Sneak Attack has more context:

- **Dice.** It scales by the Rogue Features table (classes.md:6968): 1d6
  to 3d6 across levels 1–5.
- **Tags.** The component is tagged M1 and guarded, while its record is
  tagged M2.
- **Guard.** The M1 guard stands while M1 is unaccepted.
- **Cunning Strike** (level 5) is its own record.

**Related rows.** Level 1–5 Paladin and Ranger features name seven M3 spell
records: Divine Smite, Hunter's Mark, Find Steed, and the level 3 and 5
Oath spells (25 rows). An M2 Paladin or Ranger plays without them until M3.

**Dated counts reconciled.** The governing document's dated sections give
86 or 90 guarded rows; the file now holds 88. `diff --ref 0f8a5830` shows
the two moves since C25: Archery and `monsters.troll.troll/traits` went
from guarded to open. Those sections are dated history, and the current
count is consistent with it.

## One integrated M2 candidate: work areas

These are the work areas for a single candidate, not one PR per area. The
evidence counts are guard / linked-open / cert-input / code-mention / none,
taken from `summary`.

Guarded rows come first, because each blocks a legal M2 use today. For
example, Tactical Mind refuses every check by a Fighter of level 2 or
higher.

| Area | Rows | Evidence | Depends on |
| --- | ---: | --- | --- |
| class.barbarian | 34 | 8 / 2 / 0 / 11 / 13 | F6; F5 |
| class.fighter | 29 | 3 / 3 / 0 / 8 / 15 | F6; F5 |
| class.monk | 40 | 3 / 1 / 0 / 6 / 30 | F6; F5 |
| class.rogue | 38 | 2 / 3 / 0 / 7 / 26 | F6; F5 (Sneak Attack) |
| class.paladin (martial share) | 27 | 0 / 2 / 0 / 1 / 24 | F6, S-pr-progression, S-pr-spell-entitlement; no guarded row |
| class.ranger (martial share) | 27 | 0 / 2 / 0 / 2 / 23 | F6, S-pr-progression, S-pr-spell-entitlement; no guarded row |
| class.paladin.casting, class.ranger.casting (split records) | 2 | 0 / 0 / 0 / 2 / 0 | The `spellcasting` records, derived split; their area comes from the M3 rule |
| origins.species | 61 | 12 / 11 / 9 / 9 / 20 | senses-light, S-species-lineage |
| origins.backgrounds | 24 | 0 / 0 / 0 / 0 / 24 | S-magic-initiate, gear.loadout |
| feats | 45 | 2 / 10 / 0 / 7 / 26 | S-magic-initiate |
| rests-healing | 35 | 10 / 1 / 4 / 2 / 18 | — |
| actions | 77 | 0 / 4 / 14 / 10 / 49 | senses-light (Hide, Search) |
| conditions | 68 | 0 / 1 / 49 / 3 / 15 | — |
| movement | 53 | 1 / 0 / 14 / 9 / 29 | #211 spatial facts |
| combat | 128 | 0 / 0 / 42 / 9 / 77 | senses-light (unseen attackers and targets) |
| d20 | 81 | 2 / 2 / 28 / 7 / 42 | — |
| creature-stat-block | 54 | 1 / 1 / 1 / 1 / 50 | S-creature-senses |
| weapons-armor | 164 | 0 / 0 / 87 / 19 / 58 | ammunition |
| tools | 47 | 0 / 0 / 25 / 1 / 21 | — |
| senses-light | 30 | 0 / 0 / 0 / 4 / 26 | #211 geometry and light radii; IR-creature-senses |
| ammunition | 14 | 0 / 0 / 5 / 0 / 9 | weapons-armor |
| gear.m2-use | 21 | 0 / 0 / 0 / 0 / 21 | #211 light radii and areas; IR-oil-space, IR-book-topic |
| gear.loadout | 27 | 0 / 0 / 0 / 0 / 27 | S-survival-gear; IR-creation-purchase |
| gear.casting | 13 | 0 / 0 / 0 / 0 / 13 | S-casting-gear; IR-creation-purchase |
| goods | 68 | 0 / 0 / 0 / 0 / 68 | S-creation-purchase; IR-creation-purchase |
| exploration-social | 32 | 0 / 0 / 0 / 0 / 32 | — |
| definitions | 40 | 0 / 0 / 0 / 0 / 40 | Owner nonmechanical batch, where applicable |
| areas | 8 | 0 / 0 / 0 / 0 / 8 | — |
| **Total** | **1,287** | **44 / 43 / 278 / 118 / 804** | |

Other lanes own the detailed progression, turns and corpus work. This
table only partitions rows.

## Limits

- The rules are this plan's reading of #231 and the cited SRD lines. Codex
  should review them as data. The known-answer rows guard the key points of
  that reading.
- The level scan reads one line per span.
- `code-mention` is lexical.
- Proof tests are linked, but they were not run here.
- `check` verifies that every anchor is a line of the pinned SRD, not that
  the line says what the `why` claims. Every anchor cited this round was
  read back against its text.
- Running `pin` re-baselines the drift check. Use it only after review.
