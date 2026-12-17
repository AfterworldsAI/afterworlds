"""What the C24 inventory migration carries, credits and leaves open (CRD
Issue 15d, #231 M1): data only. ``migrate.py`` runs it.

The accepted C23 inventory (``9f4438ed``: 85 ``guarded_refusal``, 121 rows
with proof) goes to the recorded C24 (``review-15d-m1/recording-c24/``). C24
adds no identity and retires none; it moves the digest of exactly the nine
components it types (eight proved rows and the open Heroic Warrior).

* **Carried.** Every proved C23 row. Each AC1 sentence is regenerated from the
  working catalogue, the C23 label becomes C24's, and ``NOTE_EDITS`` rewrite
  the hand-written claims C24 or its runtime changed. ``ADDED`` appends a
  sentence and IDs; ``RENAMED``/``DROPPED`` change carried IDs.
* **Credited** (``NEW``): ``open`` -> ``guarded_refusal`` (Heroic Warrior).
* **Partial** (``PARTIAL``): ``open`` with proof (Gift of the Protectors).
* **Open, named** (``AC1_OPEN``): AC1 keys that link nothing, with why.

Linked peer IDs are named as they will run on the selected C24 with no fact
minted in the test (C21's tracer refuses ``EffectiveFact(`` and index
rebuilds); see ``.claude-pr/c24-scratch/inv.md`` for the ones still built on
in-memory stand-ins.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import c21_dispositions as c21
import m1_dispositions as d23

GUARDED = d23.GUARDED
BASELINE_REF = "9f4438ed"

#: The recorded C24 (``.claude-pr/c24-scratch/recorded.md``). The manifest
#: version is what the build generates (``15b-manifest-15`` on 16 December).
EXPECTED_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c24.json",
    "oracle_sha256": (
        "sha256:b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb"
    ),
    "projection_uuid": "6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57",
    "representation_schema": "5d-representation-schema-36",
    "adapter_version": "15b-d20-19",
}
#: The accepted C23 inventory (#251, ``9f4438ed``).
BASELINE_HEADER = {
    **d23.EXPECTED_HEADER,
    "manifest_version": "15b-manifest-14",
}
BASELINE_GUARDED = 85
BASELINE_PROVED = 121

# -- test files --------------------------------------------------------------

A1, T, GR = d23.A1, d23.T, d23.GR
PH = "tests/pipeline/rpg/test_prose_holds.py::"
SC = "tests/pipeline/rpg/test_save_contributor_discovery.py::"
C24C = "tests/pipeline/rpg/test_c24_certification.py::"
CH = "tests/pipeline/rpg/test_champion_c24.py::"
CHT = "tests/pipeline/orchestrator/test_champion_turn.py::"
FC = "tests/pipeline/rpg/test_falls_c24.py::"
FCT = "tests/pipeline/orchestrator/test_falls_c24_turn.py::"
FI = "tests/pipeline/rpg/test_fiend_c24.py::"
FIT = "tests/pipeline/orchestrator/test_fiend_turn.py::"
RE = "tests/pipeline/rpg/test_relentless_endurance_c24.py::"
RET = "tests/pipeline/orchestrator/test_relentless_endurance_c24_turn.py::"
OCB = "tests/pipeline/rpg/test_order_check_bonus.py::"


def _p(prefix: str, name: str, *params: str) -> list[str]:
    """*name*'s exact IDs: one per collected parameter ID, or the bare one."""
    return [f"{prefix}{name}[{p}]" for p in params] or [prefix + name]


#: AC1's controlled negatives and the rows each proves: C23's, plus the ones
#: the C24 batch adds (read from ``test_ac1_contributor_comparison.py``).
AC1_CONTROLS: dict[str, tuple[str, ...]] = {
    **d23.AC1_CONTROLS,
    "test_emptying_the_reroll_holders_is_reported": (
        "halfling_luck",
        "heroic_inspiration",
    ),
    "test_bypassing_the_inactive_aura_switch_is_reported": ("aura_of_protection",),
    "test_bypassing_creature_evasion_is_reported": ("creature_evasion",),
    "test_dropping_the_order_bonuses_is_reported": ("thaumaturge", "magician"),
}


def ac1(rows: Mapping[str, Mapping[str, Any]], *keys: str) -> list[str]:
    """Every AC1 ID that proves *keys*: the outcome and source citation per
    key, a grouped key's member check, the controls naming a key, and the
    comparison's completeness."""
    out = [
        A1 + f"{name}[{k}]"
        for k in keys
        for name in (
            "test_the_code_matches_the_reviewed_outcome",
            "test_each_row_cites_its_source",
        )
    ]
    out += [
        A1 + f"test_a_grouped_row_has_every_member_typed[{k}]"
        for k in keys
        if rows[k].get("typed_entries")
    ]
    out += [A1 + c for c, named in AC1_CONTROLS.items() if set(named) & set(keys)]
    return out + (d23.AC1_COMPLETE if keys else [])


