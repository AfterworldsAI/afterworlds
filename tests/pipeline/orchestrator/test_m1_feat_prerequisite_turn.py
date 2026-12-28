"""CRD Issue 15d (#231) M1 AC2: Grappler's prerequisite, judged when the feat
was taken, on delivered Turns through the orchestrator and the real
adjudication pass on the selected release.

Every ability read validates every recorded increase, Grappler's +1 among
them, so a Strength check reads Grappler's entitlement.
* **Qualified.** A Soldier Wizard whose background +2 brought Dexterity to
  13 before Grappler: the check plays with Strength 10. Before this change
  it was refused, because only base scores were read.
* **Illegal.** 13 reached only by Grappler's own +1: refused before any die,
  nothing written.
* **Unestablished.** 13 reached only by another feat's increase, with no
  recorded order: refused before any die, nothing written. Shown, the
  refusal is named; hidden, only its kind.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.orchestrator import PipelineDisposition
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m1_open_increase_turn import (
    _check,
    _delivers,
    _rig,
)
from tests.pipeline.orchestrator.test_relentless_fall_turn import (
    _stored,
    rolled,  # noqa: F401 (the backend-dice fixture)
)
from tests.services.dnd5e_state.test_m1_feat_prerequisite_order import (
    _sage_wizard_8,
    own_only,
    qualified,
)

Build = Callable[[], Dnd5eCharacterState]


def test_grappler_qualified_by_the_background_increase_plays(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _delivers(session_factory, monkeypatch, qualified(), "strength")


@pytest.mark.parametrize(
    ("build", "named"),
    [
        pytest.param(own_only, "Its own increase cannot qualify it", id="illegal"),
        pytest.param(
            lambda: _sage_wizard_8(11),
            "the sheet records no order between that and feats.grappler",
            id="unestablished",
        ),
    ],
)
def test_an_unqualified_grappler_refuses_before_any_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    build: Build,
    named: str,
) -> None:
    rig, adjudication = _rig(session_factory, monkeypatch, build())
    try:
        before = _stored(rig).stored.revision
        told: dict[RollVisibility, str] = {}
        for visibility in (RollVisibility.SHOWN, RollVisibility.HIDDEN):
            adjudication.rolls = [_check("strength", visibility)]
            adjudication.raised.clear()
            result = rig.turn("I try it.")
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            told[visibility] = str(result.pipeline_error_summary)
            [exc] = adjudication.raised
            assert named in str(exc.__cause__ or exc)
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list == []
            assert _stored(rig).stored.revision == before
            assert spatial._audit_rows(rig) == []
        assert named in told[RollVisibility.SHOWN]
        assert named not in told[RollVisibility.HIDDEN]
    finally:
        rig.orch.close()
