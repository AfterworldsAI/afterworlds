"""Reviewed row table for ``refresh.py`` (data only). CRD Issue 15d, #231 M1.

One entry per M1 ``character_creation`` / ``character_advancement`` row (71).
Each claim was read at the row's anchor in the pinned SRD 5.2.1 text. Linked
test bodies were read by three read-only review passes, with spot checks by
the lead (Initiative, identity kinds, Speed, index pins). ``linked``: the cited
assertions prove the clause as Afterworlds applies it. ``partial``: they prove
part; ``residual`` names the rest. ``gap``: the runtime does not validate or
compute the clause (a runtime change, not a missing test). ``no_play_mechanic``:
guidance or description with nothing to record or judge (needs a reviewed
disposition). ``out_of_m1``: beyond M1's admitted levels. ``record``: a record
row follows its components (no record row links proof in this inventory).
"""

from __future__ import annotations

from typing import Any

CC = "character_creation.create_your_character/"
LA = "character_creation.level_advancement/"
SH = "character_creation.starting_at_higher_levels/"
BG = "character_origins.backgrounds/"
SP = "character_origins.species/"

PL = "tests/pipeline/rpg/test_proficiency_legality.py::"
PG = "tests/pipeline/rpg/test_proficiency_play_guards.py::"
SL = "tests/pipeline/rpg/test_sheet_legality.py::"
NUM = "tests/pipeline/rpg/test_m1_creation_numbers.py::"
SAVES = "tests/pipeline/rpg/test_saves.py::"
RAGE = "tests/pipeline/rpg/test_rage_combat.py::"
WA = "tests/pipeline/rpg/test_weapon_attacks.py::"
BC = "tests/pipeline/rpg/test_bounded_checks.py::"
S = "tests/services/dnd5e_state/"
ADV = S + "test_sheet_advancement.py::"
DER = S + "test_sheet_derived_legality.py::"
TL = S + "test_trait_legality.py::"
TGE = S + "test_trait_grant_evidence.py::"
PROF = S + "test_sheet_proficiencies.py::"
BAC = S + "test_base_armor_class_legality.py::"
VAL = S + "test_state_validation.py::"
REV = S + "test_sheet_revision.py::"
XP_HTTP = (
    "tests/ingestion/mechanical/test_xp_advancement_on_published_release.py::"
    "test_an_award_to_300_is_gained_as_level_2_once_over_http"
)