def carried_keys() -> dict[str, str]:
    """The AC1 keys C23 linked, each to its row (carried with that row)."""
    return {**d23.AC1_CREDIT, **d23.AC1_ADDED, **d23.AC1_PARTIAL}


def keys_of(ident: str) -> list[str]:
    return sorted(k for k, t in carried_keys().items() if t == ident)


# -- AC1 keys new to C24 ---------------------------------------------------------

#: Added to a carried row (its claim is restated by ``NOTE_EDITS``).
AC1_ADDED: dict[str, str] = {
    "thaumaturge": "classes.cleric.divine_order/thaumaturge",
    "magician": "classes.druid.primal_order/magician",
}
#: Credited (``open`` -> ``guarded_refusal``).
AC1_CREDIT: dict[str, str] = {
    "heroic_warrior": "classes.fighter.champion.heroic_warrior/heroic_warrior",
}
#: Linked, stays open: the holder's own drop is guarded, but the other
#: creatures the invocation protects are not recorded, so theirs is silent.
AC1_PARTIAL: dict[str, str] = {
    "gift_of_the_protectors": (
        "classes.warlock.eldritch_invocation_options.gift_of_the_protectors/"
        "gift_of_the_protectors"
    ),
}
_GROUP = d23._CREATURE_GROUP
#: AC1 keys that link nothing, and why (C23's policy kept: a creature traits
#: row holds several traits, so one member's case neither guards nor
#: partially proves the row; candidates for review in ``inv.md``).
AC1_OPEN: dict[str, str] = {
    **{
        k: _GROUP
        for k in (
            "absorption",
            "bloodied_frenzy",
            "creature_evasion",
            "creature_start_turn_triggers",
            "death_burst",
            "legendary_resistance",
            "magic_resistance",
            "misty_escape",
            "multiple_heads",
        )
    },
    **{
        k: _GROUP + "; its AC1 finding names a residual omission"
        for k in ("aura_of_authority", "start_turn_bystander_auras")
    },
    **{
        k: "an omission AC1 records (applicable case silent)"
        for k in ("damage_side_effects", "superior_defense")
    },
    "greater_magic_resistance": (
        "an over-hold only: no applicable case (every forced save is held "
        "until effects record whether they are magical)"
    ),
    "magic_items": d23.AC1_OPEN["magic_items"],
    **{
        k: d23.AC1_OPEN[k]
        for k in (
            "bardic_inspiration",
            "engulf_save",
            "primal_knowledge",
            "staggering_blow",
            "sunlight",
        )
    },
}

# -- carried rows ----------------------------------------------------------------

_ATHLETE = "classes.fighter.champion.remarkable_athlete/remarkable_athlete"
_RALLY = "classes.fighter.champion.survivor/heroic_rally"
_THAUM = "classes.cleric.divine_order/thaumaturge"
_MAGIC = "classes.druid.primal_order/magician"
_SLOW = "classes.monk.slow_fall/slow_fall"
_RING = "magic_items.ring_of_feather_falling/ring_of_feather_falling"
_ORC = "character_origins.orc/relentless_endurance"
_BLESSING = "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing"
_FALL = "glossary.falling/fall_damage"
_SNEAK = "classes.rogue.sneak_attack/sneak_attack"
_GOLIATH = "character_origins.goliath/giant_ancestry"
_AURA = "classes.paladin.aura_of_protection/aura_of_protection"
_INSPIRATION = "glossary.heroic_inspiration/heroic_inspiration"
#: Not linked: a release-level check (no shared set moved with C24), renamed
#: from ``…_a_record_c24_types`` and passing since 16 December. Each row it
#: concerns already links its own positive and control evidence.
_GOVERNS_UNLINKED = C24C + "test_no_operation_governs_a_component_c24_types"

_ORDER_OLD = (
    "Guarded: checks.ORDER_CHECK_BONUSES refuses an Intelligence check of the "
    "bonus skills unless validated weapon or armor grants prove the "
    "alternative role (an invalid grant refuses, an override of the order "
    "refuses as incompatible certification); open until the bonus is typed "
    "(needs a reviewed successor) and executed."
)


def _order(role: str, skills: str, other: str) -> str:
    return (
        "Executed on {release} (C24 types its ability_check_bonus): with "
        f"{role} recorded as the role (its extra cantrip in spell_access), "
        f"Intelligence ({skills}) checks add the Wisdom modifier, minimum +1, "
        "shown in the breakdown and the total; an unrelated skill takes none, "
        f"and a proven alternative role ({other}) takes none. Guarded before "
        "any die: neither role recorded (missing state), both recorded "
        "(invalid), an invalid grant, and an override of the order "
        "(incompatible certification)."
    )


