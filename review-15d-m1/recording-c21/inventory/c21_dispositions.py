"""What the C21 inventory migration carries, credits and holds (CRD Issue 15d,
#231): data and planning only, with no I/O beyond reading the C20 script and
the linked test files. ``migrate.py`` runs it.

- **Carried.** The 25 rows the accepted C20 baseline guards keep
  ``guarded_refusal`` and their evidence. Each note's C20 label becomes the
  C21 one, and each proof is rebound to the C21 header. A carried row whose
  digest C21 moves is refused until it is reviewed (``DIGEST_REVIEWED``).
- **Credited (``NEW``).** Rows C21 newly makes executable, moved from
  ``open`` with a recorded transition and only real release evidence.
- **Held (``HELD``).** Rows reviewed for C21 that stay ``open`` with no
  proof, each with the gap that keeps it open.

The C20 scripts (``../../recording-c20/inventory/``) are read, never changed.
"""

from __future__ import annotations

import ast
import importlib.util
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

GUARDED = "guarded_refusal"
BINDING = (
    "package_uuid",
    "release_version",
    "projection_uuid",
    "override_set_uuid",
    "adapter_version",
    "manifest_version",
)
#: The header C21 must regenerate. The rest of it (digest, projection) comes
#: from the generated header of the selected release, not from the candidate.
EXPECTED_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c21.json",
    "representation_schema": "5d-representation-schema-33",
}
#: The accepted baseline: the recorded C20 inventory (``c4bd64e8``, merged by
#: #249 as ``6ed68bdf``) with its 25 guarded rows.
BASELINE_HEADER = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c20.json",
    "oracle_sha256": (
        "sha256:a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389"
    ),
    "projection_uuid": "70905440-dfe9-593e-a927-e3cef67b3df0",
    "representation_schema": "5d-representation-schema-32",
}
BASELINE_GUARDED = 25
C20_SCRIPT = (
    Path(__file__).resolve().parents[2] / "recording-c20/inventory/dispositions.py"
)

#: Notes that say what C20 added. They stay true on C21, said as history.
REWORDED = {"On C20 ": "Since C20 "}
#: Linked tests that prove a C20-only behaviour; none found on 13 December
#: 2026 (the 241 linked IDs scanned). Dropped from the carried proofs.
C20_ONLY: frozenset[str] = frozenset()
#: Linked tests renamed when the pins move to C21 (old ID -> new ID), e.g.
#: ``test_setup_records_a_real_barbarian_on_the_selected_c20[11]``. Fill
#: from ``pytest --collect-only`` on the selected C21.
RENAMED: dict[str, str] = {}
#: Carried rows whose digest C21 moves, after their claim is re-reviewed.
DIGEST_REVIEWED: frozenset[str] = frozenset()
#: Injected rule evidence: code that replaces what the selected release
#: says. A linked test is refused if its own body, or any helper, fixture
#: (autouse, imported or from a conftest) or module name it reaches, holds
#: one of these. Dice, clocks and stores scripted by the harness are not
#: rule evidence and stay allowed.
INJECTION = re.compile(
    r"""setattr\(\s*[\w.]+\s*,\s*["']facts_of["']"""  # a patched fact reader
    r"|replace\([^()]*\brecords\s*="  # an index rebuilt with other records
    r"|\bEffectiveFact\("  # a fact minted in the test
    r"|(?:del|set)item\(\s*[\w.]*\.[A-Z][A-Z_]+\b"  # a runtime registry edited
    r"|\bc2\d_variant\b|\bc2\d_fixture\b|\bsimulated_\w+"  # the retired seams
)
#: Simulation the pattern cannot see, found by review: a faked runtime step.
SIMULATED_NODES = frozenset(
    {
        "tests/pipeline/orchestrator/test_relentless_fall_turn.py::"
        "test_a_mismatched_prone_on_landing_refuses_before_relentless_is_asked",
    }
)

# Test files, as collected on the selected C21 (a6e4d3b7).
U = "tests/ingestion/mechanical/test_creature_uses_on_published_release.py::"
DS = "tests/pipeline/rpg/test_danger_sense.py::"
SN = "tests/pipeline/rpg/test_shape_negatives.py::"
RG = "tests/pipeline/rpg/test_regeneration.py::"
UP = "tests/ingestion/mechanical/test_undead_fortitude_on_published_release.py::"
UF = "tests/pipeline/rpg/test_undead_fortitude.py::"
SC = "tests/pipeline/rpg/test_save_contributor_discovery.py::"
CE = "tests/pipeline/rpg/test_creature_effects.py::"
RC = "tests/pipeline/rpg/test_rest_creature.py::"
RP = "tests/ingestion/mechanical/test_creature_rest_on_published_release.py::"
RT = "tests/pipeline/orchestrator/test_creature_rest_turn.py::"
FT = "tests/pipeline/orchestrator/test_relentless_fall_turn.py::"

