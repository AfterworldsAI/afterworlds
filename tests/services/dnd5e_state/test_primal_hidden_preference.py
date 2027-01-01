"""CRD Issue 15d (#231) -- Primal Knowledge's standing hidden-check preference.

The Owner's ruling on hidden checks (relayed by the 10 December 2026
assignment; not recorded on #231 at the time): for each eligible Primal
Knowledge skill the player sets a standing preference, Strength or the usual
ability, when gaining the feature, and may change it between checks. A hidden
check never asks and never reveals itself: it applies the stored preference.
Unset or legacy data keeps the skill's usual ability. Visible checks still ask.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgPrimalPreferenceRequest, RpgSheetAdvanceRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import advancement
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    InvalidStateError,
    StaleRevisionError,
)
from afterworlds.services.dnd5e_state.store import StoredCharacter
from tests.pipeline.rpg.test_rage import (
    LEATHER,
    _barbarian,
    _check,
    _Deciding,
    _rage_effect,
    _resolve,
    _with_state,
    selected_index,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import (
    NOW,
    Table,
    add_unresolved_sequence,
    complete_sequence,
)
from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
    BARBARIAN,
    BERSERKER,
    PRIMAL,
    gain,
    human_barbarian,
    key,
    refused,
)
from tests.services.dnd5e_state.test_sheet_advancement import events, set_dice
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
OPTION_SKILLS = (
    Skill.ACROBATICS,
    Skill.INTIMIDATION,
    Skill.PERCEPTION,
    Skill.STEALTH,
    Skill.SURVIVAL,
)
#: Survival is the one Barbarian skill this Barbarian 2 lacks.
LACKS_SURVIVAL = (Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT)
SURVIVAL_PICK = advancement.LevelPicks(
    subclass=BERSERKER, primal_knowledge=key(Skill.SURVIVAL, PRIMAL)
)


def _barbarian_3() -> Dnd5eCharacterState:
    """A stored Barbarian 3 whose Primal Knowledge took Survival, with no
    preference recorded (every sheet before this ruling)."""
    return human_barbarian(LACKS_SURVIVAL, primal=Skill.SURVIVAL)


def _set(
    table: Table, story: UUID, strength: tuple[str, ...], revision: int
) -> StoredCharacter:
    with table.factory() as s, s.begin():
        return rpg_sheet.set_primal_strength(
            s, story, strength, expected_revision=revision, now=NOW
        )


def _hidden(state: Dnd5eCharacterState, skill: str, proposed: str) -> dict[str, object]:
    """A raging character of *state* makes a hidden *skill* check the
    GameMaster proposed with *proposed*: the record's provenance, and the
    dice, which must never be asked anything."""
    character = srd_character(state, index=selected_index())
    character = _with_state(character, active_effects=(_rage_effect(character),))
    dice = _Deciding("dexterity", 6, 14)
    record = _resolve(character, _check(skill, proposed, hidden=True), dice=dice)
    assert dice.asked == []
    provenance: dict[str, object] = json.loads(record.modifiers_json)
    provenance["rolled"] = dice.rolled
    return provenance


# ---------------------------------------------------------------------------
# The check: hidden applies the standing preference, visible still asks
# ---------------------------------------------------------------------------


def test_the_typed_option_skills_are_the_eligible_ones() -> None:
    index = real_index()
    assert validation.primal_strength_options(index, _barbarian_3()) == OPTION_SKILLS
    # Barbarian 2 has not gained Primal Knowledge.
    assert validation.primal_strength_options(index, human_barbarian()) == ()


@pytest.mark.parametrize("proposed", ["strength", "dexterity"])
def test_unset_or_legacy_keeps_the_usual_ability_whatever_the_gamemaster_names(
    proposed: str,
) -> None:
    """No preference recorded: the hidden Stealth check uses Dexterity, with
    no Rage Advantage, even when the GameMaster proposed Strength."""
    provenance = _hidden(_barbarian_3(), "stealth", proposed)
    assert provenance["ability"] == "dexterity"
    assert provenance["ability_options"] == ["dexterity", "strength"]
    assert provenance["ability_chosen_by"] == "standing_preference"
    assert provenance["rolled"] == ["1d20"]


@pytest.mark.parametrize("proposed", ["strength", "dexterity"])
def test_an_opted_in_skill_uses_strength_with_rages_advantage(proposed: str) -> None:
    state = _barbarian_3().model_copy(
        update={"primal_strength_skills": (Skill.STEALTH,)}
    )
    provenance = _hidden(state, "stealth", proposed)
    assert provenance["ability"] == "strength"
    assert provenance["ability_chosen_by"] == "standing_preference"
    assert provenance["rolled"] == ["2d20kh1"]
    assert (
        "classes.barbarian.rage/strength_advantage" in provenance["advantage_sources"]
    )  # type: ignore[operator]
    # Per skill: Perception was not opted in and keeps Wisdom.
    assert _hidden(state, "perception", "strength")["ability"] == "wisdom"


def test_a_hidden_perception_check_states_whether_it_looks() -> None:
    """By ear (null light) the preference alone decides; by sight into Dim
    Light it also has Lightly Obscured's Disadvantage; unstated it refuses
    before any die."""
    from afterworlds.models.rpg import PerceptionSight
    from afterworlds.pipeline.rpg import vision

    state = _barbarian_3().model_copy(
        update={"primal_strength_skills": (Skill.PERCEPTION,)}
    )
    character = srd_character(state, index=selected_index())
    character = _with_state(character, active_effects=(_rage_effect(character),))
    listening = _check("perception", "wisdom", hidden=True)
    for sight, unseen in ((None, False), (PerceptionSight(light="dim"), True)):
        if sight is not None:
            proposal = listening.model_copy(update={"perception_sight": sight})
        else:
            proposal = listening
        dice = _Deciding(None, 6, 14)
        provenance = json.loads(_resolve(character, proposal, dice=dice).modifiers_json)
        assert dice.asked == [] and provenance["ability"] == "strength"
        assert (vision.LIGHTLY_OBSCURED in json.dumps(provenance)) is unseen
    unstated = listening.model_copy(update={"perception_sight": None})
    dice = _Deciding(None, 6, 14)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(character, unstated, dice=dice)
    assert "perception_sight" in caught.value.detail and dice.rolled == []


def test_a_visible_check_still_asks_with_a_preference_set() -> None:
    character = _with_state(
        _barbarian(raging=True), primal_strength_skills=(Skill.STEALTH,)
    )
    dice = _Deciding("dexterity", 9)
    record = _resolve(character, _check("stealth", "strength"), dice=dice)
    assert len(dice.asked) == 1
    provenance = json.loads(record.modifiers_json)
    assert (provenance["ability"], provenance["ability_chosen_by"]) == (
        "dexterity",
        "player",
    )


def test_not_raging_a_hidden_check_has_no_option() -> None:
    character = _with_state(_barbarian(), primal_strength_skills=(Skill.STEALTH,))
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(expression=e, raw_rolls=(8,), chosen=8)
    record = _resolve(character, _check("stealth", "dexterity", hidden=True), dice=dice)
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "dexterity" and "ability_options" not in provenance


def test_a_hidden_check_prepares_only_the_preferred_ability() -> None:
    """Wearing Light armor an override changed, an ordinary hidden Wisdom
    (Survival) check rolls: the unchosen Strength path is never prepared, so
    nothing it alone would need can refuse the check. The visible check still
    prepares both. (R-ARMOR: worn armor is certified per read on Strength and
    Dexterity checks only.)"""
    index = real_index()
    leather = index.records["equipment.armor.leather_armor"]
    overridden = dataclasses.replace(
        index,
        records={
            **index.records,
            leather.semantic_key: dataclasses.replace(
                leather,
                components=tuple(
                    dataclasses.replace(c, supplied_by_override_id="house")
                    for c in leather.components
                ),
            ),
        },
    )
    character = _barbarian(raging=True, items=(LEATHER,), index=overridden)
    dice = _Deciding("strength", 7)
    record = _resolve(character, _check("survival", "wisdom", hidden=True), dice=dice)
    provenance = json.loads(record.modifiers_json)
    assert (provenance["ability"], provenance["ability_chosen_by"]) == (
        "wisdom",
        "standing_preference",
    )
    assert provenance["ability_options"] == ["wisdom", "strength"]
    assert dice.asked == [] and dice.rolled == ["1d20"]
    # Visible: both paths are still prepared, so the unproved Strength path
    # refuses before any die or question.
    visible = _Deciding("wisdom", 7)
    with pytest.raises(AdjudicationRefusal, match="leather_armor"):
        _resolve(character, _check("survival", "wisdom"), dice=visible)
    assert visible.asked == [] and visible.rolled == []


# ---------------------------------------------------------------------------
# The sheet: setting between checks, reload, stale writes, retries
# ---------------------------------------------------------------------------


def test_an_existing_sheet_sets_and_changes_it_through_the_seam(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Barbarian 3 with no preference: the view offers the five
    skills with none set; the player sets Stealth and Survival, reads it back
    after a reload and in play, then changes it again."""
    story, sheet = in_story(table, srd_content, old := _barbarian_3())
    view = seam.read_sheet_view(table.factory, story)
    assert view.primal_strength_options == [s.value for s in OPTION_SKILLS]
    assert view.primal_strength == []
    done = seam.run_primal_preference(
        table.factory,
        story,
        RpgPrimalPreferenceRequest(
            expected_sheet_revision=1, primal_strength=["survival", "stealth"]
        ),
    )
    assert (done.sheet_revision, done.primal_strength) == (2, ["stealth", "survival"])
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert state.primal_strength_skills == (Skill.STEALTH, Skill.SURVIVAL)
    # Nothing else of the sheet moved.
    assert state.model_copy(update={"primal_strength_skills": None}) == old
    assert _hidden(state, "survival", "wisdom")["ability"] == "strength"
    # Changed between checks: back to the usual ability for Survival.
    _set(table, story, ("stealth",), revision=2)
    state = reloaded(table, sheet)[1]
    assert state.primal_strength_skills == (Skill.STEALTH,)
    assert _hidden(state, "survival", "strength")["ability"] == "wisdom"
    # Cleared: stored as unset, the usual ability everywhere.
    _set(table, story, (), revision=3)
    assert reloaded(table, sheet) == (4, old)


