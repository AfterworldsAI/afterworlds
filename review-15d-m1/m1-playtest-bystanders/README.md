# #231 M1 bystander damage: Bound and Confer Fire Resistance (`crd-15d/m1-playtest-readiness`, base `6512ce5c`)

This is the combat-service and GameMaster-contract slice of CRD Issue 15d,
milestone 1, AC1. It follows `review-15d-m1/m1-playtest-combat`, which recorded
both traits as `not_probed` because no state or GameMaster fact named a wearer
or a rider.

* The binding is unchanged: C24 (schema 36, projection
  `6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`).
* The rules package, recording, manifest, adapter version, inventory, AC1
  catalogue and certification are unchanged.
* Nothing is published or activated. No inventory row closes; both traits are
  **refused, not executed**, and stay open.

## The gap (verified on the working tree before this change)

| Trait | Source | Before |
| --- | --- | --- |
| Shield Guardian, **Bound** | `monsters-A-Z.md:15129`: within 60 ft of the amulet's wearer, half of any damage the wearer takes (round up) is transferred to the guardian | Silent. Damage to a wearer ran unchanged |
| Nightmare, **Confer Fire Resistance** | `monsters-A-Z.md:12322`: can grant Resistance to Fire damage to a rider while it is on the nightmare | Silent. Fire damage to a rider ran unchanged |

C24 keeps both in the stat block's prose (no typed fact). No state records an
amulet, a wearer, a rider or a grant. Executing either needs a package
successor plus wearer/rider state. That is out of scope here, so this slice
refuses before any die or state change.

## What changed

**GameMaster fact.** The existing per-operation `auras_in_range` now also
names a creature whose trait covers the damaged creature right now:
* `Bound`: the damaged creature wears its amulet and is within 60 ft of it.
* `Confer Fire Resistance`: the damaged creature is its rider and it has
  granted the Resistance.

No schema field was added. The same list already carries the roster-trait
evidence (`prose_holds.check_covering`).

**Check** (`prose_holds.check_shared_damage`, table `SHARED_DAMAGE`). It runs
before any die in all three damage routes, next to the existing bystander check
`fiend.refuse_before`:
* `attacks.py`: weapon attacks, including Opportunity Attacks, Retaliation,
  Cleave and Light extra attacks, which all go through `weapon_attack`.
* `creature_attacks.py`: creature attacks.
* `creature_effects.py`: creature save effects, checked once per target.

The only callers of these routes are `prepare_turn` and `resolve_turn`
(`service.py`), so action-resolution sequences and resume inherit the check.

| Case | Result |
| --- | --- |
| A holder could cover the victim and `auras_in_range` is unstated | `MISSING_STATE`: asks for `auras_in_range` |
| The holder is named (wearer within 60 ft, or a granted rider) | `UNSUPPORTED_CAPABILITY` before any die |
| Empty list or holder unnamed (no wearer, out of range, no rider, no grant) | Runs |
| Damage to the guardian or nightmare itself | Not asked; runs |
| Non-Fire damage beside a nightmare (any type, named or not) | Not asked; runs |
| Fire, or a type chosen at use (`None`) | Nightmare asked |
| Dead guardian or nightmare | Not asked. A dead holder's trait is off, as for every held trait in `prose_holds` (`_dead`) |
| The holder is the attacker or source (a guardian's Fist, a nightmare's Hooves) | Asked like any holder, because a guardian can hit its own wearer and a nightmare its own rider. `[]` runs |

**Privacy.** A refusal's detail reaches the player: `AdjudicationPassError`
becomes `pipeline_error_summary` in the turn response
(`orchestrator/service.py:1730`, `api/routes/turns.py:571`). So the detail
names no holder, trait or effect: "another creature's trait may change this
damage; state auras_in_range …" and "a covering creature's trait changes this
damage and is not executable here". This is the roster precedent
(`check_covering`). The GameMaster identifies the holder from the scene's
`damage_cover`. Tests assert that the holder ids and the words guardian,
nightmare, bound, confer, amulet, wearer, rider, half, resistance, fire and 60
are all absent.

**Where holders are found** (`service.py`):
* **Anywhere in the story.** The new `template_loader` reads every story
  creature whose stored `template_record_key` is a `SHARED_DAMAGE` template.
  It filters on the document before loading anything, and is wired in
  `pipeline_wiring._make_rpg_template_loader`. It runs only when the Turn has
  a damaging operation (`_load_shared_holders`).
