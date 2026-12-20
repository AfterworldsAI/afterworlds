# M1 AC2: class-choice repair — class cantrips, Weapon Mastery, Fighting Style (CRD Issue 15d, #231)

Branch `crd-15d/m1-contributors-and-repair`, base `0eecdc10` (#257 merged).
Binding: the selected C25 (projection `bca371d8-…`). Focused diagnostics
only. No CI, full gates, Codex review, inventory write, adapter or manifest
change, publication or acceptance is claimed.

Orientation: the Graphify refresh and `gh` (to read the #253 review
comment) were both denied by this session's permission layer. The reported
defect was taken from the two status lines: "the class-cantrip repair offers
exclude every known cantrip" (`docs/architecture/issue-15d-srd-playability.md`,
19 December "Remaining limits"; `m1-c25-regressions/README.md`) and "Weapon
Mastery and Fighting Style choices are unjudged" (same list;
`m1-integrated-sheet/README.md` "Residuals").

## 1. Class and role cantrip repair (`pipeline/rpg/order_roles.py`)

**Reproduced on base** (scratch `.claude-pr/m1-repair-scratch/test_repro_cantrips.py`, C25):

| Case | Base behaviour | Classification |
|---|---|---|
| R1. Both roles recorded (Guidance on Thaumaturge) and an off-list class cantrip | Guidance not offered to the class in the same request, though a Protector pick frees it. Offered after a first request | under-offer: one request is refused a legal end state. **Patched** |
| R2. Light legal under the class, and Light again under `classes.cleric/spellcasting` | "Keep Light" offered; confirming it wrote Light twice and named no cantrip fault | **defect**: a silent duplicate. **Patched** |
| R3. Two identical faulty entries | two choices with the same keys; one is fixed per request | **open, minor**. Off-list: a second request fixes the second. Two identical *wrong-citation* entries of an on-list cantrip: "Keep" now refuses ("known twice … also replace the other entry"), which the shared key cannot express in one request; replacing one and keeping the other works. Distinct keys would change the published key format; not done |
| R4. A Wizard with Guidance cited to `classes.cleric.divine_order/thaumaturge` | no failure at all: role entries were skipped by the class judge, and Orders not held were skipped by the role judge | **defect**: an invented grant undetected. **Patched** |
| R5. A cantrip cited to `divine_order/protector` | named `missing_authority`, kept | already safe: fails closed |

**The fix.**
* An offer (role or class) now excludes a cantrip only when an entry that
  no pick moves already knows it (`_fixed`). The movable entries are the
  faulty role's entries and the repairable class faults.
