"""CRD Issue 15d (#231) — the preflight sees a Rage's turn-edge expiry.

A Rage created in the character's turn 3 ends at the end of its turn 5 (the
current one). A Turn that ends turn 5 and then reads the Rage (an elapsed
attestation, or a Primal Knowledge Strength check) must refuse before any
die, not roll the check before it and fail after. The preflight projects the
edge's real expiry on the coordination it read.
"""

from __future__ import annotations

import json

import pytest

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal, SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import (
    RAGE,
    _barbarian,
    _check,
    _Deciding,
    _rage,
    _turn,
)


def _end_turn(character: TurnCharacter) -> RollProposal:
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="end_turn",
        subject=SubjectRef(kind="character", subject_id=character.subject_id),
    )


@pytest.mark.parametrize(
    "last",
    [
        pytest.param(_rage(seconds=600), id="attest-the-expired-rage"),
        pytest.param(_check("stealth", "strength"), id="primal-knowledge-check"),
    ],
)
def test_a_read_of_the_rage_after_its_turn_edge_expiry_refuses_before_any_die(
    last: RollProposal,
) -> None:
    barbarian = _barbarian(raging=True, created=3, elapsed=599)
    dice = _Deciding("strength", 6, 14)
    with pytest.raises(AdjudicationRefusal):
        _turn(
            barbarian,
            _check("athletics", "strength"),
            _end_turn(barbarian),
            last,
            dice=dice,
            instance=5,
        )
    assert dice.rolled == [] and dice.asked == []


def test_the_check_before_the_edge_still_has_rage_and_the_edge_ends_it() -> None:
    barbarian = _barbarian(raging=True, created=3, elapsed=599)
    dice = _Deciding(None, 6, 14)
    result = _turn(
        barbarian,
        _check("athletics", "strength"),
        _end_turn(barbarian),
        dice=dice,
        instance=5,
    )
    check, edge = result.proposals
    assert dice.rolled == ["2d20kh1"]
    advantage = json.loads(check.modifiers_json)["advantage_sources"]
    assert f"{RAGE}/strength_advantage" in advantage
    [ended] = edge.sheet_effects
    assert ended.operation == "end_effect"
    assert json.loads(ended.value_json) == {"instance_id": "rage-1"}


def test_a_rage_from_this_turn_survives_its_end_for_a_later_read() -> None:
    """Created in turn 5, the Rage outlasts turn 5's end: the attestation
    after the edge is valid and ends it at 600 seconds."""
    barbarian = _barbarian(raging=True, created=5, elapsed=599)
    dice = _Deciding(None, 6, 14)
    result = _turn(
        barbarian,
        _check("athletics", "strength"),
        _end_turn(barbarian),
        _rage(seconds=600),
        dice=dice,
        instance=5,
    )
    _, edge, timed = result.proposals
    assert edge.sheet_effects == ()
    assert json.loads(timed.modifiers_json)["result"] == "ended"


def test_a_rage_entered_this_turn_is_previewed_with_the_turn_it_began_in() -> None:
    """Entered in the same Turn, the preview records the actual turn, so the
    end edge does not lapse it and a Primal Knowledge check after stands."""
    barbarian = _barbarian()
    dice = _Deciding("strength", 6, 14)
    result = _turn(
        barbarian,
        _rage(),
        _end_turn(barbarian),
        _check("stealth", "strength"),
        dice=dice,
        instance=5,
    )
    _, _, check = result.proposals
    assert dice.rolled == ["2d20kh1"]
    assert json.loads(check.modifiers_json)["ability"] == "strength"
