"""Reviewed data for the integrated M1 playability-evidence refresh (CRD Issue
15d, #231). Data only; ``refresh.py`` applies it and refuses on drift.

Sentences were written against the peers' READMEs (``m1-play``,
``m1-legality``, ``m1-ac``, ``m1-profiles``, ``m1-cert``) and checked
against the linked test bodies (the files' reviewed content is pinned in
``REVIEWED``) on 22 December 2026. Nothing closes and no disposition moves.
"""

from __future__ import annotations

BASE = "HEAD"

#: The only generated-header move this refresh accepts (m1-cert/README.md:
#: "15b-d20-27 (was -26)"; manifest, governing sets and pins unchanged).
HEADER_CHANGE = {"adapter_version": ("15b-d20-26", "15b-d20-27")}
SINCE = "Since the M1 playability evidence, adapter 15b-d20-27: "
PARTIAL = "Partial on the M1 playability evidence, adapter 15b-d20-27: "

PLAY = "tests/pipeline/rpg/test_m1_playability.py::"
LEG = "tests/services/dnd5e_state/test_m1_sheet_legality_repairs.py::"
ASI = "tests/pipeline/rpg/test_m1_asi_fighting_style_play.py::"
WM_HTTP = "tests/ingestion/mechanical/test_m1_mastery_choice_on_published_release.py::"
STAND = "tests/pipeline/rpg/test_standing_invisible.py::"
STAND_HTTP = (
    "tests/ingestion/mechanical/test_standing_invisible_on_published_release.py::"
)
C22 = "tests/pipeline/rpg/test_c22_grant_runtime.py::"
A1 = "tests/pipeline/rpg/test_ac1_contributor_comparison.py::"
FSP = "tests/pipeline/rpg/test_fighting_style_play.py::"

