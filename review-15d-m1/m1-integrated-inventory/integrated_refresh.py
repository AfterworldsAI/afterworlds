"""Reviewed data for the M1 integrated-play inventory refresh (CRD Issue 15d,
#231): what ``refresh.py`` changes, and why. Data only.

Still the recorded C25. Only the adapter moves, to ``15b-d20-23``
(``recert.py``: no fact, operation, governing set, pin or exclusion moved,
so the manifest stays ``15b-manifest-18``). No generated row field moves
and no disposition changes: this refresh closes, credits and transitions
nothing. It links the batch's new witnesses and corrects note text the
batch made untrue.

Behaviour sources (peers' working tree on ``0f8a5830``): the aura worker's
per-target ``aura_coverage``, death-save totals and Immunity provenance
(``tests/pipeline/rpg/test_auras.py``,
``tests/pipeline/orchestrator/test_aura_turns.py``); the mask worker's
diagnostic controls (``tests/pipeline/orchestrator/test_m1_integrated_masks.py``);
the sheet worker's Expertise legality (``../m1-integrated-sheet/``).

Fragments are ASCII and never span the release label.
"""

from __future__ import annotations

BASE = "0f8a5830"
#: (rows, linked IDs, guarded rows) of the inventory at ``BASE`` (#255).
BASE_COUNTS = (5803, 1412, 90)
VERSION_CHANGE = {"adapter_version": ("15b-d20-22", "15b-d20-23")}

TAG = "M1 integrated play, adapter 15b-d20-23"

PROTECTION = "classes.paladin.aura_of_protection/aura_of_protection"
COURAGE = "classes.paladin.aura_of_courage/aura_of_courage"
DEVOTION = "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion"
MINDLESS = "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage"
MONK_UD = "classes.monk.unarmored_defense/unarmored_defense"
SHADOW = "feats.boon_of_the_night_spirit/shadowy_form"
STROKE = "classes.rogue.stroke_of_luck/stroke_of_luck"

AU = "tests/pipeline/rpg/test_auras.py::"
AT = "tests/pipeline/orchestrator/test_aura_turns.py::"
MK = "tests/pipeline/orchestrator/test_m1_integrated_masks.py::"


def _p(prefix: str, name: str, *params: str) -> list[str]:
    return [f"{prefix}{name}[{p}]" for p in params] or [prefix + name]


_GAP = (
    "the delivered record of a no-save hit says the condition met an Immunity "
    "but not whose (runtime provenance gap, reported to the runtime owner)"
)
_RECORDED = (
    "the operation's audit records each executed Immunity that changed it, with "
    f"its holder and the feature's certified digest ({TAG}; aura_immunities)"
)

#: (exact text in the note at BASE, replacement, why): each must occur once.
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    PROTECTION: [
        (
            "auras_in_range is one list per operation, so an operation whose "
            "savers the list cannot separate refuses;",
            "auras_in_range is one list per operation, so an operation whose "
            "savers it cannot separate refuses, except an area save effect, "
            "whose holder the GameMaster may name per target in aura_coverage "
            f"({TAG});",
            "aura_coverage separates an area effect's savers",
        ),
    ],
    COURAGE: [
        (
            f"Open: {_GAP}; the range",
            f"Since the {TAG} {_RECORDED}; for Courage this is witnessed at the "
            "service seam (an ally left unfrightened, with the digest on the "
            "record), not through a delivered Turn. Open: the range",
            "the provenance gap is closed (service._with_immunities)",
        ),
    ],
    DEVOTION: [
        (
            f"Open: {_GAP}; clause-borne",
            f"Since the {TAG} {_RECORDED}, through a delivered Turn, and at "
            "the seam an area effect's Immunity reaches only the target its "
            "aura_coverage names. Open: clause-borne",
            "the provenance gap is closed (service._with_immunities)",
        ),
    ],
    MINDLESS: [
        (
            f"Open: {_GAP}.",
            f"Since the {TAG} {_RECORDED}, through a delivered Turn.",
            "the provenance gap is closed (service._with_immunities)",
        ),
    ],
    SHADOW: [
        (
            "Open: Psychic or Radiant in Darkness has no delivered-Turn witness.",
            "Open: Psychic or Radiant in Darkness has no playable delivered-Turn "
            f"witness; a diagnostic control ({TAG}) lifts only the sight guard "
            "for Darkness, and the delivered Turn then halves the Bludgeoning "
            "part and leaves the Radiant (Priest Acolyte Mace) or Psychic "
            "(Grimlock Bone Cudgel) part whole.",
            "m1-integrated masks: the seam beneath the sight guard",
        ),
    ],
    MONK_UD: [
        (
            "Open: from Monk 3 Deflect Attacks (untyped) refuses the attack "
            "first, so the base is not witnessed there.",
            "Open: from Monk 3 Deflect Attacks (untyped) refuses the attack "
            "first, so the base is not played there; a diagnostic control "
            f"({TAG}) removing only that guard shows the base read for a Monk 3 "
            "and a Monk 19 (unarmored, with a Shield, in Leather), and a "
            "delivered Monk 3 Turn read at Armor Class 15.",
            "m1-integrated masks: the seam beneath Deflect Attacks",
        ),
    ],
}

