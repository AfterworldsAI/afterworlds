# M1 AC2: sheet playtest readiness (CRD Issue 15d, #231)

Branch `crd-15d/m1-playtest-readiness`, base `6512ce5c`, binding C24.
Focused diagnostics only. Nothing is committed, published or activated, and
no inventory row is closed.

This closes the residuals listed in `../m1-ac2/README.md` and
`../m1-origin-setup/README.md`:

- an established sheet missing a subclass had no picker;
- the Order revision check had no database witness on a real level gain.

The AC2 evidence audit also found one new gap (a class feature recorded as a
subclass).

## What is built

**Missing subclass on an established sheet.** This goes through the sheet's
existing review and repair. There is no new route and no new DTO class.

- **Review.** A class past its subclass level with none recorded is named as
  `missing_state at classes[<class>].subclass_record_key`.
  `review(missing=True)` is new; before, this was never flagged on review.
  `SheetReview.subclass_choices` offers every subclass the binding states
  for that class. A binding that states none is named `missing_authority`
  and offers nothing.
- **Pick.** The pick is sent as repair `choose` key
  `subclass_pick:<class>:<subclass>`, one per class. It is applied before
  every other repair step. That way, what the subclass determines is put
  right in the same request instead of being refused as a new fault:
  Draconic Resilience's +3 maximum, and any Speed through
  `trait_legality.repaired`.
- **Choices the subclass opens.** These are typed proficiency choices; only
  College of Lore's three skills exist today. They are offered beside the
  pick and made in the same request by their grant keys. A pick sent
  without them is refused by the revision gate, and nothing is written.
- **Standing preferences at acquisition.** When the pick newly offers
  Heroic Warrior's hidden-turn preference or Heroic Inspiration's
  hidden-roll preference (Champion at Fighter 10+), each is offered as an
  optional `subclass_preference:<subclass>:<field>` key in the same request.
  Left unset, it keeps its default. A preference sent without its subclass,
  or one the pick does not newly offer, is refused (`422`).
- **Unrecorded acquisitions.** `advancement.UNRECORDED_ACQUISITIONS` was
  reviewed against `classes.md`. It lists:
  - domain, oath, patron and draconic spells;
  - Circle of the Land spells;
  - Evocation Savant;
  - Magical Discoveries;
  - Hunter's Prey's option;
  - Elemental Affinity's damage type;
  - Additional Fighting Style's feat.

  Each one gained at or below the class level is listed in the preview's new
  `RepairProposal.unrecorded` / DTO `unrecorded` field. None is recorded or
  executed.
- **Preview, confirm, stale and rollback.** These are the repair's existing
  rules:
  - `confirm=false` writes nothing;
  - an unoffered key, a doubled key, two subclasses for one class, or a
    split preference gets `422`;
  - a stale or repeated request gets `409`;
  - the whole `_judge_revision` gate runs on the preview and again on
    confirmation;
  - the change is one CAS revision.
- **Feature activation.** Play readers gate subclass features by gained
  level and membership. After the pick, a Champion Fighter 3's Remarkable
  Athlete applies to Strength (Athletics) checks, which the test asserts on
  the reloaded sheet.
- **Player UI.** `RpgSheetPanel`:
  - renders the subclass, opened-choice and preference choices through the
    existing `grant_choices` checkboxes, labelled "subclass", not
    "proficiency";
  - shows `unrecorded` under "The sheet cannot record these yet:".
- **Schema.** `frontend/src/api/schema.ts` gains `unrecorded?: string[]`.
  This is the only delta. The OpenAPI dump was regenerated
  (`scripts/dump_openapi_schema.py`), but `openapi-typescript` could not
  run because Node was denied in this session. The field was applied by
  hand exactly as the dump states it.

**A class feature is not a subclass.** `advancement.subclasses()`
identifies a subclass as a class member whose own members state their gain
levels. The judge and the picker share this predicate. Before, any member
passed (`index.is_member`). So `classes.fighter.action_surge` recorded as a
Fighter's subclass was accepted at setup, review and revision. It is now
`inconsistent` and removable through the existing `subclass:` removal.

**Order revision check on a real level gain.** In the database, a legal
Thaumaturge Cleric 1 (Dexterity 13, Wisdom 15, 300 XP, clean review) gains
a first Monk level through `advance`.

