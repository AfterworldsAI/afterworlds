# C28 source supplement (CRD Issue 15d, #231 M2)

**Review material only.** Nothing here is recorded, has a schema, or changes the runtime. The original `../c28-source.json` and `../dispositions.json` are unchanged and pinned. This supplement reuses the original builder read-only.

```
python -I review-15d-m2/c28-source/supplement/derive_supplement.py
python -I review-15d-m2/c28-source/supplement/check_supplement.py
```

The last run passed, and 16 of 16 seeded mutations were refused, each by the check named for it. Black and Ruff are clean, and the original check still passes (21 of 21 mutations refused).

## What it holds

The supplement has 117 hand-reviewed rows. Each row has:
- the source clauses in C27 candidate shape;
- parameters, each with the words that fix it;
- exceptions;
- one disposition, with a `proof` that the check executes.

| Disposition | Meaning | Proof the check runs |
|---|---|---|
| `new_fact` | C28 must add or extend a fact | The component is prose-bound with no facts, or its typed_mixed admission holds while a named clause or exception stays unexpressed. Families claimed to be absent are absent everywhere in C27. |
| `existing` | A C27 fact or relationship already holds the clause | The fact's family and field values match C27, or the relationship exists. |
| `runtime_only` | Code or the GameMaster owns the clause | A quote from runtime code at commit `55682ce8`, or the printed GM clause. |
| `out` | Another milestone, or no mechanical clause | An authority quote, or a JSON path in a pinned packet file. |

Rows by what they close:

| `closes` | new_fact | existing | runtime_only | out |
|---|---:|---:|---:|---:|
| The original 34 `open_not_proposed` | 22 | 9 | 2 | 1 |
| Siblings in the requested areas | 26 | 7 | 3 | 32 |
| `audit:typed_mixed` (provenance-only misses) | 10 | – | 1 | 1 |
| Corrections to the original | – | – | – | 3 |

There are two more lists:
- **`auto` (227):** components the triage puts in M2 that lie outside the original denominator, classified only by a named mechanism:
  - C27 `structured` (57);
  - the typed_mixed provenance admission (105);
  - a governing tuple in runtime code (52);
  - every unclaimed span shared with a hand row (13 tool entries).
- **`unreviewed` (220):** listed so no gap is silent.

## The 34 closed

- **Weapon Mastery Long Rest swap, `existing` (5).** C27 already types `rest_swap`:
  - Barbarian and Fighter: `change: one`. Barbarian is also `melee_only`.
  - Paladin, Ranger and Rogue: `change: any`, with `requires_weapon_proficiency`.

  C28 needs only provenance on the unclaimed spans. Runtime: nothing reads `rest_swap` (git grep at the pinned commit).
- **Repeatable on ASI and Skilled, `existing` (2).** The fact carries `repeatable: true`, and `grants.py` reads it.
- **Paladin/Ranger spell list, `existing` (2).** Through the `spell_list_member` relationships.
- **Paladin/Ranger prepared spells, `new_fact` (2).** The count and the slots are typed. Two constraints are not: chosen spells must be of a level you have slots for, and always-prepared spells are excluded from the count.
- **Thieves' Cant and Deft Explorer languages, `new_fact` (2).** C27 has no language family. The runtime has the `Language` vocabulary but checks only a language's source.
- **Draconic Ancestry, `new_fact`.** The resistance facts name options `black`…`white` on a component that has none. The table is extracted, and the check confirms it matches all ten typed resistances.
- **Background equipment, `new_fact` (4).** There is no equipment-package family.
- **gear.m2-use, `new_fact` (8):** Ball Bearings, Bell, Book, Caltrops, Crowbar, Holy Water, Rope, Torch.
- **Sight, `new_fact` (2):** Hide's "discern whether it can see you" and Invisible's Concealed.
- **Improvised weapons, `new_fact` (3):** the misuse cases, no Proficiency Bonus, and range 20/60.
- **Search/Study skills, `runtime_only` (2):** the GM picks from a suggested table, and `difficulty_check` takes that skill.
- **Starting at Higher Levels, `out`.** It is inventory-tagged M1. It is also a blocker, below.

