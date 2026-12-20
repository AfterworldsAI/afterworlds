# CRD Issue 15d (#231) M1: Heroic Inspiration award timing across interrupted moves

**Status: focused diagnostics only.** This is not acceptance, full-gate or CI evidence.

Branch `crd-15d/m1-damage-playtest`, base `5d2d3a96` (#256). The working tree is shared with the
damage-rendering worker (coordination: `.claude-pr/m1-damage-scratch/award.md`). No git writes, no
live provider, no published or real user store. No inventory or prompt-version change was made.

## Open award cases after #256, rechecked

| Case | Before | Now |
|---|---|---|
| Checkpointed interrupted move with an award pending, resumed to completion | Service-level evidence only | **Delivered witness.** No code defect was found. |
| Later pause of that move (`due`) | Unwitnessed | **Delivered witness.** That Turn gives nothing, including a failed attempt and its retry. |
| Failed final delivery, then retry | Witnessed only on a reroll pause | **Delivered witness** on the interrupted move. The retry gives it once and a replay is refused. |
| Hidden spend inside the move | Unwitnessed | **Delivered witness.** The award is gained and worded neutrally. |
| Shown spend inside the move (reroll offered before "keep going?") | Unwitnessed | **Delivered witness.** The spend lands on the later pause's Turn and the award (gained, "gives") on the final delivery. |
| Fall's own sequence after a hidden spend in its announce Turn | Resume said "gives" (gained), revealing the hidden spend | **Fixed**, below |
| Contest in the same Turn | Refused before any die | **Still refused.** See the boundary below. |
| Duplicate lost unasked (ADR-015c) | Open | Unchanged |

## The fix: fall sequence wording (hint leak)

A fall that asks the Sojourner starts its own sequence, which holds only the fall. The announce Turn's
other records, such as a hidden save whose reroll spent the held Heroic Inspiration, are delivered
with that Turn. On resume, `inspiration.given` worded the award from the fall sequence's records
only. With no hidden roll among them, it said "The GameMaster gives the character Heroic
Inspiration." That told the player a hidden roll had spent their Heroic Inspiration.

**Change.** `_with_fall` keeps one boolean, `award_hidden`. It is true when the pass had already
worded the award neutrally, a test that also covers hidden proposals. The boolean travels as
follows:

- `SequenceStart.award_hidden` and `_Plan.award_hidden` (backend `plan_json`, kept by `_adjusted`);
- then `Delivery.award_hidden`, which `_resume` reads;
- then `inspiration.given(..., hidden=)`, which ORs it with the records beside the award.

The fall-in-Turn path, with no pause, passes the same flag. The flag adds no table, column,
migration or event kind. Plans stored before this change load the flag as `false`, which matches
their old behaviour.

**Negative control.** With the flag forced to false, the new test fails: the resumed Writer ledger
has no neutral sentence. Restored, it passes.

## Contest boundary (not widened)

This is a reading of the code, not tested. `record_completed` audits only from events, while step
5c applies every proposal's effects. So lifting only the refusal would give the award with no audit
row. Supporting it appears to need:

- removing the refusal in `pipeline/rpg/service.py`;
- writing the award's die-less row after `record_completed`'s rows, as `_resume` does after
  `complete`.

A paused contest appears to reach the existing final delivery; this is also untested.

It is not done here, for two concrete reasons:

1. **Prompt contract.** `docs/prompts/rpg_adjudication.md`, "Awarding Heroic Inspiration", tells the
   GameMaster that "a Turn with a contest refuses the award and fails, so award it in a later Turn".
   Changing that is a prompt version change, which this assignment excludes.
2. **ADR-015b amendment scope.** The proposed status note of 2026-12-19 allows a die-less row only
   in a paused Turn's final delivery. A completed-contest Turn audited by Group 17 would be a second
   place where a final audit is not projected from a `RollEventPayload`. Whether the Owner accepted
   the first exception is not recorded (see "Ledger exception: acceptance not recorded" in
   `docs/architecture/issue-15d-srd-playability.md`). Widening it before then would stack an
   unaccepted exception on an unaccepted exception.

The refusal fails closed before any die, and the prompt already says to award in a later Turn, so
no award is silently lost. The status note now records this boundary.

## Witnesses

`tests/pipeline/orchestrator/test_award_interrupted_move_turn.py` (new). It uses the real
orchestrator, spatial turn, adjudication pass, `ActionResolutionService` and checkpoints, on
recorded, certified C25. It builds on `test_reroll_turn`'s rig with goblins stored in the database
and tokened on the mill-yard map. Only the GameMaster is scripted; it takes every Opportunity
Attack that code finds.

- `test_a_checkpointed_move_gives_the_award_once_on_its_final_delivery`
  - The announce Turn applies the hit (−5 HP) and asks "keep going?". It gives no award: there is
    no row, no Writer text and no MARKER in the pending view.
  - The final delivery gives one award row, gained, last, on the resume Turn's id.
  - The hit is not applied twice, and a replay is refused.
  - The MARKER appears only in backend tables and in no log line.
- `test_a_failed_final_delivery_rolls_back_and_the_retry_awards_once`
  - Starts not held. With the Writer down, there is no award row and the holding stays unset. The
    retry gives one award, gained.
- `test_a_later_pause_gives_nothing_and_the_final_delivery_gives_it_once`
  - Two goblins, with a Dash past both; the hero holds Heroic Inspiration throughout. The second
    hit asks again, as its own `due` Turn.
  - That Turn fails once (Writer down) with nothing written, then delivers: the second hit, no
    award, and no MARKER.
  - The final delivery then gives the award once (lost, a duplicate never stacked, "this one is
    lost"), and HP shows both hits exactly once.
- `test_a_hidden_spend_in_the_move_is_followed_by_a_neutral_award`
  - A Ghast's hidden Claw. The hero's save shows a natural 1, and the standing preference spends the
    held Heroic Inspiration at the checkpoint.
  - The final delivery gives the award (gained, `before: false`), worded neutrally, with no
    "reroll" in the Writer ledger.
- `test_a_shown_spend_in_the_move_is_followed_by_a_gained_award`
  - A Ghast's shown Claw; the hero holds Heroic Inspiration. The save shows a 1, so the reroll is
    offered first; the Sojourner takes it.
  - The hit then asks "keep going?" as a later pause. Its Turn delivers the hit and the spend, with
    no award and no MARKER.
  - The final delivery gives one award (gained, `before: false`), worded "gives". Three d20s are
    drawn: the attack, the save and the one reroll.

`tests/pipeline/orchestrator/test_heroic_inspiration_award_turn.py` (added):

- `test_a_fall_sequence_after_a_hidden_spend_tells_the_award_neutrally`
  - The announce Turn's hidden record spends the held Heroic Inspiration. Its fall asks Relentless
    Rage.
  - The resume gives one award (gained), worded neutrally.
  - There is no "gives" or "lost" text and no MARKER.

## Runs (`venv/Scripts/python.exe scripts/run_focused_tests.py`, `afterworlds` imported from this worktree)

| Target | Result |
|---|---|
| **Final, one run on the settled tree:** `test_award_interrupted_move_turn.py` (5) and `test_heroic_inspiration_award_turn.py` (18), both whole | **23 passed** (2 min 42 s) |
| Negative control (flag forced false) on the new fall test | 1 failed, as expected |
| Earlier: `tests/pipeline/rpg/test_inspiration_award.py` with paused turn (2 params), certification moved, failed resume, hidden spend same Turn | 22 passed |
| `ruff check` (changed files), `mypy src/` (379 files) | clean |

Earlier runs, superseded by the final run:

- One fall run failed in `falls.writer_view` while the damage worker was mid-edit there (a new
  `mover` argument). That failure was not in this change.
- Rig fixes were needed to keep the 7-HP Wizard above 0 HP.

Hashing right after the final run showed the four source files unchanged since the earlier runs.

## Not run

The full `pytest` with coverage, the full award file and the neighbour batch (contests, reroll,
opportunity-attack turns), pip-audit, detect-secrets, CI and Codex review. Graphify was denied in
this session.

## Hashes at the final runs (SHA-256; peers edit the same tree)

| File | SHA-256 |
|---|---|
| `src/afterworlds/pipeline/rpg/inspiration.py` | `cefff135…0936` |
| `src/afterworlds/pipeline/rpg/steps.py` | `06d87c04…7104` |
| `src/afterworlds/pipeline/rpg/sequence.py` | `05a9d2b2…7d86` (it also carries the damage worker's hunks) |
| `src/afterworlds/pipeline/orchestrator/service.py` | `198c2060…f7c` (shared) |
| `src/afterworlds/pipeline/rpg/falls.py` (peer's, read only) | `eacebb56…1534` |
| `tests/pipeline/orchestrator/test_award_interrupted_move_turn.py` | `b0118f72…919e` at the run; `2ce16895…e3c8` after a docstring-only edit |
| `tests/pipeline/orchestrator/test_heroic_inspiration_award_turn.py` | `7bc19344…1f11` |