#: Hand-written sentences appended to a row's note.
APPENDS: dict[str, str] = {
    PROTECTION: (
        f"Since the {TAG}: a covered death save's recorded total is the face "
        "plus the bonus (the raw roll keeps the face), shown or hidden, and on "
        "a resume from the ledger; an area save effect's aura_coverage gives "
        "the bonus to exactly the targets it names, validated before any die, "
        "through a delivered Turn."
    ),
    STROKE: (
        f"Beneath Thief's Reflexes ({TAG}, a diagnostic control): a Rogue 20's "
        "Initiative rolls without Stroke of Luck, which cannot reach it (a "
        "Dexterity check with no target number cannot fail), while a check "
        "against a DC still refuses naming it."
    ),
}

#: IDs added to each refreshed row's proof.
ADDED: dict[str, list[str]] = {
    PROTECTION: [
        *_p(
            AT,
            "test_a_covered_death_save_is_delivered_with_its_total",
            "shown",
            "hidden",
        ),
        AT + "test_an_uncovered_death_save_keeps_the_face_as_its_total",
        AT + "test_a_resumed_covered_death_save_keeps_its_total",
        AT + "test_an_area_save_covers_only_the_target_its_coverage_names",
        AT + "test_an_area_save_with_one_list_for_two_savers_draws_no_die",
        *_p(
            AU,
            "test_a_covered_death_saves_record_total_is_face_plus_bonus",
            "True-8-11-success",
            "False-8-8-failure",
            "True-1-4-critical_failure",
            "True-20-23-critical_success",
        ),
        AU + "test_aura_coverage_covers_only_the_named_target_of_an_area",
        AU + "test_aura_coverage_is_validated_before_any_die",
    ],
    DEVOTION: [
        AU + "test_per_target_immunity_never_crosses_to_an_uncovered_target",
        AU + "test_an_unchosen_paladin_7_already_charmed_is_asked_for_its_repair",
    ],
    MINDLESS: [
        AU + "test_an_unchosen_raging_barbarian_6_already_frightened_is_asked",
        AU + "test_an_unchosen_barbarian_6_entering_rage_charmed_refuses",
    ],
    MONK_UD: [
        *_p(
            MK,
            "test_beneath_deflect_attacks_a_monks_armor_class_reads_unarmored_defense",
            "unarmored-3",
            "unarmored-19",
            "shield-3",
            "shield-19",
            "leather-3",
            "leather-19",
        ),
        MK + "test_lifting_deflect_attacks_a_monk_3_turn_reads_unarmored_defense",
    ],
    SHADOW: _p(
        MK,
        "test_lifting_the_sight_guard_shadowy_form_resists_in_darkness",
        "mace-radiant",
        "cudgel-psychic",
    ),
    STROKE: [
        MK + "test_beneath_thiefs_reflexes_a_rogue_20s_initiative_rolls_without_"
        "stroke_of_luck",
    ],
}

ADDED[PROTECTION] += [
    AT + "test_a_player_rolled_covered_death_save_reads_11_everywhere",
    *_p(AU, "test_a_paladin_inside_the_breath_covers_its_named_ally", "first", "last"),
    AU + "test_an_earlier_attack_on_the_paladin_still_unsettles_the_breath",
    AU + "test_a_zero_hp_save_after_the_breath_keeps_the_narrow_refusal",
    AU + "test_a_holder_inside_the_area_is_still_asked_about_the_others",
]
ADDED[COURAGE] = [
    AU + "test_courage_leaves_its_ally_unfrightened_with_its_digest_on_the_record",
]
APPENDS[PROTECTION] += (
    " A Paladin among a breath's targets saves with its own bonus and covers "
    "the ally it names, in either list order, and no unnamed target; the "
    "simultaneous saves read the holder from state before the effect, while an "
    "earlier attack on the Paladin in the same Turn, or a covered target's later "
    "zero-Hit-Point save, still refuses before any die, naming it."
)

