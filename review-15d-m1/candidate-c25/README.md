# CRD Issue 15d (#231): raw candidate C25, the GameMaster's Heroic Inspiration award, Aura of Protection, its Expansion, Auras of Courage and Devotion, and Mindless Rage

**Status: raw candidate, for review only.**
- Schema 37 is **not** in the shared tree. It lives in a sandbox copy of `src` for the native preview (`../native-c25/schema37.patch` applied to `fb8428f3`). In the shared tree, recorded C24 stays selected.
- Nothing is accepted, recorded or published.
- The base is the **recorded C24** oracle (`srd-5-2-1-corpus-8781d4e0-a3b-c24.json`, SHA-256 `b7216657…acdb`, schema 36).

## Files

| File | SHA-256 | Role |
| --- | --- | --- |
| `c25.json` | `3435a95732131d86d15a0b089c6818bc208d7f7dec780b9391d8bee17fca1974` | Raw candidate |
| `derive_c25.py` | `d781bc5071dcc9731ff6924d114a6b59f12a5e823ae8fbe67b9e6625aa2cbc45` | Deriver (stdlib) |
| `reviewed.json` | `3dd33eb62c018ed6b9aed5ecef7d903819db2dcbd78ac3f543e64b19460c1fcd` | Readings, left prose, deferrals and superseded deferrals |
| `validate_c25.py` | `f5f47c5d42607520c6dd9158d9952f36cbf628866b915052478ffdcd4684a227` | Independent validator (stdlib) |
| `validation.json` | `b1830ac90b71de2d79ebcbacb0a5b1c8134783c119a9fc1c157d5679fc2f2c8b` | 28 checks pass; 44 seeded mutations refused, each by its named check |

## Contents: 8 facts on 6 components in 2 batches

| Component | Batch | Facts | Source |
| --- | --- | --- | --- |
| `play.d20_tests/gaining_heroic_inspiration` (keeps its `gamemaster_latitude` reason) | `checks-actions-rests` | `heroic_inspiration_award {}` (no field) | `playing-the-game.md`:423, first clause only |
| `classes.paladin.aura_of_protection/aura_of_protection` | `classes` | `feature_aura {emanation_ft: 10, inactive_while_holder_has: incapacitated}` (two sentences, two sources); `aura_save_bonus {modifier: charisma, minimum: 1}`; `aura_benefit_exclusivity {at_most: 1, beneficiary_chooses: true}` | `classes.md`:5623, :5625, :5627 |
| `classes.paladin.aura_expansion/aura_expansion` | `classes` | `aura_size_replacement {of: aura_of_protection/aura_of_protection, emanation_ft: 30}` | `classes.md`:5647 |
| `classes.paladin.aura_of_courage/aura_of_courage` | `classes` | `aura_condition_immunity {frightened, aura: aura_of_protection/aura_of_protection}` (two sentences, two sources) | `classes.md`:5635 |
| `classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion` (stays `mixed`, beside its `progression_entry` 7) | `classes` | `aura_condition_immunity {charmed, aura: aura_of_protection/aura_of_protection}` (two sentences, two sources) | `classes.md`:5978 |
| `classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage` (stays `mixed`, beside its `progression_entry` 6) | `classes` | `condition_immunity_while_active {[charmed, frightened], while_active: classes.barbarian.rage/rage}` (two sentences, two sources) | `classes.md`:361 |

Four components move from `prose_bound` to `mixed`. Two that were already `mixed` gain facts.

Clauses that stay prose:
- `playing-the-game.md`:423 after the permission: "for a variety of reasons…" is the GameMaster's latitude. The component keeps its accepted `gamemaster_latitude` reason; seven recorded `mixed` components already carry it.
- `playing-the-game.md`:425, a cross-reference to gains typed where they are printed (Human, C19; Heroic Warrior, C24).
- `classes.md`:5623, "protective, unseeable". No rule of play reads whether the aura can be seen.

Deferrals superseded by name:
- C19 `not_in_this_candidate` `playing-the-game.md`:423, :425. M1 needs a route for the GameMaster's award (#254 `m1-playtest` README).
- C17 `not_in_this_candidate` `classes.md`:361 (Mindless Rage). M1 now reaches a raging Berserker 6.

Already typed and left unchanged: the cap and duplicate transfer, `play.d20_tests/only_one_heroic_inspiration` `heroic_inspiration_limit {at_most: 1, duplicate_may_go_to: player_character_in_group_who_lacks_it}` (C19, `playing-the-game.md`:421).

## Schema delta (schema 37, `10d8d40c…93ac`)

**New families (7).** Each is a frozen dataclass whose docstring quotes its printed sentence. Why no accepted family fits:
- `heroic_inspiration_award`: no field. It states that the GameMaster may award Heroic Inspiration. `heroic_inspiration_gain` and `heroic_inspiration_turn_gain` are rule-given gains with a trigger; the award has none.
- `feature_aura`: an Emanation from the feature's holder and the condition that turns it off. No accepted family states an area that moves with a creature.
- `aura_save_bonus`: a save bonus for every creature in an aura, from the holder's modifier. `ability_check_bonus` is the holder's own checks.
- `aura_benefit_exclusivity`: how many same-named auras one creature benefits from, and who chooses.
- `aura_size_replacement`: replaces a named aura's size, and only its size.
- `aura_condition_immunity`: an immunity that holds only inside a named aura, and suppresses the condition of an entering ally rather than ending it.
- `condition_immunity_while_active`: an immunity that holds only while a named feature is active, and ends the condition on entry.

