# CRD Issue 15d (#231) M1: Reaction resolution certification (still C27)

Branch `crd-15d/m1-reaction-resolution`, base `87864fde` (#262's merge:
`15b-manifest-21` / `15b-d20-29`, certified on recorded C27). Evidence, not
acceptance: records, publishes and activates nothing; closes no inventory row.

## Release

Unchanged: `CERTIFIED_RELEASE` stays recorded C27
(`25e1654b-2db5-5d8a-b340-f0a060407f29`). No new oracle; the data moves no pin.

## What moved (`capability.py`)

* `_ANSWERING_OPERATIONS` += `contest`, `start_encounter`, `join_encounter`:
  the runtime (`service._ANSWERABLE`) now lets Burst of Ingenuity answer a
  contest's check and an Initiative roll at a start or join (Initiative is a
  Dexterity check, `playing-the-game.md`:891; Burst triggers on "an ability
  check", `monsters-A-Z.md`:15976). Each gains `_REACTION_ANSWER`
  (`play.actions/reaction_timing`, `glossary.ready/readied_reaction`), as the
  six C27 answering operations did.

| Operation | `-29` | `-30` |
|---|---|---|
| `contest` (read with S1) | `eff11c52` | `4138635e` |
| `start_encounter` | `0695640d` | `ca2d3783` |
| `join_encounter` | `0695640d` | `ca2d3783` |

* No other operation, fall or award pin moved.
* `EXCLUSIONS` Reactions line reworded: Burst executes on a check, a contest,
  an Initiative roll at a start or join or a creature's save effect, each
  holder in range asked in turn. Held: Burst on the `initiative` operation's
  roll, a first-aid check, a death save or a fall's save; Burst chosen by the
  GameMaster in a Turn whose move triggers a Reaction (`service.
  _gamemaster_answers`). No longer named: a holder's later own turn in the
  Turn (`_answering` no longer holds it; `reactions.renew_in_run` renews it
  there) and Parry in a move's interrupted Turn (`steps.deciding`'s
  `interrupted` term is vacuous for Parry: `reactions.decisions` admits only
  Opportunity Attacks on the mover, a character, never a Parry holder).
* Versions `15b-manifest-22` / `15b-d20-30` (governing sets and runtime moved).
* Capability descriptions of the three operations name the Burst answer.

## Dependencies reviewed, no pin moved

| Change (peer) | Rule read | Disposition |
|---|---|---|
| Several holders on one roll (lead, landed) | `reaction_timing`, `readied_reaction` | already safe: `_governing` yields `_REACTION_ANSWER` for every `_ANSWERING_OPERATIONS` member, and `certify` refuses before any die on an override of either |
| Spent-Reaction holder at a join (landed) | `glossary.reaction/reaction` | already safe: `burst` skips a holder `damage.reaction_gone` reports; join governs the rule (`_ROLL_REACTION_OPERATIONS`) |
| Reaction renewal at a turn start inside one delivery, Parry and Burst (parry28/lead, landed: `reactions.renew_in_run`, `post_roll_spent`; `_answering`'s own-`begin_turn` hold removed) | `glossary.reaction/reaction` ("until the start of your next turn") | already safe: `begin_turn` and every answering operation govern it (`_ROLL_REACTION_OPERATIONS`, `_REACTION_PROCEDURE`); the typed per-turn allowance is read through `defense.template`'s certified template (`reactions.every_turn`) |
| A take spent on the working document before a later operation reads it (parry28, landed `post_roll_spent`) | Reaction, Ready | already safe: the attack routes, `creature_move`, `ready` and `close_door` govern both rules |
| Fall reroll backstop (fall28, landed `falls._rerolled`/`relentless_asked`) | rerolls, Slow Fall | already safe: `FALL_RULES["fall"]` already pins `play.d20_tests/heroic_inspiration` and `rerolls`; Slow Fall and Rage are per-subject; `burst.fall` still holds; fall pins unchanged; Slow Fall timing still ungoverned (cert27.md clearance item) |
| `initiative` operation, `stabilize` (first aid), `begin_turn` (death save) | — | not in `_ANSWERABLE`; Burst held; named in `EXCLUSIONS` |
| Adapter migration `-29`→`-30` | `ADAPTER_VERSION` | no runtime comparison of the stored version (only `sequence._PROVENANCE` and certificate payloads record it), so a stored `-29` value is not refused by version; resume of a paused `-29` contest/start/join was not exercised |

## Recertification

```
venv/Scripts/python.exe -I review-15d-m1/m1-reaction-resolution-cert/governing_components.py
```

Passed: only `expected-governing.json`'s changes; pins differing: none;
`EXCLUSIONS` moved; both versions moved; `service._ANSWERABLE` ⊆
`_ANSWERING_OPERATIONS`. Output `governing-components.json` (sha
`541db5a5…04a3`, identical after the final EXCLUSIONS rewording).

## Tests (FOCUSED DIAGNOSTICS ONLY, coverage off)

* `test_c27_certification.py`: answering set (9 ops), `_ANSWERABLE ⊆
  _ANSWERING_OPERATIONS` pin, timing/readied governance per executable op,
  override refusal incl. `contest` on S1, versions, EXCLUSIONS wording.
* Version literals: `test_bounded_checks`, `test_order_bonus_turn`,
  `test_roll_source_turn`.
* Run: `test_c27_certification`, `test_c27_release`,
  `test_m1_reactcert_certification`, `test_bounded_checks`,
  `test_fall_certification`, `test_order_bonus_turn`, `test_roll_source_turn`:
  **220 passed** (before the final EXCLUSIONS rewording, which only
  `test_c27_certification` pins).
* After the final rewording: `test_c27_certification.py` **55 passed**.
* `test_certification.py -k "contest or c27"`: **20 passed, 490 deselected**
  (12.6 min). The full module (C8–C26 superseded matrices) was not run.

## Required edits elsewhere (not this lane)

* `docs/architecture/issue-15d-srd-inventory/inventory.json`,
  `docs/architecture/issue-15d-srd-playability.md`,
  `docs/architecture/issue-15d-ac1-contributor-comparison.md`: cite
  `15b-manifest-21`/`15b-d20-29` or the old contest/start/join pins
  (inventory/AC1/docs lanes).
* `srd_inventory` exports `EXCLUSIONS` (Reactions line changed): inventory lane.

## Not claimed

Full suite, coverage, `pip-audit`, `detect-secrets`, CI, Codex review,
inventory/AC1 rebinding, Owner acceptance, publication, activation.
