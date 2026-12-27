"""Reviewed data for the M1 owner-play-and-legality refresh (CRD Issue 15d,
#231). Data only; ``refresh.py`` applies it and refuses on drift.

``BASE`` (``08caa06a``, the #265 merge) holds the m1-integrated-review-inv
batch (``../m1-integrated-review-inv/intinv.py``): adapter ``15b-d20-32``,
manifest ``15b-manifest-24``, release C27. Nothing closes and no disposition
moves.

This batch's runtime changes (``open_maximum``; ``grants``' Repeatable rule
and when a feat's minimum is met) move the adapter, which is the integration
session's (``capability.py``): ``HEADER_CHANGE`` names that move, and the
self-test fails if the code moves again. m1-profiles' tag reads the code's
adapter, so its plan restates the 336 profile notes' tag with it.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: m1-integrated-review-inv's data: what ``BASE`` holds. The chain's AC1 step
#: reads ``BASE``'s controls as ``d.cd.AC1_CONTROLS``.
iv = _load(
    "m1_integrated_review_inv_data_prev",
    _HERE.parent / "m1-integrated-review-inv" / "intinv.py",
)
cd = iv
_once = iv._once  # noqa: SLF001

BASE = "08caa06a"

# --- the version move (integration-owned) ------------------------------------
#: ``capability.ADAPTER_VERSION`` as the integration session moved it (its
#: ``-33`` comment, 26 Dec, working tree): the runtime changed, no fact,
#: operation, pin, exclusion or description did, so the manifest stays.
HEADER_CHANGE: dict[str, tuple[str, str]] = {
    "adapter_version": (iv.ADAPTER, "15b-d20-33"),
}
#: BASE's Initiative line, unmoved (the chain's ``record`` needs it held once).
EXCLUSION_CHANGE = (iv.EXCLUSION_CHANGE[1], iv.EXCLUSION_CHANGE[1])
GENERATED_MOVED: dict[str, tuple[str, str]] = {}
INPUTS_GAINED: dict[str, tuple[str, ...]] = {}

ADAPTER = HEADER_CHANGE.get("adapter_version", ("", iv.ADAPTER))[1]
SINCE = f"Since the M1 owner play and legality, adapter {ADAPTER}: "
_NOT = " Not playable: M1 closes no row."

# --- test files ---------------------------------------------------------------
_O, _R, _S = "tests/pipeline/orchestrator/", "tests/pipeline/rpg/", "tests/services/"
_M = "tests/ingestion/mechanical/"
OM = _R + "test_m1_open_maximum.py::"
OMS = _S + "dnd5e_state/test_m1_open_maximum_sheet.py::"
OMT = _O + "test_m1_open_maximum_turn.py::"
OMC = _R + "test_m1_open_maximum_caps.py::"
OIP = _R + "test_m1_open_increase_projection.py::"
OICT = _O + "test_m1_open_increase_cap_turn.py::"
FBD = _O + "test_m1_fall_beside_damage_turn.py::"
FCR = _S + "dnd5e_state/test_m1_feat_combined_repair.py::"
DOA = _S + "dnd5e_state/test_m1_duplicate_origin_feat_advance.py::"
OMR = _R + "test_m1_open_maximum_responses.py::"
DBR = _R + "test_m1_damage_bound_responses.py::"
FPO = _S + "dnd5e_state/test_m1_feat_prerequisite_order.py::"
FPT = _O + "test_m1_feat_prerequisite_turn.py::"
DGT = _O + "test_m1_delivered_gap_turns.py::"
BC = _R + "test_bounded_checks.py::"
OWNER = _M + "test_m1_owner_play.py"


def _each(prefix: str, test: str, params: tuple[str, ...]) -> tuple[str, ...]:
    return iv._each(prefix, test, params)  # type: ignore[no-any-return]  # noqa: SLF001


# --- a feat's minimum, judged when it is taken (feats.md:13) ------------------
PREREQUISITE = (
    *(
        FPO + t
        for t in (
            "test_an_earlier_background_increase_qualifies_grappler",
            "test_grapplers_own_increase_never_qualifies_it",
            "test_an_open_background_increase_is_chosen_before_grappler_is_judged",
            "test_another_feats_open_increase_is_not_asked_first",
            "test_an_invalid_origin_increase_qualifies_nothing",
            "test_another_feats_increase_leaves_the_order_unestablished",
            "test_an_unestablished_order_is_held_at_setup_and_on_the_sheet",
            "test_setup_refuses_the_illegal_grappler_and_keeps_the_legal_one",
            "test_the_sheet_removes_the_illegal_grappler_with_its_increase",
        )
    ),
    FPT + "test_grappler_qualified_by_the_background_increase_plays",
    *_each(
        FPT,
        "test_an_unqualified_grappler_refuses_before_any_die",
        ("illegal", "unestablished"),
    ),
)
_PREREQUISITE = (
    f"Partial on the M1 owner play and legality (grants), adapter {ADAPTER}: a "
    "feat's ability minimum must be met when the feat is taken (feats.md:13), "
    "so its own increase never qualifies it, and origin increases, which come "
    "at creation (character-creation.md:162), precede a feat whose minimum "
    "level is above 1. Grappler (Level 4+, Strength or Dexterity 13+; "
    "feats.md:71) qualified by the Soldier's earlier +2 Dexterity is legal, is "
    "offered by the Ability Score Improvement, and plays a delivered check. Met "
    "only by its own +1, it is illegal and never offered: setup names it (and "
    "the increase resting on it) inconsistent while the qualified build is "
    "clean, the sheet view offers its removal, which takes it and its +1 "
    "across a reload and offers the Improvement's feat again, and a delivered "
    "check refuses before any die, nothing written. Met only if a background "
    "increase still to choose is chosen, that choice is asked, not a removal; "
    "where no pick can reach the minimum, it is illegal. An invalid origin "
    "increase qualifies nothing. Met only by another feat's increase, recorded "
    "or still open, the sheet records no order between the two, so it is "
    "refused as not established, never removed (setup and the sheet view name "
    "the unrecorded order, offering no removal), and a delivered check refuses "
    "before any die (shown, named; hidden, its kind only). Open, for later "
    "work: that order (the Level 4+ chronology); "
    f"a prerequisite naming a feature still refuses as unsupported.{_NOT}"
)

# --- Repeatable (feats.md:17) -------------------------------------------------
REPEATABLE = (
    *(
        FPO + t
        for t in (
            "test_only_the_srds_repeatable_feats_have_a_repeatable_subsection",
            "test_a_feat_without_a_repeatable_subsection_held_twice_is_illegal",
            "test_magic_initiate_twice_stays_not_established",
        )
    ),
    FPO + "test_setup_refuses_the_illegal_grappler_and_keeps_the_legal_one",
    BC + "test_a_feat_without_typed_repeatability_cannot_be_counted_twice",
    DOA + "test_the_legal_soldier_fighter_gains_level_2",
    DOA + "test_a_duplicate_origin_feat_blocks_the_level_until_the_offered_removal",
)
_REPEATABLE = (
    f"Partial on the M1 owner play and legality (grants), adapter {ADAPTER}: a "
    "feat is taken once unless its description has a Repeatable subsection "
    "(feats.md:17). On C27 exactly Ability Score Improvement, Magic Initiate "
    "and Skilled have one (feats.md:43, :57, :67). The Soldier's Savage "
    "Attacker taken again through an Ability Score Improvement is an invalid "
    "selection: setup names it inconsistent, and only the Improvement's copy "
    "is offered for removal (a repair would add the background's back), "
    "leaving the sheet clean; Grappler held twice is refused by name. A "
    "Soldier Fighter 1 at 300 XP holding Savage Attacker twice gains no "
    "level: the review and the refused advance name the Repeatable guard, "
    "nothing is written, the sheet offers removing only the second copy, and "
    "after that repair the level is gained across a reload (without the copy, "
    "it is gained at once). Magic "
    'Initiate held twice stays not established, because its "different '
    'spell list each time" (feats.md:43) is untyped: neither legal nor '
    f"removed. Open: that condition.{_NOT}"
)

# --- the maximum an open increase may raise (character-creation.md:810) -------
OPEN_MAXIMUM = (
    OM + "test_the_rise_is_one_per_level_when_constitution_can_move_its_modifier",
    *_each(
        OM,
        "test_damage_that_can_kill_by_the_maximum_refuses_before_any_die",
        (
            "7-0-14-True",
            "7-0-13-False",
            "7-1-14-False",
            "0-0-7-True",
            "0-0-6-False",
            "7-0-None-True",
        ),
    ),
    OM + "test_an_attack_that_kills_at_zero_does_not_read_the_maximum",
    OM + "test_the_resolution_backstop_refuses_a_death_by_the_maximum",
    *_each(
        OM,
        "test_a_bloodied_read_refuses_only_where_the_raised_maximum_changes_it",
        ("4-True", "3-False", "5-False"),
    ),
    OM + "test_a_missing_hit_points_read_refuses_only_at_the_stored_maximum",
    OM + "test_a_long_rest_asks_for_the_choice_its_full_restoration_turns_on",
    OM + "test_the_stored_maximum_is_never_replaced",
    OM + "test_a_later_damaging_operation_of_the_turn_is_held",
    *(
        OMS + t
        for t in (
            "test_a_maximum_the_constitution_pick_makes_right_is_not_lowered_first",
            "test_the_api_seam_offers_the_choice_and_records_it",
            "test_another_pick_lowers_the_maximum_as_its_build_states",
            "test_the_constitution_pick_raises_the_maximum_and_not_current_hit_points",
            "test_a_reduction_the_pick_may_survive_is_not_held_for_a_death_ruling",
            "test_a_reduction_no_pick_survives_is_held_as_before",
            "test_control_a_recorded_increase_is_repaired_as_before",
            "test_an_unreadable_constitution_still_lets_the_feat_removal_through",
        )
    ),
    *(
        OMT + t
        for t in (
            "test_the_legacy_sheet_is_as_described",
            "test_a_bite_that_could_kill_by_the_maximum_refuses_before_any_die",
            "test_a_bite_that_cannot_kill_delivers_on_the_stored_maximum",
            "test_bypassed_the_understated_maximum_kills",
            "test_the_sheet_pick_raises_the_maximum_and_the_bite_resolves_on_it",
        )
    ),
)
#: Each open increase read below its typed cap (feats.md:65, :117), through
#: the shared projection (projection31), in the guard and in the rise.
CAPS = (
    *(
        OIP + t
        for t in (
            "test_reach_applies_each_cap_in_the_order_that_maximises",
            "test_reach_is_unknown_for_an_untyped_pattern_or_cap",
            "test_can_raise_reads_the_cap",
            "test_the_projection_is_typed_from_the_source_and_matches_the_sheet_choice",
            "test_an_open_improvement_capped_at_20_cannot_raise_20_constitution",
            "test_an_open_epic_boon_to_30_can_raise_20_constitution",
            "test_an_unheld_or_recorded_increase_is_not_projected",
        )
    ),
    *_each(
        OICT,
        "test_a_constitution_check_reads_the_open_increases_cap",
        ("improvement-capped", "boon-to-30"),
    ),
    *_each(
        OMC,
        "test_the_rise_reads_each_typed_cap",
        tuple(
            f"{score}-feats{i}-{steps}"
            for i, (score, steps) in enumerate(
                ((20, 0), (19, 1), (21, 0), (20, 0), (21, 1), (30, 0), (20, 0), (21, 1))
            )
        ),
    ),
    *(
        OMC + t
        for t in (
            "test_no_open_increase_to_constitution_is_no_rise",
            "test_an_unrecorded_duplicate_boon_is_projected_never_narrower",
            "test_an_over_taken_feat_makes_the_rise_unknown_not_an_error",
            "test_an_unknown_rise_holds_damage_by_name_never_an_assertion",
            "test_a_capped_increase_does_not_hold_damage",
        )
    ),
)
#: combined31: one repair removing a feat selection and picking a kept one's
#: increase (hp31 hold 11).
COMBINED = tuple(
    FCR + t
    for t in (
        "test_pure_edit_carries_the_pick_to_the_kept_selection",
        "test_removal_with_the_constitution_pick_keeps_current_hit_points",
        "test_reversed_order_removes_the_later_selection",
        "test_a_pick_on_the_removed_selection_is_refused_with_nothing_written",
        "test_a_removed_selections_key_equal_to_a_survivors_offer_is_refused",
        "test_a_post_removal_key_is_never_moved_onto_another_selection",
        "test_without_removals_picks_are_judged_as_before",
    )
)
_OPEN_MAXIMUM = (
    f"{SINCE}while an increase the sheet does not record may raise "
    "Constitution, the stored maximum (never replaced) is the least the "
    "maximum can be (character-creation.md:810). An outcome that differs "
    "within that range refuses before any die, naming the choice: damage that "
    "could kill by the maximum (playing-the-game.md:1219, :1239), a Bloodied "
    "read (rules-glossary.md:269), a missing-Hit-Points read at the stored "
    "maximum, and a Long Rest's full restoration (rules-glossary.md:1035). "
    "Damage that cannot reach it, a read the range cannot change, an attack "
    "that kills at 0, and the same sheet with the increase recorded play. On "
    "the sheet (production repair, across a reload) the view names the choice "
    "and offers it; a legacy maximum of 8 that a Constitution pick makes "
    "right is not lowered before the choice (that pick keeps it, another "
    "lowers it to the 7 its build states); 7 is raised to 8 by the pick with "
    "current Hit Points unchanged; a reduction the pick may survive is not "
    "held for the GameMaster's death ruling before the choice, one no pick "
    "survives is held as before; recorded, it is repaired as before, with no "
    "choice asked. On a delivered Turn (the wolf's Bite against a legacy Sage "
    "Wizard 3, stored 11, may be 14) a Bite that could kill refuses before any "
    "die, shown (naming the choice) and hidden (its kind only), nothing written; "
    "one that cannot kill delivers; bypassed, a Critical Bite kills on the "
    "understated 11; after the sheet's Constitution pick (11 to 14, current "
    "unchanged) the same Bite leaves the character dying, not dead. Each open "
    "increase counts only below its typed cap (an Improvement to 20, "
    "feats.md:65; an Epic Boon to 30, feats.md:117), lowest cap first: at "
    "Constitution 20 an open Improvement neither raises the maximum nor holds "
    "a delivered Constitution check, while an open Epic Boon refuses that "
    "check before any die naming the choice, nothing written. A sheet whose "
    "Constitution cannot be read (an over-taken feat) has an unknown rise: "
    "damage that could reach its maximum refuses by name, damage that cannot "
    "plays, and the sheet still offers the feat removal: alone it repairs to "
    "the stated maximum as before, after which the Constitution pick raises "
    "it and the sheet is legal; in one request with the kept selection's "
    "Constitution pick, the pick is carried to that selection's increase "
    "under the id the post-removal sheet offers and current Hit Points are "
    "kept (removal alone clamps them). A pick on the removed selection, or a "
    "feat increase key the sheet did not offer, is refused with nothing "
    "written, never moved onto another selection; with no removal, picks are "
    "judged as before. The death bound is what the target can take after "
    "each type's response, every type of a mix judged with the whole bound: "
    "a Dwarf at 7 of 7 resisting Poison plays 14, 15 and 27 (7 and 13 taken) "
    "and refuses 28, 29 or an unknown bound; Piercing 14 beside it refuses, "
    "so the mix does; at 0, 13 plays and 14 refuses; Immunity bounds nothing "
    "and Vulnerability doubles (7 refuses, 6 plays); recorded, nothing is "
    "held. Open: the Bloodied, missing-Hit-Points and Long Rest refusals and "
    "the resisted bound are witnessed at the seam only; a second damaging "
    "operation of one Turn waits for a later turn whatever its size; an "
    "unrecorded duplicate is projected twice (never narrower than the legal "
    "sheet; the duplicate is sheet legality's to refuse)."
)
#: resistance31: the open maximum's bound after the target's response.
RESPONSES = (
    OMR + "test_the_dwarf_resists_poison_through_its_grant",
    *_each(
        OMR,
        "test_resisted_poison_is_bounded_by_what_can_be_taken",
        ("14-False", "15-False", "27-False", "28-True", "29-True", "None-True"),
    ),
    OMR + "test_mixed_types_are_not_under_bounded",
    *_each(
        OMR,
        "test_at_zero_hit_points_the_halved_bound_is_judged",
        ("13-False", "14-True"),
    ),
    *_each(
        OMR,
        "test_immunity_and_vulnerability",
        ("immunity-100-False", "vulnerability-6-False", "vulnerability-7-True"),
    ),
    OMR + "test_control_a_recorded_increase_is_not_held",
)
_MAXIMUM_WAS = _once(
    iv._SHEET_RESTATE[  # noqa: SLF001
        f"{iv._CC}create_your_character/adjust_scores"  # noqa: SLF001
    ][0][1],
    "; a stored maximum reads low while an open increase may raise Constitution.",
)
_MAXIMUM_NOW = (
    "; the Hit Point maximum such an increase may raise is guarded on a "
    "delivered Turn and on the sheet (level_advancement/ability_modifiers)."
)

# --- delivered witnesses for two seam-only proofs ----------------------------
DOORS = (
    *_each(
        DGT,
        "test_the_shut_gate_is_delivered_once_and_the_resume_reads_it",
        ("keep_going-G8-open", "stop-E8-closed"),
    ),
    *(
        DGT + t
        for t in (
            "test_a_failed_announce_turn_takes_no_reaction_and_its_retry_takes_one",
            "test_a_failed_narration_rolls_back_and_the_retry_spends_nothing_again",
            "test_a_resume_that_lost_the_checkpoint_refuses_rather_than_spend_again",
            "test_a_declined_door_asks_nothing_and_the_ready_holds",
        )
    ),
)
_DOOR_WAS = _once(
    iv._DOOR_NOTE, "Open: no delivered Turn witnesses it, and the"
)  # noqa: SLF001
_DOOR_NOW = "Open: the"
_DOORS = (
    f"{SINCE}the same door is delivered on ordinary Turns through the real "
    "adjudication pass and sequence service. The announce Turn delivers the "
    "shut gate with the goblin's one Reaction and asks whether Kael keeps "
    "going; the resume reads the answer. A failed announce Turn takes no "
    "Reaction and its retry takes one. A failed narration rolls back and its "
    "retry spends nothing again. A resume that lost its checkpoint refuses "
    "rather than spend again (the controlled negative). A declined door asks "
    "nothing and the Ready holds."
)
MULTIATTACK = (
    *_each(
        DGT,
        "test_a_multiattack_that_only_together_could_drop_her_refuses_before_any_die",
        ("below-the-sum", "exactly-the-sum"),
    ),
    *_each(
        DGT,
        "test_attacks_whose_sum_cannot_drop_her_deliver_and_persist",
        ("bite-alone", "claw-alone", "one-past-the-sum", "well-past-the-sum"),
    ),
)
_MULTIATTACK = (
    f"{SINCE}the bound across a Multiattack is delivered: a Brown Bear's Bite "
    "and Claw on Grisha, who is not acting, can drop her only together, so the "
    "Turn refuses before any die with nothing written; alone, or with her Hit "
    "Points past their sum, they deliver and persist."
)
#: falls31: a fall beside damage to the mover in one Turn (hp31 #8).
FALL = tuple(
    FBD + t
    for t in (
        "test_a_bite_on_the_mover_after_its_fall_refuses_before_the_bites_dice",
        "test_without_the_flag_the_delivery_refused_only_after_the_bites_dice",
        "test_the_wolfs_turn_without_damage_to_the_mover_lands_the_fall",
        "test_the_same_bite_with_no_fall_is_delivered",
    )
)
_FALL = (
    f"{SINCE}a fall beside an operation that can change the mover's Hit "
    "Points in one Turn is refused before that operation's dice: walking into "
    "the hidden 10-foot pit while the wolf's turn Bites the mover draws only "
    "the fall's die, writes nothing and names the Bite, not the mover's id; "
    "untold that the move fell (the controlled negative) the Bite's dice are "
    "drawn and the delivery refuses after them, still applying nothing; the "
    "fall beside the wolf's turn edges alone, and the Bite with no fall, "
    "deliver. Open: the fall's own die is drawn before the GameMaster's "
    "operations are proposed, so a refused Turn's retry rolls it again; a "
    "turn edge or the mover's own attack that changes its Hit Points is still "
    "refused only after the dice."
)
_FALLING = "glossary.falling/fall_damage"
_ORC = "character_origins.orc/relentless_endurance"

# --- resistance31: drop bounds after the target's response (PR #266) ---------
ORC_RESPONSES = (
    DBR + "test_the_raging_orc_resists_bludgeoning_not_fire",
    *_each(
        DBR,
        "test_an_orcs_drop_is_judged_on_what_it_can_take",
        (
            "bludgeoning-9-False",
            "bludgeoning-10-True",
            "bludgeoning-11-True",
            "bludgeoning-None-True",
            "fire-9-True",
        ),
    ),
    *_each(
        DBR,
        "test_an_orcs_vulnerability_doubles_and_immunity_bounds_nothing",
        ("vulnerability-2-False", "vulnerability-3-True", "immunity-100-False"),
    ),
    *_each(
        DBR,
        "test_an_orcs_turn_sums_the_bounds_it_can_take",
        ("12-True-True", "11-True-False", "12-False-False"),
    ),
)
_ORC_RESPONSES = (
    " The bound is what the Orc can take after each type's response: a raging "
    "Orc Barbarian 3 at 5 resisting Bludgeoning lets 9 through (4 taken) and "
    "refuses 10, 11 or an unknown bound, while Fire 9 refuses; Vulnerability "
    "doubles and Immunity bounds nothing. A Turn's sum is of the taken bounds: "
    "a Club then a Bite on an Orc Wizard resisting both rolls at 12 and "
    "refuses at 11, and unresisted refuses at 12, before any die (a raging "
    "Orc's second hit in a Turn is held first, a separate conservative hold)."
)
GIFT = "classes.warlock.eldritch_invocation_options.gift_of_the_protectors/" + (
    "gift_of_the_protectors"
)
GIFT_RESPONSES = _each(
    DBR,
    "test_gift_of_the_protectors_is_judged_on_what_its_holder_can_take",
    ("poison-11-False", "poison-12-True", "cold-6-True", "cold-5-False"),
)
_GIFT = (
    f"{SINCE}the drop is judged on what the holder can take after each type's "
    "response: a Dwarf Warlock at 6 resisting Poison lets Poison 11 through "
    "(5 taken) and refuses 12; unresisted Cold refuses 6 and lets 5 through."
)
BLESSING = "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing"
BLESSING_RESPONSES = (
    DBR + "test_a_resisted_club_that_cannot_drop_needs_no_enemy_fact",
    DBR + "test_the_blessings_bound_takes_the_largest_type_and_doubles_a_chosen_one",
)
_BLESSING = (
    f"{SINCE}whether the damage can drop is judged after the target's "
    "response, the largest over the types dealt, a type chosen at use "
    "doubled: a Club on an Awakened Tree resisting Bludgeoning at half its "
    "bound plus 1 resolves without the enemy fact, and at half the fact is "
    "asked before any die; with Fire (Vulnerable), a chosen type or an "
    "unknown bound it may drop."
)
_CC, _CO = iv._CC, iv._CO  # noqa: SLF001

# --- assembled ----------------------------------------------------------------
LINK: dict[str, tuple[str, tuple[str, ...]]] = {
    "feats.feat_descriptions/prerequisite": (_PREREQUISITE, PREREQUISITE),
    "feats.feat_descriptions/repeatable": (_REPEATABLE, REPEATABLE),
}
RESTATE: dict[str, list[tuple[str, str]]] = {
    f"{_CC}create_your_character/adjust_scores": [(_MAXIMUM_WAS, _MAXIMUM_NOW)],
    "glossary.ready/readied_reaction": [(_DOOR_WAS, _DOOR_NOW)],
}
APPENDS: dict[str, str] = {
    f"{_CC}level_advancement/ability_modifiers": _OPEN_MAXIMUM,
    "glossary.ready/readied_reaction": _DOORS,
    _ORC: _MULTIATTACK + _ORC_RESPONSES,
    _FALLING: _FALL,
    GIFT: _GIFT,
    BLESSING: _BLESSING,
}
ADDED: dict[str, tuple[str, ...]] = {
    f"{_CC}level_advancement/ability_modifiers": (
        *OPEN_MAXIMUM,
        *CAPS,
        *COMBINED,
        *RESPONSES,
    ),
    "glossary.ready/readied_reaction": DOORS,
    _ORC: (*MULTIATTACK, *ORC_RESPONSES),
    _FALLING: FALL,
    GIFT: GIFT_RESPONSES,
    BLESSING: BLESSING_RESPONSES,
}
#: Base-linked IDs that no longer collect, and why.
RETIRED: dict[str, str] = {}
#: Not yet settled by their lane; each blocks every write until removed.
DRAFTS: tuple[str, ...] = ()

# --- AC1 ----------------------------------------------------------------------
AC1_LINK: dict[str, tuple[str, ...]] = {}
AC1_UNLINKED: dict[str, str] = {}
#: ``BASE``'s controls, plus night_spirit's open-maximum control (its case
#: [9], #231 M1 AC2), added by the AC1 lane (integration) on 26 Dec.
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **iv.AC1_CONTROLS,
    "test_bypassing_the_open_maximum_guard_is_reported": ("night_spirit",),
}
AC1_EXPECT_MOVED: tuple[str, ...] = ()
#: How the AC1 catalogue was reviewed (pinned at the reviewed commit, so a
#: later edit is detected): its whole diff against BASE read (26-27 Dec).
AC1_CATALOGUE_REVIEWED: str | None = (
    "one key moved, carried by the chain's AC1 step (no row's sentence or IDs "
    "move): night_spirit gains cases [9] (a most of 28, 14 after Resistance, "
    "on 7 of 7 refuses naming the Boon, open_maximum) and [10] (recorded, it "
    "executes); case [8] states its most (6) and still takes Resistance; "
    "case [7] refuses through open_increases only (its 14 takes 7 in Dim "
    "Light and cannot reach the maximum); the guard text says so. Each "
    "control is independent: the open-increase bypass reports only [7], the "
    "open-maximum bypass only [9]"
)

# --- detection ----------------------------------------------------------------
_DIFF = "whole diff against BASE read"
_NEW = (
    "new file, each test this data links read against its note (26 Dec; the "
    "bodies at the reviewed commit)"
)
_PIN = _DIFF + " (the version pin -32 -> -33 only)"
REVIEWED_FILES: dict[str, str] = {
    _R
    + "test_bounded_checks.py": _DIFF
    + " (the version pin -32 -> -33; the Grappler-twice case is now an invalid"
    " selection naming feats.md's Repeatable rule: docstring and two asserts)",
    _O + "test_order_bonus_turn.py": _PIN,
    _R
    + "test_ac1_contributor_comparison.py": _DIFF
    + " (independent controls: the open-increase bypass reports only [7],"
    " leaving open_maximum in place; a new open-maximum control reports only"
    " [9])",
    _R + "test_item_creature_binding.py": _PIN,
    _M
    + "test_m1_playtest_on_published_release.py": _DIFF
    + " (one docstring line: the certified release is C27 as of #265)",
    OWNER: _DIFF
    + " (four answers for the runner's steps 13-15: the Sage's off-list and"
    " Constitution increases, the seeded open increase and its sheet pick;"
    " asserts Ilse's HP 8/8 after the restart, no C25 label and the"
    " open-increase refusal text; its one linked node and row claim"
    " unchanged)",
    _O
    + "test_m1_heavy_armor_open_increase.py": _DIFF
    + " (fixtures store the level-1 maximum their class and recorded"
    " Constitution state, 12 and 13, so no Scimitar hit, at most 22, can reach"
    " it and the witnesses stay armor witnesses; node ids and the armor30 note"
    " unchanged)",
    **{
        p.partition("::")[0]: _NEW
        for p in (OM, OMS, OMT, OMC, OIP, OICT, FPO, FPT, FBD, FCR, DOA, DGT)
    },
    **{p.partition("::")[0]: _NEW for p in (OMR, DBR)},
}
UNLINKED_FILES: dict[str, str] = {}
_CHARGE = (
    "AC6 visibility of a contradicted charge's refusal (disclosure), not row "
    "evidence: no row claims the Gore charge's text; as iv's disclosure files"
)
UNLINKED_NODES: dict[str, str] = {
    DGT
    + "test_an_unseen_charge_the_map_contradicts_tells_the_party_nothing_of_it": (
        _CHARGE
    ),
    **{
        n: _CHARGE
        for n in _each(
            DGT,
            "test_the_same_charge_left_to_the_map_or_stated_rightly_is_delivered",
            ("stated0", "stated1"),
        )
    },
    **{
        n: (
            "Death Burst's drop bound after the holder's response (resistance31):"
            " no row claims Death Burst today (the Balor and Magma Mephit trait"
            " rows cite none of it), so it is not linked; for the owner"
        )
        for n in _each(
            DBR,
            "test_death_burst_is_judged_on_what_its_holder_can_take",
            (
                "balor.balor-cold-19-False",
                "balor.balor-cold-20-True",
                "balor.balor-piercing-10-True",
                "balor.balor-fire-500-False",
                "mephits.magma_mephit-cold-5-True",
                "mephits.magma_mephit-cold-4-False",
            ),
        )
    },
    DBR
    + "test_the_hydra_and_the_troll_type_no_response_to_narrow": (
        "asserts the Hydra and Troll type no damage response, so Multiple Heads"
        " and Loathsome Limbs keep the bound their rows already cite: no row"
        " claim changes"
    ),
}