THAUM = "classes.cleric.divine_order/thaumaturge"
OR = "tests/services/dnd5e_state/test_order_role_sheet.py::"
#: Protector with part of its training (the role judge Thaumaturge's row
#: already links; the Protector and Warden rows carry no proof).
ADDED[THAUM] = _p(
    OR,
    "test_protector_missing_part_of_its_training_is_named_and_repaired",
    "ArmorTrainingGrant",
    "WeaponProficiencyGrant",
)
APPENDS[THAUM] = (
    f"Since the {TAG} the role judge also names Protector recorded with only "
    "part of its training (Heavy armor or Martial weapons missing) and offers "
    "the whole role through the sheet repair; the Druid's Warden takes the same "
    "code, with no linked witness."
)

ROGUE_EXPERTISE = "classes.rogue.expertise/expertise"
PRIMAL = "classes.barbarian.primal_champion/primal_champion"
BODY_MIND = "classes.monk.body_and_mind/body_and_mind"
EG = "tests/pipeline/rpg/test_expertise_check_guard.py::"
EL = "tests/services/dnd5e_state/test_expertise_legality.py::"
CAP = "tests/pipeline/rpg/test_capstone_fixed_increases.py::"


def _capstone(param: str) -> list[str]:
    return [
        CAP + f"{name}[{param}]"
        for name in (
            "test_the_selected_release_types_no_capstone_increase",
            "test_a_level_20_holders_increased_scores_refuse_by_name",
            "test_at_level_19_the_same_scores_read",
            "test_a_recorded_increase_still_refuses_on_its_untyped_source",
            "test_bypassing_the_guard_shows_the_silent_base_score",
        )
    ]


#: Rows with no proof at BASE that this refresh proves, staying ``open``
#: (partial): the proof binds the header and the row's digest.
MINTED: dict[str, str] = {
    ROGUE_EXPERTISE: (
        f"Partial on the {TAG}: C25 types the Rogue's two Expertise choices "
        "(ExpertiseChoiceFact). A made choice doubles the proficiency bonus on "
        "its skill check; an unmade one is named at setup, Accept, the sheet "
        "repair (offering only proficient skills; one of two, a stray or a "
        "removal alone refused unwritten) and after a level gain, and a check "
        "the open choice could double refuses before the die (missing state), "
        "while a skill it cannot reach rolls. Open: the second pair at Rogue 6 "
        "(no admitted level reaches it), and the other Expertise sources' rows."
    ),
    PRIMAL: (
        f"Guarded, not executed, on the {TAG}: C25 types no Primal Champion "
        "increase, so a Barbarian 20's Strength and Constitution read the base "
        "score; each affected read refuses before any die, naming it, and the "
        "Hit Point maximum is not established, while the same Barbarian at 19 "
        "reads as before and an increase recorded on the sheet still refuses "
        "on its untyped source. Open: the increase itself (+4, maximum 25), "
        "which needs a reviewed successor."
    ),
    BODY_MIND: (
        f"Guarded, not executed, on the {TAG}: C25 types no Body and Mind "
        "increase, so a Monk 20's Dexterity and Wisdom read the base score; "
        "each affected read refuses before any die, naming it (a Monk 20's "
        "Initiative refuses while its Strength check rolls), while the same "
        "Monk at 19 reads as before and an increase recorded on the sheet still "
        "refuses on its untyped source. Open: the increase itself (+4, maximum "
        "25), which needs a reviewed successor."
    ),
}
ADDED[ROGUE_EXPERTISE] = [
    EG + "test_an_unmade_expertise_refuses_an_eligible_check_before_the_die",
    EG + "test_a_check_the_open_choice_cannot_reach_proceeds",
    EG + "test_the_made_choice_carries_expertise",
    EL + "test_the_legal_rogue_records_two_expertise_in_skills_it_is_proficient_in",
    EL + "test_setup_names_each_unmade_expertise"
    "[classes.rogue-1-d8-classes.rogue.expertise/expertise-2]",
    EL + "test_setup_still_refuses_invented_expertise",
    EL + "test_accept_refuses_an_unmade_expertise_and_stores_the_made_one",
    EL + "test_a_stored_rogue_picks_its_expertise_through_the_sheet",
    EL + "test_a_refused_expertise_is_removed_and_replaced_in_one_request",
    EL + "test_a_stored_rogue_without_expertise_still_gains_rogue_2",
]
ADDED[PRIMAL] = [
    *_capstone("primal-champion"),
    CAP + "test_a_barbarian_20s_hit_point_maximum_is_not_established",
]
ADDED[BODY_MIND] = [
    *_capstone("body-and-mind"),
    CAP + "test_a_monk_20s_initiative_refuses_before_any_die_and_a_strength_check_"
    "rolls",
]