* **If a stored creature cannot be read**, the Turn refuses with
  `MISSING_STATE` and names nothing.
* **Encounter roster.** `prose_holds.roster_holder` now includes the
  `SHARED_DAMAGE` templates, so `_roster_holds` reads roster holders even
  without the story reader. Their ids also join the `also` set, so naming them
  in `auras_in_range` passes the aura check's validation.
* **Commit.** Holders join `subjects`, so their revisions and bindings are in
  `PreparedTurn.reads()` and are rechecked at commit. Resume and replay call
  `prepare_turn` again; the test checks that both calls return equal
  `reads()`.

**Spatial staleness.** Bound's 60 ft is a spatial fact. On every damaging
operation, guardians among the Turn's subjects are consumed as spatial
subjects (`prose_holds.shared_in_range`). If an earlier operation can move the
guardian (a Push, or an interrupted move), the later damage needs a later
turn.
* A completed planned move is not "moved" in the ledger, so a guardian's
  ordinary move-then-attack is not over-refused.
* A rider stays on its mount, so the nightmare is not consumed.

**GameMaster scene** (`scene.py`). A holder creature carries
`damage_cover: "Bound"` or `damage_cover: "Confer Fire Resistance"`. The
scene is GameMaster-only.

**Prompt contract.** `docs/prompts/rpg_adjudication.md` moves to **v47**.
The weapon attack's `auras_in_range` bullet, which creature attacks and save
effects inherit, now documents:
1. **The existing no-save condition route.** A hit applying Charmed or
   Frightened with no save (Sprite Enchanting Bow, Oni Nightmare Ray) names
   the `save_aura` characters covering the target, as
   `bystanders.condition_targets` and `check_auras(what="this condition")`
   already require.
2. **The `damage_cover` question above**, including the "not the holder
   itself" rule and the fact that the engine never tells the player which
   creature it asked about.

The model field docstring (`models/rpg.py`, `WeaponAttackSelection.auras_in_range`)
says the same.

## Tests (new files)

`tests/services/dnd5e_state/test_shared_damage_loader.py`:
`test_the_reader_finds_a_stored_holder_of_the_story_only`.
* It runs the **production** `_make_rpg_template_loader` against a real
  database.
* A creature stored through `service.create_creature` is found by its
  document's `template_record_key`. A creature in another story is not, and
  neither is a template the story lacks.
* This is the only test that checks the stored document key; every other test
  injects a reader.

`tests/pipeline/rpg/test_shared_damage.py` has 18 tests. All run through
`RpgAdjudicationPassService.adjudicate` except the table, replay and scene
checks.

| Test | Proves |
| --- | --- |
| `test_the_held_templates_exist_in_the_bound_index` | Both templates are C24 records |
| `test_a_creatures_hit_on_a_possible_wearer_beside_a_stored_guardian[3]` | The guardian is never named by the Turn and is found by the story reader. Unstated: asked. Named: refused. Empty: rolls. No disclosure |
| `test_the_characters_own_attack_on_a_wearer_is_held_too` | The `weapon_attack` route: refused, asked or rolls |
| `test_damage_to_the_guardian_itself_asks_nothing` | Inapplicable: rolls with nothing stated |
| `test_a_save_effect_on_a_possible_wearer_is_asked_and_held` | The `creature_save_effect` route, with a creature wearer |
| `test_a_dead_guardian_asks_nothing` | A dead holder is off (`prose_holds` precedent) |
| `test_a_roster_guardian_is_found_without_the_story_reader` | The encounter path |
| `test_an_unreadable_story_creature_fails_closed_unnamed` | Read failure |
| `test_a_pushed_guardians_range_needs_a_later_turn` | Spatial staleness, plus the unpushed control |
| `test_the_holder_read_is_part_of_the_prepared_turn` | Replay: the holder is in `PreparedTurn.reads()["subjects"]`, and two `prepare_turn` calls return equal reads |
| `test_fire_damage_beside_a_steed_is_asked_held_or_run` | Nightmare Hooves (Fire) beside another, stored nightmare |
| `test_non_fire_damage_beside_a_steed_asks_nothing` | Piercing, named or unstated, rolls |
| `test_a_nightmares_own_fire_is_not_its_own_question` | Inapplicable |
| `test_the_gamemaster_scene_marks_each_holder` | Scene marker |
| `test_dropping_the_table_entry_lets_covered_damage_run_silently[2]` | **Controlled negative.** With the entry removed, GameMaster-named covered damage rolls unchanged |

## Runs (focused diagnostics only, `venv/Scripts/python.exe`)

