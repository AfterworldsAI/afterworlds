# #231 M1 AC2: level order for legacy sheets with no `level_history`

Branch `crd-15d/m1-creature-reactions`, from `51525934`. Not committed. This
scope covers the sheet, API and frontend only: no combat files were edited.
Graphify was not run, because its query needed an approval this session
could not get.

## Defects

* **Multiclass, no `level_history`** (`m1-legality/README.md:203`;
  playability doc item 4). `GET …/rpg/sheet` raised an uncaught
  `AdjudicationRefusal` (`proficiency_legality.open_choices` →
  `grants._classes`), so the player got a 500 and had no repair path. The
  failure was reproduced before the fix.
* **Single class, no `level_history`.** I verified that it blocks
  advancement: `_blocking` refuses while `not state.level_history` ("This
  sheet records no Experience Points or levels"). No repair could record the
  order. The view did not crash.

## What was built (`services/rpg_sheet.py`, `api/`, `frontend/`)

* **`order_ask`** applies to any sheet with classes and no history. It lists
  each held class and its level count.
  * **Multiclass:** the player names the order, and nothing is inferred.
    The review returns early with a `missing_state` `level_history` problem
    and offers nothing the order decides: no choices, findings, HP asks or
    proposal.
  * **Single class:** the only possible order is that class repeated for its
    level count, which follows from the stored class level. The normal
    review is unchanged and the ask is added. The frontend fills the order
    in, and the player previews and confirms it.
* **Repair `level_order`** is refused, with nothing written, when:
  * the sheet already records an order, or the sheet is not asked;
  * the counts don't match the held class levels (extra, missing or unheld);
  * recorded `hit_point_gains` differ in length, or are contradicted by the
    order (`sheet_legality.stated_maximum` failures on `hit_point_gains`
    paths);
  * it is sent with `choose`, `remove`, `exchange` or `specialization`
    ("recorded on its own"). This stops picks judged without the order from
    riding along. HP evidence may accompany it and is validated as usual;
  * it is sent with a correction held for the GameMaster;
  * the revision is stale (409).
* **Judging baseline.** A revision that adds an order is judged against the
  stored sheet *under that order*. Recording it reveals existing faults (the
  next view names them, removable) and adds none of its own.
* **Requirements preserved.** Recording an order leaves `hit_point_gains`
  unset. The HP problem stays, and advancement stays blocked until the
  evidence is supplied.
* **Other writes on a multiclass sheet with no order** (advance, the Primal
  Knowledge, Heroic Inspiration and base AC setters) give a typed 422 naming
  the order. Nothing raises.
* **API:** `RpgSheetViewDTO.level_order_ask` and
  `RpgSheetRepairRequest.level_order` (1–20 keys, each 1–200 characters).

## Evidence (focused diagnostics; `venv/Scripts/python.exe`)

**Final Python source:** 209 passed (one run).

* **`test_m1_multiclass_level_order.py`** (12):
  * the view asks and offers nothing else;
  * the four other writes refuse with the revision unchanged;
  * two orders give different grants, and the maximum differs by 2 (10 + 4
    against 6 + 6);
  * confirm and reload: only the order and the grants it sets move, the
    Fighter's saves are added, and the Wizard's are named as removable;
  * wrong orders, picks before the order, and the order with
    `choose`/`remove` are each refused with state unchanged;
  * a re-sent confirmation is stale (409);
  * re-ordering is refused;
  * HP evidence of the wrong length is refused;
  * contradicting evidence is refused. A bypass control shows the guard is
    what refuses it;
  * Fighting Style timing follows the order;
  * **single class end to end:**
    * advancement is blocked, and advance refuses with a 422;
    * malformed (wrong or extra class), combined and stale (409) requests
      write nothing;
    * the preview writes nothing;
    * confirm, then reload: only `level_history` changed;
    * the HP ask follows, and advancement is still blocked;
    * the HP evidence is recorded, and advancement becomes available;
    * a level is gained, giving history `(FTR, FTR)`.
* **`tests/api/test_rpg_sheet_routes.py`** (HTTP): malformed `level_order`
  values are each refused with 422 `validation_failed`. These are `[]`, a
  string, `[""]`, `[1]`, `[None]`, an object, 21 keys and a 201-character
  key. A well-formed order reaches the owner.
* **Sibling suites in the same run:**
  * `test_sheet_repair`, `test_sheet_proficiencies`,
    `test_sheet_derived_legality`, `test_subclass_pick`;
  * `test_heroic_warrior_level_preference`, `test_primal_hidden_preference`,
    `test_base_armor_class_choice`;
  * `test_m1_sheet_legality_repairs`, `test_order_role_sheet`,
    `test_sheet_correction_turn`, `test_sheet_revision`.
* **Earlier runs, before this round's edits:** 263 passed
  (`test_primal_knowledge_exchange`, `test_mastery_legality`,
  `test_trait_grant_evidence`, `test_primal_specialization`,
  `test_fighting_style` and others). Not repeated.
* **Lint and types:** Black, Ruff and mypy are clean on the changed source.
  After the run, only the module docstring changed; Black and Ruff were
  rechecked.
* **Frontend:** `RpgSheetPanel.levelOrder.test.tsx` has 3 tests (the
  multiclass picker, the pre-filled single-class order, and no form when an
  order is recorded). Coordinator audit: scratch OpenAPI output matched the
  hand-edited `schema.ts`; 264 Vitest tests, eslint and format passed. Strict
  `tsc` reported two errors, since fixed: the test's `findByText` read
  `PREVIEW.grants[0]` (`string | undefined`) and now uses a `RECORDED`
  constant; the panel's single-class fill read `orderAsk[0]` unchecked and
  now uses `orderAsk[0]?.class_record_key` with the same `""` fallback. A
  player's pick (`orderDraft`) still wins over the fill, and a stale draft
  cannot complete an order whose counts do not match. `tsc` after the fix was
  **not rerun here** (it needed approval).
* **Not run:** the full suite, coverage, pip-audit, detect-secrets and CI.
* **ADR:** `docs/decisions` has no match for `level_history` or "level
  order", so no ADR change was made. ADR-0003 and ADR-015b were not read for
  this.

## For the coordinator

1. **`schema.ts`:** the coordinator's scratch OpenAPI output matched it.
2. **Rerun strict `tsc`** (and Prettier on the two edited files) after the
   type fixes.
3. **Inventory:** link `test_m1_multiclass_level_order.py` to the AC2 row
   for this crash, and restate playability item 4 and
   `m1-legality/README.md:203` as fixed. No adapter or certificate input
   changed.
4. **Files:**
   * `src/afterworlds/services/rpg_sheet.py`, `api/rpg_sheet.py`,
     `api/dto.py`;
   * `tests/services/dnd5e_state/test_m1_multiclass_level_order.py` (new),
     `tests/api/test_rpg_sheet_routes.py`;
   * `frontend/src/RpgSheetPanel.tsx`,
     `RpgSheetPanel.levelOrder.test.tsx` (new), `api/client.ts`,
     `api/schema.ts`.

## Readings for the Owner

* **A recorded order is final,** like HP evidence. A wrong confirmed
  multiclass order has no player-facing undo.
* **Faults the order reveals are named for the player,** not removed
  automatically. Fixed grants the order determines are added.
* **The single-class order is offered pre-filled but still needs the
  player's confirmation.** It is not written silently.

## Residual

**A multiclass sheet with no order, in play.** Operations that read the
order should refuse by name (`grants._classes` raises `missing_state`). This
is read from the code, not tested through a Turn.
