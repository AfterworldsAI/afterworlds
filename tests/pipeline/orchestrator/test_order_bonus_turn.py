"""CRD Issue 15d (#231): the Thaumaturge/Magician guard on a delivered Turn.

The orchestrator runs the real adjudication pass (provider stubbed to propose
a check of the order's own skill) for a level-1 Cleric or Druid. With
training the alternative role does not grant, the Turn fails typed before any
die and the Writer never runs; with the legal role grants it is delivered,
its record certified against the order.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.dnd5e_state import GrantSource, SpellAccess
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import certify_template
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_order_check_bonus import (
    UNGRANTED,
    WHO,
    _armor,
    _legal,
    _state,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import real_index


class _Pass:
    """The real adjudication pass, its provider stubbed to propose *skill*
    and its dice watched."""

    def __init__(self, skill: str) -> None:
        self.skill = skill
        self.dice: MagicMock | None = None

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.dice = MagicMock(wraps=dice)
        kw["provider"] = _FakeProvider(
            [
                {
                    "check_label": self.skill.title(),
                    "subsystem_tag": "lore",
                    "visibility": "shown",
                    "operation": "difficulty_check",
                    "ability": "intelligence",
                    "skill": self.skill,
                    "difficulty": "easy",
                }
            ]
        )
        service = RpgAdjudicationPassService(adapter=D20RulesSystemAdapter())
        return service.adjudicate(ctx, state, sheet, self.dice, **kw)


def _turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, role: str, state: Any
) -> tuple[Any, Any, _Pass]:
    character = srd_character(state)
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: character)
    adjudication = _Pass(WHO[role][3])
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        result = rig.turn("I recall what I was taught of this.")
    finally:
        rig.orch.close()
    return result, rig.seen, adjudication


@pytest.mark.parametrize("role", ["protector", "warden"])
def test_an_invalid_role_grant_fails_the_turn_before_any_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    cls, feature, _, _ = WHO[role]
    invalid = _state(cls, _armor(feature, role, UNGRANTED[role]))
    result, seen, adjudication = _turn(session_factory, monkeypatch, role, invalid)
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = result.pipeline_error_summary or ""
    assert f"{feature}/{role} does not grant" in summary
    assert adjudication.dice is not None
    adjudication.dice.roll.assert_not_called()
    assert result.rpg_adjudication_result is None
    assert seen.writes == 0


def test_an_off_list_thaumaturge_cantrip_fails_the_turn_before_any_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fire Bolt (Sorcerer, Wizard) cited as the Thaumaturge's extra cantrip
    "from the Cleric spell list": refused on the bound list before any die,
    nothing written."""
    cls, _, _, _ = WHO["protector"]
    access = SpellAccess(
        pool_id="thaumaturge-cantrip",
        spell_record_key="spells.fire_bolt",
        mode="cantrip_known",
        source=GrantSource(
            record_key="classes.cleric.divine_order", component_key="thaumaturge"
        ),
    )
    state = _state(cls)
    state = state.model_copy(
        update={"spell_access": (*(state.spell_access or ()), access)}
    )
    result, seen, adjudication = _turn(session_factory, monkeypatch, "protector", state)
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "not on the classes.cleric spell list" in (
        result.pipeline_error_summary or ""
    )
    assert adjudication.dice is not None
    adjudication.dice.roll.assert_not_called()
    assert result.rpg_adjudication_result is None
    assert seen.writes == 0


@pytest.mark.parametrize("role", ["protector", "warden"])
def test_a_legal_role_rolls_the_order_skill_on_a_delivered_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    _, feature, _, skill = WHO[role]
    result, seen, adjudication = _turn(session_factory, monkeypatch, role, _legal(role))
    assert result.disposition is PipelineDisposition.DELIVERED
    assert adjudication.dice is not None
    adjudication.dice.roll.assert_called_once_with("1d20")
    assert seen.writes == 1
    adj = result.rpg_adjudication_result
    assert adj is not None
    [record] = adj.proposals
    provenance = json.loads(record.modifiers_json)
    assert provenance["skill"] == skill
    assert not any("wisdom" in k for k in provenance["breakdown"])
    assert provenance["certificate"]["adapter_version"] == "15b-d20-29"
    assert provenance["authorities"] == {
        f"feature:{feature}": certify_template(real_index(), feature)
    }
