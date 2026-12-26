# CRD Issue 15d (#231) M1: Reaction coverage certification (still C27)

Branch `crd-15d/m1-reaction-coverage`, base `fa3aab04` (#263's merge:
`15b-manifest-22` / `15b-d20-30`, certified on recorded C27). This is evidence,
not acceptance. It records, publishes and activates nothing, and closes no
inventory row.

## Release

Unchanged: `CERTIFIED_RELEASE` stays recorded C27
(`25e1654b-2db5-5d8a-b340-f0a060407f29`). There is no new oracle and no data
pin moves.

## Source check (SRD 5.2.1 markdown)

* Burst of Ingenuity: "Trigger: The sphinx or another creature within 30 feet
  makes an ability check or a saving throw. Response: The sphinx adds 2 to the
  roll." (`monsters-A-Z.md`:15976)
* Initiative "is a Dexterity check" (`playing-the-game.md`:891). This covers
  the `initiative` operation.
* First aid is a "DC 10 Wisdom (Medicine) check" (`playing-the-game.md`:1243
  stabilizing, :1203 and `rules-glossary.md`:1006 knocking out). This covers
  `stabilize`.
* The death save says: "Unlike other saving throws, this one isn't tied to an
  ability score" (`playing-the-game.md`:1231), so it is a saving throw. "When
  you roll a 1 on the d20 … If you roll a 20 on the d20" (:1237) reads the
  face, so the +2 counts toward the 10 (:1233) but never makes or unmakes a
  natural 1 or 20. The peer lane's `lifecycle.roll` does exactly that
  (`reaction_bonus` goes into the total; `naturals` reads `face`).

No new rule semantics: the four routes join the C27 Reaction-answer rules the
nine existing answering operations already rest on.

## What moved (`capability.py`)

* `_ANSWERING_OPERATIONS` gains `initiative`, `stabilize`, `begin_turn` and
  `death_saving_throw`, which is exactly what
  `service._ANSWERABLE_ONCE_CERTIFIED` requires. Each one gains
  `_REACTION_ANSWER` (`play.actions/reaction_timing`,
  `glossary.ready/readied_reaction`).

| Operation | `-30` | `-31` |
|---|---|---|
| `initiative` | `35a4a433` | `314a4977` |
| `stabilize` | `2ceba044` | `9a8fbffe` |
| `begin_turn` | `4e35f368` | `59a123cc` |
| `death_saving_throw` | `c951dd61` | `3cd44d1b` |

The full hashes are in `capability.py`'s manifest, on lines that already
carry the allowlist pragma. No other
operation, fall or award pin moved.

* `EXCLUSIONS`, Reactions line: Burst now executes "on a check (first aid's
  and the initiative operation's among them), a contest, an Initiative roll at
  a start or join, a turn start's death save or a creature's save effect".
  The line still names as held "Burst of Ingenuity on a fall's save" and
  "Burst of Ingenuity chosen by the GameMaster in a Turn whose move triggers a
  Reaction".
* Versions moved to `15b-manifest-23` / `15b-d20-31`.
* The capability descriptions of `initiative`, `stabilize` and
  `death_saving_throw` now name the Burst answer.

## Dependencies reviewed

| Dependency | Disposition |
|---|---|
| `service._answerable` (peer, in tree) reads `capability._ANSWERING_OPERATIONS` | already safe. Admission is `needs <= _ANSWERING_OPERATIONS`. The recert checks it, and the test drops each certificate in turn and sees the hold return. |
| Death save certificate on `begin_turn`, and an override refusing before the die | already safe. `lifecycle.prepare` (`lifecycle.py`:233) calls `certify(Operation.DEATH_SAVING_THROW, index)` before `lifecycle.roll` draws the d20. With `_REACTION_ANSWER` now governing that certificate, an override of either rule raises `INCOMPATIBLE_CERTIFICATION` there. `test_c27_certification` checks this per operation, through `certify`. An end-to-end delivered override case was not run. |
| `death_saving_throw` named alone | already safe. It is "made by begin_turn, never named alone". It is not a key of `_ANSWERABLE_ONCE_CERTIFIED`, and the test pins `_answerable("death_saving_throw")` false. It is governed because `begin_turn`'s record carries its certificate. |
| `lifecycle.roll` total and naturals (peer) | Checked against :1233/:1237 (above), and witnessed by `test_burst_turn_rolls` (natural 1 stays 2 failures; natural 20 regains 1 HP; 8+2 succeeds). |
| Reaction spent in the encounter / renewal at a turn start | already safe. `begin_turn`, `initiative` and `stabilize` were already in `_ROLL_REACTION_OPERATIONS`, which governs `glossary.reaction/reaction`. |
| Fall save (`burst.fall`) | out of scope. It is still held and still named in `EXCLUSIONS`. Fall pins are unchanged. |
| Adapter migration `-30`→`-31` | Not exercised. As with `-29`→`-30`, no runtime comparison refuses a stored `-30` value by version. |

## Recertification

```
venv/Scripts/python.exe -I review-15d-m1/m1-reaction-coverage-cert/governing_components.py [DIR]
```

The full per-operation dump goes to `DIR`, or to the system temp directory by
default. It is not kept here: the delta is `expected-governing.json`.

This reuses `m1-reaction-resolution-cert/governing_components.py` (and through
it the C26 head-vs-base recompute), with `BASE=fa3aab04` and this directory's
`expected-governing.json`. It adds one check: every certificate in
`service._ANSWERABLE_ONCE_CERTIFIED` is in `_ANSWERING_OPERATIONS`.

The run passed, with these results:

* fingerprints moved: exactly the four above;
* pins differing: none;
* `EXCLUSIONS` moved;
* both versions moved.

The dump's sha is `25a716f0…41e7`, the same on both runs. The wall time was
93 s.

## Not claimed

Not claimed:

* the full suite, coverage, `pip-audit` or `detect-secrets`;
* CI or Codex review;
* inventory or AC1 rebinding;
* Owner acceptance, publication or activation;
* ADR-015b amendment.