#: Injected tests that may be linked, each a declared negative control: it
#: witnesses a refusal, never what a release types. A row is never proved by
#: negatives alone. The first ten were linked and accepted at C20.
NEGATIVES: dict[str, str] = {
    **dict.fromkeys(
        [
            "tests/pipeline/rpg/test_order_check_bonus.py::"
            "test_a_role_with_no_typed_grant_is_missing_authority",
            "tests/pipeline/rpg/test_rage.py::"
            "test_an_override_removing_the_restriction_is_refused_as_an_override",
            "tests/pipeline/rpg/test_rage.py::"
            "test_donning_heavy_armor_while_raging_is_the_early_end_not_the_entry_bar",
            "tests/pipeline/rpg/test_rage_combat.py::"
            "test_a_shield_that_ends_unarmored_defense_is_not_executed",
            "tests/pipeline/rpg/test_relentless_persistent_rage.py::"
            "test_the_hit_points_are_held_under_the_effective_maximum",
            "tests/pipeline/rpg/test_rest.py::"
            "test_resourceful_fails_safe_on_its_authority_and_state",
            *(
                "tests/pipeline/rpg/test_rest.py::"
                f"test_the_limit_is_a_governing_component_of_rest[{p}]"
                for p in ("held", "legacy", "not")
            ),
            "tests/services/dnd5e_state/test_base_armor_class_choice.py::"
            "test_the_choices_follow_the_effective_typed_fact",
        ],
        "C20-accepted control: an override, variant or absent authority built "
        "in memory, refused or read as the note says",
    ),
    **dict.fromkeys(
        [
            SN + f"test_another_typed_danger_sense_shape_refuses[{p}]"
            for p in (
                "facts0-None",
                "facts1-applies_when1",
                "facts2-applies_when2",
                "facts3-applies_when3",
                "facts4-applies_when4",
            )
        ],
        "a Danger Sense shape no release records refuses",
    ),
    SN
    + "test_a_regeneration_shape_not_executed_here_refuses": (
        "a Regeneration shape no release records refuses"
    ),
    SN
    + "test_an_undead_fortitude_shape_not_executed_here_refuses": (
        "an Undead Fortitude shape no release records refuses"
    ),
    RG
    + "test_the_preflight_checks_every_rule_the_edge_could_read_at_0": (
        "a rule the turn-start edge reads, removed, refuses"
    ),
    SC
    + "test_an_untyped_gain_level_keeps_the_hold": (
        "a gain level the release does not type keeps the hold"
    ),
}

#: Evidence C21 adds to a carried row: a note sentence and node IDs.
FALL_AURAS = [
    FT + f"test_a_holder_on_the_movers_map_refuses_before_the_question[{p}]"
    for p in ("placed0-reach", "placed1-reach", "placed2-coarsely")
] + [
    FT + "test_no_holder_on_the_map_asks_the_question[holders0]",
    FT + "test_no_holder_on_the_map_asks_the_question[holders1]",
    FT + "test_a_holder_whose_aura_cannot_change_the_save_is_no_question[holder0]",
    FT + "test_a_holder_whose_aura_cannot_change_the_save_is_no_question[holder1]",
    FT + "test_unread_holders_refuse_rather_than_omit",
    FT + "test_a_fall_that_brings_no_save_reads_no_aura",
    FT + "test_the_turn_refuses_a_covered_fall_and_leaves_nothing_pending",
    FT + "test_an_out_of_range_holder_leaves_the_turn_and_its_replay_as_before",
]
RELENTLESS_AURAS = [
    SC + "test_relentless_rages_save_an_aura_covers_refuses_before_any_die" f"[{p}]"
    for p in ("None-missing_state", "holder-unsupported_capability")
]
CREATURE_REST = [
    RC + "test_a_short_rest_gives_back_a_recharge_and_a_long_rest_the_daily_use",
    RC + "test_the_rest_is_timed_named_once_and_never_resets_twice",
    RC + "test_the_gamemasters_scene_shows_the_creatures_rest_in_progress",
    RC + "test_the_gamemaster_answers_for_the_creature_and_untyped_benefits_refuse",
    RC + "test_only_a_creature_of_the_story_is_named_and_never_a_dead_one",
    RC + "test_a_creature_rests_outside_combat_and_any_turn",
    RC + "test_unrecorded_uses_stay_unknown_until_a_rest_gives_every_one_back",
    RC + "test_a_recharge_only_creature_is_known_after_a_short_rest",
    RC + "test_legendary_uses_keep_an_unrecorded_creature_unknown",
    RC + "test_uses_are_recorded_whole_only_for_an_unrecorded_creature",
    RP + "test_a_vrocks_long_rest_gives_back_its_daily_screech",
    RP + "test_a_hidden_creature_rest_reaches_no_one_but_the_gamemaster",
    RP + "test_a_shown_creature_rest_gives_the_writer_its_label_alone",
    RT + "test_a_vrocks_rests_on_delivered_turns_give_back_its_uses",
    RT + "test_a_hidden_creature_rest_reaches_no_one_but_the_gamemaster",
    RT + "test_a_shown_creature_rest_gives_the_writer_its_label_alone",
    RT + "test_a_refused_hidden_creature_rest_names_nothing_hidden",
]
CREATURE_REST_STOPS = [
    RC + "test_damage_and_initiative_stop_the_creatures_own_rest",
    RC + "test_another_creature_and_the_character_are_not_touched",
    RP + "test_rests_stay_each_subjects_own_through_combat_entry",
    RT + "test_rests_stay_each_subjects_own_through_combat_entry",
]
_CREATURE_REST = (
    "Since C21, a creature's rest, named and attested by the GameMaster, runs "
    "the same typed episode: a Short or Long Rest gives back its Recharge "
    "entries and a Long Rest its X/Day uses; untyped benefits refuse; uses "
    "never recorded stay unknown until a rest gives every one back; a hidden "
    "creature rest reaches only the GameMaster."
)
ADDED: dict[str, tuple[str, list[str]]] = {
    "classes.barbarian.relentless_rage/relentless_rage": (
        "Since C21, also refused before any die when an ally's aura could "
        "change the save (a holder named in range, on the mover's map, or "
        "holders unread); an out-of-range holder, one whose aura cannot change "
        "it, or a fall that brings no save leaves the question as before.",
        [
            *RELENTLESS_AURAS,
            SC + "test_a_raging_relentless_holder_may_save_at_zero",
            *FALL_AURAS,
        ],
    ),
    "glossary.short_rest/benefits": (_CREATURE_REST, CREATURE_REST),
    "glossary.long_rest/benefits": (_CREATURE_REST, CREATURE_REST),
    "glossary.long_rest/interruptions": (
        "Since C21, damage or Initiative stops a creature's own rest and no "
        "other subject's.",
        CREATURE_REST_STOPS,
    ),
}

