# M1 AC2: Weapon Mastery play reader for Paladin, Ranger and Rogue (CRD Issue 15d, #231)

This follows `README.md` §2 and its residuals. Branch `crd-15d/m1-contributors-and-repair`,
base `0eecdc10`, in the shared worktree with peers' uncommitted edits.
Binding: the selected C25. These are focused diagnostics only. This change claims
no CI, full gates, Codex review, inventory write, recertification,
publication or acceptance.

## The defect

* `grants.mastery_kind_refusal` required each kind's category to be in
  `rule.categories`.
* On C25, the Paladin (`classes.md`:5570), Ranger (:6345) and Rogue (:6974)
  rules type `categories=()` and `requires_weapon_proficiency=True`. Every
  kind therefore returned `invalid_selection`, "not an admitted weapon kind",
  and the function's own missing-authority branch was never reached.
* As a result, every weapon attack refused for a character who recorded any
  choice under those rules.
* §2 therefore stopped asking for the choice (the `shortcut:` in
  `mastery_legality._judge`). A legal pick was withheld only because of this
  reader bug.

## The fix: one legality predicate

`grants.mastery_kind_refusal(index, rule, kind, state=None)` is now the single
predicate used by play (`grants.weapon_mastery`), setup, the revision gate,
the sheet review and the repair (`mastery_legality`). Advancement's call
(`advancement._mastery`, which has no character) is unchanged and fails
closed.

| Case | Result |
|---|---|
| Kind is not a weapon record of exactly one category | `invalid_selection` |
| Rule names categories, and the kind is outside them | `invalid_selection` (Fighter and Barbarian unchanged) |
| Rule says Melee only, and the kind is Ranged | `invalid_selection`; no single range group gives `missing_authority` (unchanged) |
| Rule requires proficiency, and the character is validly proficient (`grants.weapon_proficiency`) | admitted |
| Rule requires proficiency, and the character is not proficient | `invalid_selection`: "the character has no proficiency with …" |
| Rule requires proficiency, and the proficiency grant itself is wrongly recorded | the grant's own refusal propagates in play, which refuses before any die |
| Rule requires proficiency, and no character is supplied | `missing_authority` (missing evidence) |
| Rule types neither categories nor proficiency | `missing_authority` |

`mastery_legality` changes, in `src/afterworlds/pipeline/rpg/mastery_legality.py`:

* **Shortcut removed.** Paladin, Ranger and Rogue are asked, the same way as
  Fighter and Barbarian. A rule that types neither limit is still not asked,
  because it has nothing to offer.
* **Offers are what play admits.** A kind whose proficiency is refused is
  never offered (`_offerable`).
* **Wrongly recorded proficiency.** A kind that rests on a refused
  proficiency is not named a second time, because proficiency legality
  names the grant. The kind can still be removed and takes no place in the
  count, so its replacement is offered. Without this, the sheet had no repair
  path. A probe found that removing only the grant was refused, because it
  made the kind newly wrong. Removing both without a pick was also refused,
  because the count became newly short.
