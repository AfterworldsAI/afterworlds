# M1 AC2: origin choices, Order roles and class cantrips (CRD Issue 15d, #231)

Branch `crd-15d/m1-protections` (base `fdf3e992`), binding C24. No CI or
activation claim is made here.

This closes three residuals from `review-15d-m1/m1-ac2/README.md`:

- GM-led setup had no route for the Sojourner's own origin choice.
- The Order role and class-cantrip gaps (`order-final.md` gaps 3 and 4), at
  setup and on existing sheets.
- The sheet panel's origin choice had never been exercised by a test.

## What is built

- **Setup origin choice.** The candidate view lists each origin choice its
  binding offers and the proposal does not record (Dragonborn ancestry,
  Tiefling legacy, Elf lineage), with every lawful value (`origin_choices`).
  `POST /api/stories/{id}/rpg/setup/origin-choice`
  `{expected_candidate_revision, choose}` records the Sojourner's pick as a
  new candidate revision, which they review before Accept.
- **Order role and cantrip check**, one module
  (`pipeline/rpg/order_roles.py`) shared by setup (`rpg_setup._judge`), the
  sheet review and the sheet revision check.
- **Sheet repair** for existing sheets: lawful role and cantrip choices are
  offered through the existing `grant_choices`, then previewed and
  confirmed through the existing repair.
- **Frontend.** `RpgSetupPanel` has origin fieldsets and "Record my choice".
  `RpgSheetPanel` headings omit "proficiency" for origin, role and
  class-cantrip choices. `client.ts` has `chooseOrigin`, and
  `frontend/src/api/schema.ts` is generated, including the route.
- **ADR-015c** records the operation: a Decision 2 "Origin choice" bullet
  and a Decision 3 row.
- **Setup prompt v2** (`docs/prompts/rpg_setup_writer.md`).

## Architecture Notes

- `origin-choice` mints a candidate revision outside a GM turn. It follows
  the same revision and ownership rules as `rules-package` re-judgement, as
  recorded in ADR-015c. The revision keeps the GM turn's `turn_id`; the
  Sojourner's pick is listed in the candidate's notes.
- The setup block shows `candidate_choices` (the recorded `choices`
  verbatim), so the GM can keep the pick.
- The Order check reuses the play readers `checks._role_recorded`,
  `_features` and `_order_fact` unchanged.
- The Sojourner's pick replaces a species entry that only the pick makes
  wrong, which is the sheet repair's existing rule. The replacement is
  listed in the notes, and nothing is stored until Accept.

## Rules

**Origin choice** (`rpg_setup.origin_choice_offers`, `choose_origin`).
- The offers are `trait_legality.origin_choices`, the same ones the sheet
  offers. Nothing is inferred from a wanted effect.
- A pick applies `trait_legality.chosen`, then adds only the grants the pick
  determines. An omission the GM already left stays a problem.
- The result is judged again, and the notes read "Chosen by the Sojourner: …".
- Refused cases write nothing:
  - a pick that is not offered, two values for one choice, or an empty
    request: `422`;
  - a stale revision, including a repeated request, or authority that has
    moved: `409`.

**Order role.** This covers each gained `checks.ORDER_CHECK_BONUSES` feature
whose bonus the binding types (C24). The play reader's checks apply: mode,
typed level 0, the owning class's bound list, and one citing entry. The
alternative role is read through `grants.chosen_option`. Neither role, both
roles, or a reader refusal is named. Bindings that do not type the bonus
(C23 and earlier) are not judged.

**Class and feature cantrips, by effective source.** Every `cantrip_known`
entry that is not an Order role entry is judged by its source. This checks
membership only; it does not count cantrips.

| Source | Admitted when | Otherwise | Offered |
| --- | --- | --- | --- |
| The class itself `(class, None)` | the class is held, its bound list has typed cantrips, the spell's typed level is 0, and it is on that list | `inconsistent`; `missing_authority` if the spell's level is untyped | a list cantrip in its place, or removal when the class has none to offer (Ranger, Paladin, a class not held) |
| The class with any component, e.g. `classes.cleric/core_traits` | never: no class component types a cantrip grant | `inconsistent` | the same spell re-cited to the class when it is a list cantrip, or another list cantrip |
| A class feature, e.g. `classes.paladin.fighting_style/blessed_warrior` | never in C24 | `missing_authority`; the entry is kept | nothing: the grant may be legitimate |
| Species, feat or other sources | not judged here | | |

In C24, Blessed Warrior and Druidic Warrior (`classes.md`:5580, :6364) are
prose-bound components with no facts. A stored grant cited to them is
preserved and named as unproven. A revision that newly adds one is refused.

**Sheet repair keys.**

| Key | Meaning |
| --- | --- |
| `order_role:{feature}:{alternative}` | the alternative role, with its typed training |
| `order_role:{feature}:{role}:{spell}` | the bonus role, with a list cantrip the character does not already know |
| `class_cantrip:{class}:{component or -}:{old}:{new}` | a class cantrip correction; an empty `{new}` removes it |

A role pick replaces whatever either role recorded, and the preview lists
each removal. These are refused with nothing written: an unoffered key, two
picks for one choice, or two picks naming the same cantrip (`422`); a stale
revision (`409`).

