# #231 M1 — Parry ×7, take / decline / inapplicable

CRD Issue 15d, #231 M1. This is review evidence and grants no authority. The contract is ADR-015b 15b-52 (proposed, under Owner review). The status and the remaining limits are in `docs/architecture/issue-15d-srd-playability.md`, "M1 current status (Reaction choices on C27)". The boundary: who can answer after the die, typed C27 authority, and no new policy.

## What changed

### `pipeline/rpg/hit_reactions.py`

`refuse(...)` keeps every hold. For the seven Parry holders it returns an `Answering` plan (`kind="ac_bonus"`, chooser GameMaster) instead of refusing, but only where all of the following are true:

* **A question can follow the die** (`steps.can_decide()`). The service checks each operation inside `steps.deciding(decisions)`. With no sequence wired, or in a Turn whose move triggered Opportunity Attacks, or after a turn's start that followed an earlier attack in the same delivery, the hold stands before any die.
* **The holder's recorded C27 Parry executes** (`reaction_choices.executable(holder, "ac_bonus")`) and is melee.
* **The attack can trigger it.** A ranged attack, a thrown weapon's included, does not trigger Parry (`_triggers`), so it rolls as an ordinary attack and is not held.
* **The holder can react.** For a spent Reaction, the renewal must be established by `reactions.renews`, meaning the typed allowance plus a record of an earlier turn. A record that names no turn keeps the hold (legacy unknown).
* **Ready:** a Ready no longer holds Parry when the holder's per-turn allowance is typed (`reactions.per_turn_holder`), because the take keeps the Ready. Reactive known only by name (no typed allowance) with a Ready keeps the hold. A Knight with a Ready parries, and that ordinary take ends the Ready.

`_can_react` also accepts a typed per-turn holder, so a typed allowance on a template not in `EVERY_TURN` is not treated as an ordinary spent Reaction.

`parried(...)` asks the GameMaster one typed question after the hit, through `SequenceDice.react`:

* the weapon test is on that question: hints are the holder's attack entries, and `held=None`;
* the options are take, decline and `inapplicable`;
* a take or decline must name the weapon held. Listed names are hints only. No weapon established in hand is `inapplicable`, which is recorded as itself, never as a decline.

### `attacks.py` / `creature_attacks.py`

The plan is asked in `roll()` right after hit/critical, before any damage die, mastery, Rage, Blessing, rider or clause. A take runs the ordinary miss branch.

## Source readings

* **Natural 20:** no ask.
* **`total >= AC + amount`:** no ask, and the Reaction stays unspent.
* **Melee only:** a thrown weapon is ranged.
* **Holding a weapon:** a scene fact the GameMaster attests on the post-hit question. `inapplicable` keeps the hit.
* **Graze:** applies on a parried miss.
* **Marilith:**

  | State | Result |
  | --- | --- |
  | unspent | parries |
  | spent this turn | hit lands |
  | spent on an earlier recorded turn, typed allowance | asked; delivery commits `every_turn` |
  | no allowance, or a record naming no turn | held |
  | with a Ready, typed | asked; Ready kept by commit (`m1-renew`) |
  | with a Ready, by name only | held |

## Tests (`tests/pipeline/rpg/test_m1_hit_reactions.py`)

**Normal paths read recorded C27 through the real accessor.** There is no stand-in, no monkeypatch of `executable` or `every_turn`, and no permanent table. `test_recorded_c27_types_each_printed_parry` checks each typed bonus against its source line.

**Negative cases edit the real typed fact** (`_retyped`):

* Parry without the weapon test;
* the Marilith without `CreatureReactionAllowanceFact` (`_name_only`).

**C26-era hold tests on direct adapter calls** run under `no_question` (`steps.deciding(False)`), the state in which a typed Parry still holds before the die.

**New tests:**

* `test_where_no_question_can_follow_the_die_parry_holds_before_it`: both routes, no die drawn;
* `test_a_ready_holder_parries_unless_reactive_is_known_by_name_only`.

Delivered-Turn witnesses are in `m1-choice-turns`. They include `test_parry_turns.py` and the player's Retaliation answered by the GameMaster's Parry (`tests/pipeline/orchestrator/test_retaliation_parry_turn.py`).

## Evidence (focused diagnostics only, not acceptance)

This run is on recorded and selected C27, with `CERTIFIED_RELEASE` at projection `25e1654b-2db5-5d8a-b340-f0a060407f29`.

* `scripts/run_focused_tests.py --check` on the three source files plus `tests/pipeline/rpg/test_m1_hit_reactions.py`: **99 passed**.
* `test_recorded_c27_types_each_printed_parry` passes, so all seven typed Parry facts are read from the real bound index.
* The test file has no `test_reaction_choices` stand-in import and no `executable` or `every_turn` monkeypatch.
* Black, ruff and mypy are clean on `hit_reactions.py`, `attacks.py` and `creature_attacks.py`. Black and ruff are clean on the test file.
* No concrete failures appeared on C27, and no runtime change was needed after selection.

## Limits

* **Held before any die:**
  * no action-resolution sequence;
  * a Turn whose move triggered Opportunity Attacks;
  * an attack after a same-delivery turn start;
  * a record naming no turn;
  * Reactive known only by name while holding a Ready.
* **The die event keeps the outcome as rolled.** The answered result is on the record and the ledger-derived audit row (raised AC), and the out-of-character reader proves it from the ledger. A direct record keeps the base AC and states the take in `reactions[].added`.
* **Not run here:** full gates and certification.
