# M1 AC2 batch: remaining sheet-legality cases (CRD Issue 15d, #231)

Batch 1 was written on `crd-15d/m1-combat-contributors` over C23
(`9f4438ed`) and is in `fdf3e992` (#252). Batch 2 and the later work it
points to are on `crd-15d/m1-protections`. Not published. Focused
diagnostics only.

**Update, 16 December 2026.** C24 is now recorded and selected (`4a0b94af`),
so the binding gap described under "Evidence" no longer applies.
`test_sheet_derived_legality.py` and `test_rest.py` were rerun on C24: 59
passed (focused diagnostics). C24 types none of the species senses, size,
languages or character condition immunities, so the two "C24 dependency"
rows below remain open dependencies on a later successor. The published
and HTTP cases listed below have not been rerun.

## Audit

Each case was built as an otherwise-clean sheet, round-tripped through
`Dnd5eCharacterState.model_validate`, and judged by the chain
`rpg_setup._judge` runs on the selected C23 release. Clean controls returned
no failure. Probe scripts: `.claude-pr/ac2-m1-scratch/probe*.py`.

| Case (C23, before) | Result | Disposition |
| --- | --- | --- |
| D1 Fighter 1 recording the Champion subclass | accepted | **patched**: named at setup, review and revision; the player may remove it (preview, confirm) |
| D1b a subclass not of the class (Evoker on a Fighter) | accepted | **patched**: named and removable as D1 |
| D1c Fighter 3+ with no subclass | accepted | **patched**: named at setup (the GM proposes the whole sheet, subclass included) and refused when a revision gains level 3 without one or drops one; not flagged on an established review (no picker: ac2.md item 3) |
| D2 Fighter 1 with 9 d12 Hit Point Dice (rest spends them) | accepted | **patched**: named, repaired; no worse and none spent until repaired |
| D3 Fighter 1 with no Hit Point Dice | accepted | **patched**: named and repaired |
| D5 Fighter 1 / Barbarian 1, Strength 8 (Multiclassing prerequisite unmet) | accepted | **patched**: refused at setup and at a new entry; an established entry is not rejudged |
| D6 Elf recording creature type Fiend | accepted | **patched**: named and repaired |
| `level_history` disagreeing with class levels | refused by the model validator | already safe (`Dnd5eCharacterState` validator) |
| Darkvision range, an invented sense, size, languages | accepted | **Known Unknown / C24 dependency**: C23 types none of them on the species |
| Character condition immunity (e.g. Poisoned on a Fighter) | accepted; play reads it (`defense.py:825`) | **C24 dependency**: no character source types one |
| HP maximum, proficiencies and training, base AC, Speed, damage responses | judged | already built (C13–C23); proof reused (`test_trait_legality.py`, `test_base_armor_class_legality.py`, playability doc) |

## Rules applied

* **Hit Point Dice** (`sheet_legality.derived_failures`, `derived_repaired`):
  one die per class level, of that class's typed `HitPointDieFact`; multiclass
  dice add together, pooled or not (`character-creation.md`:627, :775, :901).
  Totals are compared per die. Not judged without a bound Hit Point rule (C12
  and earlier) or when a class die is unstated. **Repair** (Codex engineering
  judgment, not an Owner Decision; applied only after the player's preview
  and confirmation) rebuilds one pool per die; spent
  dice of a kept die stay spent up to its new total; a new die starts unspent.
* **Wrong pool held until repaired** (`derived_revision_failures`,
  `hit_point_dice_hold`): a revision (advance included) may not move an
  already-wrong die further from the stated total, nor spend more of it
  ("repair the sheet first"). A Short Rest spend is refused `missing_state`
  ("repair the sheet before spending any") in `rest._benefits`. The repair is
  revalidated through the ordinary revision gate. Refresh is not touched.
* **Creature type**: the one `CreatureTypeFact` the effective species states.
  Repaired to it. Witnessed with Elf as Fey in memory.
* **Subclass** (`advancement.subclass_failures`, `subclass_findings`,
  `subclass_removed`): the class level must reach the effective progression's
  `<class>.<class>_subclass` entry (level 3 for all twelve, `classes.md`
  "Level 3: … Subclass"); the record must be a subclass the package states
  under the class. Early or foreign ones are offered in the review's
  `grant_findings` as `subclass:<class>` (`removable=True`), and the player's
  `repair(remove=...)` clears only that `subclass_record_key`; a key not offered
  or named twice is refused unwritten. Valid choices are never stripped, and
  a revision may not drop a legal subclass. Missing subclass: named at setup,
  where the GM proposes the whole sheet against the full schema; refused when
  a revision gains the level without one (advance already requires the pick);
  not flagged on an established review, which has no picker (ac2.md item 3).
  Overrides witnessed: entry moved to level 4 or removed (`missing_authority`);
  Champion moved out of the class.
* **Champion preferences on removal** (C24 boundary): the validator refuses
  `heroic_warrior_hidden_turn` / `heroic_inspiration_hidden_reroll` on any
  write once Heroic Warrior is not gained, so removing a foreign or premature
  Champion alone left a sheet no repair could write. Reachable only where the
  effective authority no longer states the Champion under the Fighter (or its
  subclass entry above Heroic Warrior's level 10) on a Fighter 10+ with
  either preference set; C24 itself states it, so no unmodified sheet hits
  this. Now `subclass_removed` also clears each of those two preferences the
  removal leaves unoffered, as listed preview lines, written only on the
  player's confirmation. Resourceful (a Human's) still offers the reroll
  preference, which is kept, and every other choice is untouched.
  `rerolls.warrior_gained` also requires the subclass to be its class's
  (`index.is_member`), not only a key prefix, so no foreign class claims
  Heroic Warrior. The play reader `champion._held` (Heroic Warrior,
  Survivor) now reads membership the same way (resolved boundary, 16 Dec):
  a recorded subclass that prefixes the feature but is not its class's
  refuses `invalid_selection` ("repair the sheet before using its
  features"), and is never silently held. The same rule now covers the two
  confirmed C24 siblings:
  * **Remarkable Athlete** (`checks._remarkable_athlete`): on a roll it
    applies to (Initiative, Strength (Athletics)), a Champion recorded on a
    class it is not a subclass of refuses `invalid_selection`. Other checks
    read as before; the shared `checks._features` is unchanged.
  * **Dark One's Blessing** (`fiend.holds`): a Fiend Patron recorded on a
    class it is not a subclass of refuses `invalid_selection`. Every damage
    path reads holders in `refuse_before`, and the service's story reader
    reads them, both before any die.

  Regressions (`test_sheet_derived_legality.py`): a valid Champion or Fiend
  Patron Warlock 3 holds its feature and a character with no subclass does
  not; the subclass on another class, or no longer stated under its class
  (in memory), refuses. A Persuasion check is unaffected. With each guard
  disabled, its test fails.
* **Multiclassing prerequisite** (`advancement.entry_failures`): enforced at
  setup for each class after the first, and at revision only for a class the
  revision newly enters. An established entry is never rejudged on today's
  scores, never flagged at review, and no class is removed automatically.
  Scores are read from the whole sheet. Not judged before C15.
* **Revision gate**: other faults are refused only at a path the stored sheet
  did not already fail, so a legacy sheet still gains a level.

Wired at: `rpg_setup._judge` (proposal and Accept), `rpg_sheet._judge_revision`
(revision, advance, repair), `rpg_sheet.review`, `rpg_sheet._full_repair`,
`rest._benefits`. `api/rpg_sheet.py` maps `subclass_findings` into the
existing `RpgGrantFindingDTO` list; no DTO class or route changed.
`validate_character` is unchanged.

## Evidence (focused diagnostics, not acceptance)

**Final pass, on the selected C24 binding** (16 Dec; projection
`6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`, equal to `CERTIFIED_RELEASE`; C23
digest `feef6b38…` now superseded in `oracle.py`). No pin.
`python -m pytest -q --no-cov -o pythonpath="src ." -p no:randomly …`

* `test_sheet_derived_legality.py` (17, three new: no foreign class claims
  Heroic Warrior; removal clears only what the Champion alone offered, Elf and
  Human, and the subclass-only state is what the validator refuses; the seam
  preview lists the cleared preferences and the confirmed repair writes only
  `classes` and the two preferences, under an authority with the Champion
  moved out of the Fighter) plus the Heroic Warrior consumers
  (`test_hidden_heroic_warrior_turn`, `test_setup_hidden_acquisition_preferences`,
  `test_hidden_acquisition_preferences`, `test_setup_acquisition_preferences`,
  `test_round_trip_and_readiness`): **75 passed**.
* `test_sheet_repair.py`, `test_sheet_proficiencies.py`: **54 passed**.
* Mutation check: with the cleanup disabled, both new removal tests fail.
* Frontend (`node frontend/node_modules/vitest/vitest.mjs run --root frontend`):
  `RpgSheetPanel.heroicWarrior.test.tsx` and `RpgSheetPanel.test.tsx`: 37
  passed, 1 failed. The failure, "refuses a digital roll it cannot keep,
  sending nothing", is a storage-quota test where the mocked view is
  `undefined` (`RpgSheetPanel.tsx`:504). It fails the same way alone and does
  not touch the relabelled text; not attributed, not fixed here. Prettier
  clean.
* Ruff, Black clean; mypy clean on `rerolls.py`, `advancement.py`.
* Membership in play readers (`champion.py`, `checks.py`, `fiend.py`):
  `test_sheet_derived_legality.py` (20) with `test_champion_c24.py`,
  `test_fiend_c24.py`, `test_fiend_turn.py`, `test_m1_contributor_turns.py`:
  **122 passed** on C24. Ruff, Black clean; mypy clean on the three files.

Labels in `RpgSheetPanel.tsx` no longer call every repair a proficiency
change: "Remove this from the sheet", "Review sheet changes", "These are put
right on the sheet:". The preview list now also carries subclass removals,
cleared preferences and the dice and creature-type corrections.

**Earlier runs, binding.** C24 was being recorded into this worktree concurrently: at
23:13 on 15 Dec `oracles/srd-5-2-1-corpus-8781d4e0-a3b-c24.json` appeared
beside C23, with C23 not yet superseded, so `committed_inputs_for` refused
("2 committed oracles claim release …") and no binding was selectable. The
final runs below therefore pin C23 by a test-only plugin,
`.claude-pr/ac2-m1-scratch/pin_c23.py`. It hard-links every oracle except
C24 into a scratch mirror and points `oracle.COMMITTED_ORACLE_DIR` there; the
repository directory is untouched. C23 sha256
`feef6b382e2ba7dfcc47a30b917347517a8907361ab9e7b11fff0ff22e81224c`.
`selected_index()` (used in the AC2 file) asserts the certified projection.
These earlier batches (below) were not rerun on C24 except as listed above.

`python -m pytest -q --no-cov -o pythonpath="src . .claude-pr/ac2-m1-scratch" -p pin_c23 -p no:randomly …`

* `tests/services/dnd5e_state/test_sheet_derived_legality.py` and
  `tests/pipeline/rpg/test_rest.py`: **59 passed** (AC2 file: 14).
  Subclass level for all twelve and override witnesses; species type; setup
  names each fault with legal controls; split pools; dice/type repair through
  the API seam (preview, confirm, only those fields change); early subclass
  offered, removed alone, unoffered key refused; early subclass kept still
  levels; foreign/missing named, legal one not droppable; missing subclass
  named at setup and by a gaining revision; established multiclass not rejudged, new
  entry refused; wrong dice level no worse then repair; wrong pool never worse
  or spent; revisions adding each fault refused.
  `test_rest.py`: spend refused for a wrong pool; a legal pool reaches the
  unchanged untyped refusal.
* Sheet regression (repair, revision, proficiencies, base AC choice/legality,
  trait legality, Heroic Inspiration readiness, setup preferences):
  **213 passed**.
* Advancement batch (`test_sheet_advancement`, Primal Knowledge exchange,
  specialization, specialty Turn, hidden preference, correction and award
  Turns, Gift of the Depths, base AC Turn, rage Turn, `test_rest_creature`):
  **271 passed**.
* Fixtures corrected because they were genuinely illegal:
  `test_sheet_proficiencies.py` (`_fighter_rogue` lacked a d8; one Barbarian
  entry had Strength 8), `test_sheet_revision.py` (`fighter()` gives the
  Champion at level 3+), `test_setup_acquisition_preferences.py`
  (`_barbarian()` gives the Berserker at level 3+), `test_rest.py` (default rage Barbarian holds a d6
  pool; the untyped-spend assertion now uses a legal d12×3).
* Black, Ruff clean on all touched files; mypy strict clean on the six source
  files (`--follow-imports=silent`; unsilenced, two errors in `champion.py`:129
  and `checks.py`:898, not touched here).
* Peer AC1 edits were live in this worktree during these runs.

## HTTP and published cases (batch 1, history)

The Owner reported 123 HTTP/published cases passing before batch 1's last
edits. After them, setup names a missing subclass at level 3+ (`missing=True`
in `eligibility_failures`); a fixture proposing a level 3+ character without
a subclass fails by name (`missing_state at classes[…].subclass_record_key`).
The later API, GM-led setup (including remote access) and sheet-route run on
`crd-15d/m1-protections` (85 passed) is recorded in
`../m1-protections/README.md`.
`test_creature_reward_family_on_published_release.py::test_a_held_template_kill_pays_nothing[on_death_effect]`
failed once (`PIPELINE_ERROR`) in a 16-minute run that overlapped the C24
oracle landing. Its other cases passed. A rerun pinned to C23 errored at
setup: `g1_store` publication returned `INCOMPLETE` (projection `4e35ede4…`),
so the worktree's publication path no longer publishes C23 while C24 is
recorded. Published-release tests cannot be judged on either binding until
the C24 recording settles. Unresolved and not attributed. In play, AC2 code
is reached only through `revise_character` (e.g. an XP award), and there it
refuses only faults a change newly adds or worsens.

Not run in batch 1 (`httpx2` was absent from the shared interpreter):
* `tests/api/test_setup.py`
* `tests/api/test_rpg_sheet_routes.py` (the `grant_findings` mapping)
* `tests/api/test_crd22_review_round2.py`
* `tests/api/test_remote_fencing.py`, `tests/api/test_remote_isolation.py`
* `tests/ingestion/mechanical/test_crd21_rpg_startup.py`
* `tests/ingestion/mechanical/test_relentless_persistent_rage_on_published_release.py`
* `tests/ingestion/mechanical/test_remote_rpg_on_published_release.py`
* orchestrator setup-flow tests

Also not run: the full suite and coverage, the frontend, CI. Graphify refresh
was denied by the session's permission layer.

## Batch 2: grant evidence (16 December 2026, C24)

On `crd-15d/m1-protections` at `fdf3e992`. Focused diagnostics only.

| Case (C24, before) | Result | Disposition |
| --- | --- | --- |
| E1 resistance or Speed citing a held source that types none of the kind (Human fire resistance from `character_origins.human/speed`; Barbarian swim Speed from `classes.barbarian`) | accepted at setup and review; play refused it (`defense._explained`, Speed hold) | **patched**: invented (`trait_legality._types_none`), named, removable |
| E2 the same entry after an applied override stripped its source's typed grant (Dwarven Resilience) | accepted | **patched**: invented, "(an applied override changed it)"; nothing owed |
| E3 Dragonborn / Elf / Tiefling recording no Draconic Ancestry / Elven Lineage / Fiendish Legacy | accepted with any of the species' resistances, or a 35 ft. Elf | **patched**: `missing_state` on the field it decides; offered to the player; picked through repair |
| E4 `advance` judged only the proficiency half of the revision gate before preview, a server die or a stored player request | a gain the full gate refuses would be refused only after its die (a player's open request then blocks every other gain) | **patched**: whole gate on the fixed-value level first. Real witness **not found**: a gain adds its class's die to the stated and recorded pools alike (a wrong pool never moves further), and a level needing a subclass takes the pick; proved by a controlled test only |

Rules applied:
* **Types none = grants none, binding-level.** C22's scope (`review-15d-m1/candidate-c22/README.md`) typed every standing Speed and Resistance a species, class feature or feat gives. So on a binding typing the family anywhere, a held source with none of it grants none; a binding typing none (C21 and earlier) stays unjudged. Rage (active only), conditional and relational cases keep their earlier rulings. Override-*added* grants are judged as the effective authority states them (play still refuses overridden records, `certify_template`).
* **Origin choice.** Derived from the species' typed grants' `chosen` (`ORIGIN_CHOICE_SOURCES` vocabularies), not a hand list. Gnome and Goliath key no typed grant, so nothing is owed for them here. The review's `grant_choices` carries it (`kind` "draconic ancestor", keys `origin_choice:<vocabulary>:<value>`, every value the vocabulary admits); repair's existing `choose` takes one key. The pick is applied before the determined-omission repair, so one request records the choice, adds the grant it determines and removes a recorded species entry only the pick makes wrong ("removed: the choice replaces it"), all in the preview. A pick not offered, a second value or a stale revision is refused unwritten. Class-side options (Elemental Affinity) stay unrequired.
* Existing sheets: the revision gate refuses only new faults, so a stored Elf without a lineage still gains a level (tested). **Behavior change:** such an Elf's moves are now held (`SPEED_UNVALIDATED`) until the pick, as any Speed fault already was; a Dragonborn's or Tiefling's covered damage already refused ("records no choice").
* **Reading for the Owner to confirm (engineering, not an Owner Decision):** the module's rule is that nothing recorded is removed for the player (Q4). A pick is the one exception: a species entry that only the pick makes wrong (a stored Cold Resistance when Red is picked; an Elf's 30 when Wood Elf is) is removed in the same request, listed in the preview and written only on confirmation. Without it the pick could never pass the revision gate (it would add that entry's fault), and the entry could not be offered for removal beforehand because it is legal until the pick.
* **SRD premise checked:** every "You have Resistance to …" / Speed grant in `classes.md`, `character-origins.md` and `feats.md` maps to a typed C22–C24 grant (`GRANT_BASELINE`), Rage (while active), or C22's activated list (Draconic Flight, Large Form, Dragon Wings, Superior Defense). No standing grant is untyped, so no package fact is needed.

Changed: `src/afterworlds/pipeline/rpg/trait_legality.py`, `src/afterworlds/services/rpg_sheet.py` (`_full_repair`, `SheetReview.origin_choices`, `review`, `advance`), `src/afterworlds/api/rpg_sheet.py` (`grant_choices` mapping; no DTO or route changed). New: `tests/services/dnd5e_state/test_trait_grant_evidence.py`.

Evidence (`python -m pytest -q --no-cov -p no:randomly -o pythonpath="src ."`, rtk-summarized; `afterworlds` imported from this worktree):
* new file: 33 passed, including a stored Dragonborn's Cold Resistance removed and Fire added by picking Red (preview, then exactly `choices` and `damage_responses` written); the revision gate refusing an invented entry and a dropped lineage with the sheet unchanged; every value of the three vocabularies (16 alternatives) accepted with a sibling's grant replaced; setup refusal and acceptance (real database); the seam's view, preview (unchanged reload), 422 for an unoffered or doubled pick, 409 stale, confirm at revision 2 with reload; Elf move held then 35 ft.; Dragonborn fire refused then resisted; a stored Elf without lineage advancing; the advance gate refusing preview, server die and player request with no event written.
* Controlled negatives: with `_types_none` or `_unchosen_faults` bypassed the cases pass unnamed; with the old proficiency-only advance gate the advance test fails (run, then reverted).
* Regressions: sheet suites (trait, derived, advancement, repair, proficiencies, revision, base AC, Primal Knowledge, proficiency legality, rest) 465 passed; grant runtime, C19 guards, preferences, saves, reroll turn, play guards 301 passed; movement/spatial/damage 170 passed; setup, orchestrator service, correction and award Turns, Order cantrips, subclass seams, Rage 1386 passed.
* Black, Ruff clean; mypy strict clean (`--follow-imports=silent`) on the three source files.

* `test_srd_inventory.py`: 49 passed, 1 failed: `test_the_checked_in_inventory_passes_the_development_check`, because its linked published-release evidence (e.g. `test_creature_rest_on_published_release.py`) cannot import `httpx2` here (collection error, confirmed by running it alone). Environmental, not attributed to this batch. `test_sheet_grant_facts.py`, `test_state_validation.py`: passed (222 with the trait files). `test_certification.py` was not completed (stopped at the time limit).

Not run: `tests/api` and the published-release suites (no `httpx2`), the frontend (the panel renders `grant_choices` generically; not exercised with an origin choice), the full suite, coverage, pip-audit, detect-secrets, CI. Graphify refresh was denied by the permission layer.

Residuals as batch 2 left them (the "Later on this branch" section below
supersedes the setup, Order role and frontend items):
* Senses, size, languages and character condition immunities: not AC2's five fields; typed in no release (unchanged).
* Class-side choices no sheet records (Elemental Affinity, Fiendish Resilience's rest pick): unrequired, any offered option accepted.
* Magic-item Speed/Resistance/AC: runtime-derived, not recorded (C22 Q4).
* Established sheet missing a subclass: still no picker.
* By-name setup failures expected of older fixtures: a Dragonborn, Tiefling or Elf without its choice fails setup with `missing_state at damage_responses` or `missing_state at speeds`; a resistance or Speed recorded from a source that grants none, `inconsistent at …` "grants none under this binding".
* No new package fact was needed: every judged case reads C22–C24 facts. No preview prepared.

## Later on this branch: setup choices and the Order role

Detail and evidence: `../m1-origin-setup/README.md`. Focused diagnostics,
not acceptance.

* **Origin choice at GM-led setup.** The setup view offers every value of a
  missing Draconic Ancestry, Elven Lineage or Fiendish Legacy
  (`origin_choices`, the same offers as sheet repair). The Sojourner's pick
  (`POST /{story_id}/rpg/setup/origin-choice`, `RpgChooseOriginRequest`)
  becomes a new candidate revision that the Sojourner reviews; Accept
  stores it. An unoffered, doubled or empty pick is refused (422), a stale
  revision or moved authority is refused (409), and nothing is written.
  The setup writer prompt (v2) records a choice only as the Sojourner
  states it and leaves an unanswered origin choice to the screen. ADR-015c
  records the operation. `frontend/src/api/schema.ts` is generated
  (`dump_openapi_schema`, then `openapi-typescript`).
* **Player-confirmed replacement of an incompatible origin grant.** On the
  sheet and at setup alike, a pick records the choice, adds the grants it
  determines and removes a recorded species entry that only the pick makes
  wrong (a stored Cold Resistance when Red is picked; an Elf's 30 ft. when
  Wood Elf is). Each removal is listed in the preview (sheet) or the
  candidate's notes (setup) and is written only on the player's
  confirmation or Accept. Nothing else recorded is removed for the player,
  and nothing is inferred from a recorded effect. This is an engineering
  reading surfaced for review, not an Owner Decision.
* **Order role at setup and on existing sheets** (`pipeline/rpg/order_roles.py`).
  A Cleric's Divine Order or a Druid's Primal Order is judged by the same
  readers play uses: neither role recorded is `missing_state at
  spell_access`; an off-list role cantrip, two cantrips citing the role or
  both roles are named. A cantrip cited to the class proves no role. Setup
  names the fault (`order_role_failures`). An existing sheet offers one role
  choice through the repair it already has (preview, confirm, reload); a
  pick replaces what either role recorded and lists each removal. A
  class-cited cantrip off the class's list is named and can be replaced by a
  list cantrip. The revision gate (`revise_character`, `repair`, `advance`)
  refuses only a new Order fault. Judged only where the binding types the
  bonus (C24); earlier bindings are neither judged nor offered.
* **Frontend.** `RpgSetupPanel` offers the origin choice ("Record my
  choice"); `RpgSheetPanel` labels origin and Order choices without
  "proficiency". Panel tests cover the origin choice at setup and on the
  sheet and the Order role on the sheet.

Residuals:
* A level gain that reaches the Order revision gate has no database witness:
  the fixtures' level gains stop earlier at `level_history`. The gate is
  proved by the pure `revision_failures` test and the shared
  `_judge_revision` wiring.
* At setup, if the GameMaster lists an origin choice in `unresolved`
  despite prompt v2, that item stays a problem after the pick and Accept
  waits for a new proposal (pinned by a test).
* Established sheet missing a subclass: still no picker.

## Earlier statements now superseded

These lines of `docs/architecture/issue-15d-srd-playability.md` are dated
text, marked superseded in its C24 status ("Playtest boundaries"):
* :247–250: "every other field is untouched" and "subclass gain-level …
  validation";
* :749: Hit Point Dice listed among the repairs not offered;
* :753–756: Hit Point Dice, multiclass pooling and subclass gain level listed
  among the AC2 fields not started.

Subclass *activation* is unchanged: readers gate each subclass feature by
`gained_by` (`attacks`, `checks`, `defense`, `saves`), so an early subclass on
a legacy sheet grants nothing early.
