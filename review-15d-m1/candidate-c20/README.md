# C20: Relentless Rage, Persistent Rage and the Hit Point ceiling (CRD Issue 15d, #231)

**Status: raw candidate, derived from recorded C19. Nothing is accepted, recorded, installed or switched on.**

- `c20.json` has SHA-256 `576cd96b1dbfe600b15be54a8159c7618c716efa816df9cd494ecf30b36dccc9`.
  - It was derived from recorded C19 `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7` (oracle identity `245a05a4…0007`, projection `4b8a3123-4f46-55f8-9692-fa6e31a940ae`).
  - Its schema is 32, `0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25`, minted in commit `1713af3` with lift `5d-lift-schema-31-to-32`.
- `validate_c20.py` passes all 33 numbered checks, `V01` to `V33`, including `V05 base_is_the_recorded_c19` and `V33 the_rest_of_1205_is_named_as_prose`.
  - Its output is `validation.json`, SHA-256 `9a8871ba65a593944b24c22de55b7e037749b246d9ed1b7d4e93f16790f6ac7f`.
  - It shares no code with `derive_c20.py`. The deriver finds lines by section and wording. The validator reads fixed line numbers and compares against payloads written out by hand.
  - It also runs 14 seeded mutations, and each is refused by a named check (recorded under `seeded_mutations_refused`). Examples: DC 15, a step of 10, a Long-Rest-only reset, a Fighter level, a Short-Rest regain limit, a 1-minute duration, Incapacitated as the end, the ceiling moved to `hit_points`, a wrong source line, a dropped reading, a decided Owner question, a dry-run base and a dropped `:1205` prose row.

## In plain words

C17 to C19 typed Rage itself. Its Barbarian 11 and 15 improvements stayed prose. C20 types exactly those from the printed SRD, plus the one general rule a Relentless success needs: Hit Points never exceed the maximum.

| Component | Fact | Source |
| --- | --- | --- |
| `classes.barbarian.relentless_rage/relentless_rage` | `zero_hit_point_save_option {while_active: rage/rage, save: constitution, dc: 10, dc_increase_per_later_use: 5, dc_resets_on_finishing: [short_rest, long_rest], hit_points_on_success: {class_record_key: classes.barbarian, times: 2}}` | `classes.md`:315, :317 |
| `classes.barbarian.persistent_rage/persistent_rage` | `feature_use_restoration {uses_of: rage/rage, on: rolling_initiative, not_again_until_finishing: long_rest}` | :329 |
| same | `effect_duration_replacement {of: rage/duration, lasts: {10, minute, or_until: null}}` | :331 |
| same | `effect_ends_early_replacement {of: rage/duration, when: [unconscious, heavy armor]}` | :331 |
| `play.damage_and_healing/receiving_healing` | `hit_point_ceiling {at_most: hit_point_maximum}` | `playing-the-game.md`:1205 |

Three components move from `prose_bound` to `mixed`. They come from two batches:

- `classes`: the two Barbarian features;
- `combat-damage-breaking`: the ceiling.

Rage's own facts (`rage/rage` `feature_uses`, `rage/duration` `effect_lasts`, `effect_ends_early`, `effect_extension`, `effect_maximum_duration`) are **referenced, not edited**. The replacements say, for the holder of the feature, which of them no longer applies. Schema validation requires each reference to name another class feature's component of this release that holds the family it changes.

## Exact source spans