def test_a_stale_or_retried_write_changes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _barbarian_3())
    _set(table, story, ("stealth",), revision=1)
    after = reloaded(table, sheet)
    # The same request retried is stale (409 on the route), and so is a write
    # against a revision the player no longer holds.
    for strength in (("stealth",), ("perception",)):
        with pytest.raises(StaleRevisionError):
            _set(table, story, strength, revision=1)
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_primal_preference(
            table.factory,
            story,
            RpgPrimalPreferenceRequest(
                expected_sheet_revision=1, primal_strength=["perception"]
            ),
        )
    assert (caught.value.status_code, caught.value.error.error_code) == (
        409,
        "sheet_revision_stale",
    )
    # The stored preference again, at the current revision, writes nothing.
    _set(table, story, ("stealth",), revision=2)
    assert reloaded(table, sheet) == after


def test_no_edit_lands_mid_check_and_the_refusal_names_no_check(
    table: Table, srd_content: Seeder
) -> None:
    """While a roll or turn of the story is unresolved the edit is refused
    with the generic in-flight answer every sheet change gets, which says
    nothing about what is pending; once it resolves, the edit lands."""
    story, sheet = in_story(table, srd_content, old := _barbarian_3())
    with table.factory() as s, s.begin():
        sequence = add_unresolved_sequence(s, story, sheet)
    with pytest.raises(AffectedEventsPendingError) as caught:
        _set(table, story, ("stealth",), revision=1)
    assert str(caught.value) == (
        "finish the roll or turn in progress before changing the sheet"
    )
    assert reloaded(table, sheet) == (1, old)
    with table.factory() as s, s.begin():
        complete_sequence(s, sequence)
    _set(table, story, ("stealth",), revision=1)
    assert reloaded(table, sheet)[1].primal_strength_skills == (Skill.STEALTH,)


