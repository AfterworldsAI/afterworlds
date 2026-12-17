"""#231 C24 -- a hidden drop to 0 of an Orc on a delivered Turn (a stored
wyrmling's hidden Acid Breath): never asked, nothing paused, the standing
preference set at setup decides (absent: the limited use is saved; ``use``:
it is spent, 1 Hit Point instead), and the player-facing result names neither
the trait nor a choice.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixtures)
    _breath_turn,
    _delivered,
    faces,
    opened,
)
from tests.pipeline.rpg.test_relentless_endurance_c24 import _used, c24
from tests.services.dnd5e_state.builders import legal_character


@pytest.mark.parametrize(
    ("preference", "hp", "used"), [(None, 0, 0), ("use", 1, 1)], ids=["saved", "use"]
)
def test_a_hidden_drop_follows_the_standing_preference_unasked(
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    preference: str | None,
    hp: int,
    used: int,
) -> None:
    index = c24()
    points = legal_character(index, "classes.wizard", 3).hit_points
    assert points is not None
    world = opened(
        index=index,
        species="orc",
        hit_points=points.model_copy(update={"current": 2}),
        relentless_endurance_hidden_drop=preference,
    )
    world.adjudication.rolls = _breath_turn(world, "hidden")
    faces[:] = [2]  # the save fails
    world.others[:] = [1] * 10  # small damage: dropped, not killed outright
    result = _delivered(world.rig.turn("I brace."))
    assert world.sequences.current(world.rig.story_id) is None  # nothing pending
    after = world.adjudication.character()
    assert after.stored.state.hit_points.current == hp  # type: ignore[union-attr]
    assert _used(after) == used
    told = json.dumps(
        [
            [
                v.model_dump(mode="json")
                for v in result.rpg_adjudication_result.writer_views
            ],
            str(result.delivered_output),
        ]
    ).lower()
    for secret in ("relentless", "endurance", "standing_preference"):
        assert secret not in told, secret
