# M1 AC2: sheet legality and player repair (CRD Issue 15d, #231)

Branch `crd-15d/m1-playability-evidence` on `4625fc4f`, binding the selected
C26. Not committed, not acceptance. Evidence is focused diagnostics only.
Graphify was not refreshed or queried, because the assignment forbids a
graph rebuild.

Authority: SRD 5.2.1 `classes.md`:288 (Ability Score Improvement: "or
another feat of your choice for which you qualify"); `feats.md`:17 (a feat
is taken once), :87–:105 ("Fighting Style Feat (Prerequisite: Fighting
Style Feature)"); the C26 contract (`.claude-pr/m1-styles-scratch/contracts.md`
rev 3 §1–2).

## 1. Identical faulty entries (R3 of `m1-choice-repair`), and the family

**Before.** Two identical faulty class cantrips shared one repair key.
* `order_roles.choices` offered two choices that could not be told apart.
* `chosen` mapped both to one choice, so only one could be made per request.
* The panel could not send the key twice either.

**The defect family:** identical entries sharing one repair key. The bounded
sibling audit:

| Site | Before | Disposition |
|---|---|---|
| Class and role cantrips (`order_roles`) | one entry per request | **patched**: one choice, `remaining` = n, each pick a different option (the k-th replaces the next entry). A lone "Remove" (nothing may replace it) removes every identical entry. The key format is unchanged. |
| Fighting Style feats and option cantrips (`fighting_style.edited`) | one removal per request. Two identical off-list Blessed Warrior cantrips needed two requests. | **patched**: `Finding.entries` counts the faulty entries a key removes. A standing entry ("already held") is never removed with its repeat. |
| Weapon Mastery kind chosen twice (`mastery_legality.edited`) | removing the repeat removed the standing kind too, so it had to be re-picked in a second request | **patched**: the standing copy is kept (`keep_one`). |
| A style feat repeated under one Ability Score Improvement (new judge, §2) | an over-count fault and an "already held" fault shared one key, so removal took both | **patched** before handoff: a repeat is not counted, and only the repeat is removable |
| Weapon Mastery choice with fewer offered kinds than its count | the panel's whole-choice rule could never be satisfied | **patched**: `remaining` is capped at the number of options. The server already accepted partial picks. |
| Origin trait findings, proficiency findings, subclass findings | not inspected for this family | **out of scope** |

The API now passes `order_roles.Choice.remaining`, which `api/rpg_sheet.py`
had fixed at 1. There is no DTO or schema change: `RpgGrantChoiceDTO.remaining`
already existed.

## 2. A Fighting Style feat through an Ability Score Improvement

**Before (probe on C26, through `rpg_setup._judge`):**
* A Wizard 4 with Archery cited to its Ability Score Improvement was
  **accepted**, a silent invented grant.
* A Fighter 4's legal Archery through the Ability Score Improvement was
  accepted, and play then refused it by name.

**Now judged** (`fighting_style._through_feat_choices`) at setup, by the
revision gate and in the sheet review and repair. It applies to any feat
choice that is not a style feature's: the source component's typed
`feat_choice` and the feat's typed `fighting_style_feat`.

