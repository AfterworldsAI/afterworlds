"""#231 M2 (#267): a Sojourner's flight certified in delivered Turns.

The flight play rig's Dragonborn (Draconic Flight standing, selected C29),
but its mover priced as production prices it (``spatial_turn.price_character``,
as ``api/pipeline_wiring`` wires it), not the rig's fixed profile. A changed
flight pin (``capability.FLIGHT_FINGERPRINT``) stands for a binding whose
flight authority differs from the certified one: the flight is refused by
name and moves nothing, a walk still walks, and neither staying up nor
falling is decided on it (the Turn is not delivered).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.mapper import fixture
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import capability
from afterworlds.pipeline.rpg.spatial_turn import (
    FLIGHT_UNCERTIFIED,
    Mover,
    price_character,
)
from tests.pipeline.orchestrator.test_flight_play_turn import (
    _aloft,
    _hero,
    _latest,
    dragonborn,  # noqa: F401 — the fixture
)
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig

CHANGED = "0" * 64


def _priced_as_production(r: _Rig) -> None:
    def resolve(story_id: Any, truth: object) -> Mover:
        priced = price_character(r.sheet)
        assert priced is not None
        profile, rules = priced
        return Mover(
            profile=dataclasses.replace(profile, token_id=fixture.HERO),
            rules=rules,
            roller=("character", str(r.sheet.sheet_id)),
        )

    r.spatial._mover_resolver = resolve


@pytest.fixture()
def rig(session_factory: Any, dragonborn: None) -> Any:  # noqa: F811
    r = _make_rig(session_factory)
    _priced_as_production(r)
    yield r
    r.orch.close()


def _refused_with(r: _Rig) -> list[str | None]:
    return [json.loads(c)["refused"] for n, c in r.seen.writer if n == "rpg_movement"]


def test_a_certified_flight_flies_on_the_production_profile(rig: _Rig) -> None:
    assert rig.turn("I fly 10 feet up.").disposition is PipelineDisposition.DELIVERED
    assert _hero(_latest(rig)) == ("B5", 10)


def test_a_changed_flight_authority_refuses_the_flight_and_walks_on(
    rig: _Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(capability, "FLIGHT_FINGERPRINT", CHANGED)
    before = len(rig.revisions())
    result = rig.turn("I fly 10 feet up.")
    assert result.disposition is PipelineDisposition.DELIVERED
    assert len(rig.revisions()) == before
    assert FLIGHT_UNCERTIFIED in _refused_with(rig)
    assert _hero(_latest(rig)) == ("B5", 0)
    # The walk rests on none of it.
    assert rig.turn("I walk to D5.").disposition is PipelineDisposition.DELIVERED
    assert _hero(_latest(rig)) == ("D5", 0)


def test_staying_up_is_not_decided_on_a_changed_flight_authority(
    rig: _Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert rig.turn("I fly 10 feet up.").disposition is PipelineDisposition.DELIVERED
    monkeypatch.setattr(capability, "FLIGHT_FINGERPRINT", CHANGED)
    before = len(rig.revisions())
    assert rig.turn("I wait.").disposition is PipelineDisposition.PIPELINE_ERROR
    assert len(rig.revisions()) == before
    assert _hero(_latest(rig)) == ("B5", 10)


def test_a_loss_of_flight_is_not_fallen_on_a_changed_flight_authority(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The R7 rig (no Fly Speed left, 20 ft up): certified, it falls
    (``test_flight_play_turn``); on a changed authority nothing is rolled or
    moved and the Turn is not delivered."""
    monkeypatch.setattr(capability, "FLIGHT_FINGERPRINT", CHANGED)
    r = _make_rig(session_factory, _aloft(20))
    try:
        before = len(r.revisions())
        assert r.turn("I wait.").disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(r.revisions()) == before
        assert _hero(_latest(r)) == ("B5", 20)
        assert not any("Fell" in c for _, c in r.seen.writer)
    finally:
        r.orch.close()
