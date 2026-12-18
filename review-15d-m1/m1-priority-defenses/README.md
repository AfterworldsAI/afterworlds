# CRD Issue 15d (#231) M1: priority defenses on production paths

This note covers evidence for the gaps in the "First proof that matters"
crosswalk (`../m1-playtest/README.md`, section 2), and the fix for the
movement-pricer defect that the work found.

| What | File |
|---|---|
| Runtime change (one) | `src/afterworlds/api/pipeline_wiring.py` (`_make_spatial_turn_service.profile_for`) |
| Turn-level tests | `tests/pipeline/orchestrator/test_m1_priority_defenses.py` |
| Live product-app tests | `tests/ingestion/mechanical/test_armor_speed_on_published_release.py` |

No inventory proof links, peer tests, mapper code or shared docs were
changed. The checked-in inventory does not link these node IDs yet.

The worktree read adapter `15b-d20-21` / manifest `15b-manifest-17` (C24,
with a peer-modified `capability.py`). All runs used
`scripts/run_focused_tests.py --check` and are diagnostics only:

| Run | Result |
|---|---|
| Orchestrator file + `tests/api/test_scene.py` + `test_seed_mapper_encounter.py` | **48 passed** |
| Live file | **5 passed** |
| `mypy src/afterworlds/api/pipeline_wiring.py` | clean |

## Fixed: the production move pricer lost the character's holdings

**Defect family:** subject state lost in production wiring.

`profile_for` priced the mover from `TurnCharacter(stored, readiness=(),
index)`, with no `items`. As a result, `spatial_turn.granted_speeds` and
`speed_hold` never saw equipped armor or a Shield. Before the fix:
* Fast Movement applied in Heavy armor.
* Unarmored Movement applied with a Shield.
* The armor-Strength Speed hold never fired.
* An equipment change between moves changed nothing. The earlier strict
  xfail showed 40 ft in Plate, against an expected 30.

**Fix.** `profile_for` now reads the character's authoritative stored
holdings (`holdings.items_held_by`), as `load_turn_character` does.

**Revision safety.** The move commits only with the Turn, and the Turn's
commit recheck (`RpgTurnHold.recheck` → `require_holdings_unchanged`)
compares the holdings revisions the Turn read at its start with the store.
A holdings change at any point after that read therefore fails the Turn
with nothing written. This is shown live below.

### Live evidence (product app, published release, no stubs)

These tests go through `GET /api/stories/{id}/scene` and `POST .../turns`.
Holdings are written by the holdings service (`create_item`, then the CAS
`update_item_use`). Only the GameMaster's empty proposals are scripted.

| Case | Node | Proves |
|---|---|---|
| Barbarian 5, Plate | `test_equipped_armor_prices_the_view_and_a_doff_reprices_it[barbarian-plate]` | View allowance is 30 ft while worn and 40 ft after the CAS unequip. |
| Monk 2, Shield | `...[monk-shield]` | Unarmored Movement: 30 ft with a Shield, 40 ft without. |
| Armor Strength | `test_plate_below_its_strength_holds_the_move` | Barbarian 5 at Strength 13 in Plate (needs 15): the move is held and no square is offered. Unequipped, it walks 40 ft. |
| Actual movement path | `test_a_doff_between_moves_changes_the_actual_walk` | A drawn 40-ft route (around the pit by E3, through the open mill door to J5), no Dash. In Plate it is refused "over the movement budget"; the token and map revision are unchanged. After the CAS unequip, the same route is delivered and the token stands at J5. |
| Rollback | `test_a_holdings_change_during_the_move_turn_rolls_it_back` | Another writer unequips Plate after the Turn priced the move at 30 ft. The commit recheck fails the Turn ("changed during the turn"); the token and map are unchanged and the other writer's change stands. The next read prices 40 ft. |

The race test injects the other writer by wrapping the production mover
resolver. It calls the real resolver first, then commits the CAS write. No
refusal or commit path is replaced.

The earlier stubbed tests (`authority_index` / `require_current`) and the
strict xfail were removed from the orchestrator file. The live tests
supersede them without stubs.

### Live run

`test_armor_speed_on_published_release.py`, whole file, on the fixed
wiring: **5 passed** (10 min 38 s, including the published-release build).
The fixed run was not repeated against the pre-fix wiring. Before the fix,
the same production pricer gave 40 ft in Plate (the strict xfail recorded
earlier). On that evidence the view and walk tests would have failed then.

### Sibling audit (subject state on movement paths)

