# Schema 25 delta: a character's Hit Point maximum (CRD Issue 15d, candidate C13)

**Plan only. Nothing here is implemented, accepted or recorded.** Main stays on accepted C12 at schema 24. Following the C9 and C11 precedent (`../candidate-c11/schema-24-delta.md`), the schema code lands only with a recorded successor. Moving `REPRESENTATION_SCHEMA_VERSION` earlier would stop C12 validating as current authority and would move `CERTIFIED_RELEASE`.

## Why a delta

No accepted family states any of these rules. `derived_quantity` derives a duration from a modifier and carries a time unit. `progression_entry` forbids smuggling a second dimension into its key. `creature_defense` states a stat block's printed Hit Points, not a rule for computing a character's. The clauses are substantive and source-fixed, so no irreducibility reason is true of them either.

## Type surface

| Family | Shape | Invariant |
| --- | --- | --- |
| `hit_point_die` | `die: DieSize` | On a `class` record's `core_traits`, at most once per class. |
| `class_hit_points` | `when: level_1 \| level_gained_fixed`, `class_key: str`, `base: int`, `plus_modifier: AbilityScore` | `class_key` names an accepted `class` record. At most one fact per (`when`, `class_key`). `base` ≥ 1. |
| `level_hit_point_gain` | `roll: class_hit_point_die`, `plus_modifier: AbilityScore`, `minimum_total: int`, `or_fixed_value: bool` | At most one in a release. |
| `hit_point_maximum_increase` | `amount: int`, `per: once \| level_gained \| level_attained_per_modifier_point`, `class_key: str \| None`, `modifier: AbilityScore \| None` | `amount` ≥ 1. `modifier` is set exactly when `per` is `level_attained_per_modifier_point`. `class_key` is allowed only with `level_gained` and names an accepted `class` record. |
| `multiclass_hit_points` | `level_1_hit_points_at_character_level: int` | At most one in a release. |

New closed vocabularies: the two `when` members, the one `roll` member and the three `per` members. Nothing else is added.

**Completeness is content, not schema.** The schema does not require every class to carry a die or an amount. `validate_c13.py` proves it for this release (twelve of twelve).

**The lift** is `5d-lift-schema-24-to-25`. It moves nothing: five new families, no new value shape on an accepted family, no field on any accepted family, no component key. `verify_lift` must prove byte identity element by element, and the introduction manifest must refuse a schema-24 declaration carrying any of the five.

## Consumer contract (dependent execution, not in this candidate)

`sheet_legality.hit_point_rules` maps the facts to the rules the check already reads:

| Situation | Hit Point maximum |
| --- | --- |
| The binding states all of: a die and both amounts for each of the character's classes, the gain rule and the multiclass rule | Validated. Level 1: the class's level 1 `base` plus the Constitution modifier. Each later level: the recorded die result (1 to the die's faces) or the class's fixed `base`, plus the modifier, at least `minimum_total`. Then each increase held through its source. |
| The Constitution-modifier increase fact is present | The current modifier applies to every level attained. Without it the check must not apply a changed modifier to earlier levels. |
| An increase sits on a record the character holds as its species | Applied: `once`, plus `level_gained` for each level after the first. |
| An increase sits on a subclass feature the character holds | Applied from the level the feature is gained (its accepted `progression_entry`). Until that is read: not established, refused. |
| Any of the above is absent | `MISSING_AUTHORITY`. Never a default, never a rejection of the sheet. |
