"""#231 M2 (bind lane shared-file need 1): what the Writer is told on a
delivered companion Turn. The GameMaster's completion of a bound
companion's sheet is narrated as no level gained, with no sheet detail; a
real ``companion_advance`` is still announced as a level."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services import companions
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_companion_advance_turn import (
    ReadingGameMaster,
    _advance,
    _offer,
    _rig,
)
from tests.services.dnd5e_state.test_companion_bind_parity import (
    DEFAULT,
    _legacy,
    _oska,
)
from tests.services.dnd5e_state.test_companion_bind_turn import _bind
from tests.services.dnd5e_state.test_companion_completion_turn import (
    _completing,
    _told,
)
from tests.services.dnd5e_state.test_companion_level_choices import _with_xp
from tests.services.dnd5e_state.test_experience_award_turn import playing, proposals

Seeder = Callable[..., None]
LEVEL = "A companion the GameMaster runs gains a level."
NO_LEVEL = "companion gains no level"


def test_a_completion_is_told_as_no_level(table: Table, srd_content: Seeder) -> None:
    story, _ = playing(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    _legacy(table, sheet, base_armor_class=None)
    r = _rig(table, story, ReadingGameMaster(decide=_completing(sheet)))
    try:
        result = r.turn()
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        told = _told(r)
    finally:
        r.orch.close()
    assert NO_LEVEL in told and "gains a level" not in told, told
    for private in ("Armor Class", "unarmored", "13", str(sheet), "Oska"):
        assert private not in told, told


def test_a_real_level_is_still_announced(table: Table, srd_content: Seeder) -> None:
    story, _ = playing(table, srd_content)
    gm = ReadingGameMaster(decide=lambda _: proposals(companion_bind=_bind()))
    r = _rig(table, story, gm)
    try:
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        with table.factory() as s:
            [sheet] = companions.open_companions(s, story)
        _with_xp(table, sheet, 300)

        def level_up(scene: dict[str, Any]) -> Any:
            offer = _offer(scene, sheet)
            assert offer is not None and "refusal" not in offer
            return proposals(companion_advance=_advance(sheet, offer))

        gm.decide = level_up
        result = r.turn()
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        told = _told(r)
    finally:
        r.orch.close()
    assert LEVEL in told and NO_LEVEL not in told, told
    assert str(sheet) not in told