- The Order gate judges the gained Cleric/Monk sheet.
- The role and `spell_access` are kept, and `checks._role_recorded` still
  reads it.
- A stored Cleric with no role gains the same level and is not refused for
  what it was.

A real gain cannot add an Order fault, because a gain never touches
`spell_access`. The refusal is therefore proved by injection: a gate
returning a `spell_access` failure stops a `rolled` gain with no die asked,
no event and the sheet unchanged.

## Architecture Notes

- The pick reuses the repair surface (`choose`). There is no new route and
  no new operation. The only contract change is the additive DTO field
  `unrecorded`. ADR-015c lists only the startup routes (e.g. origin-choice)
  and does not list the sheet repair's key families, so it needs no change.
- A pick sent while a correction is held is refused by the repair's
  existing held branch (`_full_repair`), like every other pick.
- The subclass pick is the player's own choice and is never inferred.
  Every subclass the binding states is offered, including those with
  unrecorded acquisitions. This follows SRD 5.2.1, then the player-favorable
  reading: the character is a member of that subclass. Leaving them without
  it would withhold every executable feature, so recording it and naming
  what is not recorded does not overstate anything.
- Setup is unchanged. A GM-led candidate missing a subclass is still named
  (`missing_state`) and corrected by the GM's next proposal. The Sojourner
  sets the preferences on Accept as before. A direct Sojourner picker at
  setup would be a new ADR-015c operation. It is not added: see
  dependencies below.
- Level-up is unchanged. The only subclass a gain takes is the Barbarian 3
  Berserker (`REVIEWED_SUBCLASSES`). No M2+ class level is opened.
- No drift from design principles otherwise.

### Sibling audit: "class membership read as subclass"

| Site | Disposition |
|---|---|
| `advancement._subclass_faults` (setup, review, revision) | **patched**: `subclasses()` |
| Repair picker (`subclass_choices`) | **patched**: same predicate |
| `validation.validate_character` :610 (2b validator, kind plus membership) | already safe for legality: setup, review and revision name the fault through `eligibility_failures` / `subclass_failures`. The validator itself is the 2b owner's and is unchanged. **Out of scope** |
| `champion._held`, `rerolls.warrior_gained`, `checks._remarkable_athlete`, `fiend.holds` | already safe: each checks membership of one fixed, named subclass key (Champion or Fiend Patron), not an arbitrary record |
| Play reading an arbitrary class feature as a subclass | already safe: subclass features are read by the `<subclass>.` key prefix, and a feature such as Action Surge has no children, so it grants nothing |

## AC2 gate-evidence audit (five fields × three paths)

| Field | Creation (setup `_judge`) | Advancement (`advance` → `_judge_revision`) | Repair (`repair`) |
|---|---|---|---|
| Max HP | `test_sheet_revision::test_setup_shows_an_illegal_maximum_and_accepts_the_correction` | `test_sheet_revision::test_an_advancement_commits_and_survives_reload`, `test_sheet_advancement::test_a_fighter_gains_level_2_with_the_fixed_value` | `test_sheet_repair::test_a_maximum_the_build_does_not_state_is_corrected`; Draconic: `test_subclass_pick::test_draconic_resilience_raises_the_maximum_with_the_pick` (new) |
| AC | `test_base_armor_class_legality::test_setup_names_an_invented_base_and_accepts_a_gained_one` | `::test_a_stored_invented_base_gains_a_level_and_is_repaired_by_the_player` | `::test_the_repair_is_offered_only_where_the_choice_fails` |
| Speed / resistances | `test_trait_legality::test_setup_names_the_faults`, `test_trait_grant_evidence::test_setup_refuses_an_unmade_ancestry_and_accepts_each_made_one` | `test_trait_legality::test_a_stored_fault_gains_a_level_and_the_player_removes_it`, `test_trait_grant_evidence::test_a_level_the_gate_refuses_is_refused_before_any_die_or_request` | `test_trait_grant_evidence::test_a_recorded_resistance_the_pick_replaces_is_removed_in_the_same_repair` |
| Proficiencies | `test_sheet_proficiencies::test_setup_names_every_grant_fault_before_accepting` | `::test_a_sheet_stored_with_faults_still_gains_a_level`, `::test_a_first_level_in_a_new_class_writes_and_logs_its_entry_grants` | `::test_a_stored_sheet_is_repaired_through_the_players_path` |
| Subclass (gain level, membership, missing) | `test_sheet_derived_legality::test_setup_names_each_derived_and_eligibility_fault`, `::test_a_missing_subclass_is_asked_by_setup_and_a_gaining_revision` | `::test_an_early_subclass_kept_does_not_block_a_level` | early/foreign: `::test_an_early_subclass_is_offered_for_removal_and_only_it_changes`; **missing: `test_subclass_pick` (new)**; class feature as subclass: `test_subclass_pick::test_a_class_feature_is_not_a_subclass` (new) |
| Order role | `test_origin_setup` | **`test_order_role_sheet::test_an_actual_level_gain_runs_the_order_gate` (new)** | `test_order_role_sheet::test_a_cleric_without_a_role_picks_thaumaturge_through_the_sheet` |

