"""#231 M1 playtest visibility (gaps.md 4): the Writer is handed the player
character's own damage on a shown roll (as rolled, as taken, the responses
applied, Hit Points before and after), on a delivered Turn and again when a
paused Turn resumes. A hidden roll hands it nothing of the kind."""

from __future__ import annotations

import json
from typing import Any

from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixtures)
    LUCK_AT_0,
    _breath_turn,
    _delivered,
    faces,
    opened,
)


def _summaries(result: Any) -> list[str]:
    return [
        v.player_facing_summary for v in result.rpg_adjudication_result.writer_views
    ]


def _breath_damage(world: Any, sequence_id: Any = None) -> dict[str, Any]:
    from tests.pipeline.orchestrator.test_reroll_turn import _audit, _records

    if sequence_id is None:
        rows = [json.loads(r.modifiers_json) for r in _audit(world)]
    else:
        rows = [json.loads(r["modifiers_json"]) for r in _records(world, sequence_id)]
    [effect] = [m for m in rows if m.get("operation") == "creature_save_effect"]
    [target] = effect["targets"]
    return dict(target["damage"])


def test_a_resumed_breath_tells_the_writer_the_characters_damage_and_hit_points(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened()  # a Halfling: Luck asks after the failed save
    world.adjudication.rolls = _breath_turn(world, "shown")
    faces[:] = [1, 20]
    before = world.state().hit_points.current
    _delivered(world.rig.turn("I brace."))
    ready = world.answer(LUCK_AT_0)
    resumed = _delivered(world.resume(ready.sequence_id))
    after = world.state().hit_points.current
    damage = _breath_damage(world, ready.sequence_id)
    assert damage["hit_points_before"] == before and after < before
    [line] = [s for s in _summaries(resumed) if "You took" in s]
    assert line.endswith(
        f"You took {damage['taken']} damage (rolled {damage['rolled']}). "
        f"Your Hit Points: {before} → {after}."
    ), line


def test_a_hidden_breath_tells_the_writer_no_damage_or_hit_points(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(species="human")  # no Luck to reroll the hidden save
    world.adjudication.rolls = _breath_turn(world, "hidden")
    faces[:] = [2]
    before = world.state().hit_points.current
    result = _delivered(world.rig.turn("I brace."))
    assert world.state().hit_points.current < before  # it did land
    told = " ".join(_summaries(result)).lower()
    for secret in ("took", "hit points", "rolled", str(before)):
        assert secret not in told, (secret, told)
