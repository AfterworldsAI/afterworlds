"""CRD Issue 15d -- the player's recorded Only One Base AC decides an incoming
attack on a delivered Turn.

A Barbarian 3 with Dexterity +2 and Constitution +3 (``playing-the-game.md``
"Only One Base AC": 12 by the default calculation, 15 by Unarmored Defense) is
attacked by a Goblin Warrior whose Scimitar totals 14. The sheet is reloaded
from the store on every Turn, as production's resolver does
(``test_rage_turn._Spanning``), on the recorded, selected C19 and its typed
Unarmored Defense. With no choice recorded the
Turn fails closed before any die, shown or hidden (hidden, the player is told
the refusal's kind alone, #231 AC6); with the lower default
recorded the attack hits; changed between Turns to Unarmored Defense, the same
attack misses. Nothing asks the player at the attack. The sheet's own write
path (``rpg_sheet.set_base_armor_class``) is proved on a real binding in
``tests/services/dnd5e_state/test_base_armor_class_choice.py``; here the
choice is stored as it writes it.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg.models import AdjudicationPassError
from afterworlds.services.dnd5e_state import validation
from tests.pipeline.orchestrator import test_rage_turn as rage_turn
from tests.pipeline.orchestrator.test_rage_turn import _edge, _json, _store
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage_combat import _mod
from tests.pipeline.rpg.test_weapon_attacks import _creature


def _story(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> rage_turn._Spanning:
    """The Barbarian 3 at Dexterity +2, Constitution +3, as a sheet stored
    before the choice existed (``base_armor_class`` unrecorded)."""
    state = rage_turn._integrated()
    scores = state.ability_scores
    assert scores is not None
    state = state.model_copy(
        update={
            "ability_scores": scores.model_copy(
                update={"dexterity": 14, "constitution": 16}
            ),
            "base_armor_class": None,
        }
    )
    monkeypatch.setattr(rage_turn, "_integrated", lambda: state)
    story = rage_turn._Spanning(session_factory, monkeypatch)
    assert (
        _mod(story.rig.sheet, "dexterity"),
        _mod(story.rig.sheet, "constitution"),
    ) == (2, 3)
    return story


def _dice() -> MagicMock:
    """The attack's d20 shows 10 (10 + the Scimitar's +4 = 14); each damage
    die shows 2."""
    dice = MagicMock()

    def roll(expression: str) -> DiceResult:
        face = 10 if "d20" in expression else 2
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    dice.roll.side_effect = roll
    return dice


def _refused_with_cause(
    story: rage_turn._Spanning, *proposals: dict[str, Any]
) -> tuple[str, BaseException]:
    """A Turn that fails closed: what the player is told, and the refusal
    the backend holds (#231 AC6: a hidden Turn's withheld refusal is the
    told one's chained cause)."""
    raised: list[AdjudicationPassError] = []
    real = story.adjudication.adjudicate

    def spy(*args: Any, **kw: Any) -> Any:
        try:
            return real(*args, **kw)
        except AdjudicationPassError as exc:
            raised.append(exc)
            raise

    story.adjudication.adjudicate = spy  # type: ignore[method-assign]
    try:
        told = story.refused(*proposals)
    finally:
        del story.adjudication.adjudicate
    [exc] = raised
    return told, exc.__cause__ or exc


def _goblins_turn(
    story: rage_turn._Spanning, goblin: Any, **attack: Any
) -> tuple[Any, ...]:
    foe = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    slash = _json(_bite(goblin, story.rig.sheet, entry="Scimitar")) | attack
    return (_edge("begin_turn", foe), slash, _edge("end_turn", foe))


def test_the_recorded_choice_decides_an_incoming_attack_on_delivered_turns(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _story(session_factory, monkeypatch)
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    story.adjudication.creatures[str(goblin.subject_id)] = goblin
    hp = story.stored().hit_points.current
    try:
        # Unrecorded, shown or hidden: the Turn fails closed before any die,
        # and nothing is applied. No question is put to the player.
        told: dict[RollVisibility, str] = {}
        for visibility in (RollVisibility.SHOWN, RollVisibility.HIDDEN):
            story.adjudication.script = dice = _dice()
            summary, cause = _refused_with_cause(
                story, *_goblins_turn(story, goblin, visibility=visibility.value)
            )
            told[visibility] = summary
            assert "base_armor_class" in str(cause), cause
            assert dice.roll.call_args_list == []
            assert story.stored().hit_points.current == hp
            assert story.stored().base_armor_class is None
        # Shown, the player is told what to record. #231 AC6: hidden, only the
        # same refusal kind; the hidden attack and its cause stay backend-only.
        assert "base_armor_class" in told[RollVisibility.SHOWN]
        kind = told[RollVisibility.SHOWN].split("]", 1)[0] + "]"
        assert kind == "adjudication pass failed: [missing_state]"
        assert told[RollVisibility.HIDDEN].startswith(kind)
        for private in ("base_armor_class", "scimitar", "goblin", "armor"):
            assert private not in told[RollVisibility.HIDDEN].lower(), private
        # The player records the lower default (10 + Dexterity) between Turns.
        _store(story, base_armor_class=validation.base_armor_class_of("default"))
        story.adjudication.script = dice = _dice()
        [_, hit, _] = story.turn(*_goblins_turn(story, goblin)).proposals
        p = json.loads(hit.modifiers_json)
        assert (hit.total, p["target_ac"], p["hit"]) == (14, 12, True)
        assert story.stored().hit_points.current < hp
        assert dice.roll.call_args_list[0].args[0] == "1d20"
        # Changed between Turns to Unarmored Defense: the same attack misses.
        hurt = story.stored().hit_points.current
        _store(
            story, base_armor_class=validation.base_armor_class_of("unarmored_defense")
        )
        story.adjudication.script = _dice()
        [_, missed, _] = story.turn(*_goblins_turn(story, goblin)).proposals
        p = json.loads(missed.modifiers_json)
        assert (missed.total, p["target_ac"], p["hit"]) == (14, 15, False)
        assert story.stored().hit_points.current == hurt
    finally:
        story.rig.orch.close()