DANGER_SENSE = "classes.barbarian.danger_sense/danger_sense"
ZOMBIE_TESTS = [
    *(
        UP + f"test_a_reduced_zombie_saves_to_1_hit_point_or_dies[{p}]"
        for p in (
            "15-True-monsters.zombies.zombie",
            "15-True-monsters.zombies.ogre_zombie",
            "2-False-monsters.zombies.zombie",
            "2-False-monsters.zombies.ogre_zombie",
        )
    ),
    UP + "test_a_critical_hit_gives_no_save",
    UP + "test_each_zombie_saves_for_itself_and_the_survivor_reloads_at_1",
    UP + "test_a_hidden_throw_keeps_the_zombies_save_off_player_surfaces",
    UP + "test_a_player_rolled_throw_rolls_the_zombies_save_on_the_backend_once",
    UP + "test_a_melee_hit_declined_as_knockout_rolls_the_save_once",
    UF + "test_both_zombie_profiles_type_the_same_executable_save"
    "[monsters.zombies.zombie]",
    UF + "test_both_zombie_profiles_type_the_same_executable_save"
    "[monsters.zombies.ogre_zombie]",
    UF + "test_a_creature_without_the_trait_and_a_character_have_none",
    UF + "test_the_save_is_against_5_plus_the_damage_taken[15-True]",
    UF + "test_the_save_is_against_5_plus_the_damage_taken[5-False]",
    UF + "test_a_critical_hit_excludes_the_save",
    UF + "test_radiant_damage_excludes_the_save[radiant]",
    UF + "test_radiant_damage_excludes_the_save[radiant_part]",
    UF + "test_a_radiant_part_of_0_does_not_exclude_it",
    UF + "test_it_triggers_only_on_a_reduction_to_0[not_reduced_to_0]",
    UF + "test_it_triggers_only_on_a_reduction_to_0[exactly_to_0]",
    UF + "test_a_knockout_is_not_a_reduction_to_0",
    UF + "test_a_zombie_treated_as_a_character_saves_before_falling_unconscious",
    UF + "test_massive_damage_to_a_character_treated_zombie_is_saved_against",
    UF + "test_damage_at_0_hit_points_does_not_reduce_it_to_0",
    UF + "test_an_attacks_own_death_at_0_refuses_at_the_seam",
    UF + "test_an_attacks_own_death_at_0_against_a_zombie_refuses_before_any_die",
    SC + "test_an_undead_fortitude_target_may_save_at_zero[monsters.zombies.zombie]",
    SC + "test_an_undead_fortitude_target_may_save_at_zero"
    "[monsters.zombies.ogre_zombie]",
    *(
        SC + "test_undead_fortitudes_save_an_aura_covers_refuses_before_any_die"
        f"[{p}-monsters.zombies.{z}]"
        for p in ("None-missing_state", "holder-unsupported_capability", "none-None")
        for z in ("zombie", "ogre_zombie")
    ),
    SN + "test_an_undead_fortitude_shape_not_executed_here_refuses",
]
_ZOMBIE = (
    "Executed on {release} (Undead Fortitude; both Zombie profiles carry the "
    "same typed fact): when damage reduces the zombie to 0 Hit Points it makes "
    "a Constitution saving throw (DC 5 plus the damage taken) and drops to 1 "
    "Hit Point on a success; no save when the damage is Radiant (wholly or in "
    "part) or from a Critical Hit. A knockout, or damage at 0, is no such "
    "reduction; a zombie treated as a character saves before it would fall "
    "Unconscious, massive damage included. Each zombie saves for itself and "
    "the survivor reloads at 1; a hidden throw stays off player surfaces and a "
    "player-rolled story rolls the zombie's save on the backend once. Refused "
    "before any die: an ally's aura that could change the save (named in "
    "range, or holders unread), an attack whose own rule kills at 0 (the "
    "Gibbering Mouther's Bite), a shape the release does not record "
    "(negative control)."
)
REGEN_ONI = [
    RG + "test_each_of_the_four_entries_reads_as_its_typed_fact[monsters.oni.oni]",
    RG + "test_a_selected_release_that_types_it_agrees[monsters.oni.oni]",
    RG + "test_the_oni_still_dies_at_0",
    RG + "test_it_regains_its_typed_hit_points_up_to_its_maximum"
    "[monsters.oni.oni-50-60]",
    RG + "test_only_a_deferred_death_is_settled_at_the_turns_start"
    "[monsters.oni.oni-False]",
]
NEW: dict[str, tuple[str, list[str]]] = {
    DANGER_SENSE: (
        "Executed on {release} (Barbarian 2 and up): Advantage on the holder's "
        "Dexterity saving throws unless it has the Incapacitated condition, "
        "shown or hidden, alone or through Paralyzed, Stunned, Unconscious or "
        "Petrified; Blinded, Deafened, Prone and Frightened keep it, "
        "Restrained's Disadvantage cancels it to a normal roll, and it stands "
        "beside Rage's. Witnessed on creature save effects: the Hell Hound's "
        "Fire Breath through delivered turns, an Elephant's Trample. None at "
        "Barbarian 1 or on other saves. Refused before any die: an override on "
        "the feature, a shape the release does not record (negative controls). "
        "Dexterity saves the runtime does not execute (spells, traps, hazards) "
        "have no route here.",
        [
            U + "test_danger_sense_on_a_monsters_dexterity_save[barbarian-2]",
            U + "test_danger_sense_on_a_monsters_dexterity_save[blinded-keeps-it]",
            U + "test_danger_sense_on_a_monsters_dexterity_save[incapacitated]",
            U + "test_danger_sense_on_a_monsters_dexterity_save[barbarian-1]",
            U + "test_danger_sense_leaves_a_strength_save_alone",
            *(
                DS + f"test_a_barbarian_2_plus_has_advantage_on_dexterity_saves[{n}]"
                for n in (2, 5, 20)
            ),
            DS + "test_a_barbarian_1_has_not_gained_it",
            *(
                DS + f"test_other_saves_are_untouched[{a}]"
                for a in ("strength", "constitution", "intelligence", "wisdom")
            ),
            DS + "test_other_saves_are_untouched[charisma]",
            DS + "test_incapacitated_has_no_advantage[visible]",
            DS + "test_incapacitated_has_no_advantage[hidden]",
            *(
                DS + "test_a_condition_bringing_incapacitated_fails_without_advantage"
                f"[{k}]"
                for k in ("paralyzed", "stunned", "unconscious", "petrified")
            ),
            *(
                DS + f"test_other_conditions_keep_it[{k}]"
                for k in ("blinded", "deafened", "prone", "frightened")
            ),
            DS + "test_restrained_cancels_it_to_a_normal_roll",
            DS + "test_it_and_rage_both_apply_while_raging",
            DS + "test_the_selected_release_types_the_agreed_shape",
            DS + "test_an_override_on_the_feature_refuses",
            DS + "test_a_prone_barbarian_2_saves_against_trample_with_advantage",
            DS + "test_a_prone_and_incapacitated_barbarian_saves_against_trample"
            "_normally",
            *(t for t in NEGATIVES if "danger_sense_shape" in t),
        ],
    ),
    "monsters.zombies.zombie/traits": (_ZOMBIE, ZOMBIE_TESTS),
    "monsters.zombies.ogre_zombie/traits": (_ZOMBIE, ZOMBIE_TESTS),
    "monsters.oni.oni/traits": (
        "Executed on {release} (Regeneration, its only trait): at the start of "
        "each of its turns the Oni regains 10 Hit Points, up to its maximum, "
        "if it has at least 1. At 0 it dies as any creature does; its turn's "
        "start settles no deferred death. Witnessed at the damage seam and the "
        "turn-start reader, the reader the Troll's delivered turns exercise.",
        REGEN_ONI,
    ),
    "classes.warlock.fiend_patron.dark_ones_own_luck/dark_ones_own_luck": (
        "Refused on {release}: from Warlock 6, a Fiend Warlock's saving throws "
        "and ability checks refuse before any die (the d10 the player may add "
        "is not executed); at Warlock 3 and 5 they roll as usual. Witnessed at "
        "the save and check preparers; no delivered turn is linked. A gain "
        "level the release does not type keeps the hold (negative control).",
        [
            *(
                SC + f"test_dark_ones_own_luck_holds_from_warlock_6[{p}]"
                for p in ("3-False", "5-False", "6-True")
            ),
            SC + "test_a_check_contributor_is_held_from_its_gain_level[classes."
            "warlock-classes.warlock.fiend_patron-classes.warlock.fiend_patron."
            "dark_ones_own_luck-6]",
            SC + "test_a_level_3_fiend_makes_its_check",
            SC + "test_every_held_subclass_contributor_types_one_gain_level",
            SC + "test_an_untyped_gain_level_keeps_the_hold",
        ],
    ),
    "classes.ranger.hunter.defensive_tactics/defensive_tactics": (
        "Refused on {release}: from Ranger 7 a Hunter's Armor Class refuses "
        "(the chosen defense is not executed); a level-3 Hunter's Armor Class "
        "is read as usual. Witnessed at the character Armor Class reader an "
        "attack's target resolves through; no delivered attack is linked.",
        [SC + "test_a_level_3_hunters_armor_class_is_read"],
    ),
}
NEW_REASON = (
    "CRD Issue 15d (#231) C21: on the recorded, selected C21, executed by the "
    "runtime where play reaches it and refused precisely before any incorrect "
    "result elsewhere (see note); linked proof runs on that release."
)

