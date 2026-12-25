# #231 M1: Reaction choices on delivered Turns

This is review evidence for CRD Issue 15d. It is not acceptance, and it
grants no authority. The status and the remaining limits are in
`docs/architecture/issue-15d-srd-playability.md`, "M1 current status
(Reaction choices on C27)". The contract is ADR-015b 15b-52 (proposed).

## Files

### `tests/pipeline/orchestrator/test_reaction_choice_turns.py`

Burst of Ingenuity on recorded C27.

* **The GameMaster's take and decline.** Each draws one die and spends one
  use, and the audit row is explained. Out-of-character evidence states
  nothing.
* **The Sojourner's Pact of the Chain familiar**, owned by a legal Warlock
  1. It is seeded as stored state; no summoning route is added. Backend
  dice cover:
  * pause, reload and stale revision;
  * take or decline;
  * replay;
  * a blocked resume, with rollback and one retry;
  * hidden checks, never asked;
  * no uses left.
* **A player-rolled d20** (`consume_roll`), then the familiar's question
  (`submit_decision`), delivered on resume.
* **Out-of-character `read_turn_roll_evidence`** after delivery: `PUBLIC`,
  with `added=2`. The outcome is the answered one, never the raw die's.

### `tests/pipeline/orchestrator/test_parry_turns.py`

The GameMaster's Parry on C27.

* A Club hit that lands exactly on the Knight's AC, answered take, decline
  or `inapplicable`.
* A miss, and a hit the bonus cannot change, ask nothing.
* Where no decision can be asked (no action-resolution sequence), the hold
  comes before the die.
* These GameMaster answers are direct records, so their out-of-character
  evidence is `UNVERIFIED`, as for a plain attack.

### `tests/pipeline/orchestrator/test_gamemaster_resume_turn.py`

The GameMaster answering after a Sojourner pause, on the delivering Turn.

## Authority

C27 is projection `25e1654b-2db5-5d8a-b340-f0a060407f29`, schema 39, the
selected `CERTIFIED_RELEASE`. `_c27(holder)` injects nothing. It only
asserts that `reaction_choices.executable` reads the typed response from
the holder's own certified template.

## Focused diagnostics (not acceptance or full-gate evidence)

* `scripts/run_focused_tests.py --check` over the three files: **22
  passed**, with no xfails. Black and Ruff are clean.
* An independent focused run of these files, with
  `test_retaliation_parry_turn.py`, `test_m1_reactive_turn.py` and
  `tests/pipeline/rpg/test_gamemaster_resume.py`: **55 passed**.
