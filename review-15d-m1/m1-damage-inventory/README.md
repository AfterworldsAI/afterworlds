# CRD Issue 15d (#231) M1 damage reporting and award delivery: versions, certification, inventory

* **Branch:** `crd-15d/m1-damage-playtest`, on `5d2d3a96` (#256 merged).
* **Release:** the selected, recorded C25, unchanged.
* **Scope of this note:** it accepts nothing and closes, credits, mints or
  transitions no row. It publishes and activates nothing.
* **Peer work it integrates:**
  * `../m1-damage/README.md`: both #256 P2 findings (the actor's identity and
    the roll before a save);
  * `../m1-delivery/award.md`: the award across interrupted moves, and a fall
    sequence's wording after a hidden spend;
  * `../m1-owner-play/README.md`: the scripted hands-on runner.

## Versions and certification

* **`ADAPTER_VERSION`:** `15b-d20-23` → `15b-d20-24`. `-23` is on `main`,
  and runtime behaviour changed:
  * a hit's provenance names its character, its temporary Hit Points before,
    and the roll before a save;
  * the Writer's damage line is the actor's only;
  * a fall sequence words the award neutrally after a hidden spend.

  `capability.py` records this.
* **`MANIFEST_VERSION`:** stays `15b-manifest-18`.
* **Pins:** the three adapter pins move to `-24` (`test_order_bonus_turn.py`,
  `test_roll_source_turn.py`, `test_bounded_checks.py`).
* **Recertification:**
  `venv/Scripts/python.exe review-15d-m1/m1-damage-inventory/recert.py`.
  It is the integrated check, unchanged, against `5d2d3a96`.
  * **Result: passed** (`governing-components.json`).
  * No governing set, and no operation, fall or award fingerprint, moved.
  * Every pin equals its recomputed fingerprint.
* **CI shards:** `scripts/ci_test_shards.py` gains a provisional weight for
  `tests/ingestion/mechanical/test_m1_owner_play.py`: 645 s, its cold local
  run.
  * It builds the module-scoped published store (`g1_store`) itself, like
    the other `*_on_published_release` files.
  * The figure is not CI-observed; replace it once CI logs one.

## Inventory (`refresh.py` + `damage_refresh.py`)

* **Tool:** the integrated-play refresh, loaded by path and unchanged, run
  on this batch's data.
* **Base:** the inventory at `5d2d3a96`: 5803 rows, 1474 linked IDs, 90
  guarded.
* **Header:** only the adapter version moves.
* **Proofs:** every proof is rebound to `-24`.
* **Carried, unchanged:** the previous refresh's AC1 keys (`body_and_mind`,
  `primal_champion`), its new control, and its diagnostics, negatives and
  unlinked IDs.
* **Dropped:** no demonstrated control or earlier link.

| Row | Added |
|---|---|
| `character_origins.dwarf/dwarven_resilience` | **The P2 witnesses that state a rule:** `test_damage_reporting_m1.py::test_a_resisted_breath_names_the_roll_the_save_and_the_resistance[failed-save\|successful-save]`. A Poison Breath is halved by the save before the Resistance (10 → 5 → 2); a failed save takes the Resistance alone (10 → 5). **Also** `test_m1_owner_play.py::test_the_owner_playtest_plays_through_with_default_choices`, the scripted runner of the playtest story. It is a product-path diagnostic, and the note says it is **not** the Owner's playtest or acceptance. |
| `play.d20_tests/gaining_heroic_inspiration` | The five delivered interrupted-move award tests (`test_award_interrupted_move_turn.py`), and `test_heroic_inspiration_award_turn.py::test_a_fall_sequence_after_a_hidden_spend_tells_the_award_neutrally`. The note keeps the contest boundary open. |
| `play.d20_tests/only_one_heroic_inspiration` | The later-pause test, where the duplicate is lost. |

**Unlinked, stated.** These are the other P2 tests in
`test_damage_reporting_m1.py` (identity in both orders, ally-only, hidden, no
actor, a failed save in full, repeated hits, temporary Hit Points, a drop to
0, death, damage at 0) and `test_falls.py::test_a_fall_into_temporary_hit_points_tells_both`.
* They prove the Writer view, not a rule.
* Every `play.damage_and_healing` row they touch is open and unproved, and no
  proof is minted for them.
* `test_writer_damage_views_turn.py` and `test_writer_views_m1.py` remain
  unlinked from the previous refresh, as presentation.
* The #256 P2 checklist items are regression fixes, recorded in the issue
  checklist, not inventory closures.

## Commands run

```
venv\Scripts\python.exe review-15d-m1\m1-damage-inventory\recert.py
  -> recertification passed
venv\Scripts\python.exe review-15d-m1\m1-damage-inventory\refresh.py
  -> 3 rows touched; linked 1483, run 1483, not passed 0; stale control ok;
     guarded_refusal 90, open 5713; wrote inventory.json, 5803 rows
```

`--dry` (structure only) and `--collect` (collection only) write nothing.
Focused diagnostics: the AC1 comparison file and the three version-pinned
files, 320 passed.

## Not claimed / open

* No row is closed, credited or playable, and M1 is not accepted.
* The scripted owner runner is not the Owner's playtest. The Owner's
  hands-on playtest and acceptance are still to come.
* The award beside a contest still fails closed before any die (prompt and
  ADR-015b boundary; `../m1-delivery/award.md`).
* Pending: full CI (full suite, coverage) and Codex review on the PR head.
