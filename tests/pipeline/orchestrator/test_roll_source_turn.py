"""CRD Issue 15d (#231): a delivered Turn carries the certified source of the
proficiency its check used.

The orchestrator runs the real adjudication pass (provider stubbed to propose
an Intelligence (History) check) for the level-3 Wizard, proficient in History
by the Sage background; the delivered record names that background's digest.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.capability import certify_template
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_order_bonus_turn import _Pass
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import SAGE, real_index


def test_a_delivered_turn_carries_the_grant_source(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    character = srd_character()
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: character)
    adjudication = _Pass("history")
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        result = rig.turn("I recall what I was taught of this.")
    finally:
        rig.orch.close()
    assert result.disposition is PipelineDisposition.DELIVERED
    assert adjudication.dice is not None
    adjudication.dice.roll.assert_called_once_with("1d20")
    assert rig.seen.writes == 1
    adj = result.rpg_adjudication_result
    assert adj is not None
    [record] = adj.proposals
    provenance = json.loads(record.modifiers_json)
    assert "proficiency_bonus" in provenance["breakdown"]
    assert provenance["certificate"]["adapter_version"] == "15b-d20-11"
    assert provenance["authorities"] == {
        f"source:{SAGE}": certify_template(real_index(), SAGE)
    }
