# C15: multiclass entry prerequisites (CRD Issue 15d, #231)

**Status: raw candidate for independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks recorded C14. No oracle, pin or selector file is changed by this directory.

**This is not the native SIMULATED preview.** That is `../native-c15/`, built from this file by the acceptance machinery on a private copy. Acceptance is of the preview's digest, not this file's.

## In plain words

Recorded C14 holds Multiclassing › Prerequisites only as prose (`character_creation.multiclassing` › `prerequisites`, `prose_bound`). No class record types its Primary Ability. Code therefore has no accepted statement of who may take a level in a new class, and it may not invent one.

This candidate types exactly that: the rule, and the twelve Primary Ability rows it reads.

| Class | Printed | Typed |
| --- | --- | --- |
| Barbarian | Strength | `all_of: [strength]` |
| Bard | Charisma | `all_of: [charisma]` |
| Cleric | Wisdom | `all_of: [wisdom]` |
| Druid | Wisdom | `all_of: [wisdom]` |
| Fighter | Strength **or** Dexterity | `any_of: [strength, dexterity]` |
| Monk | Dexterity **and** Wisdom | `all_of: [dexterity, wisdom]` |
| Paladin | Strength **and** Charisma | `all_of: [strength, charisma]` |
| Ranger | Dexterity **and** Wisdom | `all_of: [dexterity, wisdom]` |
| Rogue | Dexterity | `all_of: [dexterity]` |
| Sorcerer | Charisma | `all_of: [charisma]` |
| Warlock | Charisma | `all_of: [charisma]` |
| Wizard | Intelligence | `all_of: [intelligence]` |

The rule (`character-creation.md`:891): *"To qualify for a new class, you must have a score of at least 13 in the primary ability of the new class and your current classes."* Typed as `multiclass_prerequisite {minimum_score: 13, of_new_class: true, of_current_classes: true}`.

Sources: `docs/sources/community/dnd-5e-srd-markdown/classes.md`, each class's **Core *Class* Traits** table (its first row), and `character-creation.md`, Multiclassing › Prerequisites. Every ability, connective and number is parsed from the lines its fact quotes (`derive_c15.py`); none is typed by hand.

## The candidate (`c15.json`)

| | |
| --- | --- |
| SHA-256 | `658afc8ef8c88f959a6006246c46b8699aabe8264bd02af549ed4788b265c318` |
| Base | recorded C14, `srd-5-2-1-corpus-8781d4e0-a3b-c14.json`, SHA-256 `dfbf56ea…015e`, projection `0c04114b-…`, schema 26 |
| Schema | 26 → **27**: two new families, `class_primary_ability` (`any_of`, `all_of`) and `multiclass_prerequisite` (`minimum_score`, `of_new_class`, `of_current_classes`). No vocabulary |
| Adds | 13 facts on 13 components in two batches: 12 on `classes.<class>/core_traits` (`classes`), 1 on `character_creation.multiclassing/prerequisites` (`character-creation-foundations`) |
| Handling move | `prerequisites` gains its first typed fact: `prose_bound` → `mixed`. The twelve `core_traits` are already `mixed` |
| Hand-reviewed half | `reviewed.json`: the lines left as prose, what is already typed elsewhere, and the readings to check |

**Why new families.** No accepted family states a class's primary ability. The nearest, `feat_prerequisite`'s `AbilityMinimum` (Grappler's "Strength or Dexterity 13+"), carries a score, which a primary ability does not, and it can only say "any of". `ability_score_requirement` is a weapon property's score with its unmet penalty. The multiclass rule names no ability of its own: it reads each class's primary ability, so the score and the ability are typed separately.

**Why `any_of` / `all_of`.** The rows print three shapes. Keeping the printed connective lets a reader tell the Fighter (either) from the Monk (both) without reading prose. Exactly one field is stated. A single ability is `all_of` with one member, so each row has one canonical form.

## Source ambiguity (for review, not decided here)

- **How an "or" row meets the rule.** :891 says "a score of at least 13 in the primary ability". It does not say how that applies when a class prints two abilities joined by "or", and its only example uses single-ability classes. The fact keeps the printed "or" (`any_of`), so a reader gets the source's own connective. The natural reading is that a Fighter qualifies with either score at 13 or higher. That reading is flagged here, not built into the shape. The preview's entry cases that depend on it are labelled `or_reading`.
- **"and" rows.** "Dexterity and Wisdom" reads as both being the primary ability, so both need 13. This is less open, but it is equally a reading of the same sentence.
- **Scope of "current classes".** Read as every class the character already has a level in. The rule is stated only for qualifying for a *new* class; nothing is typed for a further level in a class already held.

## Deliberately left as prose, or already typed elsewhere

- **The Class Overview table** (`character-creation.md`, 12 cells and its header :28) restates every row with the same connective. It stays prose; `validate_c15.py` asserts it agrees.
- **Advice that names the primary ability** (:130, :351, :485): background choice, score assignment, Ability Score Improvement. Player guidance; no fixed consequence.
- **The example on :891** (Barbarian into Druid) agrees with the typed rule and rows and is not typed separately.
- **Other scores of 13**: Heavy (`equipment.md`:74, already `ability_score_requirement`) and Grappler (`feats.md`:71, already `feat_prerequisite`). Different rules, unchanged.
- **What a multiclass entry grants**: already typed on the twelve `classes.<class>.as_a_multiclass_character` components (`multiclass_proficiency_grant`, `multiclass_skill_proficiency_choice`). Unchanged.

## Checks (`validate_c15.py`, result in `validation.json`)

Standard library only, and independent of the deriving script. 25 checks, all passed:

- the two source files and the C14 successor read are the pinned ones;
- each of the twelve facts quotes its pinned label and value lines, sits on its class's `core_traits`, and re-reads its abilities and connective from its own line;
- Fighter is a choice; Monk, Ranger and Paladin are conjunctions; the other eight are single abilities;
- the Class Overview table agrees with every Core Traits row;
- the rule quotes :891 under the "Prerequisites" heading, and 13 and both scopes are re-read from it. The source's own example (Barbarian STR and Druid WIS, 13 or higher) agrees;
- a sweep of every source file finds 17 "primary ability" lines plus the 12 Overview cells. Each is typed or listed as prose. The only least-13 clauses are :891 (typed) and the two already typed elsewhere.

## Not done

Acceptance, recording, any selector or publication change, recertification, inventory regeneration, and any runtime or mapper reader of these facts.
