# CRD Issue 15d (#231) M1: Heroic Inspiration on the player's sheet (C25 slice)

Branch `crd-15d/m1-inspiration-c25` at `fb8428f3`, in a shared working
tree. This note:

* accepts nothing and closes no inventory row;
* publishes and activates nothing, and contacts no live provider;
* makes no git writes.

Peers own the other parts of this work:

* the award pipeline and prompt (`pipeline/rpg/inspiration.py`, `service.py`,
  `caller.py`, prompt v48; `.claude-pr/m1-award-scratch/award.md`);
* the C25 recording;
* certification;
* aura saves.

This slice owns the player-facing sheet for the GameMaster's award.

## Owner decision needed first: a hidden spend is visible as a state change

The brief asks for the actual holding, with no hidden outcome shown. In one
case these conflict:

* The player has opted in (`reroll_natural_1`).
* A hidden D20 Test rolls a natural 1 and spends Heroic Inspiration.
* The sheet then shows "not held".
* The player therefore learns that some hidden roll was a natural 1.

The default (unset) never spends on a hidden roll, so it never shows this.
Current HP after hidden damage is likewise shown as actual today. The
only alternative would show a false holding, so masking was **not
built**. Owner to decide whether this is acceptable.

## What changed

| File | Change |
|---|---|
| `services/dnd5e_state/validation.py` | `heroic_inspiration_award_allows_preference(index)`: the award fact (`play.d20_tests/gaining_heroic_inspiration`, family `heroic_inspiration_award`) and Heroic Inspiration's reroll are both typed. A stored `heroic_inspiration_hidden_reroll` is admitted where this holds, or where Resourceful or Heroic Warrior offers it, as before. The shared `heroic_inspiration_preference_offered` is unchanged, so setup and advancement offers do not move. |
| `services/rpg_sheet.py` | `heroic_preference_offered(...)` requires three things: no gain source offers it; the binding allows it; and a delivered award exists for this story's sheet. The award is found by the operation in the record's provenance (`rpg_roll_audit.modifiers_json`), whichever audit path wrote it. `SheetReview.heroic_preference_offered`. `set_heroic_inspiration_preference(...)` copies `set_primal_strength`'s gate order: stale revision, then the same `blocking_events` refusal, then not offered, then a no-op, then a held correction, then `revise_character`. |
| `api/dto.py` | `RpgSheetViewDTO` gains `heroic_inspiration` (bool, or null when unrecorded), `heroic_inspiration_hidden_reroll` and `heroic_inspiration_preference_offered`. New `RpgHeroicInspirationPreferenceRequest` (`extra=forbid`). |
| `api/rpg_sheet.py`, `api/routes/rpg_sheet.py`, `api/app.py` | `POST /api/stories/{id}/rpg/sheet/heroic-inspiration-preference` under the story lock. Added to the remote `ScopedSeam` allowlist. |
| `frontend/src/api/schema.ts` | Regenerated (`scripts/dump_openapi_schema.py` then `openapi-typescript`, as in `generate-api-types`). The diff is only the additions above. |
| `frontend/src/api/client.ts`, `frontend/src/RpgSheetPanel.tsx` | The panel shows "Heroic Inspiration: held / not held". When offered, it adds a checkbox, unchecked by default, that saves on change. |
| Frontend fixtures | `heroic_inspiration_preference_offered: false` added to the `RpgSheetView` literals in `RpgSheetPanel{,.baseAc,.heroicWarrior,.order,.origin,.primalHeld}.test.tsx` and `StoryView.test.tsx`. The field is required in the generated type, as `correction_held` is. |
| New tests | `tests/ingestion/mechanical/test_heroic_inspiration_sheet_on_published_release.py` (HTTP, published store); `tests/services/dnd5e_state/test_heroic_inspiration_award_preference.py` (validation, C24 vs C25); `frontend/src/RpgSheetPanel.heroicInspiration.test.tsx`. |
| Registries | `tests/api/test_rpg_sheet_routes.py` (the route list; a new body test that refuses any holding field); `tests/api/test_remote_fencing.py` (unscoped and cross-account seam calls; owner over HTTP); `tests/api/test_remote_isolation.py` (another account's request). |
| Changed assertion | `tests/services/dnd5e_state/test_setup_acquisition_preferences.py::test_the_gm_cannot_author_either_preference`: see "Evidence". |

What the player sees:
* the holding;
* their own stored preference;
* whether the preference is offered.

The player never sees who gave Heroic Inspiration or the GameMaster's
reason: the view reads the sheet state, and reads the audit only for the
existence of an award. No migration and no new state field.

## Semantics

* **Offer condition.** The character first got Heroic Inspiration from the
  GameMaster: a delivered award, gained or lost, in a Turn with or without a
  roll. A Turn that fails rolls the award back, so an undelivered award
  offers nothing.
* **Existing choices are preserved.** A Human (Resourceful) or Champion
  (Heroic Warrior) is offered the preference at setup or advancement. The
  sheet does not offer it to them again, and refuses a change.
* **Default.** Unset means Heroic Inspiration is saved on hidden rolls
  (`rerolls.py`, unchanged). The player may leave it unset. The sheet never
  sets it for the player, and nothing blocks play or advancement.
* **No secret-roll signal from the offer.** The offer follows only a `shown`
  award record. While a roll or Turn is in progress, the setter returns the
  same `409 turn_in_flight` every sheet change gets. (For the spend itself,
  see the Owner decision above.)
* **Stays editable while offered**, so a mistaken choice can be unset. This
  is bounded to this one preference. It is not a general editor.
* **Validation admission.** Where the binding types the award, any
  character may hold the preference as state. Every write path still gates
  it:
  * setup's own offer check;
  * advancement's `picks_refusal`;
  * the sheet setter's award requirement.

## Proof commands

```powershell
venv/Scripts/python.exe -m black <changed .py files>
venv/Scripts/python.exe -m ruff check src/afterworlds <changed test files>
venv/Scripts/python.exe -m mypy src/afterworlds/services/rpg_sheet.py src/afterworlds/services/dnd5e_state/validation.py src/afterworlds/api/dto.py src/afterworlds/api/rpg_sheet.py src/afterworlds/api/routes/rpg_sheet.py src/afterworlds/api/app.py
venv/Scripts/python.exe scripts/run_focused_tests.py --check src/afterworlds/services/rpg_sheet.py --check src/afterworlds/services/dnd5e_state/validation.py --check src/afterworlds/api/dto.py --check src/afterworlds/api/rpg_sheet.py --check src/afterworlds/api/routes/rpg_sheet.py --check src/afterworlds/api/app.py tests/ingestion/mechanical/test_heroic_inspiration_sheet_on_published_release.py tests/services/dnd5e_state/test_heroic_inspiration_award_preference.py tests/api/test_rpg_sheet_routes.py tests/api/test_remote_fencing.py tests/api/test_remote_isolation.py tests/services/dnd5e_state/test_setup_acquisition_preferences.py
# frontend (run through Node's entry points; npx/npm were denied here)
cd frontend; node node_modules/typescript/bin/tsc --noEmit -p .
cd frontend; node node_modules/vitest/vitest.mjs run
```

The HTTP tests (recorded C25 under the peer's `c25_selected`, nothing
injected, except the forced untyped case) cover:

1. **Award untyped** (fixture removes the award fact): the holding is
   shown and nothing is offered. A set is refused with `422` and nothing is
   written.
2. **Award typed, Elf Wizard:**
   * Before any award, nothing is offered and a set is refused.
   * After the award: held, offered, unset, and the revision moved by the
     award only. The GameMaster's marker is absent from the view.
   * Another story shows no holding and no offer, and its set is refused.
   * A stale revision returns `409 sheet_revision_stale` and writes
     nothing.
   * Set, then reload (view and store agree). Setting the same value again
     is a no-op; unset and set work.
   * A pending decision makes the set return `409 turn_in_flight`.
   * After spending on a shown roll: "not held", the preference kept, still
     offered.
   * A second award: held again, the preference kept.
3. **Award beside a roll:** offered. The set succeeds and persists.
4. **A Human Barbarian whose Resourceful preference was set at setup:**
   unchanged and not offered after an award; a change is refused.

## Evidence

All runs are focused diagnostics, not acceptance or full-gate evidence. They
ran on the recorded, selected C25 (projection `bca371d8-…`).

* Black, Ruff and mypy (six source modules): clean.
* Final focused run of the command above: **64 passed** (13 min 31 s):
  * 4 HTTP sheet tests;
  * 2 validation tests;
  * the sheet route, remote fencing and remote isolation tests;
  * the setup preference tests.
* Earlier focused runs:
  * `test_heroic_warrior_preference.py` plus `test_inspiration_award.py`
    plus the setup tests: 42 passed and 1 failed, the failure being the
    assertion changed below.
  * The setup tests plus `test_sheet_repair.py`: 44 passed.
* **Changed assertion.** `test_the_gm_cannot_author_either_preference`
  asserted that validation also names a non-Resourceful Barbarian's stored
  preference. On C25 the award is typed, so the preference is admitted as
  state, and that assertion was removed. It still asserts that:
  * the field is named as GameMaster-authored;
  * Accept refuses with `422`;
  * nothing is stored.

  The refusal where the award is untyped is now proved directly by
  `test_heroic_inspiration_award_preference.py`, on lifted C24 and on C25
  with the fact stripped.
* Frontend, on Node v25.4 (the Owner's recorded run was Node 22):
  * `tsc --noEmit` is clean.
  * `vitest run`: **254 passed, 1 failed**. The new test's 4 cases pass.
  * The failure is
    `RpgSheetPanel.test.tsx > … > refuses a digital roll it cannot keep`
    (die-roll storage quota). It is pre-existing: it fails identically
    against the panel at `fb8428f3` (temporary copies, deleted; script
    `.claude-pr/m1-award-scratch/base_panel_check.py`). It is likely Node 25
    environment behaviour and is not addressed here.
* Not run: the full suite, coverage, pip-audit, detect-secrets, CI and Codex
  review.

## Blockers (resolved and remaining)

1. Resolved: the peer's C25 recording briefly left two oracles claiming
   the release, so no test could collect. The tests now run on the recorded
   C25.
2. Remaining: the Graphify `refresh`/`query` steps require approval in this
   non-interactive session and were not run.

## Gaps and residue (not built)

* The hidden spend (top of this note): Owner decision.
* If a GameMaster-awarded character later gains Heroic Warrior, advancement
  still offers the preference at that level. Any stored choice stands, since
  an unset advancement pick writes nothing.
* The holding is shown on the sheet panel only, not on the visible-state
  panel.
* The tests depend on the peer's untracked `test_inspiration_award.py`
  (`c25_selected`, `c25`, `c24_lifted`, `GAINING`). `c25_selected` patches
  `CERTIFIED_RELEASE` and `AWARD_FINGERPRINT` until certification lands.
* `validation.heroic_inspiration_award_allows_preference` reads
  `inspiration._GAINING`, `_facts` and `_FAMILY`, which are private to the
  peer's module. A rename fails loudly (`AttributeError`), not silently.