* **Stale selections.** Play refuses a choice made under another schema. The
  sheet now names those kinds (`inconsistent`: "chosen under another version
  of this rule") and offers to remove them. A new pick is never appended to a
  stale-schema record.

**Not changed:**

* No DTO, frontend, adapter, manifest, inventory or generated data.
* No new effect family, and no class progression.
* No advancement edit.
* The unmade-choice stance: setup records a note, not a refusal. Play uses no
  mastery and does not refuse. `_blocking` reads only Hit Point problems, so
  an unmade choice blocks neither a level nor a turn. It is a sheet prompt,
  exactly as for the Fighter. That is the whole change for unselected
  choices.

## Advancement (probe, no edit)

Probe file: `.claude-pr/m1-damage-scratch/test_probe_mastery_entry.py`. Case:
a Fighter 5 entering each class on C25.

* **Paladin:** refused for "lay on hands, spellcasting, weapon mastery,
  prepared spells".
* **Ranger and Rogue:** refused first for the multiclass skill choice, and
  then for their level-1 features.
* `advancement._mastery` returns `None` for all three, because their
  progression states no level-1 `weapon_mastery` quantity.

So advancement withholds these entries for other families' reasons, not
solely because of this bug. `_mastery`'s character-less predicate call would
fail closed (`missing_authority`) if it were reached. Residual: to offer the
choice at a multiclass entry, `_mastery` must judge proficiency against the
entered character.

## Fixture effect

`builders.with_mastery` fills every open choice from `ml.choices`. Every
legal Paladin, Ranger and Rogue fixture therefore now records two kinds: the
first offered by key, for example Club and Dagger for a Rogue. These kinds
are judged and executed in play, so an attack with them now uses the
mastery the player selects. The file is unedited; the effect follows from the
predicate.

## Tests (`tests/services/dnd5e_state/test_mastery_legality.py`)

**New or replaced:**

* `test_a_proficiency_limited_mastery_is_asked_from_proficient_kinds`, for
  each of the three classes. It replaces `…_is_not_asked`.
  * Asked at 2, with the offers matching the predicate.
  * Rogue offers include Dagger, Rapier and Shortsword, and exclude
    Greatsword and Longbow.
  * Paladin and Ranger offers include Greatsword and Longbow.
* `test_a_rogues_recorded_kind_is_judged_by_proficiency`: Greatsword is
  named, and the place it leaves is asked.
* `test_a_chosen_proficient_kind_applies_its_mastery_in_an_attack`, for
  each of the three classes. Real attack on a Wolf:
  * A chosen Club applies Slow (Speed −10 ft).
  * Not selecting Slow lands the hit and uses no mastery.
  * Counterpart: with Dagger and Shortsword chosen instead, selecting Slow
    is refused before any die, and the plain hit still lands.
* `test_a_fighters_choice_is_unchanged_control`.
* `test_a_kind_without_proficiency_refuses_before_any_die`: a Rogue with
  Greatsword chosen.
  * The attack is refused (`invalid_selection`, no dice).
  * Removing the Greatsword and picking a Club repairs the choice, and the
    next attack applies Slow.
* `test_an_erased_proficiency_grant_unseats_its_kind`: with the Simple grant
  removed, Club and Dagger are named and play refuses.
* `test_a_wrongly_recorded_proficiency_is_not_offered_nor_named_twice`.
* `test_the_sheet_repairs_the_grant_and_the_kind_resting_on_it`, through
  `run_sheet_repair`:
  * Removing only the grant is refused, and nothing is written.
  * Removing the grant and the kind, with a Club pick, in one request
    reaches revision 2 with no problems. The reload shows the grant gone and
    Club and Dagger recorded, and the attack applies Slow.
* `test_a_choice_under_another_schema_is_named_and_chosen_again`:
  * Play refuses the stale choice. The sheet names and removes its kinds and
    re-records them under the current schema, and the attack applies Slow.
  * A partial pick goes onto a fresh record while the stale kinds stay
    named.
* `test_missing_evidence_is_missing_authority_not_a_verdict`: no character,
  an untyped rule, and a non-weapon kind.
* `test_a_stored_rogue_chooses_on_the_sheet_and_attacks_with_it`, a stored
  Rogue with no choice:
  * The view asks, with no Greatsword offered.
  * The preview writes nothing.
  * Confirm and reload record Club and Rapier, and the reloaded sheet's
    attack applies Slow.

**Negative control:** the scratch plugin
`.claude-pr/m1-damage-scratch/negctl_old_mastery_predicate.py` swaps in the
base predicate. With the 34-test version of the file, 12 tests failed and 22
passed, and the controls passed.

## Evidence (focused, `venv/Scripts/python.exe`, C25)

* Black, Ruff (changed files) and `mypy src/` (380 files): clean.
* `scripts/run_focused_tests.py` on `grants.py`, `mastery_legality.py` and
  `test_mastery_legality.py`: **35 passed**.
* Mastery, weapon-attack, AC1, #253 regression, M1 published-release playtest,
  M1 owner-play and the three M1 orchestrator suites: **455 passed**.
  (`test_masteries`, `test_weapon_attacks`, `test_ac1_contributor_comparison`,
  `test_m1_c25_regressions`, `test_m1_playtest_on_published_release`,
  `test_m1_owner_play`, `test_m1_priority_defenses`,
  `test_m1_contributor_turns`, `test_m1_integrated_masks`.)
* `tests/services/dnd5e_state`: **858 passed, 3 failed**. All three
  failures are in `test_heroic_warrior_level_preference.py`: a Fighter
  level-up is refused by `_judge_revision` with "choose 5 kinds of weapon …
  (4 chosen)". They fail the same way with the base predicate swapped back
  in, and this change is inert for a Fighter with a current-schema choice.
  The cause is the AC2 worker's revision gate meeting Fighter count growth
  at level 10, so it is **not caused by this change**. It is left for that
  worker: either the gain should ask for the extra kind, or the gate should
  not treat a level's new count as a new fault.
* `test_certification.py` + `test_roll_source_certification.py`: **476
  passed, 1 failed**.
  * The failure is
    `test_overlapping_class_mastery_choices_stay_separate_and_count_once`:
    two `classes.fighter.weapon_mastery` records, where one was expected.
  * `legal_character("classes.fighter", 1)` now records the builder's
    Fighter choice (§2 "Fixtures"), and the test appends its own choice.
  * This is fixture fallout from the shared builder change, **not caused by
    this change**. Not edited, because it is a peer's certification test.
  * Fix: the test should replace the builder's choice rather than append
    to it.
* Not run: the full suite with coverage, pip-audit, detect-secrets, CI,
  Codex, the frontend and a browser test.

## Follow-up: duplicate Weapon Mastery record in fixtures (test-only)

**Defect family.** A fixture takes a legal character from the shared
builder, which now records the class's Weapon Mastery choice (`with_mastery`;
Paladin, Ranger and Rogue since this change). The fixture then *appends*
its own record at the same source, so the sheet holds two records for one
feature.

