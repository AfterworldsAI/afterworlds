# CRD Issue 15d (#231): moving the inventory to C20

## Status

**13 December 2026: C20 is selected and `inventory.json` has been regenerated on it.**

- Header: oracle `srd-5-2-1-corpus-8781d4e0-a3b-c20.json`, SHA-256 `a2977e16…`, projection `70905440-dfe9-593e-a927-e3cef67b3df0`, schema 32.
- Four row digests moved: `persistent_rage`, `relentless_rage`, `feral_instinct` and `play.damage_and_healing/receiving_healing`. The `rage/*` digests did not move, as predicted below.
- No rows were added or removed.

`dispositions.py` now links node IDs collected with `pytest --collect-only` on the selected C20. Each of the six 12 December gaps (listed below, kept as history) is closed by a linked ID, so `PENDING` is empty.

`dispositions.py` has **not run yet**. Two linked files still contain `c20_fixture` or `simulated_feral_instinct`, so its fixture check would refuse:

- `tests/pipeline/rpg/test_relentless_persistent_rage.py`, owned by the runtime peer and being migrated;
- `tests/pipeline/orchestrator/test_relentless_fall_turn.py`, owned by the fall worker.

The script runs, followed by the rebind and the check against `19483560`, once both files read the selected release.

The C19 packet and inventory files are untouched, and so is the shared playability doc. Nothing here grants acceptance or publication.

## Files

| File | Role |
|---|---|
| `dispositions.py` | Takes the 22 rows the C19 script guarded and moves them onto the recorded C20, keeping them `guarded_refusal`. It also guards Feral Instinct (`NEW`), open → `guarded_refusal`. C20 types Feral Instinct and the runtime executes it; an override on the record is refused. |
| `tests/test_dispositions.py` | Synthetic checks of the refusals and the planning step. Run it with `python scripts/run_focused_tests.py --check review-15d-m1/recording-c20/inventory/dispositions.py review-15d-m1/recording-c20/inventory/tests/test_dispositions.py`. |

## Why the C16 rebind alone is wrong for C20

The C16 rebind gives a row the new binding when its digest has not moved and all of its tests pass. That logic held from C15 to C19. Two things break it at C20.

**Seven C19 rows link a C19-only refusal test.** These are:

- the five Rage rows `rage`, `duration`, `strength_advantage`, `damage_resistance` and `rage_damage`;
- `persistent_rage`;
- `relentless_rage`.

They link the three `test_rage_combat` tests that prove Relentless and Persistent Rage are refused. Those tests read the certified release (`c19_index()` is `real_index()`). Once C20 is selected they fail, or a peer retires them, and the rebind stops.

**The rebind never touches notes.** C20 only *references* Rage's components and adds no facts to them, so the five Rage rows' digests are expected to stay the same. A rebind would therefore bind notes that still say "Persistent Rage held … refused" to the C20 projection, and that claim is false on C20.

So `dispositions.py` handles all 22 C19 rows. For each one it:

- drops the C19-only tests (`C19_ONLY`);
- rewrites the notes C20 changes (`REWRITTEN`);
- adds the C20 evidence (`ADDED`);
- renames the release in the other notes;
- binds the proof to the regenerated header and the row's own digest.

The rebind then handles every other proof.

## Row by row

| Row | On C20 |
|---|---|
| `persistent_rage`, `relentless_rage` | Executed where play reaches them, with precise refusals elsewhere. The note is rewritten, and the evidence is now only the Relentless and Persistent tests. |
| `rage/rage`, `duration`, `strength_advantage`, `damage_resistance`, `rage_damage` | The refusal of the holder is removed and the holder's executed behaviour is added. |
| `rage/no_concentration_or_spells`, Unarmored Defense, Elf trance, Human Resourceful, `only_one_heroic_inspiration`, every other rest row | Same evidence. Only the release in the note changes. |
| `short_rest/benefits`, `long_rest/benefits`, `long_rest/interruptions` | One added sentence and test each: the Relentless DC reset, Persistent Rage's Long Rest return, and the credited-interruption DC reset. |
| `play.damage_and_healing/receiving_healing`, `glossary.initiative/*`, `glossary.falling/*` | Stay `open`. Only Relentless reads the ceiling, and healing arithmetic is still prose. Initiative and falls are not credited through Rage. No blanket credit. |
| `feral_instinct/feral_instinct` (13 December) | open → `guarded_refusal` on its own evidence: the unit tests for Advantage, surprise cancellation and override refusal, plus the published encounter case. It is not closed. |

