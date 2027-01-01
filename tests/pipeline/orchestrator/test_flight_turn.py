"""#231 M2 flight (Owner decision B, 30 December 2026): the map's heights are
Claude Duet's (``afterworlds.flight/1``). A spoken flight is never walked as
if on flat ground: without a Fly Speed, or on a scene whose service binds no
flight geometry, it is refused by name. Here the straight line to E5 crosses
the rig's unspotted pit: walked, it would fall in. A bound flight is played
in ``test_flight_play_turn.py``.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.flight import CONTRACT, FLIGHT_WAITS, NO_FLY_SPEED
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_spatial_turn import BY_E3, _make_rig, _Rig


@pytest.fixture(params=[30, 0], ids=["unbound flier", "walker"])
def rig(session_factory: Any, request: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(
        spatial, "HERO", dataclasses.replace(spatial.HERO, fly_ft=request.param)
    )
    r = _make_rig(session_factory)
    if request.param:
        r.spatial.flight_geometry = None  # type: ignore[assignment]
    r.why = FLIGHT_WAITS if request.param else NO_FLY_SPEED  # type: ignore[attr-defined]
    yield r
    r.orch.close()


def test_spoken_flight_tells_the_planner_and_moves_nothing(rig: _Rig) -> None:
    before = rig.revisions()
    result = rig.turn("I fly over the pit to E5.")
    assert result.disposition is PipelineDisposition.DELIVERED
    assert rig.revisions() == before  # no step, no fall, no reveal
    assert any(rig.why in content for _, content in rig.seen.planner)  # type: ignore[attr-defined]


def test_a_drawn_route_with_flight_words_is_refused(rig: _Rig) -> None:
    before = rig.revisions()
    result = rig.turn("I fly there.", DrawnRoute(squares=BY_E3))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.why in (result.pipeline_error_summary or "")  # type: ignore[attr-defined]
    assert rig.revisions() == before


@pytest.mark.parametrize(
    "words",
    [
        "I take the Dash action and fly to E5.",
        "I use a Bonus Action to Dash and fly over the pit to E5.",
        "I disengage and fly away to E5.",
    ],
)
def test_a_refused_flight_has_no_move_to_pay_for(rig: _Rig, words: str) -> None:
    """Dash, a Bonus Action and movement are paid only from a move's intent
    (``service._move_paid``); a refused flight has none, so nothing is
    charged or offered."""
    scene = rig.spatial.prepare(rig.story_id, words)
    assert scene is not None and scene.intent is None and scene.route_choice is None
    assert scene.warnings == (rig.why,)  # type: ignore[attr-defined]


class _Recording(spatial._NoRolls):
    """Records what the Turn tells the adjudication pass."""

    def __init__(self) -> None:
        self.seen: list[dict[str, Any]] = []

    def adjudicate(self, *args: object, **kwargs: Any) -> Any:
        self.seen.append(kwargs)
        return super().adjudicate(*args, **kwargs)


class _Geometry:
    """A binding answering ``afterworlds.flight/1``'s shape (Duet's seam)."""

    contract = CONTRACT

    def position(self, snap: Any, token_id: str) -> Any:
        return None

    def surface_ft(self, snap: Any, square: Any) -> int | None:
        return 0

    def flight_steps(self, snap: Any, path: Any, footprint: int) -> Any:
        return ()


def test_the_pass_is_told_whether_the_map_binds_flight(session_factory: Any) -> None:
    """#231 M2: on a map scene the pass learns whether the scene's service
    binds flight geometry (Duet's ``MapFlight`` by default), so a Draconic
    Flight start is refused before it spends where none is
    (``species_traits.refuse_on_map``)."""
    pass_ = _Recording()
    r = _make_rig(session_factory, adjudication=pass_)
    try:
        r.turn("I wait.")
        assert pass_.seen and pass_.seen[-1]["map_flight"] is True
        r.spatial.flight_geometry = None  # type: ignore[assignment]
        r.turn("I wait.")
        assert pass_.seen[-1]["map_flight"] is False
        r.spatial.flight_geometry = _Geometry()  # type: ignore[assignment]
        r.turn("I wait.")
        assert pass_.seen[-1]["map_flight"] is True
    finally:
        r.orch.close()


@pytest.mark.parametrize(
    "words",
    [
        "I go.",
        "I take off my cloak and walk to the mill door.",
        "I let fly an arrow and go.",
        "The arrows fly across the yard as I run.",
    ],
)
def test_words_that_only_mention_flying_still_walk(rig: _Rig, words: str) -> None:
    result = rig.turn(words, DrawnRoute(squares=BY_E3))
    assert result.disposition is PipelineDisposition.DELIVERED
    assert len(rig.revisions()) > 1