# --- witness groups --------------------------------------------------------
UNMADE_MASTERY = (
    PLAY + "test_an_unmade_mastery_refuses_an_attack_it_could_cover_before_any_die",
    PLAY + "test_an_unmade_mastery_never_blocks_a_kind_the_rule_cannot_admit",
    PLAY + "test_the_sheets_repair_then_plays_the_attack_with_its_mastery",
    PLAY + "test_a_complete_choice_plays_every_weapon",
    PLAY + "test_an_ordinary_turn_refuses_the_unmade_attack",
    WM_HTTP + "test_an_unmade_weapon_mastery_from_setup_is_completed_on_the_sheet",
    LEG + "test_removing_a_repeated_mastery_kind_keeps_the_kind",
    LEG + "test_a_mastery_choice_never_asks_for_more_picks_than_it_offers",
    A1 + "test_bypassing_the_unmade_mastery_guard_is_reported",
)
ORC = (
    PLAY + "test_a_multiattack_on_a_non_acting_orc_rolls_when_both_cannot_drop_it",
    PLAY + "test_the_summed_bound_still_refuses_when_together_they_could_drop_it",
    PLAY + "test_an_unknown_earlier_bound_keeps_the_later_turn_refusal",
    C22 + "test_a_second_hit_on_an_orc_is_judged_on_the_turns_summed_bound",
    A1 + "test_unsumming_the_orc_bounds_is_reported",
)
IDENTICAL_CANTRIPS = (
    LEG + "test_two_identical_off_list_cantrips_are_one_choice_made_in_one_request",
    LEG + "test_identical_wrong_citations_keep_one_and_replace_the_other",
    LEG + "test_a_lone_removal_takes_every_identical_entry_and_spares_the_legal_one",
    LEG
    + "test_identical_faulty_cantrips_are_repaired_in_one_request_through_the_sheet",
)
OPTION_CANTRIPS = (
    LEG + "test_identical_faulty_option_cantrips_are_removed_by_their_one_key",
    LEG + "test_a_repeated_standing_entry_loses_only_its_repeat",
)
ASI_SHEET = tuple(
    LEG + t
    for t in (
        "test_qualification_is_judged_when_the_asi_feat_was_taken",
        "test_each_repeated_asi_gain_is_judged_at_its_own_level",
        "test_missing_level_order_is_asked_for_only_where_it_decides",
        "test_a_source_granting_no_feat_cannot_carry_a_style_feat",
        "test_a_duplicate_is_named_in_either_order",
        "test_setup_judges_the_asi_style_feat_by_the_proposed_level_order",
        "test_the_prerequisite_reader_is_the_reviewed_route_list",
        "test_a_style_feat_through_an_asi_is_legal_with_a_style_feature",
        "test_an_asi_style_feat_is_named_and_removable[no-feature]",
        "test_an_asi_style_feat_is_named_and_removable[held-twice]",
        "test_an_asi_style_feat_is_named_and_removable[over-count]",
        "test_a_repeated_asi_style_feat_loses_only_its_repeat",
        "test_an_asi_cited_without_its_component_is_judged_the_same",
        "test_an_origin_feat_choice_does_not_admit_a_style_feat",
        "test_setup_refuses_the_invented_route_and_accepts_the_legal_one",
        "test_the_sheet_removes_an_invented_asi_style_feat_and_reloads",
        "test_a_feat_choice_never_gained_stays_mastery_legalitys_finding",
    )
)
ASI_PLAY_GUARDS = (
    ASI + "test_a_feat_held_twice_applies_once[False]",
    ASI + "test_a_feat_held_twice_applies_once[True]",
    ASI + "test_the_order_of_levels_decides_a_multiclass_asi_style",
    ASI + "test_a_missing_or_stale_history_refuses_only_where_order_decides",
    ASI + "test_no_style_feature_or_a_source_granting_no_feat_refuses",
    FSP + "test_a_style_feat_through_another_feat_choice_takes_the_generic_check",
)
ASI_ARCHERY = (
    ASI + "test_a_fighters_asi_archery_is_held_and_certifies_its_route",
    ASI + "test_an_asi_archery_adds_to_the_attack_once_with_its_route",
)
ASI_DEFENSE = (ASI + "test_a_fighters_asi_defense_raises_ac_once",)
STYLE_ARCHERY_2 = tuple(
    PLAY + f"test_a_paladin_or_ranger_2_archery_shot_adds_two[classes.{c}]"
    for c in ("paladin", "ranger")
)
IMPROVED_CRITICAL = (
    PLAY + "test_a_champions_attack_refuses_on_improved_critical_alone[3]",
    PLAY + "test_a_champions_attack_refuses_on_improved_critical_alone[7]",
    PLAY + "test_improved_critical_blocks_nothing_but_the_champions_attack",
)
PROTECTIVE_MAGIC = tuple(
    PLAY + t
    for t in (
        "test_protective_magic_holds_a_weapon_hit_before_any_die["
        "monsters.lich.lich-3]",
        "test_protective_magic_holds_a_weapon_hit_before_any_die["
        "monsters.mages.archmage-2]",
        "test_protective_magic_holds_a_weapon_hit_before_any_die["
        "monsters.mages.archmage-None]",
        "test_protective_magic_holds_a_weapon_hit_before_any_die["
        "monsters.mages.mage-0]",
        "test_protective_magic_holds_a_creatures_attack_before_any_die",
        "test_protective_magic_is_silent_where_no_reaction_can_answer",
        "test_damage_without_an_attack_roll_is_never_held",
        "test_the_hold_reads_the_bound_entry_and_its_source",
        "test_an_ordinary_turn_refuses_the_hit_on_the_archmage_before_any_die",
    )
) + (A1 + "test_bypassing_the_protective_magic_guard_is_reported",)
RETALIATION_SPENT = (
    PLAY + "test_a_weapon_attack_now_reads_a_character_targets_spent_reaction",
)
CONDITIONAL_CONTROLS = tuple(
    A1 + t
    for t in (
        "test_bypassing_the_conditional_defenses_is_reported",
        "test_a_new_qualified_defense_line_is_reported",
        "test_every_conditional_defense_line_is_typed",
    )
)
CONDITIONAL = {
    "archmage": (
        *CONDITIONAL_CONTROLS,
        PLAY + "test_a_club_hit_damages_a_creature_whose_conditional_defense_cannot_"
        "apply[monsters.mages.archmage]",
        PLAY + "test_the_conditional_charmed_immunity_refuses_charmed_by_name["
        "monsters.mages.archmage]",
        PLAY + "test_a_charming_effect_on_the_archmage_still_refuses_before_any_die",
        PLAY + "test_topple_on_the_archmage_plays",
    ),
    "familiar": (
        *CONDITIONAL_CONTROLS,
        PLAY + "test_a_club_hit_damages_a_creature_whose_conditional_defense_cannot_"
        "apply[monsters.vampires.vampire_familiar]",
        PLAY + "test_the_conditional_charmed_immunity_refuses_charmed_by_name["
        "monsters.vampires.vampire_familiar]",
    ),
    "half_dragon": (
        *CONDITIONAL_CONTROLS,
        PLAY + "test_a_club_hit_damages_a_creature_whose_conditional_defense_cannot_"
        "apply[monsters.half_dragon.half_dragon]",
        PLAY + "test_the_half_dragons_selected_resistance_still_refuses_its_vocabulary",
    ),
}
LEGENDARY = tuple(
    PLAY + t
    for t in (
        "test_legendary_resistance_refuses_only_a_save_a_die_can_fail",
        "test_the_narrowing_rests_on_the_only_typed_override_shape",
        "test_legendary_resistance_refuses_an_automatic_failure",
        "test_a_topple_the_tarrasque_cannot_fail_plays",
    )
) + (A1 + "test_bypassing_legendary_resistance_is_reported",)
STALKER_TRAITS = (
    *(
        STAND + t
        for t in (
            "test_a_stalker_rolls_with_advantage_and_stores_nothing",
            "test_a_recorded_invisible_is_not_counted_twice",
            "test_surprise_cancels_the_advantage_to_one_d20",
            "test_a_stalker_recorded_invisible_and_one_unrecorded_share_one_roll",
            "test_an_unseen_stalker_rolls_hidden_and_apart_from_a_seen_one",
            "test_an_override_of_the_stalkers_traits_refuses_before_any_die",
            "test_an_active_effect_on_the_stalker_refuses_before_any_die",
            "test_a_grant_this_code_cannot_place_refuses[change0]",
            "test_a_grant_this_code_cannot_place_refuses[change1]",
            "test_a_creature_without_a_standing_condition_is_unchanged",
            "test_only_the_stalker_has_a_standing_condition_in_c26",
            "test_an_unaware_stalker_joining_rolls_one_d20",
            "test_both_doors_govern_the_invisible_initiative_rule[join_encounter]",
            "test_both_doors_govern_the_invisible_initiative_rule[start_encounter]",
            "test_the_writer_is_told_totals_and_never_the_condition_or_the_dice",
        )
    ),
    STAND_HTTP + "test_a_narrated_stalker_rolls_initiative_with_advantage_and_records_"
    "nothing",
)
STANDING_ATTACKS = tuple(
    "tests/pipeline/rpg/test_m1_standing_attacks.py::" + t
    for t in (
        "test_a_weapon_attack_on_the_stalker_refuses_on_its_standing_invisible",
        "test_a_creatures_attack_on_the_stalker_refuses_the_same_way",
        "test_the_stalker_attacking_is_read_by_the_same_reader",
        "test_a_recorded_invisible_on_the_stalker_is_not_doubled",
        "test_without_the_grant_the_stalker_was_silently_hit",
        "test_creatures_with_no_standing_condition_are_unaffected",
    )
)
STALKER = "monsters.invisible_stalker.invisible_stalker"
_STANDING_ATTACKS_SAID = (
    "attacks by and against it read its standing Invisible through the "
    "attacks' shared condition reader: a character's weapon attack or a "
    "creature's attack on it refuses before any die exactly as a recorded "
    "Invisible does (sight that depends on a sense's range is not executable "
    "here), recorded Invisible is not doubled, nothing is stored, and with "
    "the standing view removed the Club rolls as if it were seen (the "
    "control); its own attacks are refused by the same reader, witnessed at "
    "the reader only, since its Wind Swipe refuses earlier on its own "
    "unexecuted mechanics"
)
#: A creature Reaction the code neither offers nor refuses (AC1, m1-ac).
REACTION_OPEN = (
    "Open (#231 M1, AC1 creature_attack_reaction and split): a creature's "
    "Reaction answering an attack on it (Parry, Riposte, Whirlwind of Sand, "
    "Redirect Attack, Reflexive Antennae, Protection, Deflect Missile) or its "
    "damage (Split) is neither offered nor refused, so such an attack always "
    "takes the Reaction-not-used branch (witnessed for Parry on the Knight); "
    "only Protective Magic is held."
)