* Final code, `scripts/run_focused_tests.py` on both new files: **19 passed**.
* `ruff check` on all changed files: clean. `mypy` on `prose_holds`, `scene`,
  `service` and `pipeline_wiring` (with their imports): clean. Black: clean.
* **Neighbours** (`test_prose_holds.py`, `test_scene.py`,
  `test_ac1_contributor_comparison.py`): **288 passed, 14 failed**.
  * This run was on the earlier wording, before the privacy and dead-holder
    edits, and was not rerun.
  * All 14 failures are the peer AC2 refusal at `grants.py:200`
    ("classes.fighter level N records no subclass … choose the subclass"): 11
    in `test_prose_holds.py`, plus AC1 rows `relentless_rage`,
    `stroke_of_luck` and `studied_attacks`. `grants.py` was already modified
    by peers in the starting worktree, and this slice does not touch it.
  * **Those failures mask** the level-5 Fighter `weapon_attack` service tests
    in `test_prose_holds.py`. They cannot currently show whether this slice
    regressed them.
  * The AC1 `damage_side_effects` row (guardian self-damage,
    `silent`/inapplicable) passed.
* **Creature suites** (`test_creature_roster.py`, `test_creature_attacks.py`,
  `test_creature_effects.py`): **33 passed, 1 failed, caused by this slice**.
  * `test_every_admitted_shape_executes_and_every_other_entry_refuses` now
    gets `missing_state` for `monsters.nightmare.nightmare#2:Hooves`,
    `monsters.shield_guardian.shield_guardian#4:Fist` and `…#3:Multiattack |
    alternative 1`.
  * Its `attack()` helper states no `auras_in_range`, and the attacker is
    itself a possible holder (see the table above).
  * This is intended behaviour. *Superseded: the follow-up fixed the fixture
    (below).*

Not run: the full suite, coverage, pip-audit, detect-secrets, CI, Codex
review, the inventory's linked-evidence check, and the orchestrator turn
witnesses. Graphify refresh needs approval in this session and was not run.
Peers were editing the same worktree. Black reformatted `service.py` once during
this work; whether that touched any peer's in-progress lines was not checked.
No git writes were made.

## Integration requirements for other owners

**AC1 catalogue owner** (`tests/pipeline/rpg/ac1_contributors.json`, row
containing `"names": ["Bound", "Freeze", "Aversion"]`, path `creature damage`):
1. Replace `not_probed` with applicable cases on the `creature_attack`,
   `weapon_attack` and `creature_save_effect` routes. Expected outcome:
   `refused_naming` for a stated covering holder, and for an unstated holder
   (`MISSING_STATE` asking `auras_in_range`).
   * The detail deliberately names no holder, trait or effect, because it
     reaches the player. Attribute the contributor through the controlled
     negative (`monkeypatch.delitem(prose_holds.SHARED_DAMAGE, template)`
     turns the refusal into a roll). Alternatively, record the case as
     `refused_other` with that negative as the naming evidence. Which
     classification to use is the catalogue owner's call.
2. Add inapplicable pairs:
   * damage to the guardian itself (the existing `[0]`);
   * an empty `auras_in_range` (no wearer, or out of range);
   * Piercing beside a nightmare;
   * damage to the nightmare itself.
3. Update `finding` and `owner`. The silent case is closed by refusal; the row
   stays open for execution and needs a C24 successor typing both traits, plus
   wearer, rider and grant state.
4. The case runner needs `template_loader` (or the roster) to place a holder
   the Turn does not name. `_play` in the new test file is a usable pattern.

**Inventory owner:**
* Link `tests/pipeline/rpg/test_shared_damage.py` to
  `monsters.shield_guardian.shield_guardian` and
  `monsters.nightmare.nightmare`, as a refusal guard (row open).
* Runtime behaviour changed in `prose_holds`, `attacks`, `creature_attacks`,
  `creature_effects`, `service` and `scene`, so evidence linked to them is
  invalidated and should be rerun.

**Certification owner.** Any adapter or manifest version bump is your call.

**Creature roster** and **falls**: closed by the follow-up below.

**Any other damaging route** added later must make the same call.

**AC1 catalogue owner, additionally:** the unchosen Fiend Warlock bystander
(follow-up 3) is a new refusal on the Dark One's Blessing row's bystander
path; record it if the row enumerates bystander cases.

## Follow-up (review of integration gaps)

Same base and binding. No version, catalogue, inventory or shared-doc edits.

