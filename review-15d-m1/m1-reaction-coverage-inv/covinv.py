"""Reviewed data for the C27 Reaction-coverage refresh (CRD Issue 15d, #231).
Data only; ``refresh.py`` applies it and refuses on drift.

``BASE`` (``fa3aab04``, the #263 merge) holds the m1-reaction-resolution-inv
batch (``../m1-reaction-resolution-inv/resinv.py``): every sentence replaced
here is taken from that module by import, not by copy. The release stays
C27; only the adapter and manifest versions, one exclusion line and two
unproved rows' certificate inputs move (verified against the regenerated
membership on 25 Dec 2026). Nothing closes and no disposition moves.

Reviewed test sources are pinned by their git blob id (``git hash-object``,
what ``git ls-tree`` shows for the file once committed), not by a second
sha256 copy: the commit that carries this batch is the immutable reference,
and ``refresh.py`` checks every pin against the file before any write.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: m1-reaction-resolution-inv's data: what ``BASE`` holds. The chain's AC1
#: step reads ``BASE``'s controls as ``d.cd.AC1_CONTROLS``.
rv = _load(
    "m1_reaction_resolution_inv_data_prev",
    Path(__file__).resolve().parents[1] / "m1-reaction-resolution-inv" / "resinv.py",
)
cd, rd = rv, rv.rd

BASE = "fa3aab04"
#: The only header moves accepted (``capability.MANIFEST_VERSION`` /
#: ``ADAPTER_VERSION``), verified against the regenerated membership.
HEADER_CHANGE = {
    "adapter_version": ("15b-d20-30", "15b-d20-31"),
    "manifest_version": ("15b-manifest-22", "15b-manifest-23"),
}
#: ``capability.EXCLUSIONS``' Reactions line: ``BASE``'s, then as
#: regenerated (Burst of Ingenuity lifted on the initiative operation, first
#: aid and a turn start's death save; a fall's save stays held).
EXCLUSION_CHANGE = (
    rv.EXCLUSION_CHANGE[1],
    "Reactions other than Opportunity Attacks and the Sojourner's Ready on a "
    "GameMaster creature's move (a GameMaster creature's Ready, readied spells, "
    "movement and other responses, spell Reactions, feature Reactions other "
    "than Berserker Retaliation and Slow Fall, and creature Reactions other "
    "than Parry chosen by the GameMaster against a melee attack roll that "
    "hits, Burst of Ingenuity on a check (first aid's and the initiative "
    "operation's among them), a contest, an Initiative roll at a start or "
    "join, a turn start's death save or a creature's save effect, each holder "
    "in range asked in turn, and a Marilith's Reactive, each where the bound "
    "release types it; Slow Fall where the Turn's other records take the "
    "mover's Reaction; Burst of Ingenuity on a fall's save; Burst of "
    "Ingenuity chosen by the GameMaster in a Turn whose move triggers a "
    "Reaction), and acting after an interrupted move in the same Turn",
)
#: No digest moves: the release is unchanged.
GENERATED_MOVED: dict[str, tuple[str, str]] = {}
_ANSWERING = ("begin_turn", "death_saving_throw", "initiative", "stabilize")
#: Unproved rows whose certificate inputs gain the four new answering
#: operations (``_REACTION_ANSWER`` governed by ``_ANSWERING_OPERATIONS``).
INPUTS_GAINED: dict[str, tuple[str, ...]] = {
    "play.actions/reaction_timing": _ANSWERING,
    "glossary.ready/readied_reaction": _ANSWERING,
}

ADAPTER = HEADER_CHANGE["adapter_version"][1]
SINCE = f"Since the C27 Reaction coverage, adapter {ADAPTER}: "
PARTIAL = f"Partial on the C27 Reaction coverage, adapter {ADAPTER}: "


def _once(text: str, part: str) -> str:
    """*part*, which must occur exactly once in *text* (a sentence taken from
    ``BASE``'s data by import, never retyped)."""
    if text.count(part) != 1:
        raise ValueError(f"not held once: {part[:60]!r}")
    return part


def _each(prefix: str, test: str, params: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"{prefix}{test}[{p}]" for p in params)


TR = "tests/pipeline/rpg/test_burst_turn_rolls.py::"
TT = "tests/pipeline/orchestrator/test_burst_turn_rolls_turns.py::"
FA = "tests/pipeline/orchestrator/test_burst_first_aid_turns.py::"
AB = "tests/pipeline/rpg/test_ac1_burst_turn_rolls.py::"
AM = "tests/pipeline/orchestrator/test_m1_aura_map_turn.py::"
APT = "tests/pipeline/orchestrator/test_m1_aura_projection_turn.py::"
PR = "tests/pipeline/rpg/test_m1_protection_reach.py::"
FB = "tests/pipeline/orchestrator/test_fall_bound_holder_turn.py::"
FM = "tests/pipeline/rpg/test_fall29_move_order.py::"
SB = "tests/pipeline/rpg/test_m1_split_backstop.py::"
SP = "tests/ingestion/mechanical/test_split_backstop_on_published_release.py::"
RM = "tests/pipeline/rpg/test_m1_roster_markers.py::"
RT = "tests/pipeline/orchestrator/test_m1_roster_markers_turn.py::"

# --- prompt v53 (gm29): every decide_reaction note ----------------------------
_V52, _V53 = "(decide_reaction, prompt v52", "(decide_reaction, prompt v53"
_PARRY_IDS = rv._PARRY_IDS  # noqa: SLF001

# --- Burst of Ingenuity: the three answered routes and the map ----------------
_B = rv._BURST  # noqa: SLF001 - BASE's sentence, as held
_ROUTES_WAS = _once(_B, "and a creature's save effect. Its own")
_ROUTES_NOW = (
    "a creature's save effect, and (once their certificates govern the "
    "Reaction-answer rules, as on C27 at -31) the initiative operation's "
    "standalone roll, a first-aid check (Stabilize, stabilizing or knocking "
    "out) and a turn start's death save, the take counting toward the 10 "
    "while a natural 1 stays two failures and a natural 20 still regains 1 "
    "Hit Point (read on the d20's face). Its own"
)
_HELD_WAS = _once(
    _B,
    "Still held, by name before any die: the initiative operation's roll, a "
    "first-aid check (Stabilize), a death save, a fall's save (Relentless "
    "Rage's, scanned before its question or a reroll's that could reach "
    "it), and a GameMaster sphinx's choice in a Turn whose move triggers a "
    "Reaction;",
)
_HELD_NOW = (
    "Still held, by name before any die: a fall's save (Relentless Rage's, "
    "scanned before its question or a reroll's that could reach it; a "
    "sphinx a record of the fall's Turn binds to a story token is placed at "
    "that token, and one admitted into combat that Turn holds the save "
    "unless out of range), and a GameMaster sphinx's choice in a Turn whose "
    "move triggers a Reaction; refused before any die: a familiar's "
    "question on a shown roll before a creature's later move in the Turn "
    "(a hidden roll never asks it);"
)
_MAP_WAS = _once(
    _B, "Open (#231 M1): those holds; the stated range is not measured against the map;"
)
_MAP_NOW = (
    "Where the scene's map is passed (never in a Turn whose move is "
    "interrupted for a Reaction, nor on a resume, and less the tokens an "
    "earlier operation can move), a stated range the map contradicts "
    "refuses before any die (invalid_selection; generic, with no place, "
    "where a token is outside the party's projection, flagged hidden or "
    "unflagged but out of sight, as behind a wall; precise only where the "
    "party sees every token it judges): a sphinx named beyond 30 feet of every other "
    "roller, one stated per roller beyond 30 feet of a claimed roller or "
    "within 30 of an unclaimed one, or one left out within 30 feet of a "
    "roller; its own roll needs no range, an unmeasured or stale placement "
    "is never judged, and a holder an override changed is left to its "
    "certification. Delivered: [] with the sphinx 20 feet away fails the "
    "Turn with no die, map revision or audit row, the precise detail where "
    "the party sees it and the generic one behind a wall; 50 feet away it "
    "is delivered, and named there (in the mill, out of the party's "
    "projection) it is refused with the generic detail; after a step to 35 "
    "feet the same [] is delivered; a paused check resumes without reading "
    "the map. "
    "Open (#231 M1): those holds; where the map cannot measure, the range "
    "rests on the GameMaster's statement;"
)
_BURST_EDITS = [
    (_ROUTES_WAS, _ROUTES_NOW),
    (_HELD_WAS, _HELD_NOW),
    (_MAP_WAS, _MAP_NOW),
    (_V52, _V53),
]
BURST_ROUTES = (
    *(
        TR + t
        for t in (
            "test_a_hidden_first_aid_never_asks_the_sojourners_familiar",
            "test_a_natural_1_rerolled_by_luck_then_burst_is_one_success",
            "test_a_natural_20_regains_a_hit_point_with_a_take",
            "test_a_range_stated_empty_rolls_unasked",
            "test_a_shown_first_aid_pauses_for_the_sojourners_familiar",
            "test_a_take_earlier_in_the_turn_leaves_no_reaction_for_a_later_roll",
            "test_a_take_on_the_third_success_goes_stable_and_draws_the_interval_once",
            "test_reaction_coverage_on_these_routes_is_refused_before_any_die",
            "test_two_sphinxes_turn_a_6_into_a_10",
        )
    ),
    *_each(TR, "test_a_creatures_own_death_save_reads_the_bonus", ("decline", "take")),
    *_each(
        TR,
        "test_a_familiars_question_before_a_creatures_move_is_refused",
        ("gm", "mine", "mine_hidden"),
    ),
    *_each(
        TR,
        "test_a_holder_that_cannot_answer_is_never_asked",
        ("no_use_left", "stunned"),
    ),
    *_each(
        TR,
        "test_a_natural_1_stays_two_failures_whatever_the_bonus",
        ("decline", "take"),
    ),
    *_each(
        TR, "test_a_reaction_spent_in_the_encounter_is_not_asked", ("spent", "unspent")
    ),
    *_each(TR, "test_burst_adds_to_a_standalone_initiative", ("decline", "take")),
    *_each(
        TR,
        "test_burst_can_turn_first_aid_into_a_success",
        (
            "decline-knocking_out",
            "decline-stabilizing",
            "take-knocking_out",
            "take-stabilizing",
        ),
    ),
    *_each(
        TR,
        "test_burst_turns_a_failed_death_save_of_8_into_a_success",
        ("decline-0", "take-1"),
    ),
    *_each(
        TR,
        "test_without_the_certificate_each_route_keeps_its_hold",
        ("death_save", "first_aid", "initiative"),
    ),
)
BURST_DELIVERED = (
    TT + "test_a_take_on_the_delivering_turn_makes_the_third_success_stable",
    *_each(
        TT,
        "test_the_delivering_turn_asks_burst_on_the_fighters_own_death_save",
        ("decline-0", "take-1"),
    ),
    *_each(
        TT,
        "test_the_gamemaster_answers_burst_on_a_delivered_initiative",
        ("decline-0", "take-1"),
    ),
    FA + "test_a_failed_delivery_rolls_the_take_back_then_delivers_once",
    FA + "test_an_unstated_range_refuses_first_aid_before_any_die",
    FA + "test_first_aid_runs_on_the_real_certification",
    *_each(
        FA,
        "test_burst_decides_first_aid_on_a_reloaded_delivering_turn",
        ("decline-0", "take-1"),
    ),
)
#: The comparison's removal controls against the old holds (ac29).
BURST_AC1 = (
    *_each(AB, "test_a_restored_hold_comes_before_any_die", ("31", "37", "39")),
    *_each(
        AB, "test_a_total_that_ignores_the_take_is_reported", ("checks", "death_save")
    ),
    AB + "test_narrowing_the_certified_operations_restores_the_holds",
    AB + "test_the_catalogue_expects_these_rolls_executed",
)
#: Map seams shared by the Burst and Bound checks (protect29 round 2).
MAP_FLOW = (
    PR + "test_an_interrupted_move_reads_no_map",
    PR + "test_the_service_marks_moved_tokens_stale",
    PR + "test_feet_between_reads_nearest_squares_and_refuses_to_guess",
    PR + "test_the_printed_reaches_of_the_guardian_and_the_sphinx",
)
BURST_MAP = (
    *MAP_FLOW,
    *(
        PR + t
        for t in (
            "test_bursts_stated_range_is_checked_on_the_map",
            "test_a_named_sphinx_needs_only_one_roller_in_range",
            "test_the_sphinxs_own_roll_needs_no_range",
            "test_per_roller_coverage_is_checked_roller_by_roller",
            "test_an_overridden_sphinx_is_left_to_its_certification",
            "test_a_hidden_sphinx_refuses_without_disclosing_its_place",
            "test_an_unflagged_sphinx_or_roller_out_of_sight_is_not_disclosed",
        )
    ),
    APT + "test_an_omitted_sphinx_behind_a_wall_refuses_without_its_place",
    APT + "test_an_omitted_sphinx_in_sight_keeps_the_precise_feedback",
    *(
        AM + t
        for t in (
            "test_a_hidden_sphinx_within_30_feet_refuses_without_a_hint",
            "test_a_paused_check_resumes_without_reading_the_map",
            "test_an_empty_list_beside_a_sphinx_within_30_feet_is_refused",
            "test_an_empty_list_with_the_sphinx_50_feet_away_is_delivered",
            "test_naming_the_sphinx_50_feet_away_is_refused",
            "test_the_landed_square_is_what_the_stated_range_is_checked_on",
        )
    ),
)
#: The fall's holder scan on a token bound this Turn, and the move order.
FALL_BOUND = (
    *_each(
        FB,
        "test_a_token_bound_this_turn_places_the_sphinx_for_the_falls_save",
        (
            "newcomer-square3-True",
            "newcomer-square4-False",
            "stored-square0-True",
            "stored-square1-False",
            "unbound-square2-False",
        ),
    ),
    FM + "test_a_triggered_move_admits_no_creature_move_before_any_die",
)
_RELENTLESS = (
    f"{SINCE}the fall's holder scan places a Sphinx of Wonder that a record "
    "of the same Turn binds to a story token at that token's square (it was "
    "read as off the map, and the save asked beside it), and one admitted "
    "into combat that Turn holds the save before its question unless its "
    "bound token is out of range. Delivered: bound 5 feet away, stored or a "
    "newcomer, the Turn fails closed with only the fall's damage die drawn, "
    "naming no sphinx, and nothing written; 35 feet away, or unbound, "
    "Relentless Rage is "
    "asked and the save plays through the resumed Turn. A move that "
    "triggers a Reaction admits no creature move before any die, so the "
    "scan reads the fiction's order. A fall refused after its die reaches "
    "the party as 'the move could not be resolved', naming neither the fall "
    "nor a holder (the pit stays hidden); the precise reason is logged."
)

# --- Split: the resolution backstop (def29) -----------------------------------
SPLIT_JELLY = (
    *(
        SB + t
        for t in (
            "test_disabling_the_backstop_too_bloodies_the_jelly_silently",
            "test_the_club_route_is_silent_where_the_damage_cannot_bloody",
            "test_the_club_route_without_its_bound_is_held_once_the_damage_bloodies",
            "test_the_creature_attack_route_without_its_bound",
            "test_the_graze_route_without_its_preflight",
            "test_the_save_effect_route_without_its_preflight",
            "test_the_holders_are_unchanged",
            "test_the_second_hit_is_judged_on_the_damage_the_first_dealt",
        )
    ),
    *_each(
        SB,
        "test_damage_split_cannot_answer_is_silent",
        tuple(
            f"<lambda>-{p}"
            for p in ("10-False", "25-False", "52-False", "52-True", "7-False")
        )
        + ("<lambda>-8-False", "<lambda>-9-False"),
    ),
    *_each(
        SB,
        "test_damage_that_meets_the_trigger_refuses",
        (
            "<lambda>-types0-26-False",
            "<lambda>-types1-0-False",
            "<lambda>-types2-0-False",
            "<lambda>-types3-6-False",
        ),
    ),
    SP + "test_a_bloodying_hit_past_the_bound_refuses_and_changes_nothing",
    SP + "test_with_the_backstop_disabled_the_same_hit_bloodies_silently",
)
SPLIT_PUDDING = (
    SB + "test_the_save_effect_route_without_its_preflight",
    SB + "test_the_holders_are_unchanged",
)
_SPLIT_JELLY = (
    f"{SINCE}a resolution backstop stands behind the preflight: each "
    "creature-damage route (a weapon hit and its Graze, a creature attack, a "
    "creature save effect) checks the damage it rolled, on the jelly as the "
    "hit found it and before anything is written, and refuses naming only "
    "Split on the same trigger (Lightning or Slashing while it has 10 or "
    "more Hit Points, or damage taking it from above half its maximum to "
    "half or below, after responses and Temporary Hit Points), silent where "
    "the preflight is (its Reaction taken, 9 Hit Points, already Bloodied, "
    "Incapacitated). Witnessed with the bound bypassed on the Club and a "
    "Giant Rat's Bite, with the whole preflight disabled on the Graze (on "
    "the jelly) and a Lightning Breath (on the Black Pudding, which shares "
    "the check), across two hits of one Turn (the second "
    "judged on the Hit Points the first left), and over the published store "
    "(a thrown Dagger Turn refused after its dice, Hit Points unchanged, a "
    "later Turn delivered); with the backstop disabled too the jelly is "
    "Bloodied silently. It is reached only through a bound defect and is "
    "reported as the typed post-dice gap (the Turn fails, nothing "
    "delivered); a player-rolled or resumed Turn reaching it is not "
    "witnessed."
)
_SPLIT_PUDDING = (
    f"{SINCE}the Ochre Jelly's resolution backstop stands behind the "
    "preflight here too: with the whole preflight disabled, a Lightning "
    "Breath on an unhurt pudding refuses naming only Split after its dice "
    "and before anything is written, and with its Reaction taken it "
    "resolves."
)

# --- Protection and Bound (protect29 round 2) ---------------------------------
GUARDIAN_PROTECTION = (
    PR + "test_a_named_guardian_is_held_wherever_the_map_places_it",
    PR + "test_protection_is_discovered_without_bounds_table",
    PR + "test_a_delivered_attack_reads_protection_from_the_storys_guardian",
    PR + "test_protections_roster_and_staleness_reads_survive_without_bound",
    PR + "test_the_printed_reaches_of_the_guardian_and_the_sphinx",
    PR + "test_a_delivered_swing_reads_the_guardian_on_the_map",
)
_PROTECTION = (
    f"{SINCE}Protection is found story-wide whatever Bound's table holds "
    "(service._shared_holders also reads hit_reactions.BYSTANDER): with "
    "Bound's entry removed the story's guardian is still read and a named "
    "hit held, and it stays a roster holder a move makes stale (emptying "
    "Protection's table too lets the hit roll). Where the scene's map is "
    "passed, a guardian named beyond 60 feet of every creature the "
    "operation can damage refuses before any die (invalid_selection, "
    "naming no creature); within 60 feet the hold stands wherever the map "
    "places it, since no typed reach for Protection exists and the map "
    "never lifts a hold. Witnessed through the adjudication pass with the "
    "map passed as the orchestrator passes it: named 10 or 60 feet from the "
    "wolf, the swing is held; 65 feet away, refused as contradicted; "
    "unnamed with the guardian 90 feet away, it rolls."
)
_BOUND_WAS = (
    "auras_in_range is the GameMaster's statement, not cross-checked against the map."
)
_BOUND_NOW = (
    "auras_in_range is the GameMaster's statement; since the C27 Reaction "
    f"coverage, adapter {ADAPTER}, where the scene's map is passed (never in "
    "a Turn whose move is interrupted for a Reaction, nor on a resume, and "
    "less the tokens an earlier operation can move), a guardian named "
    "beyond 60 feet of every creature the operation can damage refuses "
    "before any die, naming no creature; a naming within 60 feet stands. "
    "Witnessed at the pass with the map passed (65 feet refused; 10 and 60 "
    "feet held); with any such creature unread the code judges nothing "
    "(aura_reach.check_bound), which no test here witnesses."
)
GUARDIAN_BOUND = (
    *MAP_FLOW,
    PR + "test_a_delivered_swing_reads_the_guardian_on_the_map",
)

# --- Protective Magic: a projected Incapacitated no longer silences it --------
_PM = "test_a_projected_incapacitation_keeps_protective_magic_held"
_PM_CONTROL = PR + "test_reading_projected_conditions_is_what_silenced_it"
_PM_MAGE = (
    PR + "test_an_attack_on_a_mage_whose_incapacitation_is_only_projected_is_held"
)
_PROJECTED = (
    f"{SINCE}only a recorded condition rules Protective Magic out: an "
    "Incapacitated the preflight merely projects (an earlier operation that "
    "may not land) no longer silences the hold (hit_reactions._settled), "
    "witnessed at the seam on the Lich, the "
    "Mage and the Archmage{mage}; reading the projection again silences it "
    "(the controlled negative). No production Turn composing such a "
    "projection is known."
)
_PROJECTED_MAGE = (
    ", and through the adapter's attack check on the Mage, where a recorded "
    "one rolls"
)

# --- Dark One's Blessing: the drop_reward marker and v53's needed fields ------
DROP_REWARD = (
    RM + "test_the_scene_marks_a_drop_reward_holder",
    RM + "test_an_unreadable_drop_reward_sheet_still_renders_marked",
    RM + "test_without_the_feature_reader_no_drop_reward_is_marked",
    RM + "test_no_field_promises_an_ask_the_engine_does_not_make",
    *_each(
        RT,
        "test_a_needed_drop_field_left_null_fails_with_one_call",
        ("enemies_within_10_feet", "target_is_enemy"),
    ),
)
_DROP_REWARD = (
    f"{SINCE}the GameMaster's scene marks a character that holds Dark One's "
    "Blessing, or may (fiend.holds or fiend.may_hold; a sheet that cannot be "
    "read for it is marked too), drop_reward, and under prompt v53 "
    "enemies_within_10_feet and target_is_enemy are needed fields the "
    "engine never asks for: delivered, either left null on damage that can "
    "drop a creature fails the Turn before any die with one provider call, "
    "the wolf untouched."
)

# --- assembled ----------------------------------------------------------------
_SPHINX = "monsters.sphinxes.sphinx_of_wonder/reactions"
_GUARDIAN = "monsters.shield_guardian.shield_guardian"
_MAGIC = {
    "monsters.lich.lich/reactions": "monsters.lich.lich",
    "monsters.mages.mage/reactions": "monsters.mages.mage",
    "monsters.mages.archmage/reactions": "monsters.mages.archmage",
}
RESTATE: dict[str, list[tuple[str, str]]] = {
    **{ident: [(_V52, _V53)] for ident in _PARRY_IDS},
    _SPHINX: _BURST_EDITS,
    f"{_GUARDIAN}/traits": [(_BOUND_WAS, _BOUND_NOW)],
}
APPENDS: dict[str, str] = {
    "classes.barbarian.relentless_rage/relentless_rage": _RELENTLESS,
    "monsters.ochre_jelly.ochre_jelly/reactions": _SPLIT_JELLY,
    "monsters.black_pudding.black_pudding/reactions": _SPLIT_PUDDING,
    f"{_GUARDIAN}/reactions": _PROTECTION,
    **{
        ident: _PROJECTED.format(
            mage=_PROJECTED_MAGE if ident == "monsters.mages.mage/reactions" else ""
        )
        for ident in _MAGIC
    },
    "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing": (
        _DROP_REWARD
    ),
}
ADDED: dict[str, tuple[str, ...]] = {
    _SPHINX: BURST_ROUTES + BURST_DELIVERED + BURST_AC1 + BURST_MAP + FALL_BOUND,
    "classes.barbarian.relentless_rage/relentless_rage": FALL_BOUND,
    "monsters.ochre_jelly.ochre_jelly/reactions": SPLIT_JELLY,
    "monsters.black_pudding.black_pudding/reactions": SPLIT_PUDDING,
    f"{_GUARDIAN}/reactions": GUARDIAN_PROTECTION,
    f"{_GUARDIAN}/traits": GUARDIAN_BOUND,
    **{
        ident: (
            f"{PR}{_PM}[{template}]",
            _PM_CONTROL,
            *((_PM_MAGE,) if template == "monsters.mages.mage" else ()),
        )
        for ident, template in _MAGIC.items()
    },
    "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing": DROP_REWARD,
}
#: Base-linked IDs that no longer collect, and why. (Case 31's refusal
#: control leaves with BASE's AC1 controls, swapped by the AC1 step.)
RETIRED: dict[str, str] = {}
LINK: dict[str, tuple[str, tuple[str, ...]]] = {}
#: Sentences or witnesses not yet settled by their lane; each blocks every
#: write (``refresh.py`` reports them pending) until removed here.
DRAFTS: tuple[str, ...] = ()

# --- AC1 ----------------------------------------------------------------------
AC1_LINK: dict[str, tuple[str, ...]] = {}
_GROUPED = (
    "a creature trait group: each holder's traits row holds several traits, "
    "so one member's case cannot guard the row, and its finding names a "
    "residual omission (as m1-contributors and c24 left it); moved only for "
    "the map check, seam-tested in test_m1_protection_reach.py"
)
AC1_UNLINKED: dict[str, str] = {
    "aura_of_authority": _GROUPED,
    "start_turn_bystander_auras": _GROUPED,
}
#: ``BASE``'s controls less case 31's refusal (the death save now executes;
#: its parameter no longer collects), plus the Split pair's defence in
#: depth (each test's body reads only ``split``).
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **{
        t: keys
        for t, keys in rv.AC1_CONTROLS.items()
        if t != "test_a_burst_refusal_rolls_no_die[31]"
    },
    **{
        f"test_either_split_guard_alone_keeps_every_case[{g}]": ("split",)
        for g in ("before_damage", "after_damage")
    },
}
#: The carried catalogue rows that must move (ac29, protect29).
AC1_EXPECT_MOVED = (
    "burst_of_ingenuity",
    "creature_attack_reaction",
    "protective_magic",
    "split",
)

