# C13: a character's Hit Point maximum (CRD Issue 15d, AC2)

**Status: raw candidate for Owner decision and independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks C12. No oracle, pin, schema or selector file is changed by this directory.

**This is not the native SIMULATED preview.** The existing process has two stages before an Owner acceptance: this raw candidate, then a native preview built by the acceptance machinery on a private copy (as `../native-c11/` was for the last schema-changing successor). The native preview is **not built**: it needs the private release store and proposals kept outside this checkout, and a build carrying the schema-25 code. The Owner accepts a preview's digest, not this file's.

## In plain words

The accepted Rules Package (C12) says nothing typed about how many Hit Points a character has. The class Hit Point Die, the level 1 amount, the amount gained at each later level (rolled or fixed), the Constitution rule and the two standing increases are all plain prose. Code therefore cannot tell a legal Hit Point maximum from an invented one, and CRD Issue 15d's acceptance criterion 2 asks it to, before a character is created or advanced.

This candidate types exactly those rules: 43 facts on 18 components, in five new fact families.

| Rule | Source | Facts |
| --- | --- | --- |
| Each class's Hit Point Die ("D10 per Fighter level") | `classes.md`, the twelve Core Traits tables | 12, one on each class's `core_traits` |
| Level 1 Hit Points by Class ("10 + Con. modifier") | `character-creation.md`:596–623 | 12, on `character_creation.create_your_character` › `hit_points` |
| Gaining a level: roll the die, add the Constitution modifier, minimum 1; or use the fixed value | `character-creation.md`:775 | 1, on `character_creation.level_advancement` › `hit_points_and_hit_point_dice` |
| Fixed Hit Points by Class ("6 + Con. modifier") | `character-creation.md`:777–804 | 12, on the same component |
| A Constitution modifier increase adds 1 per level attained | `character-creation.md`:810 | 1, on `character_creation.level_advancement` › `ability_modifiers` |
| A second class never gives its level 1 amount | `character-creation.md`:899 | 1, on `character_creation.multiclassing` › `hit_points` |
| Dwarven Toughness: 1, and 1 again at each level gained | `character-origins.md`:174 | 2, on `character_origins.dwarf` › `dwarven_toughness` |
| Draconic Resilience: 3, and 1 at each further Sorcerer level | `classes.md`:8570 | 2, on `classes.sorcerer.draconic_sorcery.draconic_resilience` › `draconic_resilience` |

Every number is parsed from the source line the fact quotes (`derive_c13.py`); none is typed by hand.

## The candidate (`c13.json`)

| | |
| --- | --- |
| Base | accepted C12, `srd-5-2-1-corpus-8781d4e0-a3b-c12.json`, SHA-256 `9feca735…44c8` |
| Release / projection | `5.2.1-corpus.8781d4e0-a3b` / `1093cf94-6d8c-5cf5-8573-ef7025bd6fa6` |
| Schema | `5d-representation-schema-24` → **25**: five new families (`schema-25-delta.md`). No accepted family can state these rules |
| Adds | 43 facts on 18 components |
| Handling moves | 5 components gain their first typed fact and leave `prose_bound` (listed in `c13.json`) |
| Hand-reviewed half | `reviewed.json`: the clauses left as prose, and the readings to check |

## Checks (`validate_c13.py`, result in `validation.json`)

Standard library only, and independent of the deriving script.

- The source files and the C12 successor read are the pinned ones.
- Every fact quotes its pinned line, and its number is re-read from that quote.
- Every fact sits on a component C12 holds. None of the five families exists in C12.
- Each of the twelve accepted class records gets exactly one die, one level 1 amount and one fixed amount.
- A sweep of every SRD source file for a clause naming a Hit Point maximum finds 37 lines: the 4 this candidate types and the 33 listed as left prose. No other.
- Two regularities are reported, not relied on: each level 1 amount equals the die's faces, and each fixed amount is half the faces plus one.

## Deliberately left as prose

- A magic weapon that raises the maximum by 1 per level **while attuned** (`magic-items.md`:1175). See `DECISION-EVIDENCE.md` D5.
- Effects that reduce the maximum (twelve creature entries, *Harm*), raise it for a duration (*Aid*, *Heroes' Feast*), or read it. State already keeps a reduction apart from the stored maximum.
- How many Hit Point Dice a character has and how a multiclass character pools them. Only the die size is typed here.

## Who would read it

`src/afterworlds/pipeline/rpg/sheet_legality.py` is written against these rules and is exercised with this file's values in tests (`tests/pipeline/rpg/c13_rules.py`, pinned to this file's digest). In production its rules reader answers "nothing stated" for every accepted binding, so today it refuses rather than validates. Reading the facts lands with a recorded successor.

## Not done

Owner decision, native preview, acceptance, recording, the schema-25 code, any selector or publication change, recertification, inventory regeneration, and the setup prompt change that asks the GameMaster to record how each level's Hit Points were gained (it depends on D2).

See `DECISION-EVIDENCE.md` for what the Owner is asked to decide.