# --- restatements of proved rows (each old sentence must occur once) ------
_WM_OLD = (
    "Open: an unmade choice is not guarded in play (an attack uses no mastery, "
    "the recorded stance for unmade choices), and the Long Rest swap of a kind "
    "is refused with the other rest options."
)


def _wm_new(witnessed: str) -> str:
    return (
        f"{SINCE}an unmade or short choice refuses before any die "
        "(missing_state, naming the choice) an attack whose weapon a remaining "
        "pick could still cover, never a weapon the rule cannot admit; a "
        "covered weapon and a complete choice play; once the sheet's repair "
        "chooses the kind the attack plays with its mastery, and an ordinary "
        "Turn refuses the unmade attack the same way; over the published "
        "store an unmade choice from setup is completed on the sheet; the "
        "repair removes only a repeated kind and never asks for more picks "
        f"than the choice offers. {witnessed} Open: the Long Rest swap of a "
        "kind is refused with the other rest options; an Opportunity Attack or "
        "Retaliation with an uncovered weapon is refused like any attack but "
        "not witnessed separately; the Weapon Mastery count the refusal reads "
        "is not in the attack's certificate (an override of it refuses "
        "through the recorded choice's schema, m1-cert)."
    )


_WM_SAME_CODE = (
    "Witnessed for the Fighter and the Barbarian only; this class's choice "
    "is read by the same play guard, with no witness of its own."
)
WEAPON_MASTERY = {
    f"classes.{c}.weapon_mastery/weapon_mastery": _wm_new(
        "Witnessed for this class and the Barbarian."
        if c == "fighter"
        else (
            "Witnessed for this class (a Longbow shot, which no Melee pick "
            "could cover, plays with a pick unmade; its AC1 case refuses an "
            "uncovered Melee weapon) and the Fighter."
            if c == "barbarian"
            else _WM_SAME_CODE
        )
    )
    for c in ("barbarian", "fighter", "paladin", "ranger", "rogue")
}

