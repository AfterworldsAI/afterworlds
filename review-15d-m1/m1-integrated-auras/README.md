# M1 integrated saves and auras (#231, `crd-15d/m1-integrated-play` on `0f8a5830`)

Working tree only: no commits, publication or activation. The results below
are focused diagnostics, not CI, acceptance or full-gate evidence.
Coordination note: `.claude-pr/m1-integrated-scratch/auras.md`.

## What changed

1. **Death-save total (PR #255 review).** `lifecycle.RolledDeathSave.total`
   is face + aura bonus, and `adapter.py` records that total instead of
   `saved.chosen`.
   * Before: a covered 8 + 3 was recorded and described as 8.
   * After: 11 (success) on the record, the `rpg_roll_audit` row, the shown
     Writer view and the sequence record of a resumed save. A hidden Writer
     view shows no number.
   * The natural face and its 1/20 outcomes are unchanged: 1 → 4 is still a
     critical failure, and 20 → 23 a critical success.
   * A player-rolled 8 reads 11 everywhere.
2. **Per-target area coverage.** New `creature_save_effect.aura_coverage`:
   `[{holder, covers}]` (model, caller schema, prompt v49).
   * Each holder covers only the targets it names. `auras_in_range` stays a
     plain list, and holders are still authenticated against story state.
   * The GameMaster's naming is the only ally evidence; nothing is inferred.
   * Checked before any die: an unknown holder, a creature holder, a repeated
     holder, a holder named in both fields, and covering a subject the
     operation does not ask about are all refused.
3. **Same breath (scope review).** The initial saves against one
   `creature_save_effect` are simultaneous, with one damage roll
   (`playing-the-game.md:1168`).
   * Their coverage is read from state before the effect. This includes a
     Paladin among the targets, in either list order.
   * The effect's own damage cannot reach back into those saves.
   * `service._auras` builds the `unsettled` set for these saves from
     earlier operations only. Every other ask keeps the Turn-wide set.
   * No order is invented between different simultaneous effects.
4. **Immunity provenance.** When an executed Courage, Devotion or Mindless
   Rage Immunity covers an asked subject's existing or possible Charmed or
   Frightened, `modifiers_json.aura_immunities` records the holder, whether
   it is suppressed, and the granting feature's `certify_template` digest.
   * `feature:X` means the holder's own feature; `character:<id>/X` means
     another's.
5. **Sibling fixed.** A holder that is itself a saver was never asked about
   the other savers, so their aura bonus was silently dropped. It is now
   asked.

## Evidence (node IDs)

`tests/pipeline/rpg/test_auras.py`:
* `test_a_covered_death_saves_record_total_is_face_plus_bonus[*]`: record,
  shown and hidden Writer views. Six new nodes fail with the adapter fix
  reverted; the uncovered control passes.
* `test_a_paladin_inside_the_breath_covers_its_named_ally[first|last]`: both
  orders.
  * The Paladin's own save is covered by `feature:` PROTECTION.
  * The named wizard gets +3 and `character:<pid>/PROTECTION`.
  * The unnamed wolf gets nothing: no leak.
  * An empty list covers only the Paladin's own save.
* `test_an_earlier_attack_on_the_paladin_still_unsettles_the_breath`: [rend,
  breath] refuses naming PROTECTION; [breath] and [breath, rend] play.
* `test_a_zero_hp_save_after_the_breath_keeps_the_narrow_refusal`:
  * Covering the zombie refuses UNSUPPORTED, naming PROTECTION.
  * Covering only the wizard plays, and neither the zombie's save nor its
    Undead Fortitude carries the aura.
* `test_aura_coverage_covers_only_the_named_target_of_an_area`,
  `test_aura_coverage_is_validated_before_any_die`,
  `test_a_holder_inside_the_area_is_still_asked_about_the_others`,
  `test_per_target_immunity_never_crosses_to_an_uncovered_target`,
  `test_courage_leaves_its_ally_unfrightened_with_its_digest_on_the_record`.

`tests/pipeline/orchestrator/test_aura_turns.py` (delivered Turns):
* `test_a_covered_death_save_is_delivered_with_its_total[shown|hidden]`,
  `test_an_uncovered_death_save_keeps_the_face_as_its_total`,
  `test_a_resumed_covered_death_save_keeps_its_total`,
  `test_a_player_rolled_covered_death_save_reads_11_everywhere`.
* `test_an_area_save_covers_only_the_target_its_coverage_names`,
  `test_an_area_save_with_one_list_for_two_savers_draws_no_die`.
* `test_an_immune_holder_is_hit_and_not_charmed` now asserts the
  `aura_immunities` digest.

Runs on the final tree:
* `scripts/run_focused_tests.py` over `test_auras`, `test_aura_turns`,
  `test_save_contributor_discovery`, `test_creature_effects`,
  `test_shared_damage`, `test_prose_holds`, `test_unchosen_subclass_play`,
  `test_relentless_persistent_rage`, `test_ac1_contributor_comparison` and
  `test_m1_contributor_turns`: **530 passed**.
* `mypy` on the 7 changed modules: clean. `ruff` on the changed sources and
  tests: clean. Black: clean.
* Before the scope-review change, a 34-file caller sweep passed 1040, and
  `mypy src/` was clean on 379 files.

## Remaining limits

* **Narrow refusals remain.** They are named and come before any die:
  * an earlier operation in the same Turn could change the holder;
  * a covered target's later zero-HP save needs a new read of the holder.
  * An attack, or any non-area operation, whose single list is asked about
    two or more other subjects still refuses.
* **Multi-target Charmed or Frightened Immunity is not witnessed in play.**
  No admitted multi-target roster save effect applies those conditions. The
  evidence is unit-level plus a one-target Lion Roar through the service.
* **Rerolled death-save dice.** A rerolled death-save die's audit row is bare,
  as for every reroll (`rerolls.py`). The composed 11 is on the sequence
  record.
* **Not run:**
  * `test_srd_inventory`: it did not finish inside the 10-minute tool limit.
  * The full suite with coverage, pip-audit, detect-secrets, CI and Codex
    review.
  * Graphify refresh: denied by permissions.
  * No live provider.
* **No capability version or inventory edits.** The new node IDs are listed
  for the inventory owner in `auras.md`.