_REGEN = [
    RG + "test_typed_regeneration_lifts_the_hold_but_misty_escape_keeps_it",
    RG + "test_ordinary_damage_is_unchanged_and_marks_nothing",
    RG + "test_acid_or_fire_taken_marks_its_next_turn[acid]",
    RG + "test_acid_or_fire_taken_marks_its_next_turn[fire]",
    RG + "test_a_fire_part_of_0_marks_nothing",
    *(
        RG + f"test_a_troll_reduced_to_0_falls_unconscious_and_lives[{p}]"
        for p in ("drop", "massive", "attack_kills_at_0", "critical")
    ),
    RG + "test_damage_at_0_is_no_death_save_failure_and_no_death[False]",
    RG + "test_damage_at_0_is_no_death_save_failure_and_no_death[True]",
    RG + "test_a_troll_at_0_with_no_hit_point_to_regain_dies_without_waking",
    RG + "test_above_0_at_its_effective_maximum_it_regains_nothing_and_writes_nothing",
    RG + "test_a_suppressed_troll_at_0_dies_and_the_mark_clears",
    RG + "test_a_suppressed_troll_above_0_does_not_regain_and_recovers_next_turn",
    RG + "test_the_mark_survives_a_reload_and_a_replay_is_a_no_op",
    RG + "test_a_dead_troll_does_nothing_and_an_ordinary_creature_has_no_trait",
    RG + "test_independent_trolls_keep_their_own_marks",
    RG + "test_a_repeated_begin_turn_on_the_same_reading_settles_the_same_way",
    RG + "test_prone_is_possible_at_the_turns_start_only_while_it_may_wake",
    RG + "test_an_overridden_troll_template_refuses_at_its_turns_start",
    RG + "test_a_troll_bound_to_another_release_refuses_at_its_turns_start",
    RG + "test_the_begin_turn_edge_kills_a_suppressed_troll_at_0_without_a_save",
    RG + "test_prone_is_a_possible_condition_of_a_troll_waking_at_its_turn",
    RG + "test_the_preflight_checks_every_rule_the_edge_could_read_at_0",
    SC + "test_a_troll_at_zero_makes_no_death_save_to_cover",
    SN + "test_a_regeneration_shape_not_executed_here_refuses",
]