_ASI_CAT_OLD = (
    "Open: an ASI-slot pick of a Fighting Style feat refuses by name (no "
    "typed prerequisite is read)."
)
_ASI_CAT_NEW = (
    f"{SINCE}a Fighting Style feat taken through an Ability Score "
    "Improvement's feat choice is judged by the reviewed prerequisite route "
    "(a Fighting Style feature gained by the level the feat was taken, by the "
    "recorded level order) at setup, on the sheet and by the revision gate; "
    "an invented, doubled or surplus route is named and removable, and the "
    "missing level order is asked for only where it decides; play holds it "
    "through the same judge (grants.fighting_style), once per feat. Open: no "
    "level gain offers the pick (the ASI levels are not admitted gains); an "
    "attack through an ASI is witnessed for Archery only (a Fighter 1 / "
    "Wizard 4, since every Fighter 3+ weapon attack refuses on Improved "
    "Critical) and AC for Defense only."
)

RESTATE: dict[str, list[tuple[str, str]]] = {
    **{ident: [(_WM_OLD, new)] for ident, new in WEAPON_MASTERY.items()},
    # The m1-profiles note, as its plan writes it, superseded by m1-play 2d.
    STALKER: [
        (
            "Open: attacks by and against it do not read the standing "
            "condition (peer-owned; held unapplied_defense); the stat block's "
            "other traits and entries are M4.",
            f"{SINCE}{_STANDING_ATTACKS_SAID}. Open: no attack by or on it "
            "plays (Invisible's sight is not executable here); the stat "
            "block's other traits and entries are M4.",
        )
    ],
    "classes.cleric.divine_order/thaumaturge": [
        (
            "Open: two identical faulty entries share one repair key, so a "
            "second request fixes the second.",
            f"{SINCE}identical faulty cantrip entries (off the list, or the "
            "same wrong citation) are one choice made in one request, through "
            "the sheet too (preview, confirm, reload), keeping one and "
            "replacing the other; a lone removal takes every identical entry "
            "and spares the legal one.",
        )
    ],
    **{
        f"feats.{f}/category": [(_ASI_CAT_OLD, _ASI_CAT_NEW)]
        for f in ("archery", "defense", "great_weapon_fighting", "two_weapon_fighting")
    },
    "feats.archery/archery": [
        (
            "Open: no Paladin or Ranger attack witnesses their style features; "
            "an ASI-slot Archery still refuses by name (no typed prerequisite "
            "is read).",
            f"{SINCE}a Paladin 2 and a Ranger 2 holding it through their style "
            "features add +2 to a Longbow shot, certifying the class's style "
            "feature, and nothing without the feat; taken through an Ability "
            "Score Improvement it is held only where the feat choice's "
            "prerequisite route holds it, and a Fighter 1 / Wizard 4's Longbow "
            "attack adds +2 once, certifying the feat, the ASI's record, the "
            "style feature and the classes; held twice it applies once; the "
            "wrong level order, a missing or stale history where the order "
            "decides, no style feature, or a source granting no feat refuse "
            "by name before any die, and through another feat choice it takes "
            "the generic check. Open: a Fighter 4 ASI attack is witnessed at "
            "the reader only (every Fighter 3+ weapon attack refuses on "
            "Improved Critical); no level gain offers an ASI pick.",
        )
    ],
    "feats.defense/defense": [
        (
            "Open: no Paladin or Ranger AC witnesses their style features; an "
            "ASI-slot Defense refuses by name.",
            f"{SINCE}taken through an Ability Score Improvement it is held "
            "only where the feat choice's prerequisite route holds it, and then "
            "raises a Fighter's AC once. Open: no Paladin or Ranger AC "
            "witnesses their style features; no level gain offers an ASI pick.",
        )
    ],
    "feats.two_weapon_fighting/two_weapon_fighting": [
        (
            "Open: no Paladin or Ranger witness; an ASI-slot pick refuses by name.",
            f"{SINCE}an ASI-slot pick is judged by the same prerequisite route "
            "as the other style feats (held only where the feat choice holds "
            "it). Open: no Paladin or Ranger witness; no Two-Weapon Fighting "
            "attack through an ASI is witnessed; no level gain offers an ASI "
            "pick.",
        )
    ],
    "classes.paladin.fighting_style/fighting_style": [
        (
            "Open: no Paladin attack or AC witnesses the style in play;",
            f"{SINCE}a Paladin 2 holding Archery through this feature adds +2 "
            "to a Longbow shot, certifying it, and nothing without the feat. "
            "Open: no Paladin AC or other style attack witnesses it in play;",
        )
    ],
    "classes.ranger.fighting_style/fighting_style": [
        (
            "Open: no Ranger style feat pick, attack or AC is witnessed;",
            f"{SINCE}a Ranger 2 holding Archery through this feature adds +2 "
            "to a Longbow shot, certifying it, and nothing without the feat. "
            "Open: no Ranger style feat pick on the sheet, other style attack "
            "or AC is witnessed;",
        )
    ],
}

