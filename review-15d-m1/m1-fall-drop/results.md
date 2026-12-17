# Focused diagnostics: m1-fall-drop (not acceptance; coverage off)

All runs used Python 3.12 against this worktree:
`python -m pytest -o pythonpath="src . venv/Lib/site-packages" --no-cov -p no:cacheprovider ...`

Counts are as summarised by the rtk hook. Coverage was disabled, so the 80%
new-code threshold was **not measured**.

| Chunk | Result |
|---|---|
| test_fiend_c24, before_dice, creature_effects, falls, falls_c24, retaliation, prose_holds | 250 passed |
| test_fiend_c24 (after the last edits and the restored node name) | 57 passed |
| creature_attacks, damage_lifecycle_branches, weapon_attacks, certification | 585 passed |
| orchestrator: falls_c24_turn, relentless_fall_turn, m1_contributor_turns, relentless_endurance_c24_turn, spatial_turn, route_choice_turn, encounter_movement, coarse_crossing_sweep, fiend_turn, ordinary_story_turn; rpg: movement, reactions, readied_actions, ac1_contributor_comparison | 597 passed |
| adjudication_service, srd_inventory, bounded_checks, sunlight_at_entry | 255 passed, 1 failed (see below) |
| ingestion/mechanical/test_creature_rest_on_published_release.py (run on its own) | 5 passed |

**srd_inventory development check.** The check runs every proof node ID that
`inventory.json` cites.

* One of those IDs was ABSENT because a cited fiend test had been renamed.
  Its original name is now restored (it still refuses before any die).
* Node IDs in `test_creature_rest_on_published_release.py` were FAILED in
  the check's subprocess, which sets its own PYTHONPATH and runs files in
  batches. The same file passes when run directly.
* Rerun on its own after the rename was restored (59 min): ABSENT is gone.
  The only FAILED node IDs are the four in
  `tests/ingestion/mechanical/test_creature_rest_on_published_release.py`.
  That file passes when run directly against the same sources.
* The cause is not yet established. The cited fiend and fall node IDs
  passed in the same subprocess, so it did use this worktree's sources.
* **The cause is the environment.** Rerun with the subprocess's PYTHONPATH
  (`src` and root only; `.claude-pr/c25-scratch/combat/rest_evidence.py`),
  the file fails at collection:
  `scripts\scripted_provider.py:28: import httpx2 as httpx` →
  `ModuleNotFoundError: No module named 'httpx2'`.
  `httpx2` is installed only in the venv's site-packages, which that
  PYTHONPATH omits. No `afterworlds` assertion fails.
* A baseline run on `fdf3e992` was not possible without git writes.

Static checks: Black (`--check`) is clean. `mypy src/` (strict) reports no
issues. Ruff is clean on the changed source and tests.

The holder-binding tests in `test_fiend_c24.py` (`README.md`, "Before any
die") are not evidenced by this table: it does not establish whether they
existed when these chunks ran.

Not run here: the full suite, pip-audit, detect-secrets, frontend checks, and
CI. The later frontend and API runs are in `../m1-protections/README.md`.