CLASSES = [
    "barbarian",
    "bard",
    "cleric",
    "druid",
    "fighter",
    "monk",
    "paladin",
    "ranger",
    "rogue",
    "sorcerer",
    "warlock",
    "wizard",
]
COHORT = {
    "barbarian": "path_of_the_berserker-d12",
    "bard": "college_of_lore-d8",
    "cleric": "life_domain-d8",
    "druid": "circle_of_the_land-d8",
    "fighter": "champion-d10",
    "monk": "warrior_of_the_open_hand-d8",
    "paladin": "oath_of_devotion-d10",
    "ranger": "hunter-d10",
    "rogue": "thief-d8",
    "sorcerer": "draconic_sorcery-d6",
    "warlock": "fiend_patron-d8",
    "wizard": "evoker-d6",
}
CORE = tuple(
    PL + f"test_a_starting_class_states_its_srd_core_traits[classes.{c}]"
    for c in CLASSES
)
LATER = tuple(
    PL + f"test_a_later_class_grants_only_its_srd_multiclass_traits[classes.{c}]"
    for c in CLASSES
)
COHORTS = tuple(
    PL + f"test_a_legal_cohort_passes_at_levels_1_3_and_15[classes.{c}-classes.{c}."
    f"{COHORT[c]}]"
    for c in CLASSES
)
LEVEL1_HP = tuple(
    SL + f"test_every_class_level_1_maximum_is_its_stated_amount[classes.{c}]"
    for c in CLASSES
)
TABLE = ("1--5", "3--4", "8--1", "10-0", "11-0", "14-2", "19-4", "20-5")
INITIATIVE = tuple(
    NUM + f"test_initiative_is_the_dexterity_modifier_of_the_table[{p}]" for p in TABLE
)
BONUS = tuple(
    NUM + f"test_a_proficient_save_adds_the_bonus_of_the_level[{p}]"
    for p in ("1-2", "4-2", "5-3")
)
WEAPONS = tuple(
    WA + f"test_every_weapon_hits_with_its_own_typed_damage_and_ability[{p}]"
    for p in [
        "battleaxe-two_handed",
        "battleaxe-wielded",
        "club-wielded",
        "dagger-thrown",
        "dagger-wielded",
        "dart-wielded",
        "flail-wielded",
        "glaive-wielded",
        "greataxe-wielded",
        "greatclub-wielded",
        "greatsword-wielded",
        "halberd-wielded",
        "handaxe-thrown",
        "handaxe-wielded",
        "javelin-thrown",
        "javelin-wielded",
        "lance-wielded",
        "light_hammer-thrown",
        "light_hammer-wielded",
        "longsword-two_handed",
        "longsword-wielded",
        "mace-wielded",
        "maul-wielded",
        "morningstar-wielded",
        "pike-wielded",
        "quarterstaff-two_handed",
        "quarterstaff-wielded",
        "rapier-wielded",
        "scimitar-wielded",
        "shortsword-wielded",
        "sickle-wielded",
        "spear-thrown",
        "spear-two_handed",
        "spear-wielded",
        "trident-thrown",
        "trident-two_handed",
        "trident-wielded",
        "war_pick-two_handed",
        "war_pick-wielded",
        "warhammer-two_handed",
        "warhammer-wielded",
        "whip-wielded",
    ]
)
#: Ranged weapons: the hit case runs the same ability/proficiency concordance.
AMMUNITION = tuple(
    WA + f"test_every_ammunition_weapon_fires_its_ammunition_hit_or_miss[15-{p}]"
    for p in (
        "blowgun-needles",
        "hand_crossbow-bolts",
        "heavy_crossbow-bolts",
        "light_crossbow-bolts",
        "longbow-arrows",
        "musket-bullets_firearm",
        "pistol-bullets_firearm",
        "shortbow-arrows",
        "sling-bullets_sling",
    )
)
IDENTITY = VAL + "test_invalid_identities_and_wrong_kinds_are_typed"
SETUP_GRANTS = PROF + "test_setup_names_every_grant_fault_before_accepting"
SETUP_DERIVED = DER + "test_setup_names_each_derived_and_eligibility_fault"


def _e(
    status: str, covers: str, why: str, residual: str, *tests: str
) -> dict[str, Any]:
    return {
        "status": status,
        "covers": covers,
        "why": why,
        "residual": residual,
        "tests": tests,
    }


def _none(status: str, why: str, residual: str = "none.") -> dict[str, Any]:
    return _e(status, "n/a", why, residual)


RECORD = _none("record", "A record row follows its components.")
LANG_GAP = (
    "No language legality exists: readiness requires `languages` and each "
    "entry's source must be a record (validation.py:660), nothing more."
)

