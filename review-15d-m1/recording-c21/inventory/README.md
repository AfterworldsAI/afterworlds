# C21 inventory migration (#231): run and verified

**Status (2026-12-13).** The migration ran once against the C20 baseline, and its result is committed in `0a6b14b5` together with the C21 pins in `tests/pipeline/rpg/test_srd_inventory.py`. See "Result" below. The inventory binds C21, `15b-manifest-13` and `15b-d20-17`. The C20 and C16 scripts (`../../recording-c20/inventory/`, `../../recording-c16/inventory/`) are read, never changed.

## Result

The run log is `.claude-pr/c21-scratch/codex-migrate.log`.

- `linked tests 445 not passed {}`: every linked node ID collected and passed.
- `changed dispositions`: exactly the six `NEW` rows, `open` → `guarded_refusal`, giving `guarded 25 -> 31`.
- `stale control ok False errors 97`: the control failed, as expected.
- The run wrote 5,803 rows.

Seven `PARTIAL` rows stay open with linked proof and an `Open:` note, and the two `HELD` rows stay open with no proof. No row is closed. The run activates nothing and closes no milestone.

Two kinds of evidence are kept apart:
- **Linked tests:** the 445 node IDs this run executed and bound to rows.
- **Separate focused runs:** run outside the migration and not inventory proof.
  - `test_creature_rest_on_published_release.py`: 5 passed at `4ab2daf1`. Four of these are linked. `test_a_refused_hidden_creature_rest_names_nothing_at_the_api` is not.
  - `test_undead_fortitude_on_published_release.py`: 12 passed at `042ab4b2`. Eleven are linked: the Zombie cases and both Troll cases, including the Troll waking Prone and dying from suppression. `test_damage_to_the_vampire_at_2_hit_points_refuses_before_any_die` is not linked, because the Vampire row is held.

The sections below are the plan as prepared before the run, kept as written.

It is the C20 approach, moved on by one release. One run:
- regenerates the membership;
- carries the guarded rows;
- credits `NEW` and links `PARTIAL`;
- runs the union of every exact linked node ID once (`inv.run_evidence`, real and uncached);
- checks the result and the stale control;
- writes the exact text it checked.

See `migrate.py`'s docstring for the steps and refusals.

## What C21 moves

| | Rows | Disposition |
|---|---|---|
| **Carried** | The 25 rows guarded in the accepted C20 baseline | Stay `guarded_refusal`. The C20 label becomes the C21 label, and "On C20 …" becomes "Since C20 …". Each proof keeps its own override set and takes the header's other binding fields. No carried digest moved, so `DIGEST_REVIEWED` is empty. |
| **Added to carried** (`ADDED`) | Relentless Rage; short and long rest benefits; long rest interruptions | One "Since C21" sentence each, with its IDs: the aura refusals (the discovery file and the fall turn), a creature's own rest, and damage or Initiative stopping only that creature's rest. |
| **Credited** (`NEW`) | Danger Sense, Zombie and Ogre Zombie traits, Oni traits, Dark One's Own Luck, Defensive Tactics | `open` → `guarded_refusal`, each with a transition. |
| **Partial** (`PARTIAL`) | Troll, Troll Limb, Shield Guardian, limited usage, Aura of Protection, Aura of Devotion, Defy Death | Stay `open`. Each links proof for the clauses that execute, and its note ends with `Open:` and the clause still uncovered. |
| **Held** (`HELD`) | Heroic Rally, Vampire traits | Stay `open` with no proof. |

On a priority row, a new or partial note keeps `priority finding: <finding>.` first, as the carried rows do; `test_srd_inventory.py` requires it.

**Credited, and what proves it.**
- **Danger Sense:** the published route, the unit tests, a witnessed override refusal, and the five shape negatives.
- **Both Zombies (Undead Fortitude):** the published route and unit tests, the Radiant and Critical Hit exclusions, the aura refusals and may-save cases, and the shape negative.
- **Oni (Regeneration, its only trait):** the damage seam and the turn-start reader.
- **Dark One's Own Luck:** refused from Warlock 6 on saves and checks, rolling at Warlock 3 and 5. It is witnessed at the save and check preparers; no delivered turn is linked. An untyped gain level keeps the hold (negative).
- **Defensive Tactics:** a level-3 Hunter's Armor Class is read; from Ranger 7 it refuses. It is witnessed at the character Armor Class reader that an attack's target resolves through; no delivered attack is linked.

None is `playable`, and nothing closes in 15d.

**What stays open, and why.**

| Row | Witnessed | Open |
|---|---|---|
| Troll | Regeneration, its fire and acid suppression, death at its turn | Loathsome Limbs |
| Troll Limb | the same Regeneration profile | Troll Spawn |
| Shield Guardian | Regeneration | Bound, Spell Storing |
| Limited usage | Recharge X–6, X/Day, and rest recovery through delivered turns | the Cloaker's "Recharge after a Short or Long Rest" |
| Aura of Protection | refusal before any die wherever a 6+ aura could change a save | the holder's own other saves |
| Aura of Devotion | a level-3 Devotion Paladin saves; the level-7 hold | no witness isolates the aura |
| Defy Death | a level-3 death save; the Fighter 18 hold | that hold is reached through Indomitable first |
| Heroic Rally (held) | — | the tests prove the Survivor hold, not the healing |
| Vampire traits (held) | — | Misty Escape alone does not guard the row |

