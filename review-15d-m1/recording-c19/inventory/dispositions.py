"""Record the C19 Rage batch's dispositions in the inventory (CRD Issue 15d, #231).

Run after ``scripts/srd_inventory.py generate`` on the selected C19 and after
``../../recording-c16/inventory/rebind.py``. For each row below it sets
``disposition: guarded_refusal``, its transition from the accepted
baseline's ``open``, a note, and a proof. The proof is bound to the
regenerated header and the row's generated digest, and lists exact node IDs
that read the recorded C19. It first runs every linked test, and refuses
unless all of them pass.

Why ``guarded_refusal`` and not ``playable``: ``playable`` means every legal
use is demonstrated, and the inventory models no per-level or per-variant
applicability (``docs/architecture/issue-15d-srd-playability.md``). Each row
below executes on recorded C19 where play reaches it, and has at least one
legal use that is refused precisely before any effect. Each note names both
halves. Nothing here closes a row. Codex judges whether the proof suffices.

Run from the repository root:

    python review-15d-m1/recording-c19/inventory/dispositions.py
"""

from __future__ import annotations

import sys

sys.path[:0] = ["src", "."]

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402

GUARDED = "guarded_refusal"
BINDING = (
    "package_uuid",
    "release_version",
    "projection_uuid",
    "override_set_uuid",
    "adapter_version",
    "manifest_version",
)
C19 = (
    "the recorded C19 (sha256 bac6df17…, projection 4b8a3123-…, schema 31; "
    "review-15d-m1/recording-c19/)"
)

RC = "tests/pipeline/rpg/test_rage_combat.py::"
RG = "tests/pipeline/rpg/test_rage.py::"
RE = "tests/pipeline/rpg/test_rage_entry_guards.py::"
RS = "tests/pipeline/rpg/test_rest.py::"
PUB = "tests/ingestion/mechanical/test_rage_on_published_release.py::"
TURN = "tests/pipeline/orchestrator/test_rage_turn.py::"
GUARD = "tests/pipeline/rpg/test_c19_feature_guards.py::"
ACT = "tests/pipeline/orchestrator/test_base_armor_class_turn.py::"
ACS = "tests/services/dnd5e_state/test_base_armor_class_choice.py::"
UNARMED = (
    "tests/pipeline/orchestrator/test_character_reaction_turn.py::"
    "test_an_unarmed_kael_cannot_be_offered_an_opportunity_attack"
)

UD = "classes.barbarian.unarmored_defense/unarmored_defense"
RAGE = "classes.barbarian.rage/"