def _order_tests(role: str, alternative: str) -> list[str]:
    return [
        *_p(
            CH,
            "test_a_recorded_role_adds_the_wisdom_modifier",
            f"arcana-{role}",
            f"own-{role}",
        ),
        *_p(CH, "test_a_low_wisdom_still_gives_plus_1", role),
        *_p(CH, "test_an_unrelated_skill_takes_no_bonus", role),
        *_p(CH, "test_a_delivered_check_totals_the_bonus", role),
        *_p(CH, "test_a_proven_alternative_role_takes_no_bonus", alternative),
        *_p(CH, "test_a_record_proving_neither_role_is_asked_for", role),
        CH + "test_a_record_proving_both_roles_refuses",
        CH + "test_the_wisdom_modifier_is_the_bonus_source",
    ]


_SLOW_FALL_TESTS = [
    FC + "test_slow_fall_used_reduces_by_five_times_the_monk_level",
    FC + "test_slow_fall_that_takes_all_the_damage_leaves_no_prone",
    FC + "test_declined_slow_fall_takes_the_full_damage",
    FC + "test_the_reduction_applies_before_resistance",
    FC + "test_an_answer_that_is_no_option_refuses",
    FC + "test_a_monk_below_level_4_has_no_slow_fall",
    FC + "test_a_monk_who_cannot_react_is_not_asked",
    *_p(
        FC,
        "test_slow_fall_refuses_where_the_reaction_is_not_established",
        "True-tracked encounter",
        "None-did not establish",
    ),
    FC + "test_slow_fall_without_a_decision_source_refuses",
    FC + "test_a_short_fall_asks_nothing",
    FC + "test_relentless_rage_is_judged_on_either_slow_fall_amount",
    FC + "test_an_unsettleable_prone_refuses_before_slow_fall_is_asked",
    *_p(FC, "test_the_stored_fall_keeps_an_established_encounter", "False", "True"),
    FC + "test_the_stored_fall_omits_an_unestablished_encounter",
    FCT + "test_slow_fall_is_asked_answered_and_applied_once_through_the_turn",
    FCT + "test_declined_slow_fall_through_the_turn_takes_the_six_and_lands_prone",
    *_p(
        FCT,
        "test_the_turn_refuses_slow_fall_where_its_reaction_is_not_handled",
        "no-reader-wired",
        "in-an-encounter",
    ),
    FCT + "test_the_pause_holds_the_die_and_the_replay_reads_the_answer",
    FCT + "test_a_reroll_of_the_fall_die_comes_before_slow_fall_and_both_replay",
]
_RING_TESTS = [
    *_p(FC, "test_an_attuned_ring_takes_no_damage_and_lands_standing", "10", "60"),
    FC + "test_an_unattuned_ring_gives_nothing_and_the_fall_rolls",
    FC + "test_an_attuned_ring_not_worn_gives_nothing",
    FC + "test_a_ring_fall_deeper_than_one_rounds_descent_refuses",
    FC + "test_the_ring_answers_before_slow_fall_is_asked",
    FC + "test_the_ring_asks_no_relentless_rage_question",
    FCT + "test_the_turn_delivers_a_ring_fall_with_no_damage_and_no_prone",
    FCT + "test_without_the_ring_the_same_fall_lands_prone",
]

