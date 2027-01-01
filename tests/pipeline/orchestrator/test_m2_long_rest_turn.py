"""#231 M2 AC3: a delivered Long Rest restores more than Hit Points.

Fills the open "no delivered Turn for restorations beyond Hit Points" on
``glossary.long_rest/benefits``. Delivered Turns through the orchestrator on
the selected C29 release, the sheet reloaded from the store each Turn
(``test_rage_turn._Spanning``, as production's resolver does). The stored
sheet is worn as a prior session left it: Hit Points down, temporary Hit
Points, a reduced maximum, spent Hit Point Dice, and a Strength reduced by a
Shadow's drain beside the build's own raises. One uninterrupted Long Rest
restores each and keeps the raises,
and the result is what a fresh read of the store returns; a repeated finish
is refused and changes nothing. Focused diagnostics only.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import AbilityAdjustment, GrantSource
from tests.pipeline.orchestrator.test_rage_turn import (
    _SLEPT,
    HOUR,
    _rest,
    _rest_story,
    _sequenced,
    _store,
)


def _drained(points: int) -> AbilityAdjustment:
    return AbilityAdjustment(
        ability="strength",  # type: ignore[arg-type]
        amount=-points,
        source=GrantSource(record_key="monsters.shadow.shadow"),
    )


def test_a_delivered_long_rest_restores_beyond_hit_points_and_survives_reload(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rest_story(session_factory, monkeypatch)
    _sequenced(story)
    try:
        fresh = story.stored()
        hp, pools = fresh.hit_points, fresh.hit_point_dice
        kept = tuple(fresh.ability_adjustments or ())
        assert any(a.amount > 0 for a in kept)  # the build's own raises
        _store(
            story,
            hit_points=hp.model_copy(
                update={"current": 5, "temporary": 3, "maximum_reduction": 4}
            ),
            hit_point_dice=(pools[0].model_copy(update={"expended": 2}), *pools[1:]),
            # A Shadow's Strength Drain, as a prior session left it.
            ability_adjustments=(*kept, _drained(2)),
        )
        story.turn(_rest("start", rest="long"))
        done = _rest(
            "finish",
            "rest-1.1",
            8 * HOUR,
            rest_options="decline",
            rest_activity=_SLEPT,
        )
        (record,) = story.turn(done).proposals
        provenance = json.loads(record.modifiers_json)
        assert provenance["restored"] == [
            "hit_point_maximum_reduction",
            "temporary_hp",
            "hit_point_dice",
            "ability_adjustments",
        ]
        stored = story.stored()  # a fresh read of the store
        after = stored.hit_points
        assert (after.current, after.temporary, after.maximum_reduction) == (
            hp.maximum,
            0,
            None,
        )
        assert all(p.expended == 0 for p in stored.hit_point_dice)
        assert tuple(stored.ability_adjustments) == kept  # the raise stays
        assert stored.rest_anchors.last_long_rest_marker == "rest-1"
        # Replayed, nothing is in progress: refused, and the sheet holds.
        assert "no rest in progress" in story.refused(done)
        assert story.stored() == stored
    finally:
        story.rig.orch.close()
