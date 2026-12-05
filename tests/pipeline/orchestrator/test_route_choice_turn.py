"""A move into a sketched area (issue #211, acceptance 8 and 15; ADR-015b
15b-47): refined on demand, or, after two refusals, settled on the coarse
facts or left to the Sojourner as "Path A or Path B".

The mill starts as a sketch. ``fixture.build(two_ways=True)`` adds a second
way in, the loading bay door on the line between H8 and I8, so the yard and
the mill are joined twice.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import (
    RefineArea,
    SetFeatureState,
    SetZone,
    Snapshot,
    Zone,
)
from afterworlds.mapper.updates import apply_all
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.route_choice import RouteChoice
from afterworlds.pipeline.rpg.spatial_turn import RouteRefused
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig, _Rig

_HIDDEN = (fixture.HIDDEN_PIT, fixture.LURKER, fixture.SECRET_DOOR)


def _refused(
    truth: Snapshot, update: RefineArea, seed: int
) -> tuple[None, None, tuple[str, ...]]:
    return None, None, ("too cramped", "too cramped")


def _rig(session_factory: Any, snapshot: Snapshot, **kw: Any) -> _Rig:
    return _make_rig(session_factory, snapshot, **kw)


@pytest.fixture()
def refused_two_ways(session_factory: Any) -> Any:
    r = _rig(session_factory, fixture.build(two_ways=True), refiner=_refused)
    yield r
    r.orch.close()


def test_a_move_into_the_sketch_refines_it_first(session_factory: Any) -> None:
    r = _rig(session_factory, fixture.build())
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        [staged] = scene.staged_first
        assert isinstance(staged, RefineArea) and staged.area == "mill"
        assert scene.before is not None
        assert scene.revision.revision == scene.before.revision + 1
        mill = scene.revision.snapshot.area("mill")
        assert mill is not None
        # The move ends across a way into the mill, now gridded.
        assert mill.contains(scene.intent.route[-1])
        assert scene.route_choice is None
    finally:
        r.orch.close()


def test_one_known_way_settles_the_move_on_coarse_facts(
    session_factory: Any,
) -> None:
    truth = apply_all(
        fixture.build(),
        [
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            )
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.route_choice is None
        assert scene.intent is not None and scene.intent.coarse_hop is not None
        hop = scene.intent.coarse_hop
        assert (hop.via, hop.area) == (fixture.MILL_DOOR, "mill")
        assert scene.staged_first == ()
    finally:
        r.orch.close()


def test_ways_that_end_differently_leave_the_route_to_the_sojourner(
    refused_two_ways: _Rig,
) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.intent is None
    choice = scene.route_choice
    assert choice is not None
    assert [(c.letter, c.option_id) for c in choice.candidates] == [
        ("A", "path_a"),
        ("B", "path_b"),
    ]
    assert {c.hop.via for c in choice.candidates} == {
        fixture.LOADING_BAY,
        fixture.MILL_DOOR,
    }
    assert choice.revision == scene.revision.revision
    # The choice was judged on the player view: nothing hidden in it.
    encoded = json.dumps(choice.as_json())
    assert not any(h in encoded for h in _HIDDEN)
    assert RouteChoice.from_json(choice.as_json()) == choice
    planner = scene.planner_text()
    assert "Path A" in planner and "has not happened" in planner


def test_ways_that_end_alike_settle_on_the_first(session_factory: Any) -> None:
    """Both ways open into the same zone; only the goblin's reach sets them
    apart. Disengaging, that difference is gone: the first way settles the
    move and nothing is asked."""
    truth = apply_all(
        fixture.build(two_ways=True),
        [SetFeatureState(base_revision=0, feature_id=fixture.MILL_DOOR, state="open")],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        asked = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert asked is not None and asked.route_choice is not None
        scene = r.spatial.prepare(r.story_id, "I disengage and head into the mill.")
        assert scene is not None and scene.route_choice is None
        assert scene.intent is not None and scene.intent.coarse_hop is not None
        assert scene.intent.coarse_hop.via == fixture.LOADING_BAY
        assert scene.intent.disengage
    finally:
        r.orch.close()


def test_two_shut_ways_still_differ(session_factory: Any) -> None:
    """A shut way stops the mover at it, so two shut ways end at two
    different ways: the Sojourner chooses."""
    truth = apply_all(
        fixture.build(two_ways=True),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.LOADING_BAY, state="locked"
            ),
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="locked"
            ),
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.route_choice is not None
        assert {c.hop.passable for c in scene.route_choice.candidates} == {False}
    finally:
        r.orch.close()


def test_a_chosen_route_resolves_through_its_way(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    choice = scene.route_choice
    path_b = choice.candidates[1]
    chosen = r.spatial.prepare_chosen(r.story_id, choice, "path_b")
    assert chosen.intent is not None
    assert chosen.intent.source == "chosen"
    assert chosen.intent.coarse_hop == path_b.hop
    assert chosen.intent.route == path_b.route


def test_an_answer_not_offered_is_refused(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    with pytest.raises(RouteRefused, match="not one offered"):
        r.spatial.prepare_chosen(r.story_id, scene.route_choice, "path_z")


def test_an_answer_on_a_map_that_moved_on_is_refused(
    refused_two_ways: _Rig,
) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    stale = RouteChoice(
        area=scene.route_choice.area,
        area_label=scene.route_choice.area_label,
        candidates=scene.route_choice.candidates,
        revision=scene.route_choice.revision + 1,
    )
    with pytest.raises(RouteRefused):
        r.spatial.prepare_chosen(r.story_id, stale, "path_a")


def test_the_candidates_start_on_the_mover(refused_two_ways: _Rig) -> None:
    r = refused_two_ways
    scene = r.spatial.prepare(r.story_id, "I head into the mill.")
    assert scene is not None and scene.route_choice is not None
    for c in scene.route_choice.candidates:
        assert coords.label(c.route[0]) == "B5"
        mill = scene.player.area("mill")
        assert mill is not None and mill.contains(c.hop.crossing)


# -- the whole Turn ----------------------------------------------------------


def _facts(r: _Rig) -> dict[str, Any]:
    [content] = [c for name, c in r.seen.writer if name == "rpg_movement"]
    return dict(json.loads(content))


def test_the_refinement_is_saved_ahead_of_the_move(session_factory: Any) -> None:
    truth = apply_all(
        fixture.build(),
        [SetFeatureState(base_revision=0, feature_id=fixture.MILL_DOOR, state="open")],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth)
    try:
        result = r.turn("I dash into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        revs = r.revisions()
        refine, move = revs[-2], revs[-1]
        assert [u.op for u in refine.updates] == ["refine_area"]
        assert refine.turn_id == move.turn_id == result.turn_id
        assert "move_token" in [u.op for u in move.updates]
        mill = move.snapshot.area("mill")
        hero = move.snapshot.token(fixture.HERO)
        assert mill is not None and mill.level == "gridded"
        assert hero is not None and hero.square is not None
        assert _facts(r)["status"] == "completed"
        assert mill.contains(hero.square)
    finally:
        r.orch.close()


def test_a_failed_turn_saves_no_refinement(session_factory: Any) -> None:
    r = _rig(session_factory, fixture.build())
    try:
        before = r.revisions()
        writer = r.orch._writer_service
        writer.raise_exc = RuntimeError("writer down")  # type: ignore[attr-defined]
        result = r.turn("I head into the mill.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert r.revisions() == before
    finally:
        r.orch.close()


def test_a_coarse_hop_lands_in_the_area(session_factory: Any) -> None:
    truth = apply_all(
        fixture.build(),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            ),
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        result = r.turn("I head into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        facts = _facts(r)
        assert facts["status"] == "completed"
        latest = r.revisions()[-1]
        assert latest.turn_id == result.turn_id
        [placed] = [
            p for p in latest.snapshot.coarse.placements if p.token_id == fixture.HERO
        ]
        assert placed.zone_id == fixture.MILL_FLOOR
        hero = latest.snapshot.token(fixture.HERO)
        assert hero is not None and hero.square is None
    finally:
        r.orch.close()


def test_a_shut_way_stops_the_coarse_hop_at_it(session_factory: Any) -> None:
    truth = apply_all(
        fixture.build(),
        [
            SetZone(
                base_revision=0,
                zone=Zone(zone_id=fixture.MILL_FLOOR, label="floor", area_id="mill"),
            )
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    r = _rig(session_factory, truth, refiner=_refused)
    try:
        result = r.turn("I head into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        facts = _facts(r)
        assert facts["status"] == "stopped"
        assert facts["final_position"] == "H5"
        latest = r.revisions()[-1]
        hero = latest.snapshot.token(fixture.HERO)
        assert hero is not None and coords.label(hero.square) == "H5"
    finally:
        r.orch.close()


def test_a_refused_move_still_saves_the_refinement(session_factory: Any) -> None:
    """Walking, the hero can't reach the mill this Turn: the move is refused
    and the hero stays, but the mill, drawn for it, is kept."""
    r = _rig(session_factory, fixture.build())
    try:
        result = r.turn("I head into the mill by way of E3.")
        assert result.disposition is PipelineDisposition.DELIVERED
        assert _facts(r)["status"] == "refused"
        latest = r.revisions()[-1]
        assert [u.op for u in latest.updates] == ["refine_area"]
        assert latest.turn_id == result.turn_id
    finally:
        r.orch.close()