#: Sentence and IDs appended to a carried row (beyond ``AC1_ADDED``).
ADDED: dict[str, tuple[str, list[str]]] = {
    _ATHLETE: (
        "Executed on {release} (C24 types its two Advantages): a Champion 3+ "
        "rolls Initiative with Advantage and enters the encounter through a "
        "delivered Turn, while a Fighter 1 or 2 recorded as a Champion gains "
        "nothing. Open: Strength (Athletics) is masked by Tactical Mind's "
        "check hold on every Fighter 2+ (M2), and the move after a Critical "
        "Hit is not executed, masked by Improved Critical's attack hold.",
        [
            CH + "test_a_champion_3_rolls_initiative_with_advantage",
            *_p(
                CH,
                "test_a_fighter_below_3_recorded_as_champion_gains_nothing_early",
                "1",
                "2",
            ),
            CH + "test_a_champion_3_ordinary_check_is_still_masked_by_tactical_mind",
            CH + "test_the_critical_hit_move_stays_masked_by_improved_critical",
            CHT + "test_a_champion_rolls_initiative_with_advantage_on_a_delivered_turn",
        ],
    ),
    _RALLY: (
        "",
        [
            CH + "test_a_bloodied_champion_18_regains_5_plus_constitution",
            *_p(
                CH,
                "test_no_regain_when_it_does_not_apply",
                "not-bloodied",
                "champion-17",
            ),
            CH + "test_the_regain_stops_at_the_maximum",
            CH + "test_preview_carries_the_regain",
            CHT + "test_heroic_rally_heals_a_bloodied_champion_18_on_a_delivered_turn",
            C24C + "test_the_turn_start_governs_what_heroic_rally_reads",
            C24C + "test_a_changed_bloodied_rule_refuses_the_turn_start",
            *_p(
                C24C,
                "test_a_changed_ceiling_refuses_the_turn_start_only",
                "override",
                "facts-removed",
            ),
            C24C + "test_the_turn_start_without_the_ceiling_is_missing_authority",
        ],
    ),
    _THAUM: (
        "",
        [
            *_order_tests("thaumaturge", "protector"),
            CHT
            + "test_a_thaumaturges_religion_check_carries_its_bonus_on_a_delivered_turn",  # noqa: E501
        ],
    ),
    _MAGIC: ("", _order_tests("magician", "warden")),
    _SLOW: ("", _SLOW_FALL_TESTS),
    _RING: ("", _RING_TESTS),
    _FALL: (
        "",
        [
            FCT + "test_the_turn_delivers_a_ring_fall_with_no_damage_and_no_prone",
            FCT + "test_without_the_ring_the_same_fall_lands_prone",
            FCT + "test_slow_fall_is_asked_answered_and_applied_once_through_the_turn",
            *_p(
                FCT,
                "test_the_turn_refuses_slow_fall_where_its_reaction_is_not_handled",
                "no-reader-wired",
                "in-an-encounter",
            ),
        ],
    ),
    _ORC: (
        "",
        [
            RE + "test_used_it_drops_to_1_hit_point_instead_and_spends_the_use",
            *_p(
                RE,
                "test_declined_or_unasked_the_drop_stands_and_nothing_is_spent",
                "drop_to_0-declined",
                "None-not_asked",
            ),
            RE + "test_spent_it_is_never_asked_and_the_drop_is_an_ordinary_one",
            RE + "test_killed_outright_or_already_at_0_is_never_offered",
            RE + "test_temporary_hit_points_absorb_first",
            RE + "test_a_hidden_drop_never_asks_absent_a_preference_it_is_saved",
            RE + "test_relentless_rage_succeeding_leaves_no_endurance_question",
            *_p(
                RE,
                "test_after_rage_fails_or_is_declined_endurance_is_offered",
                "relentless_rage-d20s0",
                "drop_to_0-d20s1",
            ),
            RE
            + "test_a_raging_orc_without_relentless_rage_keeps_its_rage_on_endurance",
            RE + "test_hidden_rage_asks_then_endurance_follows_the_preference",
            RE + "test_offered_nothing_turns_on_the_hit_points",
            RE + "test_a_finished_long_rest_restores_it_a_short_rest_does_not",
            RE + "test_a_credited_interruption_is_a_short_rest_and_keeps_it_spent",
            RE + "test_a_wolf_bite_on_the_acting_orc_asks_after_its_dice",
            RE + "test_the_question_pauses_after_the_dice_and_resumes_and_replays",
            RE + "test_a_hidden_bite_through_the_sequence_never_pauses",
            RE + "test_a_multiattack_uses_it_once_then_the_second_drop_stands",
            # Not linked: test_the_turn_guard_names_only_orcs_judged_on_hit_points
            # and test_the_question_counts_as_asked_after_dice_only_when_shown,
            # which build an untyped variant beside the typed one (C21's tracer).
            RE + "test_the_turn_no_longer_refuses_the_second_hit_on_the_acting_orc",
            RE + "test_an_answer_that_is_no_option_refuses",
            RET + "test_the_fall_asks_and_used_it_lands_at_1_hit_point_once",
            RET + "test_declined_through_the_turn_it_drops_to_0_and_keeps_the_use",
            RET + "test_spent_the_turn_asks_nothing_and_the_drop_is_delivered",
        ],
    ),
    _BLESSING: (
        "Executed on {release} (C24 types kill_temporary_hit_points): the "
        "holder's own weapon attack hit (its Graze takes the same path, with "
        "no linked witness: a Fiend holder needs Weapon Mastery) that "
        "reduces a creature the GameMaster names hostile to "
        "0 Hit Points grants Temporary Hit Points equal to the Charisma "
        "modifier plus the Warlock level, minimum 1 (the recorded term; its "
        "application is witnessed only by a mutation control), judged on the "
        "damage's "
        "final outcome (Undead Fortitude, a knockout and damage at 0 grant "
        "none). None held, they are gained; its own, the larger is kept; "
        "another source's, the player chooses on a shown attack and a hidden "
        "one keeps what is held. Guarded before any die: an attack that could "
        "drop its target without the enemy fact (missing state), and damage "
        "by anyone else that could drop a creature while a typed holder is "
        "read. Open: the 10-foot bystander clause has no route (no fact states "
        "who stands within 10 feet of the victim).",
        [
            *(
                FI + n
                for n in (
                    "test_the_holders_own_kill_grants_temporary_hit_points_with_its_source",
                    "test_a_level_20_warlock_gains_charisma_plus_its_warlock_level",
                    "test_the_amount_has_its_minimum",
                    "test_none_held_gains_without_asking",
                    "test_its_own_are_kept_when_larger_and_replaced_when_smaller",
                    "test_a_hidden_attack_never_asks_and_keeps_what_is_held",
                    "test_a_hidden_attack_with_none_held_still_gains",
                    "test_a_hit_that_leaves_the_target_standing_grants_nothing",
                    "test_a_miss_grants_nothing",
                    "test_a_knockout_leaves_it_at_1_hit_point_so_no_blessing",
                    "test_damage_to_a_creature_already_at_0_is_no_reduction",
                    "test_a_target_the_gamemaster_names_no_enemy_grants_nothing",
                    "test_undead_fortitudes_success_comes_first_so_no_blessing",
                    "test_undead_fortitude_failing_still_reduces_it_to_0",
                    "test_temporary_hit_points_on_the_target_count_against_the_drop",
                    "test_a_warlock_without_the_fiend_patron_is_no_holder",
                    "test_recording_the_fiend_below_its_gain_level_is_no_holder",
                    "test_an_attack_that_cannot_drop_its_target_needs_no_enemy_fact",
                    "test_an_attack_that_could_drop_its_target_names_whether_it_is_an_enemy",
                    "test_another_characters_attack_beside_a_holder_refuses",
                    "test_a_creatures_drop_beside_the_holder_refuses_before_any_die",
                    "test_a_creature_that_cannot_drop_its_target_beside_the_holder_rolls",
                    "test_a_creatures_attack_on_the_holder_itself_is_no_bystander_case",
                    "test_a_reduction_the_preflight_judged_out_fails_closed",
                    "test_the_judged_victims_are_those_without_a_settling_fact",
                    "test_a_temporary_hit_point_gain_records_its_source_and_absorbing_keeps_it",
                )
            ),
            *_p(
                FI,
                "test_held_from_another_source_the_player_decides",
                "dark_ones_blessing-replaced-True",
                "keep_temporary_hit_points-kept-False",
                "None-not_asked-False",
            ),
            FIT + "test_the_warlocks_kill_grants_temporary_hit_points_that_persist",
            *_p(
                FIT,
                "test_held_temporary_hit_points_are_the_players_question_answered_once",
                "take",
                "keep",
            ),
            FIT + "test_a_drop_without_the_enemy_fact_is_refused_before_any_die",
            C24C + "test_the_weapon_attack_governs_the_no_stacking_rule",
            C24C + "test_a_changed_no_stacking_rule_refuses_the_weapon_attack_only",
        ],
    ),
    _SNEAK: (
        "",
        [
            PH + "test_sneak_attack_holds_a_finesse_weapon_attack",
            *_p(
                PH,
                "test_sneak_attack_lets_a_weapon_it_cannot_use_roll",
                "club-facts0",
                "handaxe-facts1",
            ),
            PH + "test_a_delivered_turn_rolls_a_rogues_club_attack",
            PH + "test_dropping_the_sneak_attack_hold_lets_a_dagger_roll",
        ],
    ),
    _GOLIATH: (
        "Since C24 a Goliath's own attack rolls when its recorded ancestry is "
        "Cloud, Stone or Storm (benefits that change no attack it makes) and "
        "is held otherwise, with no ancestry recorded too; witnessed here: "
        "Cloud and Stone roll, Fire is held.",
        _p(
            PH,
            "test_a_goliaths_attack_is_held_only_for_an_ancestry_that_changes_it",
            "cloud_giant-False",
            "stone_giant-False",
            "fire_giant-True",
        ),
    ),
    _AURA: (
        "",
        [
            SC + "test_a_dying_paladins_own_aura_is_inactive_at_its_death_save",
            PH + "test_a_dying_paladins_own_death_save_rolls",
            PH
            + "test_a_delivered_turn_rolls_a_death_save_beside_an_incapacitated_paladin",  # noqa: E501
            PH + "test_a_delivered_turn_refuses_a_death_save_beside_an_active_paladin",
            PH + "test_an_incapacitated_paladins_aura_asks_no_bystander_question",
            PH + "test_a_timed_incapacitation_keeps_the_aura_question",
            PH + "test_a_holder_changing_this_turn_keeps_its_aura_question",
        ],
    ),
    _INSPIRATION: (
        "",
        [
            CHT
            + "test_heroic_inspiration_gained_as_the_turn_begins_rerolls_a_later_roll_of_it"  # noqa: E501
        ],
    ),
}