@pytest.mark.parametrize(
    ("state", "strength"),
    [
        pytest.param(_barbarian_3, ("athletics",), id="not-an-option-skill"),
        pytest.param(_barbarian_3, ("stealth", "stealth"), id="twice"),
        pytest.param(human_barbarian, ("stealth",), id="feature-not-gained"),
        pytest.param(human_barbarian, (), id="nothing-to-set"),
    ],
)
def test_a_preference_the_sheet_does_not_admit_writes_nothing(
    table: Table,
    srd_content: Seeder,
    state: Callable[[], Dnd5eCharacterState],
    strength: tuple[str, ...],
) -> None:
    story, sheet = in_story(table, srd_content, old := state())
    with pytest.raises(InvalidStateError) as caught:
        _set(table, story, strength, revision=1)
    assert caught.value.failures[0].path == "primal_strength_skills"
    assert reloaded(table, sheet) == (1, old)


def test_the_2b_validator_refuses_a_preference_the_sheet_cannot_hold() -> None:
    """Every write runs it, setup included."""
    index = real_index()
    assert validation.validate_character(index, _barbarian_3()) == ()
    for state, skill in (
        (_barbarian_3(), Skill.ATHLETICS),
        (human_barbarian(), Skill.STEALTH),
    ):
        stored = state.model_copy(update={"primal_strength_skills": (skill,)})
        (failure,) = validation.validate_character(index, stored)
        assert failure.path == "primal_strength_skills"
    with pytest.raises(ValueError, match="repeats"):
        Dnd5eCharacterState.model_validate(
            {"primal_strength_skills": ["stealth", "stealth"]}
        )