**Fix.** Each site now *replaces* the builder's record at that source, so
there is one record per source. No assertion is removed or weakened. No
production file is edited.

| Site | Builder record duplicated | Disposition |
|---|---|---|
| `test_roll_source_certification.py::_entered_barbarian` (used by `test_overlapping_class_mastery_choices_stay_separate_and_count_once`) | Fighter | **patched**: *before* replaces any builder choice at its source (record and component). The failing assertion `sources.count(FEATURE) == 1` now holds as written. |
| `test_rage_combat.py::_toppler` (legal Barbarian 3 plus Quarterstaff/Club) | Barbarian | **patched**: replaces it. It passed before, but carried two records; its Topple came from the second. |
| `test_sheet_advancement.py::test_entry_keeps_a_recorded_rogue_mastery_choice` (`_orc_rogue` through `with_legal_grants`) | Rogue (new with this change) | **patched**: replaces it, adds an assertion that one Rogue record is held, and drops the stale docstring line saying play with a Rogue choice is a residual |
| `test_masteries.py::_fighter` | none (`complete_character` makes no choice) | already safe: the base is built without `with_legal_grants` |
| `test_mastery_legality.py::_mastery` | n/a | already safe: replaces every `.weapon_mastery` choice |
| `test_sheet_proficiencies.py`, `test_rest.py`, ingestion tests | n/a | already safe: these record no mastery choice onto a builder state (the gain writes it, or only text is compared) |

The sweep covered every `weapon_mastery` occurrence under `tests/`.

**Targeted regression** (focused, C25). Black and Ruff are clean on the
three files.
* `scripts/run_focused_tests.py` with `--check` on the three files: **9
  passed**.
  * The formerly failing certification test.
  * Its sibling `test_a_barbarian_mastery_attack_after_entry_certifies_its_feature`.
  * The five `_toppler` cases.
  * The Rogue entry test.
* `test_rage_combat.py` in full: **102 passed**.

The three Fighter level-10 failures in
`test_heroic_warrior_level_preference.py` are a peer's and were not touched.

## Residuals

* `docs/architecture/issue-15d-srd-playability.md` still says Paladin, Ranger
  and Rogue are "not asked" (around :2952) and that Rogue Weapon Mastery is
  refused in play (:3080–3084). Not edited here: it is the integrating
  worker's to reconcile.
* The play change moves adapter behaviour. The peer refresh
  `review-15d-m1/m1-repair-inventory/repair_refresh.py` already declares
  this change (adapter `15b-d20-25`); the recertification is theirs.
* The Cleave (`attacks.py`:1090) and Nick (`economy.py`:209) call sites use
  the same reader and predicate. Neither is separately exercised for these
  three classes.
* Multiclass entry into these classes: see "Advancement" above.
* The Long Rest swap remains the rest path's to deliver.