#: Carried note text C24 or its runtime makes untrue: (exact old text, new
#: text, why). ``{release}`` is the C24 label; edits apply after it moves.
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    _RALLY: [
        (
            "Refused on {release}: a Bloodied Champion 18's turn start fails the "
            "delivered Turn closed before any die.",
            "Executed on {release} (C24 types turn_start_hit_point_regain): a "
            "Bloodied Champion 18 with at least 1 Hit Point regains 5 plus its "
            "Constitution modifier as its turn begins, up to its maximum, shown "
            "in the preview and kept through a delivered Turn; a Champion 17, "
            "or one not Bloodied, regains nothing. A changed Bloodied rule or "
            "Hit Point ceiling refuses the turn start, and its absence is "
            "missing authority.",
            "C24 types the regain; the C23 refusal Turn now heals",
        )
    ],
    _THAUM: [
        (
            _ORDER_OLD,
            _order("Thaumaturge", "Arcana or Religion", "Protector"),
            "C24 types the bonus; the check executes it",
        )
    ],
    _MAGIC: [
        (
            _ORDER_OLD,
            _order("Magician", "Arcana or Nature", "Warden"),
            "C24 types the bonus; the check executes it",
        )
    ],
    _SLOW: [
        (
            "Refused on {release}: a fall onto a Monk 4+ fails the delivered "
            "Turn closed, with no map, sheet or audit write; a Monk 3 falls as "
            "usual.",
            "Executed on {release} outside a tracked encounter (C24 types its "
            "fall_damage_reduction and Reaction): a damaging fall onto a Monk "
            "4+ asks the player; used, the damage is reduced by five times the "
            "Monk level before Resistance (to 0, no Prone); declined, the full "
            "damage and Prone; the answer is applied once through a delivered "
            "Turn and replayed from the ledger. Not offered to a Monk 3, a Monk "
            "who cannot react, or a fall that deals no damage. Guarded before "
            "any effect: in a tracked encounter, or where no coordination "
            "reader is wired, the fall refuses naming Slow Fall. Open: Slow "
            "Fall in a tracked encounter (the fall cannot read or record the "
            "mover's Reaction).",
            "C24 types Slow Fall; outside an encounter it executes",
        )
    ],
    _RING: [
        (
            "Refused on {release}: a fall onto a wearer refuses before any effect.",
            "Executed on {release} (C24 types slowed_descent, 60 feet per "
            "round): a worn, attuned Ring takes no fall damage and leaves no "
            "Prone on a fall of up to 60 feet, the move's die kept on the "
            "record, through a delivered Turn; unattuned or not worn, the fall "
            "rolls as usual; the Ring answers before Slow Fall is asked. "
            "Guarded before any effect: a deeper fall, which lands in a later "
            "round the move does not model. Open: that deeper fall.",
            "C24 types the Ring; a fall within one round executes",
        )
    ],
    _FALL: [
        (
            "protected falls (Slow Fall, a worn Ring of Feather Falling) refuse "
            "before any effect.",
            "protected falls execute where C24 types them (a worn, attuned Ring "
            "of Feather Falling within 60 feet; Slow Fall outside a tracked "
            "encounter) and refuse before any effect elsewhere (Slow Fall in a "
            "tracked encounter or with no coordination reader, a Ring fall "
            "deeper than 60 feet).",
            "C24 types both protections",
        )
    ],
    _ORC: [
        (
            "On {release}: damage refuses before any die only where its most "
            "could drop the Orc to 0 (or the route does not know its most); a "
            "second hit in one Turn is measured from the Turn's starting Hit "
            "Points; an Orc already at 0 is not guarded.",
            "Executed on {release} (C24 types zero_hit_point_alternative and "
            "its once-per-Long-Rest use) on a creature's attack on the acting "
            "Orc and on falls (a creature's save effect takes the same path, "
            "with no linked witness here): a shown drop to 0 that does not "
            "kill outright asks the player to drop to 1 Hit Point instead; "
            "used, the use is spent until a finished Long Rest; declined or "
            "spent, the drop stands. Offered after Relentless Rage when both "
            "apply. A hidden drop never asks: with no standing preference (none "
            "can be set yet), the use is saved and the drop stands. Massive "
            "damage, an attack that kills at 0 and damage at 0 offer nothing. "
            "Guarded before any die: on a route that cannot ask (a character's "
            "weapon attack, damage to an Orc not acting), damage whose most "
            "could drop an Orc with a use left (an accepted over-refusal).",
            "C24 types the trait and its use; the acting Orc's drop executes",
        )
    ],
    _SNEAK: [
        (
            "a Rogue's weapon attack refuses before any die through a delivered "
            "Turn; an unrelated holder plays the same Turn.",
            "a Rogue's Finesse or Ranged weapon attack (a dagger) refuses "
            "before any die through a delivered Turn, while a Club or a thrown "
            "Handaxe rolls (classes.md:6966); an unrelated holder plays the "
            "same Turn. Open: the extra damage (M2).",
            "the hold is narrowed to the weapons the feature can use",
        )
    ],
    _AURA: [
        (
            "a dying subject's start-of-turn death save (the holder's own too)",
            "a dying subject's start-of-turn death save (not the holder's own: "
            "the aura is inactive while its holder is Incapacitated, "
            "classes.md:5623, so a dying Paladin's own death save rolls; a "
            "timed Incapacitation, or one the Turn could change, keeps the "
            "question)",
            "the inactive-while-Incapacitated clause is now read",
        )
    ],
    _INSPIRATION: [
        (
            "Open: gaining it, as AC1 heroic_warrior records a Champion 10's "
            "turn start silent.",
            "Since C24 a Champion 10's Heroic Warrior gain executes at its turn "
            "start (its own row), and Heroic Inspiration gained there is "
            "offered as a reroll later in the Turn. Open: its other gains (the "
            "GameMaster's award, Resourceful on a Long Rest) are not witnessed "
            "here.",
            "C24 types Heroic Warrior",
        )
    ],
}