def _regen(template: str, *more: str) -> list[str]:
    """The shared Regeneration evidence plus *template*'s own parameters."""
    own = [
        RG + f"test_each_of_the_four_entries_reads_as_its_typed_fact[{template}]",
        RG + f"test_a_selected_release_that_types_it_agrees[{template}]",
    ]
    return [*own, *more]


_TROLL_REGEN = (
    "Regeneration executed: {hp} Hit Points at the start of each of its turns, "
    "up to its maximum; Acid or Fire damage (any part above 0) suppresses it "
    "on its next turn. Reduced to 0, by a Critical Hit or massive damage too, "
    "it falls Unconscious and lives, and damage at 0 is no death-save failure; "
    "at its turn's start it regenerates and wakes (Prone stays) or, "
    "suppressed or with nothing to regain, dies with no death save. The mark "
    "survives reload and replay, and each one keeps its own. Refused at its "
    "turn's start: an overridden template, a binding to another release, a "
    "rule the edge reads that is missing, a shape the release does not record "
    "(negative controls)."
)
#: Rows C21 partly executes: they stay ``open`` and carry linked proof for
#: the clauses that run, with the rest named as open in the note.
PARTIAL: dict[str, tuple[str, list[str]]] = {
    "monsters.troll.troll/traits": (
        "Partial on {release}. "
        + _TROLL_REGEN.format(hp=15)
        + " Witnessed through delivered turns: a Dagger to 0, then each "
        "Troll's turn; a Hell Hound's fiery Bite, then death at its turn. "
        "Open: Loathsome Limbs (4/Day severed limb, Exhaustion, regrowth) is "
        "neither executed nor refused.",
        _regen(
            "monsters.troll.troll",
            *_REGEN,
            RG + "test_it_regains_its_typed_hit_points_up_to_its_maximum"
            "[monsters.troll.troll-40-55]",
            RG + "test_it_regains_its_typed_hit_points_up_to_its_maximum"
            "[monsters.troll.troll-80-84]",
            RG + "test_a_troll_at_0_regenerates_wakes_from_its_fall_only_and_lies"
            "_prone[monsters.troll.troll-15]",
            RG + "test_waking_keeps_an_existing_prone_and_adds_no_second"
            "[monsters.troll.troll]",
            RG + "test_the_begin_turn_edge_settles_regeneration_before_any_death"
            "_save[monsters.troll.troll]",
            RG + "test_only_a_deferred_death_is_settled_at_the_turns_start"
            "[monsters.troll.troll-True]",
            RG + "test_the_begin_turn_preflight_checks_no_death_save_for_a_troll"
            "_at_0[monsters.troll.troll]",
            UP + "test_a_troll_at_0_lies_unconscious_and_regenerates_at_its_turn",
            UP + "test_a_troll_dropped_by_fire_dies_when_its_turn_begins",
        ),
    ),
    "monsters.troll.troll_limb/traits": (
        "Partial on {release}. "
        + _TROLL_REGEN.format(hp=5)
        + " The shared reader's delivered turns are the Troll's. Open: Troll "
        "Spawn (24 hours, then 1d12) is neither executed nor refused.",
        _regen(
            "monsters.troll.troll_limb",
            *_REGEN,
            RG + "test_it_regains_its_typed_hit_points_up_to_its_maximum"
            "[monsters.troll.troll_limb-1-6]",
            RG + "test_a_troll_at_0_regenerates_wakes_from_its_fall_only_and_lies"
            "_prone[monsters.troll.troll_limb-5]",
            RG + "test_waking_keeps_an_existing_prone_and_adds_no_second"
            "[monsters.troll.troll_limb]",
            RG + "test_the_begin_turn_edge_settles_regeneration_before_any_death"
            "_save[monsters.troll.troll_limb]",
            RG + "test_only_a_deferred_death_is_settled_at_the_turns_start"
            "[monsters.troll.troll_limb-True]",
            RG + "test_the_begin_turn_preflight_checks_no_death_save_for_a_troll"
            "_at_0[monsters.troll.troll_limb]",
        ),
    ),
    "monsters.shield_guardian.shield_guardian/traits": (
        "Partial on {release}. Regeneration executed: 10 Hit Points at the "
        "start of each of its turns, up to its maximum, if it has at least 1; "
        "its turn's start settles no deferred death. Open: Bound (the call, "
        "the damage transferred from the amulet's wearer) and Spell Storing "
        "are neither executed nor refused.",
        _regen(
            "monsters.shield_guardian.shield_guardian",
            RG + "test_it_regains_its_typed_hit_points_up_to_its_maximum"
            "[monsters.shield_guardian.shield_guardian-1-11]",
            RG + "test_only_a_deferred_death_is_settled_at_the_turns_start"
            "[monsters.shield_guardian.shield_guardian-False]",
        ),
    ),
    "monsters.parts_of_a_stat_block/limited_usage": (
        "Partial on {release}. Recharge X-6 and X/Day execute through "
        "delivered turns, counted from a creature's arrival: a spent entry "
        "refuses before any die, the Recharge d6 is rolled as the creature's "
        "turn begins (and kept beside a dying creature's death save), an X/Day "
        "entry stays spent into a later fight, and a creature with no usage "
        "record is not granted unspent uses. A creature's rest gives back "
        "Recharge entries (Short or Long) and X/Day uses (Long). Open: "
        "'Recharge after a Short or Long Rest' (the Cloaker's Phantasms, which "
        "casts Mirror Image) has no witness.",
        [
            U + "test_a_recharge_entry_is_spent_refused_until_its_d6_and_recharged",
            U + "test_a_creature_joining_a_fight_can_use_its_limited_entry",
            U + "test_a_daily_entry_stays_spent_into_a_later_fight",
            CE + "test_a_breath_rolls_once_full_on_a_failure_and_half_on_a_success",
            CE + "test_a_spent_recharge_entry_refuses_before_any_die",
            CE + "test_recharge_is_rolled_when_the_creatures_turn_begins[5-True]",
            CE + "test_recharge_is_rolled_when_the_creatures_turn_begins[4-False]",
            CE + "test_a_ready_recharge_entry_used_twice_refuses_before_any_die",
            CE + "test_crossing_a_daily_quota_refuses_before_any_die",
            CE + "test_a_minted_dragon_breathes_then_waits_for_its_recharge",
            CE + "test_a_minted_vrock_screeches_once_and_no_turn_start_gives_it_back",
            CE + "test_a_dying_creature_s_recharge_roll_is_kept_with_its_death_save",
            CE + "test_a_creature_with_no_usage_record_is_not_granted_unspent_uses",
            RC + "test_a_short_rest_gives_back_a_recharge_and_a_long_rest_the"
            "_daily_use",
            RC + "test_unrecorded_uses_stay_unknown_until_a_rest_gives_every_one"
            "_back",
            RP + "test_a_vrocks_long_rest_gives_back_its_daily_screech",
            RT + "test_a_vrocks_rests_on_delivered_turns_give_back_its_uses",
        ],
    ),
    "classes.paladin.aura_of_protection/aura_of_protection": (
        "Partial on {release}: the aura's bonus is not executed. Refused "
        "before any die wherever a Paladin 6+ ally's aura could change a save "
        "the runtime rolls: a creature's save effect, a dying subject's "
        "start-of-turn death save (the holder's own too), Relentless Rage's "
        "and Undead Fortitude's zero-Hit-Point saves, and a fall's save; "
        "holders unread or a range not named refuse as missing state. Out of "
        "range, a Paladin 5, a holder whose aura cannot change the save, or no "
        "holder rolls as before. Open: the holder's own other saves are held "
        "by the save contributors with no linked witness here.",
        [
            *(
                SC + "test_a_death_save_an_aura_covers_refuses_before_any_die" f"[{p}]"
                for p in ("None-missing_state", "holder-unsupported_capability")
            ),
            *(
                SC + f"test_a_death_save_no_aura_covers_is_rolled[{p}]"
                for p in ("paladin-in_range0", "paladin_5-None", "none-None")
            ),
            *RELENTLESS_AURAS,
            *(
                SC + "test_undead_fortitudes_save_an_aura_covers_refuses_before_any"
                f"_die[{p}-monsters.zombies.zombie]"
                for p in (
                    "None-missing_state",
                    "holder-unsupported_capability",
                    "none-None",
                )
            ),
            *(
                SC + "test_an_aura_holder_is_found_only_once_it_has_an_aura"
                f"[classes.paladin-{n}-classes.paladin.oath_of_devotion-{h}]"
                for n, h in ((5, False), (6, True), (3, False))
            ),
            SC + "test_a_dying_subjects_turn_brings_its_death_save",
            SC + "test_a_holder_whose_aura_cannot_change_a_death_save_is_no"
            "_question",
            SC + "test_a_dying_paladins_own_aura_refuses_at_its_death_save",
            SC + "test_a_turn_after_a_drop_earlier_in_the_turn_is_guarded",
            SC + "test_a_calm_barbarian_bitten_needs_no_aura_answer",
            SC + "test_a_hidden_roll_is_guarded_the_same_way",
            SC + "test_an_unread_aura_holder_refuses_rather_than_omits",
            *(
                CE + f"test_a_save_another_creatures_aura_could_change[{p}]"
                for p in (
                    "None-missing_state",
                    "paladin-unsupported_capability",
                    "named2-None",
                )
            ),
            *FALL_AURAS,
        ],
    ),
    "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion": (
        "Partial on {release}: a level-3 Devotion Paladin saves, against "
        "Charmed too; from Paladin 7 its own save against Charmed refuses "
        "before any die (an aura is held; Aura of Protection is found first). "
        "Open: no witness isolates Aura of Devotion, on the holder or on an "
        "ally in range.",
        [
            SC + "test_a_level_3_devotion_paladin_saves[imposes0]",
            SC + "test_a_level_3_devotion_paladin_saves[imposes1]",
            SC + "test_aura_of_devotion_holds_again_from_level_7",
            SC + "test_every_held_subclass_contributor_types_one_gain_level",
        ],
    ),
    "classes.fighter.champion.survivor/defy_death": (
        "Partial on {release}: a level-3 Champion's death save rolls as "
        "usual; Survivor is gained at Fighter 18, where the death save refuses "
        "before any die. Open: that refusal is reached through Indomitable "
        "first, so no witness isolates Defy Death.",
        [
            SC + "test_a_level_3_champion_makes_its_death_save",
            SC + "test_survivor_holds_the_death_save_from_fighter_18",
            SC + "test_every_held_subclass_contributor_types_one_gain_level",
        ],
    ),
}

