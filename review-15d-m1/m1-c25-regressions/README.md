# CRD Issue 15d (#231) M1: four regressions open at #254, on C25

This note only links evidence. It does not accept anything, close any
inventory row, publish anything or activate anything. Base: `fb8428f3` on
`crd-15d/m1-inspiration-c25`. Binding: the selected C25, projection
`bca371d8-c6cb-56de-a846-c5a08bf1e119` (asserted by
`test_m1_c25_regressions.py::test_the_selected_release_is_c25`).

Every result below is a focused diagnostic (`scripts/run_focused_tests.py`).
None of it is a full-gate, CI or Codex result.

## Failing before, passing after

"Before" means the unpatched tree, with the new tests already written, except
for the #253 sheet-path test. That test was run with only the
`order_roles.choices` line reverted.

| Finding | Fix | Before: failing node and observed failure | After |
|---|---|---|---|
| PR #248: Rage preservation read for every saver | `saves.py`: `kept_through` only when `raging.effects` is non-empty | `tests/pipeline/rpg/test_m1_c25_regressions.py::test_a_rage_override_never_blocks_a_wizards_save[no-condition]` and `[paralyzed]`: a Wizard's save raised `incompatible_certification … classes.barbarian.rage` | pass |
| PR #251: regained Heroic Inspiration blocked for later operations | `steps.py`: `_spent` is reset per operation. `sequence.py`: the fall's reroll holders are bound from the state the Turn's records left, so `rerolls.bind`'s invariant also holds there | `::test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again`: the post-Long-Rest roll was never offered the reroll (one question instead of two) | pass |
| PR #252: Heroic Rally capped at the unreduced maximum | `champion.py`: cap at `maximum - (maximum_reduction or 0)` | `::test_heroic_rally_stops_at_the_reduced_maximum`: the result was `current_hp` 9, where 6 was expected (maximum 100, reduction 94, current 3) | pass |
| PR #253: the role repair excluded the role's own cantrip | `order_roles.py`: each role offer excludes only cantrips known from entries that survive the role replacement | `::test_both_roles_recorded_may_keep_the_role_cantrip[thaumaturge]` and `[magician]`, `::test_two_cantrips_on_one_role_may_keep_either`, and `tests/services/dnd5e_state/test_order_role_retained_cantrip.py::test_both_roles_recorded_keeps_guidance_through_the_sheet`: Guidance was missing from the offer | pass |

## Controls (passing before and after)

| Control | Node |
|---|---|
| A raging Barbarian under the same Rage override is still refused, naming Rage | `::test_a_rage_override_still_refuses_the_raging_barbarians_save` |
| A Short Rest gives no Heroic Inspiration back, and the later roll is offered nothing | `::test_a_short_rest_gives_no_heroic_inspiration_back` |
| One operation still spends Heroic Inspiration once, even when it is rebound mid-operation | `::test_one_operation_still_spends_heroic_inspiration_once` |
| Without a reduction, Rally heals in full | `::test_heroic_rally_without_a_reduction_heals_in_full` |
| A cantrip known from a source that survives the replacement (the class) stays excluded | `::test_a_cantrip_known_from_a_surviving_source_is_still_excluded` |

## Resourceful on C25

* `::test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again`
  checks that `character_origins.human/resourceful` records exactly one
  `HeroicInspirationGainFact(on_finishing=long_rest)`.
* The rest between the two rolls runs through `rest.resolve`, using
  `test_rest`'s start/finish proposals.
* Each roll pauses at its question. The run resumes from the accepted ledger,
  the way `ActionResolutionService` replays it. The final run claims exactly
  one expenditure in operation 0 and one in operation 2.

## Regression runs after the patch

* 453 passed. Changed modules checked; the new tests plus
  `test_order_role_sheet`, `test_rerolls`, `test_champion_c24`,
  `test_c19_feature_guards`, `test_rest`, `test_relentless_fall_turn`,
  `test_reroll_turn`, `test_champion_turn`, `test_order_check_bonus` and
  `test_ac1_contributor_comparison`.
* 58 passed. After the temporary revert was undone: the new tests plus
  `test_sequence_engine`, `test_falls_encounter_turn` and
  `test_fall_certification_turn`.
* mypy is clean on the five changed modules.

## Limits

* **#251, fall bind:** no witness has a fall following an operation that
  spent Heroic Inspiration within one sequence. Every existing fall sequence
  has no other proposals, so the loop over the Turn's records is a no-op
  there.
* **#251, delivered Turn:** this is not witnessed end to end through a
  delivered Turn with a Long Rest between two rolls. The award peer owns the
  GameMaster award's pause/resume integration.
* **#253:** the class-cantrip repair offers (`choices`, the off-list branch)
  are unchanged and still exclude every known cantrip.