#: Carried linked IDs renamed on this branch (old -> new, why).
RENAMED: dict[str, tuple[str, str]] = {}
#: Carried linked IDs that no longer prove the carried claim (id -> why).
DROPPED: dict[str, str] = {
    _p(
        T,
        "test_a_held_contributor_fails_the_turn_closed_before_any_die",
        "begin-turn-heroic-rally",
    )[0]: (
        "C24 executes Heroic Rally: the Bloodied Champion 18's Turn now heals "
        "(the case has left CASES)"
    ),
    SC
    + "test_a_dying_paladins_own_aura_refuses_at_its_death_save": (
        "inverted by classes.md:5623 (inactive while Incapacitated); now "
        "test_a_dying_paladins_own_aura_is_inactive_at_its_death_save"
    ),
    # These assert the C23 refusal C24 executes. Their owners have since
    # pinned them to the superseded C23 index (``_c23()``, ``_c23_orc``), where
    # they pass; a superseded release is never C24 evidence (as C23 never
    # linked ``c21_index``).
    **dict.fromkeys(
        [
            *_p(
                OCB,
                "test_a_check_the_bonus_can_change_is_refused_before_any_die",
                "arcana-thaumaturge",
                "own-thaumaturge",
                "arcana-magician",
                "own-magician",
            ),
            OCB + "test_a_grant_citing_the_bonus_role_itself_proves_nothing",
        ],
        "C24 types the Order bonus and executes the check; this now runs on C23",
    ),
    GR
    + "test_a_second_hit_on_an_orc_in_one_turn_needs_a_later_turn": (
        "C24 executes the acting Orc's drop: the second hit no longer needs a later "
        "turn (test_the_turn_no_longer_refuses_the_second_hit_on_the_acting_orc); "
        "this now runs on C23"
    ),
    GR
    + "test_only_damage_to_an_orc_above_zero_counts_toward_the_turn_guard": (
        "C24 narrows the Turn guard to Orcs judged on Hit Points; this asserts "
        "the C23 guard and now runs on C23"
    ),
}