#: Sentences appended to a proved row's note (after the AC1 relabel).
APPENDS = {
    "character_origins.orc/relentless_endurance": (
        f"{SINCE}a creature's Multiattack on a non-acting Orc rolls when the "
        "hits' summed bounds cannot drop it (40 Hit Points) and refuses "
        "before any die when together they could (25), and an unknown earlier "
        "bound keeps the refusal; an untyped (C23) Orc Fighter 10 in the C22 "
        "grant test is judged the same way, and a Human takes both hits. "
        "Open: Temporary Hit Points are not counted (it "
        "over-refuses, never under-refuses); witnessed at the service seam, "
        "not through a delivered Turn."
    ),
    "classes.paladin.fighting_style/blessed_warrior": (
        f"{SINCE}identical faulty option cantrips are removed by their one key "
        "in one request, and a repeated standing cantrip loses only its "
        "repeat while the pick stays held."
    ),
    "classes.fighter.champion.improved_critical/improved_critical": (
        f"{SINCE}a Champion 3 or 7's weapon attack refuses before any die "
        "naming only improved_critical (Superior Critical is not gained), "
        "while a Fighter 2's attack, the Champion's save and AC, and a "
        "creature's bite on it play. Champion is C26's only Fighter subclass "
        "and an unchosen one refuses too, so every Fighter 3+ weapon attack "
        "in play refuses: a 19-20 critical needs a typed successor."
    ),
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": (
        f"{SINCE}a character's weapon attack on a Berserker 10 now reads the "
        "target's Reaction state from the Turn's coordination, as a "
        "creature's attack already did: refused before any die while its "
        "Reaction is unspent, rolled once it is taken."
    ),
}

#: New witnesses unioned into proved rows' tests.
ADDED: dict[str, tuple[str, ...]] = {
    **{ident: UNMADE_MASTERY for ident in WEAPON_MASTERY},
    "character_origins.orc/relentless_endurance": ORC,
    "classes.cleric.divine_order/thaumaturge": IDENTICAL_CANTRIPS,
    "classes.paladin.fighting_style/blessed_warrior": OPTION_CANTRIPS,
    **{
        f"feats.{f}/category": ASI_SHEET + ASI_PLAY_GUARDS
        for f in ("archery", "defense", "great_weapon_fighting", "two_weapon_fighting")
    },
    "feats.archery/archery": ASI_ARCHERY + ASI_PLAY_GUARDS + STYLE_ARCHERY_2,
    "feats.defense/defense": ASI_DEFENSE + ASI_SHEET,
    "feats.two_weapon_fighting/two_weapon_fighting": ASI_SHEET + ASI_PLAY_GUARDS,
    "classes.paladin.fighting_style/fighting_style": STYLE_ARCHERY_2[:1],
    "classes.ranger.fighting_style/fighting_style": STYLE_ARCHERY_2[1:],
    "classes.fighter.champion.improved_critical/improved_critical": IMPROVED_CRITICAL,
    "classes.barbarian.path_of_the_berserker.retaliation/retaliation": (
        RETALIATION_SPENT
    ),
    STALKER: STANDING_ATTACKS,
}

