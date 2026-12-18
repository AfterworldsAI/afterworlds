# CRD Issue 15d (#231) M1: Owner playtest and exit matrix

Evidence for milestone 1. This note:
* accepts nothing, closes no inventory row and claims no M1 exit;
* publishes and activates nothing, and contacts no live provider.

**Baseline.** `6512ce5c` (#253 merged) plus this batch, as delivered in its
PR from `crd-15d/m1-playtest-readiness`.

**Evidence levels.** Every result named here is a focused diagnostic
(`scripts/run_focused_tests.py`). Each slice ran its own while the batch was
being integrated. The integrated evidence is the PR's CI and the inventory
refresh's linked-evidence run. This note anticipates neither.

**Binding.** The selected C24. Package `1299484e-…`, release
`5.2.1-corpus.8781d4e0-a3b`, projection
`6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`, empty override set `521a6242-…`.
`CERTIFIED_RELEASE` is unchanged. The batch moves the adapter from
`15b-d20-20` to `-21` and the manifest from `15b-manifest-16` to `-17`
(`../m1-playtest-cert/README.md`). No executable operation's governing set
moved.

**Inventory.**
* At `6512ce5c`: oracle `srd-5-2-1-corpus-8781d4e0-a3b-c24.json` (sha256
  `b7216657…acdb`, schema 36); 5803 rows; 86 `guarded_refusal`, 5717 `open`,
  0 `playable`; proofs bound to `-20`/`-16`.
* The batch's refresh (`../m1-playtest-inventory/`):
  * rebinds to `-21`/`-17`;
  * links this batch's witnesses;
  * moves three rows from `open` to `guarded_refusal`: Aura of Devotion,
    Aura of Protection and the Troll.
* **Expected after the refresh: 89 `guarded_refusal`, 5714 `open`.** These
  counts hold only if the refresh runs and its checks pass.

**Files here.**
* `README.md`: this note.
* `initiative-336.md`: generated.
* `ac2_nodes.txt`.
* `owner_bodies.py`.
* `priority-evidence.md`: **historical only**. A snapshot of the 23 rows'
  linked IDs (471 of 471 passed), taken before the batch's combat,
  bystander, sheet and certification changes. It is superseded by the
  refresh's linked-evidence run.
* `priority_evidence.py`, `initiative_table.py`: the scripts that generated
  them.

**Sibling notes in this batch.** Each records its own slice. Where one
lists a gap that a later slice closed, this note and the docs' current
sections supersede it.

| Slice | Note | Superseded in it |
|---|---|---|
| Combat: auras, Mindless Rage, Loathsome Limbs, save naming | `../m1-playtest-combat/README.md` | Bound/Confer `not_probed`; `superior_defense` silent; "no version change" (the batch moved to `-21`/`-17`) |
| Bystanders: Bound, Confer Fire Resistance, the fall guard, the unchosen Fiend Warlock | `../m1-playtest-bystanders/README.md` | its first "falls do not call this check" (closed by its own follow-up 2); its last residual, "opportunity-triggered fall has no delivered-Turn witness" (contradicted by its follow-up 2) |
| Falls: Slow Fall in an encounter, fall guards | `../m1-playtest-falls/README.md` | "`glossary.reaction` is not certified; `ADAPTER_VERSION` should move" (done by cert) |
| Fall certification | `../m1-playtest-cert/README.md` | the AC1 `loathsome_limbs` failure seen mid-edit |
| Sheets: subclass picker, Order gate, play guard | `../m1-playtest-sheet/README.md` | — |
| Crosswalk defenses, armor-change pricer fix | `../m1-priority-defenses/README.md` | the `stroke_of_luck` catalogue text (corrected) |
| AC1 reconciliation | `docs/architecture/issue-15d-ac1-contributor-comparison.md`, "M1 AC1 reconciliation after peer integrations" | — |

## 1. Owner playtest

The issue asks the M1 playtest to: create and advance a character; repair
an inconsistent sheet; exercise a formerly silent defense; and start a
fight with a previously refused creature.

### What the player path can reach

1. **Create and correct at setup.** The setup screen names each fault in
   the candidate, and Accept refuses it.
   * The correction is the GameMaster's next proposal, or the Sojourner's
     origin pick ("Record my choice").
   * Nothing is stored until a legal Accept.
2. **Advance.** Advancement takes these steps:
   1. the GameMaster awards Experience Points;
   2. the player chooses **Level up** and **Confirm level**;
   3. preview, confirm and reload.
3. **Repair is legacy-only.** Setup names every fault sheet repair fixes,
   and the revision gate refuses any new one. This covers grants, the
   maximum, a missing subclass and the Order role. A sheet that needs
   repair therefore exists only:
   * as a legacy sheet stored before a check;
   * through test-only seeding.
4. **Live play has no store.** No store exists for live-GM play on C24.
   * Every witness builds a disposable published store in a temp directory.
   * Publishing or activating C24 for play is outside this work.
5. **Live prompts are unproven.** Every witness scripts the setup Writer
   (v2) and the GameMaster (adjudication v47).
6. **Frontend.** The Owner ran it on Node 22: 251 passed
   (`../m1-playtest-sheet/README.md`).

### Scripted playtest

```powershell
venv\Scripts\python.exe scripts/run_focused_tests.py --check tests/ingestion/mechanical/test_m1_playtest_on_published_release.py tests/ingestion/mechanical/test_m1_playtest_on_published_release.py
```

One story runs on the real `create_app`, the production resolver,
readiness and binding, against a temporary published C24 store.
* Scripted: the provider transport (`rpg_spine`) and the backend dice.
* Every step is a player or GameMaster HTTP surface, except two lines
  marked `TEST-ONLY SEEDING`.

| Step | Surface | Checked |
|---|---|---|
| 1. Create | `POST /turns` (setup Writer) → `GET /rpg/setup` → `POST /rpg/setup/accept-character`; `RpgSetupPanel` | (a) Dwarf Fighter 1, maximum 11, no Poison Resistance: both faults named; Accept returns `422`; nothing stored. (b) Swim Speed and Fire Resistance invented on the Dwarf's own sources: both named; `422`; nothing stored. (c) The legal sheet is accepted and setup completes to `in_play` on C24. |
| 2. Encounter | `start_encounter` with newcomers | The Archmage, outside the pre-correction `DEXTERITY_ONLY` roster, enters with its printed `+7` on a d20 of 1. |
| 3. Defense | `creature_attack` (Venomous Snake, Bite) | **Seeded:** the stored sheet omits Poison Resistance; `grant_problems` names it. The Poison part is halved from the typed grant (5 of 6, `resistance` audited). |
| 4. Repair (grant) | `POST /rpg/sheet/repair`; `RpgSheetPanel` | Preview writes nothing; confirm adds Dwarven Resilience at revision +1; reload clean. |
| 5. Advance | `experience_award` 300 → `POST /rpg/sheet/advance` | Preview writes nothing. Confirm: level 2, maximum 20, current HP unchanged. Old revision: `409 sheet_revision_stale`. Fresh revision: `422 validation_failed`, its problems equal to `advancement_blockers` (300 XP does not reach level 3), nothing written. Reloaded through `load_turn_character`: readiness clean; `price_character` walk 30, swim 0, no hold; `defense.armor_class` 10 + Dex; Poison only; trait, proficiency, AC and HP legality empty; maximum 20 persisted. |
| 6. Repair (maximum) | `POST /rpg/sheet/repair` with `hit_point_evidence` | **Seeded:** legacy maximum 30, no evidence. Named, with asks for levels 1 and 2. Preview shows 30 → 20. Confirm persists `(level_1, fixed)` and 20 on C24. |

Focused diagnostic: 1 passed on `-21`/`-17`.

Not witnessed here:
* armor or a Shield on Armor Class, because setup creates no items;
* a field fault introduced by a real level gain. None exists, because a
  gain touches none of those fields, so the `advance` gate's refusal of one
  is witnessed only by injection elsewhere.

### Hands-on in the built app

This follows `docs/architecture/crd-issue-21-demo-guide.md`, "Manual
walkthrough", on `scripts/e2e_spine_server.py`. That launcher runs the real
app with a scripted provider transport and real dice. It was read for this
note, not launched.

1. Build the frontend: `cd frontend && npm ci && npm run build`.
2. Generate the setup bodies:
   `python review-15d-m1/m1-playtest/owner_bodies.py`.
3. Start the server: `PYTHONPATH="src;." python scripts/e2e_spine_server.py --port 8003`.
   Then open <http://127.0.0.1:8003> and `POST /__e2e__/access/hosted`.
4. **Create.** Start an RPG story, then **Confirm world** and **Use this
   Rules Package**.
   1. Queue `setup-writer-illegal.json` to
      `/__e2e__/provider/rpg_setup_writer` and send a message. The faults
      are listed and **Accept character** is disabled.
   2. Queue `setup-writer-legal.json` and send again.
   3. Accept, save the configuration, then **Complete setup**.
5. **Encounter, defense, advance.** Queue the test's GameMaster proposals to
   `/__e2e__/provider/rpg_adjudication` as `{"tool_input": {...}}`.
   * The sheet id comes from `GET /__e2e__/stories/{id}/character`; the
     creature ids from `GET /api/stories/{id}/scene`.
   * Dice are random, so the Bite may miss.
   * Then use **Level up** and **Confirm level**.
6. **Repair.** Not reachable without a legacy sheet (point 3 above). The
   setup screen's origin pick is reachable: queue a Dragonborn, Elf or
   Tiefling sheet without its choice.

## 2. Exit matrix: the 23 priority findings

Columns:
* **Disp.**: the disposition at `6512ce5c`, then the refresh's expected
  disposition where it changes.
* **Linked at base**: the number of IDs the inventory links at `6512ce5c`.
* **Batch witnesses**: the new node IDs the refresh links.
* **Evidence status**: what the evidence shows, measured against the
  issue's wording ("a witnessed correct result or a precise, tested refusal
  before any incorrect result or mutation"). It is not an exit claim.

| Row | Disp. | Linked at base | Batch witnesses | Evidence status | Limits |
|---|---|---|---|---|---|
| `character_origins.dwarf/dwarven_resilience` | guarded | 17 | playtest steps 1, 3–5 (HTTP) | correct result | — |
| `feats.boon_of_the_night_spirit/shadowy_form` | guarded | 15 | `test_m1_priority_defenses.py::test_shadowy_form_halves_by_light_but_never_psychic_or_radiant[*]`, `::test_a_pit_fall_with_no_light_on_a_night_spirit[*]` | Dim/Bright and Psychic/Radiant correct (Turn); unknown light refused before the die | Darkness is masked on attack routes by the sight guard (seam witness only) |
| `classes.cleric.divine_order/thaumaturge` | guarded | 50 | `test_order_role_sheet.py::test_an_actual_level_gain_runs_the_order_gate` | correct when the role is proven; refused otherwise (Turn) | The bonus needs a typed fact |
| `classes.druid.primal_order/magician` | guarded | 47 | as Thaumaturge | as Thaumaturge | as Thaumaturge |
| `classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion` | open → guarded | 8 | `test_m1_contributor_turns.py::test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die[aura-of-devotion]`; AC1 `test_dropping_aura_of_devotion_is_reported` | Paladin 3–6 saves; from 7, every applicable save and no-save Charmed hit, on the holder or a named ally, is refused before any die | The Immunity is not executed |
| `classes.paladin.aura_of_protection/aura_of_protection` | open → guarded | 46 | holder's own save (`../m1-playtest-combat/README.md`) | refused before any die wherever it could change a save; out of range, or below Paladin 6, the save rolls | The bonus is not executed. The ally check uses every aura, so it will over-refuse once the bonus executes |
| `classes.barbarian.unarmored_defense/unarmored_defense` | guarded | 21 | — | correct result (Turn) | magic items and effects refuse |
| `classes.monk.unarmored_defense/unarmored_defense` | guarded | 10 | `test_m1_priority_defenses.py::test_a_scimitar_reads_a_monks_armor_class[*]` | correct result (Turn, Monk 2) | Monk 3+ masked by Deflect Attacks |
| `monsters.zombies.zombie/traits` | guarded | 41 | — | correct result (HTTP) | an aura in range refuses |
| `monsters.troll.troll/traits` | open → guarded | 44 | `test_m1_contributor_turns.py::test_a_longsword_on_a_troll_and_loathsome_limbs[*]`; `test_regeneration.py::test_loathsome_limbs_caps_slashing_and_never_holds_other_damage`; AC1 `test_bypassing_loathsome_limbs_is_reported` | Regeneration correct; Slashing that could complete Loathsome Limbs refused before any die | Limbs is not executed. **Over-holds:** a d8+ Slashing weapon never runs, and after any damage all Slashing is held until the Troll is at its maximum |
| `magic_items.ring_of_feather_falling/…` | guarded | 14 | `test_fall_certification.py` | correct result | > 60 ft refused |
| `classes.monk.slow_fall/slow_fall` | guarded | 29 | `tests/pipeline/orchestrator/test_falls_encounter_turn.py`; AC1 `test_the_encounter_slow_fall_turns_on_the_read` | used, declined or spent, also in a tracked encounter (Turn) | One plain-move case refuses after the die; the Turn fails closed and nothing is written |
| `glossary.falling/fall_damage` | guarded | 22 | `test_falls_encounter_turn.py`; `test_fall_certification.py`, `test_fall_certification_turn.py`; `test_shared_damage_fall_turn.py` | correct result; uncertified or Bound-covered falls refused before the die | Bound's 60 ft is measured from the whole route, so it can over-refuse |
| `character_origins.halfling/luck` | guarded | 26 | — | correct result (Turn) | — |
| `classes.rogue.stroke_of_luck/stroke_of_luck` | guarded | 4 | `test_m1_priority_defenses.py::test_a_rogues_attack_and_stroke_of_luck[*]` | refused before any die (Turn) | the replacement is not executed; Initiative is masked by Thief's Reflexes |
| `classes.rogue.sneak_attack/sneak_attack` | guarded | 12 | — | refused by name (Turn) | the extra damage is M2 |
| `glossary.heroic_inspiration/heroic_inspiration` | open | 9 | `test_rest.py::test_human_resourceful_gives_heroic_inspiration_in_the_same_record`, `::test_resourceful_fails_safe_on_its_authority_and_state` | reroll, spend and Resourceful correct | **The GameMaster's award has no route.** It needs a prompt-contract and manifest change |
| `character_origins.orc/relentless_endurance` | guarded | 43 | — | correct result (Turn) | routes that cannot ask over-refuse |
| `character_origins.goliath/giant_ancestry` | guarded | 11 | `test_m1_priority_defenses.py::test_a_scimitar_against_a_goliath_by_ancestry[*]`, `::test_a_goliaths_club_attack_by_ancestry[*]` | refused by ancestry, with forced-miss controls (Turn) | use or decline is not executed |
| `classes.ranger.hunter.defensive_tactics/…` | guarded | 5 | `test_m1_priority_defenses.py::test_a_scimitar_against_a_hunter_and_defensive_tactics[*]` | refused before any die at Ranger 7; Ranger 6 hits (Turn) | — |
| `classes.fighter.champion.survivor/heroic_rally` | guarded | 17 | `test_unchosen_subclass_play.py` | correct result (Turn) | — |
| `classes.fighter.champion.remarkable_athlete/…` | guarded | 10 | `test_subclass_pick.py::test_a_fighter_3_picks_the_champion_through_the_sheet` | Initiative Advantage correct | Athletics masked by Tactical Mind (M2) |
| `classes.rogue.thief.thiefs_reflexes/…` | guarded | 7 | — | refused before any die (Turn) | — |

### Crosswalk: the issue's "First proof that matters"

| Clause | Evidence | Where |
|---|---|---|
| Poison on a Dwarf with an omitted response | witnessed (HTTP) | playtest step 3 |
| Armor changed at a movement boundary | witnessed live, after fixing a production defect (the pricer dropped holdings) | `../m1-priority-defenses/README.md` |
| Reject an inconsistent maximum, repair, reload | witnessed (HTTP; the repair is seeded) | playtest steps 1, 6 |
| Shadowy Form: light and the Psychic/Radiant exceptions | witnessed; Darkness masked on attacks | `../m1-priority-defenses/README.md` |
| Thaumaturge on Religion vs an unrelated skill | witnessed | `test_order_bonus_turn.py` |
| Devotion Paladin 3 saves; level, trigger, aura | 3–6 save; from 7, refused before any die | `../m1-playtest-combat/README.md` |
| Zombie qualifying vs excluded hits | witnessed | `test_undead_fortitude_on_published_release.py` |
| Troll recovery, suppression, Loathsome Limbs | Regeneration witnessed; Limbs refused, with over-holds | `../m1-playtest-combat/README.md` |
| Orc and Goliath: use vs decline | Orc witnessed; Goliath refused by ancestry | `../m1-priority-defenses/README.md` |
| Protected vs ordinary falls | witnessed, Slow Fall in an encounter included | `../m1-playtest-falls/README.md` |
| Source-eligible kill benefits (Dark One's Blessing) | carried from #253. Now also an unchosen-subclass Warlock bystander, refused when the drop is possible and unstated | `../m1-fall-drop/README.md`, `../m1-playtest-bystanders/README.md` |
| Defensive Tactics before a Hunter attack | witnessed on a delivered attack | `../m1-priority-defenses/README.md` |
| Luck: check, attack, save, death save | witnessed | `test_reroll_turn.py` |
| An ally's aura in and out of range | refused in range; rolls out of range | `../m1-playtest-combat/README.md` |
| A sourced reroll vs a result replacement | Luck executes; Stroke of Luck refused | as above |
| Earned start-turn benefits | witnessed | `test_champion_turn.py` |

## 3. Initiative: 336 profiles

See `initiative-336.md`, generated at `6512ce5c`.

* Readings: 324 `admitted`, 8 `sunlight`, 4 `unprinted`. 116 profiles were
  outside the pre-correction roster.
* The 332 printed profiles roll their printed modifier in one adapter-level
  loop per door:
  `tests/pipeline/rpg/test_printed_initiative.py::test_every_printed_profile_rolls_its_printed_modifier_through_the_adapter[start_encounter|join_encounter]`.
  * It uses a Wizard and scripted dice.
  * Sunlight is covered both ways in `test_sunlight_at_entry.py`.
* HTTP entry is witnessed for the Archmage (here and in the correction
  module), Gray Ooze, Giant Insect, Goblin Warrior, Venomous Snake and
  Shadow.
* **Limits.**
  * The 4 unprinted profiles and the Avatar of Death enter only as stored
    creatures. Their creating effects are not executed.
  * Interactions beyond entry are not exercised per profile.
  * In this batch, a legacy Fighter 3+ with no subclass has its Initiative
    refused, with a pointer to repair (`../m1-playtest-sheet/README.md`).

## 4. AC1 and AC2

### AC1

Source: `docs/architecture/issue-15d-ac1-contributor-comparison.md`, "M1 AC1
reconciliation after peer integrations".

* Catalogue: 94 rows, 309 hits, 326 cases: 46 executed, 122 refused naming
  the contributor, 9 refused by another named refusal, 149 silent.
* **No applicable case is silent.** Bound and Confer Fire Resistance and
  Superior Defense, which were silent, are refused by name, each with a
  controlled negative.
* Recorded over-holds (inapplicable cases refused by name, each with a
  finding and owner): `loathsome_limbs[7]`, `relentless_endurance[3]`,
  `death_burst[3]`, `greater_magic_resistance[1]`.
* Focused diagnostic: the comparison with `test_shared_damage.py` and
  `test_m1_priority_defenses.py`, 270 passed. The probe-versus-catalogue
  diff shows no mismatches.
* Witnessed outside the probes:
  * Bound on falls, by `test_shared_damage_fall_turn.py`;
  * the unchosen Fiend Warlock bystander, by
    `test_unchosen_fiend_bystander.py`.
* **Recurrence protection.**
  * The comparison fails on drift from the catalogue.
  * The catalogue is a hand-maintained source scan. A contributor that no
    scan pattern matches stays invisible.

### AC2

Key:
* **P**: this playtest, over HTTP.
* **b**: a service or seam on a real database.
* "SR" stands for `tests/services/dnd5e_state/`.

The five-field audit is in `../m1-playtest-sheet/README.md`; more IDs are in
`ac2_nodes.txt`.

| Field | Creation: reject, then accept | Advancement: valid | Advancement: reject | Repair |
|---|---|---|---|---|
| Speed | **P** (invented Swim); SR `test_trait_legality.py::test_setup_names_the_faults` (b) | **P** (`price_character`, `speed_hold`) | `test_trait_grant_evidence.py::test_a_revision_adding_either_new_fault_is_refused_unwritten` (b) | `test_trait_legality.py::test_a_stored_fault_gains_a_level_and_the_player_removes_it` (b) |
| Maximum HP | **P** (11 vs 12); `test_sheet_revision.py::test_setup_shows_an_illegal_maximum_and_accepts_the_correction` (b) | **P**; `test_xp_advancement_on_published_release.py` | `test_sheet_advancement.py::test_refusals_write_nothing` (b) | **P** (seeded); `test_sheet_repair.py` (b) |
| Base AC | `test_base_armor_class_legality.py::test_accept_refuses_an_invented_base_and_stores_the_corrected_one` (b) | **P** (`defense.armor_class`, unarmored) | `::test_a_revision_may_not_add_an_invented_base` (b) | `::test_a_stored_invented_base_gains_a_level_and_is_repaired_by_the_player` (b) |
| Resistances | **P** (omitted Poison; invented Fire) | **P** | `test_trait_legality.py::test_a_revision_may_not_add_a_fault_but_an_old_one_stays` (b) | **P** (seeded); `test_trait_legality.py` (b) |
| Proficiencies | `test_sheet_proficiencies.py::test_setup_names_every_grant_fault_before_accepting` (b) | **P** | `::test_a_revision_that_adds_a_grant_fault_is_refused_unwritten` (b) | `::test_a_stored_sheet_is_repaired_through_the_players_path` (b) |
| Subclass | `test_sheet_derived_legality.py` (b) | `::test_an_early_subclass_kept_does_not_block_a_level` (b) | revision gate (b) | `test_subclass_pick.py` (b) |
| Order role | `test_origin_setup.py` (b) | `test_order_role_sheet.py::test_an_actual_level_gain_runs_the_order_gate` (b) | by injection only | `::test_a_cleric_without_a_role_picks_thaumaturge_through_the_sheet` (b) |

On `advance`, **P** keeps the stale `409` and the player-invalid `422`
apart.

**Not judged:**
* senses, size, languages and condition immunities, which C24 does not
  type;
* Elemental Affinity's resistance;
* subclass acquisitions the sheet cannot yet record (listed in the repair
  preview, not stored).

## 5. Gaps against the M1 exit wording

Each item names its owner where the slice note gives one.

1. **Refused, not executed** (each needs typed facts in a reviewed
   successor, plus state where noted):
   * Aura of Devotion's Immunity;
   * Aura of Protection's bonus;
   * Loathsome Limbs (also needs limb, Exhaustion and use state);
   * Superior Defense (also needs a turn-start offer);
   * Bound and Confer Fire Resistance (also need wearer, rider and grant
     state);
   * Goliath use or decline;
   * Stroke of Luck's replacement.
2. **Heroic Inspiration:** the GameMaster's award has no route (prompt
   contract and manifest). The row stays `open`.
3. **Over-holds that a playtest will meet:**
   * Slashing on Trolls;
   * Bound's route-wide 60 ft on falls;
   * an area effect refused whole when one target is covered;
   * every damaging operation near a living guardian or nightmare needs
     `auras_in_range` stated (`[]` suffices).
4. **Masked, not refused by their own rule:**
   * Shadowy Form in Darkness;
   * Monk 3+ Unarmored Defense;
   * Remarkable Athlete's Athletics;
   * Stroke of Luck on Initiative.
5. **Repair on the player path** serves legacy sheets only (section 1,
   point 3).
6. **Live play:** no authorized store and no live-prompt evidence.

The fall's certification is settled as an engineering reading: adapter-owned
component sets (`capability.FALL_RULES`), under no new operation, surfaced
for review in `../m1-playtest-cert/README.md`. It is not an Owner request.

## Not claimed

* row closures, the M1 exit, or Owner acceptance;
* the inventory refresh's result or the PR's CI result;
* the full suite, coverage, pip-audit, detect-secrets or Codex review;
* publication or activation.