# -- credited and partial rows ------------------------------------------------------

NEW: dict[str, tuple[str, list[str]]] = {
    "classes.fighter.champion.heroic_warrior/heroic_warrior": (
        "Executed on {release} (C24 types heroic_inspiration_turn_gain): a "
        "Champion 10+ that begins its turn in combat without Heroic "
        "Inspiration is asked whether to gain it, and the answer (taken or "
        "declined) persists through a delivered Turn; inspiration gained "
        "there is offered as a reroll later in the Turn. Out of combat, "
        "already inspired, or below Fighter 10 nothing is offered. Guarded "
        "before any die: a hidden turn start with an offer pending (asking "
        "would reveal it; no standing preference exists yet), and a dying "
        "Champion 10, refused first through Indomitable's save hold.",
        [
            *_p(
                CH,
                "test_heroic_warrior_is_the_players_to_take",
                "heroic_warrior-gained-True",
                "decline-declined-False",
                "None-not_asked-False",
            ),
            *_p(
                CH,
                "test_heroic_warrior_offers_nothing_when_it_does_not_apply",
                "holds-one",
                "out-of-combat",
                "champion-9",
                "multiclass-fighter-9",
            ),
            CH + "test_a_hidden_begin_turn_refuses_rather_than_reveal_the_offer",
            CH + "test_a_hidden_begin_turn_with_nothing_to_offer_plays",
            CH + "test_a_dying_champion_10s_death_save_refuses_before_any_question",
            *_p(
                CHT,
                "test_heroic_warrior_asks_as_the_turn_begins_and_the_answer_persists",
                "taken",
                "declined",
            ),
            CHT
            + "test_heroic_inspiration_gained_as_the_turn_begins_rerolls_a_later_roll_of_it",  # noqa: E501
        ],
    ),
}
NEW_REASON = (
    "CRD Issue 15d (#231) M1 on the recorded C24: executed where play reaches "
    "it and refused before any die or mutation elsewhere (see note); linked "
    "proof runs on that release. Not playable: M1 closes no row."
)
PARTIAL: dict[str, tuple[str, list[str]]] = {
    AC1_PARTIAL["gift_of_the_protectors"]: (
        "Partial on {release}: the holder's own drop is guarded: above 0 Hit "
        "Points, damage whose most could drop it to 0, or whose most is "
        "unknown, refuses before any die; damage that cannot drop it rolls. "
        "Open: the drop to 1 Hit Point is not executed, and the other "
        "creatures whose names the invocation protects are not recorded, so "
        "their drop to 0 is not held.",
        [PH + "test_gift_of_the_protectors_holds_a_drop_its_holder_can_answer"],
    ),
}

# -- digests ------------------------------------------------------------------------

