"""RPG Adjudication pass tool specification — CRD Issue 15.

The adjudication pass uses forced tool use to obtain a structured
``AdjudicationProposalOutput``.  The tool schema enforces the roll-authorship
invariant at the schema level: ``RollProposal`` carries no result, DC, or
numeric modifier field, making it structurally impossible for the model to
embed a trust-relevant number in a proposal.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    Difficulty,
    Skill,
    ToolActivity,
    ToolVariant,
)
from afterworlds.pipeline.rpg.capability import (
    FIXED_DC_CHECKS,
    TOOL_COMPONENTS,
    Operation,
)

_SUBJECT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["character", "creature"]},
        "subject_id": {"type": "string", "format": "uuid"},
    },
    "required": ["kind", "subject_id"],
    "additionalProperties": False,
}
#: Identified subjects the GameMaster names (null: not stated).
_SUBJECT_LIST: dict[str, Any] = {
    "oneOf": [{"type": "array", "items": _SUBJECT_SCHEMA}, {"type": "null"}]
}
#: An attack's or save effect's ``auras_in_range`` (#231 M1): each scene
#: marker has its own test, so one list never conflates them.
_SELECTION_AURAS: dict[str, Any] = _SUBJECT_LIST | {
    "description": (
        "Each scene-marked holder meeting its own test for this operation ([]"
        " if none): a save_aura character allied with a saver and in its"
        " reach (naming applies the aura); a damage_cover creature covering"
        " a creature this can damage (Bound: the damaged creature wears its"
        " amulet within 60 feet of it, never narrowed to 5 feet; that naming"
        " also stands for its Protection Reaction); a check_save_reaction"
        " creature within 30 feet of any creature making a saving throw this"
        " forces or brings, friend or foe, seen or not (on a"
        " creature_save_effect with two or more targets, name it in"
        " reaction_coverage instead). An attack roll alone asks nothing of"
        " check_save_reaction. An aura_of_authority creature whose ally,"
        " other than itself, attacks or saves here within its aura_feet"
        " (its own roll is refused while it is able, whatever is named); a"
        " save_aura character whose Aura of Courage or Devotion covers a"
        " Charmed or Frightened attacker or a target this would Charm or"
        " Frighten. An Emanation (Aura of Authority, Aura of Protection)"
        " leaves out a creature behind Total Cover from it; a plain distance"
        " (Burst, Bound) does not. With a GameMaster map, state what it"
        " shows; a naming it contradicts can be refused, with no second ask."
        " Naming states where creatures are; it never uses or"
        " declines a trait or Reaction. [] is never wrong when no one meets a"
        " test; a list the engine needs left null fails the Turn."
    )
}
#: Character/enemy pairs within 10 feet (``models.rpg.EnemyNear``; null:
#: not stated), CRD Issue 15d (#231 M1).
_ENEMIES_NEAR: dict[str, Any] = {
    "oneOf": [
        {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "character": _SUBJECT_SCHEMA,
                    "enemy": _SUBJECT_SCHEMA,
                },
                "required": ["character", "enemy"],
                "additionalProperties": False,
            },
        },
        {"type": "null"},
    ]
}
#: Per-target save-aura coverage (``models.rpg.AuraCoverage``; null: not
#: stated), CRD Issue 15d (#231 M1).
_AURA_COVERAGE: dict[str, Any] = {
    "oneOf": [
        {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "holder": _SUBJECT_SCHEMA,
                    "covers": {
                        "type": "array",
                        "items": _SUBJECT_SCHEMA,
                        "minItems": 1,
                    },
                },
                "required": ["holder", "covers"],
                "additionalProperties": False,
            },
        },
        {"type": "null"},
    ]
}
#: Per-roller range of a ``check_save_reaction`` holder
#: (``models.rpg.ReactionCoverage``; null: not stated), CRD Issue 15d (#231 M1).
_REACTION_COVERAGE: dict[str, Any] = {
    "oneOf": [
        {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "holder": _SUBJECT_SCHEMA,
                    "rollers": {
                        "type": "array",
                        "items": _SUBJECT_SCHEMA,
                        "minItems": 1,
                    },
                },
                "required": ["holder", "rollers"],
                "additionalProperties": False,
            },
        },
        {"type": "null"},
    ]
}
#: One sunlight determination (CRD Issue 15d): combatants sharing a position,
#: their exposure, and the conditions relied on.
_SUNLIGHT_CALL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "subjects": {"type": "array", "items": _SUBJECT_SCHEMA},
        "exposure": {
            "type": "string",
            "enum": ["sunlight", "none", "ambiguous", "established"],
        },
        "basis": {"type": "string", "maxLength": 400},
        "same_as": {"oneOf": [_SUBJECT_SCHEMA, {"type": "null"}]},
    },
    "required": ["subjects", "exposure", "basis"],
    "additionalProperties": False,
}
#: Whether anyone rides a steed its spell made (#231 M1, ``SteedRiding``).
_RIDING_SCHEMA: dict[str, Any] = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"steed": _SUBJECT_SCHEMA, "ridden": {"type": "boolean"}},
        "required": ["steed", "ridden"],
        "additionalProperties": False,
    },
}
_RIDING_TEXT = (
    " riding: for each steed a spell made (template"
    " spells.find_steed.otherworldly_steed) whose creator is not"
    " Incapacitated, and for each other creature the scene marks"
    " needs_riding (a magic item's own creature), {steed, ridden}: whether"
    " anyone rides it, as the story has established; never guessed."
)
_LIGHT = ["bright", "dim", "darkness", "magical_darkness", "heavily_obscured"]
#: The GameMaster's judgment whether the character knows of a defeat or a
#: helper's part (``models.rpg.CharacterKnowledge``).
_KNOWLEDGE = {
    "type": "object",
    "properties": {
        "known": {"type": "boolean"},
        "anchor": {"type": "string", "minLength": 1, "maxLength": 400},
    },
    "required": ["known", "anchor"],
    "additionalProperties": False,
}
_CREATURE_ATTACK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "attacker": _SUBJECT_SCHEMA,
        "entry": {"type": "string"},
        "target": _SUBJECT_SCHEMA,
        "range": {
            "type": "string",
            "enum": [
                "within_reach",
                "within_normal_range",
                "beyond_normal_within_long_range",
                "beyond_long_range",
            ],
        },
        "cover": {
            "type": "string",
            "enum": ["none", "half", "three_quarters", "total"],
        },
        "attacker_light": {"type": "string", "enum": _LIGHT},
        "target_light": {"type": "string", "enum": _LIGHT},
        "hostiles_within_5_feet": _SUBJECT_LIST,
        "auras_in_range": _SELECTION_AURAS,
        "target_within_5_feet": {"oneOf": [{"type": "boolean"}, {"type": "null"}]},
        "allies_within_5_feet_of_target": _SUBJECT_LIST,
        "multiattack": {"type": "boolean"},
        "moved_straight_toward_target": {
            "oneOf": [{"type": "boolean"}, {"type": "null"}]
        },
        "follows_up": {"type": "boolean"},
        "enemies_within_10_feet": _ENEMIES_NEAR,
    },
    "required": [
        "attacker",
        "entry",
        "target",
        "range",
        "cover",
        "attacker_light",
        "target_light",
    ],
    "additionalProperties": False,
}
_WEAPON_ATTACK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "weapon_item_id": {
            "oneOf": [{"type": "string", "format": "uuid"}, {"type": "null"}]
        },
        "unarmed_strike": {
            "oneOf": [
                {
                    "type": "string",
                    "enum": ["damage_option", "grapple_option", "shove_option"],
                },
                {"type": "null"},
            ]
        },
        "target": _SUBJECT_SCHEMA,
        "range": {
            "type": "string",
            "enum": [
                "within_reach",
                "within_normal_range",
                "beyond_normal_within_long_range",
                "beyond_long_range",
            ],
        },
        "cover": {
            "type": "string",
            "enum": ["none", "half", "three_quarters", "total"],
        },
        "attacker_light": {"type": "string", "enum": _LIGHT},
        "target_light": {"type": "string", "enum": _LIGHT},
        "hostiles_within_5_feet": _SUBJECT_LIST,
        "auras_in_range": _SELECTION_AURAS,
        "target_within_5_feet": {"oneOf": [{"type": "boolean"}, {"type": "null"}]},
        "two_handed": {"type": "boolean"},
        "ammunition_item_id": {
            "oneOf": [{"type": "string", "format": "uuid"}, {"type": "null"}]
        },
        "knock_out": {"type": "boolean"},
        "hands": {
            "type": "object",
            "properties": {
                "held": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "item_id": {"type": "string", "format": "uuid"},
                            "hands": {"type": "integer", "enum": [1, 2]},
                        },
                        "required": ["item_id", "hands"],
                        "additionalProperties": False,
                    },
                },
                "free_hands": {"type": "integer", "enum": [0, 1, 2]},
            },
            "required": ["held", "free_hands"],
            "additionalProperties": False,
        },
        "mastery": {"type": "boolean"},
        "cleave": {"type": "boolean"},
        "extra": {
            "oneOf": [{"type": "string", "enum": ["light", "nick"]}, {"type": "null"}]
        },
        "cleave_within_5_feet": {"oneOf": [{"type": "boolean"}, {"type": "null"}]},
        "target_is_enemy": {"oneOf": [{"type": "boolean"}, {"type": "null"}]},
        "enemies_within_10_feet": _ENEMIES_NEAR,
        "push_ft": {"oneOf": [{"type": "integer", "enum": [5, 10]}, {"type": "null"}]},
        "thrown": {"type": "boolean"},
        "ability": {
            "oneOf": [
                {"type": "string", "enum": [a.value for a in AbilityScore]},
                {"type": "null"},
            ]
        },
    },
    "required": [
        "weapon_item_id",
        "target",
        "range",
        "cover",
        "attacker_light",
        "target_light",
    ],
    "additionalProperties": False,
}


#: One contest participant (CRD Issue 15b, ADR-015b Group 17).
_CONTEST_PARTICIPANT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "subject": _SUBJECT_SCHEMA,
        "ability": {"type": "string", "enum": [a.value for a in AbilityScore]},
        "skill": {
            "oneOf": [
                {"type": "string", "enum": [k.value for k in Skill]},
                {"type": "null"},
            ]
        },
        "roll_hidden": {"type": "boolean"},
    },
    "required": ["subject", "ability"],
    "additionalProperties": False,
}


def _selection(values: list[str], description: str) -> dict[str, Any]:
    return {
        "oneOf": [{"type": "string", "enum": values}, {"type": "null"}],
        "description": description,
    }


PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME: str = "produce_adjudication_proposals"

PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC: dict[str, Any] = {
    "name": PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
    "description": (
        "Identify which dice rolls are mechanically required this turn and"
        " propose them for resolution by the d20 adjudication engine."
        " Call this tool exactly once.  Never embed a roll result, DC, or"
        " numeric modifier value in any field — the engine resolves all"
        " numbers from the character sheet and rules package."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "rolls": {
                "type": "array",
                "description": (
                    "Ordered list of roll proposals for this turn.  Empty array"
                    " when no mechanical roll is required."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "check_label": {
                            "type": "string",
                            "description": (
                                "Short human-readable label for this check"
                                " (e.g. 'Stealth Check', 'Dexterity Save')."
                                " Non-empty."
                            ),
                        },
                        "subsystem_tag": {
                            "type": "string",
                            "description": (
                                "Mechanical subsystem tag used by the adapter to"
                                " route resolution (e.g. 'skill_check',"
                                " 'saving_throw', 'attack_roll',"
                                " 'skill_check advantage')."
                            ),
                        },
                        "skill_or_attribute_label": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "null"},
                            ],
                            "description": (
                                "The specific skill or ability score governing"
                                " this check (e.g. 'stealth', 'dexterity')."
                                " Null when not applicable."
                            ),
                        },
                        "visible_modifier_note": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "null"},
                            ],
                            "description": (
                                "Non-authoritative narrative note about visible"
                                " modifiers (e.g. 'proficient').  The engine"
                                " computes the actual modifier; this is for"
                                " narrative context only.  Null when absent."
                            ),
                        },
                        "difficulty_reference_note": {
                            "oneOf": [
                                {"type": "string"},
                                {"type": "null"},
                            ],
                            "description": (
                                "Non-authoritative narrative hint about"
                                " difficulty (e.g. 'moderate task').  NEVER"
                                " used as a DC by the engine.  Null when"
                                " absent."
                            ),
                        },
                        "operation": {
                            "type": "string",
                            "enum": [o.value for o in Operation],
                            "description": (
                                "The roster operation this roll is. Required"
                                " for every mechanical roll: the engine runs"
                                " only a named, admitted operation and refuses"
                                " anything else visibly."
                            ),
                        },
                        "check_identity": {
                            "oneOf": [
                                {
                                    "type": "string",
                                    "enum": [
                                        "/".join(i)
                                        for i in (*FIXED_DC_CHECKS, *TOOL_COMPONENTS)
                                    ],
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For fixed_dc_check: the source rule whose"
                                " printed check applies. For tool_check: the"
                                " tool. The engine reads the ability and DC"
                                " from the source. Null otherwise."
                            ),
                        },
                        "ability": _selection(
                            [a.value for a in AbilityScore],
                            "For difficulty_check: the ability the check uses.",
                        ),
                        "skill": _selection(
                            [k.value for k in Skill],
                            "For difficulty_check: the skill that applies, if any;"
                            " it must be one the ability governs, except that"
                            " while a character's Rage is active Primal"
                            " Knowledge lets Strength be named for its skills"
                            " (the player then chooses the ability).",
                        ),
                        "difficulty": _selection(
                            [d.value for d in Difficulty],
                            "For difficulty_check: the Typical DC you select. The"
                            " engine reads the DC from the rules.",
                        ),
                        "weapon_attack": {
                            "oneOf": [_WEAPON_ATTACK_SCHEMA, {"type": "null"}],
                            "description": (
                                "For weapon_attack: the weapon (an item id the"
                                " attacker holds), the target, and the"
                                " contextual facts you select. The engine reads"
                                " every number from the rules and the sheets."
                            ),
                        },
                        "subject": {
                            "oneOf": [_SUBJECT_SCHEMA, {"type": "null"}],
                            "description": (
                                "For begin_turn and end_turn: the character or"
                                " creature whose turn begins or ends. For"
                                " creature_species: the creature. For"
                                " leave_encounter: the combatant leaving the"
                                " Initiative order (fled, gone or out of the"
                                " fight). For decline_reaction: the creature"
                                " that does not take its Opportunity Attack or"
                                " readied action. For close_door answering a"
                                " trigger: the creature shutting its readied"
                                " door. For rest: a creature of the story that"
                                " rests (null: the acting character). Null"
                                " otherwise."
                            ),
                        },
                        "species": {
                            "oneOf": [{"type": "string"}, {"type": "null"}],
                            "description": (
                                "For creature_species: one of the"
                                " species_options the scene lists for that"
                                " creature (a Humanoid whose stat block leaves"
                                " its species open). Record it only when the"
                                " story establishes it; it grants nothing but"
                                " the identity. Null otherwise."
                            ),
                        },
                        "creature_attack": {
                            "oneOf": [_CREATURE_ATTACK_SCHEMA, {"type": "null"}],
                            "description": (
                                "For creature_attack: the attacking creature, one"
                                " of its attack entries from the scene, the target"
                                " and the contextual facts you select."
                            ),
                        },
                        "creature_save_effect": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "source": _SUBJECT_SCHEMA,
                                        "entry": {"type": "string"},
                                        "targets": {
                                            "type": "array",
                                            "items": _SUBJECT_SCHEMA,
                                            "minItems": 1,
                                        },
                                        "auras_in_range": _SELECTION_AURAS,
                                        "aura_coverage": _AURA_COVERAGE,
                                        "reaction_coverage": _REACTION_COVERAGE,
                                        "enemies_in_area": _SUBJECT_LIST,
                                        "follows_move": {"type": "boolean"},
                                        "targets_within_5_feet": _SUBJECT_LIST,
                                        "enemies_within_10_feet": _ENEMIES_NEAR,
                                    },
                                    "required": ["source", "entry", "targets"],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For creature_save_effect: the creature, one of its"
                                " save-effect entries from the scene, and every"
                                " creature in its area (for an entry the scene"
                                " lists under enemy_only_effects: its enemies in"
                                " the area, also named in enemies_in_area)."
                                " follows_move: true only right after that"
                                " creature's creature_move by the same entry"
                                " (a Trampling Charge), with targets the"
                                " creatures whose spaces the move entered, in"
                                " the order it entered them."
                                " targets_within_5_feet: the targets within 5"
                                " feet of the creature when its effect reaches"
                                " them ([] for none), stated whenever the"
                                " Sojourner's character is a target."
                                " enemies_within_10_feet: each {character,"
                                " enemy} pair where a target is that story"
                                " character's enemy within 10 feet of it ([]"
                                " for none), stated while the scene marks"
                                " drop_reward on such a character and the"
                                " damage can drop a target; the engine never"
                                " asks, and a needed list left null fails the"
                                " Turn."
                                " aura_coverage: for a save aura holder whose"
                                " aura covers some of two or more targets, each"
                                " {holder, covers} with exactly the targets it"
                                " covers; such a holder is not also named in"
                                " auras_in_range. Only save_aura holders go in"
                                " aura_coverage."
                                " reaction_coverage: with two or more targets,"
                                " for each check_save_reaction holder (a target"
                                " or not) within 30 feet of another target,"
                                " {holder, rollers} with exactly the other targets"
                                " within 30 feet of it, friend or foe; its own"
                                " save is never listed. Such a holder is not"
                                " also named in auras_in_range; one within 30"
                                " feet of no other target is left out of both."
                                " Range only: it never uses or declines."
                            ),
                        },
                        "creature_move": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "mover": _SUBJECT_SCHEMA,
                                        "route": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "minItems": 1,
                                        },
                                        "dash": {"type": "boolean"},
                                        "disengage": {"type": "boolean"},
                                        "entry": {"type": "string"},
                                        "aware_of": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                        },
                                        "after_hit": {
                                            "oneOf": [
                                                {
                                                    "type": "string",
                                                    "enum": ["keep_going", "stop"],
                                                },
                                                {"type": "null"},
                                            ]
                                        },
                                    },
                                    "required": ["mover", "route"],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For creature_move: a creature you control, in"
                                " its own turn, and the squares from the"
                                " GameMaster map its route passes through, in"
                                " order (code fills the steps between). dash"
                                " and disengage take its action and last the"
                                " rest of its turn. aware_of: the"
                                " token ids of the party's members the creature"
                                " has seen, heard or scented; it moves knowing"
                                " the terrain, but not where anyone else is."
                                " after_hit: if the Sojourner's Opportunity"
                                " Attack hits it as it leaves their reach,"
                                " whether it keeps going along the rest of its"
                                " route or stops there. entry: the creature's"
                                " own entry that moves it (a Trampling"
                                " Charge), spending that entry instead of its"
                                " turn's movement; leave dash, disengage and"
                                " after_hit out with it."
                            ),
                        },
                        "ready": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "squares": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "minItems": 1,
                                        },
                                        "by": {
                                            "oneOf": [
                                                _SUBJECT_SCHEMA,
                                                {"type": "null"},
                                            ]
                                        },
                                        "holder": {
                                            "oneOf": [
                                                _SUBJECT_SCHEMA,
                                                {"type": "null"},
                                            ]
                                        },
                                        "response": {
                                            "type": "string",
                                            "enum": ["attack", "close_door"],
                                        },
                                        "weapon_item_id": {
                                            "oneOf": [
                                                {"type": "string"},
                                                {"type": "null"},
                                            ]
                                        },
                                        "entry": {
                                            "oneOf": [
                                                {"type": "string"},
                                                {"type": "null"},
                                            ]
                                        },
                                        "door_id": {
                                            "oneOf": [
                                                {"type": "string"},
                                                {"type": "null"},
                                            ]
                                        },
                                    },
                                    "required": ["squares", "response"],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For ready: a combatant readies its action on"
                                " its own turn. The trigger is a creature"
                                " entering any of these squares of the map (by:"
                                " only that one, or null for any creature the"
                                " holder sees). holder: null for the Sojourner's"
                                " character, whose response is 'attack' with"
                                " weapon_item_id, a weapon it carries, or"
                                " 'close_door' with door_id, a door beside one"
                                " of its squares; or a creature you control,"
                                " whose response is 'attack' with entry, one of"
                                " its printed attacks, or 'close_door' with"
                                " door_id, a door it means to shut. It holds"
                                " until it fires"
                                " or the holder's next turn starts."
                            ),
                        },
                        "contest": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "initiator": _CONTEST_PARTICIPANT_SCHEMA,
                                        "resister": _CONTEST_PARTICIPANT_SCHEMA,
                                        "stakes": {"type": "string"},
                                        "counterpart_perceived": {"type": "boolean"},
                                    },
                                    "required": ["initiator", "resister", "stakes"],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For contest: two characters or creatures of the"
                                " story directly opposing each other's effort"
                                " (the one acting first is the initiator), each"
                                " with the ability and optional skill of its"
                                " check; roll_hidden hides a participant's roll."
                                " counterpart_perceived is false only when the"
                                " acting character does not perceive the"
                                " opposition. The engine compares the totals and"
                                " applies no effect; hiding, persuading,"
                                " grappling and shoving use their own operations."
                            ),
                        },
                        "encounter": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "combatants": {
                                            "type": "array",
                                            "items": _SUBJECT_SCHEMA,
                                            "minItems": 1,
                                        },
                                        "surprised": _SUBJECT_LIST,
                                        "tie_order": _SUBJECT_LIST,
                                        "newcomers": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "subject": _SUBJECT_SCHEMA,
                                                    "name": {"type": "string"},
                                                    "template": {"type": "string"},
                                                    "treat_as_character": {
                                                        "type": "boolean"
                                                    },
                                                },
                                                "required": [
                                                    "subject",
                                                    "name",
                                                    "template",
                                                ],
                                                "additionalProperties": False,
                                            },
                                        },
                                        "tokens": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "subject": _SUBJECT_SCHEMA,
                                                    "token": {"type": "string"},
                                                },
                                                "required": ["subject", "token"],
                                                "additionalProperties": False,
                                            },
                                        },
                                        "sunlight": {
                                            "type": "array",
                                            "items": _SUNLIGHT_CALL_SCHEMA,
                                        },
                                        "riding": _RIDING_SCHEMA,
                                    },
                                    "required": ["combatants"],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For start_encounter: every combatant (at most"
                                " one character, the acting one), those"
                                " surprised as combat starts, and tie_order:"
                                " every combatant once, in the order you settle"
                                " any Initiative tie. The engine rolls each"
                                " Initiative and records the order; the next"
                                " turn begins in a later Turn, for the first"
                                " combatant in it. For join_encounter:"
                                " combatants are the creatures arriving at the"
                                " start of a round, surprised those unaware of"
                                " the fight, and tie_order everyone in the"
                                " fight afterwards, those already in it in"
                                " their Initiative order. newcomers: each"
                                " combatant the scene does not list yet, with"
                                " a fresh placeholder UUID as its creature"
                                " subject_id (used in the other lists too),"
                                " its name and its stat block from the scene's"
                                " stat_blocks. tokens: each combatant the"
                                " GameMaster map shows as a token that is"
                                " story:<token id>, with that token id."
                                " sunlight: for each combatant whose stat"
                                " block is one of the scene's"
                                " sunlight_stat_blocks, whether it is in"
                                " sunlight where and when it enters, from the"
                                " conditions already established (location,"
                                " shelter, time of day, active spell effects;"
                                " a torch or a lit room is not sunlight):"
                                " subjects sharing one position, exposure"
                                " (sunlight, none, ambiguous only when those"
                                " conditions leave it entirely open, or"
                                " established with same_as naming a combatant"
                                " whose finding the scene's encounter lists"
                                " and whose circumstances these share) and"
                                " basis, the conditions you relied on."
                                f"{_RIDING_TEXT} Null otherwise."
                            ),
                        },
                        "attestation": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "instance_id": {"type": "string"},
                                        "elapsed_hours": {
                                            "oneOf": [
                                                {
                                                    "type": "integer",
                                                    "enum": [1, 2, 3, 4],
                                                },
                                                {"type": "null"},
                                            ]
                                        },
                                        "elapsed_seconds": {
                                            "oneOf": [
                                                {"type": "integer", "minimum": 0},
                                                {"type": "null"},
                                            ]
                                        },
                                    },
                                    "required": ["instance_id"],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "For stable_recovery: the recovery instance and the"
                                " total hours since it began (4 means four or more)."
                                " For knockout_recovery: the knockout's condition"
                                " instance, whose Short Rest was completed. For"
                                " rage: elapsed, the Rage's instance_id from the"
                                " scene and elapsed_seconds, the total game time"
                                " since it was entered, as the fiction"
                                " establishes it. Null otherwise."
                            ),
                        },
                        "sunlight": {
                            "oneOf": [
                                {"type": "array", "items": _SUNLIGHT_CALL_SCHEMA},
                                {"type": "null"},
                            ],
                            "description": (
                                "On an operation other than start_encounter or"
                                " join_encounter in which a creature makes a"
                                " saving throw or a contest check and its stat"
                                " block is one of the scene's"
                                " sunlight_stat_blocks: whether it is in"
                                " sunlight where and when it makes this roll,"
                                " determined now from the conditions"
                                " established (location, shelter, time of day,"
                                " active spell effects; a torch or a lit room"
                                " is not sunlight), not copied from an earlier"
                                " finding. Same shape as encounter.sunlight:"
                                " subjects, exposure (sunlight, none,"
                                " ambiguous only when those conditions leave"
                                " it entirely open, or established with"
                                " same_as only when nothing relevant has"
                                " changed since the finding the scene's"
                                " encounter lists for that creature: not its"
                                " position, shelter, the time or a spell) and"
                                " basis. Null otherwise."
                            ),
                        },
                        "rage": _selection(
                            ["enter", "extend", "elapsed", "elect"],
                            "For rage: enter, the acting character starts its"
                            " Rage with its Bonus Action on its turn; extend,"
                            " on its next turn it keeps raging with that"
                            " turn's Bonus Action, only when the player says"
                            " so in this turn's input (never assumed);"
                            " elapsed, with attestation, the total game time"
                            " since the Rage was entered, whenever time"
                            " passes, in or out of combat; elect, shown, when"
                            " the player asks in this turn's input to change"
                            " whether their attacks extend the standing Rage"
                            " (the engine asks them; no action, any turn),"
                            " placed before the attacks it should govern. Turns are the"
                            " character's turns you begin and end, never chat"
                            " turns; elapsed time is never counted from turns"
                            " or rounds. Null otherwise.",
                        ),
                        "rest_step": _selection(
                            ["start", "interrupt", "resume", "finish", "abandon"],
                            "For rest, outside combat and any turn: start the"
                            " acting character's rest, or the rest of the"
                            " creature subject names (with rest); interrupt"
                            " it, attestation.elapsed_seconds being the game"
                            " time rested since its start or latest"
                            " resumption; resume an interrupted Long Rest;"
                            " finish it, attestation.elapsed_seconds as for"
                            " interrupt; abandon it. Except start,"
                            " attestation.instance_id names the rest's current"
                            " segment the scene shows. An interruption the"
                            " scene shows as stopped_by is settled with"
                            " interrupt at once, even in combat or on a turn."
                            " Null otherwise.",
                        ),
                        "rest": _selection(
                            ["short", "long"],
                            "For rest_step start only: which rest. For a Long"
                            " Rest when the scene shows an earlier one,"
                            " attestation names it, with elapsed_seconds the"
                            " game time since it ended. Null otherwise.",
                        ),
                        "rest_interruption": _selection(
                            [
                                "rolling_initiative",
                                "casting_spell_other_than_cantrip",
                                "taking_damage",
                                "physical_exertion",
                            ],
                            "For rest_step interrupt: what stopped the rest,"
                            " when the scene's rest shows no stopped_by (a"
                            " spell other than a cantrip, walking or other"
                            " exertion, with rest_activity.exertion_seconds)."
                            " Initiative and damage are recorded by the"
                            " engine. Null otherwise.",
                        ),
                        "hit_point_dice": _selection(
                            ["spend", "decline"],
                            "When a rest step confers a Short Rest's benefits:"
                            " whether the player says the character spends Hit"
                            " Point Dice. Ask them; never assume. Null"
                            " otherwise.",
                        ),
                        "rest_options": _selection(
                            ["decline", "take"],
                            "When the engine names a rest's optional changes:"
                            " the player's answer; decline keeps everything."
                            " Ask them; never assume. Null otherwise.",
                        ),
                        "rest_activity": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        name: {
                                            "oneOf": [
                                                {"type": "integer", "minimum": 0},
                                                {"type": "null"},
                                            ]
                                        }
                                        for name in (
                                            "sleep_seconds",
                                            "light_activity_seconds",
                                            "trance_seconds",
                                            "exertion_seconds",
                                        )
                                    }
                                    | {
                                        "beyond_light_activity": {
                                            "oneOf": [
                                                {"type": "boolean"},
                                                {"type": "null"},
                                            ]
                                        }
                                    },
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "What the resting character did, as the"
                                " fiction establishes it; the engine holds the"
                                " limits. On rest_step finish of a Long Rest:"
                                " sleep_seconds and light_activity_seconds over"
                                " the whole rest, or for a character whose"
                                " species finishes it in trance (the engine"
                                " names it) trance_seconds alone; of a Short"
                                " Rest: beyond_light_activity, whether anything"
                                " more strenuous than light activity was done."
                                " On rest_step interrupt for physical_exertion:"
                                " exertion_seconds, how long the exertion"
                                " itself lasted. Null otherwise."
                            ),
                        },
                        "auras_in_range": _SUBJECT_LIST
                        | {
                            "description": (
                                "For begin_turn of a dying subject: which"
                                " creatures marked save_aura in the scene have"
                                " it within an aura that covers it (an empty"
                                " list if none). While the scene marks a"
                                " start_turn_aura creature other than the"
                                " subject, for every begin_turn: each such"
                                " creature whose trait reaches the subject"
                                " (aura_feet) and meets its own test as its"
                                " turn begins (Fear Aura: an enemy; Vile"
                                " Appearance: a Beast or Humanoid seeing the"
                                " hag's true form; none immune after a success"
                                " in the last 24 hours). While the scene marks"
                                " an aura_of_authority creature, for every"
                                " attack roll or saving throw (and in an"
                                " attack's or save effect's own"
                                " auras_in_range): each one whose ally, other"
                                " than itself, rolls within its aura_feet."
                                " Naming either (a combatant, or a creature the"
                                " operation names) refuses the operation before"
                                " any die; leaving out one that meets its test"
                                " is a wrong result. An Emanation (Stench, Fear"
                                " Aura, Aura of Authority, Aura of Protection)"
                                " leaves out a creature behind Total Cover"
                                " from it; a plain distance (Gibbering, Vile"
                                " Appearance, Burst) does not. With a"
                                " GameMaster map, state what it shows; a naming"
                                " it contradicts can be refused, with no second"
                                " ask. An Aura"
                                " of Protection reaches 10 feet, 30 feet from"
                                " Paladin level 18. Naming a save_aura holder"
                                " applies its aura to the subject, so name only"
                                " such holders allied with it and in reach."
                                " Also give it for a Charmed or Frightened"
                                " roller's check or attack while a story"
                                " character holds Aura of Courage or Devotion."
                                " While the scene marks a check_save_reaction"
                                " creature, give it ([] if none) for every"
                                " ability check (Initiative and first aid"
                                " included), contest, start_encounter,"
                                " join_encounter and dying subject's"
                                " begin_turn, naming each such creature within"
                                " 30 feet of any creature rolling a check or"
                                " save in it, friend or foe, seen or not (on a"
                                " contest, start_encounter or join_encounter,"
                                " one within 30 feet of a roller other than"
                                " itself goes in reaction_coverage instead);"
                                " while it can answer, the engine asks you"
                                " after the die (decide_reaction) or, where it"
                                " cannot yet, refuses its own roll whatever"
                                " you name. Naming states where"
                                " creatures are; it never uses or declines a"
                                " trait or Reaction. [] is never wrong when no"
                                " one meets a test; a list the engine needs"
                                " left null fails the Turn."
                            )
                        },
                        "reaction_coverage": _REACTION_COVERAGE
                        | {
                            "description": (
                                "For contest, start_encounter and"
                                " join_encounter only: each check_save_reaction"
                                " creature within 30 feet of a roller other"
                                " than itself (a contest's two participants;"
                                " each combatant rolling Initiative, on a join"
                                " the arrivals only), with"
                                " exactly those rollers; its own roll is never"
                                " listed. A holder named here is never in"
                                " auras_in_range, which is still given. For"
                                " creatures sharing one Initiative roll, list"
                                " each member within 30 feet; the answer"
                                " applies to the group's one roll. Range only:"
                                " it never uses or declines a Reaction. Null"
                                " when no holder is within 30 feet of another"
                                " roller and on every other operation (a"
                                " creature_save_effect states its own)."
                            )
                        },
                        "riding": {
                            "oneOf": [_RIDING_SCHEMA, {"type": "null"}],
                            "description": (
                                "For begin_turn of a steed a spell made, unless"
                                " its creator is Incapacitated, or of another"
                                " creature the scene marks needs_riding: its"
                                " riding now."
                                f"{_RIDING_TEXT} Null otherwise."
                            ),
                        },
                        "reaction_to": {
                            "oneOf": [{"type": "string"}, {"type": "null"}],
                            "description": (
                                "The trigger_id of an Opportunity Attack the"
                                " scene's opportunity_attacks list offers. On a"
                                " creature_attack: the reactor takes it, one of"
                                " its listed entries against the mover, within"
                                " reach. On decline_reaction: the reactor does"
                                " not. On close_door with subject: the creature"
                                " shuts the door it readied."
                                " Decide every listed trigger exactly once."
                                " On weapon_attack: 'opportunity_attack:' and the"
                                " moving creature's token id, offering the"
                                " Sojourner their Opportunity Attack as your"
                                " creature_move just before it leaves their"
                                " character's reach; they choose whether to"
                                " take it, and this pair ends the Turn."
                                " On weapon_attack or close_door: 'ready:' and"
                                " the moving creature's token id, offering the"
                                " Sojourner the readied action the scene's"
                                " encounter readied list holds as your"
                                " creature_move"
                                " enters its squares: the readied weapon"
                                " against the mover, or the readied door;"
                                " they choose whether to take it, and this"
                                " pair ends the Turn."
                                " On weapon_attack: 'retaliation:' and the"
                                " subject_id of your creature whose"
                                " creature_attack or creature_save_effect just"
                                " before it (after its follow-up) can damage"
                                " the Sojourner's Berserker from within 5 feet,"
                                " offering their Retaliation against that"
                                " creature: consecutive weapon_attack offers,"
                                " one per melee weapon in their hands and one"
                                " Unarmed Strike (weapon_item_id null,"
                                " unarmed_strike damage_option), each with the"
                                " same retaliation judgment and scene facts;"
                                " they choose after the damage."
                                " Null otherwise."
                            ),
                        },
                        "retaliation": {
                            "oneOf": [
                                {
                                    "type": "object",
                                    "properties": {
                                        "source_remains_hidden": {"type": "boolean"},
                                        "unseen_by_source": {"type": "boolean"},
                                        "basis": {
                                            "type": "string",
                                            "minLength": 1,
                                            "maxLength": 400,
                                        },
                                    },
                                    "required": [
                                        "source_remains_hidden",
                                        "unseen_by_source",
                                        "basis",
                                    ],
                                    "additionalProperties": False,
                                },
                                {"type": "null"},
                            ],
                            "description": (
                                "Required on each Retaliation offer, null"
                                " otherwise: your judgment, from the SRD and the"
                                " circumstances, whether the damaging creature"
                                " exceptionally remains hidden from the"
                                " Berserker as they strike back (an attack"
                                " normally gives away its location; a hidden"
                                " roll is privacy, not a reason), and basis,"
                                " your private reason."
                            ),
                        },
                        "tool_activity": _selection(
                            [t.value for t in ToolActivity],
                            "For tool_check: the tool's printed activity.",
                        ),
                        "tool_variant": _selection(
                            [v.value for v in ToolVariant],
                            "For tool_check of a Gaming Set or Musical Instrument:"
                            " the kind used, one the character holds.",
                        ),
                        "visibility": {
                            "type": "string",
                            "enum": ["shown", "hidden", "player"],
                            "description": (
                                "Who sees the result."
                                " 'shown' — AI roll, result shown to player."
                                " 'hidden' — backend only; result nulled in"
                                " player-facing output."
                                " 'player' — the Sojourner rolls their own"
                                " character's dice when the story's dice are"
                                " player-rolled; the turn pauses for them."
                            ),
                        },
                    },
                    "required": [
                        "check_label",
                        "subsystem_tag",
                        "operation",
                        "visibility",
                    ],
                },
            },
            "reasoning_note": {
                "oneOf": [{"type": "string"}, {"type": "null"}],
                "description": (
                    "Optional brief reasoning note for why these rolls are"
                    " required.  Not forwarded to the Writer.  Null when absent."
                ),
            },
            "experience_award": {
                "oneOf": [
                    {
                        "type": "object",
                        "properties": {
                            "basis": {
                                "type": "string",
                                "enum": ["challenge", "creatures"],
                            },
                            "amount": {"type": "integer", "minimum": 1},
                            "helpers": {
                                "type": "array",
                                "minItems": 1,
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "kind": {
                                            "type": "string",
                                            "enum": ["character", "creature"],
                                        },
                                        "subject_id": {"type": "string"},
                                        "contribution": {
                                            "type": "string",
                                            "minLength": 1,
                                            "maxLength": 400,
                                        },
                                        "knowledge": _KNOWLEDGE,
                                    },
                                    "required": ["kind", "subject_id", "contribution"],
                                    "additionalProperties": False,
                                },
                            },
                            "defeated": {
                                "type": "array",
                                "minItems": 1,
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "kind": {
                                            "type": "string",
                                            "enum": ["creature"],
                                        },
                                        "subject_id": {"type": "string"},
                                        "outcome": {
                                            "type": "string",
                                            "enum": ["killed", "neutralized"],
                                        },
                                        "rationale": {
                                            "type": "string",
                                            "minLength": 1,
                                            "maxLength": 400,
                                        },
                                        "renewed": {
                                            "type": "string",
                                            "minLength": 1,
                                            "maxLength": 400,
                                        },
                                        "knowledge": _KNOWLEDGE,
                                    },
                                    "required": [
                                        "kind",
                                        "subject_id",
                                        "outcome",
                                        "rationale",
                                    ],
                                    "additionalProperties": False,
                                },
                            },
                            "excluded": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "kind": {
                                            "type": "string",
                                            "enum": ["creature"],
                                        },
                                        "subject_id": {"type": "string"},
                                        "rationale": {
                                            "type": "string",
                                            "minLength": 1,
                                            "maxLength": 400,
                                        },
                                    },
                                    "required": ["kind", "subject_id", "rationale"],
                                    "additionalProperties": False,
                                },
                            },
                            "reason": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 400,
                            },
                        },
                        "required": ["basis", "reason"],
                        "additionalProperties": False,
                    },
                    {"type": "null"},
                ],
                "description": (
                    "Experience Points for what the story has already"
                    " established the Sojourner's character achieved, with"
                    " the reason. basis 'challenge': a challenge overcome or"
                    " an adventure completed, with your amount and no"
                    " helpers or defeated. basis 'creatures': the reward for"
                    " an encounter that has ended, with no amount. Name in"
                    " defeated every creature the party defeated in it, each"
                    " 'killed' or 'neutralized' (alive but no longer a threat"
                    " under the rules: knocked out, surrendered, captured),"
                    " with your rationale (and, for one whose earlier defeat was"
                    " already paid, renewed: how it became a threat again"
                    " since); and in helpers every party member"
                    " (the character, a companion or another ally) who"
                    " materially helped, support included, one that fell even"
                    " to the party's own blow included, with their"
                    " contribution; and in excluded every other creature that"
                    " died in it (another side alone overcame it, or it fell"
                    " without helping), with your rationale: never priced or"
                    " paid. A defeat counts whoever struck the last blow."
                    " The rationales are private. Optionally,"
                    " on each defeat and each helper but the character,"
                    " knowledge: whether the character knows of it, anchored"
                    " in the story (otherwise it is unknown). The engine"
                    " finds the ended encounter they fought in, pools the"
                    " creatures' stat-block values, divides them equally among"
                    " the helpers, rounded down, once per encounter and once"
                    " per defeat, and otherwise refuses and the Turn fails."
                    " Only in a"
                    " Turn whose rolls array is empty. The Sojourner asking"
                    " for Experience Points is not a reason to award them. A"
                    " level is the Sojourner's to take from their sheet. Null"
                    " otherwise."
                ),
            },
            "heroic_inspiration_award": {
                "oneOf": [
                    {
                        "type": "object",
                        "properties": {
                            "reason": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 400,
                            },
                        },
                        "required": ["reason"],
                        "additionalProperties": False,
                    },
                    {"type": "null"},
                ],
                "description": (
                    "Give the Sojourner's character Heroic Inspiration, for"
                    " something the story has already established, with your"
                    " private reason. When is your judgment as the GameMaster"
                    " (typically something particularly heroic, in character"
                    " or entertaining); the Sojourner asking for it is never a"
                    " reason. It goes to the Sojourner's character only. It"
                    " may ride a Turn with rolls: it lands after them, so it"
                    " is never spent on this Turn's own dice; if the Turn"
                    " pauses for the Sojourner, it lands when the Turn's last"
                    " roll resolves. Not in a Turn with a contest. Null"
                    " otherwise."
                ),
            },
            "specialty_recall": {
                "oneOf": [
                    {"type": "string", "enum": ["broad", "focused", "narrow"]},
                    {"type": "null"},
                ],
                "description": (
                    "When the acting character's Primal Knowledge specialty"
                    " (the scene's specialties) matches what this Turn asks:"
                    " how narrow the specialty's subject is, which sets how"
                    " deep the character's knowledge of it goes, both what"
                    " they already know without a roll and what any check"
                    " this Turn conveys about it. Never for anything the"
                    " character could not know. It changes no roll: propose"
                    " any check exactly as without it. Null otherwise."
                ),
            },
        },
        "required": ["rolls"],
    },
}


DETERMINE_SUNLIGHT_TOOL_NAME = "determine_sunlight"
#: The GameMaster's one clarification when its proposal entered a combatant,
#: or had a creature save or contest, whose stat block turns on sunlight
#: without saying whether it is in sunlight (CRD Issue 15d, Owner ruling of
#: 2026-12-06). Asked at most once per Turn.
DETERMINE_SUNLIGHT_TOOL_SPEC: dict[str, Any] = {
    "name": DETERMINE_SUNLIGHT_TOOL_NAME,
    "description": (
        "State whether each listed creature is in sunlight where and when it"
        " makes the roll named with it (entering the fight, a saving throw or"
        " a contest check), from the conditions the story has already"
        " established. A creature listed under several requests rolls in"
        " several operations: answer each request for itself. Call this tool"
        " exactly once."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "sunlight": {
                "type": "array",
                "items": {
                    **_SUNLIGHT_CALL_SCHEMA,
                    "properties": {
                        **_SUNLIGHT_CALL_SCHEMA["properties"],
                        "request": {"type": "integer"},
                    },
                    "required": [*_SUNLIGHT_CALL_SCHEMA["required"], "request"],
                },
                "description": (
                    "One call per shared position within one request: request"
                    " (the number given with the creatures it answers for),"
                    " subjects (only creatures listed under that request, each"
                    " in one call), exposure (sunlight, none,"
                    " ambiguous only when the conditions leave it entirely"
                    " open, or established with same_as naming a combatant"
                    " whose finding the scene's encounter lists and whose"
                    " circumstances these still share) and basis, the"
                    " conditions you relied on."
                ),
            }
        },
        "required": ["sunlight"],
        "additionalProperties": False,
    },
}

DETERMINE_REDUCTION_TOOL_NAME = "determine_reduction"


def determine_reduction_tool_spec(timings: list[str]) -> dict[str, Any]:
    """The GameMaster's verification of a recorded Hit Point maximum
    reduction, asked when a sheet correction waits on it (CRD Issue 15d,
    Owner ruling of 2026-12-07). *timings* are the answers code can take:
    ``active_same_round`` is among them only in a tracked encounter, so
    death is never an answer where there is no round to share, and
    ``unresolved`` always is, so missing evidence never forces a timing."""
    return {
        "name": DETERMINE_REDUCTION_TOOL_NAME,
        "description": (
            "State whether the effect that reduced the character's Hit Point"
            " maximum has ended, and if it has not, whether it took hold in"
            " the round now under way or in an earlier one, from what the"
            " story has already established. When those facts do not settle"
            " it, answer unresolved: nothing on the sheet changes. Call this"
            " tool exactly once."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "timing": {"type": "string", "enum": timings},
                "basis": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 400,
                    "description": (
                        "What established in the story you relied on, or, for"
                        " unresolved, what it leaves unestablished."
                    ),
                },
            },
            "required": ["timing", "basis"],
            "additionalProperties": False,
        },
    }


DECIDE_REACTION_TOOL_NAME = "decide_reaction"
#: The GameMaster's post-roll Reaction decision for a creature it controls
#: (#231 M1, ADR-015b 15b-44): asked in the same adjudication after the die;
#: how often per Turn is the engine's bound. Static, so repeated asks share
#: one cacheable definition; the answer is checked against its questions by
#: ``parse_reaction_decisions``.
DECIDE_REACTION_TOOL_SPEC: dict[str, Any] = {
    "name": DECIDE_REACTION_TOOL_NAME,
    "description": (
        "Decide, for each question in the [Reaction decision] block, whether"
        " the creature you control uses the Reaction its stat block names"
        " against the roll just made. take: it uses it; decline: it could"
        " but does not; inapplicable (only on a question with a weapon test):"
        " the story does not establish that it holds any weapon right now."
        " The engine applies the printed amount and spends the Reaction;"
        " state no number or outcome. Call this tool exactly once."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "decisions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "integer", "minimum": 0},
                        "decision": {
                            "type": "string",
                            "enum": ["take", "decline", "inapplicable"],
                        },
                        "weapon": {
                            "oneOf": [
                                {"type": "string", "minLength": 1, "maxLength": 80},
                                {"type": "null"},
                            ],
                            "description": (
                                "On a question with a weapon test (weapons is"
                                " a list, possibly empty): required for take"
                                " and decline, the weapon the story has in the"
                                " creature's hand at this moment, any weapon,"
                                " listed or not (the list is only a hint);"
                                " never one it merely owns or might hold. Null"
                                " for inapplicable and on a question whose"
                                " weapons is null."
                            ),
                        },
                        "basis": {
                            "type": "string",
                            "minLength": 1,
                            "maxLength": 400,
                            "description": (
                                "What established in the story you relied on."
                                " Never shown to the Sojourner."
                            ),
                        },
                    },
                    "required": ["question", "decision", "weapon", "basis"],
                    "additionalProperties": False,
                },
                "description": "Exactly one decision per question asked.",
            }
        },
        "required": ["decisions"],
        "additionalProperties": False,
    },
}


class ReactionQuestion(BaseModel):
    """One Reaction the engine can resolve for a GameMaster-controlled holder
    after a die. *response* and *amount* come from the engine's reaction
    authority, never from the model; *roll* is the engine's own facts about
    the triggering roll. The builder asks only for holders the GameMaster
    controls; a Sojourner's holder never becomes a question.

    *weapons* is ``None`` when the trigger has no weapon test (Burst of
    Ingenuity); otherwise (Parry, "while holding a weapon") a list, possibly
    empty, of weapon names known for the holder, a hint only: the trigger is
    any weapon held. *held* is the engine's authoritative record of the
    weapons in the holder's hands when it has one (``[]``: none held), else
    ``None``, when the GameMaster's attested fact decides."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    question: int = Field(ge=0)
    holder: dict[str, str]
    reaction: str = Field(min_length=1)
    response: Literal["ac_bonus", "roll_bonus"]
    amount: int
    roll: dict[str, Any]
    weapons: list[str] | None = None
    held: list[str] | None = None


