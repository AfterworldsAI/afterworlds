"""CRD Issue 15d (#231) M2 -- derive the C28 source extraction.

REVIEW MATERIAL ONLY: it accepts, records, publishes and changes nothing, and
it proposes no schema. Standard library only, no project imports, no network.
From the checkout root:

    python -I review-15d-m2/c28-source/derive_c28_source.py

It reads the pinned SRD Markdown, the recorded C27 oracle and the M2 authority
packet, and writes ``c28-source.json``. Each row joins one C27 component to the
source clauses a C28 fact for it would claim, in C27's candidate source shape
(``{file, line, quote, clause}``, so a native builder takes the clauses as
needles unchanged), plus neutral data a shape review needs:

* ``parameters``: each value with the exact source words that fix it;
* ``exceptions``: the carve-outs and riders the rule prints;
* ``chooser``, ``reuse`` (existing C27 families or facts to cite rather than
  restate) and ``shape`` (``reuse`` or ``review`` with the open question);
* the component's C27 handling and facts, and an offline span lead: the bound
  span whose recorded length equals the clause's paragraph or sentence.

Lines are found by heading and wording, never by number. A clause must be
markup-free, lie on one physical line and occur once in its section.
"""

# ruff: noqa: E501 -- long lines are verbatim SRD text and pinned paths.
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOURCES = "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
ORACLE_SHA = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # pragma: allowlist secret  # noqa: E501
PACKET = "review-15d-m2/preparation/authority/data"
SOURCE_FILES = (
    "classes.md",
    "rules-glossary.md",
    "playing-the-game.md",
    "character-origins.md",
    "feats.md",
    "equipment.md",
)
#: Filled from the checkout by ``pins()``; the check compares them.
PINNED: dict[str, str] = {}

CL = "classes.md"
GL = "rules-glossary.md"
PG = "playing-the-game.md"
CO = "character-origins.md"
FE = "feats.md"
EQ = "equipment.md"


def P(name: str, value: Any, evidence: str, kind: str) -> dict[str, Any]:
    """One parameter; *evidence* is the exact source text fixing *value*."""
    return {"name": name, "value": value, "evidence": evidence, "kind": kind}


def X(evidence: str, reading: str) -> dict[str, Any]:
    return {"evidence": evidence, "reading": reading}


def R(
    pid: str,
    key: str,
    where: tuple[str, str | None, str | None],
    clauses: list[str],
    params: list[dict[str, Any]],
    chooser: str,
    shape: str,
    *,
    exceptions: list[dict[str, Any]] | None = None,
    reuse: list[str] | None = None,
    column: tuple[str, str, str] | None = None,
    m2_need: str = "execute",
    note: str | None = None,
) -> dict[str, Any]:
    record, _, component = key.partition("/")
    return {
        "proposal": pid,
        "record_key": record,
        "component_key": component,
        "where": {"file": where[0], "scope": where[1], "heading": where[2]},
        "clauses": clauses,
        "parameters": params,
        "exceptions": exceptions or [],
        "chooser": chooser,
        "shape": shape,
        "reuse": reuse or [],
        "column": column,
        "m2_need": m2_need,
        "note": note,
    }


EA = "You can attack twice instead of once whenever you take the Attack action on your turn."
EA_SHAPE = (
    "review: action_allowance (glossary.attack/attack_roll, count 1, per "
    "owning_effect) has no scope 'the Attack action on your own turn' and no "
    "'instead of' reference; the same shape must hold Fighter 11 and 20 "
    "(two_extra_attacks, three_extra_attacks, M4)"
)


def extra_attack(cls: str, scope: str) -> dict[str, Any]:
    return R(
        "P1-01",
        f"classes.{cls}.extra_attack/extra_attack",
        (CL, scope, "#### Level 5: Extra Attack"),
        [EA],
        [
            P("attacks_per_attack_action", 2, "attack twice", "int"),
            P("replaces_count", 1, "instead of once", "int"),
            P(
                "scope",
                "attack_action_own_turn",
                "take the Attack action on your turn",
                "text",
            ),
        ],
        "code",
        EA_SHAPE,
        reuse=["action_allowance@glossary.attack/attack_roll"],
    )