# --- newly linked rows (open, no proof, no note) ---------------------------
_OTHER = "its other entries are M4. Not playable: M1 closes no row."
_LR_NOTE = (
    f"{PARTIAL}this stat block's Legendary Resistance is typed as a save "
    "override (a failed save may become a success), the only typed shape of "
    "all 32 holders (pinned), so a save a die can still fail refuses before "
    "any die naming it, and one no die can fail rolls. Only the membership "
    "is this row's own: the behaviour is witnessed on the Tarrasque (a "
    "refused save, an automatic failure while Paralyzed refusing, a Topple it "
    "cannot fail resolving) and, in AC1, on the Adult Black Dragon. Open: the "
    "use itself (the creature's choice after a failed save, with uses per "
    f"day) is not executed; {_OTHER}"
)
LR_HOLDERS = (
    "monsters.aboleth.aboleth",
    "monsters.balor.balor",
    *(
        f"monsters.{c}_dragons.{age}_{c}_dragon"
        for c in (
            "black",
            "blue",
            "brass",
            "bronze",
            "copper",
            "gold",
            "green",
            "red",
            "silver",
            "white",
        )
        for age in ("adult", "ancient")
    ),
    "monsters.kraken.kraken",
    "monsters.lich.lich",
    "monsters.mummies.mummy_lord",
    "monsters.pit_fiend.pit_fiend",
    "monsters.solar.solar",
    "monsters.sphinxes.sphinx_of_lore",
    "monsters.sphinxes.sphinx_of_valor",
    "monsters.tarrasque.tarrasque",
    "monsters.unicorn.unicorn",
    "monsters.vampires.vampire",
)
_CHARMED_OPEN = (
    "Open: the qualifier is not read, so Charmed refuses even where the "
    "immunity cannot apply (an over-hold, no wrong result); no executable "
    f"Charmed entry reaches it, so that is witnessed at the seam; {_OTHER}"
)
LINK: dict[str, tuple[str, tuple[str, ...]]] = {
    "monsters.mages.archmage/archmage": (
        f"{PARTIAL}its conditional Charmed Immunity no longer changes damage: "
        "with its Protective Magic spent (see its Reactions row), a Club hit "
        "damages it and a Topple on it resolves; the Charmed condition "
        "refuses by name before any die (a Pirate's charming Enthralling "
        "Panache refuses earlier, on its own unexecuted mechanics). "
        f"{_CHARMED_OPEN}",
        CONDITIONAL["archmage"],
    ),
    **{
        f"{t}/reactions": (
            f"{PARTIAL}Protective Magic (it casts Shield or Counterspell, "
            f"{uses}) is held: an attack-roll hit on it refuses before any die, "
            "by a character's weapon or a creature's attack, while a use may "
            "remain and its Reaction is free (unrecorded uses leave one "
            "possible); with its Reaction taken, while Incapacitated or with "
            "its uses spent the hit deals its damage, and damage without an "
            "attack roll is never held (the creature route and the cases no "
            "Reaction answers are witnessed on the Archmage only; a weapon "
            "hit on each of the three). Open: Shield and Counterspell are not "
            f"executed; {_OTHER}",
            PROTECTIVE_MAGIC,
        )
        for t, uses in (
            ("monsters.mages.archmage", "3/Day, typed"),
            ("monsters.mages.mage", "3/Day, typed"),
            ("monsters.lich.lich", "unlimited, so a spent counter rules nothing out"),
        )
    },
    "monsters.vampires.vampire_familiar/vampire_familiar": (
        f"{PARTIAL}its conditional Charmed Immunity (its master's charm "
        "excepted, unread) no longer changes damage: a Club hit damages it; "
        f"the Charmed condition refuses by name before any die. {_CHARMED_OPEN}",
        CONDITIONAL["familiar"],
    ),
    "monsters.half_dragon.half_dragon/half_dragon": (
        f"{PARTIAL}its damage Resistance of a selected type still refuses, "
        "naming it, damage of a type its vocabulary admits, before any die, "
        "while a Club hit of another type damages it. Open: the selection "
        f"itself is not recorded or read; {_OTHER}",
        CONDITIONAL["half_dragon"],
    ),
    **{
        f"{h}/traits": (
            _LR_NOTE,
            LEGENDARY,
        )
        for h in LR_HOLDERS
    },
    "monsters.invisible_stalker.invisible_stalker/traits": (
        f"{PARTIAL}its Invisible trait is typed as a standing condition "
        "(CreatureConditionGrantFact), which combat entry reads for the "
        "Initiative roll only: Advantage at both doors, named once and "
        "recorded nowhere, and the Writer is told totals, never the condition "
        "or the dice; surprise (an unaware joiner too) cancels it; both doors "
        "govern the Invisible rule it names; an override of its traits or "
        "an active effect on it refuses before any die, and so does a grant "
        "this code cannot place; it is the only standing condition in C26 "
        f"(the profile row states the roll); {_STANDING_ATTACKS_SAID}. Open: "
        "its other defenses and the sheet read recorded conditions only, and "
        "no attack by or on it plays (Invisible's sight is not executable "
        f"here); {_OTHER}",
        STALKER_TRAITS + STANDING_ATTACKS,
    ),
    **{
        f"{h}/reactions": (
            f"Open omission on the M1 playability evidence, adapter "
            f"15b-d20-27: this stat block's {name} {what} is neither offered "
            "to the GameMaster nor refused, so play always takes the "
            f"Reaction-not-used branch; {seen}. Open (#231 M1): a witnessed "
            "correct result or a precise tested refusal; its other entries "
            "are M4. Not playable: M1 closes no row.",
            (),
        )
        for h, name, what, seen in (
            *(
                (
                    f"monsters.{h}",
                    "Parry",
                    "(adding to its AC against a hit it could turn into a miss)",
                    (
                        "witnessed in AC1: a Club totalling 18 against the Knight's "
                        "AC 18 lands its damage"
                        if h == "knight.knight"
                        else "the same shape is witnessed on the Knight only"
                    ),
                )
                for h in (
                    "bandits.bandit_captain",
                    "erinyes.erinyes",
                    "gladiator.gladiator",
                    "knight.knight",
                    "marilith.marilith",
                    "noble.noble",
                    "warriors.veteran_warrior",
                )
            ),
            (
                "monsters.pirates.pirate_captain",
                "Riposte",
                "(answering an attack on it)",
                "the shape is witnessed for Parry on the Knight only",
            ),
            (
                "monsters.mummies.mummy_lord",
                "Whirlwind of Sand",
                "(answering an attack on it)",
                "the shape is witnessed for Parry on the Knight only",
            ),
            (
                "monsters.goblins.goblin_boss",
                "Redirect Attack",
                "(changing an attack's target)",
                "not witnessed",
            ),
            (
                "monsters.rust_monster.rust_monster",
                "Reflexive Antennae",
                "(a consequence on being hit)",
                "not witnessed",
            ),
            (
                "monsters.shield_guardian.shield_guardian",
                "Protection",
                "(for its amulet's wearer, a bystander)",
                "not witnessed",
            ),
            (
                "monsters.stone_giant.stone_giant",
                "Deflect Missile",
                "(against ranged damage)",
                "not witnessed",
            ),
            (
                "monsters.ochre_jelly.ochre_jelly",
                "Split",
                "(when damage Bloodies it or is Lightning or Slashing)",
                "witnessed in AC1: a Club that Bloodies it deals its damage and "
                "nothing divides",
            ),
            (
                "monsters.black_pudding.black_pudding",
                "Split",
                "(when damage Bloodies it or is Lightning or Slashing)",
                "its weapon hits refuse earlier on Corrosive Form, which masks "
                "it; witnessed on the Ochre Jelly only",
            ),
            (
                "monsters.sphinxes.sphinx_of_wonder",
                "Burst of Ingenuity",
                "(+2 to a check or save within 30 feet, 2/Day)",
                "presumed from the source scan, not probed",
            ),
        )
    },
    "classes.fighter.ability_score_improvement/ability_score_improvement": (
        f"{PARTIAL}a Fighting Style feat taken through this Ability Score "
        "Improvement's feat choice is judged at setup, on the sheet and by the "
        "revision gate by the level it was taken, and held in play through "
        "the same judge, certifying this record: a Fighter's ASI Archery is "
        "held and certifies its route, and an ASI Defense raises its AC once. "
        "Open: its other options are not witnessed here; no level gain offers "
        "the pick; a Fighter 4 attack refuses on Improved Critical, so no "
        "Fighter ASI attack is witnessed. Not playable: M1 closes no row.",
        ASI_SHEET + ASI_ARCHERY[:1] + ASI_DEFENSE,
    ),
    "classes.wizard.ability_score_improvement/ability_score_improvement": (
        f"{PARTIAL}a Fighter 1 / Wizard 4's Archery taken through this "
        "Ability Score Improvement's feat choice is held by the recorded level "
        "order and adds +2 once to a Longbow attack, certifying this record; "
        "a Wizard 3 citing this level-4 choice is named once. Open: its other "
        "options are not witnessed here; no level gain offers the pick. Not "
        "playable: M1 closes no row.",
        (
            ASI_ARCHERY[1],
            ASI + "test_the_order_of_levels_decides_a_multiclass_asi_style",
            LEG + "test_a_feat_choice_never_gained_stays_mastery_legalitys_finding",
        ),
    ),
}