Only the Feral Instinct row changes disposition, so the counts move by exactly one row, from `open` to `guarded_refusal`. The guarded-set pin in `tests/pipeline/rpg/test_srd_inventory.py` now names it. The C16 stale control's final assertion, which requires equal counts, is therefore expected to fail on that one row. Only its "must not pass" check and its row diff are used as evidence.

Two things in `test_srd_inventory.py` must move with the regeneration, in the same change:

- The release pins at :158-162 (`oracle_sha256` `bac6df17…`, projection `4b8a3123…`, schema 31) must take C20's values. Re-read the record and component counts at :163 from the regenerated header. C20 adds facts, not records, so they are expected to stay the same.
- The guarded-set comment at :279-281 names the C19 script.

Each row keeps the transition reason it was given at C19. This is deliberate: `check` reads a transition only when the disposition differs from the baseline's, and it does not differ.

## Reviewer gaps of 12 December 2026 (history; each is now closed by linked IDs)

| Gap | Closed by |
|---|---|
| 1 Hidden damage | `test_a_hidden_bite_asks_at_once_naming_nothing_hidden`, `test_a_hidden_trample_asks_it_too`, published `test_a_hidden_hit_asks_relentless_at_once_and_reveals_nothing_hidden[*]` |
| 2 Falls | `tests/pipeline/orchestrator/test_relentless_fall_turn.py` |
| 3 A save effect that asks | published `test_relentless_trample_on_published_release.py` (shown and hidden) |
| 4 Feral Instinct executing | the unit Feral Instinct tests and published `test_feral_instinct_gives_initiative_advantage`. Hidden Initiative now applies the preference set when the feature was gained, which defaults to saving the regain for later (Owner, 12 December 2026). |
| 5 Initiative over a running rest | `REST_ORDER` in `dispositions.py` (unit and published) |
| 6 Published route | the two published files above, owned by afterworlds-2c |

The original list follows unchanged.

This is a snapshot taken at HEAD `1b98790e`, together with the peers' uncommitted runtime edits as they stood then.

Each gap is a real case that a note claims, or that an Owner decision requires, and that no test proves yet. They are reported here, not fixed: the runtime belongs to the runtime peer.

1. **Hidden damage, Owner choice A.** Damage from a hidden source that drops a raging Barbarian 11 to 0, without outright death, must ask the Relentless question at once. The question and the player's view may carry only the character's consequence and the player's own choice. They must not carry the source, the attack, the roll, the DC of the hidden attack, the damage breakdown or any modifier. Today `rage.before_damage` refuses this case, and so does `test_a_hidden_bite_on_a_raging_holder_refuses_before_any_die`.
2. **Falls.** A fall needs a real case in which a raging holder dropped to 0 is offered the save. The `damage_resistance` and `relentless_rage` notes both claim it.
   - When this was written, the fall-path peer was mid-edit: `falls.fall_operation` passes a sequence as the decision source, and `fall_record` refuses the drop without one.
   - Link that peer's case once it passes.
3. **A save effect that asks.** The only Trample case ends `not_asked`.
4. **Feral Instinct executing.** The regain cases in `test_rolling_initiative_…`, `test_declining_…` and `test_an_encounter_start_…` all use the `simulated_feral_instinct` fixture.
5. **Initiative during a running rest.** The Owner's direction is:
   - settle the automatic earned interruption credit first;
   - then offer the optional regain only for uses still expended;
   - if the credit leaves every use full, offer nothing and spend nothing;
   - keep the fresh-hour and 10-minute rules.

   Today the adapter refuses with "Owner Decision pending". Two cases are needed: one with uses still expended after the credit, and one with uses full.
6. **The published route.** No published-release test names either feature. The peer `afterworlds-a0` owns `tests/ingestion/mechanical/test_relentless_persistent_rage_on_published_release.py`.

## 13 December 2026 link repair (after Codex's refused run)

Codex ran `dispositions.py` once, and it refused correctly before writing anything (`.claude-pr/c20-inventory-scratch/codex-disposition.log`). It found 16 published cases failing, which are still under repair, and one stale link.

Since then, a fresh `pytest --collect-only` of all 14 linked files finds:

- **all 210 linked IDs present**;
- **no file containing a fixture or simulation marker.**

The changes in this repair:

- **`test_a_trample_save_effect_offers_it_too`** is now parametrized. All three cases (`None-not_asked`, `drop_to_0-declined`, `relentless_rage-succeeded`) are linked on `relentless_rage` and `rage/damage_resistance`. The new `test_a_trample_with_no_decision_source_lets_the_drop_stand` is linked on `relentless_rage`.
- **Superseded-only controls are no longer linked** (`SUPERSEDED_ONLY`, plus one removal from `ADDED`). Each of these reads only a superseded release's pinned file, so it is a regression check but not evidence of play on C20:
  - `test_relentless_fall_turn.py::test_without_the_typed_save_the_fall_still_refuses_after_its_die` (C19);
  - `test_rest.py::test_the_superseded_c18_types_no_rest_start` (C18), which C19 had linked on both `starting` rows.

  Each `starting` row keeps `test_start_judges_the_typed_hit_points_now_and_one_rest_runs_at_a_time`.
