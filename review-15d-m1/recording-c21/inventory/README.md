# C21 inventory migration (#231): prepared, not run

**Status (2026-12-13).** Tooling only. C21 is not approved, recorded or selected. `inventory.json` is unchanged, and no migration or evidence run has happened. The C20 scripts (`../../recording-c20/inventory/`, `../../recording-c16/inventory/`) are read, never changed.

It is the C20 approach, moved on by one release. One run regenerates the membership, carries the guarded rows, credits `NEW`, then runs the union of every exact linked node ID once (`inv.run_evidence`, real and uncached). It then checks the result and the stale control, and writes the exact text it checked. See `migrate.py`'s docstring for the steps and refusals.

## What C21 moves

| | Rows | Disposition |
|---|---|---|
| **Carried** | The 25 rows guarded in the accepted C20 baseline | Stay `guarded_refusal`. The C20 label in each note becomes the C21 label, and "On C20 …" becomes "Since C20 …". Each proof keeps its own override set and takes the header's other binding fields. A carried row whose digest C21 moves is refused until it is reviewed (`DIGEST_REVIEWED`). |
| **Credited** (`NEW`) | `classes.barbarian.danger_sense/danger_sense` | `open` → `guarded_refusal`, on five published-route IDs in `test_creature_uses_on_published_release.py`. Its Dexterity-save cases at Barbarian 2 need a selected C21, because C20 holds them. |
| **Held** (`HELD`) | 11 rows reviewed for C21 | Stay `open` with no proof. Each one records the gap that keeps it open (`c21_dispositions.HELD`). |

Danger Sense stays guarded, not `playable`. Its whole clause runs wherever play reaches a Dexterity save, but spell, trap and hazard saves have no route. Nothing closes in 15d.

**Simulated evidence is never linked.**
- **Files.** The run refuses any linked file that holds a fixture marker. Two peer files hold one:
  - `test_danger_sense.py`, through `c21_variant`;
  - `test_regeneration.py`, whose autouse fixture patches `damage.facts_of` with "the agreed C21 fact" even after C21 types the facts.
- **Nodes.** It also refuses any linked node listed in `SIMULATED_NODES`, such as `test_undead_fortitude.py::test_a_shape_not_executed_here_refuses`, which patches an untyped shape.

## Which rows could be fully executable under #231

These rows have a single clause that the runtime covers completely. Each would still be credited as `guarded_refusal`, not `playable`.

| Row | State | What would credit it |
|---|---|---|
| `classes.barbarian.danger_sense/danger_sense` | Credited (`NEW`) | Needs C21 selected. |
| `monsters.zombies.zombie/traits` and `ogre_zombie/traits` (Undead Fortitude only) | Held | The peer's runtime (`damage.py`) and tests are uncommitted. Once they are committed, move both rows to `NEW` with the IDs below. |
| `monsters.oni.oni/traits` (Regeneration only) | Held | Its only witness is patched. It needs a real Oni test on the selected C21. |

Candidate Zombie IDs, as collected on 2026-12-13 from uncommitted files. Recollect them before use.
- `tests/ingestion/mechanical/test_undead_fortitude_on_published_release.py::`
  - `test_a_reduced_zombie_saves_to_1_hit_point_or_dies[{15-True,2-False}-monsters.zombies.{zombie,ogre_zombie}]`
  - `test_a_critical_hit_gives_no_save`
  - `test_each_zombie_saves_for_itself_and_the_survivor_reloads_at_1`
  - `test_a_hidden_throw_keeps_the_zombies_save_off_player_surfaces`
  - `test_a_player_rolled_throw_rolls_the_zombies_save_on_the_backend_once`
  - `test_a_melee_hit_declined_as_knockout_rolls_the_save_once`