FOCUS_DC = "The save DC equals 8 plus your Wisdom modifier and Proficiency Bonus."
ROWS: list[dict[str, Any]] = [
    *(
        extra_attack(c, s)
        for c, s in (
            ("barbarian", "## Barbarian"),
            ("fighter", "## Fighter"),
            ("monk", "## Monk"),
            ("paladin", "## Paladin"),
            ("ranger", "## Ranger"),
        )
    ),
    # ---- P1-02 Sneak Attack -------------------------------------------------
    R(
        "P1-02",
        "classes.rogue.sneak_attack/sneak_attack",
        (CL, "## Rogue", "#### Level 1: Sneak Attack"),
        [
            "Once per turn, you can deal an extra 1d6 damage to one creature you hit with an attack roll if you have Advantage on the roll and the attack uses a Finesse or a Ranged weapon.",
            "The extra damage's type is the same as the weapon's type.",
            "You don't need Advantage on the attack roll if at least one of your allies is within 5 feet of the target, the ally doesn't have the Incapacitated condition, and you don't have Disadvantage on the attack roll.",
            "The extra damage increases as you gain Rogue levels, as shown in the Sneak Attack column of the Rogue Features table.",
        ],
        [
            P("frequency", "once_per_turn", "Once per turn", "text"),
            P("level_1_dice", "1d6", "an extra 1d6 damage", "dice"),
            P("targets", 1, "one creature you hit", "int"),
            P("trigger", "hit_with_attack_roll", "you hit with an attack roll", "text"),
            P(
                "weapon_requirement",
                ["Finesse", "Ranged"],
                "a Finesse or a Ranged weapon",
                "list",
            ),
            P(
                "primary_eligibility",
                "advantage",
                "if you have Advantage on the roll",
                "text",
            ),
            P("ally_within_feet", 5, "within 5 feet of the target", "int"),
            P(
                "ally_not_condition",
                "Incapacitated",
                "doesn't have the Incapacitated condition",
                "text",
            ),
            P(
                "alternate_requires_no_disadvantage",
                True,
                "you don't have Disadvantage on the attack roll",
                "flag",
            ),
            P("damage_type", "weapon", "the same as the weapon's type", "text"),
        ],
        "player (R-SA-1: visible hit; hidden result by the preference set at Rogue 1, else not applied); GameMaster for a GM-run companion",
        "review: dice-by-level extra damage with eligibility (no C27 family); critical_damage@play.damage_and_healing/critical_hits already doubles it",
        exceptions=[
            X(
                "You don't need Advantage",
                "alternate eligibility: ally within 5 ft (#211 geometry) and no Disadvantage; Advantage and Disadvantage cancelling is the general rule",
            ),
        ],
        reuse=[
            "critical_damage@play.damage_and_healing/critical_hits",
            "progression column (Sneak Attack) on classes.rogue/progression",
        ],
    ),
    R(
        "P1-02",
        "classes.rogue/progression",
        (CL, "## Rogue", None),
        [],
        [],
        "code",
        "review: the column is NdM dice (1d6..10d6), not progression_entry's integer quantity unless typed as a d6 count",
        column=("**Rogue Features**", "Sneak Attack", "dice"),
        note="table cells are re-read but never claimed (C27 rule: cells sit outside the component's bound spans)",
    ),
    # ---- P1-03 Martial Arts -------------------------------------------------
    R(
        "P1-03",
        "classes.monk.martial_arts/martial_arts",
        (CL, "## Monk", "#### Level 1: Martial Arts"),
        [
            "Simple Melee weapons",
            "Martial Melee weapons that have the Light property",
            "You gain the following benefits while you are unarmed or wielding only Monk weapons and you aren't wearing armor or wielding a Shield.",
        ],
        [
            P("monk_weapons_simple", "Simple Melee", "Simple Melee weapons", "text"),
            P(
                "monk_weapons_martial",
                "Martial Melee with Light",
                "Martial Melee weapons that have the Light property",
                "text",
            ),
            P(
                "requires_unarmed_or_only_monk_weapons",
                True,
                "unarmed or wielding only Monk weapons",
                "flag",
            ),
            P("requires_no_armor", True, "you aren't wearing armor", "flag"),
            P("requires_no_shield", True, "wielding a Shield", "flag"),
        ],
        "code",
        "review: a weapon-set definition and a benefit-gating condition (cf. unarmored_armor_class's armor/shield gate)",
        reuse=[
            "unarmored_armor_class@classes.monk.unarmored_defense/unarmored_defense (same armor/shield gate wording)"
        ],
    ),
    R(
        "P1-03",
        "classes.monk.martial_arts/bonus_unarmed_strike",
        (CL, "## Monk", "#### Level 1: Martial Arts"),
        ["You can make an Unarmed Strike as a Bonus Action."],
        [P("cost", "bonus_action", "as a Bonus Action", "text")],
        "player",
        "reuse: action_economy / action_allowance (Unarmed Strike as a Bonus Action)",
        reuse=["action_economy", "action_allowance@play.actions/one_bonus_action"],
    ),
    R(
        "P1-03",
        "classes.monk.martial_arts/martial_arts_die",
        (CL, "## Monk", "#### Level 1: Martial Arts"),
        [
            "You can roll 1d6 in place of the normal damage of your Unarmed Strike or Monk weapons.",
            "This die changes as you gain Monk levels, as shown in the Martial Arts column of the Monk Features table.",
        ],
        [
            P("level_1_die", "1d6", "roll 1d6", "dice"),
            P("replaces_normal_damage", True, "in place of the normal damage", "flag"),
        ],
        "player (may roll the die or keep normal damage)",
        "review: damage-die replacement by level; the die is optional ('can')",
    ),
    R(
        "P1-03",
        "classes.monk/progression",
        (CL, "## Monk", None),
        [],
        [],
        "code",
        "review: the column is a die size (1d6, 1d8, 1d10, 1d12), which progression_entry's integer quantity cannot carry without a die-size reading",
        column=("**Monk Features**", "Martial Arts", "dice"),
        note="table cells are re-read but never claimed",
    ),
    R(
        "P1-03",
        "classes.monk.martial_arts/dexterous_attacks",
        (CL, "## Monk", "#### Level 1: Martial Arts"),
        [
            "You can use your Dexterity modifier instead of your Strength modifier for the attack and damage rolls of your Unarmed Strikes and Monk weapons.",
            "In addition, when you use the Grapple or Shove option of your Unarmed Strike, you can use your Dexterity modifier instead of your Strength modifier to determine the save DC.",
        ],
        [
            P(
                "substitute",
                "Dexterity",
                "your Dexterity modifier instead of your Strength modifier",
                "text",
            ),
            P(
                "applies_to",
                ["attack", "damage"],
                "for the attack and damage rolls",
                "list",
            ),
            P(
                "grapple_shove_dc",
                True,
                "the Grapple or Shove option of your Unarmed Strike",
                "flag",
            ),
        ],
        "player",
        "reuse lead: attack_ability_option (C27) for attack/damage; the Grapple/Shove DC substitution needs the P1-04 DC shape",
        reuse=["attack_ability_option"],
    ),
    # ---- P1-04 Grapple, Shove, escape --------------------------------------
    R(
        "P1-04",
        "glossary.unarmed_strike/grapple_option",
        (GL, None, "#### Unarmed Strike"),
        [
            "The target must succeed on a Strength or Dexterity saving throw (it chooses which), or it has the Grappled condition.",
            "The DC for the saving throw and any escape attempts equals 8 plus your Strength modifier and Proficiency Bonus.",
            "This grapple is possible only if the target is no more than one size larger than you and if you have a hand free to grab it.",
        ],
        [
            P(
                "save_abilities",
                ["Strength", "Dexterity"],
                "a Strength or Dexterity saving throw",
                "list",
            ),
            P("save_chooser", "target", "it chooses which", "text"),
            P(
                "dc_base",
                8,
                "equals 8 plus your Strength modifier and Proficiency Bonus",
                "int",
            ),
            P(
                "dc_adds",
                ["Strength", "Proficiency Bonus"],
                "your Strength modifier and Proficiency Bonus",
                "list",
            ),
            P("dc_also_escape", True, "and any escape attempts", "flag"),
            P("max_size_larger", 1, "no more than one size larger than you", "int"),
            P("requires_free_hand", True, "a hand free to grab it", "flag"),
        ],
        "code; the target chooses the save ability",
        "review: save DC formula (cf. spell_save_dc_formula base 8 + plus[]) with a Strength term; size limit needs the 'Counterpart establishment outside transport' validation widening",
        reuse=[
            "condition_effect@glossary.unarmed_strike/grapple_option (Grappled applies: typed, not restated)",
            "spell_save_dc_formula@spells.saving_throws/spell_save_dc (formula shape)",
        ],
    ),
    R(
        "P1-04",
        "glossary.unarmed_strike/shove_option",
        (GL, None, "#### Unarmed Strike"),
        [
            "The target must succeed on a Strength or Dexterity saving throw (it chooses which), or you either push it 5 feet away or cause it to have the Prone condition.",
            "The DC for the saving throw equals 8 plus your Strength modifier and Proficiency Bonus.",
            "This shove is possible only if the target is no more than one size larger than you.",
        ],
        [
            P(
                "save_abilities",
                ["Strength", "Dexterity"],
                "a Strength or Dexterity saving throw",
                "list",
            ),
            P("save_chooser", "target", "it chooses which", "text"),
            P("push_feet", 5, "push it 5 feet away", "int"),
            P("or_condition", "Prone", "the Prone condition", "text"),
            P(
                "dc_base",
                8,
                "equals 8 plus your Strength modifier and Proficiency Bonus",
                "int",
            ),
            P("max_size_larger", 1, "no more than one size larger than you", "int"),
        ],
        "code; the target chooses the save ability; the shover chooses push or Prone",
        "review: same DC shape as Grapple; the push is #211 forced movement",
        reuse=["effect_option_choice@glossary.unarmed_strike/effect_choice"],
    ),
    R(
        "P1-04",
        "glossary.grappling/one_grapple_per_hand",
        (GL, None, "#### Grappling"),
        [
            "A creature must have a hand free to grapple another creature.",
            "Whatever part a grappler uses, it can grapple only one creature at a time with that part, and the grappler can't use that part to target another creature unless it ends the grapple.",
        ],
        [
            P(
                "grapples_per_hand",
                1,
                "only one creature at a time with that part",
                "int",
            )
        ],
        "code",
        "review: a held-part occupancy state (the grapple link, D4)",
    ),
    R(
        "P1-04",
        "glossary.grappling/ending_a_grapple",
        (GL, None, "#### Grappling"),
        [
            "A Grappled creature can use its action to make a Strength (Athletics) or Dexterity (Acrobatics) check against the grapple's escape DC, ending the condition on itself on a success.",
            "The condition also ends if the grappler has the Incapacitated condition or if the distance between the Grappled target and the grappler exceeds the grapple's range.",
            "In addition, the grappler can release the target at any time (no action required).",
        ],
        [
            P("escape_cost", "action", "can use its action", "text"),
            P(
                "escape_checks",
                ["Strength (Athletics)", "Dexterity (Acrobatics)"],
                "a Strength (Athletics) or Dexterity (Acrobatics) check",
                "list",
            ),
            P(
                "escape_dc",
                "grapple_escape_dc",
                "against the grapple's escape DC",
                "text",
            ),
            P(
                "ends_if_grappler_condition",
                "Incapacitated",
                "the grappler has the Incapacitated condition",
                "text",
            ),
            P("ends_if_beyond_range", True, "exceeds the grapple's range", "flag"),
            P("release_cost", "none", "no action required", "text"),
        ],
        "the grappled creature chooses the check; the grappler may release",
        "review: escape check against a recorded DC (cf. ability_check dc_kind recorded_check_total on glossary.hide/hidden); termination predicates",
        reuse=[
            "ability_check (dc_kind recorded_check_total)@glossary.hide/hidden",
            "effect_termination",
        ],
    ),
    # ---- P1-05 / P1-06 Fighter ---------------------------------------------
    R(
        "P1-05",
        "classes.fighter.second_wind/second_wind",
        (CL, "## Fighter", "#### Level 1: Second Wind"),
        [
            "As a Bonus Action, you can use it to regain Hit Points equal to 1d10 plus your Fighter level.",
            "You regain one expended use when you finish a Short Rest, and you regain all expended uses when you finish a Long Rest.",
        ],
        [
            P("cost", "bonus_action", "As a Bonus Action", "text"),
            P("healing_die", "1d10", "1d10 plus your Fighter level", "dice"),
            P(
                "healing_adds_class_level",
                "classes.fighter",
                "plus your Fighter level",
                "text",
            ),
            P(
                "regain_short_rest",
                1,
                "regain one expended use when you finish a Short Rest",
                "int",
            ),
            P(
                "regain_long_rest",
                "all",
                "regain all expended uses when you finish a Long Rest",
                "text",
            ),
        ],
        "player",
        "reuse: action_economy, feature_uses (count_from classes.fighter/progression 'second_wind', Rage pattern); review: healing has dice + flat_amount but no class-level addend (cf. fall_damage_reduction.reduced_by {class_record_key, times})",
        exceptions=[
            X(
                "You can use this feature twice",
                "the count is the typed Second Wind column (2 at level 1): cite count_from, do not restate",
            )
        ],
        reuse=[
            "feature_uses@classes.barbarian.rage/rage",
            "healing@glossary.long_rest/benefits",
            "fall_damage_reduction@classes.monk.slow_fall/slow_fall",
            "hit_point_ceiling@play.damage_and_healing/receiving_healing",
        ],
    ),
    R(
        "P1-05",
        "classes.fighter.tactical_mind/tactical_mind",
        (CL, "## Fighter", "#### Level 2: Tactical Mind"),
        [
            "When you fail an ability check, you can expend a use of your Second Wind to push yourself toward success.",
            "Rather than regaining Hit Points, you roll 1d10 and add the number rolled to the ability check, potentially turning it into a success.",
            "If the check still fails, this use of Second Wind isn't expended.",
        ],
        [
            P(
                "trigger",
                "failed_ability_check",
                "When you fail an ability check",
                "text",
            ),
            P(
                "cost",
                "one Second Wind use",
                "expend a use of your Second Wind",
                "text",
            ),
            P("bonus_die", "1d10", "you roll 1d10", "dice"),
        ],
        "player (R-TM-2: visible failure; hidden by the preference set at Fighter 2, else kept); GameMaster for a companion (R-TM-3)",
        "review: post-failure roll bonus with conditional refund (no C27 family)",
        exceptions=[
            X(
                "If the check still fails, this use of Second Wind isn't expended.",
                "refund on continued failure",
            ),
            X(
                "Rather than regaining Hit Points",
                "spends a Second Wind use without its healing",
            ),
        ],
        reuse=["feature_uses (Second Wind, P1-05)"],
    ),
    R(
        "P1-05",
        "classes.fighter.tactical_shift/tactical_shift",
        (CL, "## Fighter", "#### Level 5: Tactical Shift"),
        [
            "Whenever you activate your Second Wind with a Bonus Action, you can move up to half your Speed without provoking Opportunity Attacks."
        ],
        [
            P(
                "trigger",
                "second_wind_bonus_action",
                "activate your Second Wind with a Bonus Action",
                "text",
            ),
            P("speed_fraction", "1/2", "half your Speed", "text"),
            P(
                "no_opportunity_attacks",
                True,
                "without provoking Opportunity Attacks",
                "flag",
            ),
        ],
        "player",
        "review: a free half-Speed move; same wording as Remarkable Athlete's and Withdraw's (shape shared, identities kept)",
        reuse=["reaction_provocation@glossary.disengage/no_opportunity_attacks"],
    ),
    R(
        "P1-06",
        "classes.fighter.action_surge/action_surge",
        (CL, "## Fighter", "#### Level 2: Action Surge"),
        [
            "On your turn, you can take one additional action, except the Magic action.",
            "Once you use this feature, you can't do so again until you finish a Short or Long Rest.",
        ],
        [
            P("additional_actions", 1, "one additional action", "int"),
            P("when", "own_turn", "On your turn", "text"),
            P(
                "recharge",
                ["Short", "Long"],
                "until you finish a Short or Long Rest",
                "list",
            ),
        ],
        "player",
        "reuse: feature_uses (count_from classes.fighter/progression classes.fighter.action_surge quantity 1 at 2) and action_allowance; review: an 'except Magic' exclusion",
        exceptions=[
            X("except the Magic action", "the extra action can't be Magic"),
            X(
                "Starting at level 17, you can use it twice before a rest but only once on a turn.",
                "M4 clause; the level-17 count is already typed in progression (quantity 2 at 17)",
            ),
        ],
        reuse=[
            "feature_uses@classes.barbarian.rage/rage",
            "action_allowance@glossary.attack/attack_roll",
        ],
    ),
    # ---- P1-07 rests ---------------------------------------------------------
    R(
        "P1-07",
        "glossary.short_rest/benefits",
        (GL, None, "#### Short Rest"),
        [
            "You can spend one or more of your Hit Point Dice to regain Hit Points.",
            "For each Hit Point Die you spend in this way, roll the die and add your Constitution modifier to it.",
            "You regain Hit Points equal to the total (minimum of 1 Hit Point).",
            "You can decide to spend an additional Hit Point Die after each roll.",
        ],
        [
            P("adds", "Constitution", "add your Constitution modifier", "text"),
            P("minimum", 1, "minimum of 1 Hit Point", "int"),
            P("one_die_per_decision", True, "after each roll", "flag"),
        ],
        "player (R-HPD: spend another / stop after each die)",
        "review: a rest-benefit kind (spend Hit Point Dice) as a parameterless mechanical decision (15b-35)",
        exceptions=[X("minimum of 1 Hit Point", "per die total floor")],
        reuse=["hit_point_ceiling@play.damage_and_healing/receiving_healing"],
    ),
    R(
        "P1-07",
        "glossary.long_rest/benefits",
        (GL, None, "#### Long Rest"),
        [
            "You regain all lost Hit Points and all spent Hit Point Dice.",
            "If your Hit Point maximum was reduced, it returns to normal.",
            "If any of your ability scores were reduced, they return to normal.",
        ],
        [
            P("regain_hit_point_dice", "all", "all spent Hit Point Dice", "text"),
            P("restores_reduced_maximum", True, "it returns to normal", "flag"),
            P("restores_reduced_ability_scores", True, "they return to normal", "flag"),
        ],
        "code",
        "review: rest-benefit kinds; 'regain all lost Hit Points' is the typed healing fact and is not restated",
        exceptions=[
            X(
                "If you have the Exhaustion condition, its level decreases by 1.",
                "already typed on glossary.exhaustion/removing_exhaustion_levels (EX-16; P0-01 is runtime only): not restated",
            )
        ],
        reuse=[
            "healing (restores_all_hit_points)@glossary.long_rest/benefits",
            "condition_level@glossary.exhaustion/removing_exhaustion_levels",
        ],
    ),
    R(
        "P1-07",
        "play.damage_and_healing/duration",
        (PG, "### Temporary Hit Points", "#### Duration"),
        [
            'Temporary Hit Points last until they\'re depleted or you finish a Long Rest (see "Rules Glossary").'
        ],
        [P("ends_on", "long_rest", "or you finish a Long Rest", "text")],
        "code",
        "review: an end-of-rest termination of Temporary Hit Points",
        note="P1-07 names glossary.temporary_hit_points; that component is only the definition ('a buffer'). The duration clause is bound here",
    ),
    # ---- P2-01 bonus actions and Focus ------------------------------------
    R(
        "P2-01",
        "classes.rogue.cunning_action/cunning_action",
        (CL, "## Rogue", "#### Level 2: Cunning Action"),
        [
            "On your turn, you can take one of the following actions as a Bonus Action: Dash, Disengage, or Hide."
        ],
        [
            P(
                "actions",
                ["Dash", "Disengage", "Hide"],
                "Dash, Disengage, or Hide",
                "list",
            ),
            P("cost", "bonus_action", "as a Bonus Action", "text"),
        ],
        "player",
        "review: a granted action taken as a Bonus Action (vocabulary member, also Patient Defense, Step of the Wind, Adrenaline Rush)",
        reuse=["action_economy"],
    ),
    R(
        "P2-01",
        "classes.monk.monks_focus/monks_focus",
        (CL, "## Monk", "#### Level 2: Monk's Focus"),
        [
            "When you expend a Focus Point, it is unavailable until you finish a Short or Long Rest, at the end of which you regain all your expended points.",
            FOCUS_DC,
        ],
        [
            P(
                "regain",
                "all on Short or Long Rest",
                "regain all your expended points",
                "text",
            ),
            P(
                "dc_base",
                8,
                "equals 8 plus your Wisdom modifier and Proficiency Bonus",
                "int",
            ),
            P(
                "dc_adds",
                ["Wisdom", "Proficiency Bonus"],
                "your Wisdom modifier and Proficiency Bonus",
                "list",
            ),
        ],
        "code",
        "reuse: feature_uses (count_from classes.monk/progression Focus Points, typed); review: the Focus save DC formula (same shape as Grapple and Cunning Strike)",
        exceptions=[
            X(
                "as shown in the Focus Points column",
                "count typed in progression; cite, do not restate",
            )
        ],
        reuse=["feature_uses@classes.barbarian.rage/rage"],
    ),
    R(
        "P2-01",
        "classes.monk.monks_focus/flurry_of_blows",
        (CL, "## Monk", "#### Level 2: Monk's Focus"),
        ["You can expend 1 Focus Point to make two Unarmed Strikes as a Bonus Action."],
        [
            P("focus_cost", 1, "expend 1 Focus Point", "int"),
            P("strikes", 2, "two Unarmed Strikes", "int"),
            P("cost", "bonus_action", "as a Bonus Action", "text"),
        ],
        "player",
        "reuse lead: action_allowance count 2 with a Focus cost",
    ),
    R(
        "P2-01",
        "classes.monk.monks_focus/patient_defense",
        (CL, "## Monk", "#### Level 2: Monk's Focus"),
        [
            "You can take the Disengage action as a Bonus Action.",
            "expend 1 Focus Point to take both the Disengage and the Dodge actions as a Bonus Action.",
        ],
        [
            P(
                "free_action",
                "Disengage",
                "take the Disengage action as a Bonus Action",
                "text",
            ),
            P("focus_cost", 1, "expend 1 Focus Point", "int"),
            P(
                "focused_actions",
                ["Disengage", "Dodge"],
                "both the Disengage and the Dodge actions",
                "list",
            ),
        ],
        "player",
        "review: granted action as a Bonus Action, with an optional paid variant",
        note="the paragraph wraps across two physical lines; each clause sits on one",
    ),
    R(
        "P2-01",
        "classes.monk.monks_focus/step_of_the_wind",
        (CL, "## Monk", "#### Level 2: Monk's Focus"),
        [
            "You can take the Dash action as a Bonus Action.",
            "Alternatively, you can expend 1 Focus Point to take both the Disengage and Dash actions as a Bonus Action, and your jump distance is doubled for the turn.",
        ],
        [
            P("free_action", "Dash", "take the Dash action as a Bonus Action", "text"),
            P("focus_cost", 1, "expend 1 Focus Point", "int"),
            P(
                "focused_actions",
                ["Disengage", "Dash"],
                "both the Disengage and Dash actions",
                "list",
            ),
            P("jump_multiplier", 2, "jump distance is doubled", "int"),
        ],
        "player",
        "review: as Patient Defense, plus a jump multiplier",
    ),
    # ---- P2-02 Help, Dodge, Hide -------------------------------------------
    R(
        "P2-02",
        "glossary.help/assistance",
        (GL, None, "#### Help [Action]"),
        [
            "Choose one of your skill or tool proficiencies and one ally who is near",
            "You momentarily distract an enemy within 5 feet of you, giving Advantage to the next attack roll by one of your allies against that enemy.",
        ],
        [
            P(
                "requires_proficiency",
                "skill or tool",
                "one of your skill or tool proficiencies",
                "text",
            ),
            P("enemy_within_feet", 5, "an enemy within 5 feet of you", "int"),
        ],
        "player; the GameMaster decides whether assistance is possible (glossary.help/gm_final_say)",
        "review: small additions to the existing options (proficiency requirement; 5-ft enemy predicate from #211)",
        exceptions=[
            X(
                "near",
                "'near enough ... to assist verbally or physically' is the GameMaster's (gm_final_say, EX-11)",
            )
        ],
        reuse=[
            "advantage, effect_duration on options assist_ability_check / assist_attack_roll (typed, not restated)"
        ],
        note="the Assist an Ability Check paragraph wraps after 'near'; clause 1 is the first physical line",
    ),
    R(
        "P2-02",
        "glossary.dodge/dodge_benefits",
        (GL, None, "#### Dodge [Action]"),
        [
            "any attack roll made against you has Disadvantage if you can see the attacker"
        ],
        [P("requires_seeing_attacker", True, "if you can see the attacker", "flag")],
        "code (sight from #211)",
        "review: a sight predicate on the typed Disadvantage fact (advantage state disadvantage, actor against_subject)",
        reuse=[
            "advantage@glossary.dodge/dodge_benefits (typed; only the sight predicate is new)"
        ],
    ),
    R(
        "P2-02",
        "glossary.hide/hide_check",
        (GL, None, "#### Hide [Action]"),
        ["and you must be out of any enemy's line of sight"],
        [
            P(
                "requires_out_of_enemy_sight",
                True,
                "out of any enemy's line of sight",
                "flag",
            )
        ],
        "code (line of sight from #211)",
        "review: a line-of-sight term beside the typed cover/obscurement applicability",
        reuse=[
            "ability_check DC 15 Stealth + applies_when cover/obscurement@glossary.hide/hide_check (typed)"
        ],
    ),
    # ---- P2-03 optional activations ----------------------------------------
    R(
        "P2-03",
        "classes.barbarian.reckless_attack/reckless_attack",
        (CL, "## Barbarian", "#### Level 2: Reckless Attack"),
        [
            "When you make your first attack roll on your turn, you can decide to attack recklessly.",
            "Doing so gives you Advantage on attack rolls using Strength until the start of your next turn, but attack rolls against you have Advantage during that time.",
        ],
        [
            P(
                "decision_point",
                "first_attack_roll_on_turn",
                "your first attack roll on your turn",
                "text",
            ),
            P(
                "own_advantage",
                "Strength attack rolls",
                "Advantage on attack rolls using Strength",
                "text",
            ),
            P(
                "against_advantage",
                True,
                "attack rolls against you have Advantage",
                "flag",
            ),
            P(
                "until",
                "start_of_next_turn",
                "until the start of your next turn",
                "text",
            ),
        ],
        "player",
        "reuse: advantage (actor subject / against_subject) and effect_duration; review: the first-attack decision point",
        reuse=["advantage", "effect_duration"],
    ),
    R(
        "P2-03",
        "classes.barbarian.path_of_the_berserker.frenzy/frenzy",
        (CL, "## Barbarian", "#### Level 3: Frenzy"),
        [
            "If you use Reckless Attack while your Rage is active, you deal extra damage to the first target you hit on your turn with a Strength-based attack.",
            "To determine the extra damage, roll a number of d6s equal to your Rage Damage bonus, and add them together.",
            "The damage has the same type as the weapon or Unarmed Strike used for the attack.",
        ],
        [
            P(
                "requires",
                ["Reckless Attack", "Rage"],
                "use Reckless Attack while your Rage is active",
                "list",
            ),
            P("die", "d6", "a number of d6s", "text"),
            P(
                "count_from",
                "Rage Damage bonus",
                "equal to your Rage Damage bonus",
                "text",
            ),
        ],
        "code (after the player elects Reckless Attack)",
        "review: extra dice whose count reads attack_damage_bonus.bonus_by_level (classes.barbarian.rage/rage_damage)",
        reuse=["attack_damage_bonus@classes.barbarian.rage/rage_damage"],
    ),
    R(
        "P2-03",
        "classes.rogue.steady_aim/steady_aim",
        (CL, "## Rogue", "#### Level 3: Steady Aim"),
        [
            "As a Bonus Action, you give yourself Advantage on your next attack roll on the current turn.",
            "You can use this feature only if you haven't moved during this turn, and after you use it, your Speed is 0 until the end of the current turn.",
        ],
        [
            P("cost", "bonus_action", "As a Bonus Action", "text"),
            P("requires_not_moved", True, "you haven't moved during this turn", "flag"),
            P("speed_after", 0, "your Speed is 0", "int"),
        ],
        "player",
        "reuse: advantage (use_limit next_qualifying_roll), speed_modification; review: the not-moved precondition",
        reuse=[
            "advantage (use_limit next_qualifying_roll)@glossary.help/assistance",
            "speed_modification@glossary.grappled/speed_0",
        ],
    ),
    R(
        "P2-03",
        "classes.monk.stunning_strike/stunning_strike",
        (CL, "## Monk", "#### Level 5: Stunning Strike"),
        [
            "Once per turn when you hit a creature with a Monk weapon or an Unarmed Strike, you can expend 1 Focus Point to attempt a stunning strike.",
            "The target must make a Constitution saving throw.",
            "On a failed save, the target has the Stunned condition until the start of your next turn.",
            "On a successful save, the target's Speed is halved until the start of your next turn, and the next attack roll made against the target before then has Advantage.",
        ],
        [
            P("frequency", "once_per_turn", "Once per turn", "text"),
            P("focus_cost", 1, "expend 1 Focus Point", "int"),
            P("save", "Constitution", "a Constitution saving throw", "text"),
            P("fail_condition", "Stunned", "the Stunned condition", "text"),
        ],
        "player",
        "review: an on-hit rider with save branches; DC is the Focus DC (monks_focus)",
        exceptions=[
            X(
                "On a successful save",
                "success still halves Speed and grants the next attack Advantage",
            )
        ],
        reuse=[
            "clause_save_success / clause_timed_condition (creature families: shape lead only)"
        ],
    ),
    R(
        "P2-03",
        "classes.rogue.cunning_strike/cunning_strike",
        (CL, "## Rogue", "#### Level 5: Cunning Strike"),
        [
            "When you deal Sneak Attack damage, you can add one of the following Cunning Strike effects.",
            "Each effect has a die cost, which is the number of Sneak Attack damage dice you must forgo to add the effect.",
            "You remove the die before rolling, and the effect occurs immediately after the attack's damage is dealt.",
            "If a Cunning Strike effect requires a saving throw, the DC equals 8 plus your Dexterity modifier and Proficiency Bonus.",
        ],
        [
            P("effects_per_sneak_attack", 1, "add one of the following", "int"),
            P(
                "dc_base",
                8,
                "the DC equals 8 plus your Dexterity modifier and Proficiency Bonus",
                "int",
            ),
            P(
                "dc_adds",
                ["Dexterity", "Proficiency Bonus"],
                "your Dexterity modifier and Proficiency Bonus",
                "list",
            ),
        ],
        "player",
        "review: die-cost riders on Sneak Attack (depends on P1-02)",
    ),
    R(
        "P2-03",
        "classes.rogue.cunning_strike/poison_cost_1d6",
        (CL, "## Rogue", "#### Level 5: Cunning Strike"),
        [
            "You add a toxin to your strike, forcing the target to make a Constitution saving throw.",
            "On a failed save, the target has the Poisoned condition for 1 minute.",
            "At the end of each of its turns, the Poisoned target repeats the save, ending the effect on itself on a success.",
            "To use this effect, you must have a Poisoner's Kit on your person.",
        ],
        [
            P("die_cost", "1d6", "Cost: 1d6", "dice"),
            P("save", "Constitution", "a Constitution saving throw", "text"),
            P("condition", "Poisoned", "the Poisoned condition for 1 minute", "text"),
            P("duration_minutes", 1, "for 1 minute", "int"),
            P(
                "requires_item",
                "Poisoner's Kit",
                "a Poisoner's Kit on your person",
                "text",
            ),
        ],
        "player",
        "review: as Cunning Strike; repeat save at end of each turn",
    ),
    R(
        "P2-03",
        "classes.rogue.cunning_strike/trip_cost_1d6",
        (CL, "## Rogue", "#### Level 5: Cunning Strike"),
        [
            "If the target is Large or smaller, it must succeed on a Dexterity saving throw or have the Prone condition."
        ],
        [
            P("die_cost", "1d6", "Cost: 1d6", "dice"),
            P("max_size", "Large", "Large or smaller", "text"),
            P("save", "Dexterity", "a Dexterity saving throw", "text"),
            P("condition", "Prone", "the Prone condition", "text"),
        ],
        "player",
        "review: as Cunning Strike",
    ),
    R(
        "P2-03",
        "classes.rogue.cunning_strike/withdraw_cost_1d6",
        (CL, "## Rogue", "#### Level 5: Cunning Strike"),
        [
            "Immediately after the attack, you move up to half your Speed without provoking Opportunity Attacks."
        ],
        [
            P("die_cost", "1d6", "Cost: 1d6", "dice"),
            P("speed_fraction", "1/2", "half your Speed", "text"),
            P(
                "no_opportunity_attacks",
                True,
                "without provoking Opportunity Attacks",
                "flag",
            ),
        ],
        "player",
        "review: as Tactical Shift (shared shape)",
    ),
    R(
        "P2-03",
        "classes.monk.warrior_of_the_open_hand.open_hand_technique/open_hand_technique",
        (CL, "## Monk", "#### Level 3: Open Hand Technique"),
        [
            "Whenever you hit a creature with an attack granted by your Flurry of Blows, you can impose one of the following effects on that target."
        ],
        [
            P(
                "trigger",
                "flurry_of_blows_hit",
                "an attack granted by your Flurry of Blows",
                "text",
            ),
            P("effects", 1, "one of the following effects", "int"),
        ],
        "player",
        "review: an on-hit option choice (cf. effect_option_choice)",
        reuse=["effect_option_choice@glossary.unarmed_strike/effect_choice"],
    ),
    R(
        "P2-03",
        "classes.monk.warrior_of_the_open_hand.open_hand_technique/addle",
        (CL, "## Monk", "#### Level 3: Open Hand Technique"),
        ["The target can't make Opportunity Attacks until the start of its next turn."],
        [
            P(
                "until",
                "start_of_target_next_turn",
                "until the start of its next turn",
                "text",
            )
        ],
        "player",
        "review: a timed Opportunity Attack prohibition",
    ),
    R(
        "P2-03",
        "classes.monk.warrior_of_the_open_hand.open_hand_technique/push",
        (CL, "## Monk", "#### Level 3: Open Hand Technique"),
        [
            "The target must succeed on a Strength saving throw or be pushed up to 15 feet away from you."
        ],
        [
            P("save", "Strength", "a Strength saving throw", "text"),
            P("push_feet", 15, "up to 15 feet away", "int"),
        ],
        "player (distance 'up to': the pusher chooses)",
        "review: save then forced movement (#211); DC is the Focus DC",
    ),
    R(
        "P2-03",
        "classes.monk.warrior_of_the_open_hand.open_hand_technique/topple",
        (CL, "## Monk", "#### Level 3: Open Hand Technique"),
        [
            "The target must succeed on a Dexterity saving throw or have the Prone condition."
        ],
        [
            P("save", "Dexterity", "a Dexterity saving throw", "text"),
            P("condition", "Prone", "the Prone condition", "text"),
        ],
        "player",
        "review: save then condition; DC is the Focus DC",
    ),
    # ---- P2-04 Reactions -------------------------------------------------------
    R(
        "P2-04",
        "classes.rogue.uncanny_dodge/uncanny_dodge",
        (CL, "## Rogue", "#### Level 5: Uncanny Dodge"),
        [
            "When an attacker that you can see hits you with an attack roll, you can take a Reaction to halve the attack's damage against you (round down)."
        ],
        [
            P("requires_seeing_attacker", True, "an attacker that you can see", "flag"),
            P("cost", "reaction", "take a Reaction", "text"),
            P("damage_fraction", "1/2", "halve the attack's damage", "text"),
            P("rounding", "down", "round down", "text"),
        ],
        "player",
        "review: a character damage-reduction Reaction (C27 Parry family is creature-only)",
    ),
    R(
        "P2-04",
        "classes.monk.deflect_attacks/deflect_attacks",
        (CL, "## Monk", "#### Level 3: Deflect Attacks"),
        [
            "When an attack roll hits you and its damage includes Bludgeoning, Piercing, or Slashing damage, you can take a Reaction to reduce the attack's total damage against you.",
            "The reduction equals 1d10 plus your Dexterity modifier and Monk level.",
            "If you reduce the damage to 0, you can expend 1 Focus Point to redirect some of the attack's force.",
            "If you do so, choose a creature you can see within 5 feet of yourself if the attack was a melee attack or a creature you can see within 60 feet of yourself that isn't behind Total Cover if the attack was a ranged attack.",
            "That creature must succeed on a Dexterity saving throw or take damage equal to two rolls of your Martial Arts die plus your Dexterity modifier.",
            "The damage is the same type dealt by the attack.",
        ],
        [
            P(
                "damage_types",
                ["Bludgeoning", "Piercing", "Slashing"],
                "Bludgeoning, Piercing, or Slashing damage",
                "list",
            ),
            P(
                "reduction_die",
                "1d10",
                "1d10 plus your Dexterity modifier and Monk level",
                "dice",
            ),
            P(
                "reduction_adds",
                ["Dexterity", "Monk level"],
                "your Dexterity modifier and Monk level",
                "list",
            ),
            P("redirect_focus_cost", 1, "expend 1 Focus Point", "int"),
            P("redirect_melee_feet", 5, "within 5 feet of yourself", "int"),
            P("redirect_ranged_feet", 60, "within 60 feet of yourself", "int"),
            P("redirect_save", "Dexterity", "a Dexterity saving throw", "text"),
            P("redirect_damage_dice", 2, "two rolls of your Martial Arts die", "int"),
        ],
        "player",
        "review: character Reaction with a class-level addend and a conditional follow-up; redirect DC is the Focus DC",
        exceptions=[
            X("If you reduce the damage to 0", "redirect only after a full reduction"),
            X(
                "isn't behind Total Cover",
                "ranged redirect needs no Total Cover (#211)",
            ),
        ],
        reuse=[
            "fall_damage_reduction (class-level addend)@classes.monk.slow_fall/slow_fall"
        ],
    ),
    # ---- P2-05 subclass level-3 features ------------------------------------
    R(
        "P2-05",
        "classes.fighter.champion.improved_critical/improved_critical",
        (CL, "## Fighter", "#### Level 3: Improved Critical"),
        [
            "Your attack rolls with weapons and Unarmed Strikes can score a Critical Hit on a roll of 19 or 20 on the d20."
        ],
        [
            P("threshold", 19, "a roll of 19 or 20", "int"),
            P(
                "applies_to",
                ["weapons", "Unarmed Strikes"],
                "weapons and Unarmed Strikes",
                "list",
            ),
        ],
        "code",
        "reuse: critical_hit_rule (has a threshold field; glossary.paralyzed uses change automatic_on_hit)",
        reuse=["critical_hit_rule@glossary.paralyzed/automatic_critical_hits"],
    ),
    R(
        "P2-05",
        "classes.fighter.champion.remarkable_athlete/remarkable_athlete",
        (CL, "## Fighter", "#### Level 3: Remarkable Athlete"),
        [
            "In addition, immediately after you score a Critical Hit, you can move up to half your Speed without provoking Opportunity Attacks."
        ],
        [
            P("trigger", "critical_hit", "after you score a Critical Hit", "text"),
            P("speed_fraction", "1/2", "half your Speed", "text"),
            P(
                "no_opportunity_attacks",
                True,
                "without provoking Opportunity Attacks",
                "flag",
            ),
        ],
        "player",
        "review: as Tactical Shift (shared shape)",
        m2_need="sibling: the component's untyped clause; not named by P1-P3",
        note="Initiative and Athletics Advantage are typed (advantage x2) and execute; only this move clause is prose",
    ),
    R(
        "P2-05",
        "classes.ranger.hunter.hunters_prey/hunters_prey",
        (CL, "## Ranger", "#### Level 3: Hunter's Prey"),
        [
            "You gain one of the following feature options of your choice.",
            "Whenever you finish a Short or Long Rest, you can replace the chosen option with the other one.",
        ],
        [
            P("options", 1, "one of the following feature options", "int"),
            P("swap_on", ["Short", "Long"], "finish a Short or Long Rest", "list"),
        ],
        "player",
        "review: an option choice replaceable on a rest",
        m2_need="sibling: the parent choice P2-05 omits",
    ),
    R(
        "P2-05",
        "classes.ranger.hunter.hunters_prey/colossus_slayer",
        (CL, "## Ranger", "#### Level 3: Hunter's Prey"),
        [
            "When you hit a creature with a weapon, the weapon deals an extra 1d8 damage to the target if it's missing any of its Hit Points.",
            "You can deal this extra damage only once per turn.",
        ],
        [
            P("extra_die", "1d8", "an extra 1d8 damage", "dice"),
            P(
                "requires_target_below_max",
                True,
                "missing any of its Hit Points",
                "flag",
            ),
            P("frequency", "once_per_turn", "only once per turn", "text"),
        ],
        "code",
        "review: conditional extra damage (shape shared with Sneak Attack's)",
    ),
    R(
        "P2-05",
        "classes.ranger.hunter.hunters_prey/horde_breaker",
        (CL, "## Ranger", "#### Level 3: Hunter's Prey"),
        [
            "Once on each of your turns when you make an attack with a weapon, you can make another attack with the same weapon against a different creature that is within 5 feet of the original target, that is within the weapon's range, and that you haven't attacked this turn."
        ],
        [
            P("frequency", "once_per_own_turn", "Once on each of your turns", "text"),
            P(
                "within_feet_of_original",
                5,
                "within 5 feet of the original target",
                "int",
            ),
        ],
        "player",
        "review: a conditional extra attack (#211 geometry)",
    ),
    R(
        "P2-05",
        "classes.paladin.channel_divinity/channel_divinity",
        (CL, "## Paladin", "#### Level 3: Channel Divinity"),
        [
            "You regain one of its expended uses when you finish a Short Rest, and you regain all expended uses when you finish a Long Rest."
        ],
        [
            P(
                "regain_short_rest",
                1,
                "regain one of its expended uses when you finish a Short Rest",
                "int",
            ),
            P(
                "regain_long_rest",
                "all",
                "regain all expended uses when you finish a Long Rest",
                "text",
            ),
        ],
        "code",
        "reuse: feature_uses (count_from classes.paladin/progression Channel Divinity, typed)",
        exceptions=[
            X(
                "You can use this class's Channel Divinity twice.",
                "count typed in progression; cite, do not restate",
            )
        ],
        reuse=["feature_uses@classes.barbarian.rage/rage"],
        m2_need="sibling: the uses that Divine Sense and Sacred Weapon spend; not named by P1-P3",
    ),
    R(
        "P3-R-CD-1",
        "classes.paladin.channel_divinity/breaking_your_oath",
        (CL, "## Paladin", "#### Level 3: Channel Divinity"),
        [
            "If a Channel Divinity effect requires a saving throw, the DC equals the spell save DC from this class's Spellcasting feature."
        ],
        [
            P(
                "dc_reference",
                "spell save DC",
                "the spell save DC from this class's Spellcasting feature",
                "text",
            )
        ],
        "code",
        "reuse: spell_save_dc_formula@spells.saving_throws/spell_save_dc with classes.paladin.spellcasting/spellcasting_ability (Charisma); no casting prerequisite (R-CD-1)",
        reuse=[
            "spell_save_dc_formula@spells.saving_throws/spell_save_dc",
            "spellcasting_ability@classes.paladin.spellcasting/spellcasting_ability",
        ],
        m2_need="record only: no Paladin 1-5 Channel Divinity effect forces a save",
        note="the sentence sits inside the 'Breaking Your Oath' sidebar in the Markdown (blockquote)",
    ),
    R(
        "P2-05",
        "classes.paladin.channel_divinity/divine_sense",
        (CL, "## Paladin", "#### Level 3: Channel Divinity"),
        [
            "As a Bonus Action, you can open your awareness to detect Celestials, Fiends, and Undead. For the next 10 minutes or until you have the Incapacitated condition, you know the location of any creature of those types within 60 feet of yourself, and you know its creature type."
        ],
        [
            P("cost", "bonus_action", "As a Bonus Action", "text"),
            P(
                "creature_types",
                ["Celestials", "Fiends", "Undead"],
                "Celestials, Fiends, and Undead",
                "list",
            ),
            P("duration_minutes", 10, "For the next 10 minutes", "int"),
            P("radius_feet", 60, "within 60 feet of yourself", "int"),
        ],
        "player",
        "review: a timed detection effect spending a Channel Divinity use (#211 for the 60-ft radius); the consecrated-place clause names the Hallow spell (M3 reference only)",
        exceptions=[X("or until you have the Incapacitated condition", "ends early")],
    ),
    R(
        "P2-05",
        "classes.paladin.oath_of_devotion.sacred_weapon/sacred_weapon",
        (CL, "## Paladin", "#### Level 3: Sacred Weapon"),
        [
            "When you take the Attack action, you can expend one use of your Channel Divinity to imbue one Melee weapon that you are holding with positive energy.",
            "For 10 minutes or until you use this feature again, you add your Charisma modifier to attack rolls you make with that weapon (minimum bonus of +1), and each time you hit with it, you cause it to deal its normal damage type or Radiant damage.",
            "The weapon also emits Bright Light in a 20-foot radius and Dim Light 20 feet beyond that.",
            "You can end this effect early (no action required). This effect also ends if you aren't carrying the weapon.",
        ],
        [
            P(
                "cost",
                "one Channel Divinity use",
                "expend one use of your Channel Divinity",
                "text",
            ),
            P("duration_minutes", 10, "For 10 minutes", "int"),
            P(
                "attack_bonus",
                "Charisma",
                "add your Charisma modifier to attack rolls",
                "text",
            ),
            P("minimum_bonus", 1, "minimum bonus of +1", "int"),
            P(
                "damage_type_option",
                "Radiant",
                "its normal damage type or Radiant damage",
                "text",
            ),
            P("bright_feet", 20, "Bright Light in a 20-foot radius", "int"),
            P("dim_feet", 20, "Dim Light 20 feet beyond", "int"),
        ],
        "player (activation, and the damage type on each hit)",
        "review: a timed weapon imbue; light radii feed #211",
        exceptions=[
            X("minimum bonus of +1", "floor"),
            X("This effect also ends if you aren't carrying the weapon.", "ends early"),
        ],
        reuse=["weapon_attack_roll_bonus (lead)"],
    ),
    R(
        "P2-05",
        "classes.rogue.thief.fast_hands/fast_hands",
        (CL, "## Rogue", "#### Level 3: Fast Hands"),
        ["As a Bonus Action, you can do one of the following."],
        [P("cost", "bonus_action", "As a Bonus Action", "text")],
        "player",
        "review: the Bonus Action both options share",
        m2_need="sibling: the parent cost P2-05 omits",
    ),
    R(
        "P2-05",
        "classes.rogue.thief.fast_hands/sleight_of_hand",
        (CL, "## Rogue", "#### Level 3: Fast Hands"),
        [
            "Make a Dexterity (Sleight of Hand) check to pick a lock or disarm a trap with Thieves' Tools or to pick a pocket."
        ],
        [
            P(
                "check",
                "Dexterity (Sleight of Hand)",
                "a Dexterity (Sleight of Hand) check",
                "text",
            )
        ],
        "player; the DC is the GameMaster's (difficulty_check)",
        "review: a Bonus Action check; reuses difficulty_check",
    ),
    R(
        "P2-05",
        "classes.rogue.thief.fast_hands/use_an_object",
        (CL, "## Rogue", "#### Level 3: Fast Hands"),
        [
            "Take the Utilize action, or take the Magic action to use a magic item that requires that action."
        ],
        [
            P(
                "actions",
                ["Utilize", "Magic"],
                "Take the Utilize action, or take the Magic action",
                "list",
            )
        ],
        "player",
        "review: granted actions as a Bonus Action (as Cunning Action)",
    ),
    R(
        "P2-05",
        "classes.rogue.thief.second_story_work/jumper",
        (CL, "## Rogue", "#### Level 3: Second-Story Work"),
        [
            "You can determine your jump distance using your Dexterity rather than your Strength."
        ],
        [
            P(
                "substitute",
                "Dexterity",
                "using your Dexterity rather than your Strength",
                "text",
            )
        ],
        "player",
        "review: ability substitution for jumping (cf. check_ability_option)",
        reuse=[
            "check_ability_option@classes.barbarian.primal_knowledge/primal_knowledge"
        ],
    ),
    # ---- P2-06 origin feats and species ------------------------------------
    R(
        "P2-06",
        "feats.savage_attacker/savage_attacker",
        (FE, None, "#### Savage Attacker"),
        [
            "Once per turn when you hit a target with a weapon, you can roll the weapon's damage dice twice and use either roll against the target."
        ],
        [
            P("frequency", "once_per_turn", "Once per turn", "text"),
            P("rolls", 2, "damage dice twice", "int"),
        ],
        "player (which roll)",
        "review: roll-twice-choose on damage; die_reroll (Halfling Luck, Heroic Inspiration) is a different rule (must use the new roll)",
        reuse=["die_reroll@character_origins.halfling/luck (contrast)"],
    ),
    R(
        "P2-06",
        "feats.alert/initiative_proficiency",
        (FE, None, "#### Alert"),
        ["When you roll Initiative, you can add your Proficiency Bonus to the roll."],
        [
            P(
                "adds",
                "Proficiency Bonus",
                "add your Proficiency Bonus to the roll",
                "text",
            )
        ],
        "code",
        "review: an Initiative addend (Initiative contributor; cf. proficiency_application)",
        reuse=["proficiency_application (lead)"],
    ),
    R(
        "P2-06",
        "feats.alert/initiative_swap",
        (FE, None, "#### Alert"),
        [
            "Immediately after you roll Initiative, you can swap your Initiative with the Initiative of one willing ally in the same combat.",
            "You can't make this swap if you or the ally has the Incapacitated condition.",
        ],
        [
            P(
                "with",
                "one willing ally",
                "one willing ally in the same combat",
                "text",
            ),
            P("blocked_by", "Incapacitated", "has the Incapacitated condition", "text"),
        ],
        "player; the ally's willingness is its controller's (GameMaster for a companion)",
        "review: an Initiative swap",
    ),
    R(
        "P2-06",
        "character_origins.orc/adrenaline_rush",
        (CO, "#### Orc", None),
        [
            "You can take the Dash action as a Bonus Action.",
            "When you do so, you gain a number of Temporary Hit Points equal to your Proficiency Bonus.",
            "You can use this trait a number of times equal to your Proficiency Bonus, and you regain all expended uses when you finish a Short or Long Rest.",
        ],
        [
            P("action", "Dash", "take the Dash action as a Bonus Action", "text"),
            P(
                "temporary_hit_points",
                "Proficiency Bonus",
                "equal to your Proficiency Bonus",
                "text",
            ),
            P("regain", ["Short", "Long"], "finish a Short or Long Rest", "list"),
        ],
        "player",
        "review: uses_until_rest has an integer 'uses'; this count is the Proficiency Bonus (also Breath Weapon, Giant Ancestry)",
        reuse=[
            "uses_until_rest@character_origins.orc/relentless_endurance",
            "temporary_hit_point_absorption@play.damage_and_healing/lost_first",
        ],
    ),
    R(
        "P2-06",
        "character_origins.halfling/brave",
        (CO, "#### Halfling", None),
        [
            "You have Advantage on saving throws you make to avoid or end the Frightened condition."
        ],
        [P("condition", "Frightened", "the Frightened condition", "text")],
        "code",
        "reuse lead: condition_save_advantage (C27 family)",
        reuse=["condition_save_advantage"],
    ),
    R(
        "P2-06",
        "character_origins.goliath/giant_ancestry",
        (CO, "#### Goliath", None),
        [
            "you can use the chosen benefit a number of times equal to your Proficiency Bonus, and you regain all expended uses when you finish a Long Rest:",
            "As a Bonus Action, you magically teleport up to 30 feet to an unoccupied space you can see.",
            "When you hit a target with an attack roll and deal damage to it, you can also deal 1d10 Fire damage to that target.",
            "When you hit a target with an attack roll and deal damage to it, you can also deal 1d6 Cold damage to that target and reduce its Speed by 10 feet until the start of your next turn.",
            "When you hit a Large or smaller creature with an attack roll and deal damage to it, you can give that target the Prone condition.",
            "When you take damage, you can take a Reaction to roll 1d12. Add your Constitution modifier to the number rolled and reduce the damage by that total.",
            "When you take damage from a creature within 60 feet of you, you can take a Reaction to deal 1d8 Thunder damage to that creature.",
        ],
        [
            P(
                "uses",
                "Proficiency Bonus",
                "a number of times equal to your Proficiency Bonus",
                "text",
            ),
            P("cloud_teleport_feet", 30, "teleport up to 30 feet", "int"),
            P("fire_die", "1d10", "1d10 Fire damage", "dice"),
            P("frost_die", "1d6", "1d6 Cold damage", "dice"),
            P("frost_speed_reduction", 10, "reduce its Speed by 10 feet", "int"),
            P("hill_max_size", "Large", "a Large or smaller creature", "text"),
            P("stone_die", "1d12", "roll 1d12", "dice"),
            P("storm_die", "1d8", "1d8 Thunder damage", "dice"),
            P("storm_feet", 60, "within 60 feet of you", "int"),
        ],
        "player (the ancestry at creation; each use)",
        "review: six benefit shapes under one PB-count use pool; the ancestry choice is a creation option",
        note="the intro sentence's leading half ('Choose one of the following benefits...') carries an em dash and is left to the choice",
    ),
    R(
        "P2-06",
        "character_origins.dragonborn/breath_weapon",
        (CO, "#### Dragonborn", None),
        [
            "When you take the Attack action on your turn, you can replace one of your attacks with an exhalation of magical energy in either a 15-foot Cone or a 30-foot Line that is 5 feet wide (choose the shape each time).",
            "Each creature in that area must make a Dexterity saving throw (DC 8 plus your Constitution modifier and Proficiency Bonus).",
            "On a failed save, a creature takes 1d10 damage of the type determined by your Draconic Ancestry trait. On a successful save, a creature takes half as much damage.",
            "This damage increases by 1d10 when you reach character levels 5 (2d10), 11 (3d10), and 17 (4d10).",
            "You can use this Breath Weapon a number of times equal to your Proficiency Bonus, and you regain all expended uses when you finish a Long Rest.",
        ],
        [
            P("cone_feet", 15, "a 15-foot Cone", "int"),
            P("line_feet", 30, "a 30-foot Line", "int"),
            P("line_width_feet", 5, "5 feet wide", "int"),
            P("save", "Dexterity", "a Dexterity saving throw", "text"),
            P(
                "dc_base",
                8,
                "DC 8 plus your Constitution modifier and Proficiency Bonus",
                "int",
            ),
            P("level_1_die", "1d10", "takes 1d10 damage", "dice"),
            P("level_5_dice", "2d10", "character levels 5 (2d10)", "dice"),
            P(
                "uses",
                "Proficiency Bonus",
                "a number of times equal to your Proficiency Bonus",
                "text",
            ),
        ],
        "player (shape and area)",
        "review: replaces one attack of the Attack action (same 'instead of' scope as Extra Attack); area from #211; scaling by character level",
        exceptions=[
            X(
                "On a successful save, a creature takes half as much damage.",
                "half on success",
            )
        ],
        reuse=["damage_response_grant@character_origins.dragonborn (ancestry type)"],
    ),
    # ---- P2-07 --------------------------------------------------------------
    R(
        "P2-07",
        "classes.monk.uncanny_metabolism/uncanny_metabolism",
        (CL, "## Monk", "#### Level 2: Uncanny Metabolism"),
        [
            "When you roll Initiative, you can regain all expended Focus Points.",
            "When you do so, roll your Martial Arts die, and regain a number of Hit Points equal to your Monk level plus the number rolled.",
            "Once you use this feature, you can't use it again until you finish a Long Rest.",
        ],
        [
            P("trigger", "rolling_initiative", "When you roll Initiative", "text"),
            P(
                "healing_adds_class_level",
                "classes.monk",
                "your Monk level plus the number rolled",
                "text",
            ),
        ],
        "player",
        "reuse: feature_use_restoration on rolling_initiative (Persistent Rage), uses_until_rest; review: healing by the Martial Arts die plus class level",
        reuse=[
            "feature_use_restoration@classes.barbarian.persistent_rage/persistent_rage",
            "uses_until_rest@character_origins.orc/relentless_endurance",
        ],
    ),
    # ---- P2-08 healing items -----------------------------------------------
    R(
        "P2-08",
        "equipment.adventuring_gear.potion_of_healing/potion_of_healing",
        (EQ, None, "#### Potion of Healing (50 GP)"),
        [
            "As a Bonus Action, you can drink it or administer it to another creature within 5 feet of yourself.",
            "The creature that drinks the magical red fluid in this vial regains 2d4 + 2 Hit Points.",
        ],
        [
            P("cost", "bonus_action", "As a Bonus Action", "text"),
            P("reach_feet", 5, "within 5 feet of yourself", "int"),
            P("healing_dice", "2d4", "regains 2d4 + 2 Hit Points", "dice"),
            P("healing_flat", 2, "2d4 + 2", "int"),
        ],
        "player",
        "reuse: healing {dice, flat_amount} and action_economy; item consumption is D4's item-use CAS",
        reuse=[
            "healing@glossary.long_rest/benefits",
            "hit_point_ceiling@play.damage_and_healing/receiving_healing",
        ],
    ),
    R(
        "P2-08",
        "equipment.adventuring_gear.healers_kit/healers_kit",
        (EQ, None, "#### Healer's Kit (5 GP)"),
        [
            "A Healer's Kit has ten uses. As a Utilize action, you can expend one of its uses to stabilize an Unconscious creature that has 0 Hit Points without needing to make a Wisdom (Medicine) check."
        ],
        [
            P("uses", 10, "ten uses", "int"),
            P("cost", "Utilize", "As a Utilize action", "text"),
        ],
        "player",
        "reuse: stabilization (play.damage_and_healing/stabilizing) without its check; item uses need a counter",
        reuse=["stabilization@play.damage_and_healing/stabilizing"],
    ),
    # ---- P3-02 Lay on Hands ------------------------------------------------
    R(
        "P3-02",
        "classes.paladin.lay_on_hands/lay_on_hands",
        (CL, "## Paladin", "#### Level 1: Lay On Hands"),
        [
            "You have a pool of healing power that replenishes when you finish a Long Rest.",
            "With that pool, you can restore a total number of Hit Points equal to five times your Paladin level.",
            "As a Bonus Action, you can touch a creature (which could be yourself) and draw power from the pool of healing to restore a number of Hit Points to that creature, up to the maximum amount remaining in the pool.",
            "You can also expend 5 Hit Points from the pool of healing power to remove the Poisoned condition from the creature; those points don't also restore Hit Points to the creature.",
        ],
        [
            P("refill", "long_rest", "replenishes when you finish a Long Rest", "text"),
            P("pool_times_class_level", 5, "five times your Paladin level", "int"),
            P("cost", "bonus_action", "As a Bonus Action", "text"),
            P("includes_self", True, "which could be yourself", "flag"),
            P(
                "amount_max",
                "points remaining",
                "up to the maximum amount remaining in the pool",
                "text",
            ),
            P("cure_cost", 5, "expend 5 Hit Points from the pool", "int"),
            P("cure_condition", "Poisoned", "remove the Poisoned condition", "text"),
        ],
        "Sojourner for the hero, GameMaster for a GM-run companion; Owner 27 Dec 2026: existing choices, each legal amount 1..R one option, separate 5-point cure (R-LOH)",
        "review: a class-level pool (cf. fall_damage_reduction.reduced_by {class_record_key, times}) spent through parameterless decision options; no amount parameter (Known Unknown 'Parameterized adjustments' stays M3)",
        exceptions=[
            X(
                "those points don't also restore Hit Points to the creature",
                "the 5-point cure restores nothing",
            ),
            X(
                "up to the maximum amount remaining in the pool",
                "any amount up to R; excess over the maximum is lost (hit_point_ceiling)",
            ),
        ],
        reuse=[
            "fall_damage_reduction@classes.monk.slow_fall/slow_fall",
            "hit_point_ceiling@play.damage_and_healing/receiving_healing",
            "condition_effect (removes)@glossary.exhaustion/removing_exhaustion_levels",
        ],
    ),
    # ---- P3-03 nonspell species grants (record the gain; use refused) -------
    R(
        "P3-03",
        "character_origins.dragonborn/draconic_flight",
        (CO, "#### Dragonborn", None),
        [
            "When you reach character level 5, you can channel draconic magic to give yourself temporary flight.",
            "Once you use this trait, you can't use it again until you finish a Long Rest.",
        ],
        [
            P("gain_character_level", 5, "When you reach character level 5", "int"),
            P("recharge", "long_rest", "until you finish a Long Rest", "text"),
        ],
        "player",
        "none for M2 admission (record the grant; the use refuses by name until its operation exists)",
        m2_need="record grant only",
        reuse=["uses_until_rest@character_origins.orc/relentless_endurance"],
    ),
    R(
        "P3-03",
        "character_origins.goliath/large_form",
        (CO, "#### Goliath", None),
        [
            "Starting at character level 5, you can change your size to Large as a Bonus Action if you're in a big enough space.",
            "Once you use this trait, you can't use it again until you finish a Long Rest.",
        ],
        [
            P("gain_character_level", 5, "Starting at character level 5", "int"),
            P("recharge", "long_rest", "until you finish a Long Rest", "text"),
        ],
        "player; 'a big enough space' is #211 or the GameMaster",
        "none for M2 admission (record the grant; the use refuses by name until its operation exists)",
        m2_need="record grant only",
    ),
    # ---- siblings found outside P1-P3 ---------------------------------------
    R(
        "SIB-healing",
        "play.damage_and_healing/no_stacking_temporary",
        (PG, "### Temporary Hit Points", "#### They Don't Stack"),
        [
            "Temporary Hit Points can't be added together.",
            "If you have Temporary Hit Points and receive more of them, you decide whether to keep the ones you have or to gain the new ones.",
        ],
        [P("stack", False, "can't be added together", "flag")],
        "player (keep or replace)",
        "review: a keep-or-replace decision on gaining Temporary Hit Points (Adrenaline Rush)",
        m2_need="sibling: Adrenaline Rush grants Temporary Hit Points",
    ),
    R(
        "SIB-healing",
        "play.damage_and_healing/not_hit_points_or_healing",
        (PG, "### Temporary Hit Points", "#### They're Not Hit Points or Healing"),
        [
            "Temporary Hit Points can't be added to your Hit Points, healing can't restore them, and receiving Temporary Hit Points doesn't count as healing.",
            "If you have 0 Hit Points, receiving Temporary Hit Points doesn't restore you to consciousness.",
        ],
        [P("counts_as_healing", False, "doesn't count as healing", "flag")],
        "code",
        "review: separation of Temporary Hit Points from healing",
        m2_need="sibling: Adrenaline Rush at 0 HP",
    ),
    R(
        "SIB-healing",
        "glossary.dead/dead",
        (GL, None, "#### Dead"),
        [
            "A dead creature has no Hit Points and can't regain them unless it is first revived by magic"
        ],
        [P("can_regain", False, "can't regain them", "flag")],
        "code",
        "review: a healing prohibition on the dead (cf. creature_hit_point_regain_prohibition, clause_hit_point_regain_prohibition)",
        reuse=["clause_hit_point_regain_prohibition (lead)"],
        m2_need="sibling: Lay on Hands, potions and Second Wind target creatures that may be dead",
    ),
    R(
        "SIB-grapple",
        "character_origins.goliath/powerful_build",
        (CO, "#### Goliath", None),
        [
            "You have Advantage on any ability check you make to end the Grappled condition."
        ],
        [P("condition", "Grappled", "end the Grappled condition", "text")],
        "code",
        "reuse lead: advantage on the escape check (P1-04)",
        reuse=["advantage"],
        m2_need="sibling: the grapple escape",
        note="the carrying-capacity sentence is loadout only",
    ),
    R(
        "SIB-grapple",
        "feats.grappler/punch_and_grab",
        (FE, None, "#### Grappler"),
        [
            "When you hit a creature with an Unarmed Strike as part of the Attack action on your turn, you can use both the Damage and the Grapple option."
        ],
        [P("frequency", "once per turn", "once per turn", "text")],
        "player",
        "review: both Unarmed Strike options on one hit",
        m2_need="sibling: a level 4 feat a martial character may take",
    ),
    R(
        "SIB-grapple",
        "feats.grappler/attack_advantage",
        (FE, None, "#### Grappler"),
        ["You have Advantage on attack rolls against a creature Grappled by you."],
        [
            P(
                "against",
                "creature Grappled by you",
                "a creature Grappled by you",
                "text",
            )
        ],
        "code",
        "reuse lead: advantage with a grapple-link predicate (D4)",
        reuse=["advantage"],
        m2_need="sibling: a level 4 feat a martial character may take",
    ),
    R(
        "SIB-grapple",
        "feats.grappler/fast_wrestler",
        (FE, None, "#### Grappler"),
        [
            "You don't have to spend extra movement to move a creature Grappled by you if the creature is your size or smaller."
        ],
        [P("max_size", "your size", "your size or smaller", "text")],
        "code",
        "review: removes the movement_cost of glossary.grappled/movable for same-size or smaller",
        reuse=["movement_cost@glossary.grappled/movable"],
        m2_need="sibling: a level 4 feat a martial character may take",
    ),
    R(
        "SIB-conditions",
        "glossary.prone/attacks_against_affected",
        (GL, None, "#### Prone [Condition]"),
        [
            "An attack roll against you has Advantage if the attacker is within 5 feet of you.",
            "Otherwise, that attack roll has Disadvantage.",
        ],
        [P("advantage_within_feet", 5, "within 5 feet of you", "int")],
        "code (distance from #211)",
        "reuse: advantage (actor against_subject) with a distance predicate",
        reuse=[
            "advantage@glossary.prone/own_attacks_affected (structured: the holder's own Disadvantage)"
        ],
        m2_need="sibling: Shove, Trip, Topple and Hill's Tumble impose Prone; attacks against the target read this",
    ),
    *(
        R(
            "SIB-species",
            f"character_origins.{sp}/size",
            (CO, f"#### {sp.capitalize()}", None),
            [clause],
            [P("size", value, clause, "list" if isinstance(value, list) else "text")],
            "player at creation" if isinstance(value, list) else "code",
            "review: a character size (creature_size is the stat-block family); Grapple/Shove's 'no more than one size larger' and Trip/Hill's Tumble's 'Large or smaller' compare it",
            reuse=["creature_size (stat-block family, lead)"],
            m2_need="sibling: P1-04 size limit needs the character's own size; the runtime's source of character size was not traced",
        )
        for sp, clause, value in (
            ("dragonborn", "Medium (about 5–7 feet tall)", "Medium"),
            ("dwarf", "Medium (about 4–5 feet tall)", "Medium"),
            ("elf", "Medium (about 5–6 feet tall)", "Medium"),
            ("gnome", "Small (about 3–4 feet tall)", "Small"),
            ("goliath", "Medium (about 7–8 feet tall)", "Medium"),
            ("halfling", "Small (about 2–3 feet tall)", "Small"),
            (
                "human",
                "Medium (about 4–7 feet tall) or Small (about 2–4 feet tall), chosen when you select this species",
                ["Medium", "Small"],
            ),
            ("orc", "Medium (about 6–7 feet tall)", "Medium"),
            (
                "tiefling",
                "Medium (about 4–7 feet tall) or Small (about 3–4 feet tall), chosen when you select this species",
                ["Medium", "Small"],
            ),
        )
    ),
    *(
        R(
            "SIB-species",
            f"character_origins.{sp}/darkvision",
            (CO, f"#### {sp.capitalize()}", None),
            [f"You have Darkvision with a range of {feet} feet."],
            [P("range_feet", feet, f"a range of {feet} feet", "int")],
            "code (light from #211)",
            "reuse lead: sensory_capability (stat-block senses)",
            reuse=["sensory_capability (lead)"],
            m2_need="sibling: senses-light is M2 (inventory lane); attacks in Darkness refuse today",
        )
        for sp, feet in (
            ("dragonborn", 60),
            ("dwarf", 120),
            ("elf", 60),
            ("gnome", 60),
            ("orc", 120),
            ("tiefling", 60),
        )
    ),
    R(
        "SIB-species",
        "character_origins.dwarf/stonecunning",
        (CO, "#### Dwarf", None),
        [
            "As a Bonus Action, you gain Tremorsense with a range of 60 feet for 10 minutes.",
            "You must be on a stone surface or touching a stone surface to use this Tremorsense.",
        ],
        [
            P("cost", "bonus_action", "As a Bonus Action", "text"),
            P("range_feet", 60, "a range of 60 feet", "int"),
            P("duration_minutes", 10, "for 10 minutes", "int"),
        ],
        "player; the stone surface is #211 or the GameMaster",
        "review: a timed sense grant",
        exceptions=[
            X(
                "You can use this Bonus Action a number of times equal to your Proficiency Bonus",
                "PB-count uses (as Adrenaline Rush)",
            )
        ],
        reuse=["sensory_capability (lead)"],
        m2_need="sibling: a level 1 species trait (inventory lane: species-darkvision / senses-light)",
    ),
    R(
        "SIB-species",
        "character_origins.elf/fey_ancestry",
        (CO, "#### Elf", None),
        [
            "You have Advantage on saving throws you make to avoid or end the Charmed condition."
        ],
        [P("condition", "Charmed", "the Charmed condition", "text")],
        "code",
        "reuse lead: condition_save_advantage (as Halfling Brave, Dwarven Resilience)",
        reuse=["condition_save_advantage@character_origins.dwarf/dwarven_resilience"],
        m2_need="sibling: a level 1 species trait not named by P2-06",
    ),
    R(
        "SIB-species",
        "character_origins.gnome/gnomish_cunning",
        (CO, "#### Gnome", None),
        ["You have Advantage on Intelligence, Wisdom, and Charisma saving throws."],
        [
            P(
                "saves",
                ["Intelligence", "Wisdom", "Charisma"],
                "Intelligence, Wisdom, and Charisma saving throws",
                "list",
            )
        ],
        "code",
        "reuse lead: advantage on saving throws by ability",
        reuse=["advantage"],
        m2_need="sibling: a level 1 species trait not named by P2-06",
    ),
    R(
        "SIB-species",
        "character_origins.halfling/naturally_stealthy",
        (CO, "#### Halfling", None),
        [
            "You can take the Hide action even when you are obscured only by a creature that is at least one size larger than you."
        ],
        [P("min_size_larger", 1, "at least one size larger than you", "int")],
        "code",
        "review: an extra Hide applicability term beside cover/obscurement",
        reuse=["applies_when cover/obscurement@glossary.hide/hide_check"],
        m2_need="sibling: Hide (named in the M2 exit)",
    ),
    R(
        "SIB-species",
        "character_origins.halfling/halfling_nimbleness",
        (CO, "#### Halfling", None),
        [
            "You can move through the space of any creature that is a size larger than you, but you can't stop in the same space."
        ],
        [P("size_larger", "one size larger", "a size larger than you", "text")],
        "code (#211 movement)",
        "review: a movement permission through a larger creature's space (cf. movement_permission)",
        reuse=["movement_permission (lead)"],
        m2_need="sibling: a level 1 species trait not named by P2-06",
    ),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def section(lines: list[str], heading: str, within: range | None = None) -> range:
    """0-based indices of the one heading line *heading* (inside *within*) to
    the next heading of the same or a higher level."""
    where = within or range(len(lines))
    found = [i for i in where if lines[i] == heading]
    assert len(found) == 1, (heading, [i + 1 for i in found])
    (begin,) = found
    level = len(heading) - len(heading.lstrip("#"))
    end = next(
        (
            i
            for i in range(begin + 1, len(lines))
            if lines[i].startswith("#")
            and len(lines[i]) - len(lines[i].lstrip("#")) <= level
        ),
        len(lines),
    )
    return range(begin, end)


def unquote(line: str) -> str:
    return line[2:] if line.startswith("> ") else ("" if line == ">" else line)


def paragraph(lines: list[str], n: int) -> range:
    """0-based indices of the paragraph holding 0-based line *n*: a run of
    non-blank lines (blockquote markers stripped), list items included."""
    a = n
    while a > 0 and unquote(lines[a - 1]).strip() and not lines[a - 1].startswith("#"):
        a -= 1
    b = n
    while (
        b + 1 < len(lines)
        and unquote(lines[b + 1]).strip()
        and not lines[b + 1].startswith("#")
    ):
        b += 1
    return range(a, b + 1)


def plain(text: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return " ".join(
        text.replace("**", "").replace("_", "").replace("&emsp;", " ").split()
    )


SENTENCE = re.compile(r"(?<=[.!?:;])\s+")


def candidates(lines: list[str], para: range, clause: str) -> list[tuple[str, str]]:
    """The texts a bound span could be for *clause*: its paragraph, then every
    run of its paragraph's consecutive sentences holding it (shortest first),
    each raw and plain."""
    raw = " ".join(unquote(lines[i]).strip() for i in para)
    out = [("paragraph_raw", raw), ("paragraph_plain", plain(raw))]
    out += [
        ("line_raw", unquote(lines[i]).strip())
        for i in para
        if clause in lines[i] and len(para) > 1
    ]
    parts = SENTENCE.split(raw)
    for size in range(1, len(parts)):
        for i in range(len(parts) - size + 1):
            run = " ".join(parts[i : i + size])
            if clause in run:
                out += [
                    (f"sentences_raw:{size}", run),
                    (f"sentences_plain:{size}", plain(run)),
                ]
    return out


def oracle_index(oracle: dict[str, Any]) -> dict[str, Any]:
    rep = oracle["representation"]
    span_len = {s["span_id"]: s["char_end"] - s["char_start"] for s in oracle["spans"]}
    bound: dict[tuple[str, str], list[str]] = {}
    for b in rep["prose_bindings"]:
        bound.setdefault((b["record_key"], b["component_key"]), []).append(b["span_id"])
    claimed: dict[str, list[list[str]]] = {}
    for p in rep["provenance"]:
        if p["target_kind"] == "fact":
            claimed.setdefault(p["span_id"], []).append(p["target_key"])
    comps = {(c["record_key"], c["semantic_key"]): c for c in rep["components"]}
    return {"span_len": span_len, "bound": bound, "claimed": claimed, "comps": comps}


def families(c: dict[str, Any]) -> list[str]:
    return sorted(
        {f["family"] for f in c["facts"]}
        | {f["family"] for o in c["options"] for f in o["facts"]}
    )


def span_lead(
    idx: dict[str, Any], key: tuple[str, str], texts: list[tuple[str, str]]
) -> dict[str, Any]:
    lengths: dict[int, list[str]] = {}
    for sid in idx["bound"].get(key, []):
        lengths.setdefault(idx["span_len"][sid], []).append(sid)
    for how, text in texts:
        ids = lengths.get(len(text), [])
        if len(ids) == 1:
            return {
                "span_id": ids[0],
                "matched": how,
                "length": len(text),
                "claimed_by_facts": idx["claimed"].get(ids[0], []),
            }
        if ids:
            return {
                "span_id": None,
                "matched": how,
                "length": len(text),
                "ambiguous": sorted(ids),
            }
    tried = {h: len(t) for h, t in texts}
    bound = idx["bound"].get(key, [])
    if len(bound) == 1 and idx["span_len"][bound[0]] >= tried["paragraph_raw"]:
        # Weaker: the component's only bound span is long enough to hold the
        # whole paragraph. The builder's --dry span search must confirm it.
        sid = bound[0]
        return {
            "span_id": sid,
            "matched": "sole_bound_span",
            "length": idx["span_len"][sid],
            "claimed_by_facts": idx["claimed"].get(sid, []),
            "tried": tried,
        }
    return {
        "span_id": None,
        "matched": None,
        "tried": tried,
        "bound_lengths": sorted(lengths),
    }


def table_column(
    lines: list[str], scope: range, title: str, column: str, file: str
) -> list[dict[str, Any]]:
    (t,) = [i for i in scope if lines[i] == title]
    end = next(i for i in range(t, len(lines)) if lines[i].strip() == "</table>")
    heads = [i for i in range(t, end) if lines[i].strip().startswith("<th>")]
    names = [re.fullmatch(r"\s*<th>(.*)</th>", lines[i]).group(1) for i in heads]  # type: ignore[union-attr]
    col = names.index(column)
    cells = [i for i in range(heads[-1], end) if lines[i].strip().startswith("<td>")]
    assert len(cells) % len(names) == 0, (title, len(cells))
    out = []
    for r in range(len(cells) // len(names)):
        row = cells[r * len(names) : (r + 1) * len(names)]
        level = int(re.fullmatch(r"\s*<td>(\d+)</td>", lines[row[0]]).group(1))  # type: ignore[union-attr]
        n = row[col]
        value = re.fullmatch(r"\s*<td>(.*)</td>", lines[n]).group(1)  # type: ignore[union-attr]
        out.append(
            {
                "file": file,
                "line": n + 1,
                "quote": lines[n],
                "clause": value,
                "level": level,
            }
        )
    assert [c["level"] for c in out] == list(range(1, 21)), title
    return out


def build(
    row: dict[str, Any], text: dict[str, list[str]], idx: dict[str, Any]
) -> dict[str, Any]:
    w = row["where"]
    lines = text[w["file"]]
    scope = section(lines, w["scope"]) if w["scope"] else range(len(lines))
    where = section(lines, w["heading"], scope) if w["heading"] else scope
    key = (row["record_key"], row["component_key"])
    comp = idx["comps"][key]
    out = {k: v for k, v in row.items() if k not in ("clauses", "column")}
    out["c27"] = {
        "handling": comp["handling"],
        "irreducibility_reason_code": comp.get("irreducibility_reason_code"),
        "families": families(comp),
        "bound_span_lengths": sorted(
            idx["span_len"][s] for s in idx["bound"].get(key, [])
        ),
    }
    sources = []
    for clause in row["clauses"]:
        assert clause == plain(clause) and "�" not in clause, (
            "clause not plain",
            clause,
        )
        hits = [i for i in where if clause in lines[i]]
        assert len(hits) == 1, (key, clause, [h + 1 for h in hits])
        assert sum(lines[i].count(clause) for i in where) == 1, (key, clause)
        n = hits[0]
        para = paragraph(lines, n)
        texts = candidates(lines, para, clause)
        sources.append(
            {
                "file": w["file"],
                "line": n + 1,
                "quote": lines[n],
                "clause": clause,
                "paragraph_lines": [para[0] + 1, para[-1] + 1],
                "span_lead": span_lead(idx, key, texts),
            }
        )
    if sources:
        out["source"], out["more_sources"] = sources[0], sources[1:]
    if row["column"]:
        out["table_sources"] = table_column(lines, scope, *row["column"][:2], w["file"])
    every = " ".join(s["quote"] for s in sources) + " ".join(
        c["quote"] for c in out.get("table_sources", [])
    )
    for p in row["parameters"]:
        assert p["evidence"] in every, (key, p["name"], p["evidence"])
    for x in row["exceptions"]:
        assert x["evidence"] in "\n".join(lines[i] for i in where), (key, x["evidence"])
    return out


def pins() -> dict[str, str]:
    return {
        ORACLE: sha(REPO / ORACLE),
        **{f"{SOURCES}/{f}": sha(REPO / SOURCES / f) for f in SOURCE_FILES},
        **{
            f"{PACKET}/{f}": sha(REPO / PACKET / f)
            for f in (
                "proposed-facts.json",
                "readiness.json",
                "m2-coverage.json",
                "runtime-status.json",
            )
        },
    }


def derive() -> dict[str, Any]:
    assert sha(REPO / ORACLE) == ORACLE_SHA, "the recorded C27 oracle has changed"
    oracle = json.loads((REPO / ORACLE).read_text(encoding="utf-8"))
    assert oracle["representation_schema"]["version"] == "5d-representation-schema-39"
    idx = oracle_index(oracle)
    text = {
        f: (REPO / SOURCES / f).read_text(encoding="utf-8").splitlines()
        for f in SOURCE_FILES
    }
    rows, errors = [], []
    for r in ROWS:
        try:
            rows.append(build(r, text, idx))
        except (AssertionError, ValueError, KeyError) as e:
            errors.append(f"{r['record_key']}/{r['component_key']}: {e!r}")
    if errors:
        raise SystemExit("\n".join(errors))
    keys = [(r["record_key"], r["component_key"]) for r in rows]
    assert len(keys) == len(set(keys)), "a component has two rows"
    return {
        "about": (
            "C28 SOURCE EXTRACTION, review material only: not a candidate, not "
            "accepted, recorded or published, and no schema. Rows are source-shaped "
            "(C27 candidate source shape plus neutral parameters); 'shape' names a "
            "reuse lead or the open shape question. Span leads are length matches "
            "against C27's recorded bound spans, not the builder's span search."
        ),
        "baseline": {
            "successor": "C27",
            "oracle": Path(ORACLE).name,
            "release_version": oracle["release_binding"]["release_version"],
            "schema": oracle["representation_schema"]["version"],
            "code_base": "98469ace",
        },
        "pins": pins(),
        "rows": rows,
    }


def main() -> None:
    out = derive()
    (HERE / "c28-source.json").write_text(
        json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    rows = out["rows"]
    leads = sum(
        1
        for r in rows
        for s in [r.get("source"), *r.get("more_sources", [])]
        if s and s["span_lead"]["span_id"]
    )
    clauses = sum(
        1 for r in rows for s in [r.get("source"), *r.get("more_sources", [])] if s
    )
    print(len(rows), "rows,", clauses, "clauses,", leads, "with a unique span lead")


if __name__ == "__main__":
    main()
