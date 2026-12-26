"""CRD Issue 15d (#231 M1, AC6): a shown ``creature_move`` the planner
refuses names neither the creature's token nor its route when the party
doesn't see that creature, through the delivered Turn.

``RpgAdjudicationPassService.adjudicate`` withholds a hidden proposal's
refusal; a shown one's passes as it is. The GameMaster may show a move of a
creature the party can't see (a hidden token), and the planner's refusal
named its token and every square of its route from the true map. A seen
creature's refusal is unchanged; nothing is committed either way.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.mapper import fixture
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService
from tests.pipeline.orchestrator import test_creature_move_turn as yard
from tests.pipeline.orchestrator.test_encounter_movement import _kinds
from tests.pipeline.orchestrator.test_m1_move_disclosure_turn import _hide_goblin


@pytest.mark.parametrize("hidden", [True, False], ids=["unseen", "seen"])
def test_a_refused_creature_move_names_only_a_seen_creature(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, hidden: bool
) -> None:
    if hidden:
        _hide_goblin(monkeypatch)
    raised: list[AdjudicationRefusal] = []
    real = SpatialTurnService.creature_planner

    def spied(self: SpatialTurnService, base: Any) -> Any:
        planner = real(self, base)

        def plan(*args: Any, **kwargs: Any) -> Any:
            try:
                return planner(*args, **kwargs)
            except AdjudicationRefusal as exc:
                raised.append(exc)
                raise

        return plan

    monkeypatch.setattr(SpatialTurnService, "creature_planner", spied)
    rig, adjudication, goblin = yard._setup(session_factory)  # noqa: SLF001
    try:
        # A1 is beyond the goblin's Speed, so the planner refuses the route.
        adjudication.rolls = [yard._move(goblin, "A1")]  # noqa: SLF001
        before = rig.revisions()
        result = rig.turn("I wait.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rig.revisions() == before
        assert _kinds(rig) == ["start_encounter", "begin"]
        summary = result.pipeline_error_summary or ""
        [refused] = raised
        if hidden:
            for leak in (fixture.GOBLIN, str(goblin.subject_id), "A1", "route"):
                assert leak not in summary, (leak, summary)
            # The precise refusal stays the cause, for internal evidence.
            cause = refused.__cause__
            assert isinstance(cause, AdjudicationRefusal)
            assert fixture.GOBLIN in cause.detail and "A1" in cause.detail
        else:
            assert fixture.GOBLIN in summary and "A1" in summary, summary
            assert "is refused" in summary, summary
    finally:
        rig.orch.close()
