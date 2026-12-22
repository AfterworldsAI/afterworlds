# CRD Issue 15d (#231) M1: Fighting Style gameplay on C26

Scope: the four SRD 5.2.1 Fighting Style feats in play (`feats.md`:85-107).
The play reader, its certification, and the Great Weapon Fighting face
request. Sheet choices, setup, advancement, AC1, the inventory, pins and the
recording belong to other sessions. No git writes.

## What changed

| File | Change |
|---|---|
| `pipeline/rpg/grants.py` | `fighting_style()` reads schema 38 by `isinstance` (string/reflection readers removed). It returns `(value, authorities)`, certifying the feat, the style feature(s) the held pick cites, and the class whose progression gains the feature (cert.md #2). |
| `pipeline/rpg/attacks.py` | Archery, TWF and GWF merge those authorities into `relied`. The GWF damage request sets `faces_counted`. |
| `pipeline/rpg/defense.py` | Defense merges its authorities into the AC's `authorities`, which reach creature-attack and character-attack `templates` as `target_*`. |
| `pipeline/rpg/dice.py`, `models/rpg.py`, `pipeline/rpg/steps.py` | `faces_counted` on `RollRequest` and the stored `RollInstructionSnapshot` (backend-only, default `False`). `raw_values_required` honours it for multi-die terms. |
| `tests/pipeline/rpg/test_fighting_style_play.py` | Stand-ins retired (see below). |

## Rules as executed

* **Archery:** +`bonus` to attack rolls with a weapon whose range class is
  Ranged. A thrown Melee weapon is not one.
* **Defense:** +`bonus` AC while wearing body armor. A Shield is not armor.
  It applies on and off turn.
* **Great Weapon Fighting:**
  * Applies to a Melee weapon (not thrown) held two-handed, with Two-Handed or
    Versatile (Versatile only when gripped two-handed).
  * Each damage die at or below `faces_at_most` counts as `treated_as`,
    critical dice included.
  * `damage_rolls` keeps the raw faces; `damage_counted` holds the counted
    ones.
  * It is applied automatically (`optional`: never worse for the player).
* **Two-Weapon Fighting:** on the Light property's extra attack, Nick's
  included, it adds a positive ability modifier. A non-positive modifier is
  already added, so the style is not read.
* **Applicability:** a style is read only where its clause can change the roll
  in hand.
  * Untyped binding: refuses `MISSING_AUTHORITY`, by name, before any die.
  * Invented or ungained pick: `INVALID_SELECTION`.
  * Override of the feat or style feature: `INCOMPATIBLE_CERTIFICATION`.
  * Inapplicable cases always play.

## Test authority

* `c26_index()` is the selected, certified `real_index()` (recorded C26),
  asserted to type each `_C26` fact exactly as the contract states it.
  Nothing is injected; the pre-recording fallback was removed on 22 Dec.
* `untyped_index()` is the selected release without them (C25 as recorded).
  Since 22 Dec it and every control that uses it, or that rewrites a fact,
  live in `tests/pipeline/rpg/test_fighting_style_controls.py`. Every
  character in the play file is built on the selected C26, so C21's tracer
  reads its positives as real evidence
  (`../m1-styles-inventory/README.md`).
* No reader is patched: `held_style_feats`, `_style_features` and
  `_style_typed` are the real ones.
* Controls:
  * an untyped binding;
  * an invented style (a Wizard citing the Fighter's feature);
  * an ASI-slot style;
  * a Champion 6 citing Additional Fighting Style;
  * an override of the feature or feat;
  * inapplicable weapons and grips;
  * an unstyled multi-die total being accepted;
  * a single-die total being accepted;
  * reader removal being detected.

## Evidence

`evidence.md` has the focused runs on the final tree, on the selected C26
`e2a302e9`:
* the style file: 53 passed;
* the dice-path neighbours: 13 passed;
* ruff and mypy: clean.

## Gaps (not mine)

* **ASI-slot style feats** still refuse, by name: `_check_feat_source` does
  not read `FightingStyleFeatFact` as the prerequisite. This belongs to the
  sheet-legality owner.
* **In-flight pending rolls: not an exposure (earlier claim retracted, 22
  Dec).** A pending roll stored before `faces_counted` existed resumes.
  * Every resume path (`consume_roll`, `apply_adjustment`, `current`) parses
    the stored JSON and compares models (`steps.SequenceDice._draw`). An
    absent defaulted field parses to its default.
  * The one string comparison, `sequence.py:1503`, only meets a pending row
    this code just wrote. A new row is written with the current dump, and an
    adjustment rewrites the row first (`sequence.py:1334`).
  * `consume_roll` marks the row consumed, and a decision pause never
    coexists with a pending roll. So no old JSON reaches that comparison.
  * No source change was made. The regression is
    `tests/ingestion/mechanical/test_pending_roll_old_snapshot.py`:
    * an old-shape row resumes to delivery;
    * a tampered new field, a tampered modifier, or an old-shape row with a
      tampered field each refuse `ActionSequenceIntegrityError` and change
      nothing.
* **Adapter bump, MANIFEST, inventory and certification pins:** cert and
  inventory sessions.
* **`tests/services/dnd5e_state/test_fighting_style.py`** (styles session)
  still injects `SimpleNamespace` stand-ins, which the now-typed peer module
  does not read.