There were no empty cells before this change except the two marked new.
The new gap found by the audit is the class-feature-as-subclass row.

## Evidence (focused diagnostics, not acceptance)

All runs used `venv/Scripts/python.exe scripts/run_focused_tests.py` on
C24. Black passed in each run.

**Consolidated run after the final source edits.** It covered subclass
pick, Order role sheet, repair, derived legality, proficiency legality, API
sheet routes, origin setup, Order cantrip evidence, setup acquisition
preferences and remote fencing.
- Result: **266 passed, 1 failed**. The failure was in the new Lore
  database test's own assertion: the shared `legal_character` Bard records
  `spells.fire_bolt`, which is not a Bard cantrip, so a stored
  `spell_access` fault remains. The assertion was narrowed to the subclass
  path.
- `test_subclass_pick.py` was then rerun: **20 passed**.
- The builder's Bard cantrip fault is a pre-existing fixture defect in the
  shared builders. It is reported here, not fixed.

The earlier rounds below were run before the two newest tests were added.

- `tests/services/dnd5e_state/test_subclass_pick.py` (now **20 passed**)
  covers:
  - all twelve classes at level 3, each named, offered alone, passing the
    gate and newly failing nothing setup checks; Lore is refused without its
    skills and accepted with them;
  - a class feature as subclass;
  - a binding stating no subclass (`missing_authority`, nothing offered);
  - in the database, Fighter 3 → Champion:
    - the view, the preview with nothing written;
    - `422` for an unoffered, doubled, preference-only or split request;
    - `409` for a stale or repeated request;
    - confirm, reload, only `classes` changed, Remarkable Athlete active;
  - Fighter 10 → Champion with `heroic_warrior_hidden_turn`: Additional
    Fighting Style is named as unrecorded, only `classes` and the preference
    change, and the reroll stays unset and still offered;
  - Sorcerer 3 → Draconic Sorcery: the maximum rises by 3, current Hit
    Points are unchanged, and Draconic Spells is named;
  - a multiclass sheet picking one subclass per class;
  - in the database, Bard 3 → Lore without its skills on confirm: the
    revision gate refuses it (`422`) and the sheet is unchanged at revision
    1; with the skills it is one revision;
  - a pick sent with a held correction is refused.
- `test_order_role_sheet.py::test_an_actual_level_gain_runs_the_order_gate`
  and `::test_a_cleric_level_gain_is_refused_before_the_order_gate`:
  **2 passed**.
- Sheet regressions:
  - derived, repair, proficiencies, trait grant evidence, trait legality,
    subclass pick, proficiency legality;
  - the first run had 19 failures. Their causes, all fixed:
    - the in-memory authority that drops the Champion record: restored the
      record-exists check;
    - whole-dict proposal assertions: added `unrecorded`;
    - four genuinely illegal fixtures with no subclass at level 3 or 4,
      `_barbarian_3`, `_rogue_barbarian` and `_twice_skilled`: they now
      record their class's subclass;
  - reruns of the affected files: **271 passed**, then **106 passed**
    (proficiencies).
- API and setup (earlier round):
  - `tests/api/test_rpg_sheet_routes.py`, `test_setup.py`,
    `test_crd22_review_round2.py`;
  - setup acquisition, hidden and Heroic Warrior preferences;
  - Order sheet, advancement, revision;
  - **184 passed**.