* `chosen` checks the result: each cantrip a pick places (kept ones
  included) is known once, otherwise it refuses ("would be known twice …
  or also replace the other entry"), and nothing is written. This replaces
  the earlier pick-against-pick check.
* A cantrip cited to an Order role whose feature the character has not
  gained is `inconsistent` and offered for removal (`class_cantrip:<feature>:<role>:<spell>:`).

The #253 rule stands: a cantrip known from a source that survives the
repair is still excluded (`test_m1_c25_regressions` passes unchanged).

**Tests:** `tests/services/dnd5e_state/test_class_cantrip_repair.py`, 9 tests:
* R1 in one request, both through the seam and through the sheet (view,
  preview writes nothing, confirm, reload, Guidance once and cited to the
  class);
* both double-knowing combinations refused;
* R2 refused and replaced;
* R4 named and removed.

Controls: a cantrip whose citation alone was wrong keeps "Keep"; a legal
class cantrip is not offered in place; a gained Thaumaturge is not named.

**Negative control:** the scratch plugin `negctl_base_order_roles.py` swaps
in base `0eecdc10`'s functions. 6 tests fail and the 3 controls pass.

## 2. Weapon Mastery (`pipeline/rpg/mastery_legality.py`, new)

**Before:** setup, the revision gate and the sheet accepted a Fighter 1 or
Barbarian 1 with no Weapon Mastery choice. They also accepted a Barbarian's
Longbow, too many kinds, and a Wizard with a Fighter Weapon Mastery choice.
Play then used no mastery or refused it. Advancement was already guarded:
`advancement.gained` writes a first level's choice, and every gain that grows
the count (Barbarian 4/10, Fighter 4/10/16) is refused at `gain_refusal`.

**Judged now,** from the component's one typed `WeaponMasteryChoiceFact` on C25:

| Rule | Count (C25 `count_by_level`, else `kinds_of_weapons`) | Kinds admitted |
|---|---|---|
| Barbarian (`classes.md`:262) | 2 / 3 at 4 / 4 at 10 | Simple or Martial **Melee** (`grants.mastery_kind_refusal`) |
| Fighter (:4727) | 3 / 4 / 5 / 6 | Simple or Martial |
| Paladin (:5570), Ranger (:6345), Rogue (:6974) | 2 | a weapon the character is proficient with (`grants.weapon_proficiency`); the categories are empty and proficiency is required |

* **Paladin, Ranger and Rogue are asked, like Fighter and Barbarian.** On
  base, `grants.weapon_mastery` refused **every** weapon attack once any kind
  was recorded under these rules (probe
  `.claude-pr/m1-repair-scratch/test_probe_play_reader.py`). An interim
  "not asked" shortcut here was removed by a peer's play-reader fix:
  `grants.mastery_kind_refusal(index, rule, kind, state)` is now the single
  predicate that play, setup, the revision gate, the review and the repair
  use. A kind is admitted when the character is validly proficient with it.
  The defect, the predicate table, the tests (**35 passed**), the negative
  control and that change's residuals are in [`play.md`](play.md). The
  adapter version and recertification are that peer's.
* **Faults named:**
  * unmade or short (Barbarian and Fighter): `missing_state`, path
    `choices[<source>].count`. **At setup this is a note, not a refusal.**
    The setup block never renders a component's `schema_id`, so a GameMaster
    proposal cannot state the record. The Sojourner makes the choice on the
    sheet after setup, and code writes the schema there. The note reads
    "… choose 3 kinds of weapon for Weapon Mastery (0 chosen); the Sojourner
    chooses them on the character sheet after setup".
  * too many: `bound_exceeded`;
  * a kind not admitted, not proficient, repeated, or not a record kind:
    `inconsistent`, path `.…<kind>`;
  * a choice under a Weapon Mastery not gained: `inconsistent`;
  * a kind limit typed in a shape not executed: `missing_authority`, kept.
* **Proficiency faults are not named twice.** A proficiency the sheet
  records wrongly refuses inside `weapon_proficiency`; that kind is not
  named here, because proficiency legality names the grant.
* **Wired into:**
  * setup `_judge`: blocking, except for an unmade choice (a note, above);
  * `_judge_revision` (only new faults, by code and path, so a partial
    repair or a level on a legacy sheet is never refused for what it was);
  * the sheet review (`grant_problems`, plus `mastery_choices` and
    `mastery_findings`);
  * the repair (`choose`/`remove` keys `weapon_mastery:<record>:<component>:<kind>`).
  * The repair removes first, then picks. A key not offered, or picks past
    the count, is refused with nothing written.
* **No contract changes.** No DTO or frontend change: the existing
  `RpgGrantChoiceDTO.remaining` and `RpgGrantFindingDTO` carry them. A
  repaired choice has exactly the shape `advancement.gained` writes (choice
  id `<class>:weapon_mastery`, component, schema).

**Valid alternatives admitted:** a Fighter's Longbow (a Barbarian's is
refused); a recorded Rogue Dagger (its Greatsword is refused); every kind a
Barbarian or Fighter rule admits is offered.

## 3. Fighting Style

**Probe** (scratch `test_probe_fighting_style.py`): every setup judge
together, on C25. All of these passed with no fault:
* a Fighter 1 with no Fighting Style feat;
* one with Defense;
* one with Alert (an Origin feat) as its style;
* one with two styles;
* a Wizard with Archery cited to `classes.fighter.fighting_style`.

