"""CRD Issue 15d (#231) M1 AC2: the play guard reads each open increase's
typed cap, on a delivered Turn through the orchestrator and the real
adjudication pass on the selected release.

At Constitution 20, an open Ability Score Improvement ("to a maximum of 20",
``feats.md``:65) cannot raise it, so a Constitution check plays. An open
Epic Boon ("to a maximum of 30") can, so the check is refused before any die,
naming the choice. Fixture: ``test_m1_open_increase_projection._con_20``.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.orchestrator import PipelineDisposition
from tests.pipeline.orchestrator.test_m1_open_increase_turn import _check, _rig
from tests.pipeline.orchestrator.test_relentless_fall_turn import (
    _stored,
    rolled,  # noqa: F401 (the backend-dice fixture)
)
from tests.pipeline.rpg.test_m1_open_increase_projection import ASI, BOON, _con_20


def _constitution() -> dict[str, Any]:
    check = _check("strength", RollVisibility.SHOWN)
    check.update(check_label="Constitution", ability="constitution")
    check.pop("skill")
    return check


@pytest.mark.parametrize(
    ("feat", "plays"),
    [
        pytest.param(ASI, True, id="improvement-capped"),
        pytest.param(BOON, False, id="boon-to-30"),
    ],
)
def test_a_constitution_check_reads_the_open_increases_cap(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, feat: str, plays: bool
) -> None:
    rig, adjudication = _rig(session_factory, monkeypatch, _con_20(feat))
    try:
        before = _stored(rig).stored.revision
        adjudication.rolls = [_constitution()]
        result = rig.turn("I hold my breath.")
        assert adjudication.dice is not None
        if plays:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            adjudication.dice.roll.assert_called_once_with("1d20")
        else:
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            summary = str(result.pipeline_error_summary)
            assert f"{BOON}/ability_score_increase" in summary
            assert "make the choice on the sheet first" in summary
            assert adjudication.dice.roll.call_args_list == []
            assert _stored(rig).stored.revision == before
    finally:
        rig.orch.close()
