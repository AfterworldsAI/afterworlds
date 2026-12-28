"""CRD Issue 15d (#231 M1, AC6): a fall beside damage to the mover in one
Turn is refused before that damage's dice.

The Sojourner walks the mill yard's straight route into the hidden pit on E5
(10 ft: 1d6), and in the same Turn the GameMaster runs the wolf's turn: it
begins, Bites the Sojourner, ends. The fall's damage, Relentless Endurance
and death by the maximum are judged on the Hit Points the Turn read, so the
delivery refuses a fall beside any record that changes the mover's
(``orchestrator._with_fall``), but only after the Bite's dice. The pass now
refuses the Bite before them (``fell``). Out of combat the move triggers no
Opportunity Attack, so it resolves, its die rolled, before the GameMaster's
operations are proposed: that one die is drawn either way.

The real adjudication pass and the story's store (``test_reroll_turn``).
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _delivered,
    _World,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_spatial_turn import STRAIGHT

#: Through the hidden pit on E5.
INTO_THE_PIT = DrawnRoute(squares=STRAIGHT)


def _bite(world: _World) -> dict[str, Any]:
    return {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": reroll._ref(world.foe),  # noqa: SLF001
            "entry": "Bite",
            "target": reroll._ref(world.me),  # noqa: SLF001
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }


def _wolf_turn(world: _World, *between: dict[str, Any]) -> None:
    world.adjudication.rolls = [
        reroll._edge("begin_turn", world.foe),  # noqa: SLF001
        *between,
        reroll._edge("end_turn", world.foe),  # noqa: SLF001
    ]


def _hp(world: _World) -> int:
    return int(world.state().hit_points.current)


def test_a_bite_on_the_mover_after_its_fall_refuses_before_the_bites_dice(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(species=None)
    before, revisions = _hp(world), world.rig.revisions()
    _wolf_turn(world, _bite(world))
    refused = world.rig.turn("I walk over to the mill door.", INTO_THE_PIT)
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == ["1d6"]  # the fall's die alone; no Bite die
    assert _audit(world) == [] and world.rig.revisions() == revisions
    assert _hp(world) == before and world.wolf_hp() == 40
    summary = refused.pipeline_error_summary or ""
    assert "'The wolf bites' can change the Hit Points of the character whose move" in (
        summary
    ), summary
    assert str(world.me.subject_id) not in summary


def test_without_the_flag_the_delivery_refused_only_after_the_bites_dice(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Controlled negative: the pass not told the move fell. The Bite rolls,
    and the delivery's ``_with_fall`` refuses after its dice; still nothing
    is applied."""
    adjudicate = RpgAdjudicationPassService._adjudicate  # noqa: SLF001

    def unaware(self: Any, *a: Any, **kw: Any) -> Any:
        return adjudicate(self, *a, **{**kw, "fell": False})

    monkeypatch.setattr(RpgAdjudicationPassService, "_adjudicate", unaware)
    world = opened(species=None)
    before = _hp(world)
    _wolf_turn(world, _bite(world))
    refused = world.rig.turn("I walk over to the mill door.", INTO_THE_PIT)
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == ["1d6", "1d20", "1d6"]
    assert _audit(world) == [] and _hp(world) == before


def test_the_wolfs_turn_without_damage_to_the_mover_lands_the_fall(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Legal control: the same fall beside the wolf's turn edges alone."""
    world = opened(species=None)
    before = _hp(world)
    _wolf_turn(world)
    _delivered(world.rig.turn("I walk over to the mill door.", INTO_THE_PIT))
    assert world.drawn == ["1d6"]
    assert _hp(world) == before - 3  # every die other than a d20 shows 3


def test_the_same_bite_with_no_fall_is_delivered(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Legal control: no move, the Bite (1d6 + 2) lands."""
    world = opened(species=None)
    before = _hp(world)
    _wolf_turn(world, _bite(world))
    _delivered(world.rig.turn("I hold my ground."))
    assert world.drawn == ["1d20", "1d6"]
    assert _hp(world) == before - 5