| Case | Verdict |
|---|---|
| The choice names the feat, or admits "any feat whose prerequisites are met", and a typed class style feature (any option taken there, Blessed or Druidic Warrior included) was gained **before** the gain the feat is taken at | legal; `held_through_feat_choices` |
| The style feature came only after that gain (Wizard 4, then Fighter 1) | `inconsistent`, removable. The detail names both character levels from `level_history`. |
| Repeated gains under one choice (Wizard 4, Fighter 1, Wizard 5–8: the Wizard 8 gain qualifies, the Wizard 4 gain does not) | each gain judged at its own level: as many style feats are legal as gains after the first style feature. Any beyond that are `inconsistent`, removable. |
| No style feature gained (the Wizard) | `inconsistent`, "requires the Fighting Style feature", removable |
| A multiclass sheet with no `level_history`, where order decides the verdict | `missing_state` on `level_history`, with no removal offered. It asks only for the level order. When every order gives the same verdict (single class, own class's style before the gain, no style at all), it is decided without asking. |
| The choice admits neither (for example an Origin-feat choice) | `inconsistent`, removable |
| The feat is already held from another source, in either order | `inconsistent`, the later entry, removable |
| More feats under the choice than its gains | `bound_exceeded`, removable; a repeat is not counted |
| The citation is a source typing no feat grant or choice (a species trait), or a record that does not exist | `inconsistent`, "grants no feat", removable. No arbitrary source carries a style feat. |
| The choice's class feature has not been gained (a Wizard 3) | `mastery_legality`'s existing finding, not named twice |
| The record is cited without a component | read as its one component typing a feat grant or choice, as a legacy style citation is |

Setup judges the proposed `level_history` the same way (Wizard-first is
refused, Fighter-first accepted).

**Prerequisite source.** The runtime `AuthorityIndex` carries no reference
resolutions. The prerequisite is therefore read from the typed
`fighting_style_feat_choice` features, with no class hard-coded. A test pins
that these are exactly each style feat's reviewed
`alternatives-*-feats.<feat>-category` destinations in the C26 oracle.

**No offer is built.** Level 4 is not an admitted gain (`REVIEWED_LEVELS`),
and no Ability Score Improvement chooser exists for any feat. A new chooser
would be a new family. The route is judge, reject and repair of a recorded
entry: a GameMaster's setup proposal, or a legacy sheet.

## 3. A pending Weapon Mastery is completable in the player path

Witnessed over HTTP on the published-release store with the selected
binding (`test_m1_mastery_choice_on_published_release.py`):
1. GM-led setup proposes a Fighter 1 with no choice. It is accepted with the
   note "… (0 chosen)".
2. The sheet offers the choice whole (3).
3. An unoffered or repeated kind is refused, with nothing written.
4. The preview writes nothing. The confirm writes the choice, which survives
   a reload under the component's current `schema_id`.
5. `grants.weapon_mastery` admits the chosen kinds and no other.

The dead ends hunted:
* the whole-choice rule against fewer options (patched, §1);
* a repeated kind whose removal lost the standing kind (patched, §1).

The others were checked and are already safe:
* a `closed` review offers nothing only while a GameMaster ruling is held;
* stale-schema kinds are removed and re-picked in one request (existing
  test).

## Runtime: the ASI route in play (integration, now owned here)

**Certification implications, early.** This is a runtime change:
* `grants.fighting_style`'s behaviour and certified dependency set change;
* the cert peer must bump the adapter version and repin the
  certification;
* the cert peer owns the pins and fixtures, and none of those files is
  edited here.

* **What plays.** `grants.fighting_style` admits a feat that
  `fighting_style.held_through_feat_choices` holds. That is the sheet's own
  judge, so the sheet and play cannot disagree.
* **No doubled bonus.** It returns one value per feat, whichever route
  holds it.
* **What it certifies.** The runtime collector is the authorities dict
  that attacks and defense already merge into `relied`/`templates`. No
  combat module was edited. The dict holds `source:` digests
  (`certify_template`) for:
  * the feat;
  * the choice's source record (`classes.<c>.ability_score_improvement`);
  * the style feature that met the prerequisite (by level order, else the
    class's own);
  * each class whose progression gains them.
  * The new `fighting_style.through_feat_choice_rests_on` supplies the
    records the holding rests on. An override of any of them refuses
    `INCOMPATIBLE_CERTIFICATION`.
* **Record dependencies the cert peer should add:**
  * every `classes.*.ability_score_improvement` record with a typed "any
    feat" choice;
  * every class-level `fighting_style` feature, now read as a
    prerequisite, not only as a style source;
  * the four style feats' `category` components.
* **Everything else still refuses by name in the reader, before any die:**
  * an ASI that was not gained;
  * a source granting no feat, or a record that does not exist;
  * the wrong order of levels;
  * a multiclass with no `level_history` where the order decides;
  * a **stale** history (one not matching the class levels), which now
    counts as no order in `_qualified_gains`. The model refuses such a
    history; a `model_copy` need not.
* **Found, not mine:** every Fighter 3+ attack refuses
  `unsupported_capability` on Champion's Improved Critical. So the whole
  ASI Archery attack is proven on a Fighter 1 → Wizard 4. The Fighter 4
  route is proven at the reader, and its AC through `defense.armor_class`.
* `grants.weapon_mastery` refuses every mastery when a kind is recorded
  twice (grants.py:1387). The repair now removes only the repeat, so the
  sheet path restores it.

## PR #260 P2: one grant however it is cited

**Defect family:** a feat choice's grant identity. `_feat_facts` read a
bare citation (`classes.fighter.ability_score_improvement`, no component)
and the explicit `/ability_score_improvement` as the same grant. But the
ASI judge counted the two citations separately and grouped them
separately for timing. So a Fighter 4 could take Archery and Defense
through one ASI, one per citation form, and play held both.

**The fix:** one resolver, `grants.feat_grant_component` /
`feat_grant_identity`. It returns the component the citation names, or,
for a bare record, the record's one feat-typed component. Absent or
ambiguous resolves to the raw citation, so those cases stay distinct.

| Site | Disposition |
|---|---|
| `fighting_style._through_feat_choices`: the count | **patched**: counts by resolved grant, so style and non-style feats under one grant count together |
| `fighting_style._through_feat_choices`: the timing groups | **patched**: grouped by resolved grant. Each entry keeps its own citation for its path and removal key, so a bare entry stays removable (`…:-:drop:<feat>`). |
| `fighting_style._feat_facts` | **patched**: now uses the shared resolver (same behaviour) |
| `grants._check_feat_source`: the count (play's generic feat check) | **patched**: counts by resolved grant. A bare citation never *admits* a feat there (`_facts` refuses it), but it was left out of the count. So an explicit non-style feat (the ASI feat) beside a bare Archery under one gain passed. |
| `fighting_style._judge` (style-feature picks) | **already safe**: the admission check `component_key in (f.component, None)` puts both forms in one `good_feats` count |
| `grants.weapon_mastery`, `mastery_legality` | **not this family**: a bare choice is skipped or keyed apart, never resolved to the component |
| `defense.py`:438/:775, `created_turns.py`:112 | resolve a bare citation for a single read, with no count or timing: **out of scope** |

**Recertification implication:** this is a runtime verdict change in
`grants` and `fighting_style`, after the `15b-d20-27` recertification
noted below. The cert peer decides whether to bump the adapter version.
Legal sheets are unchanged; only over-granted sheets now refuse.

## Recertification dependencies and inventory links (for integration)

* No adapter, manifest, capability or certification pin is moved here.
  `grants.fighting_style` did change (above), so recertification is
  **required** before this counts. `held_style_feats` is untouched.
  *Done by `../m1-cert/`:* adapter `15b-d20-27`, recert passed, and the
  record dependencies are certified per subject (`source:` digests), with
  an override of each refusing (tested).
* Inventory rows these tests bear on, to be linked by the coordinator (no
  inventory file edited here):
  * the four style feats' `/category` components, for the prerequisite
    route;
  * the class `ability_score_improvement` components;
  * `classes.cleric.divine_order/thaumaturge` (its "two identical faulty
    entries" open note is now closed by test);
  * `classes.paladin.fighting_style/blessed_warrior`;
  * the five `weapon_mastery` components.
* The shared architecture doc's AC2 residue (lines 3075–3080 and 3371) was
  stale on two of its three items. *Restated* in its "M1 current status
  (playability evidence …)".

## Readings and tradeoffs for the Owner

* **Prerequisite timing** (reviewer correction, now built): qualification is
  judged when the feat is taken, using the recorded level order. It is no
  longer a tradeoff.
* **Pre-existing, not fixed (outside this change):** the sheet view of a
  multiclass character with no `level_history` raises in
  `proficiency_legality.open_choices` → `grants._classes` ("a multiclass
  character's level history is not recorded"). Before this judge is reached,
  the sheet already fails on that shape, so the `missing_state` ask is
  witnessed at the judge, not through the sheet. Setup requires the history.
* **Duplicates across routes.** The later entry in `feats` is the one named
  (the existing first-holder rule). The player removes that entry. Removing
  the earlier one instead is not offered.

## Files

* `src/afterworlds/pipeline/rpg/order_roles.py`, `fighting_style.py`,
  `mastery_legality.py`, `grants.py` (`fighting_style()`), `api/rpg_sheet.py`
  (one line)
* `tests/pipeline/rpg/test_m1_asi_fighting_style_play.py` (new);
  `test_fighting_style_play.py` (one docstring)
* `tests/services/dnd5e_state/test_m1_sheet_legality_repairs.py` (new)
* `tests/services/dnd5e_state/test_m1_feat_grant_identity.py` (new, PR #260
  P2)
* `tests/ingestion/mechanical/test_m1_mastery_choice_on_published_release.py`
  (new)
* `frontend/src/RpgSheetPanel.identicalCantrips.test.tsx` (new; no
  component change)

## Evidence

All runs used `venv/Scripts/python.exe` (imports from this worktree), one
process at a time, with no coverage.

* **Before** (scratch probe on C26, since deleted): `rpg_setup._judge` raised
  no problem for a Wizard 4 with Archery through its Ability Score
  Improvement.
* **Lint and types:** Black and Ruff are clean on every changed file.
  `mypy` is clean on the 4 changed source files. A whole-tree `mypy src/`
  was not run.
* **`scripts/run_focused_tests.py`:** the new
  `test_m1_sheet_legality_repairs.py` (17) plus the sibling suites:
  * `test_class_cantrip_repair`, `test_fighting_style`,
    `test_mastery_legality`, `test_order_role_sheet`,
    `test_order_role_retained_cantrip`, `test_m1_c25_regressions`,
    `test_origin_setup` and `test_fighting_style_play`;
  * result: **177 passed**.
* **HTTP witness:** `test_m1_mastery_choice_on_published_release.py`
  **1 passed** (909 s, 740 s of it the published-store fixture).
* **After the last source edit** (a `mypy` annotation in
  `mastery_legality`): `test_fighting_style_on_published_release.py` and
  `test_mastery_legality.py` gave **36 passed**.
* **An earlier combined run was stopped** at the 10-minute background limit,
  after 17 passes. It was superseded by the separate runs above.
* **After the review fixes** (the repeated Ability Score Improvement feat,
  the component-less citation and the removal-choice wording): the new
  file (19 tests), `test_fighting_style`, `test_class_cantrip_repair`,
  `test_order_role_sheet`, `test_m1_c25_regressions`, `test_origin_setup`
  and `test_fighting_style_play` gave **143 passed**. Black, Ruff and
  `mypy` are clean. The published-store runs were not repeated: neither
  reaches an entry cited to an Ability Score Improvement.
* **After the acquisition-time correction:** new tests cover both orders,
  repeated gains, missing history, a source granting no feat, a nonexistent
  record, a duplicate in either order, and setup by proposed order. The new
  file, `test_fighting_style` and `test_fighting_style_play` gave
  **84 passed**. Black and Ruff are clean. `mypy` is clean on
  `fighting_style.py` (the final edit only wrapped a string). The other
  sibling suites were not repeated: only `fighting_style.py` changed.
* **Runtime ASI route** (`grants.py`, `fighting_style.py`, the
  `mastery_legality` docstring; new
  `tests/pipeline/rpg/test_m1_asi_fighting_style_play.py`):
  * the new file plus `test_fighting_style_play`,
    `test_fighting_style_controls`, `test_m1_sheet_legality_repairs`,
    `test_fighting_style` and `test_mastery_legality` gave **149 passed**;
  * Black, Ruff and `mypy` (3 source files) are clean;
  * the published-store and recertification runs were not done (the cert
    peer's).
* **PR #260 P2** (on `e6e0dd10`; new
  `tests/services/dnd5e_state/test_m1_feat_grant_identity.py`, which is
  separate so the earlier evidence reproduces unchanged). It covers:
  * both legal forms, on the sheet and in play;
  * an over-grant in two forms, in either order: each entry named, each
    removable under its own citation, and play holding neither;
  * the ASI feat plus a bare Archery: the sheet names Archery, and play's
    generic count refuses;
  * two Wizard ASI gains under three level orders, with one feat alone
    fitting the later gain.

  Results:
  * the new file, `test_m1_sheet_legality_repairs`, `test_fighting_style`,
    `test_m1_asi_fighting_style_play`, `test_fighting_style_play`,
    `test_fighting_style_controls` and `test_mastery_legality`:
    **158 passed**;
  * the generic feat-count neighbours `test_bounded_checks` and
    `test_proficiency_legality`: **175 passed**;
  * Black, Ruff and `mypy` (`grants.py`, `fighting_style.py`) are clean.
* **Frontend (run by the reviewer):** `RpgSheetPanel.identicalCantrips`
  **1 passed**, and typecheck, lint and format are clean. This session could
  not run it (`npx`/`npm`/`node` denied).

**Not run:** the full suite with coverage, pip-audit, detect-secrets, the
inventory checks (the coordinator's), CI, Codex, a browser test and the
remaining published-release suites. The builder and fixture ripple is not
expected, because no shared builder changed.