#: Reviewed for C21 and kept ``open`` with no proof: the gap.
HELD: dict[str, str] = {
    "classes.fighter.champion.survivor/heroic_rally": (
        "The tests prove the Survivor death-save hold and its gain level, not "
        "Heroic Rally's start-of-turn healing."
    ),
    "monsters.vampires.vampire/traits": (
        "One witnessed refusal (Misty Escape) does not guard the other traits."
    ),
}
#: Reviewer gaps inside a carried or credited row; the run refuses while any
#: entry remains.
PENDING: dict[str, list[str]] = {}


def load_c20() -> ModuleType:
    """The committed C20 dispositions module, read without changing it."""
    spec = importlib.util.spec_from_file_location("c20_dispositions", C20_SCRIPT)
    assert spec and spec.loader  # noqa: S101 — a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def c20_label() -> str:
    """The label C20's notes carry, as C20's own script builds it."""
    return str(load_c20().release_label(BASELINE_HEADER))


def release_label(header: Mapping[str, str]) -> str:
    """The recorded C21, in the form the C20 notes used."""
    sha = header["oracle_sha256"].removeprefix("sha256:")
    return (
        f"the recorded C21 (sha256 {sha[:8]}…, projection "
        f"{header['projection_uuid'][:8]}-…, schema 33; review-15d-m1/recording-c21/)"
    )


