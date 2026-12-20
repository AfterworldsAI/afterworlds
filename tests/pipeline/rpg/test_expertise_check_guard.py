"""CRD Issue 15d (#231) AC2, last clause: a stored sheet whose Expertise choice
is unmade never rolls a check that choice could double with the plain bonus.

A Rogue stored before setup judged Expertise has Athletics proficiency and no
Expertise. Its Athletics check is refused before the die, asking for the
choice; a check the open choice cannot reach (a skill already Expertise, or
one the character is not proficient in) proceeds; once the sheet makes the
choice the same check carries Expertise.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize, Skill
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, GrantSource, SkillGrant
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg.test_proficiency_play_guards import CLIMB, _climb
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

EXPERTISE = GrantSource(record_key="classes.rogue.expertise", component_key="expertise")


def _rogue(*expert: Skill) -> Dnd5eCharacterState:
    """A legal Rogue 1 (Strength 8, proficient in Athletics) whose Expertise
    is exactly *expert*."""
    state = legal_character(real_index(), "classes.rogue", 1, hit_die=DieSize.D8)
    plain = [g for g in state.skill_proficiencies or () if not g.expertise]
    assert Skill.ATHLETICS in {g.skill for g in plain}
    return state.model_copy(
        update={
            "skill_proficiencies": (
                *plain,
                *(
                    SkillGrant(skill=s, expertise=True, source=EXPERTISE)
                    for s in expert
                ),
            )
        }
    )


def test_an_unmade_expertise_refuses_an_eligible_check_before_the_die() -> None:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            CLIMB, srd_character(_rogue()), None, dice, gm_cheating=False
        )
    dice.roll.assert_not_called()
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail == (
        "athletics check: classes.rogue.expertise/expertise offers 2 Expertise "
        "choice(s) the sheet has not made, and athletics is one of them; make "
        "the choice on the sheet first"
    )


def test_a_check_the_open_choice_cannot_reach_proceeds() -> None:
    # Athletics already Expertise; the one open pick cannot double it again.
    record, _ = _climb(srd_character(_rogue(Skill.ATHLETICS)), 10)
    assert record.total == 10 - 1 + 4  # type: ignore[attr-defined]
    # Not proficient in Athletics: no Expertise can reach it.
    state = _rogue()
    state = state.model_copy(
        update={
            "skill_proficiencies": tuple(
                (
                    g.model_copy(update={"skill": Skill.STEALTH})
                    if g.skill is Skill.ATHLETICS
                    else g
                )
                for g in state.skill_proficiencies or ()
            )
        }
    )
    record, _ = _climb(srd_character(state), 10)
    assert record.total == 10 - 1  # type: ignore[attr-defined]


def test_the_made_choice_carries_expertise() -> None:
    record, _ = _climb(srd_character(_rogue(Skill.ATHLETICS, Skill.STEALTH)), 10)
    assert record.total == 10 - 1 + 4  # type: ignore[attr-defined]
