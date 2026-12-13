# C21 inventory migration (#231): prepared, not run

**Status (2026-12-13).** Tooling only. C21 is not approved, recorded or selected. `inventory.json` is unchanged, and no migration or evidence run has happened. The C20 scripts (`../../recording-c20/inventory/`, `../../recording-c16/inventory/`) are read, never changed.

It is the C20 approach, moved on by one release. One run regenerates the membership, carries the guarded rows, credits `NEW`, then runs the union of every exact linked node ID once (`inv.run_evidence`, real and uncached). It then checks the result and the stale control, and writes the exact text it checked. See `migrate.py`'s docstring for the steps and refusals.

## What C21 moves

| | Rows | Disposition |
|---|---|---|
| **Carried** | The 25 rows guarded in the accepted C20 baseline | Stay `guarded_refusal`. The C20 label in each note becomes the C21 label, and "On C20 …" becomes "Since C20 …". Each proof keeps its own override set and takes the header's other binding fields. A carried row whose digest C21 moves is refused until it is reviewed (`DIGEST_REVIEWED`). |
| **Credited** (`NEW`) | `classes.barbarian.danger_sense/danger_sense` | `open` → `guarded_refusal`, on five published-route IDs in `test_creature_uses_on_published_release.py`. Its Dexterity-save cases at Barbarian 2 need a selected C21, because C20 holds them. |
| **Held** (`HELD`) | 13 rows reviewed for C21 against the runtime and tests in cb544e8e | Stay `open` with no proof. Each one records the gap that keeps it open (`c21_dispositions.HELD`). |

Danger Sense stays guarded, not `playable`. Its whole clause runs wherever play reaches a Dexterity save, but spell, trap and hazard saves have no route. Nothing closes in 15d.

**Danger Sense has no witnessed refusal (open case).** C20's Feral Instinct linked its override refusal. Danger Sense's override and other-shape refusals exist only in the variant-fed `test_danger_sense.py`, so its note claims no refusal. Once the variant is retired, link a real refusal. The `c21-variant` fact key in `_typed` keeps blocking that whole file, though, unless the peer renames it.

**Simulated evidence is never linked.**
- **Files.** The run refuses any linked file that holds a fixture marker. On cb544e8e, four peer files do:
  - `test_danger_sense.py`, through `c21_variant`;
  - `test_regeneration.py`, whose autouse fixture patches `damage.facts_of` even after C21 types the facts;
  - `test_save_contributor_discovery.py`, which imports that `c21` fixture;
  - `test_undead_fortitude.py`, whose `test_a_shape_not_executed_here_refuses` patches `damage.facts_of`.
- **Nodes.** It also refuses any linked node listed in `SIMULATED_NODES`.
- **Fix.** Blocking a whole file is deliberately conservative. A peer unblocks a file by moving its simulated tests into their own file. The tooling is never loosened to unblock it.

## Which rows could be fully executable under #231

These rows have a single clause that the runtime covers completely. Each would still be credited as `guarded_refusal`, not `playable`.

| Row | State | What would credit it |
|---|---|---|
| `classes.barbarian.danger_sense/danger_sense` | Credited (`NEW`) | Needs C21 selected. |
| `monsters.zombies.zombie/traits` and `ogre_zombie/traits` (Undead Fortitude only) | Held | The runtime and tests are in cb544e8e. The Radiant exclusion and the aura refusal are witnessed only in the two blocked files. Once those files' simulated tests move out, move both rows to `NEW` with the IDs below. |
| `monsters.oni.oni/traits` (Regeneration only) | Held | Its only witness is patched. It needs a real Oni test on the selected C21. |

Candidate Zombie IDs, as collected on 2026-12-13. Recollect them before use. Add the discovery file's `test_undead_fortitudes_save_an_aura_covers_refuses_before_any_die[…]` cases once that file is unblocked.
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
- **Limited usage.** The creature-rest tests (cb544e8e) are not yet reviewed against the rest-recovery clause, and "Recharge after a Short or Long Rest" needs its own witness or refusal.
- **M1 save contributors.** Aura of Protection, Aura of Devotion, Defy Death and Dark One's Own Luck are witnessed only in the blocked discovery file. The AC1 comparison belongs to the AC1 peer.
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

- On 2026-12-13 (cb544e8e, C20 still selected), all 246 IDs collected: the 241 carried and the 5 for Danger Sense. No test was run.
- `--collect` runs steps 1–2 and `pytest --collect-only` over the linked files. It runs no test and writes nothing. If an ID is absent, the cause is a pin rename: fill in `RENAMED` (for example `test_setup_records_a_real_barbarian_on_the_selected_c20[11]`) and rerun it.
- The real run should print:
  - `not passed {}`;
  - `changed dispositions {danger_sense: (open, guarded_refusal)}`;
  - `guarded 25 -> 26`;
  - `stale control ok False`;
  - `wrote … rows`.

**A carried claim moved by cb544e8e.** The runtime now also refuses Relentless Rage's save before any die when an aura could change it. The carried Relentless note does not list that refusal yet. It is not a false claim, but it is incomplete. Once the discovery file is unblocked, add an `ADDED` sentence for `classes.barbarian.relentless_rage/relentless_rage` with `test_relentless_rages_save_an_aura_covers_refuses_before_any_die[…]`.

**A creature's rest is a new route through the carried rest rows.** If those rows are to name it, add `ADDED` sentences and the creature-rest IDs. The carried character-rest claims are unaffected.

**One write per baseline.** After a successful write, a second run refuses: the carried rows now differ from the baseline, and `NEW` is no longer `open`. To credit more rows later, restore `inventory.json` from `BASE`, edit `NEW`/`HELD`, and run the whole command again, including the full evidence run.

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
- Fixture detection works per file, plus listed nodes. A simulation that uses neither a marker nor a listed name would pass unseen, so review each new linked file. `test_save_contributor_discovery.py` was caught only on a second look.
- mypy `--strict` reports only the environment's known missing-stub error for `afterworlds`, the same as at C20.

Not pushed.