ROWS: dict[str, dict[str, Any]] = {
    # --- record rows -------------------------------------------------------
    "character_creation.character_sheet": RECORD,
    "character_creation.create_your_character": RECORD,
    "character_creation.level_advancement": RECORD,
    "character_creation.starting_at_higher_levels": RECORD,
    "character_creation.trinkets": RECORD,
    "character_origins.backgrounds": RECORD,
    "character_origins.species": RECORD,
    # --- descriptive or advisory --------------------------------------------
    "character_creation.character_sheet/character_sheet": _none(
        "no_play_mechanic",
        "The sheet's medium (:5); Afterworlds stores one typed sheet.",
    ),
    CC
    + "creation_steps": _none(
        "no_play_mechanic",
        "An index of the steps (:11); each step is its own row and setup judges "
        "the finished sheet.",
    ),
    CC
    + "past_and_present": _none(
        "no_play_mechanic", "Narrative prompts (:191); nothing to record or judge."
    ),
    CC
    + "background_ability_scores": _none(
        "no_play_mechanic",
        "A guide to choosing (:130); the increase itself is adjust_scores.",
    ),
    CC
    + "standard_array_by_class": _none(
        "no_play_mechanic", "Suggested placements (:353)."
    ),
    CC
    + "nine_alignments": _none(
        "no_play_mechanic",
        "Descriptions (:544); the names are pinned under choose_alignment.",
    ),
    CC
    + "unaligned_creatures": _none(
        "no_play_mechanic",
        "Describes creatures (:558).",
        "nothing refuses `unaligned` on a player character (see choose_alignment).",
    ),
    LA
    + "tiers_of_play": _none(
        "no_play_mechanic", 'The source says the tiers "don\'t have any rules" (:814).'
    ),
    BG
    + "background": _none(
        "no_play_mechanic", "A definition (:5); the parts are their own rows."
    ),
    SP
    + "species": _none(
        "no_play_mechanic", "A definition (:67); the parts are their own rows."
    ),
    SP + "life_span": _none("no_play_mechanic", "Narrative (:73); no age is recorded."),
    # --- runtime gaps -------------------------------------------------------
    CC
    + "write_xp": _none(
        "gap",
        "Nothing checks that a level 1 character has 0 XP (:112) or that XP "
        "matches the level; only XP >= 0 (dnd5e_state.py:968).",
        "the whole clause.",
    ),
    CC
    + "background_feat": _none(
        "gap",
        "An omitted or unentitled background feat is accepted at setup and on "
        "the sheet (validation.py:649 checks identity and source only).",
        "the whole clause.",
    ),
    BG
    + "feat": _none(
        "gap",
        "As background_feat: the background's Origin feat (:17) is not required "
        "and a feat it does not give is not refused.",
        "the whole clause.",
    ),
    CC
    + "starting_equipment": _none(
        "gap",
        "No starting-equipment or coin check exists (:179).",
        "the whole clause.",
    ),
    BG
    + "equipment": _none(
        "gap",
        "The package-or-50 GP choice (:29) is not validated.",
        "the whole clause.",
    ),
    SH
    + "starting_equipment": _none(
        "gap",
        "No higher-level starting equipment check (:847); GM latitude by the "
        "source, but no route records the GM's call.",
        "the whole clause.",
    ),
    CC + "languages": _none("gap", LANG_GAP, "Common plus two Standard (:202)."),
    CC
    + "standard_languages": _none(
        "gap", LANG_GAP, "Common and the Standard table (:204)."
    ),
    CC
    + "rare_languages": _none(
        "gap", LANG_GAP, "a rare language without a granting feature (:259)."
    ),
    CC
    + "determine_ability_scores": _none(
        "gap",
        "Only six scores of 1-30 are required (dnd5e_state.py:316); generation "
        "and assignment are not validated (:298).",
        "the whole clause.",
    ),
    CC
    + "generate_scores": _none(
        "gap",
        "Standard Array, 4d6 drop lowest and the 27-point buy (:302) are neither "
        "recorded nor checked; the 1-30 type bound admits sets no method makes.",
        "the whole clause.",
    ),
    CC
    + "assign_scores": _none(
        "gap",
        "Nothing checks the six values are the generated set (:351).",
        "the whole clause.",
    ),
    CC
    + "passive_perception": _none(
        "gap",
        "No code computes Passive Perception (:588); the header excludes passive "
        "comparisons, but no typed refusal is tested.",
        "the whole clause.",
    ),
    CC
    + "spellcasting": _none(
        "gap",
        "Spell save DC and spell attack bonus (:640) are not computed; no cast "
        "operation (excluded: general spell execution).",
        "the whole clause.",
    ),
    SP
    + "size": _none(
        "gap",
        "No release types species size (:85); `state.size` is not judged.",
        "the whole clause (a package fact first).",
    ),
    "character_creation.trinkets/trinkets": _none(
        "gap",
        "The optional d100 Trinkets roll (:1214) has no route on the dice rails "
        "and no trinket is recorded.",
        "the whole clause.",
    ),
    SH
    + "bonus_feats_at_level_20": _none(
        "out_of_m1",
        "Epic Boon feats past level 20 (:841) are beyond M1's admitted levels; "
        "the M1 label looks like a misfit.",
        "no route and no refusal test; rpg_sheet.py:597 only stops at level 20.",
    ),
    # --- step 1: class and level --------------------------------------------
    CC
    + "choose_class": _e(
        "partial",
        "legal",
        "A legal sheet of each of the 12 classes passes the grant checks at "
        "levels 1, 3 and 15 (validation.py:632 types the class key).",
        "no test refuses an unknown or wrong-kind class key.",
        *COHORTS,
    ),
    CC
    + "armor_training": _e(
        "linked",
        "both",
        "Each class's armor training equals its SRD Core Traits; setup names an "
        "omitted Heavy training and an invented one, and repair adds the grant.",
        "wearing armor without training is a play rule, not this row.",
        *CORE,
        SETUP_GRANTS,
        PL + "test_an_invented_grant_is_refused",
        PL + "test_repair_restores_a_lost_source_and_adds_fixed_grants_only",
    ),
    CC
    + "write_level": _e(
        "partial",
        "both",
        "Levels follow the bound XP table: at 299 XP no level is offered, at 300 "
        "level 2 is gained (also over HTTP); `level_history` must match the "
        "class levels.",
        "setup never compares the level with recorded XP.",
        ADV + "test_thresholds_are_the_bound_tables",
        ADV + "test_below_the_threshold_no_level_is_offered",
        ADV + "test_a_fighter_gains_level_2_with_the_fixed_value",
        VAL + "test_structural_integrity_rules",
        XP_HTTP,
    ),
    CC
    + "starting_at_a_higher_level": _e(
        "partial",
        "both",
        "At level 3+ the subclass is required: setup names a Fighter 3 without "
        "one, a gaining revision is refused, an early one is named; level 3 for "
        "all 12 classes.",
        "a stored sheet missing its subclass has no picker; setup has no "
        "starting-level limit.",
        DER + "test_every_class_gains_its_subclass_at_level_3",
        DER + "test_a_missing_subclass_is_asked_by_setup_and_a_gaining_revision",
        SETUP_DERIVED,
    ),
    # --- step 2: origin -----------------------------------------------------
    CC
    + "origin": _e(
        "partial",
        "both",
        "Background and species are required and typed (a non-background key is "
        "WRONG_KIND, an unknown species INVALID_IDENTITY); their grants are judged "
        "at setup.",
        "the two languages are not validated (see the language rows).",
        IDENTITY,
        SETUP_GRANTS,
        TGE + "test_setup_refuses_an_unmade_ancestry_and_accepts_each_made_one",
    ),
    CC
    + "choose_background": _e(
        "partial",
        "both",
        "A legal Sage is accepted at setup; a class key recorded as the "
        "background is WRONG_KIND.",
        "its feat and equipment are gaps (their own rows).",
        SETUP_GRANTS,
        IDENTITY,
    ),
    CC
    + "background_proficiencies": _e(
        "partial",
        "legal",
        "The package's Sage grants Arcana, History and Calligrapher's Supplies; "
        "a tool choice repeating the background's counts once.",
        "no setup or revision test refuses an omitted or invented background "
        "skill or tool.",
        PL + "test_origins_state_their_srd_grants",
        PL + "test_a_tool_choice_repeating_a_background_tool_is_legal_and_counts_once",
    ),
    CC
    + "class_proficiencies": _e(
        "linked",
        "both",
        "Each class's saves, armor, weapons, tools and choice counts equal the "
        "SRD, a later class grants only its multiclass set; setup names omitted, "
        "invented, unmade, over-count and off-list grants.",
        "none.",
        *CORE,
        *LATER,
        PL + "test_an_omitted_fixed_grant_is_named",
        PL + "test_choices_must_be_made_in_full_and_not_exceeded",
        PL + "test_genuinely_illegal_choices_are_still_refused",
        SETUP_GRANTS,
    ),
    CC
    + "starting_proficiency_bonus": _e(
        "linked",
        "legal",
        "Not stored: derived from the bound bands; a level 1 proficient save adds "
        "+2 and a non-proficient one adds none.",
        "nothing is recorded, so nothing can be rejected.",
        BONUS[0],
        SAVES + "test_a_character_adds_proficiency_only_to_its_validated_saves",
    ),
    CC
    + "choose_species": _e(
        "partial",
        "both",
        "Species Speed and damage responses are judged at setup (an invented "
        "walk Speed refused, an omitted resilience named, a Wood Elf's 35 ft., "
        "an unmade ancestry refused); creature type is judged; an unknown "
        "species is INVALID_IDENTITY.",
        "size, senses and languages are not judged against the species; the "
        "omitted-resilience witness runs on the historical C22 index.",
        TL + "test_setup_names_the_faults",
        TL + "test_an_omitted_standing_grant_is_named_and_the_repair_adds_it",
        S + "test_origin_setup.py::test_an_elf_lineage_pick_replaces_the_general_speed",
        TGE + "test_setup_refuses_an_unmade_ancestry_and_accepts_each_made_one",
        SETUP_DERIVED,
        IDENTITY,
    ),
    # --- step 3: ability scores ---------------------------------------------
    CC
    + "adjust_scores": _e(
        "partial",
        "both",
        "A Sage's +2 Con / +1 Int counts from creation; dropping the background "
        "makes the increase inconsistent.",
        "untested at setup: an illegal pattern, an unlisted ability, +1/+1/+1, "
        "the cap of 20; a missing increase is never required.",
        SL + "test_a_background_increase_is_held_from_creation",
        SL + "test_a_revision_that_drops_an_increases_source_is_judged",
    ),
    CC
    + "ability_modifiers": _e(
        "partial",
        "legal",
        "Modifiers are derived, never stored: Initiative follows the table for "
        "Dexterity 1-20 and Constitution's counts in the Hit Point maximum.",
        "only Dexterity and Constitution are exercised against the table.",
        *INITIATIVE,
        SL + "test_the_constitution_modifier_counts_at_every_level",
    ),
    # --- step 4: alignment --------------------------------------------------
    CC
    + "choose_alignment": _e(
        "partial",
        "legal",
        "The recordable alignments are exactly the nine printed plus "
        "`unaligned`; readiness requires one.",
        "a player character may record `unaligned`, which the source gives "
        "creatures; no test refuses a missing alignment; an evil character's GM "
        "agreement has no route.",
        "tests/models/test_dnd5e_vocabulary.py::"
        "test_alignments_are_the_nine_printed_plus_unaligned",
    ),
    # --- step 5: details ----------------------------------------------------
    CC
    + "class_features": _e(
        "partial",
        "both",
        "Level 1 choices are judged at setup: an unmade Expertise or Order role "
        "is refused, an over-count of Weapon Mastery kinds is bound_exceeded, the "
        "legal build accepted.",
        "an unmade Weapon Mastery is a note at setup, not a refusal (play "
        "refuses an attack a remaining pick could cover); other level 1 "
        "choices (spells, invocations) are not judged.",
        S + "test_expertise_legality.py::test_setup_names_each_unmade_expertise["
        "classes.rogue-1-d8-classes.rogue.expertise/expertise-2]",
        S + "test_mastery_legality.py::test_an_unmade_choice_is_named_with_the_"
        "classes_count[classes.fighter-1-3]",
        S + "test_mastery_legality.py::test_setup_names_each_fault_and_accepts_the_"
        "legal_build",
        S + "test_origin_setup.py::test_setup_names_the_unchosen_role_through_the_"
        "real_judge",
    ),
    CC
    + "saving_throws": _e(
        "linked",
        "both",
        "A proficient save adds the Proficiency Bonus to the modifier, a "
        "non-proficient one the modifier alone; an omitted save grant is named "
        "at setup and refused in play before any die.",
        "none.",
        PG + "test_an_omitted_save_refuses_that_save_only_and_repair_restores_it",
        SAVES + "test_a_character_adds_proficiency_only_to_its_validated_saves",
        PL + "test_an_omitted_fixed_grant_is_named",
        *BONUS,
    ),
    CC
    + "skills": _e(
        "linked",
        "both",
        "An unproficient Athletics check is the modifier alone, proficient it "
        "adds the bonus; an omitted background skill refuses before the die; too "
        "few or too many picks are refused.",
        "none.",
        PG + "test_an_omitted_background_skill_refuses_its_check_before_the_die",
        PG + "test_an_omitted_save_refuses_that_save_only_and_repair_restores_it",
        PL + "test_choices_must_be_made_in_full_and_not_exceeded",
    ),
    CC
    + "hit_points": _e(
        "linked",
        "both",
        "Each class's level 1 maximum (stated amount + Con) is accepted and one "
        "more refused; setup shows an illegal maximum and accepts the "
        "correction; current and temporary HP never enter the judgment.",
        "per-class amounts are read from the binding, literals only for some.",
        *LEVEL1_HP,
        SL + "test_a_rolled_and_a_fixed_level_are_both_legal",
        SL + "test_the_constitution_modifier_counts_at_every_level",
        SL + "test_current_temporary_and_reduced_hit_points_are_not_the_maximum",
        REV + "test_setup_shows_an_illegal_maximum_and_accepts_the_correction",
        ADV + "test_current_hit_points_are_kept_apart_from_the_maximum",
    ),
    CC
    + "hit_point_dice": _e(
        "partial",
        "both",
        "One die of the class per level: a Fighter 1's d10 is accepted, 9 d12 or "
        "none is refused and repaired; split pools that add up are legal; a new "
        "class's first level uses its own die.",
        "spending Hit Point Dice on a Short Rest is refused as untyped.",
        SETUP_DERIVED,
        DER + "test_two_pools_of_one_die_are_legal_when_they_add_up",
        DER + "test_a_stored_sheet_has_its_dice_and_type_repaired_through_the_"
        "players_path",
        ADV + "test_a_rolled_first_level_uses_the_new_classs_die[player_rolls]",
    ),
    CC
    + "initiative": _e(
        "linked",
        "legal",
        "Initiative rolls one d20 plus the Dexterity modifier, for scores across "
        "the table.",
        "none.",
        *INITIATIVE,
        BC + "test_initiative_is_a_dexterity_check_with_an_undetermined_outcome",
    ),
    CC
    + "armor_class": _e(
        "linked",
        "both",
        "Unarmored 10 + Dex, armor and Shield per Equipment, Unarmored Defense "
        "inert in armor; setup names an invented base and accepts a gained one.",
        "none.",
        RAGE + "test_a_recorded_default_base_is_respected_though_lower",
        RAGE + "test_armor_worn_makes_unarmored_defense_inert_whatever_the_choice"
        "[default]",
        RAGE + "test_monk_unarmored_defense_is_inert_behind_a_shield",
        RAGE + "test_a_shield_keeps_unarmored_defense",
        BAC + "test_every_class_with_the_ordinary_base_or_none_is_legal[fighter-1]",
        BAC + "test_setup_names_an_invented_base_and_accepts_a_gained_one",
        BAC + "test_an_invented_base_is_named_and_the_ordinary_base_offered["
        "feature-of-a-class-not-held]",
    ),
    CC
    + "attacks": _e(
        "linked",
        "legal",
        "Every melee, thrown and ammunition weapon's hit uses the source's "
        "ability (Dexterity at range, Finesse the better) plus the bonus only with "
        "proficiency, and damage adds that modifier (fixed damage none).",
        "starting weapons belong to the equipment rows.",
        *WEAPONS,
        *AMMUNITION,
        WA + "test_a_non_proficient_attack_adds_no_proficiency_bonus",
        WA + "test_a_blowguns_fixed_damage_adds_no_ability_modifier",
    ),
    CC
    + "spell_slots_cantrips_prepared": _e(
        "partial",
        "rejection",
        "An inflated single-class slot total is bound_exceeded.",
        "multiclass slots, cantrip and prepared counts are not validated; no "
        "legal-acceptance assertion.",
        VAL + "test_single_class_slot_totals_must_equal_the_structured_table",
    ),
    # --- level advancement --------------------------------------------------
    LA
    + "character_advancement": _e(
        "linked",
        "both",
        "The bound table's thresholds decide the level: 299 XP offers none, an "
        "award reaching 300 makes level 2 gainable once (also over HTTP); no "
        "table, no level.",
        "the table's Proficiency Bonus column is the proficiency_bonus row.",
        ADV + "test_thresholds_are_the_bound_tables",
        ADV + "test_below_the_threshold_no_level_is_offered",
        ADV + "test_a_binding_without_the_table_offers_no_level",
        ADV + "test_an_award_adds_to_the_total_once_per_turn",
        XP_HTTP,
    ),
    LA
    + "choose_class": _e(
        "partial",
        "both",
        "A multiclass sheet may gain either class; entering a new class needs "
        "the bound prerequisite (Monk below 13 refused, at 13 gained); an "
        "ineligible entry leaves the sheet intact.",
        "only Barbarian and Monk are admitted as a new class; others are "
        "refused by design.",
        ADV + "test_a_level_in_either_class_of_a_multiclass_sheet",
        ADV + "test_a_new_class_needs_the_bound_prerequisite_for_every_class",
        ADV + "test_a_fighter_enters_monk_through_the_sheet_offer",
        ADV + "test_an_ineligible_new_class_leaves_the_sheet_intact",
    ),
    LA
    + "hit_points_and_hit_point_dice": _e(
        "linked",
        "both",
        "Each level adds its class's die and either the fixed value or the roll "
        "+ Con (minimum 1); a player's roll is requested first and used once; "
        "an illegal maximum or roll is refused.",
        "fixed values are asserted literally for some classes only.",
        ADV + "test_a_fighter_gains_level_2_with_the_fixed_value",
        ADV + "test_a_rolled_die_is_rolled_once_by_the_server_with_a_minimum_of_1",
        ADV + "test_a_player_rolled_die_is_requested_first_and_used_once",
        ADV + "test_a_level_in_either_class_of_a_multiclass_sheet",
        SL + "test_a_rolled_and_a_fixed_level_are_both_legal",
        SL + "test_illegal_evidence_is_rejected",
        SL + "test_a_level_gained_must_carry_its_own_legal_gain",
    ),
    LA
    + "class_features": _e(
        "partial",
        "both",
        "Admitted levels record their features and choices (Fighter 2's Action "
        "Surge, Barbarian 3's subclass and pick); unreviewed levels and an "
        "invalid mastery pick are refused unwritten.",
        "only the reviewed class levels record features.",
        ADV + "test_a_fighter_gains_level_2_with_the_fixed_value",
        ADV + "test_every_admitted_cell_gains_a_valid_sheet[classes.barbarian-3]",
        ADV + "test_only_reviewed_class_levels_are_gained[classes.fighter]",
        ADV + "test_several_levels_are_gained_one_at_a_time_until_one_needs_a_choice",
        ADV + "test_an_invalid_weapon_mastery_selection_writes_nothing[ranged]",
    ),
    LA
    + "proficiency_bonus": _e(
        "linked",
        "legal",
        "Derived from the bound bands, never stored: +2 at levels 1 and 4, +3 at "
        "level 5; a weapon both classes train adds it once.",
        "levels above 5 are not admitted in M1.",
        *BONUS,
        ADV + "test_a_weapon_both_classes_train_adds_the_proficiency_bonus_once",
    ),
    LA
    + "ability_modifiers": _e(
        "partial",
        "both",
        "A Constitution increase counts at every level of the maximum, a level "
        "keeps its gained floor, and an unrecorded gain level asks for evidence.",
        "proved for a stored sheet's HP; `advance` gains no ASI level in M1.",
        SL + "test_the_constitution_modifier_counts_at_every_level",
        SL + "test_a_level_keeps_the_floor_of_the_modifier_it_was_gained_with",
        SL + "test_an_increase_gained_at_an_unrecorded_level_asks_for_evidence",
    ),
    # --- starting at higher levels ------------------------------------------
    SH
    + "creating_your_character": _e(
        "partial",
        "both",
        "Setup runs the level-aware checks at any level (a Fighter 3's subclass, "
        "an illegal maximum shown and corrected).",
        "starting XP is never compared with the starting level.",
        DER + "test_a_missing_subclass_is_asked_by_setup_and_a_gaining_revision",
        REV + "test_setup_shows_an_illegal_maximum_and_accepts_the_correction",
    ),
    SH
    + "higher_starting_level": _e(
        "partial",
        "legal",
        "Setup accepts and judges a level 3 candidate.",
        "no setup test above level 3; later choices are not judged at setup.",
        DER + "test_a_missing_subclass_is_asked_by_setup_and_a_gaining_revision",
    ),
    # --- character origins --------------------------------------------------
    BG
    + "ability_scores": _e(
        "partial",
        "legal",
        "A Sage's +2 / +1 is accepted and counted in the maximum.",
        "no test refuses an illegal pattern, an unlisted ability or a score over "
        "20 at setup.",
        SL + "test_a_background_increase_is_held_from_creation",
    ),
    BG
    + "skill_proficiencies": _e(
        "partial",
        "both",
        "The Sage's skills are read as Arcana and History and a legal cohort "
        "passes; an omitted background skill refuses its check before the die.",
        "the refusal is at play, not at setup or revision.",
        PL + "test_origins_state_their_srd_grants",
        COHORTS[4],
        PG + "test_an_omitted_background_skill_refuses_its_check_before_the_die",
    ),
    BG
    + "tool_proficiency": _e(
        "partial",
        "legal",
        "A fixed tool (Calligrapher's Supplies) is read; an unmade Gaming Set "
        "choice is open and offers only its kinds, and the pick clears it.",
        "no test refuses an invented background tool.",
        PL + "test_origins_state_their_srd_grants",
        PL + "test_an_open_tool_choice_offers_each_kind_of_its_tool",
        PL + "test_a_tool_choice_repeating_a_background_tool_is_legal_and_counts_once",
    ),
    SP
    + "creature_type": _e(
        "linked",
        "both",
        "The type is the effective species' typed fact: a Fiend Elf is named at "
        "setup and repaired.",
        "none.",
        DER + "test_the_creature_type_is_the_effective_species_type",
        SETUP_DERIVED,
        DER + "test_a_stored_sheet_has_its_dice_and_type_repaired_through_the_"
        "players_path",
    ),
    SP
    + "special_traits": _e(
        "partial",
        "both",
        "Typed traits are owed: an omitted resilience is named and repaired, "
        "Dwarven Toughness enters the maximum, an unmade ancestry is refused and "
        "each made one accepted, a level-gated species grant refuses the gain.",
        "untyped traits (senses such as Darkvision) are not judged; the "
        "omitted-resilience witness runs on the historical C22 index.",
        TL + "test_an_omitted_standing_grant_is_named_and_the_repair_adds_it",
        SL + "test_an_omitted_grant_is_detected_as_well_as_an_invented_one",
        TGE + "test_setup_refuses_an_unmade_ancestry_and_accepts_each_made_one",
        TGE + "test_every_alternative_is_accepted_and_a_siblings_grant_replaced["
        "character_origins.dragonborn-red]",
        ADV + "test_a_species_grant_at_the_character_level_reached_is_refused["
        "character_origins.elf]",
    ),
    SP
    + "speed": _e(
        "linked",
        "both",
        "The species determines Speed (:89): at setup an invented walk Speed "
        "is refused, and an Elf without a lineage is missing_state at speeds "
        "until the Wood Elf pick records 35 ft.",
        "none.",
        TL + "test_setup_names_the_faults",
        S + "test_origin_setup.py::test_an_elf_lineage_pick_replaces_the_general_speed",
    ),
}

#: The reviewed disposition for the priority finding (additive; see refresh.py).
HEROIC_INSPIRATION = {
    "id": "glossary.heroic_inspiration/heroic_inspiration",
    "replace": "Open: giving a duplicate to a player character who lacks it (no "
    "route).",
    "with": (
        "Giving a duplicate to a player character who lacks it "
        "(rules-glossary.md:869) is inapplicable: a story holds one RPG session "
        "naming one character_sheet_id (test_crud_session.py), the character "
        "every Turn loads, so play has no other player character and the "
        "duplicate is lost. Each gain source is tested "
        "for it: the award and Resourceful lose it, Heroic Warrior gives nothing "
        "to a holder, and an award naming a recipient is refused before any "
        "write. Open: a multi-character group would offer the give-away."
    ),
    "tests": [
        "tests/persistence/test_crud_session.py::test_rpg_session_state_unique_story",
        "tests/pipeline/rpg/test_champion_c24.py::test_heroic_warrior_offers_nothing_"
        "when_it_does_not_apply[holds-one]",
        "tests/pipeline/rpg/test_inspiration_award.py::test_a_duplicate_is_lost_never_"
        "stacked",
    ],
}
