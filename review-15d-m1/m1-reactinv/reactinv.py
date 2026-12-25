"""Reviewed data for the integrated M1 creature-Reactions refresh (CRD Issue
15d, #231). Data only; ``refresh.py`` applies it and refuses on drift.

Sentences were written against the peers' READMEs (``m1-hit``, ``m1-reactive``,
``m1-split``, ``m1-burst``, ``m1-contract``, ``m1-more``) and checked on 23
December 2026 against the full bodies of every linked file pinned in
``REVIEWED`` (the AC1 comparison by its diff) and the AC1 catalogue's diff.
The base inventory already holds the m1-evidence batch
(``../m1-evidence/evidence.py``), whose sentences the restatements below
replace by import, not by copy. Nothing closes and no
disposition moves.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _prev() -> Any:
    path = Path(__file__).resolve().parents[1] / "m1-evidence" / "evidence.py"
    spec = importlib.util.spec_from_file_location("m1_evidence_data_prev", path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prev = _prev()

BASE = "51525934"
#: The only generated-header move accepted: m1-reactcert's settled README
#: (adapter -28, manifest -20), matching the generated membership.
HEADER_CHANGE = {
    "adapter_version": ("15b-d20-27", "15b-d20-28"),
    "manifest_version": ("15b-manifest-19", "15b-manifest-20"),
}
#: Unproved rows whose generated certificate inputs gain exactly these
#: labels: the nine governing dependencies m1-reactcert's README lists for
#: Burst of Ingenuity's hold (verified against it).
INPUTS_GAINED: dict[str, tuple[str, ...]] = {
    "glossary.reaction/reaction": (
        "begin_turn",
        "contest (requires supplement ffcb9a48-901a-5fe7-9e80-9054b05a9097)",
        "difficulty_check",
        "fixed_dc_check",
        "initiative",
        "join_encounter",
        "stabilize",
        "start_encounter",
        "tool_check",
    ),
}
ADAPTER = HEADER_CHANGE["adapter_version"][1]
SINCE = f"Since the M1 creature Reactions, adapter {ADAPTER}: "
HELD = f"Held on the M1 creature Reactions, adapter {ADAPTER}: "
PARTIAL = f"Partial on the M1 creature Reactions, adapter {ADAPTER}: "
_M4 = "its other entries are M4. Not playable: M1 closes no row."

HR = "tests/pipeline/rpg/test_m1_hit_reactions.py::"
SP = "tests/pipeline/rpg/test_m1_split.py::"
SPH = "tests/ingestion/mechanical/test_split_on_published_release.py::"
RE = "tests/pipeline/rpg/test_m1_reactive.py::"
RET = "tests/pipeline/orchestrator/test_m1_reactive_turn.py::"
BU = "tests/pipeline/rpg/test_burst_of_ingenuity.py::"
BUT = "tests/pipeline/orchestrator/test_burst_of_ingenuity_turn.py::"
GC = "tests/pipeline/rpg/test_m1_gm_contract.py::"
GCT = "tests/pipeline/orchestrator/test_m1_gm_contract_turn.py::"
LO = "tests/services/dnd5e_state/test_m1_multiclass_level_order.py::"

# --- witness groups --------------------------------------------------------
HIT_COMMON = tuple(
    HR + t
    for t in (
        "test_every_attack_roll_reaction_in_the_source_is_held",
        "test_the_holders_exist_and_deflect_missiles_recharge_is_typed",
        "test_a_dead_holder_answers_nothing",
        "test_bypassing_the_tables_lets_the_reactions_pass_silently",
        "test_a_delivered_creature_attack_reads_the_reaction_the_turn_renews[False]",
        "test_a_delivered_creature_attack_reads_the_reaction_the_turn_renews[True]",
    )
)


def _routes(template: str) -> tuple[str, ...]:
    return tuple(
        HR + f"{t}[monsters.{template}]"
        for t in (
            "test_a_melee_hit_on_a_holder_refuses_by_name_before_any_die",
            "test_a_thrown_dagger_is_held_only_where_a_ranged_roll_triggers",
        )
    )


_CREATURE = HR + "test_a_creatures_attack_on_a_holder_is_held_or_checked"
KNIGHT_ONLY = tuple(
    HR + t
    for t in (
        "test_no_reaction_left_lets_the_hit_land",
        "test_a_reach_weapon_from_10_feet_is_still_a_melee_attack_roll",
        "test_an_ordinary_turn_refuses_the_parried_hit_and_rolls_the_uncovered_one",
        "test_a_thundercloud_that_may_miss_does_not_silence_parry",
        "test_a_knight_actually_incapacitated_is_not_held",
        "test_a_hidden_turns_refusal_withholds_the_reaction",
    )
) + (
    f"{_CREATURE}[monsters.knight.knight-Shortsword-Parry]",
    f"{_CREATURE}[monsters.knight.knight-Longbow-None]",
)
MARILITH_HIT = tuple(
    HR + f"test_the_mariliths_reactive_keeps_its_parry_after_an_earlier_reaction[{w}]"
    for w in ("this_turn", "earlier_turn", "unrecorded_turn")
) + (
    RE + "test_a_turn_begun_in_the_same_delivered_turn_is_read_for_the_parry[False]",
    RE + "test_a_turn_begun_in_the_same_delivered_turn_is_read_for_the_parry[True]",
)
REACTIVE = (
    tuple(
        RE + t
        for t in (
            "test_a_reaction_records_its_turn_and_is_this_turn_s_only_in_it",
            "test_a_reaction_between_turns_or_stored_before_records_no_turn",
            "test_the_marilith_is_offered_its_opportunity_attack_with_its_reaction",
            "test_the_marilith_s_reaction_spent_this_turn_passes_its_trigger_over",
            "test_the_marilith_s_reaction_from_another_turn_refuses_where_offered"
            "[earlier_turn]",
            "test_the_marilith_s_reaction_from_another_turn_refuses_where_offered"
            "[unrecorded_turn]",
            "test_a_ready_the_marilith_holds_refuses_the_attack_that_would_end_it",
            "test_a_marilith_that_could_not_react_anyway_is_passed_over[blinded]",
            "test_a_marilith_that_could_not_react_anyway_is_passed_over"
            "[incapacitated]",
            "test_an_ordinary_creature_s_spent_reaction_is_passed_over[earlier_turn]",
            "test_an_ordinary_creature_s_spent_reaction_is_passed_over"
            "[unrecorded_turn]",
            "test_an_ordinary_creature_s_spent_reaction_is_passed_over[this_turn]",
            "test_an_ordinary_creature_holding_a_ready_is_still_offered",
            "test_with_every_turn_emptied_the_marilith_is_ordinary",
        )
    )
    + tuple(
        RET + t
        for t in (
            "test_the_marilith_s_attack_is_offered_and_its_turn_recorded",
            "test_a_reaction_from_an_earlier_turn_refuses_the_move_before_any_commit"
            "[False]",
            "test_a_reaction_from_an_earlier_turn_refuses_the_move_before_any_commit"
            "[True]",
            "test_a_reaction_spent_this_turn_lets_the_move_through",
        )
    )
    + MARILITH_HIT
    + tuple(
        "tests/ingestion/mechanical/test_m1_reactive_sequence.py::" + t
        for t in (
            "test_a_record_naming_no_turn_dumps_in_its_stored_form",
            "test_a_paused_sequence_resumes_with_its_spent_reaction[False]",
            "test_a_paused_sequence_resumes_with_its_spent_reaction[True]",
            "test_a_changed_spent_turn_still_conflicts_before_any_die",
        )
    )
)
PV = "tests/pipeline/rpg/test_m1_creature_provokers.py::"
_PROVOKE_SHARED = (
    PV + "test_with_the_tables_emptied_the_spent_holders_are_silent",
    PV + "test_the_sojourner_s_own_reach_is_unchanged",
    *(
        PV + f"test_an_ordinary_spent_creature_does_not[{w}]"
        for w in ("earlier_turn", "this_turn", "unrecorded_turn")
    ),
    PV + "test_an_unspent_creature_provokes_as_before[monsters.goblins.goblin_warrior]",
)
PROVOKE_MARILITH = _PROVOKE_SHARED + (
    PV + "test_an_unspent_creature_provokes_as_before[monsters.marilith.marilith]",
    PV + "test_a_marilith_spent_in_this_turn_does_not",
    PV + "test_a_marilith_spent_on_another_turn_still_provokes[earlier_turn]",
    PV + "test_a_marilith_spent_on_another_turn_still_provokes[unrecorded_turn]",
    PV + "test_prior_incapacity_and_staying_in_reach_still_provoke_nothing"
    "[monsters.marilith.marilith]",
)
PROVOKE_HYDRA = _PROVOKE_SHARED + (
    PV + "test_an_unspent_creature_provokes_as_before[monsters.hydra.hydra]",
    *(
        PV + f"test_a_spent_hydra_still_provokes[{w}]"
        for w in ("earlier_turn", "this_turn", "unrecorded_turn")
    ),
    PV + "test_prior_incapacity_and_staying_in_reach_still_provoke_nothing"
    "[monsters.hydra.hydra]",
)
PROTECTION = tuple(
    HR + t
    for t in (
        "test_protection_on_a_covered_target_refuses_without_naming_it[weapon]",
        "test_protection_on_a_covered_target_refuses_without_naming_it[creature]",
        "test_the_guardians_own_fist_at_a_named_wearer_is_held",
        "test_a_guardian_that_cannot_react_protects_no_one",
        "test_a_thundercloud_on_the_guardian_does_not_silence_protection",
        "test_every_attack_roll_reaction_in_the_source_is_held",
        "test_the_holders_exist_and_deflect_missiles_recharge_is_typed",
        "test_bypassing_the_tables_lets_the_reactions_pass_silently",
    )
)
_BOUNDED = SP + "test_a_bounded_club_hit_holds_only_where_it_can_bloody"
SPLIT_OCHRE = (
    tuple(
        SP + t
        for t in (
            "test_the_holders_are_the_bound_placement_and_the_terms_the_source",
            "test_a_slashing_attack_refuses_before_any_die[52]",
            "test_a_slashing_attack_refuses_before_any_die[10]",
            "test_slashing_plays_where_split_cannot_answer",
            "test_bludgeoning_on_a_bloodied_jelly_deals_its_damage",
            "test_graze_is_slashing_and_follows_the_reaction",
            "test_a_light_extra_attack_is_judged_on_the_turns_summed_bounds",
            "test_an_unreachable_charge_term_does_not_count[False-False]",
            "test_an_unreachable_charge_term_does_not_count[True-True]",
            "test_a_bite_holds_only_where_it_can_bloody[52-False]",
            "test_a_bite_holds_only_where_it_can_bloody[38-False]",
            "test_a_bite_holds_only_where_it_can_bloody[37-True]",
            "test_a_played_bite_leaves_no_death_and_no_reward",
            "test_two_fists_that_together_cannot_bloody_both_roll",
            "test_the_second_fist_refuses_where_together_they_could_bloody",
            "test_bypassing_the_summed_bound_misses_the_second_fist",
            "test_an_ordinary_turn_refuses_slashing_and_plays_on_a_bloodied_jelly",
        )
    )
    + tuple(
        f"{_BOUNDED}[{p}]"
        for p in (
            "52-0-False-False",
            "35-0-False-False",
            "34-0-False-True",
            "34-1-False-False",
            "34-0-True-False",
        )
    )
    + tuple(
        SPH + t
        for t in (
            "test_a_held_hit_on_a_jelly_changes_nothing_and_pays_nothing",
            "test_a_bounded_hit_on_a_healthy_jelly_is_delivered",
            "test_a_jelly_below_ten_hit_points_dies_and_pays_nothing",
        )
    )
)
SPLIT_PUDDING = (
    SP + "test_the_holders_are_the_bound_placement_and_the_terms_the_source",
    SP + "test_lightning_on_the_pudding",
)
ORC_TEMPORARY = tuple(
    SP + f"test_temporary_hit_points_absorb_the_summed_bound[{p}]"
    for p in ("15-20-True", "11-20-True", "10-20-False", "26-5-True", "25-5-False")
)
BURST_INITIATIVE = tuple(
    BU + t
    for t in (
        "test_a_newcomer_sphinx_entering_combat_holds_its_initiative",
        "test_a_sphinx_entering_combat_holds_its_own_initiative",
        "test_a_sphinx_joining_a_fight_holds_its_initiative",
    )
)
BURST_FALL = (
    BU + "test_a_falls_save_reads_the_map[sphinx_square0-unsupported_capability]",
    BU + "test_a_falls_save_reads_the_map[sphinx_square1-None]",
    BU + "test_a_falls_save_reads_the_map[None-missing_state]",
    BU + "test_a_falls_save_reads_the_map[absent-None]",
    BU + "test_a_falls_save_reads_the_sphinxs_reaction_from_the_turns_encounter",
    BU + "test_the_services_fall_check_passes_the_encounter_through",
    *(
        BUT + f"test_a_raging_fall_in_an_encounter_reads_the_sphinxs_reaction[{c}]"
        for c in ("spent", "able", "far", "regained-before-answer")
    ),
)
BURST = (
    tuple(
        BU + t
        for t in (
            "test_the_source_prints_the_trigger_and_response",
            "test_the_bound_index_types_the_2_per_day_on_one_record_only",
            "test_a_check_beside_a_stored_sphinx_is_asked_held_or_rolled",
            *(
                f"test_a_sphinx_that_cannot_answer_lets_the_check_roll[{c}]"
                for c in (
                    "spent",
                    "one_left",
                    "none_spent",
                    "unrecorded",
                    "dead",
                    "incapacitated",
                    "stunned",
                    "prone",
                )
            ),
            "test_a_familiar_sphinx_answers_only_while_present[present-False]",
            "test_a_familiar_sphinx_answers_only_while_present[pocket_dimension-True]",
            "test_a_familiar_sphinx_answers_only_while_present[gone-True]",
            "test_an_attack_and_its_damage_beside_a_sphinx_ask_nothing",
            "test_dropping_the_template_lets_the_check_roll_silently",
            "test_an_unreadable_story_creature_fails_closed_unnamed",
            "test_the_sphinxs_own_save_is_held_whatever_the_range",
            "test_a_forced_save_beside_a_stored_sphinx_is_asked_held_or_rolled",
            "test_a_named_spent_sphinx_beside_a_paladin_is_no_unknown_aura_holder",
            "test_a_multi_target_save_beside_a_sphinx_is_asked_held_or_rolled",
            "test_aura_coverage_alone_still_asks_the_sphinxs_range",
            "test_a_spent_reaction_lets_the_save_roll_until_the_sphinx_regains_it",
            "test_a_down_sphinx_that_its_own_turn_can_wake_is_read_as_able",
            "test_the_story_sphinx_is_a_read_subject_of_the_prepared_turn",
            "test_the_services_fall_check_reads_the_story_sphinx",
            "test_a_nonparticipating_sphinx_is_asked_about_at_combat_start",
            "test_a_contest_names_both_rollers",
            "test_a_resumed_sequence_past_the_check_reads_the_same_sphinx",
        )
    )
    + BURST_INITIATIVE
    + BURST_FALL
    + (
        BUT + "test_a_check_beside_a_stored_sphinx_is_refused_then_delivered",
        BUT + "test_a_spent_sphinx_lets_the_check_deliver_unasked",
    )
)
GM_CONTRACT = tuple(
    GC + t
    for t in (
        "test_the_scene_marks_a_sphinx_of_wonder_and_no_other_holder",
        "test_without_the_template_the_scene_marks_nothing",
        "test_every_marker_has_its_test_in_the_prompt_and_the_tool",
        "test_every_auras_in_range_field_states_the_sphinx_test",
        "test_two_targets_a_paladins_coverage_and_a_sphinx_in_one_operation",
        "test_a_sphinx_saving_beside_another_saver_is_held_whatever_is_named[named]",
        "test_a_sphinx_saving_beside_another_saver_is_held_whatever_is_named[empty]",
        "test_an_unseen_or_unseeing_sphinx_is_still_asked_and_held[invisible]",
        "test_an_unseen_or_unseeing_sphinx_is_still_asked_and_held[blinded]",
        *(
            f"test_a_named_sphinx_that_cannot_answer_lets_each_roll_run[{s}-{r}]"
            for s in ("spent", "dead")
            for r in ("check", "start", "join", "save")
        ),
        *(
            f"test_an_unneeded_empty_list_is_never_refused[{r}]"
            for r in ("check", "start", "join", "save", "attack")
        ),
    )
) + (
    GCT + "test_the_gamemaster_alone_sees_the_marked_sphinx[named_spent]",
    GCT + "test_the_gamemaster_alone_sees_the_marked_sphinx[stated_empty]",
)
BO = "tests/pipeline/rpg/test_m1_burst_overrides.py::"
BURST_RULED = tuple(
    BO + t
    for t in (
        "test_a_house_ruled_sphinx_refuses_its_own_save_by_certification",
        "test_a_check_beside_a_house_ruled_sphinx_refuses_only_where_it_bears",
        "test_a_house_ruled_sphinx_with_uses_spent_is_refused_by_certification",
        "test_one_house_ruled_sphinx_out_of_range_leaves_another_held",
        "test_other_refusals_of_the_uses_read_still_hold",
    )
)
FALL_RULED = tuple(
    BO + t
    for t in (
        "test_the_reused_set_is_exactly_the_reaction_rule",
        "test_a_fall_beside_a_spent_sphinx_refuses_a_house_ruled_reaction",
        *(
            f"test_a_fall_the_spent_sphinx_does_not_bear_on_reads_no_reaction[{c}]"
            for c in ("off_map", "far", "uses_spent", "no_holder")
        ),
        "test_an_able_sphinx_is_held_not_certified_under_the_override",
        "test_the_services_fall_check_certifies_through_the_same_path",
        "test_a_fall_beside_a_house_ruled_sphinx_refuses_only_in_range",
    )
)
_UNSEEN = RET + "test_an_unseen_reactor_s_guard_is_not_named_to_the_player"
MARILITH_ID = "monsters.marilith.marilith"
LEVEL_ORDER = tuple(
    LO + t
    for t in (
        "test_the_view_asks_for_the_order_and_offers_nothing_it_decides",
        "test_every_other_sheet_change_asks_for_the_order_first",
        "test_the_order_decides_the_hit_point_maximum",
        "test_an_order_that_recorded_evidence_contradicts_is_refused",
        "test_a_recorded_order_is_never_asked",
        "test_the_two_orders_of_one_build_repair_differently",
        "test_a_confirmed_order_survives_reload_and_then_asks_for_hit_points",
        "test_a_wrong_order_is_refused_and_a_valid_one_then_records",
        "test_a_single_class_sheet_records_its_only_order_then_gains_a_level",
        "test_recorded_hit_point_evidence_must_agree_with_the_order",
        "test_the_order_decides_whether_an_asi_style_feat_was_legal",
    )
)

# --- the 16 Reaction rows m1-evidence linked as open omissions --------------
_DEAD = (
    "a dead holder, one a condition keeps from Reactions, or one whose "
    "Reaction the Turn's coordination records spent answers nothing"
)
_NOT_EXECUTED = (
    "Open (#231 M1): the Reaction is never executed (no GameMaster decision "
    "route), so a hit it could not turn is refused too, an over-hold and "
    "never a wrong roll"
)


_DEAD_ELSEWHERE = f"{_DEAD} (the shared seam, witnessed on the Knight only)"
_DEAD_MARILITH = (
    "a dead or Incapacitated holder answers nothing (the shared seam, "
    "witnessed on the Knight only)"
)


def _own(name: str, rolls: str, seen: str, extra: str, dead: str) -> str:
    return (
        f"{HELD}this stat block's {name} is held: an attack roll it could "
        "answer, by a character's weapon or a creature's attack, refuses "
        f"before any die naming {name}, while {rolls}; {dead}. {seen} "
        f"{_NOT_EXECUTED}{extra}; {_M4}"
    )


_PARRY_ROLLS = "a thrown Dagger rolls (a ranged or thrown attack cannot trigger it)"
_ANY_HIT = "nothing in its trigger rules a hit out (a thrown Dagger is held too)"
_KNIGHT_SEEN = (
    "Witnessed through the adjudication service: a Fighter's Club at the "
    "Knight refuses before any die naming Parry and rolls at an Incapacitated "
    "Knight; a hidden Turn withholds the detail and keeps Parry on the "
    "chained cause; a Whip's reach from 10 feet is held; a Scout's Shortsword "
    "is held and its Longbow checked; with its Reaction taken the Club's "
    "damage lands; an earlier Thundercloud that may miss does not silence it, "
    "while a recorded Incapacitated does; a renewed Reaction cannot be read "
    "stale within one Turn."
)
_ADAPTER_SEEN = "Witnessed at the adapter for a melee Club and a thrown Dagger"
_HOLDING = "; whether it holds a weapon is unknowable, so that is never ruled out"
_OWN_HOLDERS: dict[str, tuple[str, str, str, tuple[str, ...], str]] = {
    "knight.knight": ("Parry", _PARRY_ROLLS, _KNIGHT_SEEN, KNIGHT_ONLY, _HOLDING),
    **{
        h: ("Parry", _PARRY_ROLLS, f"{_ADAPTER_SEEN}.", (), _HOLDING)
        for h in (
            "bandits.bandit_captain",
            "erinyes.erinyes",
            "gladiator.gladiator",
            "noble.noble",
            "warriors.veteran_warrior",
        )
    },
    "marilith.marilith": (
        "Parry",
        _PARRY_ROLLS + ", and, by its Reactive trait, a Reaction recorded in "
        "the active turn rules it out so the Club's damage lands, while one "
        "from an earlier or unrecorded turn keeps it held (read also after a "
        "turn begun in the same delivered Turn)",
        f"{_ADAPTER_SEEN}; Reactive is stated on its traits row.",
        MARILITH_HIT,
        _HOLDING,
    ),
    "pirates.pirate_captain": (
        "Riposte",
        _PARRY_ROLLS,
        f"{_ADAPTER_SEEN}, and a Scout's Shortsword at it is held.",
        (f"{_CREATURE}[monsters.pirates.pirate_captain-Shortsword-Riposte]",),
        _HOLDING,
    ),
    "mummies.mummy_lord": (
        "Whirlwind of Sand",
        _ANY_HIT,
        f"{_ADAPTER_SEEN}, and a Scout's Longbow at it is held.",
        (f"{_CREATURE}[monsters.mummies.mummy_lord-Longbow-Whirlwind of Sand]",),
        "",
    ),
    "rust_monster.rust_monster": (
        "Reflexive Antennae",
        _ANY_HIT,
        f"{_ADAPTER_SEEN}, and a Scout's Longbow at it is held.",
        (
            f"{_CREATURE}[monsters.rust_monster.rust_monster-Longbow-Reflexive "
            "Antennae]",
        ),
        "; whether a creature within 5 feet carries nonmagical metal is not "
        "recorded, so any hit is held",
    ),
    "goblins.goblin_boss": (
        "Redirect Attack",
        _ANY_HIT + "; a Blinded goblin or an Invisible attacker rules it out "
        "at the seam only, since both routes refuse those earlier on their own "
        "sight rule",
        f"{_ADAPTER_SEEN}, and a Scout's Longbow at it is held.",
        (
            f"{_CREATURE}[monsters.goblins.goblin_boss-Longbow-Redirect Attack]",
            HR + "test_redirect_attack_needs_the_goblin_to_see_the_attacker",
        ),
        "; the ally it would swap with is not recorded, so that is never ruled out",
    ),
    "stone_giant.stone_giant": (
        "Deflect Missile",
        "a melee Club rolls, a ranged hit with no Bludgeoning, Piercing or "
        "Slashing type is silent (one with a type chosen at use, or Piercing, "
        "beside its Fire is held), and a Recharge recorded spent rolls "
        "(unrecorded counters hold)",
        f"{_ADAPTER_SEEN}; a Scout's Longbow at it is held and its Shortsword "
        "checked.",
        (
            f"{_CREATURE}[monsters.stone_giant.stone_giant-Longbow-Deflect Missile]",
            f"{_CREATURE}[monsters.stone_giant.stone_giant-Shortsword-None]",
            HR + "test_deflect_missile_is_held_until_its_recharge_is_spent[None-True]",
            HR + "test_deflect_missile_is_held_until_its_recharge_is_spent"
            "[counters1-True]",
            HR + "test_deflect_missile_is_held_until_its_recharge_is_spent"
            "[counters2-False]",
            HR + "test_deflect_missile_reads_the_damage_type",
        ),
        "",
    ),
}

_PROTECTION = (
    f"{HELD}this stat block's Protection (for its amulet's wearer within 5 "
    "feet, a bystander) is held: no state records the wearer, so an "
    "attack-roll hit on a creature or character the GameMaster names the "
    "guardian beside in auras_in_range (Bound's 60-foot naming, standing in "
    "for 5 feet) refuses before any die without naming the guardian or its "
    "trait; unstated, the list is asked (missing_state); stated empty, the "
    "hit is checked; a guardian whose Reaction is taken or that is "
    "Incapacitated protects no one, and its own Fist at a named wearer is "
    "asked the same way; an earlier Thundercloud that may miss does not "
    "silence it. Witnessed with Bound bypassed (Bound refuses the same naming "
    f"first), for weapon and creature routes. {_NOT_EXECUTED}; the 5-foot "
    f"range is approximated by the 60-foot naming; {_M4}"
)
_SPLIT_RULE = (
    "damage its Split could answer refuses before any die naming only Split: "
    "Lightning or Slashing at any amount (Immunity included) while it has 10 "
    "or more Hit Points, or damage whose bound (its response applied, with "
    "the Turn's earlier summed bounds and less Temporary Hit Points; an "
    "unknown bound holds) could Bloody it while it is not Bloodied; it is "
    "silent at 9 Hit Points, with its Reaction taken or Incapacitated, and, "
    "for damage of another type, once it is Bloodied"
)
_SPLIT_OPEN = (
    "Open (#231 M1): Split is not executed (no GameMaster decline, division, "
    "size step or new creatures), and the size exemption is unreachable (no "
    "size is recorded); the refusal shows that a Reaction is available; "
    f"{_M4}"
)
_SPLIT = {
    "ochre_jelly.ochre_jelly": (
        f"{HELD}{_SPLIT_RULE}. A Handaxe at 52 and at exactly 10 Hit Points "
        "refuses; a bounded Club refuses at 34 of 52 and rolls at 35, at 34 "
        "with 1 Temporary Hit Point or with its Reaction spent; a Graze is "
        "Slashing (held, and with the Reaction taken the miss grazes into the "
        "Immunity); a Light extra attack and an Ape's two Fists are judged on "
        "the Turn's summed bounds (the second refuses), a Giant Rat's Bite on "
        "its own (held from 37, not 38), and a charge term counts only where "
        "facts fixed before any die leave it reachable. Through the "
        "adjudication service a Fighter's Handaxe at a healthy jelly refuses "
        "and a Club at a Bloodied one rolls. Over the published store a held "
        "hit changes nothing and pays no Experience Points, a bounded hit on a "
        "healthy jelly is delivered, and one below 10 Hit Points dies and pays "
        f"nothing. {_SPLIT_OPEN}",
        SPLIT_OCHRE,
    ),
    "black_pudding.black_pudding": (
        f"{HELD}{_SPLIT_RULE} (the rule witnessed on the Ochre Jelly). Here a "
        "Lightning Breath on an unhurt pudding refuses before any die and, "
        "with its Reaction taken, is checked as any save effect; its weapon "
        "hits are held earlier by Corrosive Form, which masks it (the AC1 "
        "split row's Corrosive Form case). "
        f"{_SPLIT_OPEN}",
        SPLIT_PUDDING,
    ),
}
_BURST = (
    f"{HELD}this stat block's Burst of Ingenuity (+2 to a check or save "
    "within 30 feet, its 2/Day typed by C26) is held: in the adjudication "
    "service its own save or Initiative refuses before any die whatever is "
    "named, and another roller's check, contest, forced or "
    "multi-target save, Initiative at combat start or on joining, or a "
    "fall's Relentless Rage save asks auras_in_range when it is unstated "
    "(missing_state), refuses when the sphinx is named, and rolls when stated "
    "empty; a sphinx found story-wide (a nonparticipating bystander or a "
    "present familiar included) answers unless dead, gone or dismissed, kept "
    "from Reactions, its Reaction spent in the Turn's document, or both uses "
    "recorded spent (unrecorded counters hold); its own turn begun earlier "
    "in the Turn reads a regained Reaction, or a down sphinx it may wake, "
    "as able; an attack beside it asks "
    "nothing; a fall reads the map (out of range rolls, coarse placement "
    "asks). The scene marks it check_save_reaction, a spent one too, for the "
    "GameMaster only: in a delivered Turn neither the Writer nor the "
    "player-facing views carry the marker or its id (prompt v50: name it by "
    "range alone; naming never uses or declines; a spent or dead one named "
    "lets each roll run; an unneeded empty list is never refused), and "
    "a delivered check is refused, then delivered once restated or once the "
    "sphinx is spent; the details never name it. A house-ruled sphinx (its "
    "template's certification incompatible) refuses with that certification, "
    "never naming it, on its own save or a check it is named in range of "
    "(both uses spent included), while a roll stated out of range, "
    "or another able sphinx's hold, is unchanged; unrecorded counters still "
    "hold. Open (#231 M1): the +2 is "
    "never executed (no controller decision route); the service has no "
    "re-ask, so a missed list fails the Turn while any able sphinx is in the "
    f"story; the stated list is not checked against the map; {_M4}"
)

#: Each row's m1-evidence omission sentence (imported) and its replacement.
RESTATE: dict[str, list[tuple[str, str]]] = {
    f"monsters.{h}/reactions": [
        (
            prev.LINK[f"monsters.{h}/reactions"][0],
            _own(
                name,
                rolls,
                seen,
                extra,
                {"knight.knight": _DEAD, "marilith.marilith": _DEAD_MARILITH}.get(
                    h, _DEAD_ELSEWHERE
                ),
            ),
        )
    ]
    for h, (name, rolls, seen, _, extra) in _OWN_HOLDERS.items()
}
RESTATE |= {
    "monsters.shield_guardian.shield_guardian/reactions": [
        (
            prev.LINK["monsters.shield_guardian.shield_guardian/reactions"][0],
            _PROTECTION,
        )
    ],
    **{
        f"monsters.{h}/reactions": [(prev.LINK[f"monsters.{h}/reactions"][0], text)]
        for h, (text, _) in _SPLIT.items()
    },
    "monsters.sphinxes.sphinx_of_wonder/reactions": [
        (prev.LINK["monsters.sphinxes.sphinx_of_wonder/reactions"][0], _BURST)
    ],
    # The Orc's m1-evidence residual, now false.
    "character_origins.orc/relentless_endurance": [
        (
            "Open: Temporary Hit Points are not counted (it over-refuses, never "
            "under-refuses); witnessed at the service seam, not through a "
            "delivered Turn.",
            "Open: witnessed at the service seam, not through a delivered Turn. "
            f"{SINCE}Temporary Hit Points absorb the earlier summed bounds "
            "first: a Brown Bear's Bite (19) then Claw (11) on a non-acting Orc "
            "rolls at 15 Hit Points with 20 temporary and refuses before any "
            "die at 10 with 20, and likewise at 26 and 25 with 5.",
        )
    ],
}
#: The m1-evidence creature-Reaction residual on proved attack rows, now
#: false: replaced (exactly once) on every row that carries it.
REACTION_RESTATED = (
    f"{SINCE}a creature's Reaction (#231 M1, AC1 creature_attack_reaction "
    "and split) that can answer an attack roll on it (Parry, Riposte, Whirlwind "
    "of Sand, Redirect Attack, Reflexive Antennae, Deflect Missile) refuses "
    "the attack before any die naming it, Protection refuses a hit on a "
    "wearer it is named beside without naming it, and damage Split could "
    "answer refuses the same way; where the trigger or the holder's state "
    "rules it out, the attack rolls (each holder's Reactions row; delivered "
    "for a mastery Fighter's Club at the Knight). Open: none of them is "
    "executed, so a hit one could not turn is refused too."
)
_DELIVERED_PARRY = (
    HR + "test_an_ordinary_turn_refuses_the_parried_hit_and_rolls_the_uncovered_one",
)
for _ident in prev.REACTION_AFFECTED:
    RESTATE.setdefault(_ident, []).append((prev.REACTION_OPEN, REACTION_RESTATED))

APPENDS = {
    # The profile row: its adapter-level roll stands; the service now holds.
    "monsters.sphinxes.sphinx_of_wonder": (
        f"{SINCE}in the adjudication service its own Initiative at combat "
        "start, on joining a fight, or as a newcomer refuses before any die "
        "while its Burst of Ingenuity can answer (a use left), and rolls with "
        "both uses spent; the adapter-level roll above is unchanged."
    ),
    "classes.barbarian.relentless_rage/relentless_rage": (
        f"{SINCE}a Sphinx of Wonder able to answer within 30 feet on the map "
        "refuses the fall's save before the question (its Burst of "
        "Ingenuity), coarse placement asks, one out of range or with its "
        "Reaction spent in the encounter lets the question come, and the "
        "answer is still rolled once on resume; a record of the Turn that "
        "could give the Reaction back keeps it held (through a delivered Turn, "
        "a Reaction regained before the answer refuses the answer before the "
        "save's die), and with no encounter document none is read spent. "
        "Under a binding that overrides the Reaction rule, a fall whose save "
        "only an in-range (or coarsely placed) sphinx's spent Reaction lets "
        "roll refuses by certification (Slow Fall's existing "
        "slow_fall_reaction set, exactly that rule; also in the service's "
        "check), while one the sphinx does not bear on (off the map, beyond "
        "30 feet, both uses spent, none stored) plays and an able one is held; "
        "a house-ruled sphinx refuses the fall's save by certification only "
        "in range and able."
    ),
}
ADDED: dict[str, tuple[str, ...]] = {
    **{
        f"monsters.{h}/reactions": HIT_COMMON + _routes(h) + extra
        for h, (_, _, _, extra, _) in _OWN_HOLDERS.items()
    },
    "monsters.shield_guardian.shield_guardian/reactions": PROTECTION,
    **{f"monsters.{h}/reactions": tests for h, (_, tests) in _SPLIT.items()},
    "monsters.sphinxes.sphinx_of_wonder/reactions": BURST + GM_CONTRACT + BURST_RULED,
    "monsters.sphinxes.sphinx_of_wonder": BURST_INITIATIVE,
    "classes.barbarian.relentless_rage/relentless_rage": BURST_FALL + FALL_RULED,
    "character_origins.orc/relentless_endurance": ORC_TEMPORARY,
    **{ident: _DELIVERED_PARRY for ident in prev.REACTION_AFFECTED},
}

LINK: dict[str, tuple[str, tuple[str, ...]]] = {
    "monsters.marilith.marilith/traits": (
        f"{PARTIAL}its Reactive trait (one Reaction on every turn of combat) "
        "is read from the Reaction record's turn (taken_in_turn, filled from "
        "the active turn, equal to the logged edge's instance and replayed "
        "alike; a record stored before it names no turn and dumps as stored, "
        "so a sequence paused with a spent Reaction resumes either way, over "
        "the published store, while a recorded turn that really changed "
        "still conflicts before any die): spent in the active "
        "turn, its Opportunity Attack is passed over and a hit on it rolls; "
        "spent on an earlier or unrecorded turn, or holding a Ready an "
        "Opportunity Attack would end, the move refuses before any die or "
        "commit exactly where the attack would be offered (delivered: "
        "PIPELINE_ERROR, nothing offered, no new revisions or edges), and its "
        "Parry stays held; a Blinded or Incapacitated Marilith, or a move "
        "leaving no reach, offers nothing; an ordinary creature's spent "
        "Reaction is passed over, as before; with the Marilith hidden from the "
        "party the delivered refusal's summary names neither its token, the "
        "creature, its trait nor a Reaction. Open (#231 M1): the per-turn "
        "regain is not executed (ADR-015b 15b-42 keeps one spent Reaction "
        "until the taker's next turn, with no exception; an Owner-level "
        "reconciliation), and a GameMaster creature's move past a Marilith "
        "spent on an earlier or unrecorded turn now counts it a provoker, so "
        "the route refuses as for any provoker (spent in the active turn it "
        "is not one; no Opportunity Attack runs on that route); a record "
        "stored with no turn "
        "counts as an unknown turn and refuses (coordination.replay would "
        f"recover it but has no production caller); {_M4}",
        REACTIVE + PROVOKE_MARILITH + (f"{_UNSEEN}[{MARILITH_ID}-True]",),
    ),
    "monsters.hydra.hydra/traits": (
        f"{HELD}this stat block's Reactive Heads (an extra Reaction per head "
        "beyond one, for Opportunity Attacks only; its source line pinned) is "
        "held where it would decide an Opportunity Attack: an unspent Hydra "
        "is offered its one attack (Bite) as ever, and through the Turn takes "
        "it; one whose Reaction is recorded spent (in this, an earlier or an "
        "unrecorded turn), that holds a Ready, or that one move triggers "
        "twice refuses where the attack would be offered (through the Turn, "
        "before any commit), since the record keeps one spent Reaction and no "
        "head count; an Incapacitated Hydra, or a move leaving no reach, "
        "offers nothing; with the guard emptied the spent Hydra is silently "
        "passed over and a double trigger offered (the control); hidden from "
        "the party, the delivered refusal's summary names neither its token, "
        "the creature, its trait nor a Reaction. A GameMaster "
        "creature's move past a spent Hydra counts it a provoker, so the route "
        "refuses as for any provoker. Open (#231 "
        "M1): the extra Reactions are not executed (no head count is "
        f"recorded); {_M4}",
        tuple(
            RE + t
            for t in (
                "test_the_hydra_s_reactive_heads_are_read_from_the_source",
                "test_the_hydra_is_offered_its_one_opportunity_attack_as_ever",
                *(
                    "test_a_spent_hydra_refuses_where_its_attack_would_be_offered"
                    f"[{w}]"
                    for w in ("this_turn", "earlier_turn", "unrecorded_turn")
                ),
                "test_a_hydra_holding_a_ready_or_triggered_twice_refuses",
                "test_a_hydra_that_could_not_react_anyway_is_passed_over",
                "test_with_extra_opportunity_emptied_the_spent_hydra_is_silent",
            )
        )
        + tuple(
            RET
            + f"test_a_hydra_s_attack_is_offered_and_its_spent_reaction_refuses[{s}]"
            for s in ("False", "True")
        )
        + PROVOKE_HYDRA
        + (f"{_UNSEEN}[monsters.hydra.hydra-False]",),
    ),
    "character_creation.multiclassing/multiclassing": (
        f"{PARTIAL}a sheet whose classes record no level order (no "
        "level_history) is asked for it on the sheet instead of failing: a "
        "multiclass view offers nothing the order decides and every other "
        "sheet change asks for it first; the order the player names (a "
        "single class's only order too, then confirmed) is refused when it "
        "contradicts the held class levels or recorded Hit Point evidence, or "
        "rides with picks, and once confirmed survives "
        "reload and is never asked again; two orders of one build give "
        "different grants, Hit Point maxima and ASI style-feat legality. Open: "
        "a recorded order has no player-facing undo; a multiclass sheet with "
        "no order is read in play only through grants' missing_state refusal, "
        "untested through a Turn. Not playable: M1 closes no row.",
        LEVEL_ORDER,
    ),
}

# --- AC1 ------------------------------------------------------------------
#: New AC1 keys linked here (each key's sentence appended to the rows),
#: from m1-reactac's settled catalogue (AC1_CATALOGUE_SHA).
AC1_LINK: dict[str, tuple[str, ...]] = {
    "reactive": ("monsters.marilith.marilith/traits",),
    "reactive_heads": ("monsters.hydra.hydra/traits",),
}
#: New or moved AC1 keys with no row to carry them, and why.
AC1_UNLINKED: dict[str, str] = {}
#: New AC1 controls (comparison-test names, parameter included) and the
#: keys they guard; their IDs join those keys' rows. Read from the
#: comparison file's diff on 23 Dec 2026 (pinned in REVIEWED).
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **{
        f"test_every_member_of_a_reaction_row_is_probed[{k}]": (k,)
        for k in (
            "burst_of_ingenuity",
            "creature_attack_reaction",
            "protective_magic",
            "reactive",
            "reactive_heads",
            "split",
        )
    },
    "test_a_member_left_unprobed_is_reported": ("creature_attack_reaction",),
    "test_bypassing_the_own_hit_reactions_is_reported": (
        "creature_attack_reaction",
        "reactive",
    ),
    "test_bypassing_protection_is_reported": ("creature_attack_reaction",),
    "test_bypassing_reactive_is_reported": ("reactive",),
    "test_bypassing_split_is_reported": ("split",),
    "test_bypassing_burst_is_reported": ("burst_of_ingenuity",),
    "test_bypassing_reactive_heads_is_reported": ("reactive_heads",),
    # The new no-die-before-refusal parameters (m1-reactac).
    **{
        f"test_a_precision_refusal_rolls_no_die[{k}-{i}]": (k,)
        for k, i in (
            *(("creature_attack_reaction", i) for i in (0, 1, 9, 10, 11, 12)),
            ("reactive", 6),
            ("split", 0),
            ("split", 8),
        )
    },
}
#: Keys whose catalogue row must have moved: their code now refuses where
#: the base catalogue records an omission (m1-hit, m1-split, m1-burst).
AC1_EXPECT_MOVED = ("creature_attack_reaction", "split", "burst_of_ingenuity")

# --- detection ------------------------------------------------------------
#: Linked test files modified against BASE or untracked: sha256 of the
#: reviewed content and what it is. A different hash blocks the write.
#: Pinned here only for files read in full or by their whole diff; the
#: peers' new files are pinned at their settled content (see README).
REVIEWED: dict[str, tuple[str, str]] = {
    "tests/pipeline/orchestrator/test_relentless_fall_turn.py": (
        "701cffbffa9670ac782e37f3cf5c09b563edec4908679ef2e224579baa002efd",
        "m1-burst: the fake fall_auras accepts the new optional arguments",
    ),
    "tests/pipeline/orchestrator/test_order_bonus_turn.py": (
        "13bacf6edd7133c33e01b3762ee04df1bfd5204639eb5f400f8d2e4279ff16eb",
        "adapter pin 15b-d20-27 -> -28 (m1-reactcert)",
    ),
    "tests/pipeline/rpg/test_bounded_checks.py": (
        "00f9499cd34ad3491897531e0a9f7a778fe809db72a7987fb0d419224e97ec1a",
        "certificate pins -28 / manifest -20 (m1-reactcert)",
    ),
    "tests/pipeline/rpg/test_c23_certification.py": (
        "874c8b93cdc51947f57885d8297494f5cfade86ebdbe97eb4fb91e4eb9ae0508",
        "m1-reactcert: a check now governs the Reaction rule; a death save "
        "still does not",
    ),
    "tests/pipeline/rpg/test_profile_initiative_evidence.py": (
        "b0f6f0c7296851bc273369d75ddd34bca9d06ee66b11be9c8379ee7ed5bd627d",
        "m1-burst: Burst of Ingenuity's line moves to held_before_any_die "
        "(the service's hold; the adapter-level run unchanged)",
    ),
    "tests/ingestion/mechanical/test_m1_reactive_sequence.py": (
        "30448a2a7454780a3be19d70a41a2985ffeed121e2900aca7d7d3a2c49892a39",
        "m1-reactive: the legacy record dumps as stored; a paused sequence "
        "resumes; a changed turn conflicts (read in full)",
    ),
    # Settled peer files, each read in full on 23 Dec 2026.
    "tests/pipeline/rpg/test_m1_hit_reactions.py": (
        "3d41210ad40722821016d079ac0ff1cda3d473628be37513fe873d0b8f30f8f3",
        "m1-hit: the attack-roll Reactions and Protection",
    ),
    "tests/pipeline/rpg/test_m1_split.py": (
        "fbd4aff2e3417f2de36d0ae7941a5e982f32ee4c886f13dbfb058637430325ea",
        "m1-split: Split and the Orc's Temporary Hit Points",
    ),
    "tests/ingestion/mechanical/test_split_on_published_release.py": (
        "b44a19005d49eee37189e33203a1344733bd3ac419f40bec51de720faf0dc269",
        "m1-split: the published-store jelly cases",
    ),
    "tests/pipeline/rpg/test_m1_reactive.py": (
        "c84458b3538e2b466c83d025a952a08439a07b30e34ff49227168a06c22f2e18",
        "m1-reactive: Reactive and Reactive Heads at the yard",
    ),
    "tests/pipeline/orchestrator/test_m1_reactive_turn.py": (
        "ee37fc7b3fea66f0f356ad04441f68e076d548524a73d32342500a7e2c03f385",
        "m1-reactive: through the Turn, hidden presentation included",
    ),
    "tests/pipeline/rpg/test_m1_creature_provokers.py": (
        "90b17583b1cb6f063208a241d6e9ee306ddce85650ae0e25ad2579b001197762",
        "creature_moves provokers (spent Marilith and Hydra)",
    ),
    "tests/pipeline/rpg/test_burst_of_ingenuity.py": (
        "368ce44ca9654d74b82daf4967261e8d705fbe5054eca27914cd5cb702c92b7d",
        "m1-burst: the service holds",
    ),
    "tests/pipeline/orchestrator/test_burst_of_ingenuity_turn.py": (
        "6f2b9ef21fb88e25869771ea14b15f9d006032af1aa7a52da5cce5c49e30447c",
        "m1-burst: through the Turn",
    ),
    "tests/pipeline/rpg/test_m1_burst_overrides.py": (
        "7f5c938432c2b5f4ba2018215257ea2e6be5032739bc84d076c3c37d8f7f8e21",
        "m1-reactcert residuals 1 and 2: Burst under overridden authority",
    ),
    "tests/pipeline/rpg/test_m1_gm_contract.py": (
        "1e0c0fe7318b9f61a550da6abf78473c00813903c2cdb87a759555a82ce885b5",
        "m1-contract: scene marker, prompt v50 and tool text",
    ),
    "tests/pipeline/orchestrator/test_m1_gm_contract_turn.py": (
        "cba25d468d376dbfa2dd95e5f3d449404333797f771e516a4e125acb8433d7c1",
        "m1-contract: the GameMaster alone sees the marker",
    ),
    "tests/services/dnd5e_state/test_m1_multiclass_level_order.py": (
        "52f4c0a106fb5b2c81d6a25ff44913ff54fad5c99a1c4cc573d07ef1b261c34e",
        "m1-more: the legacy multiclass level order",
    ),
    "tests/pipeline/rpg/test_ac1_contributor_comparison.py": (
        "78dc435e2b12b00c878f4f090da4b7586b74a1631ba07025fb15d7b1ac281518",
        "m1-reactac: Reaction probes, membership and bypass controls (diff)",
    ),
}
#: The AC1 catalogue the notes rest on (m1-reactac's settled hash, its diff
#: read on 23 Dec 2026).
AC1_CATALOGUE_SHA: str | None = (
    "0143906e2f8b34755868dee68253cb1ab2371bd00e2d70a7d8564b6a5df998c1"
)
#: Untracked test files no row links, and why.
UNLINKED_FILES: dict[str, str] = {
    "tests/pipeline/rpg/test_m1_reactcert_certification.py": (
        "the cert peer's certification tests; gate evidence, not row evidence"
    ),
}
#: Collected nodes in new files (or new test functions in modified linked
#: files) that no row links, and why.
UNLINKED_NODES: dict[str, str] = {}