**What typed authority proves, now judged:** a feat cited to a class or
subclass feature the character has not gained (the Wizard's Archery). It is
`inconsistent`, path `feats[<feat>]`, and removable (`feat_source:<feat>:<record>:<component>`).
A subclass feature counts from its own gain level: a Champion's Additional
Fighting Style feat is named at Fighter 6 and accepted at 7.

**Blocked on a typed successor (not built):** on C25 the three
`fighting_style` components and Champion's `additional_fighting_style`
carry no `FeatChoiceFact`. The four Fighting Style feats carry no
`FeatPrerequisiteFact`, and `FeatCategory` has no Fighting Style member. So
the following cannot be judged without inventing authority, and a gained
style's feat is kept unjudged
(`test_a_gained_fighting_style_feat_is_kept_unjudged`):
* that a gained Fighting Style takes exactly one feat;
* that it must be a Fighting Style feat (not Alert);
* the Paladin and Ranger alternatives (Blessed and Druidic Warrior,
  prose-only).

Play already refuses a feat there (`grants._check_feat_source`:
"states no typed feat grant or choice").

## Fixtures

**Shared builder changed (peers inherit it).**
`tests/services/dnd5e_state/builders.with_legal_grants` now makes each
Barbarian and Fighter Weapon Mastery choice (`with_mastery`: the first kinds
by key, for example Battleaxe, Blowgun and Club for a Fighter), as it makes
Expertise.
* Every "legal" fixture whose class gains Weapon Mastery therefore records the
  choice the SRD requires. That includes Paladin, Ranger and Rogue
  (proficient kinds, for example Club and Dagger for a Rogue; see
  [`play.md`](play.md) "Fixture effect").

**Fighter 10 beneath the admission guard.**
`test_heroic_warrior_level_preference.py` lifts `gain_refusal` to reach a
Fighter 9 → 10 write. That gain grows the Weapon Mastery count from 4 to 5,
which `gain_refusal` refuses in the product. The bypass therefore met the
revision gate's new `missing_state` "choose 5 kinds … (4 chosen)", and all
three tests failed.
* The fixture now also wraps `advancement.gained` (and `gained_state`, which
  calls it) to make the fifth kind with `with_mastery`. This is test-only.
* The full revision gate still judges the gained sheet. The preview, confirm,
  `advanced` event, stale retry, player-rolled request and stored
  preference assertions are unchanged.
* No production guard, `REVIEWED_LEVELS` entry or level admission changed.

Other `gain_refusal` bypasses checked, both passing unedited:
* `test_sheet_proficiencies.py:512`: a Fighter 1 entry, where the choice is
  written with the gain, so nothing grows.
* `tests/pipeline/rpg/test_heroic_warrior_preference.py:80`: pure offer
  functions, no revision gate.

The builder fallout that `play.md` names
(`test_overlapping_class_mastery_choices_stay_separate_and_count_once`) now
passes on the current tree, unedited here.
* The published-release playtest (`test_m1_playtest_on_published_release.py`)
  and the Owner runner (`m1-playtest/owner_bodies.py`, `m1-owner-play/`)
  take their bodies from it, so their legal Fighter now records three kinds.

## Evidence (focused, `venv/Scripts/python.exe`, C25)

* Black, Ruff (changed files) and `mypy src/` (380 files): clean.
* `scripts/run_focused_tests.py` on `order_roles.py` and the cantrip, #253,
  Order-sheet, retained-cantrip, origin-setup and cantrip-evidence files:
  **101 passed**.
* `test_mastery_legality.py` (my tests, before the peer change): **24
  passed**.
* An earlier focused run (128 passed, 7 failed) caught the peer's play tests
  mid-edit. The completed `test_mastery_legality.py` gives **35 passed**
  ([`play.md`](play.md) "Evidence"), which supersedes that run.
* Fighter 10 bypass fix (pytest, no coverage):
  * `test_heroic_warrior_level_preference.py`: **3 passed**. Before the
    fix, all 3 failed with the `missing_state` above.
  * Sibling bypasses `tests/pipeline/rpg/test_heroic_warrior_preference.py`,
    `test_setup_heroic_warrior_preference.py` and
    `test_sheet_proficiencies.py::test_a_first_level_in_a_new_class_writes_and_logs_its_entry_grants`:
    **19 passed**.
  * `test_roll_source_certification.py::test_overlapping_class_mastery_choices_stay_separate_and_count_once`:
    **1 passed**.
  * Black and Ruff on the changed test file: clean.
* **Broad run: stopped after more than 65 minutes, with no result.**
  * Scope: `tests/services/dnd5e_state`, `tests/pipeline`, and the sheet
    and setup API.
  * It was stopped because peers kept editing its files during the run.
  * The ripple of the shared-builder change over the 72 dependent files,
    including the published-release playtests, is **not verified**.

## Dependencies and residuals (flagged)

* **Setup Writer prompt** (`docs/prompts/rpg_setup_writer.md` v3): no change
  is needed. An unmade choice is a candidate note, not a refusal; the GM
  cannot state its schema anyway. A GM-proposed record is still judged.
* **Fighting Style feat removal** is witnessed through the sheet
  (`test_the_sheet_removes_a_fighting_style_feat_never_gained`).
* **Peer edits in the shared worktree:** `attacks.py`, `creature_attacks.py`,
  `creature_effects.py`, `damage.py`, `lifecycle.py`, `prose_holds.py`,
  `m1_owner_play.py` and the AC1 files carried other sessions' uncommitted
  edits during these runs, so the results are for that combined tree. One
  `black src/afterworlds` run of mine may have reformatted their lines
  (formatting only; all six were Black-clean afterwards).
* **Play:** an unmade Weapon Mastery is not guarded in an attack (no mastery
  is used), which is the recorded stance for unmade choices. A guard like
  Expertise's would be an adapter change (version and recertification), not
  built.
* **Play reader over-refusal** (Paladin, Ranger and Rogue masteries refused
  for every kind on base): fixed by the peer change in
  [`play.md`](play.md). Its residuals stay there: multiclass entry, the
  Cleave and Nick sites, and the architecture doc's stale "not asked" lines.
* **Fighting Style:** needs the typed successor described in section 3.
* The Long Rest swap of a kind is the rest path's (refused today with the
  other rest options).
* Not run: the full suite with coverage, pip-audit, detect-secrets, CI,
  Codex, the published-release suites, the frontend and a browser test.