| Path | Disposition | Admission mechanism |
|---|---|---|
| First move, view, pre-check, chosen route (`SpatialTurnService._priced` → `profile_for`) | **patched** | `items_held_by` on the stored holder; commit recheck |
| Pause/resume repricing (`orchestrator._priced_mover`) | **already safe** | Reprices the Turn sheet from `_make_rpg_session_sheet_resolver` → `load_turn_character`, which loads `items_held_by`. `advanced`/`with_effects` keep the items, spending only expended quantities. |
| Movement on readied or Opportunity-Attack interruptions (resume legs) | **already safe** | Same `_priced_mover` path. Not exercised live here. |
| "Keep going?" after an Opportunity Attack (`service._can_continue`) | **not changed; unverified** | Reads only HP and conditions, to decide whether any walking Speed remains. Armor never reduces walking Speed to 0. It is not verified that a Strength-held mover is stopped on the resumed leg (expected through `_priced_mover`). |
| Creature moves (`creature_moves.py`) | **out of scope** | Creature Speed comes from the stat block; held items do not price it. |

## Crosswalk rows (unchanged runtime; Turn rig)

The Turn tests use the m1-contributor rig: the orchestrator and the real
adjudication pass on the selected release. The character's held items come
from the test's subject reader, not from holdings, and creatures are never
stored. Every control below is therefore one of:
* a delivered Turn that writes only the stored character;
* a forced miss;
* a labelled **preflight-only** refusal.

The earlier breath control, which counted the rig's creature-commit error
as a pass, was removed. The live no-light control is now the delivered pit
fall.

| Clause | Witness (node) | Result | Status |
|---|---|---|---|
| Shadowy Form, Dim vs Bright | `test_shadowy_form_halves_by_light_but_never_psychic_or_radiant[*]` | Wizard 19 with the boon, delivered Turns. Dim halves only the Bludgeoning part. Radiant (Priest Acolyte Mace) and Psychic (Grimlock Bone Cudgel) stay whole. Bright halves nothing. HP loss equals the audited damage. | **witnessed** |
| Psychic/Radiant in Darkness | `test_an_attack_in_darkness_is_refused_by_sight_before_shadowy_form`; seam: `test_shadowy_form_in_darkness_or_unstated_light_at_the_seam` | **Masked on every attack route.** The first refusal is the sight guard ("sight in darkness or heavy obscurement ..."), raised before any die, with nothing written. At the seam, Necrotic is resisted in Darkness; Psychic and Radiant are not. | masked (seam only) |
| Unknown light | `test_a_pit_fall_with_no_light_on_a_night_spirit[True/False]` (live pair); `test_a_breath_with_no_light_refuses_on_a_night_spirit_before_any_die` (**preflight-only**); seam (light `None`) | A fall carries no light. With the boon the move refuses before the fall's die, with no sequence, map revision, HP change or audit row, and the pit is not named. Without the boon the fall rolls and lands. Acid Breath refuses before its save die, naming `shadowy_form`. Psychic or Radiant with no light play at the seam. | **witnessed** |
| Defensive Tactics before a Hunter attack | `test_a_scimitar_against_a_hunter_and_defensive_tactics[*]` | A Scimitar attack against a Ranger 7 Hunter refuses before any die, naming `defensive_tactics`, with nothing written. Against a level 6 Hunter it hits and HP drops. | **witnessed** |
| Goliath: use vs decline | `test_a_scimitar_against_a_goliath_by_ancestry[*]`, `test_a_goliaths_club_attack_by_ancestry[*]` | Every ancestry plus "unrecorded", in both directions. Taking a hit: Stone, Storm and unrecorded refuse; the others take it. Attacking: Fire, Frost, Hill and unrecorded refuse; Cloud, Stone and Storm roll a forced miss. | refusal + control; use/decline **open** |
| Monk Unarmored Defense vs armor/Shield (AC) | `test_a_scimitar_reads_a_monks_armor_class[*]` | Monk 2: AC 15 unarmored; 12 with a Shield (no Shield training, so no +2); 13 in Leather. **Monk 3+ masked** by Deflect Attacks. | **witnessed** (Monk 2) |
| Stroke of Luck | `test_a_rogues_attack_and_stroke_of_luck[*]` | A Rogue 20 attack refuses naming `stroke_of_luck`, with a Club or a Dagger. Sneak Attack does **not** mask it. A Rogue 19 rolls. | refusal; replacement **open** |
| Armor changed at a movement boundary | live file above | Fixed and witnessed live. | **witnessed** |

**Catalogue discrepancy (not a product bug).** The `stroke_of_luck` guard
text in `ac1_contributors.json` says Sneak Attack is named first. On the
attack path at Rogue 20, Stroke of Luck is named first. The catalogue's
owner should correct the text.

## Residuals

* The armor-change trigger is a direct holdings-service write. No
  player-facing equip/doff operation or route exists; that would be new
  product work.
* Readied and Opportunity-Attack resume legs were audited by code. They
  have no live armor witness.
* The live tests read Speed outside an encounter. Encounter pricing
  (`spent_ft`) goes through the same `profile_for`, but is not separately
  witnessed.
* Still open:
  * Giant Ancestry use/decline.
  * Stroke of Luck's result replacement.
  * The Psychic/Radiant-in-Darkness branch on a Turn.
  * Monk 3+ AC, masked by Deflect Attacks.
* Inventory proof links not updated (owner).
* Full gates, CI and Codex review were not run.
