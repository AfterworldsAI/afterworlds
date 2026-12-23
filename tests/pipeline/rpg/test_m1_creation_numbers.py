"""Creation's derived numbers on the selected binding (CRD Issue 15d, #231 M1).

``character-creation.md``:489 (the Ability Scores and Modifiers table),
:629 ("Initiative ... equals your Dexterity modifier"), :175 and :808 (the
Proficiency Bonus is +2 at level 1 and rises at the levels the Character
Advancement table states: +3 at level 5). None is stored on the sheet; each is
derived when rolled, so the proof is the rolled breakdown for a known score.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.proficiency_legality import repaired
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import complete_character, real_index

#: (score, modifier) rows of the source table, its ends and both parities.
TABLE = [(1, -5), (3, -4), (8, -1), (10, 0), (11, 0), (14, 2), (19, 4), (20, 5)]


def _initiative(dexterity: int, raw: int) -> object:
    state = complete_character(real_index())
    scores = state.ability_scores.model_copy(update={"dexterity": dexterity})
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(
        expression=e, raw_rolls=(raw,), chosen=raw
    )
    proposal = RollProposal(
        check_label="Initiative",
        subsystem_tag="initiative",
        visibility=RollVisibility.SHOWN,
        operation="initiative",
    )
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        srd_character(state.model_copy(update={"ability_scores": scores})),
        None,
        dice,
        gm_cheating=False,
    )
    dice.roll.assert_called_once_with("1d20")
    return record


@pytest.mark.parametrize(("score", "modifier"), TABLE)
def test_initiative_is_the_dexterity_modifier_of_the_table(
    score: int, modifier: int
) -> None:
    record = _initiative(score, 12)
    assert record.total == 12 + modifier  # type: ignore[attr-defined]


@pytest.mark.parametrize(("level", "bonus"), [(1, 2), (4, 2), (5, 3)])
def test_a_proficient_save_adds_the_bonus_of_the_level(level: int, bonus: int) -> None:
    subclass = "classes.wizard.evoker" if level >= 3 else None
    base, _ = repaired(
        real_index(),
        complete_character(real_index(), "classes.wizard", level, subclass=subclass),
    )
    wizard = srd_character(base)
    proficient = saves.prepare(wizard, AbilityScore.INTELLIGENCE, 12, "x")
    plain = saves.prepare(wizard, AbilityScore.STRENGTH, 12, "x")
    # Intelligence 15 (+2), Strength 8 (-1): the modifier alone when not proficient.
    assert proficient.breakdown.get("proficiency_bonus") == bonus
    assert proficient.breakdown.get("intelligence_modifier") == 2
    assert "proficiency_bonus" not in plain.breakdown
    assert plain.breakdown.get("strength_modifier") == -1
