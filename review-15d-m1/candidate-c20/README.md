# C20: Feral Instinct, Relentless Rage, Persistent Rage and the Hit Point ceiling (CRD Issue 15d, #231)

**Status: raw candidate, derived from recorded C19. Nothing is accepted, recorded, installed or switched on.**

**Revision 2.** This revision adds Feral Instinct's Initiative Advantage (`classes.md`:300), a hard dependency of actual Initiative for Barbarian 7+. It also records the rulings on the two questions revision 1 held open, under `rulings`. The five reviewed facts, their sources and spans are unchanged. Feral Instinct reuses the accepted `advantage` family, so schema 32 is unchanged.

- `c20.json` has SHA-256 `4ecaca8de003fe5ddde457da590069c1149c3a6a90db22d594f63bbdef36bd3e`.
  - Revision 1 was `576cd96b…dccc9`.
  - Revision 2's first commit (`93ff834`) held `09cffc49…`. It attributed the ordering ruling to the Owner and was corrected here; no fact changed.
  - It was derived from recorded C19 `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7` (oracle identity `245a05a4…0007`, projection `4b8a3123-4f46-55f8-9692-fa6e31a940ae`).
  - Its schema is 32, `0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25`, minted in commit `1713af3` with lift `5d-lift-schema-31-to-32`. Feral Instinct did not change it.
- `validate_c20.py` passes all 37 numbered checks, `V01` to `V37`.
  - Its output is `validation.json`, SHA-256 `1db0ac7bec25d35434cc5b86b1aa82b06042a493cd24a3023d1495e8bbf0141a`.
  - Checks were renumbered from revision 1:
    - revision 1 `V20`–`V22` → `V22`–`V24`;
    - `V23` → `V25`;
    - `V24`–`V33` → `V27`–`V36`.
    - `V20`, `V21`, `V26` and `V37` are new.
  - It shares no code with `derive_c20.py`. The deriver finds lines by section and wording. The validator reads fixed line numbers and compares against payloads written out by hand.
  - New checks:
    - `V20`/`V21`: Feral's payload and line.
    - `V25`: five new families plus the reused `advantage`, which is already in the base.
    - `V26`: Feral's payload is a fact recorded on `glossary.invisible/surprise`.
    - `V34`/`V35`: the rulings, each attributed to its source, in no fact.
    - `V37`: every SRD "Feral Instinct" line is the table row or left prose, and recorded C19's progression holds the level-7 gain.
  - It also runs 22 seeded mutations, and each is refused by a named check (`seeded_mutations_refused`). `dropped_fact` now drops the ceiling by family, so it no longer duplicates `feral_dropped`. The eight new ones:
    - Feral Instinct as Disadvantage;
    - Feral Instinct as `against_subject`;
    - Feral Instinct dropped;
    - the `:298` prose row dropped;
    - `advantage` claimed as a new family;
    - the regain order reversed;
    - the ordering attributed to the Owner;
    - the hidden-damage ruling dropped.

## In plain words

C17 to C19 typed Rage itself. Its Barbarian 11 and 15 improvements stayed prose. C20 types exactly those from the printed SRD, plus two more rules:

- the one general rule a Relentless success needs: Hit Points never exceed the maximum;
- Feral Instinct at Barbarian 7, without which a Barbarian's actual Initiative roll is wrong.

| Component | Fact | Source |
| --- | --- | --- |
| `classes.barbarian.relentless_rage/relentless_rage` | `zero_hit_point_save_option {while_active: rage/rage, save: constitution, dc: 10, dc_increase_per_later_use: 5, dc_resets_on_finishing: [short_rest, long_rest], hit_points_on_success: {class_record_key: classes.barbarian, times: 2}}` | `classes.md`:315, :317 |
| `classes.barbarian.persistent_rage/persistent_rage` | `feature_use_restoration {uses_of: rage/rage, on: rolling_initiative, not_again_until_finishing: long_rest}` | :329 |
| same | `effect_duration_replacement {of: rage/duration, lasts: {10, minute, or_until: null}}` | :331 |
| same | `effect_ends_early_replacement {of: rage/duration, when: [unconscious, heavy armor]}` | :331 |
| `play.damage_and_healing/receiving_healing` | `hit_point_ceiling {at_most: hit_point_maximum}` | `playing-the-game.md`:1205 |
| `classes.barbarian.feral_instinct/feral_instinct` | `advantage {roll: {ability: null, actor: subject, context: initiative}, state: advantage}`, the accepted family, byte-identical to the fact recorded on `glossary.invisible/surprise` | `classes.md`:300 |

Four components move from `prose_bound` to `mixed`. They come from two batches:

- `classes`: the three Barbarian features;
- `combat-damage-breaking`: the ceiling. This batch is untouched by revision 2.

