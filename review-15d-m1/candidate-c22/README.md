# CRD Issue 15d (#231): raw candidate C22, sheet grants for Speed, Resistance and AC

**Status: raw candidate.** It is not accepted, recorded, published or switched on. Its native SIMULATED preview is in `../native-c22/`. Recording waits for Codex review and Owner authorization.

C22 types the standing Speed, Resistance and Armor Class alternatives that milestone 1 AC2 needs from a sheet's species, class features and feats. It also types the conditional Boon of the Night Spirit and Dwarven Resilience's Poisoned-save advantage for AC1. Every grant says which authority it holds under:

| Authority | Meaning | Examples |
| --- | --- | --- |
| `standing` | Holds while the grant is held. When `chosen` is set, it holds only for that printed option. | Species Speed, Dwarven Resilience, Dragonborn (per Draconic Ancestry row), Fiendish Legacy, Elemental Affinity |
| `conditional` | Holds only while the fact's own typed condition holds. | Night Spirit: `while_in` dim light or darkness |
| `rest_selected` | Holds for the option last selected after one of the fact's rests. | Fiendish Resilience (Short or Long Rest), Nature's Ward (Long Rest, keyed to the Circle Spells land) |

The armor and shield conditions on Speed increases (Fast Movement, Unarmored Movement, Roving) are typed on `speed_increase` and judged when the subject moves. The Monk column rides on the fact as `feet_by_level`.

## Files

| File | SHA-256 |
| --- | --- |
| `c22.json` | `b88a11edab9bb76e6ce9bf90bd54e8c6da661c6b03eb8cf4e75e97ea1ad53c84` |
| `validation.json` | `129712101637fee63bc976afb4ee3af847a01eb5145b938e8553e9aee822d4f5` |
| `derive_c22.py` | `c2bde8fb508fa1420bfb50c98638ba09e70601dc95cc0ad21331be10f1d1d6bf` |
| `validate_c22.py` | `e70056c8d7d01e7ccce4d180764f27f4c854ecbe1ec7eab7c6d9cd2f055b1a16` |
| `reviewed.json` | `4270d004a64d2516d95ac43eff0186f530b2ac0e2bea49688a6bba33aa006e6d` |

- **Base:** recorded C21, `srd-5-2-1-corpus-8781d4e0-a3b-c21.json`, SHA-256 `53e9da06…5832`, schema 33.
- **Schema:** the candidate declares `5d-representation-schema-34`, minted in `c80b62dd`.
- **Derivation:** `derive_c22.py` is standard library only. It reads the pinned SRD sources (`character-origins.md`, `classes.md`, `feats.md`), the recorded C21 oracle and `c21.json`.
- **Validation:** `validate_c22.py` is independent of the deriver. It passes 33 numbered checks (V01–V33) and refuses all 26 seeded mutations.

## Contents: 55 facts on 23 components

- **19 components** move from `prose_bound` to `mixed`.
- **4 components** are already `mixed` and only gain facts: Draconic Resilience, Elemental Affinity, Fiendish Resilience and Nature's Ward.

| Family | Facts | Where |
| --- | --- | --- |
| `speed_grant` | 13 | 9 species Speeds; Wood Elf walk 35 (`chosen` `elven_lineage`/`wood_elf`); Roving climb and swim, and Thief Climber climb, all `equal_to_speed` |
| `speed_increase` | 3 | Fast Movement +10, not in heavy armor; Unarmored Movement by Monk level, no armor and no Shield; Roving +10, not in heavy armor |
| `damage_response_grant` | 36 | Dwarven Resilience 1; Dragonborn 10; Fiendish Legacy 3; Night Spirit 1 (conditional); Elemental Affinity 5; Fiendish Resilience 12 (every type but Force); Nature's Ward 4 |
| `condition_save_advantage` | 1 | Dwarven Resilience: Poisoned |
| `unarmored_armor_class` (accepted family) | 2 | Monk Unarmored Defense: Dexterity and Wisdom, no Shield. Draconic Resilience: Dexterity and Charisma; the source does not mention a Shield |

## Choice provenance

A grant tied to a sheet choice names, in `chosen.choice`, the component that offers that choice, and gives the printed option:

| Grant | `chosen.choice` points to |
| --- | --- |
| Dragonborn | `character_origins.dragonborn/draconic_ancestry`, not the resistance trait itself |
| Wood Elf | `elven_lineage` |
| Nature's Ward | `circle_of_the_land_spells`, which offers the land choice |
| Tiefling | its own component |
| Elemental Affinity | its own component |
| Fiendish Resilience | its own component |

The validator checks that every named choice is a component of the base release with an admitted record kind.

## Placement: the four no-Initiative spells

Animate Objects (`spells.md`:406), Giant Insect (:2750), Summon Dragon (:5275) and Find Steed (:2315) already carry their printed `created_creature_turn` facts in C21. Their creatures carry no `creature_initiative`. C22 adds no placement authority (check V31).

## Not in C22

The full list is in `c22.json` under `not_in_this_candidate`.

- **Gift of the Depths:** its `class-option-catalogues` proposal is not available here.
- **Nature's Ward:** the Poisoned immunity.
- **Advantage on saves:** Fey Ancestry and Halfling Brave.
- **Rage's Resistance:** it stays `damage_response` on `classes.barbarian.rage/damage_resistance` and holds only while raging.
- **Magic items:** Q4.
- **Activated effects:** Draconic Flight, Large Form, Dragon Wings, Stone's Endurance, Superior Defense and Superior Hunter's Defense.

## Readings for Codex

`reviewed.json` lists the open readings, including:
- `draconic_resilience_shield_is_silent`
- `wood_elf_speed_replaces_species_speed`
- `equal_to_speed_is_relational`
- `monk_column_is_the_monk_level`
- `natures_ward_names_circle_spells`
- `fiendish_resilience_enumerates_twelve_types`

## Reproduce

```
python review-15d-m1/candidate-c22/derive_c22.py
python review-15d-m1/candidate-c22/validate_c22.py
```