# ---------------------------------------------------------------------------
# Gaining the feature
# ---------------------------------------------------------------------------


def test_gaining_barbarian_3_sets_the_preference_through_the_seam(
    table: Table, srd_content: Seeder
) -> None:
    """Offered with the level, previewed with nothing written, confirmed and
    read again; the advanced event records the before and after; a retry is
    stale."""
    story, sheet = in_story(table, srd_content, old := human_barbarian(LACKS_SURVIVAL))
    (offer,) = [
        o
        for o in seam.read_sheet_view(table.factory, story).offers
        if o.class_record_key == BARBARIAN
    ]
    assert offer.primal_strength_options == [s.value for s in OPTION_SKILLS]

    def request(confirm: bool) -> RpgSheetAdvanceRequest:
        return RpgSheetAdvanceRequest(
            expected_sheet_revision=1,
            class_record_key=BARBARIAN,
            method="fixed",
            confirm=confirm,
            subclass=BERSERKER,
            primal_knowledge=SURVIVAL_PICK.primal_knowledge,
            primal_strength=["intimidation"],
        )

    preview = seam.run_sheet_advance(table.factory, story, request(False))
    assert preview.level_gain is not None
    assert preview.level_gain.primal_strength == ["intimidation"]
    assert preview.level_gain.grants[-1] == (
        "Hidden checks while raging made with Strength (Primal Knowledge): "
        "Intimidation"
    )
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_advance(table.factory, story, request(True))
    assert (done.level, done.primal_strength) == (3, ["intimidation"])
    state = reloaded(table, sheet)[1]
    assert state.primal_strength_skills == (Skill.INTIMIDATION,)
    ((kind, _, _, payload),) = events(table, story)
    assert kind == "advanced"
    assert payload["picks"]["primal_strength"] == ["intimidation"]
    assert payload["before"]["primal_strength_skills"] is None
    assert payload["after"]["primal_strength_skills"] == ["intimidation"]
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_advance(table.factory, story, request(True))
    assert caught.value.status_code == 409


def test_gaining_it_without_a_preference_leaves_it_unset(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, human_barbarian(LACKS_SURVIVAL))
    gain(table, story, picks=SURVIVAL_PICK)
    state = reloaded(table, sheet)[1]
    assert state.primal_strength_skills is None
    assert validation.primal_strength_options(real_index(), state) == OPTION_SKILLS


def test_a_preference_the_level_does_not_take_is_refused(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, old := human_barbarian(LACKS_SURVIVAL))
    for strength in (("athletics",), ("stealth", "stealth")):
        picks = advancement.LevelPicks(
            subclass=BERSERKER,
            primal_knowledge=SURVIVAL_PICK.primal_knowledge,
            primal_strength=strength,
        )
        assert "Choose Strength for hidden checks only with" in refused(
            table, story, picks=picks
        )
    # Barbarian 3 to 4 takes no Primal Knowledge choice.
    found = advancement.LevelChoices(subclasses=(BERSERKER,))
    assert advancement.picks_refusal(
        found, advancement.LevelPicks(subclass=BERSERKER, primal_strength=("stealth",))
    ) == ("This character has no Primal Knowledge hidden-check preference to set.")
    assert reloaded(table, sheet) == (1, old)


def test_a_player_rolled_level_keeps_its_preference_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    """``player_rolls``: stored with the d12 request, shown on it, not
    changeable while it is open, and gained with its result."""
    story, sheet = in_story(table, srd_content, human_barbarian(LACKS_SURVIVAL))
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    picks = advancement.LevelPicks(
        subclass=SURVIVAL_PICK.subclass,
        primal_knowledge=SURVIVAL_PICK.primal_knowledge,
        primal_strength=("perception",),
    )
    gain(table, story, "rolled", picks=picks)
    view = seam.read_sheet_view(table.factory, story)
    assert view.die_request is not None
    assert view.die_request.primal_strength == ["perception"]
    assert "cannot be changed now" in refused(
        table, story, method="rolled", roll=5, picks=SURVIVAL_PICK
    )
    done = gain(table, story, "rolled", roll=5)
    assert done.primal_strength == ("perception",)
    assert reloaded(table, sheet)[1].primal_strength_skills == (Skill.PERCEPTION,)