Rage's own facts (`rage/rage` `feature_uses`, `rage/duration` `effect_lasts`, `effect_ends_early`, `effect_extension`, `effect_maximum_duration`) are **referenced, not edited**. The replacements say, for the holder of the feature, which of them no longer applies. Schema validation requires each reference to name another class feature's component of this release that holds the family it changes.

## Exact source spans

| File:line | Exact text typed | Span in the accepted proposal |
| --- | --- | --- |
| `classes.md`:300 | "Your instincts are so honed that you have Advantage on Initiative rolls." | `4a6cffd0-b0aa-5c55-bf86-109fb1a69e35` |
| `classes.md`:315 | "If you drop to 0 Hit Points while your Rage is active and don't die outright, you can make a DC 10 Constitution saving throw. If you succeed, your Hit Points instead change to a number equal to twice your Barbarian level." | `db67f0d3-cb6a-552b-9d80-9f7ba03edd6a` |
| `classes.md`:317 | "Each time you use this feature after the first, the DC increases by 5. When you finish a Short or Long Rest, the DC resets to 10." | `08d2b7ab-3658-5474-9216-92e9cb7590fc` |
| `classes.md`:329 | "When you roll Initiative, you can regain all expended uses of Rage. After you regain uses of Rage in this way, you can't do so again until you finish a Long Rest." | `e3b3289b-f387-5573-bde5-d7b81eb689f9` |
| `classes.md`:331 | "it now lasts for 10 minutes without you needing to do anything to extend it from round to round." and "Your Rage ends early if you have the Unconscious condition (not just the Incapacitated condition) or don Heavy armor." | `843f1daf-bac7-5ccf-bef9-6d55d2f2a7ef` |
| `playing-the-game.md`:1205 | "Your Hit Points can't exceed your Hit Point maximum" | `aae9ae8f-214e-5adc-8c26-a2bf1ce0b0bd` |

Left as prose:

- the feature headings :298, :313 and :327 (feature gain is already typed by progression rows :122, :154 and :186);
- the introductory sentence of :315, "Your Rage can keep you fighting despite grievous wounds.";
- the rest of `playing-the-game.md`:1205 beside the typed cap: adding restored Hit Points to current Hit Points, "so any Hit Points regained in excess of the maximum are lost", and the worked example. Healing arithmetic is not typed here.

## Source pins

| File (under `docs/sources/community/dnd-5e-srd-markdown/` unless a path is given) | SHA-256 |
| --- | --- |
| `classes.md` | `2012dfa34600116f1e0d8383012e8cc597404bfad4d2e985145746bc4980e5bb` |
| `playing-the-game.md` | `7110c6ed7dca81776a346cd03665011aabc7ff11db8d85d6c010e7b7d473de76` |
| `review-15d-m1/candidate-c19/c19.json` | `14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d` |
| `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c19.json` | `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7` |

## Rulings (recorded in `rulings`; runtime-owned, no fact field)

All three come from the governing instruction, which relays them. Quotes are the instruction's wording.

- **Default for 15d** (the Owner's direction): "use the SRD first, if still unclear prefer the player-favorable outcome wherever no player would prefer worse. Escalate only meaningful unresolved tradeoffs."
- **Initiative regain vs. rest interruption** (open in revision 1). Codex determined this under the Owner's 15d direction; it is not an Owner ruling.
  - The instruction's wording: "Codex determines automatic earned interruption credit first, then optional Persistent regain for remaining spent uses, no expenditure when full. Preserve fresh-hour and 10-minute rules."
  - No ordering field is typed.
- **Relentless save after hidden damage** (held open in revision 1): the Owner's choice A.
  - The instruction's wording: "after hidden damage would drop a raging Barbarian to zero without outright death, ask immediately about the optional Relentless save. Reveal only the character consequence and own choice, never hidden source, attack, roll, DC of hidden attack, damage breakdown or modifier."
  - The fact has no timing or visibility field, and the ruling adds none.

## For the reviewer

These are in `c20.json` under `readings_to_check` and `not_in_this_candidate`.

- **Feral Instinct** (`feral_instinct_initiative_advantage`):
  - It reuses the accepted `advantage` family.
  - `ability` is null, as in the recorded Invisible fact; the context names the roll.
  - The sentence states no condition.
  - The runtime peer confirmed the contract: selection by record and component, refusal when untyped or of another shape.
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
  - `regain_only_if_expended`: consistent with the ordering ruling's "no expenditure when full".
  - `class_level_times_two`.
  - `dont_die_outright`: the accepted Instant Death rules are checked first; the fact has no field for it.
  - `persistent_replaces_duration`: the extension and the 10-minute maximum stay recorded.
- **Out of scope:** Orc Relentless Endurance (`character-origins.md`:323) and Ranger Relentless Hunter (`classes.md`:6394).

## Reproduce

```
python review-15d-m1/candidate-c20/derive_c20.py      # 6 facts, 4 handling moves, recorded base
python review-15d-m1/candidate-c20/validate_c20.py    # all 37 numbered checks passed; 22 seeded mutations refused
```
