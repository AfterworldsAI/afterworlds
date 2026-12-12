# C19: Rage's benefits, the rest rules that apply them, and what they need to play (CRD Issue 15d, #231)

**Status: raw candidate, derived from recorded C18. Nothing is accepted, recorded, installed or switched on.**

- `c19.json` has SHA-256 `b9838032d270f4b063e7914f0d700195cb5d00f4f064e0c2028583c429ab77f4`.
  - It was derived from recorded C18 `970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f` (oracle identity `f7dc123e…94c6`).
  - Its schema is 31, `a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c` (commit `f1dacc0`).
- `validate_c19.py` passes all 58 numbered checks, `V01` to `V58`, including `V08 base_is_the_recorded_c18`.
  - Its output is `validation.json`, SHA-256 `bff0b1cef62ffc1933dbedc6b9f4319575b5dd6c0fd4a8d25870057f1a5473c7`.
  - It shares no code with `derive_c19.py`.
  - 27 seeded mutations of `c19.json` were each refused by a named check. One of them restricts the base AC choice to a negative Constitution, which `V58` refuses. Examples: a wrong column cell, reordered interruptions, an edited ruling, the Trance moved to the glossary, Resourceful on a Short Rest, a limit of 2, Unarmored Defense with Wisdom or without a Shield, and a dropped Monk, Heroic Warrior or Unarmed Strike disposition.
  - The unchanged copy passes.
- The 14 facts of the earlier C19 draft are byte-identical here. The rest runtime pins their payloads.

## In plain words

C17 and C18 typed how Rage is entered, counted, ended, extended and capped. They left as prose:

- Rage's three benefits;
- when a rest starts, how long it lasts, what a rester may do, what stops it, and how it resumes.

C19 types exactly those, from the printed SRD, plus the smallest source rules that playing them needs:

- the Elf's alternative way to finish a Long Rest;
- the Human's Heroic Inspiration on finishing one, and the one-at-a-time limit it meets;
- the Barbarian's Unarmored Defense.

| Component | Facts | Source |
| --- | --- | --- |
| `classes.barbarian.rage/damage_resistance` | three `damage_response {resistance, specific}`: bludgeoning, piercing, slashing | `classes.md`:242 |
| `classes.barbarian.rage/rage_damage` | `attack_damage_bonus {ability: strength, made_with: [weapon, unarmed_strike], bonus_by_level: 20 rows}` | :244 and the Barbarian Features table's Rage Damage column |
| `classes.barbarian.rage/no_concentration_or_spells` | `effect_prohibition {cannot: [maintain_concentration, cast_spells]}` | :248 |
| `classes.barbarian.unarmored_defense/unarmored_defense` | `unarmored_armor_class {base: 10, adds_modifiers: [dexterity, constitution], shield_allowed: true}` | :260 |
| `glossary.long_rest/long_rest` | `rest_minimum_duration {at_least_hours: 8}`; `rest_activity {sleep_at_least_hours: 6, light_activity_at_most_hours: 2}` | `rules-glossary.md`:1029 |
| `glossary.long_rest/starting`, `glossary.short_rest/starting` | `rest_start_requirement {minimum_hit_points: 1}` | :1033, :1279 |
| `glossary.long_rest/interruptions` | `rest_interruption`: Initiative, a non-cantrip spell, any damage, 1 hour of exertion; `benefits_of: short_rest` after 1 hour | :1043-:1050 |
| `glossary.long_rest/resuming` | `rest_resumption {added_hours_per_interruption: 1}` | :1052 |
| `glossary.short_rest/short_rest` | `rest_activity {nothing_more_strenuous_than: light_activity}` (beside its accepted 1-hour `rest_duration`) | :1279 |
| `glossary.short_rest/interruptions` | `rest_interruption`: the first three; `benefits_of: null` | :1287-:1293 |
| `character_origins.elf/trance` | `rest_alternative {rest: long_rest, finish_in_hours: 4, spent_in: trancelike_meditation, retains_consciousness: true}` | `character-origins.md`:233 |
| `character_origins.human/resourceful` | `heroic_inspiration_gain {on_finishing: long_rest}` | :303 |
| `play.d20_tests/only_one_heroic_inspiration` | `heroic_inspiration_limit {at_most: 1, duplicate_may_go_to: player_character_in_group_who_lacks_it}` | `playing-the-game.md`:421 |

Thirteen components move from `prose_bound` to `mixed` and keep their irreducibility code. `short_rest/short_rest` is already `mixed` and only gains its activity fact. The components come from three batches:

