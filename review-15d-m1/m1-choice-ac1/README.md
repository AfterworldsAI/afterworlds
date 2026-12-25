# AC1 on C27 Reaction choices (#231 M1, CRD Issue 15d)

**Status: focused diagnostics run (below); not acceptance.** It grants no
authority, closes no row and activates nothing.

The binding is C27 (schema 39, projection `25e1654b-2db5-5d8a-b340-f0a060407f29`),
with adapter `15b-d20-29` and manifest `15b-manifest-21`. Codex approved C27
under the Owner's standing delegation. That is not a personal Owner approval.
The base is `08ffd5e7`. The changes are uncommitted.

## What changed (AC1 files only)

* **`tests/pipeline/rpg/test_ac1_contributor_comparison.py`**
  * **`weapon_attack` probe.** It takes an optional `gm_answer`, through dice
    that have `SequenceDice.react`'s signature (`_Reacting`). The output
    records each question asked and the attack's outcome.
  * **`opportunity` probe.** An offer to a creature recorded as spent counts
    as a change (`rules-glossary.md`:1197).
  * **`burst` probe.** It runs with production wiring by default (`_choosing`:
    sequences on, with a scripted forced `decide_reaction`). It adds a
    `familiar_check` route and a `sequences: false` case.
  * **Bypass tests.**
    * Rewritten: `test_bypassing_the_own_hit_reactions_is_reported` and
      `test_bypassing_reactive_is_reported` (the name and the typed allowance
      together).
    * New: `test_untyping_reactive_restores_the_holds` and
      `test_untyping_the_reaction_responses_restores_the_holds`.
  * **Precision no-die list.** It now names only the retained holds:
    `creature_attack_reaction` 8–12 and `reactive` 7. These node IDs change.
* **`tests/pipeline/rpg/ac1_contributors.json`**
  * `creature_attack_reaction`: cases 0–7 rewritten, 34–35 added.
  * `reactive`: cases 0, 1, 2, 6 and 7 rewritten.
  * `burst_of_ingenuity`: cases 0–3, 9 and 11 rewritten, 13–16 added.
  * The guard, finding and owner text is updated for all three rows.
* **`tests/pipeline/rpg/test_profile_initiative_evidence.py`**
  * The oracle file is now `-c27.json`, the projection is pinned, and
    docstrings read C26 → C27.
  * The node ID `test_the_evidence_runs_on_the_selected_c26` is kept because
    the inventory links it.
* **`docs/architecture/issue-15d-ac1-contributor-comparison.md`**: a new
  section, "C27 Reaction choices". Past sections are unchanged.

## Commands (focused diagnostics only; run after C27 is selected)

```
venv/Scripts/python.exe review-15d-m1/m1-choice-ac1/observe_rows.py
venv/Scripts/python.exe scripts/run_focused_tests.py \
  --check tests/pipeline/rpg/test_ac1_contributor_comparison.py \
  --check tests/pipeline/rpg/test_profile_initiative_evidence.py \
  tests/pipeline/rpg/test_ac1_contributor_comparison.py \
  tests/pipeline/rpg/test_profile_initiative_evidence.py
```

## Runs (focused diagnostics only, 25 Dec 2026, about 07:15Z)

The run used C27 as selected in the worktree, with `CERTIFIED_RELEASE` set
to `25e1654b-…`. Peers' uncommitted runtime changes were in the tree.

1. **`observe_rows.py`.** All four rows matched, with 0 problems:
   * `creature_attack_reaction`, 36 cases;
   * `reactive`, 9;
   * `reactive_heads`, 4;
   * `burst_of_ingenuity`, 17.
2. **`run_focused_tests.py`** on both test files: **983 passed, 1 failed.**
   * The failure is `test_the_evidence_runs_on_the_selected_c26`.
   * The cause is the inventory header (`docs/architecture/issue-15d-srd-inventory/inventory.json`), which still names the C26 projection.
   * That file belongs to the inventory peer, so this is pending their rebind, not an AC1 defect.

Black and Ruff are clean on the changed Python files.

**Not run:** mypy on tests (not a gate), the full suite, coverage, the
inventory check, CI and Codex review.