- `tests/pipeline/rpg/test_undead_fortitude.py::`
  - `test_both_zombie_profiles_type_the_same_executable_save[…]`
  - `test_the_save_is_against_5_plus_the_damage_taken[…]`
  - `test_a_critical_hit_excludes_the_save`
  - `test_radiant_damage_excludes_the_save[…]`
  - `test_a_radiant_part_of_0_does_not_exclude_it`
  - `test_it_triggers_only_on_a_reduction_to_0[…]`
  - `test_a_knockout_is_not_a_reduction_to_0`
  - the character-treated, at-0 and own-death cases
  - **not** `test_a_shape_not_executed_here_refuses`

**Still open, with the gap.**
- **Troll.** Loathsome Limbs has no execution and no witnessed refusal.
- **Troll Limb.** Troll Spawn has no witnessed refusal, and Regeneration has only patched witnesses.
- **Shield Guardian.** Bound and Spell Storing have no witnessed refusal.
- **Limited usage.** The creature-rest witnesses are uncommitted, and "Recharge after a Short or Long Rest" needs its own witness or refusal.
- **M1 save contributors.** Aura of Protection and Aura of Devotion are uncommitted. `test_save_contributor_discovery.py` uses the real index, and the AC1 comparison belongs to the AC1 peer.
- **Heroic Rally.** The tests prove the Survivor death-save hold, not Heroic Rally.
- **Vampire traits.** One refusal does not guard the whole row.

The Troll's Regeneration witnesses on the published route (`test_a_troll_at_0_…`, `test_a_troll_dropped_by_fire_…`) are real, but they need C21.

## The final run

**Prerequisites, in order:**
1. C21 is recorded, selected and recertified (`../README.md`, steps 1–4).
2. The pins have moved to C21.
3. The peers' runtime and tests are committed.
4. Any row being credited has moved from `HELD` to `NEW`, with its exact IDs and a note that claims only what those IDs prove.

**Then:**

```
git merge-base HEAD origin/main          # the PR base; 6ed68bdf on 2026-12-13
venv/Scripts/python.exe review-15d-m1/recording-c21/inventory/migrate.py --collect BASE
venv/Scripts/python.exe review-15d-m1/recording-c21/inventory/migrate.py BASE
```

- `--collect` runs steps 1–2 and `pytest --collect-only` over the linked files. It runs no test and writes nothing. If an ID is absent, the cause is a pin rename: fill in `RENAMED` (for example `test_setup_records_a_real_barbarian_on_the_selected_c20[11]`) and rerun it.
- The real run should print:
  - `not passed {}`;
  - `changed dispositions {danger_sense: (open, guarded_refusal)}`;
  - `guarded 25 -> 26`;
  - `stale control ok False`;
  - `wrote … rows`.

**Same commit as `inventory.json`.** `tests/pipeline/rpg/test_srd_inventory.py` pins the header and the exact guarded set, so it must move with it: the C21 oracle digest, the projection, `5d-representation-schema-33`, and the guarded set plus Danger Sense. `../README.md`'s step 3 does not list this file. CI then runs `scripts/srd_inventory.py check --baseline <PR base>` on its own.

## Tests

```
python scripts/run_focused_tests.py --check review-15d-m1/recording-c21/inventory/c21_dispositions.py --check review-15d-m1/recording-c21/inventory/migrate.py review-15d-m1/recording-c21/inventory/tests/test_c21_inventory.py
```

Inputs are synthetic and need no peer file. The only real read is the committed C20 script, for the exact C20 label. The tests cover:
- the plan;
- every `migrate` refusal;
- the carry with nothing credited;
- the `verify` refusals, including a held row with proof and a skipped test;
- the stale control;
- the collect preflight;
- writing exactly the checked text.

The modules have C21-only names, so they share one pytest process with C20's.

## Limitations

- The evidence run takes about 45 minutes, and nothing is cached across invocations.
- The stale control reuses the same evidence.
- Only `inventory.json` is guarded against concurrent edits.
- Fixture detection works per file, plus listed nodes. A simulation that uses neither a marker nor a listed name would pass unseen. Review each new linked file.

Not pushed.
