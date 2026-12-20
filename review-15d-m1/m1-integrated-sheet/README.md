# CRD Issue 15d (#231) M1 AC2: sheet legality on C25 (integration slice)

Branch `crd-15d/m1-integrated-play` on `0f8a5830` (#255 merged), binding
the selected, certified C25 (projection `bca371d8-c6cb-56de-a846-c5a08bf1e119`,
adapter `15b-d20-22`, manifest `15b-manifest-18`; none moved here). Uncommitted
working tree.

This note:

* accepts nothing and closes no inventory row;
* publishes and activates nothing, and contacts no live provider;
* makes no git writes and touches no AC1, inventory, version or shared doc.

## What was traced

The player paths that commit a sheet, against AC2's wording (Speed, maximum
HP, AC, resistances and proficiencies; omitted as well as invented grants;
a repair path; the last valid state kept; creation and advancement):

| Path | Entry point | Judges |
|---|---|---|
| Creation | `rpg_setup._judge` (proposal and Accept) | validator, readiness, HP maximum, proficiencies and training, base AC, Speed and resistances, HP Dice and creature type, subclass and multiclass entry, Order role |
| Advancement | `rpg_sheet.advance` → `_judge_revision` | the same families as revisions (new faults only), before any die |
| Repair | `rpg_sheet.repair` (preview, confirm) → `_judge_revision` | the same |

HP (`sheet_legality`): every `HitPointMaximumIncreaseFact` C25 types is read
(the Constitution rule, Dwarven Toughness once and per level, Draconic
Resilience once and per Sorcerer level from Sorcerer 3;
`.claude-pr/m1-integrated-scratch/probe_hp.py`). No untyped M1 increase was
found. Class and subclass gain, HP and repair were not re-derived: the
existing witnesses (`m1-playtest-sheet` audit table) were rerun on C25
(below).

## Gap found and closed: an Expertise choice left unmade

**Before** (`probe_judge.py`, the `_judge` chain without a session): a
Rogue 1 recording no Expertise passed every judge. C25 types
`ExpertiseChoiceFact` on `classes.rogue.expertise` (2 at Rogue 1 and 6),
`classes.bard.expertise` (2 at Bard 2 and 9), `classes.ranger.deft_explorer`
(1 at Ranger 2), `classes.ranger.expertise` (2 at Ranger 9) and
`classes.wizard.scholar` (1 at Wizard 2, from Arcana, History,
Investigation, Medicine, Nature or Religion). The invented half (a third
pick, a skill without proficiency, a repeat) was already refused by
`grants.skill_proficiency`. The omitted half was not: the module said
"Expertise counts are not judged". No Owner hold covered it (the
playability doc's "Held, not decided in code" says only that counts are
judged by `grants`).

**Fix** (`pipeline/rpg/proficiency_legality.py`). An Expertise choice is a
held choice like a skill choice:

* `_held_facts` yields each held class feature's `ExpertiseChoiceFact` with
  its number of gains (`grants._gains`), and `_choices` asks
  `count_per_gain × gains` picks (kind `EXPERTISE`);