## Siblings found

- **Light gear and fuel, `new_fact`:** Oil, Lamp, Hooded Lantern, Candle, Tinderbox.
- **Loadout:**
  - the gear table, `new_fact`. No item cost or weight is typed anywhere, so every `loadout_only` disposition depends on it;
  - Coin Values and coin weight, `new_fact`;
  - class Starting Equipment ×6, `new_fact` (an audit find, below);
  - Bedroll, Blanket and Waterskin, `out` (M4 hazards);
  - 23 goods, `out` (bought at creation, used in M4).
- **Senses and light, `new_fact`:**
  - Darkvision, Tremorsense, and the M2 share of Blindsight and Truesight. The `sensory_capability` family fits, but `Sense` declares only `SIGHT` and `HEARING`, so this is a schema question;
  - Bright Light, Dim Light and Darkness;
  - glossary and Exploration obscurement;
  - stat-block Senses and Passive Perception. No creature profile types them.
- **Improvised damage**, `new_fact` (1d4; the GM sets the type). Weapon equivalents, `runtime_only` (GM).
- **Tools:** the general rules are `existing` (`tool_entry`, `tool_activity`, `tool_variants`, `proficiency_application`). Craft is `out` (M4).
- **Feat rules:** Repeatable and Prerequisite are `runtime_only` (`grants.py`); Category is `existing`.
- **Corrections:** Robe, Parchment and Traveler's Clothes are in M2 packages (triage `gear-loadout`). The original's `m4_or_later` cited `gear-goods`.

## Typed_mixed audit: claimed spans whose clause no fact expresses

- **Class `core_traits` ×6.** The Starting Equipment row has no fact.
- **Grappled.** "other than the grappler" is untyped. `attacks.py` applies the typed Disadvantage (`rolls`), so this is a **likely runtime over-application**, not traced end to end.
- **Frightened.** "while the source of fear is within line of sight" is untyped, and `attacks.py` applies it the same way (a likely over-application).
- **Blinded and Deafened.** "check that requires sight" and "check that requires hearing" are untyped. As typed, the automatic failure covers every ability check.
- **Invisible.** The "can somehow see you" exception is untyped.
- **Obscurement.** Heavily and Lightly Obscured have no sight qualifier.
- **Elf Trance.** Immunity to magical sleep is untyped (`out`, M3).
- **Checked and found sound:**
  - Opportunity Attack is governed in runtime (`runtime_only`);
  - the close-combat, unseen and long-range modifiers and the movement costs are governed in runtime;
  - the rest alternatives (Trance, Knocking Out) are typed;
  - the Rage, Second Wind, Weapon Mastery and Channel Divinity columns are typed.

## Remaining coverage blockers

1. **Schema and shape:**
   - a `Sense` enum extension (Darkvision, Tremorsense, Blindsight, Truesight);
   - sight and hearing predicates and qualifiers (#211);
   - a target exclusion (the grappler);
   - families for language grants, equipment packages, item cost and weight, coins, illumination, creature senses, and item use (Utilize areas, replacing an attack).
2. **Runtime leads, not decided here:** the Grappled and Frightened over-application; no operation for the Long Rest mastery swap; no Search/Study operation.
3. **Unknown:** whether M2 setup must create a level 2–5 character directly. If it must, it needs the XP table and a setup gate.
4. **`unreviewed` (220):**
   - combat 44, creature stat blocks 44, weapons and armor 34;
   - d20 26, social exploration 24, definitions 22;
   - movement prose 13, actions 6 (Influence, Help, improvised actions), areas 5, conditions general 2.

   None of these falls in the areas this pass was asked to cover.
5. **Not checked:**
   - semantic sufficiency of the 105 auto `typed_mixed_admission` entries, beyond the conditions, combat, movement and d20 audit above;
   - span leads, which still need the builder's `--dry` run against the private store;
   - triage rules that need inventory tags or levels. They apply only to class records (already in the original) and to M1 or tag-only rows.