- `classes`: Rage and Unarmored Defense;
- `checks-actions-rests`: the rests and Only One at a Time;
- `character-origins-feats`: the Trance and Resourceful.

## Source pins

| File (under `docs/sources/community/dnd-5e-srd-markdown/` unless a path is given) | SHA-256 | Check |
| --- | --- | --- |
| `character-origins.md` | `76c92948e8e86011f3bab326d81faac5eaff9515016039cb33c3bf89e34163af` | `V01` |
| `classes.md` | `2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb` | `V02` |
| `playing-the-game.md` | `7110c6ed7dca81776a346cd03665011aabc7ff11db8d85d6c010e7b7d473de76` | `V03` |
| `rules-glossary.md` | `3fa8904be1e84bfafda24bf673c5e30ad899bd4135809a4c4dfd1d738f0d5ead` | `V04` |
| `review-15d-m1/candidate-c17/c17.json` | `0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd` | `V05` |
| `review-15d-m1/candidate-c18/c18.json` | `0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e` | `V06` |
| `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c18.json` | `970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f` | `V07`, `V08` |

`V13` checks every quoted source line, and every typed clause in it, against the pinned file.

## Readings Codex should check

All of these are in `reviewed.json`, under `readings_to_check`.

**Activity is not interruption.**
- `rest_activity` states what a rester may do; `rest_interruption` states what stops the rest. They are separate facts on separate components.
- The SRD does not say what follows from exceeding an activity bound, apart from the printed interruptions. So the fact states the bound and nothing about its breach.
- The Short Rest's "nothing more strenuous than reading, talking, eating, or standing watch" reads as `light_activity`, because :1029 calls exactly those four activities light activity. The derivation asserts that the two lists match.

**The Trance is the Elf's, not the glossary's.**
- `rest_alternative` sits only on a species. Placement refuses it on a glossary rule or a class feature, and it edits no glossary fact.
- "can" makes it an option, so the ordinary Long Rest stays available.
- The SRD does not say how the glossary's 8-hour floor, activity bounds or interruptions combine with a 4-hour trance. C19 types no combination; the runtime must apply what it can or refuse.

**Resourceful is a gain on finishing a Long Rest** (`resourceful_on_finishing_a_long_rest`).
- `heroic_inspiration_gain` sits only on a species.
- An interrupted Long Rest that confers only a Short Rest's benefits has not finished a Long Rest, so it gives none.
- The sidebar's "Human characters start each day with Heroic Inspiration" (:425) is an example paraphrasing this trait. It stays prose, and no start-of-day trigger is typed.

**Only one at a time, and the duplicate** (`only_one_and_its_duplicate`).
- `heroic_inspiration_limit` sits only on a general rule, because it binds every holder.
- "can give it to a player character in your group who lacks it" is permissive. A duplicate not given cannot be kept, so it is lost. The glossary says the same at :869.
- With the one supported session player character, the duplicate is lost. That is the SRD as printed, not a ruling. The user stated that no Owner ruling is needed.

**Unarmored Defense reads as printed** (`unarmored_defense_reads_as_printed`).
- It is 10 plus Dexterity plus Constitution, with a Shield allowed, on the Barbarian's class feature only. Placement allows at most one per component.
- "While you aren't wearing any armor" is what the family states, not a field.
- Negative modifiers add as they are.

**Unarmored Defense is one base AC among several** (`unarmored_defense_is_one_base_ac_among_several`).
- The accepted `only_one_base_ac` says a character with more than one calculation must choose.
- An unarmored Barbarian has two legal base ACs, 10 + Dexterity and 10 + Dexterity + Constitution. They differ whenever the Constitution modifier is not 0, in either direction. For example, Dexterity +2 and Constitution +3 give 12 or 15, so an attack total of 14 hits one and misses the other.
- The choice is the player's. The combat runtime reads the sheet's recorded `base_armor_class`. With none recorded and the two values differing, the player chooses before any die is rolled, or the attack refuses. C19 types no choice, and no payload carries one.

**Why Unarmored Defense is in this package** (`why_unarmored_defense_is_in_this_package`).
- The combat runtime refuses an attack on a creature whose Armor Class contributors it cannot account for.
- So without it, every ordinary attack on a Barbarian refuses, armored or not, and Rage's typed resistance is unplayable on ordinary hits.

**Optional and mandatory rest benefits stay apart.**
- No fact merges benefits; `benefits_of` names only a rest kind, as printed at :1050.

**The Rage Damage column rides on its fact.**
- C17's and C18's raw notes said the column was "already typed". It was not.
- C19 carries it as `bonus_by_level`, with each cell's line in `column_source`.
- `classes.barbarian/progression` stays byte-identical.