| File:line | Exact text typed | Span in the accepted proposal |
| --- | --- | --- |
| `classes.md`:315 | "If you drop to 0 Hit Points while your Rage is active and don't die outright, you can make a DC 10 Constitution saving throw. If you succeed, your Hit Points instead change to a number equal to twice your Barbarian level." | `db67f0d3-cb6a-552b-9d80-9f7ba03edd6a` |
| `classes.md`:317 | "Each time you use this feature after the first, the DC increases by 5. When you finish a Short or Long Rest, the DC resets to 10." | `08d2b7ab-3658-5474-9216-92e9cb7590fc` |
| `classes.md`:329 | "When you roll Initiative, you can regain all expended uses of Rage. After you regain uses of Rage in this way, you can't do so again until you finish a Long Rest." | `e3b3289b-f387-5573-bde5-d7b81eb689f9` |
| `classes.md`:331 | "it now lasts for 10 minutes without you needing to do anything to extend it from round to round." and "Your Rage ends early if you have the Unconscious condition (not just the Incapacitated condition) or don Heavy armor." | `843f1daf-bac7-5ccf-bef9-6d55d2f2a7ef` |
| `playing-the-game.md`:1205 | "Your Hit Points can't exceed your Hit Point maximum" | `aae9ae8f-214e-5adc-8c26-a2bf1ce0b0bd` |

Left as prose:

- the feature headings :313 and :327 (feature gain is already typed by progression rows :154 and :186);
- the introductory sentence of :315, "Your Rage can keep you fighting despite grievous wounds.";
- the rest of `playing-the-game.md`:1205 beside the typed cap: adding restored Hit Points to current Hit Points, "so any Hit Points regained in excess of the maximum are lost", and the worked example. Healing arithmetic is not typed here.

## Source pins

| File (under `docs/sources/community/dnd-5e-srd-markdown/` unless a path is given) | SHA-256 |
| --- | --- |
| `classes.md` | `2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb` |
| `playing-the-game.md` | `7110c6ed7dca81776a346cd03665011aabc7ff11db8d85d6c010e7b7d473de76` |
| `review-15d-m1/candidate-c19/c19.json` | `14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d` |
| `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c19.json` | `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7` |

## For the reviewer

These are in `c20.json` (`readings_to_check`, `undecided_policy`, `not_in_this_candidate`). Each is surfaced, not decided in data.

- **Owner Decision needed: Initiative regain vs. rest interruption.**
  - Rolling Initiative stops a rest (`rules-glossary.md`:1045, :1289). A Long Rest of 1 hour or more then grants Short Rest benefits (:1050), which give back one Rage use.
  - Rolling Initiative is also when Persistent Rage offers its regain (:329).
  - Simultaneous Effects (:1297) covers only things that happen "at the same time on a turn".
  - The proposed default is to settle the automatic rest credit first, then offer the election with an explicit opt-out. No ordering field is typed.
- **Held open, referred to the Owner by Codex:** the player-facing timing of the Relentless save after damage from a hidden source. The fact has no timing or visibility field.
- **Hit Point ceiling placement.**
  - :1205 sits in the Healing paragraph. Reading it as a general cap that also holds a set value is a reading.
  - `rules-glossary.md`:891 states the same cap, but its batch's accepted proposal is not on disk to excise against.
  - `playing-the-game.md`:1142 ("from that maximum down to 0") is the sentence the recorded floor `hit_point_bound {minimum_current: 0}` came from. Placing the ceiling beside the floor is equally sound.
  - `hit_point_bound` was not reshaped, because recorded releases hold it.
- **Vocabulary collision:** `HitPointCeiling` and the accepted `DeathThreshold` share the value `hit_point_maximum`. They are listed as context-distinguished in the schema identity test.
- **Other readings:**
  - `instead_change`: a success is not Unconscious, so the Rage continues.
  - `a_use_is_the_save`: the DC goes 10, 15, 20 and so on.
  - `dc_reset_on_short_rest_benefits`.
  - `regain_only_if_expended`.
  - `class_level_times_two`.
  - `dont_die_outright`: the accepted Instant Death rules are checked first; the fact has no field for it.
  - `persistent_replaces_duration`: the extension and the 10-minute maximum stay recorded.
- **Out of scope:** Orc Relentless Endurance (`character-origins.md`:323) and Ranger Relentless Hunter (`classes.md`:6394).

## Reproduce

```
python review-15d-m1/candidate-c20/derive_c20.py      # 5 facts, 3 handling moves, recorded base
python review-15d-m1/candidate-c20/validate_c20.py    # all 33 numbered checks passed; 14 seeded mutations refused
```