#: id -> (note, tests). A priority finding's note keeps its prefix.
ROWS: dict[str, tuple[str, list[str]]] = {
    UD: (
        "priority finding: "
        + inv.PRIORITY_FINDINGS[UD]
        + ". Witnessed for the Barbarian on "
        + C19
        + ": defense._character_ac evaluates worn armor first (Unarmored Defense "
        "is then inert, still certified per subject), adds 10 + Dexterity + "
        "Constitution with a Shield allowed, and reads the player's recorded "
        "base_armor_class choice; with none recorded and the two bases "
        "differing, it refuses before any die. Refused before any effect: a "
        "Monk Unarmored Defense also held, an equipped magic item, another "
        "active effect that can change Armor Class, an override on the record "
        "(the holder only; others unaffected). Open until those uses execute.",
        [
            RC + "test_a_recorded_unarmored_defense_is_ten_plus_dexterity_and_constitution",
            RC + "test_a_recorded_default_base_is_respected_though_lower",
            RC + "test_with_no_recorded_choice_differing_bases_refuse_before_any_die[shown]",
            RC + "test_with_no_recorded_choice_differing_bases_refuse_before_any_die[hidden]",
            RC + "test_with_no_recorded_choice_equal_bases_need_none",
            RC + "test_the_recorded_choice_decides_a_real_hit[default]",
            RC + "test_the_recorded_choice_decides_a_real_hit[ud]",
            RC + "test_a_shield_keeps_unarmored_defense",
            RC + "test_armor_worn_makes_unarmored_defense_inert_whatever_the_choice[ud]",
            RC + "test_armor_worn_makes_unarmored_defense_inert_whatever_the_choice[default]",
            RC + "test_armor_worn_makes_unarmored_defense_inert_whatever_the_choice[none]",
            RC + "test_a_shield_that_ends_unarmored_defense_is_not_executed",
            RC + "test_monk_unarmored_defense_still_refuses",
            RC + "test_a_wolf_bite_on_a_raging_barbarian_is_resisted[unarmored]",
            RC + "test_a_wolf_bite_on_a_raging_barbarian_is_resisted[armored]",
            ACT + "test_the_recorded_choice_decides_an_incoming_attack_on_delivered_turns",
            ACS + "test_the_choices_follow_the_effective_typed_fact",
            ACS + "test_a_legacy_sheet_records_and_changes_it_through_the_seam",
            ACS + "test_a_choice_the_sheet_does_not_offer_writes_nothing[monk-unarmored-defense]",
            GUARD + "test_an_unarmored_defense_override_refuses_only_its_holder[unarmored]",
            GUARD + "test_an_unarmored_defense_override_refuses_only_its_holder[armored]",
        ],
    ),
    RAGE + "rage": (
        "Executed on "
        + C19
        + " by the rage operation: entry as the turn's Bonus Action, the typed "
        "uses spent and regained on typed rests, entry refused in Heavy armor "
        "before any use. Refused before any use: any equipped magic item or "
        "armor whose category is untyped, Persistent Rage held (level 15), "
        "Concentration held, an override on the record.",
        [
            RG + "test_entering_spends_a_use_and_records_a_turn_bounded_rage",
            RG + "test_a_barbarian_1_enters_on_its_two_uses",
            RG + "test_rage_is_its_own_turns_bonus_action",
            RG + "test_entry_outside_heavy_armor_spends_a_use[unarmored]",
            RG + "test_entry_outside_heavy_armor_spends_a_use[light]",
            RG + "test_entry_outside_heavy_armor_spends_a_use[medium]",
            RG + "test_entry_already_in_heavy_armor_is_refused_before_a_use_is_spent",
            RG + "test_an_override_removing_the_restriction_is_refused_as_an_override",
            RE + "test_any_equipped_magic_item_is_unverifiable_a_known_limit",
            RE + "test_entry_in_unverifiable_magic_armor_is_refused_before_a_use[3-dwarven]",
            RC + "test_persistent_rage_refuses_entry_and_a_raging_attack",
            RS + "test_the_regain_is_bound_to_the_feature_that_types_it",
            RS + "test_a_standing_rage_ends_before_its_uses_come_back",
            PUB + "test_entry_outside_heavy_armor_spends_a_use_on_the_delivered_turn[unarmored]",
            PUB + "test_entry_in_heavy_armor_fails_the_turn_and_spends_nothing",
            TURN + "test_rage_and_a_strength_option_check_on_a_delivered_turn",
        ],
    ),
    RAGE + "duration": (
        "Executed on "
        + C19
        + ": lasts to the end of the next turn, extended by the typed means (an "
        "attack roll against an enemy at the player's election, a forced save "
        "(Topple), a Bonus Action), ten minutes of GameMaster-attested time "
        "(Owner ruling A) including rest time, ended early when damage leaves "
        "the character Unconscious. Refused before any effect: an early end "
        "not recorded by an operation (Heavy armor donned, a condition a rider "
        "or a failed save would impose), Persistent Rage held.",
        [
            RG + "test_the_rage_lapses_at_the_end_of_the_next_turn_unless_extended",
            RG + "test_extensions_are_not_counted_toward_the_cap",
            RG + "test_attested_time_accumulates_and_ends_the_rage_at_600_seconds",
            RG + "test_a_typed_early_end_refuses_a_time_attestation_on_an_unrecorded_end",
            RG + "test_donning_heavy_armor_while_raging_is_the_early_end_not_the_entry_bar",
            RC + "test_the_players_choice_extends_the_rage_hit_or_miss[hit]",
            RC + "test_the_players_choice_extends_the_rage_hit_or_miss[miss]",
            RC + "test_a_topple_save_extends_only_when_it_is_actually_forced[hit-failed-save]",
            RC + "test_a_forced_save_on_a_non_enemy_does_not_extend",
            RC + "test_damage_dropping_a_raging_character_to_0_ends_the_rage_with_it",
            RC + "test_a_hit_that_paralyzes_a_raging_barbarian_refuses_before_dice",
            RC + "test_a_save_imposing_a_condition_that_ends_the_rage_keeps_it_refused[imposes0-True]",
            RC + "test_persistent_rage_refuses_entry_and_a_raging_attack",
            RS + "test_rest_time_counts_on_a_standing_rage_with_or_without_benefits[30-minutes]",
            PUB + "test_one_rage_is_extended_timed_and_ends_at_ten_minutes",
            PUB + "test_an_unextended_rage_lapses_at_the_end_of_its_next_turn",
            PUB + "test_heavy_armor_donned_while_raging_holds_the_rage_as_an_unrecorded_end",
            TURN + "test_one_rage_spans_exploration_and_combat_and_ends_at_600_seconds",
        ],
    ),
    RAGE + "strength_advantage": (
        "Executed on "
        + C19
        + ": Advantage on the raging character's Strength checks, contests and "
        "saving throws. Refused before any die: a Rage whose end went "
        "unrecorded, Persistent Rage held.",
        [
            RG + "test_athletics_has_rage_advantage_and_no_choice",
            RG + "test_a_raging_characters_saves_read_rages_typed_advantage",
            RG + "test_a_raging_strength_contest_has_rage_advantage",
            RG + "test_a_raging_check_refuses_once_the_rage_ended_unrecorded",
            RC + "test_persistent_rage_refuses_entry_and_a_raging_attack",
            TURN + "test_rage_and_a_strength_option_check_on_a_delivered_turn",
        ],
    ),
    RAGE + "damage_resistance": (
        "Executed on "
        + C19
        + ": Resistance to Bludgeoning, Piercing and Slashing damage taken while "
        "raging from creature attacks, creature save effects and falls; other "
        "types taken whole. Refused before any die: damage to a raging holder "
        "of Relentless Rage (level 11), an override on the record (the holder "
        "only). Damage from routes the runtime does not execute (spells, "
        "other characters' attacks) has no route here.",
        [
            RC + "test_physical_damage_is_halved_once[bludgeoning-4]",
            RC + "test_physical_damage_is_halved_once[piercing-4]",
            RC + "test_physical_damage_is_halved_once[slashing-4]",
            RC + "test_physical_damage_is_halved_once[fire-9]",
            RC + "test_a_wolf_bite_on_a_raging_barbarian_is_resisted[unarmored]",
            RC + "test_a_breath_on_a_raging_barbarian_reads_rage_and_takes_acid_whole",
            RC + "test_a_trample_on_a_raging_barbarian",
            RC + "test_a_raging_fall_is_halved_through_the_turn",
            RC + "test_relentless_rage_refuses_damage_to_its_raging_holder_before_any_die",
            PUB + "test_rage_resists_an_ordinary_incoming_slashing_hit",
            GUARD + "test_a_rage_override_refuses_the_raging_target_and_attacker_only",
        ],
    ),
    RAGE + "rage_damage": (
        "Executed on "
        + C19
        + ": the Barbarian Features table's bonus at the character's Barbarian "
        "level, added to a weapon attack made using Strength while raging (not "
        "doubled on a Critical Hit; none with Dexterity). The Unarmed Strike "
        "half has no route: the runtime makes no Unarmed Strike attack, and "
        "its own damage (glossary.unarmed_strike/damage_option, batch "
        "actions-pilot) is untyped and deferred (see "
        "review-15d-m1/recording-c19/inventory/"
        "addendum-2026-12-11-unarmed-strike-batch.md). Refused before any die: "
        "a raging attack by a holder of Persistent Rage.",
        [
            RC + "test_a_strength_hit_adds_rage_damage_as_a_shown_modifier",
            RC + "test_rage_damage_is_the_column_at_the_barbarian_level[1-2]",
            RC + "test_rage_damage_is_the_column_at_the_barbarian_level[8-2]",
            RC + "test_rage_damage_is_the_column_at_the_barbarian_level[9-3]",
            RC + "test_rage_damage_is_the_column_at_the_barbarian_level[14-3]",
            RC + "test_a_critical_hit_doubles_the_dice_not_rage_damage",
            RC + "test_a_dexterity_finesse_attack_gets_no_rage_damage",
            RC + "test_a_strength_finesse_attack_gets_rage_damage",
            RC + "test_the_damage_shows_rage_damage_and_the_view_hides_the_enemy_fact",
            RC + "test_persistent_rage_refuses_entry_and_a_raging_attack",
            UNARMED,
        ],
    ),
    RAGE + "no_concentration_or_spells": (
        "Guarded on "
        + C19
        + ": entering Rage while the character's own state records "
        "Concentration is refused before any use (the consequence for "
        "Concentration already held is not executed); another caster's "
        "Concentration does not bar entry. No spell is cast by the runtime, "
        "so the spellcasting prohibition has no route.",
        [
            RC + "test_concentrating_still_refuses_entry",
            RE + "test_a_concentrating_character_is_refused_entry_before_a_use[0-self]",
            RE + "test_a_concentrating_character_is_refused_entry_before_a_use[0-none]",
            RE + "test_a_concentrating_character_is_refused_entry_before_a_use[3-self]",
            RE + "test_a_concentrating_character_is_refused_entry_before_a_use[3-none]",
            RE + "test_a_spell_another_caster_maintains_does_not_bar_entry[another-casters-concentration]",
            RE + "test_a_spell_another_caster_maintains_does_not_bar_entry[received]",
        ],
    ),
    "classes.barbarian.persistent_rage/persistent_rage": (
        "Higher level (Barbarian 15), not executed. A holder is refused "
        "entering Rage and a raging attack before any use or die (rage.py).",
        [RC + "test_persistent_rage_refuses_entry_and_a_raging_attack"],
    ),
    "classes.barbarian.relentless_rage/relentless_rage": (
        "Higher level (Barbarian 11), not executed. Damage to a raging holder "
        "is refused before any die and before any mutation (rage.py).",
        [
            RC + "test_relentless_rage_refuses_a_drop_to_0_before_any_mutation",
            RC + "test_relentless_rage_refuses_damage_to_its_raging_holder_before_any_die",
        ],
    ),
}

