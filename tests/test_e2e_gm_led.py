"""The built-app proof's scripted GM-led composer (``scripts/e2e_gm_led.py``):
it proposes only what the Sojourner stated, and clarifies everything else."""

from __future__ import annotations

from afterworlds.ingestion.mechanical.representation import AbilityScore, Skill
from afterworlds.models.dnd5e_state import (
    Dnd5eAbilityScores,
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
    SavingThrowGrant,
    SkillGrant,
    ToolGrant,
)
from afterworlds.pipeline.rpg.sheet_legality import hit_point_failures
from afterworlds.services.dnd5e_state.validation import (
    character_readiness,
    validate_character,
)
from scripts.e2e_gm_led import REQUIRED, compose, responder
from tests.services.dnd5e_state.builders import (
    SAGE_INCREASE,
    complete_character,
    real_index,
)

_STATED = [
    "Player: Class: wizard. Background: sage.",
    "Player: Species: elf. Lineage: high elf. Lineage ability: intelligence. "
    "Alignment: neutral good.",
    "Player: Ability scores: standard array, Str 8 Dex 14 Con 13 Int 15 Wis 12 "
    "Cha 10. Background increase: +2 intelligence and +1 wisdom. Cantrip: fire "
    "bolt. Equipment: 15 gp. Backstory hooks: owes the Lamplighters a debt, "
    "hunts a drowned library.",
    "Player: Class skills: religion and nature. Keen senses: survival.",
]
_WIZARD = GrantSource(record_key="classes.wizard", component_key="core_traits")
_KEEN = GrantSource(record_key="character_origins.elf", component_key="keen_senses")
_SAGE = GrantSource(
    record_key="character_origins.sage", component_key="skill_proficiencies"
)


def _expected(*picks: SkillGrant) -> Dnd5eCharacterState:
    """The stated build: the fixed grants its sources state, plus *picks*."""
    base = complete_character(real_index(), "classes.wizard", 1)
    return base.model_copy(
        update={
            "skill_proficiencies": (
                SkillGrant(skill=Skill.ARCANA, expertise=False, source=_SAGE),
                SkillGrant(skill=Skill.HISTORY, expertise=False, source=_SAGE),
                *picks,
            ),
            "saving_throw_proficiencies": (
                SavingThrowGrant(ability=AbilityScore.INTELLIGENCE, source=_WIZARD),
                SavingThrowGrant(ability=AbilityScore.WISDOM, source=_WIZARD),
            ),
            "tool_proficiencies": (
                ToolGrant(
                    record_key="equipment.tools.calligraphers_supplies",
                    component_key="calligraphers_supplies",
                    expertise=False,
                    source=GrantSource(
                        record_key="character_origins.sage",
                        component_key="tool_proficiency",
                    ),
                ),
            ),
            "hit_point_gains": (HitPointGain(method="level_1"),),
            # The method the player named ("Ability scores: standard array").
            "ability_score_method": "standard_array",
            # The composer records the stated scores as the base and the
            # stated Sage increase on top (the builders pre-lower the base).
            "ability_scores": Dnd5eAbilityScores(
                strength=8,
                dexterity=14,
                constitution=13,
                intelligence=15,
                wisdom=12,
                charisma=10,
            ),
            "ability_adjustments": SAGE_INCREASE,
        }
    )


def test_missing_choices_are_asked_for_never_filled() -> None:
    character, questions = compose([_STATED[0]], real_index())
    assert character is None
    asked = " ".join(questions)
    for label in REQUIRED[2:]:
        assert f"your {label}?" in asked


def test_ambiguous_or_unsupported_choices_are_clarified() -> None:
    wrong = [
        *_STATED[:2],
        "Player: Ability scores: standard array, Str 8 Dex 14 Con 13 Int 15 Wis 12"
        " Cha 13. Background increase: +2 intelligence and +1 wisdom. Cantrip: "
        "fire bolt. Equipment: 15 gp. Backstory hooks: a debt.",
    ]
    character, questions = compose(wrong, real_index())
    assert character is None
    assert any("once each" in q for q in questions)
    dwarf = [s.replace("Species: elf", "Species: dwarf") for s in _STATED]
    character, questions = compose(dwarf, real_index())
    assert character is None and any("'dwarf'" in q for q in questions)