**Resistance is read from the sheet.**
- Typing the three resistances on Rage's component does not make a Barbarian resistant outside Rage.

## Not typed, by name

All of these are in `not_in_this_candidate`.

**An Unarmed Strike's own damage** (`rules-glossary.md`:1497, 1 plus Strength).
- It was asked for only if economical, and it is not. It sits in the `actions-pilot` batch (per recorded C18's acceptance records for its spans), whose accepted proposal is not on disk, so the native preview cannot excise against it.
- It is deferred, not decided. The runtime refuses Rage Damage on an Unarmed Strike rather than add a bonus to an untyped amount (`V37`).

**What Heroic Inspiration does** (:413-:419: reroll a die).
- Accepted prose, unchanged.

**The GM's awards** (:423) **and the start-of-day example** (:425).
- Accepted prose, unchanged.

**The glossary's Heroic Inspiration entry** (:865-:869).
- It restates :419 and :421 and agrees with the typed reading.
- It sits in `rules-glossary-completion`, another batch whose accepted proposal is not on disk.

**Fighter Champion's Heroic Warrior** (`classes.md`:4807).
- A subclass feature above the delivered advancement.

**The Monk's Unarmored Defense (:5072) and Draconic Resilience (:8572).**
- Separate features, not asked for; the combat runtime keeps them refused.

`V34` checks that every SRD line naming Heroic Inspiration is typed or listed here. `V36` checks that "base Armor Class equals" is printed on exactly :260, :5072 and :8572.

## Authority

- **Every typed fact is printed SRD text.** No Afterworlds ruling is written into the oracle.
- **The fresh-hour ruling is the Owner's, as relayed, not the SRD's.**
  - It is quoted verbatim from `docs/architecture/issue-15d-srd-playability.md` at `0dbd5ff0`, and checked by `git show` (`V43`).
  - C19 types `if_rested_at_least_hours: 1` and no counting basis.
- **The enemy rule gets no new fact.** It stays `prose_bound` / `gamemaster_latitude`, byte-identical.
- **Rage's elapsed time and 10-minute cap are settled.** See `../candidate-c18/ELAPSED-TIME-ADDENDUM.md` (`V45`).
- **No new Known Unknown or Owner Decision.** An unarmored Barbarian's choice of base AC is the player's, as the SRD prints ("must choose"). The runtime records the choice or asks for it; it is not a ruling.

## Schema 31

Schema 31 was minted in commits `2738fdf9`, `38017ca8`, `cc201dc` and `f1dacc0`. Its hash is `a7a29f4e…3234c`, and lift `5d-lift-schema-30-to-31` takes recorded C18 there. It adds:

- **Families (eleven):** `attack_damage_bonus`, `effect_prohibition`, `rest_start_requirement`, `rest_minimum_duration`, `rest_interruption`, `rest_resumption`, `rest_activity`, `rest_alternative`, `heroic_inspiration_gain`, `heroic_inspiration_limit` and `unarmored_armor_class`.
- **Vocabularies (six):** `AttackMadeWith`, `EffectProhibition`, `RestInterruptionEvent`, `RestActivityLevel`, `RestAlternativeActivity` and `InspirationRecipient`.
- **Value objects (two):** `LevelBonus` and `RestInterrupter`.

`damage_response` is reused as accepted. `base_armor_class` could not carry Constitution or a Shield, and widening it would change an accepted family's shape. So `unarmored_armor_class` is new.

The placement rules are single-sourced in `validation.feature_effect_placement_violations`, which the Rules Package override path also asks:

- the Rage families and `unarmored_armor_class` sit only on a class feature;
- the rest families sit only on a glossary rule;
- `rest_alternative` and `heroic_inspiration_gain` sit only on a species;
- `heroic_inspiration_limit` sits only on a general rule;
- each family appears at most once per component.

## Run

```
python review-15d-m1/candidate-c19/derive_c19.py
python review-15d-m1/candidate-c19/validate_c19.py
```

`derive_c19.py` refuses a base that:

- is not recorded C18 at schema 30;
- lacks any C17 or C18 fact;
- already holds a C19 fact.

A non-recorded base may be written only outside this directory, marked `dry_run_base`. `validate_c19.py` fails such a candidate on `base_is_the_recorded_c18`.

The native preview of this candidate is in `../native-c19/`.

## Not done

- Codex verification.
- Any runtime reader in this packet.
- Acceptance, recording, selector change or publication of C19.
- A push.