class ReactionDecision(BaseModel):
    """The GameMaster's validated answer to one ``ReactionQuestion``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    question: StrictInt = Field(ge=0)  # bool is an int: not a question number
    decision: Literal["take", "decline", "inapplicable"]
    weapon: str | None = Field(min_length=1, max_length=80)
    basis: str = Field(min_length=1, max_length=400)


def reaction_question_block(questions: Sequence[ReactionQuestion]) -> str:
    """The ``[Reaction decision]`` block appended to the pass's own request."""
    asked = [q.model_dump(mode="json") for q in questions]
    return (
        "[Reaction decision] A roll this Turn has just been made, and a creature"
        " you control can answer it with the Reaction named with each question"
        " (the engine has checked its range, trigger, Reaction and uses):\n"
        f"{json.dumps(asked, sort_keys=True)}\n"
        "Decide each now, as that creature would, from what the story has"
        " established. Where weapons is a list (possibly empty), the trigger"
        " needs the creature to be holding a weapon, any weapon: name the one"
        " in its hand now, listed or not (the list is only a hint; where held"
        " is given, it is the engine's record of what is in its hands), or"
        " answer inapplicable when the story does not establish that it holds"
        " any (disarmed, dropped, sheathed, or never shown drawn); never"
        " assume or invent one. The engine adds the amount and spends the"
        " Reaction on take. Do not ask the Sojourner."
    )