The two conditional immunities are deliberately not `condition_effect`. `defense.condition_immune` reads a creature template's `condition_effect` as a standing immunity, so a new family fails closed: no accepted reader credits a Paladin's ally or a Berserker as always immune.

**Not added:** no vocabulary, no vocabulary member, no field on an accepted family. `AbilityScore`, `ConditionKind` and `ComponentReference` are reused.

**Placement and relational rules** (`validation.py`):
- The six class-feature families each sit only on a class feature, at most once per component.
- `heroic_inspiration_award` sits only on a general rule, at most once per component.
- `aura_save_bonus` and `aura_benefit_exclusivity` sit only beside a `feature_aura` on the same component.
- `aura_size_replacement.of` and `aura_condition_immunity.aura` must name a component of this release that holds a `feature_aura`. `condition_immunity_while_active.while_active` must name a component of this release.
- Invariants:
  - every size, minimum and count is at least 1;
  - conditions are named once, in condition order.

## Authority

- **Every typed value is parsed from its printed line.**
  - `validate_c25.py` re-reads each line by its own route: whole-file searches, each checked under its own heading.
  - `native-c25/delta_check.py` parses the facts a third time, by section, and gets the same 8 from the built preview.
- **References** are checked against recorded C24:
  - all three aura references name the one component holding `feature_aura`;
  - Mindless Rage's `while_active` equals accepted Relentless Rage's (C20);
  - the Paladin progression gains the Aura of Protection at 6, Courage at 10 and Expansion at 18.
- **Batches** come from recorded C24's own acceptance records of each component's bound spans: `checks-actions-rests` and `classes`.
- **Accepted proposals:** the C24 packet's `classes` render (SHA `e2bb7b77…b435`, identity `226387df…57ec`) and the C23 packet's `checks-actions-rests` render (SHA `d421e773…6060`, identity `5a0c4b65…381f`). Each identity equals recorded C24's schema anchor and its packet report.
- **Rulings:** only the standing 15d default (follow the SRD; prefer the player-favorable reading where there is no real tradeoff). There are no Owner decisions and no Codex determinations in this candidate.

## Readings to check (`reviewed.json`)

1. The award types only the permission. Whether and why to award stays `gamemaster_latitude`, as C23 read :419.
2. The recipient is a player character, as the glossary's :867 says. It is not a field.
3. An award to a holder is the accepted limit's business. The glossary's :869 omits "in your group"; in Afterworlds that does not differ in play.
4. The Aura of Protection's two sentences are one `feature_aura`, and both are cited.
5. Who is an ally is the scene's, as Dark One's Blessing's "enemy" is (C24).
6. "(minimum bonus of +1)" gives `minimum: 1`, from the holder's Charisma, for every creature covered.
7. With two Auras of Protection, the creature covered chooses which one it benefits from.
8. Aura Expansion replaces only the size; the origin and the Incapacitated rule stay the aura's.
9. Courage and Devotion follow the aura's size and inactivity by naming it.
10. An entering Frightened or Charmed ally is suppressed, not cured.
11. Mindless Rage ends the condition when Rage starts.
12. Mindless Rage names Rage as Relentless Rage does.
13. A conditional immunity is not `condition_effect` (see the schema delta).

## Not in this candidate

- Every C17–C24 fact: carried unchanged.
- The glossary's Heroic Inspiration entry (`rules-glossary.md`:865, :867, :869): it restates :419 and :421, both typed. A second copy would give readers two limits.
- Smite of Protection and Holy Nimbus (`classes.md`:5982, :5986): not M1. The Holy Nimbus refusal stays.
- Bard Countercharm (`classes.md`:876) and Improve Fate (`feats.md`:139): ally-save contributors, not auras. Their refusals stay.
- Monk Superior Defense (`classes.md`:5173): Monk 18, M4. It needs a turn-start Focus Point activation no accepted family states. `adapter.refuse_superior_defense` stays.
- Shield Guardian Bound (`monsters-A-Z.md`:15129) and Nightmare Confer Fire Resistance (:12322): executing either needs a recorded wearer or rider, which no state names. A fact alone removes no over-hold. The by-name refusals stay.
- Troll Loathsome Limbs (:17246) beyond its typed 4/Day: needs per-turn Slashing, limb and Exhaustion state (M2).

## Reproduce

```
venv/Scripts/python.exe review-15d-m1/candidate-c25/derive_c25.py     # writes c25.json
venv/Scripts/python.exe review-15d-m1/candidate-c25/validate_c25.py   # writes validation.json
```

Both renders are git-ignored write-once outputs of the C23 and C24 native packets in this checkout. If either is moved or changed, the check `accepted_proposals_of_both_batches_are_on_disk_and_anchored` fails by name.