def header_problems(
    header: Mapping[str, object], expected: Mapping[str, object]
) -> list[str]:
    return [
        f"header {k} is {header.get(k)!r}, expected {v!r}"
        for k, v in expected.items()
        if header.get(k) != v
    ]


def _defs(tree: ast.Module) -> dict[str, ast.AST]:
    """Module-level functions, class methods (``Class::method``) and assigned
    names: everything a test or fixture can reach by name."""
    out: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            out[node.name] = node
        elif isinstance(node, ast.ClassDef):
            out[node.name] = node
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    out[f"{node.name}::{item.name}"] = item
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name):
                        out[name.id] = node
    return out


def _refs(node: ast.AST) -> set[str]:
    """Names, attributes, arguments (fixtures) and strings
    (``usefixtures("x")``) a definition mentions."""
    found: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            found.add(sub.id)
        elif isinstance(sub, ast.arg):
            found.add(sub.arg)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            found.add(sub.value)
    return found


def _autouse(node: ast.AST) -> bool:
    decorators = getattr(node, "decorator_list", [])
    return any(
        isinstance(k, ast.keyword) and k.arg == "autouse"
        for d in decorators
        for k in ast.walk(d)
    )


def _tainted(
    path: Path, root: Path, seen: dict[Path, tuple[set[str], bool]]
) -> tuple[set[str], bool]:
    """The names in *path* that reach injected evidence, and whether a
    tainted autouse fixture applies to every test in it."""
    if path in seen:
        return seen[path]
    seen[path] = (set(), False)  # a cycle reads as clean until resolved
    if not path.is_file():
        return seen[path]
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    defs = _defs(tree)
    tainted = {
        n
        for n, d in defs.items()
        if INJECTION.search(ast.get_source_segment(text, d) or "")
    }
    autouse = False
    # Conftests up to the root give fixtures by name, and their autouse.
    for parent in path.parents:
        if parent == root.parent or not parent.is_relative_to(root):
            break
        if (conftest := parent / "conftest.py") != path and conftest.is_file():
            names, auto = _tainted(conftest, root, seen)
            tainted |= names
            autouse |= auto
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            source = root / (node.module.replace(".", "/") + ".py")
            if source.is_file():
                names, _ = _tainted(source, root, seen)
                tainted |= {a.asname or a.name for a in node.names if a.name in names}
    refs = {n: _refs(d) for n, d in defs.items()}
    while grown := {n for n in defs if n not in tainted and refs[n] & tainted}:
        tainted |= grown
    autouse |= any(_autouse(defs[n]) for n in tainted if n in defs)
    seen[path] = (tainted, autouse)
    return seen[path]