- Controlled negatives:
  - Lore without its skills is refused by the gate (in the 12-class test);
  - the Order witness fails if the gate is not called on the gain (`judged`
    empty);
  - the injected gate failure is observed before any die.
- Ruff is clean, and strict mypy (`--follow-imports=silent`) is clean on
  `advancement.py`, `services/rpg_sheet.py`, `api/rpg_sheet.py` and
  `api/dto.py`.

## Not run or not shown

- Frontend: run by the Owner on Node 22. **251 passed**, including the
  panel's new "AC2 missing subclass" test; the typecheck, lint and format
  passed; the Owner regenerated `schema.ts` from the dumped OpenAPI. It was
  not run in this session, where Node was denied.
- Playwright. (The published-release setup suites did run after the final
  source edits: `test_m1_playtest_on_published_release`,
  `test_relentless_persistent_rage_on_published_release` and
  `test_crd21_rpg_startup`, **32 passed** in 41 minutes.)
- The full suite, coverage, pip-audit, detect-secrets and CI.
- The Graphify refresh was denied by the permission layer.

## Remaining authority dependencies and residuals

- **Unrecorded subclass acquisitions** need typed authority and sheet state
  before they can be recorded. They are always-prepared or learned spells
  (M3 spellcasting), Hunter's Prey, Elemental Affinity, and the Additional
  Fighting Style feat. Fighting Style feats carry no typed category or
  prerequisite (`grants._check_feat_source`), so they cannot be certified.
- **Elemental Affinity's resistance** is still unrequired at setup and
  review (a class-side choice; this was an earlier residual).
- **Setup subclass picker:** none is needed (Owner, follow-up review). The
  GM's re-proposal already corrects a candidate missing a subclass, so no
  new setup route is added.
- **Subclass at level-up** beyond Barbarian 3 stays refused at
  `gain_refusal`. That is M2+ work and was not opened.
- **Play on a sheet missing a subclass:** now guarded (follow-up review;
  see "Legacy play guard" below). The handoffs listed there remain.
- **Docs:** `docs/architecture/issue-15d-srd-playability.md` (shared) is not
  updated.

## Legacy play guard (follow-up review)

**Defect.** A stored Fighter 3+ with no subclass entered combat and rolled
Initiative flat, without Remarkable Athlete's Advantage. Every play reader
found subclass features only through a recorded subclass. A missing one,
or one that is not a subclass (Action Surge), therefore dropped them
silently at their gain level.

**Guard.** `grants.unchosen_subclass_features(index, state)` names the
features whose holding is unknown. These are the features of every subclass
the binding states for the class (`grants.subclasses`, the predicate moved
from `advancement`, which aliases it), gained by the class level
(`gained_by`, the C24 progression entries), where the class records no
subclass or one not among them. Each carries its refusal:
- `missing_state`, "… records no subclass, so whether <feature> changes
  this is unknown; choose the subclass in the character sheet's repair
  first";
- `invalid_selection` for a recorded non-subclass.

`grants.refuse_unchosen_subclass(index, state, bears)` raises only for a
feature the operation's own contributor test bears on. It is called where
each operation already knows its contributors:

| Point | Bears on |
|---|---|
| `checks._refuse_contributors` (checks and Initiative) | the check's contributors after `_beyond` (Remarkable Athlete on Initiative and Strength (Athletics) only) |
| `saves.refuse_contributors` (saves and death saves) | the relevant save contributors and *extra*, less those switched off (raging, Incapacitated) |
| `attacks` prepare | `ATTACK_CONTRIBUTORS` (Improved Critical, Hunter's Prey, Peerless Skill) |
| `defense` | Armor Class, `DAMAGE_CONTRIBUTORS` by type, typed `damage_response_grant` covering the type, condition-immunity features (Aura of Devotion, Mindless Rage while raging) |
| `damage` preflight | creature-damage Reactions (Cutting Words, Retaliation) when a Reaction can be taken |
| `champion` turn start | Heroic Warrior in combat without Inspiration; Heroic Rally when Bloodied with at least 1 Hit Point |
| `fiend.refuse_before` | Dark One's Blessing when the damage could drop a victim: for the reducer, or a character *near* does not rule out |
| `bystanders.check_auras` | a covering holder's unchosen auras count as "changing", and refuse with the repair pointer |

**Preserved (tested):**
- below the gain level (Fighter 1–2);
- a recorded subclass of the class (the Champion: 2d20kh1);
- a binding stating no subclass for the class: flat, as before;
- unrelated operations: Fighter 3 Dexterity (Acrobatics) and Armor Class;
  a Fighter 10 out of combat or already inspired; a Fighter 18 not
  Bloodied;
- the repair itself is untouched (sheet surfaces are not play).

**Source activation before and after a real repair (database).** In
`test_subclass_pick::test_a_fighter_3_picks_the_champion_through_the_sheet`,
the stored Fighter 3's Initiative refuses (`missing_state`, "repair") before
the pick. After the confirmed repair and reload it rolls `2d20kh1`, and
Remarkable Athlete is the source.

**Evidence (focused runs only):**
- `tests/pipeline/rpg/test_unchosen_subclass_play.py`, new, 13 tests. It
  covers:
  - the gain levels read from C24 (3/3/10/18, Devotion 7, Blessing 3,
    Draconic Resilience 3);
  - the unsettled set at levels 1/2/3/10/18;
  - each case above;
  - a bystander Paladin 7 on a Charmed save (`missing_state`), and with the
    Oath recorded (`unsupported_capability`, as before).
- First run of pick, Champion and the new tests: **77 passed, 2 failed**.
  Both failures were the new test's own assertions (the turn-start record
  is not empty); they were corrected to check that no Champion feature
  appears.
- Play regressions, with the new file included: `test_saves`, `test_save_contributor_discovery`,
  `test_weapon_attacks`, `test_retaliation`, `test_fiend_c24`,
  `test_bounded_checks`, `test_printed_initiative`, `test_initiative_roster`,
  `test_c22_grant_runtime`, `test_damage_lifecycle_branches`,
  `test_order_check_bonus`, and the orchestrator files `test_fiend_turn`,
  `test_retaliation_turn`, `test_reroll_turn` and
  `test_hidden_relentless_endurance_turn`: **516 passed**.
- After the `bystanders` typing fix: the new tests, `test_saves` and
  `test_fiend_c24`, **85 passed**.
- Derived legality and repair after the predicate move: **50 passed**.
- Ruff is clean. Strict mypy (`--follow-imports=silent`) is clean on all
  ten changed source files.
- No existing test was weakened or edited for the guard.

**Handoffs (not edited here, owned by peers):**
- **Combat service, `pipeline/rpg/service.py:3896` (`_roster_holds`).** It
  adds story characters to the Turn's subjects only when `fiend.holds`. A
  Warlock 3+ with no subclass, not otherwise read by the Turn, is therefore
  not seen by `fiend.refuse_before`'s bystander clause. Fix: also add a
  character when `DARK_ONES_BLESSING in
  grants.unchosen_subclass_features(character.index, character.stored.state)`.
- **Movement and falls (`spatial_turn.py`, `falls.py`).** Their subclass
  readers (for example a subclass climb or Speed grant) are not guarded.
  The same `grants.refuse_unchosen_subclass(index, state, <their
  contributor set>.__contains__)` applies at their contributor intersection.
- **`rest.py`** (rest-time swaps of subclass options, such as Hunter's Prey
  and Defensive Tactics) is not guarded. Its options are unrecorded anyway.

### Stale sibling fixtures (integration follow-up)

The Owner's run (`.claude-pr/m1-end-scratch/pipeline.log`) had **27 failed,
4399 passed**; it started before these fixes. Each fixture was moved to a
legal, supported state that reaches its original assertion. No guard or
assertion was changed.

- `test_prose_holds.py` (11 failures) and `test_m1_contributor_turns.py`
  Troll cases (3):
  - the fixtures were a Fighter 3 or Fighter 5 attacking with no subclass;
  - a recorded Champion holds every attack on Improved Critical, so the
    legal state that reaches an attack is a Fighter 2, below the subclass;
  - Strength and damage bounds are unchanged before level 4.