_WHY = "C24 adds {}; {} reads it on the selected C24"
#: Every proof-bearing row whose digest C24 moves: (old, new, reason).
DIGEST_REVIEWED: dict[str, tuple[str, str, str]] = {
    _ORC: (
        "sha256:2bf33f9d78cb615bf7759fc2bbece76d1afa950dad60a49fdb411ce817e3d58b",
        "sha256:42e64b6c9cf6256f18651874ccb8eeb306c2307b2cb81ded77d00aa88c802529",
        _WHY.format(
            "zero_hit_point_alternative and uses_until_rest",
            "test_relentless_endurance_c24",
        ),
    ),
    _THAUM: (
        "sha256:8c7655e929e8ef9b4e89d8ea1b33008911e96555f756b5d57b0aadc26162889f",
        "sha256:d0fe3c5fa0201253e4c315eb9ad737e1b3764cf2303b3b0f2428787103717b41",
        _WHY.format("ability_check_bonus", "test_champion_c24"),
    ),
    _MAGIC: (
        "sha256:db93e90a6847330574b541a0a0b6238bed834c03b0ca4d64ed4ca16a3683a269",
        "sha256:1d081eee9bed437f77670fce56814cb034e8b5a4a5c9d7bd9b9f54fa62cdd4c7",
        _WHY.format("ability_check_bonus", "test_champion_c24"),
    ),
    "classes.fighter.champion.heroic_warrior/heroic_warrior": (
        "sha256:750ee93a2c601c2a2c3d80875e68a54570b67c7ededb8c7243f5fe34e2e8cca0",
        "sha256:99efdd3a8fce7b76bac348f05e963653ac33934baa14015438eb271a05db7df9",
        _WHY.format("heroic_inspiration_turn_gain", "test_champion_c24"),
    ),
    _ATHLETE: (
        "sha256:698b6fb25fd2f82450035cd23c4099e392357dd778813f0e9ab2b86b18f64161",
        "sha256:c06174bad61728f5e373d669cea6c0119974c81ebd69b83fb8f21a63f40ddfcd",
        _WHY.format("its two advantage facts", "test_champion_c24"),
    ),
    _RALLY: (
        "sha256:c62ed006f03558b5979a8f6ec388caa0b8780ddf68f3230569f6cd70489fa205",
        "sha256:824fc0149eba15b11a2f35be3e2f7338db65d2ae27a152bf915f4549de3656a9",
        _WHY.format("turn_start_hit_point_regain", "test_champion_c24"),
    ),
    _SLOW: (
        "sha256:d83ad31aa8b8ba903cd4b8c38f3cc9897e2d952a532e4d170c2a7da24aa25161",
        "sha256:c3e50b806aed4487f5d2fa54597731ea5958acf84cde9cabacaaf5804eb80e45",
        _WHY.format("fall_damage_reduction and its Reaction", "test_falls_c24"),
    ),
    _BLESSING: (
        "sha256:a6914d63164605a0ae0c0439230a8d92af4aa15ceffcf5bf0f920e96c25ad895",
        "sha256:39e56b60649a648778f8072c4007a6ba61d6f26718281d1987a91e2a237f4b4a",
        _WHY.format("kill_temporary_hit_points", "test_fiend_c24"),
    ),
    _RING: (
        "sha256:25eb97adb2c7808be3a85b54220bcf272ea7d479fbc7ba52c176bce8feb71456",
        "sha256:0c1382e51faaabc34ce72e7e1d39d0b2756e52e3105fab1f4d2895e94bb2c271",
        _WHY.format("slowed_descent", "test_falls_c24"),
    ),
}

# -- negatives ------------------------------------------------------------------------

#: C24 controls C21's tracer finds injected: each edits the selected index or
#: its binding and checks the refusal, linked beside positive evidence.
NEGATIVES: dict[str, str] = dict.fromkeys(
    [
        C24C + "test_a_changed_bloodied_rule_refuses_the_turn_start",
        *_p(
            C24C,
            "test_a_changed_ceiling_refuses_the_turn_start_only",
            "override",
            "facts-removed",
        ),
        C24C + "test_the_turn_start_without_the_ceiling_is_missing_authority",
        C24C + "test_a_changed_no_stacking_rule_refuses_the_weapon_attack_only",
    ],
    "C24 control: a governing rule is changed or removed from the index",
)


#: Linked controls that mutate a value in memory (no index rebuilt), which
#: C21's tracer cannot see. They count as negatives: no row rests on them.
MUTATION_CONTROLS: dict[str, str] = {
    FI
    + "test_the_amount_has_its_minimum": (
        "asserts the recorded terms' amount, then fiend.amount on "
        "dataclasses.replace(terms, minimum=99); the minimum's application is "
        "witnessed only by that mutation"
    ),
}


def declared_negatives() -> dict[str, str]:
    """C21's (under C23's renames), C23's and C24's declared negatives."""
    renamed = {d23.RENAMED.get(t, (t, ""))[0]: v for t, v in c21.NEGATIVES.items()}
    return {**renamed, **d23.NEGATIVES, **NEGATIVES}