# --- AC1 ------------------------------------------------------------------
#: AC1 keys the styles chain does not link, linked here to several rows: the
#: key's sentence is appended to each note and its IDs join each proof.
AC1_LINK = {
    "conditional_creature_defense": (
        "monsters.mages.archmage/archmage",
        "monsters.vampires.vampire_familiar/vampire_familiar",
        "monsters.half_dragon.half_dragon/half_dragon",
    ),
    "weapon_mastery_choice": (
        "classes.fighter.weapon_mastery/weapon_mastery",
        "classes.barbarian.weapon_mastery/weapon_mastery",
    ),
    "legendary_resistance": tuple(f"{h}/traits" for h in LR_HOLDERS),
    "protective_magic": tuple(
        f"{t}/reactions"
        for t in (
            "monsters.mages.archmage",
            "monsters.mages.mage",
            "monsters.lich.lich",
        )
    ),
    # Omissions: the rows stay open and their notes say so.
    "creature_attack_reaction": tuple(
        f"monsters.{h}/reactions"
        for h in (
            "bandits.bandit_captain",
            "erinyes.erinyes",
            "gladiator.gladiator",
            "knight.knight",
            "marilith.marilith",
            "noble.noble",
            "warriors.veteran_warrior",
            "pirates.pirate_captain",
            "mummies.mummy_lord",
            "goblins.goblin_boss",
            "rust_monster.rust_monster",
            "shield_guardian.shield_guardian",
            "stone_giant.stone_giant",
        )
    ),
    "split": (
        "monsters.ochre_jelly.ochre_jelly/reactions",
        "monsters.black_pudding.black_pudding/reactions",
    ),
    "burst_of_ingenuity": ("monsters.sphinxes.sphinx_of_wonder/reactions",),
}
#: New AC1 keys with no row to carry them.
AC1_UNLINKED: dict[str, str] = {}
#: Proved rows claiming a character's attack on a creature: each states the
#: creature Reaction omission (AC1 creature_attack_reaction, split).
REACTION_AFFECTED = (
    *WEAPON_MASTERY,
    "feats.archery/archery",
    "feats.great_weapon_fighting/great_weapon_fighting",
    "feats.two_weapon_fighting/two_weapon_fighting",
    "classes.paladin.fighting_style/fighting_style",
    "classes.ranger.fighting_style/fighting_style",
    "classes.fighter.champion.additional_fighting_style/additional_fighting_style",
    "classes.barbarian.rage/rage_damage",
    "classes.rogue.sneak_attack/sneak_attack",
)

