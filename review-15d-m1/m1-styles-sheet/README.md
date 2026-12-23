# #231 M1 — Fighting Style choices on the sheet (styles session)

Branch `crd-15d/m1-combat-styles` from `ee8e56a7`. Not committed and not
acceptance. Evidence below is focused diagnostics only; the final gates are
the Owner's.

## Authority

* SRD 5.2.1: `classes.md`:4713 (Fighter 1), :4801 (Champion 7), :5576/:5580
  (Paladin 2, Blessed Warrior), :6360/:6364 (Ranger 2, Druidic Warrior);
  `feats.md`:17 (a feat is taken once), :83-107 (the four style feats).
* Recorded C26 (schema 38) facts: `fighting_style_feat`,
  `fighting_style_feat_choice`, `fighting_style_cantrip_option`
  (`.claude-pr/m1-styles-scratch/contracts.md` rev 3).

## What the player can do (on C26)

| Path | Where | Behaviour |
| --- | --- | --- |
| Choose a style feat | setup, sheet | Offered while unchosen; the four style feats only. |
| Blessed / Druidic Warrior | setup, sheet | Two distinct level-0 cantrips from the Cleric / Druid list, instead of the feat. |
| Champion additional style | setup, sheet | Must differ from every held feat. |
| Leave it pending | setup, sheet, gain | Setup notes it; the sheet offers it (`grant_choices`). It blocks nothing and grants nothing. |
| Choose at a level gain | Fighter 2, 5 | A pending style is offered with the level, defaulting to "Choose later". |
| Replace the Fighter's feat | Fighter 2, 5 | "Keep X" by default; a different style feat replaces it. |
| Repair a legacy sheet | sheet | An invented, duplicate, surplus, or both-feat-and-option entry is named and removable; remove and re-pick in one request. A valid legacy feat, including one cited to the feature without a component, is kept. |

Refused, with nothing written: a feat that was not offered, a partial
Warrior choice, a feat together with the option, a pick that is not offered
on an advance.

## Boundaries kept

* **No progression gate opened.** Fighter 1 as a new class stays out of
  `REVIEWED_LEVELS`; on C25, `fighting_style.level_refusal` also refuses any
  level that brings an untyped style. Champion 7, Paladin 2 and Ranger 2
  remain unadmitted level gains (setup and sheet only).
* **Older binding.** C25 (loaded by path in the tests) judges nothing, offers
  nothing and holds nothing (`held_style_feats` is empty), so a legacy sheet
  is never refused for it.
* **No unearned benefit.** Play reads `held_style_feats` (the mechanics
  worker's `grants.fighting_style`). A pending or invalid style gives no
  bonus; an invalid pick is refused by name in play.
* Not built: replacing a Warrior cantrip on a level gain (no Paladin/Ranger
  level is admitted). Casting the cantrips (no general spellcasting family).

## Decision for the Owner

* **A pending style is a choice, not a sheet problem.** It appears in
  `grant_choices` and the setup notes, not in `grant_problems`. A pending
  Weapon Mastery appears in both. The reason: shared builders auto-complete
  Mastery, and auto-picking a style would change combat numbers in peer play
  tests. Showing it as a choice keeps it visible without that fixture churn.
  If you want it listed as a grant problem as well, the change is one line
  in `rpg_sheet.review`, plus builder and fixture updates.

## Files

* `src/afterworlds/pipeline/rpg/fighting_style.py` (new): validation, offers,
  repair, revision gate, level offer and gain, `held_style_feats`.
* Wiring:
  * `pipeline/rpg/advancement.py`: the style refusal, offer, pick and gain;
  * `pipeline/rpg/order_roles.py`: Warrior cantrips are judged in `fighting_style.py` when typed;
  * `services/rpg_setup.py`;
  * `services/rpg_sheet.py`;
  * `api/dto.py`, `api/rpg_sheet.py`;
  * `frontend/src/RpgSheetPanel.tsx`, `frontend/src/api/schema.ts`.
* Tests:
  * `tests/services/dnd5e_state/test_fighting_style.py`;
  * `tests/ingestion/mechanical/test_fighting_style_on_published_release.py` (HTTP);
  * `frontend/src/RpgSheetPanel.fightingStyle.test.tsx`;
  * `tests/services/dnd5e_state/test_subclass_pick.py` (Champion text);
  * `tests/pipeline/rpg/test_proficiency_legality.py` (the Fighter-entry
    write test also patches the untyped-style refusal).

## Evidence

See `evidence.md` (filled in after the C26 selection and the
`CERTIFIED_RELEASE` flip).