#: AC1 keys new since BASE, each linked to its row (sentence appended).
AC1_NEW: dict[str, str] = {"body_and_mind": BODY_MIND, "primal_champion": PRIMAL}
#: AC1 controls new since BASE and the keys each proves.
AC1_CONTROLS_NEW: dict[str, tuple[str, ...]] = {
    "test_emptying_the_fixed_increases_is_reported": (
        "body_and_mind",
        "primal_champion",
    ),
}

#: Linked IDs removed (id -> why). None: every linked ID still collects.
DROPPED: dict[str, str] = {}

#: Injected controls among the added IDs (C21's tracer, on the dry run).
NEGATIVES: dict[str, str] = {}

_MASK = (
    "a mask diagnostic: it first asserts the ordinary refusal, then removes one "
    "outer guard and shows the seam beneath; the outer feature is unexecuted, "
    "so it is no positive proof (the unmodified refusal witnesses stay linked)"
)
#: Linked tests that bypass a guard or mask (monkeypatched, so C21's tracer
#: cannot see them): explicit diagnostics or controls, counted like
#: negatives, so no row rests on them.
DIAGNOSTICS: dict[str, str] = {
    **dict.fromkeys(ADDED[MONK_UD], _MASK),
    **dict.fromkeys(ADDED[SHADOW], _MASK),
    **dict.fromkeys(ADDED[STROKE], _MASK),
    "tests/pipeline/rpg/test_hidden_acquisition_preferences.py::"
    "test_beneath_indomitable_a_hidden_gain_comes_before_the_death_save": _MASK,
    **dict.fromkeys(
        [
            CAP + "test_bypassing_the_guard_shows_the_silent_base_score" f"[{p}]"
            for p in ("primal-champion", "body-and-mind")
        ],
        "a bypass control: the guard removed, the base score reads silently",
    ),
    **dict.fromkeys(
        [
            "tests/pipeline/rpg/test_order_cantrip_evidence.py::"
            "test_bypassing_the_validation_shows_the_exploit_it_prevents",
            "tests/pipeline/rpg/test_order_check_bonus.py::"
            "test_bypassing_the_guard_shows_the_omission_it_prevents",
        ],
        "a bypass control: the guard removed, the exploit or omission it prevents",
    ),
}

#: Not linked, stated.
UNLINKED: dict[str, str] = {
    "tests/pipeline/rpg/test_writer_views_m1.py": (
        "presentation only (what the Writer is handed: the Initiative order and "
        "the character's own damage and Hit Points; hidden and unseen facts "
        "kept out); no mechanics change and no row claim, and the linked HTTP "
        "playtest asserts the same lines"
    ),
    "tests/pipeline/orchestrator/test_writer_damage_views_turn.py": (
        "presentation only, as test_writer_views_m1.py"
    ),
    EL + "test_setup_names_each_unmade_expertise"
    "[classes.bard-2-d8-classes.bard.expertise/expertise-2]": (
        "the Bard's Expertise row carries no proof; this refresh mints the "
        "Rogue's only (its play guard is witnessed for the Rogue)"
    ),
    EL + "test_setup_names_each_unmade_expertise"
    "[classes.ranger-2-d10-classes.ranger.deft_explorer/expertise-1]": (
        "as the Bard's"
    ),
    EL + "test_setup_names_each_unmade_expertise"
    "[classes.wizard-2-d6-classes.wizard.scholar/scholar-1]": "as the Bard's",
    "tests/services/dnd5e_state/test_origin_setup.py::"
    "test_the_setup_prompt_v3_directs_expertise_and_complete_order_training": (
        "a setup prompt-contract pin (prompt owner), no row claim"
    ),
}