# --- detection ------------------------------------------------------------
#: Linked test files modified against BASE or untracked: sha256 of the
#: reviewed content and what it is. A different hash, or an unlisted file,
#: blocks the write.
REVIEWED = {
    "tests/pipeline/rpg/test_m1_playability.py": (
        "6ea8e575f9fad59727e845f01b9b3414987b07f78e70d88d22f2748f9120253a",
        "m1-play (settled): mastery, conditional defenses, Protective Magic "
        "with its delivered Turn and the character-target Reaction state, "
        "Legendary Resistance, Orc, Champion, Paladin/Ranger Archery",
    ),
    "tests/pipeline/rpg/test_m1_standing_attacks.py": (
        "4e4853963e907a43c4b43291f4a65949944b60de63489fdeb6eb72f29e8cb3dc",
        "m1-play 2d: the Stalker's standing Invisible in attacks, both "
        "directions, with its removed-view control",
    ),
    "tests/services/dnd5e_state/test_m1_sheet_legality_repairs.py": (
        "11a7e4f3a35cba39133ea6900cc24c15c5d359b123c7a0153cb91e4403d57690",
        "m1-legality: identical entries, mastery repair, the ASI style route",
    ),
    "tests/pipeline/rpg/test_m1_asi_fighting_style_play.py": (
        "0ea4c1666295d1fd8283106ff1808ae320e19e776433414511ba2313ddc7e348",
        "m1-legality: the ASI style route in play",
    ),
    "tests/pipeline/rpg/test_standing_invisible.py": (
        "aa5f1148d925686b7cebffd5746565b78d65f1a4eb107998b19211c0b18bc891",
        "profile fix (settled): the Stalker's standing Invisible at "
        "Initiative, unaware joiner, both doors governed, Writer told totals",
    ),
    "tests/ingestion/mechanical/test_standing_invisible_on_published_release.py": (
        "135124f2ff85ecd2fa9a5e069ae85dd6a5a0ae89fa91c1165fb71dcbb33e2d95",
        "profile fix (settled, read): a delivered narrated Stalker rolls "
        "2d20kh1+7, stores no condition, and no surface shows it",
    ),
    "tests/ingestion/mechanical/test_m1_mastery_choice_on_published_release.py": (
        "97d755e152e3c05a989163112bdadd2b2ff892e8a7d9ffc16a9cd530b30860c5",
        "m1-legality: an unmade mastery completed on the sheet",
    ),
    "tests/pipeline/rpg/test_m1_creation_numbers.py": (
        "96807ef7891f46afdcfdd6caee49b6ba472860396242df32a167278e94f9f446",
        "m1-proofs (mine): Initiative and save numbers",
    ),
    "tests/pipeline/rpg/test_profile_initiative_evidence.py": (
        "d039f1269bb7383a0eec37091c6b28a23de410d8f1e170e90b543237ecadd183",
        "m1-profiles: the profile Initiative evidence",
    ),
    "tests/pipeline/orchestrator/test_order_bonus_turn.py": (
        "4e9aea36f22132e3fa08c84985c906ab9599ac7eea3c62ea564cdc2298e465f8",
        "adapter pin 15b-d20-26 -> -27 (cert)",
    ),
    "tests/pipeline/rpg/test_bounded_checks.py": (
        "93151cf5f793368dbfe0e2202fd6742a505062b521eb23b52dd854e2eb41d22d",
        "adapter pin 15b-d20-26 -> -27 (cert)",
    ),
    "tests/pipeline/rpg/test_ac1_contributor_comparison.py": (
        "f1e1070d99939d22ba8d6d5fd02c045a14634d18ab863cfdfe1f91438a6dbc13",
        "m1-ac (settled; the hash its README records): new knobs, probes and "
        "seven controls, all linked here; base IDs kept and collected",
    ),
    "tests/pipeline/rpg/test_c22_grant_runtime.py": (
        "9ac2492cb64623321a63e2d402b939f000f41985a3964db4d4273e724a3da8a6",
        "m1-play: the unlinked later-turn test renamed to the summed bound",
    ),
    "tests/pipeline/rpg/test_fighting_style_play.py": (
        "796eaf41d03b70d88ce5933a18ca6949c355bac06ea16642f21b043e5dbb4889",
        "m1-legality: a docstring, and the generic-check witness",
    ),
    "tests/pipeline/rpg/test_printed_initiative.py": (
        "6d3f4cbe842ec6735a08f13ed00ab251df3b0516011f55004e2a4f22ad206e20",
        "profile fix: the Stalker rolls 2d20kh1",
    ),
    "tests/pipeline/rpg/test_weapon_attacks.py": (
        "8dc9bed8b7d4a9b232431812e1a197dff1e34a61e7adc627a7bdfda0557768c7",
        "m1-play: _fighter records 3 uncarried kinds, so still no mastery",
    ),
}
#: The AC1 catalogue the notes were written against (m1-ac's settled hash).
AC1_CATALOGUE_SHA = "956e37ebb9440bd41573761c2d40bbf7c9a059adbc8ad7e8e7b75f32294b23f4"
#: Untracked test files no row links, and why.
UNLINKED_FILES = {
    "tests/pipeline/rpg/test_m1_evidence_certification.py": (
        "the cert peer's certification tests; gate evidence, not row evidence"
    ),
}
#: Collected nodes in new files (or new test functions in modified linked
#: files) that no row links, and why.
UNLINKED_NODES: dict[str, str] = {}