def parse_reaction_decisions(
    tool_input: Mapping[str, Any], questions: Sequence[ReactionQuestion]
) -> dict[int, ReactionDecision]:
    """The decisions in *tool_input*, exactly one per question in
    *questions*. Raises ``ValueError`` (naming no GameMaster text) for an
    answer code cannot take as given: nothing is defaulted."""
    by_id = {q.question: q for q in questions}
    if len(by_id) != len(questions):
        raise ValueError("questions repeat a number")
    raw = tool_input.get("decisions")
    if not isinstance(raw, list):
        raise ValueError("decisions is not a list")
    out: dict[int, ReactionDecision] = {}
    for item in raw:
        try:
            decision = ReactionDecision.model_validate(item)
        except ValidationError as exc:
            raise ValueError(
                f"a decision failed validation ({exc.error_count()} errors)"
            ) from None
        asked = by_id.get(decision.question)
        if asked is None or decision.question in out:
            raise ValueError(f"question {decision.question} unasked or repeated")
        if asked.weapons is None:
            if decision.decision == "inapplicable" or decision.weapon is not None:
                raise ValueError(
                    f"question {decision.question} has no held-weapon trigger"
                )
        elif decision.decision == "inapplicable":
            if decision.weapon is not None or asked.held:
                raise ValueError(
                    f"question {decision.question}: inapplicable names a weapon"
                    " or contradicts the held record"
                )
        elif decision.weapon is None or not decision.weapon.strip():
            raise ValueError(f"question {decision.question} names no held weapon")
        elif asked.held is not None and decision.weapon.strip().casefold() not in {
            w.casefold() for w in asked.held
        }:
            raise ValueError(
                f"question {decision.question} names a weapon the held record lacks"
            )
        out[decision.question] = decision
    if out.keys() != by_id.keys():
        raise ValueError("a question was left unanswered")
    return out


__all__ = [
    "PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME",
    "PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC",
    "DECIDE_REACTION_TOOL_NAME",
    "DECIDE_REACTION_TOOL_SPEC",
    "ReactionDecision",
    "ReactionQuestion",
    "parse_reaction_decisions",
    "reaction_question_block",
    "DETERMINE_REDUCTION_TOOL_NAME",
    "DETERMINE_SUNLIGHT_TOOL_NAME",
    "DETERMINE_SUNLIGHT_TOOL_SPEC",
    "determine_reduction_tool_spec",
]
