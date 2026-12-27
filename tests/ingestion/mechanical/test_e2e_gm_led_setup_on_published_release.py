"""CRD Issue 15d (#231) M1 AC2: the scripted GM-led setup (``scripts/
e2e_gm_led.py``) asks for the Sage's background increase and records only
the stated pick, with Hit Points derived with it applied, and production
setup (``rpg_setup._judge`` through the setup turn and Accept) accepts it.

Source: ``character-creation.md`` (a background's Ability Scores: +2 to one
and +1 to another, or +1 to all three, of the three it lists). The turns go
through the product's setup turn route on a copy of the published-release
store; only the provider transport is doubled (``rpg_spine``).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state import store as character_store
from scripts.e2e_gm_led import compose, responder
from scripts.scripted_provider import Reply
from tests.api._spine import Spine
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    PACKAGE,
    g1_store,
)
from tests.ingestion.mechanical.test_crd21_rpg_spine import rpg_spine
from tests.ingestion.mechanical.test_crd21_rpg_startup import (
    _new_story,
    _ok,
    _op,
    _through_world,
    _view,
)
from tests.services.dnd5e_state.builders import SAGE, real_index
from tests.test_e2e_gm_led import _STATED

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

_INCREASE = "Background increase: +2 intelligence and +1 wisdom. "
_ASKED = "Cantrip:"  # the increase sits just before the cantrip in _STATED[2]
_WITHOUT = [s.replace(_INCREASE, "") for s in _STATED]


def _said(stated: list[str]) -> list[str]:
    return [s.removeprefix("Player: ") for s in stated]


def _gm(s: Spine, story: str, text: str) -> str:
    turn = s.turn(story, text)
    assert turn["disposition"] == "delivered", turn
    return str(turn["delivered_output"])


def _accept(s: Spine, story: str) -> Any:
    revision = _view(s, story)["candidate"]["revision"]
    return _op(s, story, "accept-character", {"expected_candidate_revision": revision})


def test_the_increase_is_asked_for_never_filled() -> None:
    """Unstated, or stated as something the Sage does not offer: asked
    again, listing the Sage's options; no proposal."""
    index = real_index()
    assert _INCREASE in _STATED[2] and _ASKED in _STATED[2]
    character, questions = compose(_WITHOUT, index)
    assert character is None
    assert questions == ["What is your background increase?"]
    for wrong in (
        "+2 strength and +1 wisdom",  # Strength is not a Sage score
        "+2 intelligence",  # half a pattern
        "+2 intelligence and +2 wisdom",  # not a pattern
        "the usual",
    ):
        stated = [*_WITHOUT, f"Player: Background increase: {wrong}."]
        character, questions = compose(stated, index)
        assert character is None and len(questions) == 1, wrong
        assert questions[0].startswith("For background increase, choose one of:")
        assert "+2 Intelligence and +1 Wisdom" in questions[0]
        assert "+1 Constitution and +1 Intelligence and +1 Wisdom" in questions[0]


def test_hit_points_are_derived_with_the_stated_increase() -> None:
    """+2 Constitution takes Con 13 to 15: the Wizard's level 1 maximum is
    6 + 2, not the 6 + 1 the base score would give."""
    index = real_index()
    stated = [
        *_WITHOUT,
        "Player: Background increase: +2 constitution and +1 intelligence.",
    ]
    character, questions = compose(stated, index)
    assert questions == [] and character is not None
    state = Dnd5eCharacterState.model_validate(character)
    assert state.ability_scores is not None
    assert state.ability_scores.constitution == 13  # the stated base
    assert {(a.ability, a.amount) for a in state.ability_adjustments or ()} == {
        (AbilityScore.CONSTITUTION, 2),
        (AbilityScore.INTELLIGENCE, 1),
    }
    assert {a.source.record_key for a in state.ability_adjustments or ()} == {SAGE}
    assert state.hit_points is not None and state.hit_points.maximum == 8


def test_production_setup_asks_then_accepts_the_stated_increase(
    rpg_spine: Spine,
) -> None:
    """Through the setup turn route: without the increase the scripted GM
    asks and no candidate is recorded; stated, the candidate has no problem
    and no "after setup" note for it, Accept stores exactly what was stated.
    Negative control: the same sheet without the increase, proposed, is
    refused by production setup naming the Sage's choice."""
    s = rpg_spine
    s.seed_hosted()
    story = _new_story(s)
    _through_world(s, story)
    _ok(_op(s, story, "rules-package", {"package_uuid": str(PACKAGE)}))
    index = real_index()
    s.provider.responders["rpg_setup_writer"] = responder(index)

    for text in _said(_WITHOUT):
        asked = _gm(s, story, text)
    assert "background increase" in asked
    assert _view(s, story)["candidate"] is None

    # Negative control (a queued reply comes before the responder): the
    # composed sheet with its increase stripped.
    full, _ = compose(_STATED, index)
    assert full is not None
    s.provider.push("rpg_setup_writer", _reply({**full, "ability_adjustments": []}))
    _gm(s, story, "Here it is without the increase.")
    problems = _view(s, story)["candidate"]["problems"]
    assert any(
        p.startswith("missing_state at ability_adjustments")
        and f"{SAGE}/ability_scores leaves the Sojourner to choose" in p
        for p in problems
    ), problems
    assert _accept(s, story).status_code == 422

    proposed = _gm(s, story, _said([_STATED[2]])[0])
    assert "background increase: +2 intelligence and +1 wisdom" in proposed
    candidate = _view(s, story)["candidate"]
    assert candidate["problems"] == [], candidate["problems"]
    assert not [n for n in candidate.get("notes", []) if SAGE in n]
    _ok(_accept(s, story))
    with s.session_factory() as session:
        sheet = rpg_setup._state(session, UUID(story)).character_sheet_id
        stored = character_store.get_character(session, sheet)
    assert stored is not None
    assert stored.state == Dnd5eCharacterState.model_validate(full)
    assert stored.state.hit_points is not None
    assert stored.state.hit_points.maximum == 7


def _reply(character: dict[str, Any]) -> Reply:
    return Reply(
        tool_input={
            "schema_version": 1,
            "gm_text": "Here is your character.",
            "result": {
                "kind": "character_proposal",
                "path": "gm_led",
                "character": character,
                "unresolved": [],
            },
        }
    )