- **Other evidence the migration touched was reviewed** (`8496237f` changed `test_rage_combat`, `test_rage_turn`, `test_rest`, `test_c19_feature_guards`, `test_rage_entry_guards`, `test_base_armor_class_choice` and others). A static scan of every linked test body found that:
  - `c19_index()` now loads the superseded C19 file, and `selected_index()` is the release;
  - the remaining reads of a superseded release are negative controls inside tests that also assert on the selected release (for example the no-ceiling control in `test_the_hit_points_are_held_under_the_effective_maximum`). These are kept, as at C19.
- **Deliberately left unlinked:**
  - the four prone-on-landing cases in `test_relentless_fall_turn.py`, because `glossary.falling/*` stays open;
  - `test_c20_types_what_the_superseded_c19_did_not`, an authority check, not play.
- **`stale_control.py` (new).** It is the C16 control, except that it expects exactly one disposition change, Feral Instinct `open` → `guarded_refusal`. The C16 control's equal-count assertion would fail on that row.

## Commands to run once the 16 published cases pass

Run these from the repository root with this worktree's interpreter (`venv/Scripts/python.exe`; the shared `python` imports another checkout). `19483560` is the #248 merge, `origin/main`. Its `inventory.json` is the committed C19-bound one, unchanged up to `HEAD`.

1. `venv/Scripts/python.exe review-15d-m1/recording-c20/inventory/dispositions.py 19483560`
   - It refuses before writing unless the header is C20, `PENDING` is empty, no linked file has a fixture marker, the 22 rows are guarded in the baseline and here, Feral Instinct is open in the baseline, and all 210 linked tests pass.
   - Expect `moved …` for 23 rows.
   - It must run before the rebind, because the rebind requires every linked proof in the inventory to pass.
2. `venv/Scripts/python.exe review-15d-m1/recording-c16/inventory/rebind.py`
   - It rebinds the other proofs, whose digests did not move (for example the two order-bonus rows), to C20's projection.
3. `venv/Scripts/python.exe scripts/srd_inventory.py check --baseline 19483560`
   - Expect exit 0, with no `ERROR` or `INVALIDATED` lines.
4. `venv/Scripts/python.exe review-15d-m1/recording-c20/inventory/stale_control.py 19483560`
   - Expect `ok False` and `changed dispositions {'classes.barbarian.feral_instinct/feral_instinct': ('open', 'guarded_refusal')}`.
5. `venv/Scripts/python.exe scripts/run_focused_tests.py --check tests/pipeline/rpg/test_srd_inventory.py tests/pipeline/rpg/test_srd_inventory.py review-15d-m1/recording-c20/inventory/tests/test_dispositions.py`
   - `test_srd_inventory.py` already pins the C20 header and the guarded set including Feral Instinct, so it fails until step 1 has run.
6. Commit together: `docs/architecture/issue-15d-srd-inventory/inventory.json` and `tests/pipeline/rpg/test_srd_inventory.py`.

`inventory.json` was already regenerated on C20 (`scripts/srd_inventory.py generate`). If another selection change lands first, rerun `generate` before step 1. It keeps reviewed fields and only rewrites generated ones.

Any edit to the shared playability doc is coordinated separately.

## Resume order as prepared on 12 December (history)

1. Reconcile `ADDED` with the migrated test files.
   - `fixture_files` refuses any file that still contains `c20_fixture` (a definition or an import) or `simulated_feral_instinct`, and it checks the whole file.
   - Expect renames for the hidden-bite and running-rest tests.
   - Link each `PENDING` case by its real node ID, then delete that entry. If a case stays refused, reword the note to name the refusal instead.
2. Confirm `EXPECTED_HEADER["oracle_file"]` against the recorded file name.
3. `python scripts/srd_inventory.py generate`
4. `python review-15d-m1/recording-c20/inventory/dispositions.py`. It must run before the rebind, because the rebind asserts that every linked proof passes.
5. The C16 rebind (`../../recording-c16/inventory/rebind.py`, invoked as its docstring shows).
6. `python scripts/srd_inventory.py check --baseline 19483560` (the #248 merge, which is `origin/main`), then the C16 stale control against the pre-change `HEAD`.
7. Update the release pins and the guarded-set comment in `test_srd_inventory.py`. Coordinate any edit to the playability doc first.