def test_stated_choices_compose_a_valid_ready_character() -> None:
    index = real_index()
    character, questions = compose(_STATED, index)
    assert questions == [] and character is not None
    state = Dnd5eCharacterState.model_validate(character)
    assert validate_character(index, state) == ()
    assert character_readiness(index, state) == ()
    # Nothing beyond the stated choices and their rules consequences.
    assert state == _expected(
        SkillGrant(skill=Skill.RELIGION, expertise=False, source=_WIZARD),
        SkillGrant(skill=Skill.NATURE, expertise=False, source=_WIZARD),
        SkillGrant(skill=Skill.SURVIVAL, expertise=False, source=_KEEN),
    )
    assert hit_point_failures(index, state) == ()


def test_proficiency_picks_are_asked_for_and_taken_only_as_stated() -> None:
    index = real_index()
    character, questions = compose(_STATED[:3], index)
    assert character is None
    assert questions == ["What is your class skills?", "What is your keen senses?"]
    for wrong in (
        "Class skills: stealth, arcana. Keen senses: survival.",  # not offered
        "Class skills: religion. Keen senses: survival.",  # too few
        "Class skills: religion, nature, medicine. Keen senses: survival.",
        "Class skills: religion, nature. Keen senses: perception, insight.",
    ):
        character, questions = compose([*_STATED[:3], f"Player: {wrong}"], index)
        assert character is None and len(questions) == 1, wrong
        assert questions[0].startswith("For ") and "choose" in questions[0]
    # Named twice: offered alone, refused by the sheet's own judge.
    twice = "Player: Class skills: religion and religion. Keen senses: survival."
    character, questions = compose([*_STATED[:3], twice], index)
    assert character is None and questions[0].startswith("I can't record")
    # A second valid selection is the one proposed, exactly.
    second = "Player: Class skills: medicine, investigation. Keen senses: insight."
    character, questions = compose([*_STATED[:3], twice, second], index)
    assert questions == [] and character is not None
    state = Dnd5eCharacterState.model_validate(character)
    assert validate_character(index, state) == ()
    assert state == _expected(
        SkillGrant(skill=Skill.MEDICINE, expertise=False, source=_WIZARD),
        SkillGrant(skill=Skill.INVESTIGATION, expertise=False, source=_WIZARD),
        SkillGrant(skill=Skill.INSIGHT, expertise=False, source=_KEEN),
    )


def test_different_stated_values_are_what_is_proposed() -> None:
    index = real_index()
    stated = [
        s.replace("Con 13 Int 15", "Con 15 Int 13").replace("15 gp", "12 gp")
        for s in _STATED
    ]
    character, _ = compose(stated, index)
    assert character is not None
    state = Dnd5eCharacterState.model_validate(character)
    assert state.ability_scores is not None
    assert (state.ability_scores.constitution, state.ability_scores.intelligence) == (
        15,
        13,
    )
    assert state.hit_points is not None and state.hit_points.maximum == 8
    assert validate_character(index, state) == ()


def test_responder_only_answers_gm_led_character_creation() -> None:
    respond = responder(real_index())
    assert respond(["phase: world_setup", *_STATED]) is None
    asked = respond(["phase: character_creation\nrules_package: SRD", _STATED[0]])
    assert asked is not None and asked.tool_input is not None
    assert asked.tool_input["result"]["kind"] == "clarification"
    proposed = respond(["phase: character_creation\nrules_package: SRD", *_STATED])
    assert proposed is not None and proposed.tool_input is not None
    assert proposed.tool_input["result"]["path"] == "gm_led"
    assert "hunts a drowned library" in proposed.tool_input["gm_text"]