# --- detection ----------------------------------------------------------------
#: Every reviewed file is pinned at one immutable commit, named only by the
#: "Reviewed commit" link in README.md (``refresh.reviewed_commit`` reads it;
#: no copy is kept here). Each pin is read from that commit locally (``git
#: ls-tree``), never from the working tree or HEAD.
#: Linked test files changed against BASE, and how far each was read
#: (25 Dec 2026) at their content in the reviewed commit.
_O, _R = "tests/pipeline/orchestrator/", "tests/pipeline/rpg/"
_DIFF = "whole diff against BASE read"
_NEW = "new file, read in full against the row notes it witnesses"
REVIEWED_FILES: dict[str, str] = {
    _O + "test_order_bonus_turn.py": "adapter pin -30 -> -31 only (whole diff read)",
    _O
    + "test_relentless_fall_turn.py": _DIFF
    + " (the covered fall's summary is generic, its reason logged)",
    _R
    + "test_ac1_contributor_comparison.py": _DIFF
    + " (Burst's initiative_check and first_aid routes; the Split pair)",
    _R
    + "test_bounded_checks.py": "certificate pins -31 / manifest -23 only"
    + " (whole diff read)",
    _R
    + "test_decide_reaction.py": _DIFF
    + " (the v52 anchor relaxed to its history entry under v53)",
    _R
    + "test_m1_reaction_prompt.py": _DIFF
    + " (the v52 anchor relaxed to its history entry under v53)",
    _R
    + "test_shared_damage.py": _DIFF
    + " (GUARDIAN's control also empties hit_reactions.BYSTANDER)",
    # New in this batch: each read in full against the notes they witness.
    "tests/ingestion/mechanical/test_split_backstop_on_published_release.py": _NEW,
    _O + "test_burst_first_aid_turns.py": _NEW,
    _O + "test_burst_turn_rolls_turns.py": _NEW,
    _O + "test_fall_bound_holder_turn.py": _NEW,
    _O
    + "test_m1_aura_map_turn.py": _NEW
    + "; the reviewed commit's diff read (the 50 ft naming refuses generically)",
    _O + "test_m1_aura_projection_turn.py": _NEW,
    _O + "test_m1_roster_markers_turn.py": _NEW,
    _R + "test_ac1_burst_turn_rolls.py": _NEW,
    _R + "test_burst_turn_rolls.py": _NEW,
    _R + "test_fall29_move_order.py": _NEW,
    _R
    + "test_m1_protection_reach.py": _NEW
    + "; the reviewed commit's diff read (the party's projection decides"
    + " disclosure)",
    _R + "test_m1_roster_markers.py": _NEW,
    _R + "test_m1_split_backstop.py": _NEW,
}
#: How the AC1 catalogue was reviewed at the reviewed commit (``None``:
#: unsettled).
#: ac29's final catalogue, its diff against BASE read for the six moved keys;
#: at the reviewed commit only creature_attack_reaction's finding changed
#: against the first candidate's (de6b4b04) catalogue: the withdrawn "refuse
#: can lift it beyond 5 ft" now reads that a named guardian stays held
#: wherever a map places it.
AC1_CATALOGUE_REVIEWED: str | None = (
    "ac29's catalogue; creature_attack_reaction's finding corrected at the "
    "reviewed commit"
)
_DISCLOSURE = (
    "AC6 visibility on the move path, not row evidence: no inventory row "
    "claims Opportunity Attacks, Ready or the GameMaster's creature moves "
    "(those rows are open with no proof); recorded in the governing doc's "
    "status, Disclosure (AC6) mechanisms 2 and 3"
)
UNLINKED_FILES: dict[str, str] = {
    "tests/pipeline/orchestrator/test_m1_move_disclosure_turn.py": _DISCLOSURE,
    "tests/pipeline/orchestrator/test_m1_creature_move_disclosure_turn.py": (
        _DISCLOSURE
    ),
}
_ROSTER = (
    "a roster aura (start-turn aura or Aura of Authority) map check or "
    "marker: the holders' traits rows group several traits and stay open, "
    "none proved for its aura (pit_fiend/traits is proved only for "
    "Legendary Resistance; AC1 aura_of_authority and start_turn_bystander_auras "
    "are unlinked, as before); recorded in the governing doc"
)
UNLINKED_NODES: dict[str, str] = {
    **{
        PR + t: _ROSTER
        for t in (
            "test_every_roster_aura_has_its_printed_reach",
            "test_only_unqualified_traits_judge_an_omission",
            "test_an_open_line_needs_no_wall_and_reach",
            "test_an_empty_list_beside_a_distance_only_aura_in_reach_is_refused",
            "test_an_emanations_empty_list_is_refused_only_along_an_open_line",
            "test_a_named_holder_beyond_its_reach_is_refused",
            "test_a_qualified_auras_empty_list_stands_in_reach",
            "test_aura_of_authoritys_own_roll_needs_no_range",
            "test_gibbering_off_while_incapacitated_is_no_omission",
            "test_an_omission_is_judged_only_for_a_settled_holder",
            "test_unstated_is_check_coverings_question",
            "test_a_hidden_holder_refuses_without_disclosing_its_place",
            "test_an_unflagged_combatant_the_party_cannot_see_is_not_disclosed",
            "test_the_tables_are_what_catch_the_omission",
            "test_a_turn_start_beside_a_mouther_reads_the_map",
            "test_a_turn_start_beside_a_hezrou_reads_walls",
            "test_an_unread_creature_never_counts_as_beyond_reach",
            "test_an_overridden_holder_refuses_as_it_does_without_a_map",
            "test_a_stale_token_authorizes_nothing",
        )
    },
    **{
        RM + t: _ROSTER
        for t in (
            "test_a_captains_ally_named_refuses_and_its_own_roll_needs_no_naming",
            "test_a_start_aura_stated_empty_named_and_unstated",
            "test_every_auras_in_range_field_names_the_roster_markers",
            "test_every_check_covering_holder_has_a_reach_and_a_marker",
            "test_ordinary_subjects_carry_no_roster_marker",
            "test_residual_a_marked_creature_off_the_roster_is_not_read",
            "test_the_prompt_gives_each_roster_marker_its_own_test",
            "test_the_source_lines_the_prompt_restates",
            "test_without_its_reach_a_holder_is_unmarked",
        )
    },
    **{
        f"{RM}test_the_scene_marks_every_roster_holder_with_its_reach[{t}]": _ROSTER
        for t in (
            "monsters.ghast.ghast",
            "monsters.gibbering_mouther.gibbering_mouther",
            "monsters.hezrou.hezrou",
            "monsters.hobgoblins.hobgoblin_captain",
            "monsters.pit_fiend.pit_fiend",
            "monsters.sea_hag.sea_hag",
        )
    },
    **{
        RT + t: _ROSTER
        for t in (
            "test_a_captain_named_or_unstated_fails_once_before_any_die[named]",
            "test_a_captain_named_or_unstated_fails_once_before_any_die[unstated]",
            "test_the_marked_captain_stated_empty_is_delivered_and_stays_backend",
            "test_without_the_roster_check_the_unstated_swing_rolls",
        )
    },
}