* `report` counts recorded Expertise grants against their source; an unmade
  one is `missing_state at skill_proficiencies` ("… offers 2 Expertise
  choice(s); 0 recorded, choose 2 more"). The count limit stays
  `grants.skill_proficiency`'s, now run after the pick-count checks, so an
  over-taken skill choice is not reported twice through an Expertise grant;
* `open_choices` offers every skill the play reader
  (`grants.skill_proficiency`) accepts as Expertise beside what is recorded:
  a skill the character is proficient in, on the source's list, not already
  Expertise. Picks use the existing repair `choose` keys;
* `open_choices` judges the options against the sheet without its refused
  grants. Before, a sheet holding one legal and one refused Expertise offered
  an empty choice (`probe_deadend.py`: `OPEN expertise 1 []`), so the player
  could remove the bad pick but never make the good one. Now removal and the
  new pick go in one request;
* `describe` names an Expertise grant "stealth Expertise".

**Behaviour change.** New Rogue 1, Bard 2+, Ranger 2+ and Wizard 2+
candidates that leave Expertise unmade are now refused at proposal and
Accept until re-proposed with it. The setup prompt and `[RPG Setup]` block
never mention Expertise (grep of `src/` setup modules and `docs/prompts/`).
The refusal names the choice, but the model is not told in advance. That
shared prompt is not edited here; it is a residual (below).

No route, DTO or frontend change: `grant_choices` carries kind `expertise`
and the panel renders it generically ("choose 2 expertise").

The revision gate, unchanged, refuses only new faults, so a stored sheet
without Expertise still gains a level, and a partial pick (one of two) is
refused as a new failure.

**Product-path witnesses**
(`tests/services/dnd5e_state/test_expertise_legality.py`, service and
API-seam level on a seeded store: real database, the committed SRD seeded
behind the binding; not HTTP against the published C25 release):

* creation: Rogue 1, Bard 2, Ranger 2 and Wizard 2 candidates name the
  unmade choice through `validate_candidate`; a made one names none; a
  third pick and a pick without proficiency are still named; Accept refuses
  the Rogue's unmade candidate with nothing stored and the setup phase kept,
  then stores the made one, which reloads with both picks read by play as
  Expertise (multiplier 2);
* repair, through the API seam: the view names the omission and offers the
  Rogue's proficient skills only; one pick of two and a stray unoffered
  key are refused (422) unwritten; the preview lists both picks and writes
  nothing; confirmation writes revision 2 changing only
  `skill_proficiencies`; the same request again is `409
  sheet_revision_stale`; the reload has no grant failure and no open choice;
* advancement: a stored Rogue 1 without Expertise (300 XP) gains Rogue 2,
  its skills unchanged, and the choice is still offered after it;
* remove and replace: a stored Rogue with one legal Expertise and one on an
  untrained skill shows the bad one as removable and one open pick offering
  the other proficient skills; removal alone is refused (422) because it
  leaves the choice unmade, and removal plus a pick writes revision 2 with no
  grant failure.

**Controlled negative.** With the `ExpertiseChoiceFact` branch of `_choices`
disabled, all 9 original cases fail (run, then reverted). The
remove-and-replace case was added with the dead-end fix; its before-state is
`probe_deadend.py`.

## Gap found and closed: Protector or Warden with part of its training

**Before** (`probe_protector.py`, the `_judge` chain): a Cleric 1 that records
Protector with Heavy armor training but no Martial weapons, or the reverse,
gained no new failure and no repair choice. `grants.chosen_option` treats any
one cited grant as the choice, and play then silently lacks the omitted
training. The role is identifiable from the grant that remains.

**Fix** (`pipeline/rpg/order_roles._role_failure`). When the training-giving
role is chosen, every grant its typed `WeaponAndArmorGrantFact` states
(`_alternative_grants`, already used by the repair) must be recorded and
cited to the role. Otherwise the sheet gets `missing_state at spell_access`
naming what is missing. Nothing new in repair: the existing role choice
already offers Protector, and that pick replaces both roles' entries with the
whole training. Druid Warden goes through the same code.

**Witness** (`test_order_role_sheet.py::test_protector_missing_part_of_its_training_is_named_and_repaired`,
both halves): the partial sheet is named; a revision from whole to partial is
refused as a new failure; through the API seam, the view names it and offers
Protector; a doubled pick (422) and a stale revision (409) leave the stored
sheet as it was on reload; confirmation writes revision 2 with no problem
left; the reload reads Protector chosen with Heavy armor training.

**Multiclass check** (`probe_protector_multiclass.py`). Fighter 1 / Cleric 1
picking Protector duplicates training the Fighter already has. With the
Owner's rule that overlapping fixed grants keep both provenances
(`test_an_overlap_of_fixed_grants_keeps_both_provenances`), the result is no
grant failure, no role failure and no open choice, so the new requirement
leaves no multiclass sheet unrepairable.

**Behaviour change.** A Cleric or Druid candidate or revision citing
Protector or Warden with only part of its training is now refused, naming
the missing grant.

## Rollback and the last valid state

For both faults, rollback here means a refused write leaves the stored sheet
unchanged; that is witnessed by reload equality after each refusal:

* Expertise: Accept of the unmade candidate stores nothing and keeps the
  setup phase; the partial pick, the stray key and the removal alone (422)
  and the preview leave revision 1 unchanged on reload;
* Protector: the doubled pick (422) and the stale request (409) leave
  revision 1 unchanged on reload.

The transactional rollback of a write that fails partway is the shared
`rpg_sheet` path, which neither fix touches. It was not re-witnessed for
these faults. For setup, the existing
`test_crd21_rpg_startup.py::test_acceptance_commit_failure_and_changed_authority_leave_setup_intact`
passed on the final source.

A removal alone being refused is consistent with existing skill choices:
`test_sheet_proficiencies.py:826` refuses removing a removable repeat on its
own (it leaves the choice short, a new failure) and accepts it with a
replacement.

## Fixtures corrected (genuinely illegal after this)

* `builders.with_legal_grants` makes each open Expertise choice last, one
  source at a time (`with_expertise`), so legal fixtures are legal. Before,
  a legal Ranger 15 took Animal Handling for both of its Expertise sources.
* `test_proficiency_legality._rogue_barbarian` and
  `test_sheet_proficiencies::test_owner_decision_b_through_the_players_repair`
  swap or open the Rogue's skill picks; their Expertise is now made after
  the swap, so it rests on skills the character still has.
  `test_primal_knowledge_judges_another_source_by_when_it_was_gained` puts
  its Intimidation Expertise in place of one of the two.
* `test_a_multiclass_character_holds_the_entry_traits_not_the_starting_set`
  counts the Rogue's skill grants without its Expertise feature's.

No assertion about a judge's verdict was loosened.

## Residuals (not built)

* **Play guard.** A check whose skill a pending Expertise could take is not
  refused: it rolls at proficiency. This keeps the recorded stance for
  unmade skill choices ("An unmade choice has no known value, so it is
  reported by review but not guarded in play"). Review and repair name and
  offer it.
* **Setup prompt.** It does not tell the model about Expertise, so a first
  proposal for the classes above may be refused once and re-proposed. Editing
  the shared prompt is outside this slice.
* **Weapon Mastery and Fighting Style.** A Fighter 1 or Barbarian 1 with
  neither choice recorded is accepted at setup (`probe_choices.py`). They
  are not AC2's named fields; recorded here for the Owner, not built.
* **Unreachable gains.** No admitted level gives Expertise (Rogue 6, Bard 2
  and 9, Ranger 2 and 9 and Wizard 2 are refused for their other features),
  so no gain takes an Expertise pick yet. A first level in Rogue, Bard or
  Ranger is still refused for its multiclass skill choice.
* Carried from earlier notes, unchanged: languages, senses, size and
  condition immunities are typed in no release; magic-item derived values
  are runtime-only; recorded HP evidence stays final (C13 D3).

## Evidence

All focused diagnostics on C25, not acceptance or full-gate evidence.
`venv/Scripts/python.exe`.

* Black, Ruff: clean on every changed file. mypy strict on all of `src/`:
  no issues in 379 source files.
* `scripts/run_focused_tests.py` on `test_proficiency_legality.py`,
  `test_sheet_proficiencies.py`, `test_subclass_pick.py`,
  `test_proficiency_play_guards.py`, `test_sheet_derived_legality.py`:
  first 153 passed, 6 failed (classified above: one duplicate-report
  ordering in `report`, five fixtures); after the fixes **159 passed**.
* `test_expertise_legality.py`: **9 passed**; 9 failed under the mutation.
  After the dead-end fix: **10 passed**. With it,
  `test_proficiency_legality.py` and `test_sheet_proficiencies.py`:
  **116 passed** (first run 115 passed and 1 failed, an assertion of mine
  expecting the label without its "from <source>" suffix; the test was
  corrected).
* The Protector fix plus every Order-role file (`test_order_role_sheet`,
  `test_order_role_retained_cantrip`, `test_subclass_pick`,
  `test_origin_setup`, `test_m1_c25_regressions`, `test_prose_holds`,
  `test_order_cantrip_evidence`, `test_champion_c24`,
  `test_order_check_bonus`, `test_order_bonus_turn`,
  `test_falls_c24_turn`): **275 passed**; after the mypy-only rename, the
  four core files: **68 passed**.
* Wider runs: see "Wider regression" below.

## Wider regression

`python -m pytest -q --no-cov -p no:randomly -o pythonpath="src ."`. Each
run is labelled by the source it ran on: (E) the first Expertise fix only;
(D) plus the dead-end fix; (F) final, plus the Protector fix.

* (F) all of `tests/services/dnd5e_state` and `tests/api/test_rpg_sheet_routes.py`,
  `test_setup.py`, `test_crd22_review_round2.py`: **877 passed** (16 min).
  On (E): 813 and 61 passed;
* (E) the play files that build Rogue, Bard, Ranger or Wizard 2+ fixtures, or
  read skill proficiency (`test_hidden_relentless_endurance_turn`,
  `test_falls_c24`, `test_reroll_turn`, `test_roll_source_certification`,
  `test_unchosen_subclass_play`, `test_bounded_checks`,
  `test_order_check_bonus`, `test_ac1_contributor_comparison`,
  `test_m1_c25_regressions`): **434 passed**. `test_order_check_bonus` and
  `test_m1_c25_regressions` were rerun on (F) in the Order-role run.

The builders' blast radius: every remaining file outside `dnd5e_state` that
imports `legal_character`, `with_legal_grants`, `srd_character` or
`complete_character`:

* (D) 26 `tests/pipeline/rpg` files (auras, creature effects, saves, weapon
  attacks, contests, adjudication service, proficiency play guards and
  others): **1366 passed, 1 failed**. The failure was
  `test_auras.py::test_a_holder_inside_the_area_is_still_asked_about_the_others`
  (a Paladin, no Expertise). What was observed: `test_auras.py` changed
  during the run (the traceback's line 1030 holds that call at line 1104
  now), and it carries another session's uncommitted diff. Rerun alone on
  the current files: **1 passed**; (F) the whole file: **54 passed**;
* (D) 13 orchestrator turn files and `tests/test_e2e_gm_led.py`: **194 passed**;
* (F) `test_m1_playtest_on_published_release.py` (a Fighter) and
  `test_crd21_rpg_startup.py`: **17 passed** (12.6 min; the release setup
  takes 5 to 6 min per module). The other 10 published-release files that
  import the builders (armor/speed, rage, relentless, bounded d20, sunlight,
  SRD state, RPG actions, remote RPG, action lifecycle) were **not run to
  completion**. Two whole-set attempts were stopped: one because it predated
  the Protector fix, one after 40 min with no visible output, since the
  output pipe held everything until the end.

Not run: the full suite, coverage, pip-audit, detect-secrets, the frontend
(unchanged), CI and Codex review. Graphify refresh was denied by the
permission layer.