_REST_REFUSALS = (
    "Refused before any effect: a start or finish in combat or a turn, "
    "Unconscious, another active effect, each untyped benefit that would "
    "change the character, an override on a rest authority."
)
_REST = (
    "Executed on " + C19 + " by the rest operation (GameMaster-attested steps). "
)
REST_ROWS: dict[str, tuple[str, list[str]]] = {
    "glossary.short_rest/short_rest": (
        _REST + "The typed hour and light activity." + " " + _REST_REFUSALS,
        [
            RS + "test_a_short_rest_is_named_by_code_and_finishes_after_its_typed_hour",
            RS + "test_a_short_rest_is_kept_to_light_activity",
            RS + "test_no_bare_or_stale_rest_is_finished_twice_or_across_kinds",
            RS + "test_a_rest_step_is_taken_outside_combat_and_any_turn",
            TURN + "test_a_short_rest_on_delivered_turns_ends_a_rage_and_gives_its_use_back",
        ],
    ),
    "glossary.short_rest/starting": (
        _REST + "The typed Hit Points needed to start." + " " + _REST_REFUSALS,
        [
            RS + "test_start_judges_the_typed_hit_points_now_and_one_rest_runs_at_a_time",
            RS + "test_the_superseded_c18_types_no_rest_start",
        ],
    ),
    "glossary.short_rest/interruptions": (
        _REST + "Initiative, damage and a spell other than a cantrip stop it; "
        "an interrupted Short Rest confers nothing." + " " + _REST_REFUSALS,
        [
            RS + "test_an_interrupted_short_rest_is_over_with_nothing",
            RS + "test_damage_stops_the_rest_and_only_code_names_it",
            RS + "test_initiative_stops_each_rollers_own_rest",
            RS + "test_the_scene_shows_the_rest_in_progress_and_what_stopped_it",
        ],
    ),
    "glossary.short_rest/benefits": (
        _REST + "A finished Short Rest gives back typed feature uses (Rage). "
        "Spending Hit Point Dice (prose) is refused by name; declining runs."
        + " "
        + _REST_REFUSALS,
        [
            RS + "test_hit_point_dice_and_options_are_the_players",
            RS + "test_a_standing_rage_ends_before_its_uses_come_back",
            RS + "test_the_regain_is_bound_to_the_feature_that_types_it",
            RS + "test_a_use_whose_recovery_is_not_typed_refuses_by_name",
        ],
    ),
    "glossary.long_rest/long_rest": (
        _REST + "The typed 8 hours within the typed sleep and light activity."
        + " "
        + _REST_REFUSALS,
        [
            RS + "test_a_long_rest_finishes_only_within_its_typed_sleep_and_activity",
            RS + "test_the_owners_worked_case",
            RS + "test_the_episode_survives_reload_and_a_replay_credits_nothing",
            TURN + "test_a_rest_episode_spans_delivered_turns_and_gives_rages_back",
            PUB + "test_a_long_rest_stopped_at_70_then_10_minutes_credits_one_rage_and_inspires",
            PUB + "test_a_house_rule_on_a_rest_authority_fails_closed_before_any_write[long-rest-procedure]",
        ],
    ),
    "glossary.long_rest/starting": (
        _REST + "The typed Hit Points needed to start." + " " + _REST_REFUSALS,
        [
            RS + "test_start_judges_the_typed_hit_points_now_and_one_rest_runs_at_a_time",
            RS + "test_the_superseded_c18_types_no_rest_start",
        ],
    ),
    "glossary.long_rest/interruptions": (
        _REST + "Initiative, damage, a spell other than a cantrip and the typed "
        "hour of exertion stop it; after a fresh typed hour it confers a Short "
        "Rest's benefits." + " " + _REST_REFUSALS,
        [
            RS + "test_an_hour_of_exertion_is_measured_apart_from_the_rest",
            RS + "test_damage_stops_the_rest_and_only_code_names_it",
            RS + "test_initiative_stops_each_rollers_own_rest",
            RS + "test_the_owners_worked_case",
            TURN + "test_a_long_rest_stopped_at_70_then_10_minutes_credits_once_and_inspires",
            PUB + "test_initiative_stops_a_long_rest_and_its_rage_comes_back_before_combat_turns[already-inspired]",
        ],
    ),
    "glossary.long_rest/resuming": (
        _REST + "Resuming adds the typed hour per interruption." + " " + _REST_REFUSALS,
        [
            RS + "test_a_fresh_hour_after_resuming_qualifies_again",
            RS + "test_rage_time_attested_while_interrupted_is_the_resumed_base",
            RS + "test_the_owners_worked_case",
        ],
    ),
    "glossary.long_rest/benefits": (
        _REST + "All lost Hit Points restored and typed feature uses regained. "
        "Refused by name when they would change the character: spent Hit "
        "Point Dice, Exhaustion, temporary Hit Points, a reduced maximum or "
        "ability score, spell slots, an optional change taken."
        + " "
        + _REST_REFUSALS,
        [
            RS + "test_untyped_long_rest_benefits_refuse_by_name_but_a_short_rest_runs[_temporary-temporary Hit Points]",
            RS + "test_untyped_long_rest_benefits_refuse_by_name_but_a_short_rest_runs[_spent_dice-spent Hit Point Dice]",
            RS + "test_untyped_long_rest_benefits_refuse_by_name_but_a_short_rest_runs[<lambda>-Exhaustion]",
            RS + "test_slots_are_refused_only_by_the_rest_that_returns_them",
            RS + "test_another_active_effect_refuses_the_benefits",
            RS + "test_a_high_elfs_cantrip_is_an_option_asked",
            RS + "test_hit_point_dice_and_options_are_the_players",
            RS + "test_the_owners_worked_case",
        ],
    ),
    "glossary.long_rest/frequency": (
        _REST + "A Long Rest starts only the typed 16 hours after the last "
        "ended." + " " + _REST_REFUSALS,
        [RS + "test_a_long_rest_starts_the_typed_16_hours_after_the_last_ended"],
    ),
    "character_origins.elf/trance": (
        _REST + "An Elf finishes a Long Rest in the typed 4 hours of trance "
        "(plus the typed hour per interruption); the ordinary Long Rest stays "
        "the Elf's; a non-Elf has no trance. An override on the Elf record "
        "refuses only that species' rest." + " " + _REST_REFUSALS,
        [
            RS + "test_an_elf_finishes_a_long_rest_in_four_hours_of_trance",
            GUARD + "test_species_overrides_refuse_only_that_species_rest",
        ],
    ),
    "character_origins.human/resourceful": (
        _REST + "A Human gains Heroic Inspiration on finishing a Long Rest, in "
        "the same record; none on a Short Rest or an interrupted Long Rest. "
        "Refused before any write: an untyped gain that would change the "
        "character, an override on the Human record (that species only)."
        + " "
        + _REST_REFUSALS,
        [
            RS + "test_human_resourceful_gives_heroic_inspiration_in_the_same_record",
            RS + "test_resourceful_fails_safe_on_its_authority_and_state",
            RS + "test_an_inspired_humans_duplicate_is_lost_unasked",
            PUB + "test_a_house_rule_on_a_rest_authority_fails_closed_before_any_write[human-resourceful]",
            GUARD + "test_species_overrides_refuse_only_that_species_rest",
        ],
    ),
    "play.d20_tests/only_one_heroic_inspiration": (
        _REST + "The limit of one, in the rest's governing set: a Human's "
        "duplicate is lost unasked (one player character in the group). "
        "Heroic Inspiration gained any other way, and giving it to another "
        "player character, have no route here." + " " + _REST_REFUSALS,
        [
            RS + "test_an_inspired_humans_duplicate_is_lost_unasked",
            RS + "test_the_limit_is_a_governing_component_of_rest[held]",
            RS + "test_the_limit_is_a_governing_component_of_rest[legacy]",
            RS + "test_the_limit_is_a_governing_component_of_rest[not]",
        ],
    ),
}
ROWS |= REST_ROWS