**(1) Roster true negative.** `test_creature_roster.py` `_results.attack` now
states `facts["auras_in_range"] = ()` in both branches, as `save()` does (the
wizard target wears no amulet and rides no nightmare). Hooves, Fist and the
guardian's Multiattack execute again; `BOUNDARIES` is unchanged, so every
other entry's outcome is still asserted. The unstated case is not dropped:
`test_shared_damage.py::test_the_guardians_own_fist_is_asked_unless_stated`
asks on the same Fist entry, and Hooves' unstated ask is in
`test_fire_damage_beside_a_steed_is_asked_held_or_run`.

**(2) Bound on damaging falls, before the die.**
* Hook: `orchestrator._fall_guarded` (the existing pre-die `FallGuard` check)
  calls the new `RpgAdjudicationPassService.fall_shared` after
  `fall_preflight` and `slow_fall_ready`, only when `falls.fall_damages` says
  the fall can damage the mover (no descent, damage left after responses).
  Both call sites pass it: the no-trigger move and the opportunity-triggered
  move (`OrchestratorService._fall_shared(story_id)`). A service without the
  method (test fakes) gets no check.
* Authority: the story reader (`template_loader`) and the move's map, as
  `bystanders.fall_auras` does; no mapper edit. `prose_holds.fall_shared`
  refuses when a living Bound holder's token is within 60 ft (Bound's printed
  range, `BOUND_RANGE_FT`) of any route square (`UNSUPPORTED_CAPABILITY`), or
  is placed only coarsely, or the route is not detailed (`MISSING_STATE`).
  Runs: no token on the map, every route square beyond 60 ft, dead holder,
  nightmare (Fire only; a fall is Bludgeoning), a fall that cannot damage.
  An unreadable story creature refuses unnamed.
* Privacy: `FallGuard` already wraps the refusal into `FallRefused` ("the
  move could not be resolved; nothing was rolled"); the precise cause is
  logged.
* Opportunity-triggered move: witnessed through the delivered Turn
  (`test_an_opportunity_triggered_move_refuses_the_fall_before_its_die`,
  the goblin's OA decided, then refused before the die; off-map control
  lands).
* Resume: a paused move's rest walks with `_NoFallDice`
  (`spatial_turn.py:2280`) and stops before any fall. The existing
  `test_falls_encounter_turn.py::test_a_triggered_move_asks_slow_fall_and_spends_the_reaction_once`
  (passing) shows a resumed fall draws no second die (`rolled == ["1d6"]`).
  No Bound-specific resume witness: the fall's die and its Bound check both
  happen before any pause.
* Production token refs match: `encounters.py:1642` writes
  `creature:{subject_id}`, and `spatial_turn.py:1602` reads the same.
  No token on the map is out of range, as in `bystanders.fall_auras`.
* Conservative: the whole route is measured, not only the square fallen
  from; a guardian within 60 ft of any square refuses.

**(3) Unchosen-subclass Warlocks as Dark One's Blessing bystanders.**
* `fiend.may_hold`: a character whose `grants.unchosen_subclass_features`
  contains `DARK_ONES_BLESSING` (Warlock 3+ with no or a foreign subclass).
* `service._load_blessing_holders` now adds them as well as `fiend.holds`
  holders, so `fiend.refuse_before`'s existing unchosen check sees a story
  bystander the Turn never names. Refuses before any die only where the
  damage can drop the victim and `enemies_within_10_feet` is unstated or
  names them; stated without them (out of range) runs.
* `fiend.judged_on_hit_points` also counts them, so a later operation's drop
  judged on Hit Points an earlier operation lowers needs a later turn (the
  multi-operation possible-drop case).
* Unresolved authority (`index is None`): the existing `MISSING_AUTHORITY`
  refusal for a recorded Fiend Patron now also covers a Warlock with no
  subclass, which `may_hold` cannot read without an index. This is
  conservative: it refuses at any Warlock level, because the gain level
  needs the authority.
* Production reader: `_make_rpg_aura_loader` loads every story character
  with no filter, so the change reaches production. No real-database test
  for a stored unchosen Warlock was added.

**Name collisions in `auras_in_range`.** One list serves save auras
(`bystanders.check_auras`) and damage covers. `_load_shared_holders` runs
before `_auras`, so story guardians are in `also` and are not "holds no such
aura"; damage covers match only `SHARED_DAMAGE` creatures, so a named
save-aura character is never a damage cover. Proven both ways in one list.

**Production wiring.** `tests/api/test_shared_damage_wiring.py` spies the
real `build_orchestrator`: the adjudication service has the template reader,
its real query runs, and the orchestrator's fall hook finds the service
check.

### Follow-up tests (new files unless noted)

| Test | Proves |
| --- | --- |
| `test_creature_roster.py::test_every_admitted_shape_executes_and_every_other_entry_refuses` (fixture) | Roster passes again |
| `test_shared_damage.py::test_the_guardians_own_fist_is_asked_unless_stated` | Unstated Fist still asked; `()` rolls |
| `test_shared_damage.py::test_one_list_names_save_auras_and_damage_covers_without_collision[4]` | Guardian / Paladin / both / none in one list |
| `test_shared_damage_fall_turn.py` (12) | `fall_shared` map cases and controls; `fall_damages`; `_fall_guarded` refuses before the die with no-token, ringed and unwired controls; unreadable reader; delivered mill Turn refused with nothing rolled, map unchanged, summary unnamed; ringed and off-map controls deliver; opportunity-triggered move refused before its die, off-map control lands |
| `test_unchosen_fiend_bystander.py` (9) | Unstated refuses, named refuses, stated-elsewhere rolls, cannot-drop rolls, Warlock 2 rolls, multi-op needs a later turn, `()` multi-op rolls, unresolved-authority Warlock refuses; **controlled negative**: `may_hold` patched off, the unstated drop rolls silently. Not covered: a multi-operation Turn *naming* the Warlock |
| `tests/api/test_shared_damage_wiring.py` | Production construction |

### Follow-up runs (focused diagnostics, `venv/Scripts/python.exe`)

* New and touched files plus neighbours (falls ×8 files, Fiend C24 and turn,
  unchosen-subclass play, creature attacks/effects/roster, pipeline wiring,
  shared-damage loader): **303 passed, 0 failed** (before the OA witness and
  the unresolved-Warlock change; both new files rerun after them, 21 passed).
* Final tree, the same set plus `test_prose_holds`, `test_scene`,
  `test_opportunity_attack_turn`, `test_spatial_turn` and
  `test_ac1_contributor_comparison`: **625 passed, 13 failed**.
  * 11 are in `test_prose_holds.py`, all the peer refusal at `grants.py:200`
    ("classes.fighter level N records no subclass").
  * The AC1 rows `superior_critical` and `superior_defense` failed in the
    combined run but pass alone. That makes them order-dependent or
    peer-edited mid-run; they are not this slice's files.
  * The log's three AC1 rows (`relentless_rage`, `stroke_of_luck`,
    `studied_attacks`) passed in this run.