## Injected evidence is checked per test, not per file

`c21_dispositions.unusable_evidence` replaces the old file-level fixture markers. It parses each linked test and follows:
- module helpers and class methods;
- fixture arguments, `usefixtures` strings and the conftest chain;
- names imported from `tests.*` modules;
- tainted autouse fixtures.

A test is injected if anything it reaches matches `INJECTION`, or if it is listed in `SIMULATED_NODES`. `INJECTION` matches:
- `setattr(…, "facts_of")`;
- `replace(…, records=`;
- `EffectiveFact(`;
- a `delitem`/`setitem` on a module's registry constant;
- `c2N_variant`, `c2N_fixture` and `simulated_*` names.

`migrate` then enforces three rules:
- every injected linked test is a declared negative control (`NEGATIVES`, each with its reason);
- every declared negative is both linked and injected, so the list cannot go stale;
- no credited or partial row is proved by negatives alone.

There are 19 negatives:
- 10 accepted C20 override, variant or absent-authority controls;
- the 5 Danger Sense shape negatives;
- the Regeneration and Undead Fortitude shape negatives;
- the regeneration preflight check;
- the untyped gain-level hold.

`SIMULATED_NODES` lists one fall test whose runtime step is faked; it is not linked.

Tests that read the superseded C20 release are not linked as C21 evidence.

## The final run

**Prerequisite: the C21 selection and the linked peer files are committed.**
- On 2026-12-13 the selection was still uncommitted in the working tree: the C21 oracle file was untracked, and `oracle.py`, `damage.py` and the recert files were modified.
- So were linked test files: `test_creature_rest_turn.py`, `test_relentless_persistent_rage.py`, `test_rage_combat.py` and `test_base_armor_class_turn.py`.
- After those commits, rerun `--collect` on the committed head, then the real run.

```
git merge-base HEAD origin/main          # the PR base; 6ed68bdf on 2026-12-13
venv/Scripts/python.exe review-15d-m1/recording-c21/inventory/migrate.py --collect BASE
venv/Scripts/python.exe review-15d-m1/recording-c21/inventory/migrate.py BASE
```

- **`--collect 6ed68bdf`, 2026-12-13** (this tooling committed; the selection and the peer files above uncommitted): every `migrate` refusal passed, and `all 445 linked IDs collect; wrote nothing`. No test was run.
- **Dry plan:** guarded 25 → 31, 7 partial, 2 held.
- **Structural verify only** (`verify` on the real plan, every linked ID assumed PASSED, nothing written; not evidence):
  - `inv.check` accepts the migrated file;
  - the six transitions are the only disposition change;
  - the stale control fails, with 71 errors.
- **The real run should print:**
  - `not passed {}`;
  - `changed dispositions` naming the six `NEW` rows, `open` → `guarded_refusal`;
  - `guarded 25 -> 31`;
  - `stale control ok False`;
  - `wrote … rows`.

**One write per baseline.** After a successful write, a second run refuses: the carried rows now differ from the baseline, and `NEW` is no longer `open`. To change the credit later, restore `inventory.json` from `BASE`, edit the dispositions, and rerun the whole command, including the full evidence run.

**Same commit as `inventory.json`.** `tests/pipeline/rpg/test_srd_inventory.py` pins the header and the exact guarded set:
- The working tree already holds the C21 pins: the oracle digest `53e9da06…`, projection `cb7617d4-…`, `5d-representation-schema-33`, and the guarded set plus the six `NEW` rows.
- It is not committed. Before migration, its header pin passes, and its guarded-set pin fails until `inventory.json` moves.
- Commit both together.

CI then runs `scripts/srd_inventory.py check --baseline <PR base>` on its own.

## Tests

```
python scripts/run_focused_tests.py --check review-15d-m1/recording-c21/inventory/c21_dispositions.py --check review-15d-m1/recording-c21/inventory/migrate.py review-15d-m1/recording-c21/inventory/tests/test_c21_inventory.py
```

Inputs are synthetic, and the tracing test builds its own module tree. The tests cover:
- the plan, including `ADDED`;
- every `migrate` refusal: overlap, injection policy, negatives alone, a row not open, and a partial row closed;
- the carry with nothing credited;
- the priority-finding prefix;
- the `verify` refusals, including held and partial rows;
- the stale control;
- the collect preflight;
- writing exactly the checked text.

The data test checks that `NEW`, `PARTIAL` and `HELD` are disjoint, and that every partial note names what stays open.

## Limitations

- The AST trace sees only what the source says. A simulation built by `getattr`, string imports, or a plugin outside the conftest chain would pass unseen. `SIMULATED_NODES` is the reviewed backstop.
- `INJECTION` is a pattern list. A new kind of injection needs a new pattern.
- The evidence run takes about 45 minutes, and nothing is cached across invocations. The stale control reuses the same evidence.
- Only `inventory.json` is guarded against concurrent edits.
- mypy `--strict` reports only the environment's known missing-stub error for `afterworlds`, the same as at C20.
