# Evidence: Fighting Style sheet paths on recorded C26 (22 Dec 2026)

Binding: recorded C26 `srd-5-2-1-corpus-8781d4e0-a3b-c26.json`
(SHA-256 `66910f56…9440`), projection `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`.
`CERTIFIED_RELEASE` names that projection. Worktree `crd-15d/m1-combat-styles`
on `ee8e56a7`. Nothing is committed.

Every run used `scripts/run_focused_tests.py`, one process at a time. These
runs are **focused diagnostics only**, not acceptance or full-gate evidence.
No full suite and no inventory checks were run.

## Runs on C26

| Target | Result |
| --- | --- |
| `tests/services/dnd5e_state/test_fighting_style.py` + `test_proficiency_legality.py::test_a_new_class_entry_records_its_fixed_multiclass_grants` | 23 passed |
| `tests/ingestion/mechanical/test_fighting_style_on_published_release.py` (HTTP) | 1 passed (7 min) |
| `test_subclass_pick`, `test_origin_setup`, `test_order_role_sheet`, `test_mastery_legality` | 93 passed, 4 failed (C26 fallout, below); after the fixes, the re-run of `test_origin_setup` + the order-role node: 27 passed |
| `test_sheet_advancement`, `test_sheet_proficiencies` | 91 passed, 9 failed (C26 fallout, below); after the fixes, the re-run of `test_sheet_proficiencies` + the admitted-cell nodes: 29 passed, then the last node 1 passed |
| `tests/api/test_rpg_sheet_routes.py`, `test_sheet_repair`, `test_trait_legality` | 104 passed |
| `frontend/src/RpgSheetPanel.fightingStyle.test.tsx` (vitest) | 3 passed; Prettier clean |
| mypy strict (`fighting_style`, `rpg_sheet`, `advancement`, `order_roles`); Ruff; Black | clean |

Earlier runs, before the C26 selection, that were not repeated (they covered
`tsc`, ESLint, the four sheet-panel vitest files and `test_heroic_warrior*`)
are not claimed for C26.

## What the HTTP test proves (published C26 store, player routes)

A Fighter 1 at 300 XP wears Chain Mail and has no style (a legacy sheet,
seeded test-only).

1. **The unchosen style is visible and blocks nothing.**
   * `GET /rpg/sheet` offers the four style feats in `grant_choices`.
   * `problems` and `grant_problems` are both `[]`.
   * The Fighter 2 offer has `fighting_style_options` (four feats) and `fighting_style_replacing: null`.
   * The play reader's Armor Class has no `defense` term.
2. **Defense is chosen through the repair route.**
   * The preview (`confirm: false`) lists the grant and writes nothing.
   * Confirm, then reload: the revision is +1 and the choice is gone.
   * `defense.armor_class` on the reloaded sheet gives `breakdown.defense == 1` and a value of plain + 1.
3. **Refusals write nothing.** Choosing `feats.alert` returns 422, and choosing Defense again returns 422. The revision and feats are unchanged.
4. **Fighter 2 replaces the style.**
   * The offer shows `replacing == feats.defense` and its options exclude Defense.
   * An advance naming Defense returns 422.
   * The Archery preview shows `level_gain.fighting_style == feats.archery` and writes nothing.
   * Confirm, then reload: level 2, the feats are `[feats.archery]`, and the Armor Class is back to plain.

## The service tests (`test_fighting_style.py`) on C26, with C25 by path

They cover:

* legal picks;
* an unmade style;
* invented, duplicate and surplus feats;
* the Champion's style differing from the Fighter's;
* Blessed Warrior and Druidic Warrior with real Cleric and Druid list
  cantrips (off-list and twice refused);
* picks made whole;
* the revision gate;
* a legacy feat cited without a component (held, removable, replaceable);
* the Fighter replacement through a player die request and the log;
* a pending style offered with a level and left pending;
* a Rogue's Fighter 1 entry refused on the sheet;
* setup notes and refusals, with the problem list unchanged by a legal Paladin or Champion 7 pick;
* rollback on a refused repair or advance.

**C25 negative control.** It judges nothing, offers nothing, holds nothing,
and refuses any level bringing a style.

## Sibling C26 fallout fixed (tests built on the old untyped baseline)

* `test_order_role_sheet::test_the_gate_refuses_new_unsupported_cantrips_and_keeps_feature_grants`:
  a Blessed Warrior cantrip on a Cleric is now refused as `inconsistent`
  (no Paladin level; `fighting_style` names it), no longer as `missing_authority`.
* `test_origin_setup`:
  * the fail-closed feature-cantrip case now uses Second Wind, which is still untyped;
  * the Warrior options are asserted as typed and judged by `fighting_style`;
  * the Dragonborn Fighter's setup notes include the visible "choose a
    Fighting Style feat" note.
* `test_sheet_advancement::test_every_admitted_cell_gains_a_valid_sheet`:
  Fighter 2 and 5 now return `level_choices` (the style offer). Picks are
  taken only when a subclass is offered; the style is left pending.
* `test_sheet_proficiencies`: the proficiency-choice assertions filter out the
  Fighter's style choice (`_grant_choices`), and the Sage test filters out the
  style note.

## Not run, or open

* Other suites that hold Fighter, Paladin 2 or Ranger 2 sheets and assert
  `grant_choices` or setup notes exactly may show the same benign fallout.
  The full suite was not run.
* `test_inspiration_award.py:61` and `test_m1_c25_regressions.py:54` still
  pin C25 (runtime owners), and `test_srd_inventory.py` belongs to the
  inventory owner. None of these are mine.
* Cert blocker 2 (the style feature record is not certified at attacks and
  AC) belongs to the mechanics session.
* The decision on a pending style as a choice rather than a grant problem is in `README.md`.