* Owner's integration run (`.claude-pr/m1-end-scratch/integration.log`):
  273 passed, 3 failed, all AC1 comparison rows `relentless_rage`,
  `stroke_of_luck`, `studied_attacks` on the peer `grants` unchosen-subclass
  refusal; not this slice.
* `ruff` clean on all changed files; `mypy` clean on `fiend`, `rpg/service`,
  `prose_holds`, `falls`, `orchestrator/service`; Black clean.

## Residuals (open)

* **Execution.** Executing either trait needs a reviewed successor typing it,
  plus wearer, rider and grant state, and a transfer to the guardian, a second
  subject's damage under its own binding. Owners: package/recording and the
  #231 combat engine.
* **Dead holder.** Following the `prose_holds` precedent, a dead holder is not
  asked. The source does not settle whether a destroyed guardian still takes
  half. If play shows it matters, that needs an Owner ruling.
* **Playtest cost.** Every damaging operation near a living guardian or
  nightmare in the story needs `auras_in_range` stated; `[]` is enough. That
  includes the holder's own attacks. The prompt (v47) and the scene's
  `damage_cover` tell the GameMaster.
* **One list per operation.** For an area effect, naming a holder that covers
  any one target refuses the whole operation. Each target is not distinguished.
  This is correct (fail closed), but coarse.
* **Story-wide reads take no discovery snapshot.** A holder created between
  prepare and commit is not seen. `_load_blessing_holders` behaves the same
  way.
* **Falls** are refused, not executed; the route-wide 60 ft measure can
  over-refuse a fall far from the pit square. A guardian of another map is
  not on the mover's map and is treated as out of range.
* **Unchosen Warlock refusal detail** is the shared `grants` wording, which
  names the class and level (not the character). Same as the existing
  reducer/named-subject path.
* **Opportunity-triggered fall** is wired at its call site but has no
  delivered-Turn witness; the pre-die check is the same function.