- `test_relentless_persistent_rage.py` (7 failures),
  `test_relentless_endurance_c24.py` (4) and `test_rage_combat.py` (1):
  - the fixtures were a Barbarian 11 with no subclass;
  - `_raging` now records Path of the Berserker from level 3, and so does
    the `test_rage_combat` case;
  - the bare fire or bludgeoning `damage.preflight` helpers state
    `creature=False` (not a creature's roll, so Retaliation cannot answer);
  - the pass-service sequence test puts the wolf's turn in an encounter
    where the Barbarian's Reaction is already spent this round.
- `test_rage.py::test_a_damaging_save_effect_on_a_raging_character_refuses_before_any_die`
  is **not this family**. Rage's own `missing_authority` typing refusal
  (`rage.py:779`) now precedes the expected `unsupported_capability`.
  `creature_effects.py` carries a peer's staged change; owner: combat.
- Focused after the fixes:
  - `test_prose_holds` plus `test_m1_contributor_turns`: **88 passed**;
  - the three rage files: **193 passed**;
  - the sequence test, after sorting its imports: **2 passed**.

**Guard gap found (not changed, as instructed).** `retaliation.check_turn`
reads only a held Retaliation. A Barbarian 10+ with an unchosen subclass,
bitten outside an encounter, is therefore not refused. The sequence fixture
passed on exactly that state. The same `grants.refuse_unchosen_subclass`
call with `RETALIATION.__eq__` at that check would close it; owner:
combat/retaliation.

The two findings above, and the counts in this section, are historical. They
were recorded before the combat changes below. The resolution follows.

### Resolution of the two findings (combat follow-up)

Both are resolved in the current, uncommitted working-tree diff of
`src/afterworlds/pipeline/rpg/creature_attacks.py`, `creature_effects.py`
and `retaliation.py`. No assertion was loosened.

- **Untyped Rage on a damaging save effect.**
  - Cause: the bystander Dark One's Blessing check (`fiend.refuse_before`)
    ran before the target's own damage preflight. It reads the target's
    damage responses, which on the untyped variant reached Rage's
    `missing_authority` refusal first.
  - Fix: `creature_effects.prepare` now runs the target's per-type
    `damage.preflight` first, then that check and
    `prose_holds.check_shared_damage`. Untyped Rage is again refused by name
    as `unsupported_capability`.
  - Sibling: `creature_attacks` had the same order and was changed the same
    way. The character weapon-attack route already ran the preflight first.
  - All of these still refuse before any die.
  - The original `test_rage.py` test passes unchanged.
- **Unchosen-subclass Retaliation gap.**
  - Retaliation belongs to Path of the Berserker (Barbarian 10). Where the
    binding types it, `damage.preflight` leaves it to the Turn's check.
  - `retaliation.check_turn` now also reads a character whose sheet leaves
    that subclass unchosen (`_may_hold`). When it is bitten by a creature
    within 5 feet (or at a distance not stated) and can take a Reaction, the
    Turn refuses with `grants.refuse_unchosen_subclass(...,
    RETALIATION.__eq__)` (`missing_state`, pointing to the sheet's repair).
  - This holds in an encounter and out of one.
  - Without the guard, a scratch run showed the bite resolving silently.
  - New cases in `tests/pipeline/rpg/test_retaliation.py`:
    - the refusal, outside an encounter and inside one;
    - a Barbarian 9 below the gain level, which plays;
    - a source stated 10 feet away, which plays;
    - a recorded Berserker outside an encounter, which keeps its existing
      "start an encounter" refusal.
- **AC1 probe state.** The guard also refused the AC1 comparison's raging
  Barbarian, which recorded no subclass at any level.
  - `test_ac1_contributor_comparison.py` now records the Berserker from
    level 3.
  - For a bitten character that holds Retaliation, the `aura_route` probe
    stages an explicit state: an encounter (wolf 20, Barbarian 10) on the
    wolf's begun turn, with the Barbarian's Reaction already taken
    (`coordination.take_reaction`).
  - Retaliation then cannot answer, so `relentless_rage[1]` reaches and
    names the aura as reviewed. This is the same spent-Reaction state the
    sequence test uses, not a bypass.
  - The catalogue (`ac1_contributors.json`) is unchanged.
- **Current focused diagnostics** (not acceptance or full-gate evidence),
  separate from the historical counts above:
  - `tests/pipeline/rpg/test_retaliation.py`: **51 passed**;
  - `tests/pipeline/rpg/test_ac1_contributor_comparison.py`: **213 passed**;
  - the original untyped-Rage `test_rage.py` test passes.
