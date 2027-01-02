"""#231 M2 Vale transcript, on a delivered Turn: the hero's Deflect Attacks
covers the wolf's Bite, and the resumed Turn's Writer view tells the Bite's
rolled damage and the reduction, never "rolled 0". Hidden, nothing of it."""

from __future__ import annotations

import json
import re

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import hit_defense
from tests.pipeline.orchestrator import test_retaliation_turn as turn
from tests.pipeline.orchestrator.test_m2_hit_defense_turn import (  # noqa: F401
    _answer,
    _resume,
    monk,
    rolled,
)
from tests.pipeline.orchestrator.test_retaliation_turn import (  # noqa: F401
    _World,
    world,
)


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_deflected_bite_is_told_as_rolled_and_reduced(
    monk: None, world: _World, rolled: list[str], visibility: str  # noqa: F811
) -> None:
    bite = turn._bite(world, visibility)  # noqa: SLF001
    bite["hit_defense"] = {"sees_attacker": True, "redirect_within": []}
    world.adjudication.rolls = [
        turn._edge("begin_turn", world.wolf),  # noqa: SLF001
        bite,
        turn._edge("end_turn", world.wolf),  # noqa: SLF001
    ]
    before = world.hp()
    announce = world.rig.turn("The wolf lunges at me.")
    assert announce.disposition is PipelineDisposition.DELIVERED
    _, ready = _answer(world, f"take:{hit_defense.DEFLECT_ATTACKS}")
    resumed = _resume(world, ready.sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    assert world.hp() == before  # fully deflected: the mechanics unchanged
    told = json.dumps([turn._views(announce), turn._views(resumed)])  # noqa: SLF001
    assert "rolled 0" not in told, told
    found = re.search(
        r"You took 0 damage \(rolled (\d+); Deflect Attacks reduced it by (\d+) "
        r"to 0\)\.",
        told,
    )
    if visibility == "hidden":
        # The player's own question names their Reaction, no number; the
        # delivered views tell nothing of the hit.
        delivered = json.dumps(turn._views(resumed))  # noqa: SLF001
        assert found is None and "Deflect" not in delivered, delivered
        assert "You took" not in delivered and "The scene continues." in delivered
        return
    assert found is not None, told
    assert int(found[1]) == int(found[2]) > 0
