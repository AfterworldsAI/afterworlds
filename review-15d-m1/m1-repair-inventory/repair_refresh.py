"""Reviewed data for the M1 contributor-precision and choice-repair inventory
refresh (CRD Issue 15d, #231): what ``refresh.py`` changes, and why. Data
only.

Still the recorded C25. Only the adapter moves, to ``15b-d20-25``
(``recert.py``: no fact, operation, governing set, pin or exclusion moved, so
the manifest stays ``15b-manifest-18``). No generated row field moves and no
disposition changes: this refresh closes, credits and transitions nothing.

Behaviour sources (peers' working tree on ``0eecdc10``): m1-precision, the
AC1 catalogue's four over-holds made precise (``relentless_endurance``,
``death_burst``, ``greater_magic_resistance`` with its ``magic_scan``;
``tests/pipeline/rpg/test_ac1_contributor_comparison.py``,
``tests/pipeline/rpg/test_prose_holds.py``); the AC2 class-choice repair
(``../m1-choice-repair/README.md``: Order-role cantrips, Weapon Mastery,
Fighting Style feat provenance); a peer's play change
(``grants.mastery_kind_refusal`` takes the character and admits a weapon it
is proficient with), so the Paladin's, Ranger's and Rogue's choices are asked
and played (``tests/services/dnd5e_state/test_mastery_legality.py``).

Everything the damage refresh declared stays declared: its diagnostics,
negatives and unlinked IDs are carried (``../m1-damage-inventory/``).

Fragments are ASCII and never span the release label.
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


#: The damage refresh's data (carried declarations).
prev = _load(
    "damage_refresh_data",
    Path(__file__).resolve().parents[1] / "m1-damage-inventory" / "damage_refresh.py",
)

BASE = "0eecdc10"
#: (rows, linked IDs, guarded rows) of the inventory at ``BASE`` (#257).
BASE_COUNTS = (5803, 1483, 90)
VERSION_CHANGE = {"adapter_version": ("15b-d20-24", "15b-d20-25")}

TAG = "M1 contributor precision and choice repair, adapter 15b-d20-25"

ORC = "character_origins.orc/relentless_endurance"
THAUM = "classes.cleric.divine_order/thaumaturge"
FIGHTER_WM = "classes.fighter.weapon_mastery/weapon_mastery"
BARBARIAN_WM = "classes.barbarian.weapon_mastery/weapon_mastery"
ROGUE_WM = "classes.rogue.weapon_mastery/weapon_mastery"
PALADIN_WM = "classes.paladin.weapon_mastery/weapon_mastery"
RANGER_WM = "classes.ranger.weapon_mastery/weapon_mastery"

A1 = "tests/pipeline/rpg/test_ac1_contributor_comparison.py::"
PH = "tests/pipeline/rpg/test_prose_holds.py::"
CR = "tests/services/dnd5e_state/test_class_cantrip_repair.py::"
ML = "tests/services/dnd5e_state/test_mastery_legality.py::"


def _p(prefix: str, name: str, *params: str) -> list[str]:
    return [f"{prefix}{name}[{p}]" for p in params] or [prefix + name]


NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {}

#: Hand-written sentences appended to a row's note.
APPENDS: dict[str, str] = {
    ORC: (
        f"Since the {TAG}: another character's weapon attack hands the hold its "
        "damage bound, so a Club (bound 8) strikes an Orc at 9 or more Hit "
        "Points in the ordinary Turn and still refuses before any die at 8 or "
        "fewer (this route cannot ask the Orc's player); a Vulnerable Orc's "
        "bound doubles (simulated: no typed character grant gives Vulnerability). "
        "Every executable creature entry's damage has a known most, so no "
        "creature route reaches the seam's fail-closed unknown bound."
    ),
    THAUM: (
        f"Since the {TAG} the role and class cantrip repair excludes a cantrip "
        "only when an entry no pick moves knows it, so one request may free a "
        "role cantrip for the class (through the sheet: preview writes nothing, "
        "confirm, reload); a result knowing a cantrip twice is refused unwritten "
        "and Keep is not offered for a cantrip a legal entry already knows, "
        "while a cantrip whose citation alone was wrong keeps it; a cantrip "
        "cited to a Divine Order role the character never gained (a Wizard's "
        "Guidance) is named and removable. Open: two identical faulty entries "
        "share one repair key, so a second request fixes the second."
    ),
}

#: IDs added to each refreshed row's proof.
ADDED: dict[str, list[str]] = {
    ORC: [
        PH + "test_a_delivered_turn_lets_a_character_strike_an_orc_it_cannot_drop",
        *_p(
            PH,
            "test_the_orc_bound_is_exact_and_doubles_for_vulnerability",
            "8-False-False",
            "9-False-True",
            "16-True-False",
            "17-True-True",
        ),
        A1 + "test_no_executable_creature_entry_has_an_unbounded_damage_term",
        A1 + "test_a_precision_refusal_rolls_no_die[relentless_endurance-8]",
    ],
    THAUM: [
        CR + "test_a_cantrip_the_role_pick_frees_is_offered_to_the_class",
        *_p(
            CR,
            "test_a_cantrip_known_twice_by_the_result_is_refused",
            "role-left-standing",
            "both-take-it",
        ),
        CR + "test_keep_is_not_offered_for_a_cantrip_a_legal_class_entry_knows",
        CR + "test_keep_is_still_offered_when_only_the_citation_was_wrong",
        CR + "test_a_cantrip_a_legal_class_entry_knows_is_not_offered_in_place",
        CR + "test_a_role_cantrip_without_the_order_is_named_and_removable",
        CR + "test_a_gained_thaumaturge_cantrip_is_not_named",
        CR + "test_the_freed_cantrip_reaches_the_class_through_the_sheet",
    ],
}

_WM_OPEN = (
    "Open: an unmade choice is not guarded in play (an attack uses no "
    "mastery, the recorded stance for unmade choices), and the Long Rest swap "
    "of a kind is refused with the other rest options."
)
_PROF_WM = (
    "sheet legality and play of the {cls}'s Weapon Mastery choice from its "
    "typed WeaponMasteryChoiceFact (2 kinds of weapons it is proficient with): "
    "setup, the sheet and play judge a kind by one predicate "
    "(grants.mastery_kind_refusal, with the character), so the sheet offers "
    "exactly what play admits ({offered}); an unmade or short choice is named "
    "(a note at setup); a chosen Club applies Slow in an attack, a hit not "
    "selecting it uses none, and the same character with other kinds is "
    "refused Slow before any die and still hits"
)
#: Rows with no proof at BASE that this refresh proves, staying ``open``
#: (partial): the proof binds the header and the row's digest.
MINTED: dict[str, str] = {
    FIGHTER_WM: (
        f"Partial on the {TAG}: sheet legality of the Fighter's Weapon Mastery "
        "choice from its typed WeaponMasteryChoiceFact: 3 kinds at level 1, 4 "
        "at 4 and 6 at 16, any Simple or Martial weapon (a Longbow too). An "
        "unmade or short choice is named (a note at setup, since a proposal "
        "cannot state the choice's schema; the Sojourner makes it on the sheet "
        "after setup), too many kinds, an unknown kind or a choice under a "
        "Weapon Mastery not gained are refused, a revision may not add a "
        "fault, and the sheet repair chooses the kinds (preview, confirm, "
        "reload) with the shape advancement writes. A chosen Club applies Slow "
        "in an attack through the predicate the proficiency rules share. "
        f"{_WM_OPEN}"
    ),
    BARBARIAN_WM: (
        f"Partial on the {TAG}: sheet legality of the Barbarian's Weapon Mastery "
        "choice from its typed WeaponMasteryChoiceFact: 2 kinds at level 1 and "
        "4 at 10, Simple or Martial Melee weapons only (a Longbow is named). An "
        "unmade or short choice is named (a note at setup), a kind the rule "
        "refuses takes no place in the count, the sheet repair removes it and "
        "chooses in one request, and picks past the count or a kind not "
        f"offered are refused unwritten. {_WM_OPEN}"
    ),
    ROGUE_WM: (
        f"Partial on the {TAG}: "
        + _PROF_WM.format(
            cls="Rogue",
            offered="Simple, and Martial with Finesse or Light: a Rapier, not a "
            "Greatsword or Longbow",
        )
        + ". A recorded kind without proficiency (a Greatsword) is named, "
        "removable and refused in play before any die, and once repaired the "
        "attack applies the mastery chosen; a kind resting on an erased "
        "proficiency grant is named and refused, not ignored; a wrongly recorded "
        "Martial proficiency is named once (by proficiency legality) and never "
        "offered a kind, and the sheet removes the grant and the kind and "
        "chooses a Club in one request (removing the grant alone is refused "
        "unwritten); a choice under another schema refuses in play and is chosen "
        "again on the sheet; a stored Rogue chooses on the sheet (preview, "
        "confirm, reload) and attacks with it. Missing evidence (no character, "
        "or a rule typing no limit) fails closed as missing authority. " + _WM_OPEN
    ),
    PALADIN_WM: (
        f"Partial on the {TAG}: "
        + _PROF_WM.format(cls="Paladin", offered="Simple and Martial weapons")
        + ". Only the Club and Dagger are played; the proficiency faults and the "
        "sheet repair are witnessed for the Rogue, which takes the same code. "
        + _WM_OPEN
    ),
    RANGER_WM: (
        f"Partial on the {TAG}: "
        + _PROF_WM.format(cls="Ranger", offered="Simple and Martial weapons")
        + ". Only the Club and Dagger are played; the proficiency faults and the "
        "sheet repair are witnessed for the Rogue, which takes the same code. "
        + _WM_OPEN
    ),
}
_ASKED = "test_a_proficiency_limited_mastery_is_asked_from_proficient_kinds"
_APPLIES = "test_a_chosen_proficient_kind_applies_its_mastery_in_an_attack"
ADDED[ROGUE_WM] = [
    ML + f"{_ASKED}[classes.rogue-offered2-withheld2]",
    ML + f"{_APPLIES}[classes.rogue]",
    ML + "test_a_rogues_recorded_kind_is_judged_by_proficiency",
    ML + "test_a_kind_without_proficiency_refuses_before_any_die",
    ML + "test_an_erased_proficiency_grant_unseats_its_kind",
    ML + "test_a_wrongly_recorded_proficiency_is_not_offered_nor_named_twice",
    ML + "test_the_sheet_repairs_the_grant_and_the_kind_resting_on_it",
    ML + "test_a_choice_under_another_schema_is_named_and_chosen_again",
    ML + "test_missing_evidence_is_missing_authority_not_a_verdict",
    ML + "test_a_stored_rogue_chooses_on_the_sheet_and_attacks_with_it",
]
ADDED[PALADIN_WM] = [
    ML + f"{_ASKED}[classes.paladin-offered0-withheld0]",
    ML + f"{_APPLIES}[classes.paladin]",
]
ADDED[RANGER_WM] = [
    ML + f"{_ASKED}[classes.ranger-offered1-withheld1]",
    ML + f"{_APPLIES}[classes.ranger]",
]
ADDED[FIGHTER_WM] = [
    *_p(
        ML,
        "test_an_unmade_choice_is_named_with_the_classes_count",
        "classes.fighter-1-3",
        "classes.fighter-4-4",
        "classes.fighter-16-6",
    ),
    ML + "test_a_barbarian_cannot_take_a_ranged_kind_and_a_fighter_can",
    ML + "test_too_many_kinds_and_a_choice_never_gained_are_named",
    ML + "test_setup_names_each_fault_and_accepts_the_legal_build",
    ML + "test_a_revision_may_not_add_a_mastery_fault_but_a_stored_one_stays",
    ML + "test_a_stored_sheet_without_the_choice_is_repaired_through_the_sheet",
    ML + "test_the_choice_the_builder_makes_is_a_level_one_choice",
    # Counterpart to the proficiency rules' play witnesses: the Fighter's
    # category rule still applies Slow through the shared predicate.
    ML + "test_a_fighters_choice_is_unchanged_control",
]
ADDED[BARBARIAN_WM] = [
    *_p(
        ML,
        "test_an_unmade_choice_is_named_with_the_classes_count",
        "classes.barbarian-1-2",
        "classes.barbarian-10-4",
    ),
    ML + "test_a_barbarian_cannot_take_a_ranged_kind_and_a_fighter_can",
    ML + "test_the_repair_removes_a_bad_kind_and_chooses_in_one_request",
    ML + "test_the_repair_refuses_picks_past_the_count_and_unoffered_kinds",
    ML + "test_setup_names_each_fault_and_accepts_the_legal_build",
    ML + "test_the_sheet_removes_an_invented_kind",
]

#: AC1 keys new since BASE, each linked to its row (sentence appended).
AC1_NEW: dict[str, str] = {}
#: AC1 controls new since BASE and the linked keys each proves.
AC1_CONTROLS_NEW: dict[str, tuple[str, ...]] = {
    "test_unbounding_the_weapon_attack_restores_the_orc_over_refusal": (
        "relentless_endurance",
    ),
}
#: AC1 keys whose unlinked reason the batch made untrue, restated.
AC1_OPEN_CHANGED: dict[str, str] = {
    "greater_magic_resistance": (
        "a creature trait group (the Rakshasa's traits row holds several "
        "traits): a save forced by an entry the source labels magical (the "
        "Third Roar, prose_holds.MAGICAL_EFFECTS reviewed against magic_scan) "
        "refuses before any die naming it, not executed; the over-hold on "
        "nonmagical effects is lifted, and spell attacks and remote observation "
        "have no route"
    ),
}

DROPPED: dict[str, str] = {}
NEGATIVES: dict[str, str] = dict(prev.NEGATIVES)
#: Carried, plus the simulated Vulnerability (monkeypatched: no typed
#: character grant gives it), counted like negatives so no row rests on it.
DIAGNOSTICS: dict[str, str] = {
    **prev.DIAGNOSTICS,
    **dict.fromkeys(
        _p(
            PH,
            "test_the_orc_bound_is_exact_and_doubles_for_vulnerability",
            "16-True-False",
            "17-True-True",
        ),
        "a simulated Vulnerability (no typed character grant gives it): the "
        "doubled bound's seam, not a playable case",
    ),
    ML
    + "test_missing_evidence_is_missing_authority_not_a_verdict": (
        "a fail-closed control on a synthetic rule (dataclasses.replace: no typed "
        "limit) and a call with no character: missing authority, not a playable "
        "case"
    ),
}

_GROUP = (
    "its AC1 key is unlinked (a creature trait group: one member's case cannot "
    "guard the row); m1-precision witness, no row claim"
)
_FIGHTING_STYLE = (
    "Fighting Style feat provenance (a feat cited to a class or subclass "
    "feature not gained is named and removable); which feat a gained Fighting "
    "Style takes is untyped on C25 (no FeatChoiceFact, no Fighting Style "
    "category), so the Fighting Style rows stay unproved until a typed "
    "successor"
)
#: Not linked, stated (the damage refresh's carried).
UNLINKED: dict[str, str] = {
    **prev.UNLINKED,
    **dict.fromkeys(
        [
            A1 + "test_every_magic_line_of_a_save_forcing_creature_is_reviewed",
            A1 + "test_a_new_magical_label_is_reported",
            A1 + "test_dropping_a_magical_effect_is_reported",
            A1 + "test_labelling_the_breath_magical_holds_it_again",
            A1 + "test_a_precision_refusal_rolls_no_die[greater_magic_resistance-2]",
            A1 + "test_ignoring_the_treatment_restores_the_burst_over_hold",
            A1 + "test_bypassing_the_dying_burst_guard_is_reported",
            A1 + "test_a_precision_refusal_rolls_no_die[death_burst-4]",
            A1 + "test_a_precision_refusal_rolls_no_die[death_burst-5]",
            PH + "test_greater_magic_resistance_lets_a_nonmagical_save_effect_roll",
            PH + "test_greater_magic_resistance_holds_a_magical_save_effect",
            PH + "test_every_magical_effect_names_a_bound_creature_entry",
            PH + "test_a_delivered_turn_drops_a_character_treated_death_burst_holder",
            PH + "test_a_delivered_turn_lets_a_rakshasa_save_against_a_breath",
        ],
        _GROUP,
    ),
    **dict.fromkeys(
        [
            ML
            + "test_a_fighting_style_feat_without_the_feature_is_named_and_removable",
            ML + "test_additional_fighting_style_counts_from_its_own_level",
            ML + "test_the_sheet_removes_a_fighting_style_feat_never_gained",
            ML + "test_a_gained_fighting_style_feat_is_kept_unjudged",
        ],
        _FIGHTING_STYLE,
    ),
    ML
    + "test_a_class_without_weapon_mastery_is_not_asked": (
        "a control over classes with no Weapon Mastery (Wizard, Monk, Cleric): "
        "no row claim"
    ),
}
