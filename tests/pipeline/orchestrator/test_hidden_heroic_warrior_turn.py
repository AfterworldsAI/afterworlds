"""#231 C24 -- a hidden ``begin_turn`` of a Champion 10 on a delivered Turn:
never asked, nothing paused, the standing preference set at acquisition
decides (absent: the free Heroic Inspiration is gained; ``decline``: not),
and the player-facing result names neither the feature nor a choice.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from tests.pipeline.orchestrator.test_champion_turn import (  # noqa: F401 (fixture)
    _champion,
    _into_my_turn,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _delivered,
    _edge,
    faces,
)


@pytest.mark.parametrize(
    ("preference", "held"), [(None, True), ("decline", False)], ids=["gain", "decline"]
)
def test_a_hidden_turn_start_follows_the_standing_preference_unasked(
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    preference: str | None,
    held: bool,
) -> None:
    build = _champion(10)
    world = opened(
        lambda index: build(index).model_copy(
            update={"heroic_warrior_hidden_turn": preference}
        )
    )
    faces[:] = [20, 20, 20]
    _into_my_turn(world)
    world.adjudication.rolls = [
        {**_edge("begin_turn", world.me), "visibility": "hidden"}
    ]
    result = _delivered(world.rig.turn("I steel myself."))
    assert world.sequences.current(world.rig.story_id) is None  # nothing pending
    assert world.state().heroic_inspiration is held
    told = json.dumps(
        [
            [
                v.model_dump(mode="json")
                for v in result.rpg_adjudication_result.writer_views
            ],
            str(result.delivered_output),
        ]
    ).lower()
    for secret in ("heroic", "inspiration", "warrior", "decline"):
        assert secret not in told, secret
