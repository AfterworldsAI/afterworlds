"""Whose choice a decision is (#231 M2, A-41; ADR-015b 15b-39): the
sequence character is the hero whoever acts (K-04). The hero's own choice
pauses for the Sojourner; a classed companion's is the GameMaster's, asked
in the same adjudication with the engine's facts; any other character's
(an unregistered sheet's) fails closed. None is ever a Sojourner pending
interaction unless it is the hero's."""

from __future__ import annotations

from uuid import UUID

import pytest

from afterworlds.pipeline.rpg.caller import (
    ChoiceQuestion,
    parse_choice_decision,
)
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest
from afterworlds.pipeline.rpg.models import (
    GameMasterDecisionRequired,
    PlayerInputRequired,
    PreflightGapError,
)
from afterworlds.pipeline.rpg.steps import CHOICE, AcceptedDecision, SequenceDice

HERO = ("character", "6f1c0a52-5d0e-4c55-9a8e-1f6f0b1e2a01")
COMPANION = ("character", "9d2b7c4e-1f6f-4c55-8f7e-0b6a3c1e3f0e")
STRANGER = ("character", "1e2a016f-5d0e-4c55-9a8e-6f1c0a525d0e")


def _request(decider: tuple[str, str]) -> DecisionRequest:
    return DecisionRequest(
        decider=decider,
        prompt="Use Relentless Endurance?",
        options=(
            DecisionOption("use", "Use", ()),
            DecisionOption("no", "No", ()),
        ),
        source_refs=("srd:orc",),
    )


def _ask(dice: SequenceDice, decider: tuple[str, str]) -> str:
    with dice.operation(0, False):
        return dice.decide(_request(decider))


def _dice(**kw: object) -> SequenceDice:
    return SequenceDice(
        backend=object(),  # type: ignore[arg-type]
        sequence_id=UUID("0b6a3c1e-3f0e-4c1a-8f7e-5b9d2a7c4e11"),
        actor=HERO,
        player_rolls=False,
        gamemaster=True,
        **{"gamemaster_runs": frozenset({COMPANION}), **kw},  # type: ignore[arg-type]
    )


def test_the_heros_own_choice_pauses_for_the_sojourner() -> None:
    with pytest.raises(PlayerInputRequired) as paused:
        _ask(_dice(), HERO)
    assert paused.value.decision is not None
    assert paused.value.decision[0].chooser == "sojourner"


def test_a_companions_choice_is_asked_of_the_gamemaster_with_its_facts() -> None:
    with pytest.raises(GameMasterDecisionRequired) as asked:
        _ask(_dice(), COMPANION)
    snapshot = asked.value.decision[0]
    assert snapshot.chooser == "gamemaster"
    facts = asked.value.question
    assert facts is not None and facts["kind"] == CHOICE
    question = ChoiceQuestion.model_validate(facts)
    assert question.subject == {"kind": "character", "subject_id": COMPANION[1]}
    assert parse_choice_decision({"option_id": "use", "basis": "b"}, question) == "use"
    for bad in ({"option_id": "take", "basis": "b"}, {"option_id": "use"}):
        with pytest.raises(ValueError):
            parse_choice_decision(bad, question)
    # The GameMaster's answer is taken where it was asked, never re-asked.
    answered = _dice(accept=AcceptedDecision(snapshot, "use", 0, 0))
    assert _ask(answered, COMPANION) == "use"


def test_another_characters_choice_fails_closed_never_reaching_the_sojourner() -> None:
    with pytest.raises(PreflightGapError, match="does not direct"):
        _ask(_dice(), STRANGER)
    # A sequence that does not run the companion: its choice fails closed too.
    with pytest.raises(PreflightGapError, match="does not direct"):
        _ask(_dice(gamemaster_runs=frozenset()), COMPANION)


def test_the_restarted_run_keeps_the_companions() -> None:
    assert _dice().restarted(None).gamemaster_runs == {COMPANION}


@pytest.mark.parametrize("hidden", [False, True])
def test_a_companions_persistent_rage_at_initiative_is_the_gamemasters(
    hidden: bool,
) -> None:
    """A-14, A-41: the hero's encounter start rolls a companion Barbarian
    15's Initiative. Its Persistent Rage regain is asked with the companion
    as the decider (the GameMaster's, by the routing above), shown or
    hidden: a companion holds no standing preference. The regain lands on
    the companion's sheet; nothing is asked about the hero."""
    import json
    from dataclasses import replace

    from afterworlds.models.enums import RollVisibility
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.services.companions import treatment_of
    from tests.pipeline.rpg.test_encounters import _start
    from tests.pipeline.rpg.test_rage import (
        _barbarian,
        _Deciding,
        _rages,
        selected_index,
    )
    from tests.pipeline.rpg.test_relentless_persistent_rage import _wolf

    hero = _barbarian(level=3, index=selected_index())
    companion = replace(
        _barbarian(level=15, index=selected_index(), expended=2),
        zero_hit_point_treatment=treatment_of("character"),
    )
    wolf = _wolf()
    subjects = {
        ("creature", str(wolf.subject_id)): wolf,
        ("character", str(companion.subject_id)): companion,
    }
    proposal = _start([hero, companion, wolf])
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, hero, subjects)
    dice = _Deciding("regain_rage", 12)
    record = adapter.resolve_roll(proposal, hero, None, dice, False, subjects)
    assert [a.decider for a in dice.asked] == [("character", str(companion.subject_id))]
    theirs = json.loads(record.modifiers_json)["companion_persistent_rage"]
    assert theirs[str(companion.subject_id)]["result"] == "regained", theirs
    mine = [e for e in record.sheet_effects if e.subject_id == companion.subject_id]
    assert mine and not [
        e for e in record.sheet_effects if e.subject_id in (None, hero.subject_id)
    ]
    assert _rages(hero).expended == 0
