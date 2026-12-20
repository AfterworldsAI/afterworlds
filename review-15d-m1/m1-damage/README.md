# #231 M1: damage reporting (both open PR #256 P2s)

Base `5d2d3a96` (#256 merged), branch `crd-15d/m1-damage-playtest`,
uncommitted. Every result here is a **focused diagnostic**
(`scripts/run_focused_tests.py`, coverage off), not CI, full gates, Codex
review or acceptance.

## The defect family

The two findings are one family: the Writer's damage line (`adapter.own_damage`)
was built from presentation provenance that did not carry the facts it states.

1. **Identity** ([r4992351942](https://github.com/AfterworldsAI/afterworlds/pull/256#discussion_r4992351942)).
   A hit was "yours" if it carried `hit_points_before`, which every
   character's hit does. The "after" was the last `current_hp` set on any
   character.
2. **Roll before the save** ([r4992351948](https://github.com/AfterworldsAI/afterworlds/pull/256#discussion_r4992351948)).
   `creature_effects.roll` halves the damage before `take_damage`, so
   `DamageTaken.rolled` is the halved amount. The line said "rolled 5" for a
   10.

### Reproduced on base

`.claude-pr/m1-damage-scratch/test_repro_base.py` (output in
`base-repro-output.txt` there). The real pass, one Acid Breath: the actor
(20 HP) saves and the ally (40 HP) fails; the damage roll is scripted to 10.

| Order | Base summary |
|---|---|
| actor first | `Acid Breath. You took 5 damage (rolled 5). You took 10 damage (rolled 10). Your Hit Points: 20 → 30.` |
| ally first | `Acid Breath. You took 10 damage (rolled 10). You took 5 damage (rolled 5). Your Hit Points: 40 → 15.` |

Expected in both orders, and now delivered:
`Acid Breath. You took 5 damage (rolled 10; halved to 5). Your Hit Points: 20 → 15.`

## The fix

Presentation and provenance only; no damage arithmetic changed. The HP
values in every test are asserted on the sheet effects and the store too.

* **`damage.py`.** `DamageTaken` gains three presentation fields, recorded
  in the hit's provenance:
  * `character_id`: which character took the hit.
  * `temporary_hit_points_before`: present only when it had any.
  * `rolled_before_save`: set only where a save (or Evasion) halved the
    roll.

  `_character_before` (the existing decorator on `take_damage`) records the
  first two. `rolled` keeps its meaning: the amount the responses applied
  to.
* **`creature_effects.py`.** Where the target takes the halved list, the
  hit records `rolled_before_save` as the sum of the pre-save parts.
* **`adapter.py`.**
  * `own_damage(record, actor)` matches hits by `character_id == actor`, and
    reads "after" only from the actor's own effects. Following the
    orchestrator, an unset subject counts as the acting character.
  * Each hit reads `rolled X[; halved to Y][; <response> applied]`.
  * `to_writer_view(record, actor=None)`: with no actor, no damage line at
    all, so nothing is ever "you" by default.
  * `own_hit_points(record, actor)` holds the Hit Points lines.
* **`falls.py`.** `writer_view(record, mover)`; it keeps only the Hit Points
  lines (its own text names the damage and the outcome).
* **Production callers pass the acting sheet id.** That is
  `service.py` (four sites), `sequence.py` (the resumed delivery, using the
  sequence's `character_id`, which is the sheet id) and `falls.fall_record`.

### Sibling paths checked

| Sibling | Before | Disposition |
|---|---|---|
| Fall | Took the last line of `own_damage` (the HP line), so the same identity read | **patched** (actor-filtered; HP lines only) |
| Repeated hits (Brown Bear Bite + Claw, two records) | Each record's own before/after | **already safe**: each hit records the HP the Turn's earlier operations left (`service.resolve_turn` advances the subject). Pinned by a test |
| Temporary HP absorbs all or part | "You took 10 … Your Hit Points: 20 → 20" with no reason | **patched**: adds `Your temporary Hit Points: 12 → 2.` (and to falls) |
| Drop to 0 | "Your Hit Points: 8 → 0" with no Unconscious | **patched**: `You drop to 0 Hit Points and fall Unconscious.` |
| Death (massive damage, attack's own death, 3 failures) | "Your Hit Points: 5 → 0" reads like a drop | **patched**: `You die.` |
| Damage at 0 | "Your Hit Points: 0 → 0" hid the failed death save | **patched**: `Death Saving Throw failures: 1.` (the count after, so a critical's two show) |
| Other halving before `take_damage` | Searched `pipeline/rpg`; only `creature_effects` halves first. Graze's amount is its modifier, as rolled | **already safe** |
| Relentless Rage / Endurance at 0 | "5 → 1" is true; the fall text names them | **already safe**: their effects name the character (`rage.py`:1424, `orc.py`:316) |
| Hidden record | Neutral "The scene continues." before any damage text | **already safe**: pinned direct and on a Turn |
| Records stored before this change (no `character_id`) | A resumed sequence would have no damage line | **safe direction**: no misattribution; pinned |

## Evidence

New and changed tests:

* `tests/pipeline/rpg/test_damage_reporting_m1.py` (new, 15 tests): the real
  pass with scripted dice; expected text from the printed stat blocks.
  * identity in both orders; ally only; hidden; no actor or an older record;
  * failed save in full;
  * Poison Breath on a Dwarf: failed save resisted (10 → 5) and successful
    save halved then resisted (10 → 5 → 2);
  * repeated hits; temporary HP absorbing all and part;
  * drop to 0; massive-damage death; damage at 0.
* `tests/pipeline/orchestrator/test_writer_damage_views_turn.py` (rewritten,
  6 tests): delivered Turns with a second stored character sheet as the ally.
  * Direct and resumed (Halfling Luck pause, then reroll), each in both
    target orders.
  * Ally only, and hidden.
  * Each asserts the single literal line, that none of the ally's 10, 40 or
    30 appears, both sheets' stored HP (15 and 30), and the persisted
    `rolled_before_save` / `rolled` / `taken` (10/5/5) against the script.
  * #256's resumed test compared the line with the field under test; it is
    replaced.
* `tests/pipeline/rpg/test_writer_views_m1.py`: hits carry `character_id`,
  and the same record viewed by another character has no "you".
* `tests/pipeline/rpg/test_falls.py::test_a_fall_into_temporary_hit_points_tells_both` (new).
* `tests/pipeline/rpg/test_opportunity_attacks.py`: the checkpoint's expected
  view is built for the hero.
* `tests/pipeline/rpg/test_fall_certification.py`: two tests pass the same
  mover twice. A hit now names its character, so two different monks no
  longer record identical provenance; the certificate is unchanged.

Negative controls (`.claude-pr/m1-damage-scratch/test_negative_controls.py`,
3 passed): with #256's identity matching restored, or `rolled_before_save`
dropped from the provenance, the new tests fail.

Runs. All were on base plus this change and a peer's uncommitted Heroic
Inspiration edits (`inspiration.py`, `steps.py`, `orchestrator/service.py`,
`sequence.py`):

| Run | Result |
|---|---|
| New direct file `test_damage_reporting_m1.py` | 15 passed (13, then the 2 Resistance cases after a fixture fix) |
| Rewritten Turn file `test_writer_damage_views_turn.py` | 6 passed |
| Negative controls (scratch) | 3 passed |
| Unit neighbours, first half: the direct file, `test_writer_views_m1`, `test_creature_effects`, `test_creature_attacks`, `test_falls`, `test_falls_c24`, `test_fall_certification`, `test_certification`, `test_adapter` | 604 passed. The certification fingerprints did not move. |
| Turn neighbours: the Turn file, `test_aura_turns`, `test_relentless_fall_turn`, `test_falls_c24_turn`, `test_falls_encounter_turn`, `test_opportunity_attack_turn`, `test_m1_priority_defenses` | 130 passed |
| Unit neighbours, second half: `test_encounters`, `test_relentless_persistent_rage`, `test_rage_combat`, `test_retaliation`, `test_weapon_attacks`, `test_opportunity_attacks`, `test_auras` | 449 passed, 2 failed. Both failures were `test_opportunity_attacks.py::test_after_a_hit_the_sojourner_is_asked_to_keep_going[*]`. The interrupted-move checkpoint now tells the hero its hit, and the test built its expected view without the actor. It is updated to pass `HERO` and assert "You took". Rerun: `test_opportunity_attacks.py` 26 passed |
| `tests/ingestion/mechanical/test_m1_playtest_on_published_release.py` | 1 passed in 798.6 s. The snake-Bite line is unchanged |
| ruff and mypy on the six changed source files and the changed tests | Clean |
| Independent combined run (`.claude-pr/m1-damage-scratch/independent.log`) | 113 passed in 338.83 s. Per the integrator it covers all fall certification, Writer and damage reporting, reroll, aura and award tests, with black, ruff and mypy green. The log records only the count, so it is reused as reported. |

## Residuals and boundaries

* **Runtime behaviour changed; no version edit here.** Records gain keys and
  the Writer text changes. Adapter `15b-d20-23` / manifest `15b-manifest-18`
  are untouched in this slice. The integration owns the `-24` bump and the
  entire linked suite.
* **`actor` defaults to `None`.** Many existing tests call `to_writer_view(record)`
  for non-damage records. A production caller that omitted the actor would
  drop the damage line silently. All six production sites pass it.
  * Exercised by tests: `resolve_turn` (direct Turns), `sequence.py`
    (resumed Turns), the interrupted-move checkpoint
    (`test_opportunity_attacks`) and `falls.fall_record`.
  * Covered only by the shared signature: the announce checkpoint in
    `_adjudicate`.
* Graphify orientation could not run: `.local-tools/` does not exist in this
  worktree.