REASON = (
    "CRD Issue 15d (#231) C19 Rage batch: on the recorded, selected C19 the "
    "runtime executes this where play reaches it and refuses the rest "
    "precisely before any effect (see note); linked proof runs on that release."
)


def main() -> None:
    inventory = inv.load_inventory()
    rows = {r["id"]: r for r in inventory["rows"]}
    tests = sorted({t for _, ts in ROWS.values() for t in ts})
    evidence = inv.run_evidence(tests)
    failed = {t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED}
    print("linked tests", len(tests), "not passed", failed)
    if failed:
        raise SystemExit("refused: a linked test did not pass")
    header = inventory["header"]
    for ident, (note, linked) in sorted(ROWS.items()):
        row = rows[ident]
        if row["disposition"] not in ("open", GUARDED):
            raise SystemExit(f"refused: {ident} is {row['disposition']}")
        row["disposition"] = GUARDED
        row["transition"] = {"from": "open", "to": GUARDED, "reason": REASON}
        row["note"] = note
        row["proof"] = {
            **{k: header[k] for k in BINDING},
            "digest": row["digest"],
            "tests": sorted(linked),
        }
        print("guarded", ident, len(linked))
    inv.INVENTORY_PATH.write_text(
        inv.serialize_inventory(inventory), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