def unusable_evidence(tests: Iterable[str], root: Path = Path(".")) -> list[str]:
    """Linked tests that use injected evidence (``INJECTION``) or are listed
    as simulated. A missing file is left for the evidence run to report as
    absent."""
    root = root.resolve()
    seen: dict[Path, tuple[set[str], bool]] = {}
    out = []
    for test in set(tests):
        file, _, node = test.partition("::")
        names, autouse = _tainted(root / file, root, seen)
        if test in SIMULATED_NODES or autouse or node.partition("[")[0] in names:
            out.append(test)
    return sorted(out)


def plan(
    guarded: Mapping[str, Mapping[str, Any]], old: str, label: str
) -> dict[str, tuple[str, list[str]]]:
    """Each baseline-guarded row's C21 note and linked tests."""
    unknown = (ADDED.keys() | DIGEST_REVIEWED | PENDING.keys()) - guarded.keys()
    if unknown:
        raise SystemExit(f"refused: not a C20-guarded row: {sorted(unknown)}")
    out: dict[str, tuple[str, list[str]]] = {}
    for ident, row in guarded.items():
        note = str(row["note"])
        for before, after in REWORDED.items():
            note = note.replace(before, after)
        note = note.replace(old, label)
        sentence, added = ADDED.get(ident, ("", []))
        note = f"{note} {sentence}" if sentence else note
        if old in note or any(before in note for before in REWORDED):
            raise SystemExit(f"refused: {ident}'s note still names C20 as current")
        linked = {RENAMED.get(t, t) for t in row["proof"]["tests"]} - C20_ONLY
        out[ident] = (note, sorted(linked | set(added)))
    return out