**Revision check.** `_judge_revision` is shared by `revise_character`,
`repair` and `advance`. It refuses only a fault the stored sheet did not
already carry: a dropped role, an unsupported cantrip, or a new feature
grant. A role newly gained by a level is asked for afterwards rather than
blocking the level.

**Class vs role.** Role entries cite `(feature, role)`; class entries cite
`(class, None)`. A class-cited cantrip never proves a role. Ordinary class
choices are unchanged.

**Prompt v2.**
- Record a choice only as the Sojourner stated it; leave an unanswered
  origin choice out, because the screen offers it.
- Cite the role's cantrip to the role (`classes.cleric.divine_order/thaumaturge`,
  `classes.druid.primal_order/magician`).
- Cite a class's own cantrip to the class itself, and only list cantrips.
  A Ranger or Paladin records none.
- Put an unchosen role in `unresolved`.

## Cases

| Case (C24, before) | Disposition |
| --- | --- |
| A GM-led Dragonborn, Elf or Tiefling candidate with no origin choice: Accept was held, and only the GM could change the candidate. | patched: every value is offered, and the pick becomes a reviewed candidate revision. |
| The GM recorded the effect (Cold Resistance) instead of the choice. | patched: all 10 ancestries are offered; picking Red removes Cold and adds Fire, and both changes are listed. |
| A Cleric or Druid with only class-cited cantrips: accepted at setup, refused in play. | patched at setup, and on existing sheets with a role choice. |
| An invalid role: off-list cantrip, two citing entries, or both roles. | patched: named, and the role choice is offered. |
| A class cantrip that is off its list, levelled, under an unrelated component, from a class the character lacks, or on a list with no cantrips (Ranger, Paladin). | patched: named, with a correction or removal offered. |
| A feature-cited cantrip (Blessed or Druidic Warrior). | fails closed: named as missing authority and kept. |
| Order role entries. | already safe: `checks._role_recorded`. |
| An older binding with the bonus untyped. | already safe: `checks._order_fact(...) is None`, so neither named nor offered. |
| The sheet panel's origin choice, previously labelled "proficiency" and untested. | patched, with a regression test. |

## Current limits

- **Cantrip counts are not judged.** This checks membership only.
- **Feature grants are unproven in C24.** The release does not record
  Blessed Warrior or Druidic Warrior grants, so a legitimate one shows as
  unproven. Choosing or executing those level-2 options is deferred.
- **No real level gain reaches the Order check in the current fixtures.**
  Cleric 2, and a Fighter level taken from Cleric 1, are both refused at
  `level_history` first. Level gains are proved through the pure
  `revision_failures` test and the shared `_judge_revision` wiring; a
  Fighter/Cleric multiclass fixture would close this.
- **Free-text `unresolved` notes are not matched to a pick.** If the GM
  lists an origin choice there, Accept stays held until the GM proposes
  again (pinned by a test).
- **The shared test builders still record Fire Bolt for every caster.**
  That is illegal on a Cleric, Druid, Bard, Warlock, Ranger or Paladin.
  Order tests use list cantrips, and the primal Ranger fixture records none.
  The setup and e2e paths checked by grep propose only Wizards.
- **The shared playability doc is not updated.**
  `docs/architecture/issue-15d-srd-playability.md` does not mention these
  checks.

## Evidence

The focused tests below ran on the final code and are diagnostics, not
acceptance:
- `tests/services/dnd5e_state/test_order_role_sheet.py`: 13 passed. It
  covers:
  - Cleric and Druid role picks: preview writes nothing; unoffered, doubled
    and same-cantrip keys get `422`; a stale revision gets `409`; confirm
    and reload leave no problems;
  - Protector replacing an invalid role;
  - an off-list cantrip replaced, an unrelated component re-cited, and a
    Ranger Fire Bolt removed;
  - the revision check, including a stored feature grant kept;
  - positive cases: a list cantrip, a role cantrip, a Wizard's Fire Bolt, a
    Ranger with none, and a species cantrip.
- `tests/services/dnd5e_state/test_origin_setup.py`: 25 passed. It covers:
  - the origin pick, notes and `candidate_choices`, refusals, the
    `unresolved` limit, and Accept;
  - Order role cases, including a controlled negative;
  - the effective-source cases against a clean control;
  - the C24 feature grants being untyped.
- Regressions: sheet repair, revision, advancement and derived legality;
  primal knowledge exchange; Order cantrip evidence; trait legality;
  selections; and two combat-turn files. All passed.
- Black and Ruff are clean on the changed files; mypy is clean on
  `order_roles.py`.

Owner-run checks:
- `schema.ts` was regenerated with `dump_openapi_schema.py` and
  openapi-typescript, including the route.
- Node 22 typecheck passed, and 250 frontend tests passed.
- Strict mypy over 377 files is clean, and frontend lint and format are
  clean, both run after the final change.
- The API/GM run (85 passed) predates the final cantrip tightening.

## Not shown here

- The API/GM suites rerun after the final cantrip tightening.
- The published and ingestion setup suites, and the orchestrator setup
  flow.
- Playwright `frontend/e2e/crd21-spine.spec.ts`.
- The full suite with coverage, pip-audit, detect-secrets, and CI.
