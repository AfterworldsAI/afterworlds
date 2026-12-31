"""#231 M2: a companion's choice answer stopped at the output limit.

The same Turn as ``test_companion_turn``'s attack (the companion's 1 offers
Halfling Luck, which the GameMaster is asked to choose), with the choice
answer reported cut off. The main ask has the 4096 cap and the choice ask
the earlier 512; the cut-off choice fails the Turn before the reroll, so
the wolf, the hero and the companion are untouched.
"""

from __future__ import annotations

from typing import Any

from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.caller import DECIDE_CHOICE_TOOL_NAME
from afterworlds.pipeline.rpg.config import (
    ADJUDICATION_CLARIFICATION_MAX_TOKENS,
    ADJUDICATION_MAX_TOKENS,
)
from tests.pipeline.orchestrator.test_companion_turn import (
    _as,
    _club_of,
    _companion,
    _companion_ref,
    _GameMaster,
    _provide,
    _sheet,
    _turn,
)
from tests.pipeline.orchestrator.test_reroll_turn import (
    _edge,
    faces,  # noqa: F401 - fixture
    opened,  # noqa: F401 - fixture
)


class _CutChoice(_GameMaster):
    def call(self, request: Any) -> Any:
        result = super().call(request)
        cut = request.forced_tool_name == DECIDE_CHOICE_TOOL_NAME
        return result.model_copy(update={"truncated": cut})


def test_a_cut_off_companion_choice_fails_the_turn_before_the_reroll(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_player=True)
    sheet = _companion(world)
    hero_before = world.adjudication.character().stored
    companion_before = _sheet(world, sheet)
    gm = _CutChoice(
        [
            _as(_edge("begin_turn", _companion_ref(sheet)), sheet),
            _club_of(world, sheet, sheet),
        ]
    )
    _provide(world, gm)
    faces[:] = [1, 18]
    wolf_before = world.wolf_hp()
    result = _turn(world)
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "cut off at the output limit" in (result.pipeline_error_summary or "")
    main, choice = gm.requests
    assert main.max_output_tokens == ADJUDICATION_MAX_TOKENS
    assert choice.forced_tool_name == DECIDE_CHOICE_TOOL_NAME
    assert choice.max_output_tokens == ADJUDICATION_CLARIFICATION_MAX_TOKENS
    assert world.wolf_hp() == wolf_before
    assert world.adjudication.character().stored.revision == hero_before.revision
    assert _sheet(world, sheet).revision == companion_before.revision
