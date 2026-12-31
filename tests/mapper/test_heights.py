"""Heights on the map: surfaces, doorways, sharing a square, distance, sight
and what the player is shown of them (issue #211, flight)."""

from __future__ import annotations

import json
import random
from typing import Any

import pytest
from pydantic import ValidationError

from afterworlds.mapper import coords, flight, heights
from afterworlds.mapper.flight import MapFlight, Point, flight_steps
from afterworlds.mapper.geometry import (
    seen_squares,
    sight_between,
    sight_line,
    visible_squares,
)
from afterworlds.mapper.models import (
    AddFeature,
    AddLevel,
    Edge,
    Feature,
    Level,
    MoveToken,
    Pit,
    PlaceToken,
    SetCeiling,
    SetElevation,
    SetExtent,
    SetFeatureState,
    SetWallTop,
    Snapshot,
    SpatialUpdate,
    Token,
    door_lines,
    door_width_squares,
)
from afterworlds.mapper.updates import (
    AIRBORNE,
    UpdateRefused,
    apply_all,
    content_hash,
    footprint_free,
)
from afterworlds.mapper.views import player_snapshot, text_view
from tests.mapper.test_flight_contract import SIZE, ground, thing, token, with_pit


def do(snap: Snapshot, *updates: SpatialUpdate) -> Snapshot:
    return apply_all(snap, updates, current_revision=0, seed=1)


def refused(snap: Snapshot, *updates: SpatialUpdate) -> str:
    with pytest.raises(UpdateRefused) as caught:
        do(snap, *updates)
    return caught.value.reason


def put(snap: Snapshot, *tokens: Token, **more: Any) -> Snapshot:
    return snap.model_copy(update={"tokens": tokens, **more})


def wall(snap: Snapshot, *edges: Edge) -> Snapshot:
    up, across = [list(r) for r in snap.vwalls], [list(r) for r in snap.hwalls]
    for e in edges:
        if e.orient == "v":
            up[e.row][e.col] = "|"
        else:
            across[e.row][e.col] = "-"
    return snap.model_copy(
        update={
            "vwalls": tuple("".join(r) for r in up),
            "hwalls": tuple("".join(r) for r in across),
        }
    )


HERO = token("hero", "E5", 0, "party")
GOBLIN = token("goblin", "E6", 0, "hostile")
BALCONY = Level(
    level_id="balcony",
    kind="balcony",
    label="the balcony",
    squares=((4, 5), (4, 6)),
    height_ft=11,
    underside_ft=10,
)


def move(route: str, *z: int) -> MoveToken:
    from afterworlds.mapper import coords

    return MoveToken(
        base_revision=0,
        token_id="hero",
        route=tuple(coords.parse(s) for s in route.split()),
        z_ft=z or None,
    )


def lift(z: int | None, who: str = "hero") -> SetElevation:
    return SetElevation(base_revision=0, token_id=who, z_ft=z)


# -- the record ----------------------------------------------------------------


def test_an_unset_height_is_not_in_the_record() -> None:
    dumped = json.dumps(put(ground(), HERO).model_dump(mode="json"))
    for name in ("z_ft", "ceiling_ft", "open_above", "wall_tops", "underside_ft"):
        assert name not in dumped
    door = Feature(feature_id="d", kind="door", edge=Edge(orient="v", col=1, row=1))
    assert not {"width_ft", "height_ft", "bottom_ft", "top_ft"} & set(
        door.model_dump(mode="json")
    )


def test_a_creature_that_lands_leaves_the_record_as_it_was() -> None:
    before = put(ground(), HERO)
    aloft = do(before, lift(15))
    assert content_hash(aloft) != content_hash(before)
    assert content_hash(do(aloft, lift(None))) == content_hash(before)


@pytest.mark.parametrize(
    "bad",
    [
        lambda: Level(level_id="b", height_ft=5, underside_ft=5, squares=((0, 0),)),
        lambda: Feature(feature_id="b", kind="beam", bottom_ft=9, top_ft=9),
        lambda: Feature(feature_id="b", kind="table", height_ft=3),
        lambda: SetCeiling(base_revision=0, area_id="yard"),
        lambda: SetCeiling(
            base_revision=0, area_id="yard", ceiling_ft=9, open_above=True
        ),
        lambda: MoveToken(
            base_revision=0, token_id="h", route=((0, 0), (0, 1)), z_ft=(0,)
        ),
    ],
)
def test_heights_that_contradict_themselves_are_not_a_record(bad: Any) -> None:
    with pytest.raises(ValidationError):
        bad()


# -- moving through the air -----------------------------------------------------


def test_a_flying_move_ends_at_its_height() -> None:
    snap = do(put(ground(), HERO), move("E5 E6 E7", 0, 5, 10))
    assert MapFlight(snap).position("hero") == {
        "square": "E7",
        "z_ft": 10,
        "surface_ft": 0,
    }


def test_a_move_without_heights_never_lands_a_flier() -> None:
    aloft = do(put(ground(), HERO), lift(10))
    assert AIRBORNE in refused(aloft, move("E5 E6"))


def test_a_flying_step_rises_no_more_than_a_square() -> None:
    assert "rises" in refused(put(ground(), HERO), move("E5 E6", 0, 10))
    assert "isn't a step" not in refused(put(ground(), HERO), move("E5 E7", 0, 5))


def test_a_flight_must_start_where_the_creature_is() -> None:
    assert "not 5 ft up" in refused(put(ground(), HERO), move("E5 E6", 5, 5))


def test_a_flier_passes_over_and_stops_above_someone() -> None:
    snap = do(put(ground(), HERO, GOBLIN), move("E5 E6", 0, 5))
    assert snap.token("hero") == HERO.model_copy(update={"square": (4, 5), "z_ft": 5})
    assert "occupied" in refused(put(ground(), HERO, GOBLIN), move("E5 E6"))
    # Two abreast in one square of air still collide.
    bat = token("bat", "E6", 8, "hostile")
    assert "occupied" in refused(put(ground(), HERO, bat), move("E5 E6", 0, 5))


def test_someone_walks_beneath_a_flier_but_not_through_a_low_one() -> None:
    high = put(ground(), HERO, token("bat", "E6", 5, "hostile"))
    assert do(high, move("E5 E6")).token("hero").square == (4, 5)  # type: ignore[union-attr]
    low = put(ground(), HERO, token("bat", "E6", 3, "hostile"))
    assert "occupied" in refused(low, move("E5 E6"))


def test_a_large_creature_is_ten_feet_high() -> None:
    ogre = token("ogre", "E6", 0, "hostile", footprint=2)
    snap = put(ground(), token("hero", "E5", 5, "party"), ogre)
    assert "occupied" in refused(snap, move("E5 E6", 5, 5))
    above = put(ground(), token("hero", "E5", 10, "party"), ogre)
    assert do(above, move("E5 E6", 10, 10)).token("hero").z_ft == 10  # type: ignore[union-attr]


def test_a_ceiling_stops_a_climb_and_an_unknown_one_must_be_asked_first() -> None:
    room = put(ground(indoors=True, ceiling_ft=12), HERO)
    assert do(room, move("E5 E6", 0, 5)).token("hero").z_ft == 5  # type: ignore[union-attr]
    assert "height" in refused(room, lift(8))
    unsaid = put(ground(indoors=True), HERO)
    assert "isn't known" in refused(unsaid, move("E5 E6", 0, 5))
    told = do(unsaid, SetCeiling(base_revision=0, area_id="yard", ceiling_ft=20))
    assert do(told, move("E5 E6", 0, 5)).token("hero").z_ft == 5  # type: ignore[union-attr]
    roofless = do(unsaid, SetCeiling(base_revision=0, area_id="yard", open_above=True))
    assert do(roofless, lift(100)).token("hero").z_ft == 100  # type: ignore[union-attr]


def test_a_ceiling_can_not_be_lower_than_what_is_already_there() -> None:
    room = put(ground(indoors=True), token("bat", "E6", 20, "hostile"))
    low = SetCeiling(base_revision=0, area_id="yard", ceiling_ft=15)
    assert "higher than that ceiling" in refused(room, low)
    raised = put(ground(indoors=True), levels=(BALCONY,))
    assert "higher than that ceiling" in refused(
        raised, SetCeiling(base_revision=0, area_id="yard", ceiling_ft=11)
    )


def test_someone_over_a_pit_does_not_drop_into_it() -> None:
    rows = [list(r) for r in ground().terrain]
    rows[5][4] = "_"
    snap = put(
        ground(),
        HERO,
        pits=(Pit(pit_id="pit", squares=((4, 5),), depth_ft=10),),
        terrain=tuple("".join(r) for r in rows),
    )
    over = do(snap, move("E5 E6", 0, 0))
    assert MapFlight(over).position("hero") == {
        "square": "E6",
        "z_ft": 0,
        "surface_ft": -10,
    }
    assert do(over, lift(None)).token("hero").z_ft is None  # type: ignore[union-attr]


# -- balconies and beams ----------------------------------------------------------


def under_balcony() -> Snapshot:
    return put(ground(), HERO, levels=(BALCONY,))


def test_a_walker_goes_beneath_a_balcony_and_out_again() -> None:
    beneath = do(under_balcony(), move("E5 E6"))
    assert MapFlight(beneath).position("hero") == {
        "square": "E6",
        "z_ft": 0,
        "surface_ft": 0,
    }
    assert "beneath the balcony" in text_view(player_snapshot(beneath), label="x")
    out = do(beneath, move("E6 F6"))
    assert out.token("hero") == HERO.model_copy(update={"square": (5, 5)})


def test_a_balcony_is_climbed_onto_by_naming_its_height() -> None:
    top = do(under_balcony(), move("E5 E6", 0, 11))
    assert top.token("hero").z_ft is None  # type: ignore[union-attr]
    assert heights.z_of(top, top.token("hero")) == 11  # type: ignore[arg-type]


def test_a_balcony_too_low_to_stand_beneath_is_stepped_onto() -> None:
    low = BALCONY.model_copy(update={"height_ft": 4, "underside_ft": 3})
    snap = do(put(ground(), HERO, levels=(low,)), move("E5 E6"))
    assert heights.z_of(snap, snap.token("hero")) == 4  # type: ignore[arg-type]


def test_one_beneath_and_one_on_top_share_the_balconys_square() -> None:
    snap = put(
        ground(),
        HERO,
        token("goblin", "E6", 0, "hostile").model_copy(update={"z_ft": None}),
        levels=(BALCONY,),
    )
    after = do(snap, move("E5 E6"))
    assert [heights.z_of(after, t) for t in after.tokens] == [0, 11]


def test_nobody_flies_up_through_a_balcony() -> None:
    beneath = do(under_balcony(), move("E5 E6"))
    assert "something is in the way" in refused(beneath, lift(15)) or "height" in (
        refused(beneath, lift(15))
    )
    assert "height" in refused(beneath, move("E6 E6 E6", 0, 5, 10))


def test_a_balcony_with_no_known_underside_is_a_question_from_below() -> None:
    unsaid = BALCONY.model_copy(update={"underside_ft": None})
    snap = put(ground(), HERO, levels=(unsaid,))
    # On foot it is what it always was: a place to climb up to.
    assert heights.z_of(do(snap, move("E5 E6")), HERO) is not None
    step = flight_steps(snap, [Point((4, 4), 0), Point((4, 5), 5)])[0]
    assert step.headroom.kind == "unknown"
    assert step.wire()["missing"] == [{"fact": "underside", "thing": "balcony"}]
    told = do(snap, SetExtent(base_revision=0, thing_id="balcony", bottom_ft=10))
    step = flight_steps(told, [Point((4, 4), 0), Point((4, 5), 5)])[0]
    assert step.headroom.wire() == {"kind": "ceiling", "ceiling_ft": 10}


def test_raising_a_balcony_over_someone_leaves_them_on_the_floor() -> None:
    snap = put(ground(), GOBLIN)
    after = do(snap, AddLevel(base_revision=0, level=BALCONY))
    assert heights.z_of(after, after.tokens[0]) == 0
    dais = BALCONY.model_copy(
        update={"kind": "dais", "underside_ft": None, "height_ft": 3}
    )
    after = do(snap, AddLevel(base_revision=0, level=dais))
    assert heights.z_of(after, after.tokens[0]) == 3


def beam(bottom: int | None, top: Any = 11) -> Feature:
    return thing("beam", "E6", top).model_copy(update={"bottom_ft": bottom})


@pytest.mark.parametrize(
    ("z", "passes"), [(0, True), (4, True), (5, False), (10, False), (11, True)]
)
def test_a_beam_is_passed_under_and_over(z: int, passes: bool) -> None:
    snap = put(ground(), token("hero", "E5", z, "party"), features=(beam(9),))
    if passes:
        assert do(snap, move("E5 E6", z, z)).token("hero").square == (4, 5)  # type: ignore[union-attr]
    else:
        assert "in the way" in refused(snap, move("E5 E6", z, z))


def test_the_beam_in_the_step_record_has_an_underside() -> None:
    snap = put(ground(), features=(beam(9),))
    under = flight_steps(snap, [Point((4, 4), 0), Point((4, 5), 0)])[0]
    assert under.obstacle is None
    into = flight_steps(snap, [Point((4, 4), 5), Point((4, 5), 5)])[0]
    assert into.wire()["obstacle"] == {
        "feature_id": "beam",
        "top_ft": 11,
        "bottom_ft": 9,
    }


def test_the_gamemasters_answer_is_kept() -> None:
    """An unknown height is asked for once: saved, the map answers it."""
    snap = put(ground(), features=(thing("pillar", "E6", None),))
    path = [Point((4, 4), 10), Point((4, 5), 10)]
    step = flight_steps(snap, path)[0]
    assert step.wire()["obstacle"] == {"feature_id": "pillar", "top_ft": "unknown"}
    assert step.wire()["missing"] == [{"fact": "top", "thing": "pillar"}]
    told = do(snap, SetExtent(base_revision=0, thing_id="pillar", top_ft=8))
    step = flight_steps(told, path)[0]
    assert step.wire()["obstacle"] == {"feature_id": "pillar", "top_ft": 8}
    assert "missing" not in step.wire()


# -- walls and doors --------------------------------------------------------------

LINE = Edge(orient="v", col=5, row=4)


def door(**size: Any) -> Feature:
    return Feature(
        feature_id="door",
        kind="door",
        label="oak door",
        edge=LINE,
        state="open",
        **size,
    )


def doorway(**size: Any) -> Snapshot:
    return put(
        wall(ground(indoors=True, ceiling_ft=30), LINE),
        HERO,
        features=(door(**size),),
    )


def test_an_unsized_door_is_five_by_seven() -> None:
    """The Owner's default (Dec 30)."""
    snap = doorway()
    low = flight_steps(snap, [Point((4, 4), 2), Point((5, 4), 2)])[0]
    assert not low.wall_crossed
    assert low.wire()["door"] == {"feature_id": "door", "width_ft": 5, "height_ft": 7}
    high = flight_steps(snap, [Point((4, 4), 3), Point((5, 4), 3)])[0]
    assert high.wall_crossed and high.wall_blocks


def test_a_flier_can_not_go_through_the_wall_above_an_open_door() -> None:
    aloft = do(doorway(), lift(15))
    assert "wall" in refused(aloft, move("E5 F5", 15, 15))
    tall = do(doorway(height_ft=20), lift(15))
    assert do(tall, move("E5 F5", 15, 15)).token("hero").square == (5, 4)  # type: ignore[union-attr]


def test_climbing_while_crossing_needs_the_height_of_both_ends() -> None:
    assert "wall" in refused(doorway(), move("E5 F5", 0, 5))
    assert do(doorway(height_ft=10), move("E5 F5", 0, 5)).token("hero").z_ft == 5  # type: ignore[union-attr]


def test_a_shut_door_is_a_wall() -> None:
    shut = do(
        doorway(),
        SetFeatureState(base_revision=0, feature_id="door", state="closed"),
    )
    assert "wall" in refused(shut, move("E5 F5", 0, 0))


@pytest.mark.parametrize(
    ("feet", "squares"), [(None, 1), (3, 1), (5, 1), (7, 1), (8, 2), (10, 2), (15, 3)]
)
def test_a_doors_width_in_squares(feet: int | None, squares: int) -> None:
    assert door_width_squares(feet) == squares


def test_a_wide_door_opens_on_every_square_it_spans() -> None:
    lines = [LINE.along(i) for i in range(2)]
    snap = put(
        wall(ground(indoors=True, ceiling_ft=30), *lines),
        HERO,
        features=(door(width_ft=10),),
    )
    assert door_lines(snap.features[0]) == tuple(lines)
    assert do(snap, move("E5 F5")).token("hero").square == (5, 4)  # type: ignore[union-attr]
    second = do(snap, move("E5 E6"), move("E6 F6"))
    assert second.token("hero").square == (5, 5)  # type: ignore[union-attr]
    shut = do(snap, SetFeatureState(base_revision=0, feature_id="door", state="closed"))
    assert "wall" in refused(shut, move("E5 E6"), move("E6 F6"))


def test_a_beam_told_only_its_underside_stops_whoever_its_underside_is_in() -> None:
    beam = thing("beam", "F5", None).model_copy(update={"bottom_ft": 16})
    snap = put(ground(), HERO, features=(beam,))
    span = ((12, True), (16, True), (11, False), (17, None))
    for low, meets in span:
        assert heights.in_the_way(snap, beam, (5, 4), (low, low + 5)) is meets


def test_a_pillar_beneath_a_balcony_hides_no_one_on_top_of_it() -> None:
    """Of unknown height, it reaches no higher than what it stands under."""
    pillar = thing("pillar", "E6", None).model_copy(
        update={"blocks_sight": "full", "cover_geometry": "full"}
    )
    deck = BALCONY.model_copy(update={"squares": ((3, 5), (4, 5), (5, 5))})
    top = (token("hero", "D6", 0, "party"), token("g", "F6", 0, "hostile"))
    snap = put(ground(), *top, features=(pillar,), levels=(deck,))
    line = sight_between(snap, *top)
    assert line is not None
    assert (line.clear, line.obstruction, line.unknown) == (True, "none", ())
    assert seen_squares(snap, *top) == {(5, 5)}
    below = [t.model_copy(update={"z_ft": 0}) for t in top]
    under = put(snap, *below, features=(pillar,), levels=(deck,))
    line = sight_between(under, *below)
    assert line is not None
    assert (line.clear, line.obstruction) == (False, "full")
    assert seen_squares(under, *below) == frozenset()


def test_a_thing_beneath_two_balconies_ends_at_each() -> None:
    """Codex review of PR 267: beneath the low one it isn't as high as the
    other."""
    hedge = thing("hedge", "B1", None).model_copy(
        update={"squares": ((1, 0), (1, 1)), "blocks_sight": "full"}
    )
    low = BALCONY.model_copy(update={"squares": ((0, 0), (1, 0), (2, 0))})
    high = Level(
        level_id="high",
        kind="balcony",
        label="high",
        squares=((1, 1),),
        height_ft=20,
        underside_ft=19,
    )
    pair = (token("hero", "A1", 0, "party"), token("g", "C1", 0, "hostile"))
    snap = put(ground(), *pair, features=(hedge,), levels=(low, high))
    assert seen_squares(snap, *pair) == {(2, 0)}
    line = sight_between(snap, *pair)
    assert line is not None
    assert (line.clear, line.obstruction) == (True, "none")


def test_a_solid_dais_under_a_low_ceiling_is_no_place_to_stand() -> None:
    """Codex review of PR 267: only on the floor itself is it a crawl the
    rules or the story judge."""
    dais = Level(
        level_id="dais", kind="dais", label="dais", squares=((5, 4),), height_ft=5
    )
    for ceiling, fits in ((8, False), (10, True)):
        snap = put(ground(indoors=True, ceiling_ft=ceiling), HERO, levels=(dais,))
        assert heights.room_to_stand(snap, [(5, 4)], 5, 5) is fits
        if fits:
            assert do(snap, move("E5 F5", 0, 5)).token("hero").square == (5, 4)  # type: ignore[union-attr]
        else:
            assert "height" in refused(snap, move("E5 F5", 0, 5))
    crawl = put(ground(indoors=True, ceiling_ft=3), HERO)
    assert heights.room_to_stand(crawl, [(4, 4)], 0, 5)


def test_a_wall_beside_a_balcony_keeps_its_unknown_top() -> None:
    """How high the balcony is says nothing of the wall: a flight off it asks,
    a walk from the floor doesn't."""
    line = Edge(orient="v", col=5, row=4)
    deck = BALCONY.model_copy(update={"squares": ((4, 4),)})
    snap = wall(put(ground(), levels=(deck,)), line)
    for z_ft, blocks, asked in ((0, True, []), (10, None, ["v:5:4"])):
        [step] = flight_steps(snap, [Point((4, 4), z_ft), Point((5, 4), z_ft)])
        assert step.wall_blocks is blocks
        assert [m.thing for m in step.missing] == asked
    viewer, other = token("hero", "E5", 0, "party"), token("g", "F5", 10, "hostile")
    seen = sight_between(put(snap, viewer, other, levels=(deck,)), viewer, other)
    assert seen is not None
    assert "wall_top:v:5:4" in seen.unknown


def test_a_beam_above_a_balcony_keeps_its_unknown_top() -> None:
    """Codex review of PR 267: only what stands beneath the balcony ends
    there."""
    at = (4, 5)
    balcony = BALCONY.model_copy(update={"squares": (at,)})
    above = thing("beam", "E6", None).model_copy(update={"bottom_ft": 12})
    below = thing("crate", "E6", None)
    for feature, meets in ((above, None), (below, False)):
        snap = put(ground(), features=(feature,), levels=(balcony,))
        assert heights.in_the_way(snap, feature, at, (15, 20)) is meets
        [step] = flight_steps(snap, [Point((4, 4), 15), Point(at, 15)])
        asked = [m.thing for m in step.missing]
        assert asked == (["beam"] if meets is None else [])


def test_a_wide_creature_on_foot_meets_a_wall_with_any_of_its_squares() -> None:
    """Codex review of PR 267: every line its space crosses counts, up a step
    too, but for the wall beside a doorway it squeezes through."""
    ogre = token("hero", "E4", 0, "party", footprint=2)
    beyond = [Edge(orient="v", col=6, row=r) for r in (3, 4)]
    step_up = Level(
        level_id="step",
        kind="dais",
        label="step",
        squares=((6, 3), (6, 4)),
        height_ft=5,
    )
    for levels, z_ft in (((), (0, 0)), ((step_up,), (0, 5))):
        # The wall beyond its second row only: E5 and F5 to G5.
        half = put(wall(ground(indoors=True), beyond[1]), ogre, levels=levels)
        assert "wall" in refused(half, move("E4 F4", *z_ft))
        door_there = door().model_copy(update={"edge": beyond[0]})
        opened = put(
            wall(ground(indoors=True), *beyond),
            ogre,
            features=(door_there,),
            levels=levels,
        )
        assert do(opened, move("E4 F4", *z_ft)).token("hero").square == (5, 3)  # type: ignore[union-attr]


def test_widening_a_door_takes_the_wall_beside_it() -> None:
    snap = put(
        wall(ground(indoors=True), LINE.along(-1), LINE),
        features=(door(),),
    )
    wide = SetExtent(base_revision=0, thing_id="door", width_ft=10, height_ft=9)
    fitted = do(snap, wide).features[0]
    assert door_lines(fitted) == (LINE.along(-1), LINE)
    assert fitted.height_ft == 9
    alone = put(wall(ground(indoors=True), LINE), features=(door(),))
    assert "no room" in refused(alone, wide)


def test_a_low_wall_is_flown_over_and_an_outdoor_one_asked_about() -> None:
    yard = put(wall(ground(), LINE), token("hero", "E5", 10, "party"))
    path = [Point((4, 4), 10), Point((5, 4), 10)]
    step = flight_steps(yard, path)[0]
    assert step.wire()["wall_top_ft"] == "unknown"
    assert step.wire()["missing"] == [{"fact": "wall_top", "thing": "v:5:4"}]
    assert "isn't known" in refused(yard, move("E5 F5", 10, 10))
    told = do(yard, SetWallTop(base_revision=0, edges=(LINE,), top_ft=8))
    assert do(told, move("E5 F5", 10, 10)).token("hero").square == (5, 4)  # type: ignore[union-attr]
    assert "wall" in refused(do(told, lift(5)), move("E5 F5", 5, 5))


def test_a_corner_is_cut_only_below_the_walls_top() -> None:
    yard = do(
        wall(ground(), LINE), SetWallTop(base_revision=0, edges=(LINE,), top_ft=8)
    )
    low = flight_steps(yard, [Point((4, 4), 5), Point((5, 5), 5)])[0]
    assert low.corner_blocked
    over = flight_steps(yard, [Point((4, 4), 10), Point((5, 5), 10)])[0]
    assert not over.corner_blocked


# -- distance -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("z", "feet"), [(0, 5), (5, 5), (6, 6), (10, 10), (15, 15), (30, 30)]
)
def test_the_distance_to_someone_above_counts_the_height(z: int, feet: int) -> None:
    snap = put(ground(), token("hero", "E5", z, "party"), GOBLIN)
    assert heights.distance_between_ft(snap, *snap.tokens) == feet


def test_on_level_ground_it_is_the_grids_distance() -> None:
    ogre = token("ogre", "H8", 0, "hostile", footprint=2)
    snap = put(ground(), HERO, ogre)
    assert heights.distance_between_ft(snap, HERO, ogre) == 15
    assert heights.distance_between_ft(snap, ogre, HERO) == 15
    unplaced = ogre.model_copy(update={"square": None})
    assert heights.distance_between_ft(snap, HERO, unplaced) is None


def test_the_larger_of_across_and_up_decides() -> None:
    snap = put(ground(), HERO, token("bat", "E9", 10, "hostile"))
    assert heights.distance_between_ft(snap, *snap.tokens) == 20


# -- sight and cover ------------------------------------------------------------------


def test_a_flat_map_gives_the_flat_answers() -> None:
    snap = put(wall(ground(), LINE), HERO, token("goblin", "H5", 0, "hostile"))
    line = sight_between(snap, *snap.tokens)
    assert line is not None and not line.clear and line.unknown == ()


def walled(top: int | None, *tokens: Token) -> Snapshot:
    edges = tuple(Edge(orient="v", col=8, row=r) for r in range(SIZE))
    snap = put(wall(ground(), *edges), *tokens)
    if top is None:
        return snap
    return do(snap, SetWallTop(base_revision=0, edges=edges, top_ft=top))


def test_a_flier_sees_over_a_wall_that_a_walker_does_not() -> None:
    goblin = token("goblin", "L5", 0, "hostile")
    down = walled(8, HERO, goblin)
    assert not seen_squares(down, *down.tokens)
    assert (11, 4) not in visible_squares(down, (4, 4))
    up = walled(8, token("hero", "E5", 30, "party"), goblin)
    assert seen_squares(up, *up.tokens) == {(11, 4)}
    assert (11, 4) in visible_squares(up, (4, 4), viewer_ft=(30, 35))
    # Tight against the far side of the wall, it is still hidden.
    near = walled(8, token("hero", "A5", 10, "party"), token("g", "I5", 0, "hostile"))
    assert not seen_squares(near, *near.tokens)


def test_a_walls_end_hides_what_is_past_it_until_seen_over() -> None:
    """A line past the end of a wall is stopped there up to its top, as it
    is at a wall whose height nobody gave (Codex review of PR 267)."""
    edge = Edge(orient="v", col=1, row=0)
    goblin = token("goblin", "B2", 0, "hostile")
    flat = put(wall(ground(), edge), token("hero", "A1", 0, "party"), goblin)
    told = do(flat, SetWallTop(base_revision=0, edges=(edge,), top_ft=10))
    for snap in (flat, told):
        assert not seen_squares(snap, *snap.tokens)
        assert (1, 1) not in visible_squares(snap, (0, 0))
        line = sight_between(snap, *snap.tokens)
        assert line is not None and line.corners == 1
        assert "corner" in line.passes_through
    over = put(told, token("hero", "A1", 30, "party"), goblin)
    assert seen_squares(over, *over.tokens)
    assert (1, 1) in visible_squares(over, (0, 0), viewer_ft=(30, 35))
    line = sight_between(over, *over.tokens)
    assert line is not None and line.corners == 0 and line.clear


@pytest.mark.parametrize("seed", range(12))
def test_a_wall_told_to_be_high_hides_what_an_untold_one_does(seed: int) -> None:
    rng = random.Random(seed)
    size = 9
    lines = {
        Edge(orient=o, col=rng.randrange(1, size), row=rng.randrange(1, size))
        for o in ("v", "h")
        for _ in range(9)
    }
    edges = tuple(sorted(lines, key=lambda e: (e.orient, e.col, e.row)))
    here = (rng.randrange(size), rng.randrange(size))
    flat = wall(ground(), *edges)
    high = do(flat, SetWallTop(base_revision=0, edges=edges, top_ft=500))
    low = do(flat, SetWallTop(base_revision=0, edges=edges, top_ft=3))
    assert visible_squares(high, here) == visible_squares(flat, here)
    # Whoever is far above a low wall sees all of the ground.
    every = visible_squares(ground(), here)
    assert visible_squares(low, here, viewer_ft=(200, 205)) == every
    for square in sorted(every):
        a = sight_line(flat, here, square)
        b = sight_line(high, here, square)
        assert (a.clear, a.obstruction, a.corners) == (
            b.clear,
            b.obstruction,
            b.corners,
        )
        at = coords.label(square)
        pair = token("a", coords.label(here), 0, "party"), token("b", at, 0, "hostile")
        assert seen_squares(high, *pair) == seen_squares(flat, *pair)


def test_a_wall_of_unknown_height_blocks_and_says_so() -> None:
    goblin = token("goblin", "L5", 0, "hostile")
    line = sight_between(walled(None), token("hero", "E5", 30, "party"), goblin)
    assert line is not None and not line.clear
    assert line.unknown == ("wall_top:v:8:4",)
    snap = walled(None, token("hero", "E5", 30, "party"), goblin)
    text = text_view(snap, label="yard")
    assert "not settled: the height of a wall" in text


def test_a_low_wall_screens_part_of_someone_behind_it() -> None:
    snap = walled(3, HERO, token("goblin", "I5", 0, "hostile"))
    line = sight_between(snap, *snap.tokens)
    assert line is not None and line.clear
    assert line.screened == line.obstruction == "half"
    assert "wall" in line.passes_through


@pytest.mark.parametrize(
    ("top", "screens"), [(1, "none"), (3, "half"), (4, "three_quarters"), (9, "full")]
)
def test_a_thing_of_known_height_covers_what_it_screens(top: int, screens: str) -> None:
    """Not its whole cover for hiding part of someone (Codex review of PR
    267)."""
    pillar = thing("pillar", "F5", top).model_copy(
        update={"cover_geometry": "full", "blocks_sight": "full"}
    )
    snap = put(ground(), HERO, token("goblin", "G5", 0, "hostile"), features=(pillar,))
    line = sight_between(snap, *snap.tokens)
    assert line is not None
    assert (line.obstruction, line.screened) == (screens, screens)
    assert line.clear is (screens != "full")
    assert "feature:pillar" in line.passes_through or top == 1


def test_cover_on_the_ground_is_no_cover_from_above() -> None:
    barrels = thing("barrels", "E6", 4).model_copy(update={"cover_geometry": "half"})
    goblin = token("goblin", "E7", 0, "hostile")
    level = put(ground(), HERO, goblin, features=(barrels,))
    line = sight_between(level, *level.tokens)
    assert line is not None and line.obstruction == "half"
    above = put(ground(), token("hero", "E5", 25, "party"), goblin, features=(barrels,))
    line = sight_between(above, *above.tokens)
    assert line is not None and line.obstruction == "none"
    # With no height given, the cover stays and the map says what decides it.
    unsaid = above.model_copy(
        update={"features": (barrels.model_copy(update={"top_ft": None}),)}
    )
    line = sight_between(unsaid, *unsaid.tokens)
    assert line is not None
    assert line.obstruction == "half" and line.unknown == ("top:barrels",)


def test_a_creature_overhead_is_not_in_the_line_between_two_below() -> None:
    goblin = token("goblin", "E7", 0, "hostile")
    under = put(ground(), HERO, goblin, token("bat", "E6", 10, "neutral"))
    line = sight_between(under, HERO, goblin, ignore=("hero", "goblin"))
    assert line is not None and line.creatures == ()
    between = put(ground(), HERO, goblin, token("bat", "E6", 0, "neutral"))
    line = sight_between(between, HERO, goblin, ignore=("hero", "goblin"))
    assert line is not None and line.creatures == ("bat",)


def test_a_balcony_hides_who_is_on_it_from_who_is_beneath() -> None:
    wide = BALCONY.model_copy(
        update={"squares": tuple((c, r) for c in range(3, 9) for r in range(3, 9))}
    )
    snap = put(
        ground(),
        HERO.model_copy(update={"z_ft": 0}),
        token("goblin", "F5", 0, "hostile"),
        levels=(wide,),
    )
    assert heights.z_of(snap, snap.tokens[1]) == 11
    assert not seen_squares(snap, *snap.tokens)
    line = sight_between(snap, *snap.tokens)
    assert line is not None and not line.clear and line.obstruction == "full"
    # From out in the yard, someone at its edge is in view.
    out = put(snap, token("hero", "A5", 0, "party"), token("g", "D5", 0, "hostile"))
    assert seen_squares(out, *out.tokens)


def test_a_ledge_in_view_is_drawn_even_when_who_is_on_it_is_not_seen() -> None:
    ledge = Level(
        level_id="ledge",
        squares=tuple((c, r) for c in range(8, 12) for r in range(SIZE)),
        height_ft=15,
    )
    snap = put(ground(), HERO, token("goblin", "L5", 0, "hostile"), levels=(ledge,))
    seen = visible_squares(snap, (4, 4))
    assert (11, 4) in seen
    assert not seen_squares(snap, *snap.tokens)
    # Behind the ledge, the floor is out of sight from the floor.
    assert (13, 4) not in seen
    assert (15, 4) not in seen
    assert (15, 4) in visible_squares(snap, (4, 4), viewer_ft=(40, 45))


def test_a_lintel_screens_the_top_of_someone_tall() -> None:
    lines = tuple(Edge(orient="v", col=8, row=r) for r in range(SIZE))
    snap = put(
        wall(ground(indoors=True), *lines),
        HERO,
        token("ogre", "I5", 0, "hostile", footprint=2),
        features=(door().model_copy(update={"edge": Edge(orient="v", col=8, row=4)}),),
    )
    line = sight_between(snap, *snap.tokens)
    assert line is not None and line.clear
    assert "wall" in line.passes_through and line.screened == "none"
    low = do(snap, SetExtent(base_revision=0, thing_id="door", height_ft=5))
    line = sight_between(low, *low.tokens)
    assert line is not None and line.clear and line.screened == "half"


def test_someone_straight_above_is_in_plain_view() -> None:
    snap = put(ground(), HERO, token("bat", "E5", 20, "hostile"))
    assert seen_squares(snap, *snap.tokens) == {(4, 4)}
    line = sight_line(snap, (4, 4), (4, 4), target_ft=(20, 25))
    assert line.clear and line.distance_ft == 20


# -- what the player is shown ------------------------------------------------


def explored(snap: Snapshot) -> Snapshot:
    return snap.model_copy(update={"explored": tuple("1" * SIZE for _ in range(SIZE))})


def test_an_unseen_flier_and_its_height_are_not_in_the_player_view() -> None:
    hidden = token("bat", "E9", 10, "hostile").model_copy(update={"hidden": True})
    with_bat = player_snapshot(explored(put(ground(), HERO, hidden)))
    without = player_snapshot(explored(put(ground(), HERO)))
    assert with_bat == without


def test_a_ceiling_and_a_walls_height_wait_until_the_party_has_been_there() -> None:
    edge = Edge(orient="v", col=8, row=4)
    dark = do(
        wall(ground(indoors=True), edge),
        SetCeiling(base_revision=0, area_id="yard", ceiling_ft=40),
        SetWallTop(base_revision=0, edges=(edge,), top_ft=9),
    )
    unseen = player_snapshot(dark)
    assert unseen.areas[0].ceiling_ft is None and unseen.wall_tops == ()
    seen = player_snapshot(explored(dark))
    assert seen.areas[0].ceiling_ft == 40 and seen.wall_tops


def test_someone_hovering_at_floor_height_does_not_give_a_hidden_pit_away() -> None:
    rows = [list(r) for r in ground().terrain]
    rows[4][6] = "_"
    pit = Pit(pit_id="pit", squares=((6, 4),), depth_ft=20, hidden=True)
    goblin = token("goblin", "G5", 0, "hostile").model_copy(update={"z_ft": 0})
    truth = explored(
        put(ground(), HERO, goblin, pits=(pit,), terrain=tuple(map("".join, rows)))
    )
    plain = explored(put(ground(), HERO, goblin.model_copy(update={"z_ft": None})))
    assert player_snapshot(truth) == player_snapshot(plain)


@pytest.mark.parametrize("z", [-20, -15, -5])
def test_someone_down_in_a_hidden_pit_does_not_give_it_away(z: int) -> None:
    """On its floor or in the air inside it."""
    base = with_pit(ground(), "F5", 20, "pit", True)
    lurker = token("goblin", "F5", 0, "hostile").model_copy(update={"z_ft": z})
    truth = explored(put(base, HERO, lurker))
    assert player_snapshot(truth) == player_snapshot(explored(put(base, HERO)))


def test_the_floor_beneath_a_balcony_is_seen_through_a_doorway() -> None:
    """As it is with no balcony there; its top, above the door, is not."""
    snap = put(doorway(), HERO)
    loft = Level(
        level_id="loft",
        kind="balcony",
        label="loft",
        squares=tuple((c, r) for c in (6, 7) for r in range(SIZE)),
        height_ft=10,
        underside_ft=9,
    )
    under = visible_squares(put(snap, HERO, levels=(loft,)), (4, 4))
    assert {(6, 4), (7, 4), (8, 4)} <= visible_squares(snap, (4, 4))
    assert {(6, 4), (7, 4), (8, 4)} <= under


@pytest.mark.parametrize("top", [5, 50])
def test_rock_past_a_wall_of_known_height_is_seen_only_over_it(top: int) -> None:
    rows = [list(r) for r in ground().terrain]
    rows[4][10] = "#"
    for seen, height in ((False, 0), (top == 5, 30)):
        snap = walled(top, token("hero", "E5", height, "party"))
        snap = snap.model_copy(update={"terrain": tuple(map("".join, rows))})
        eyes = (height, height + 5)
        assert ((10, 4) in visible_squares(snap, (4, 4), viewer_ft=eyes)) is seen


def test_a_pillar_told_to_be_tall_is_seen_wherever_an_untold_one_is() -> None:
    line = Edge(orient="h", col=1, row=1)
    for top in (None, 500):
        pillar = Feature(
            feature_id="p",
            kind="pillar",
            squares=((0, 0),),
            blocks_step=True,
            blocks_sight="full",
            top_ft=top,
        )
        snap = put(wall(ground(), line), features=(pillar,))
        assert (0, 0) in visible_squares(snap, (2, 3))
        assert (0, 0) in visible_squares(snap, (4, 1))


def test_nothing_is_over_an_open_gate_taller_than_its_wall() -> None:
    """A 7-ft gate in a 5-ft wall."""
    gate = doorway()
    [door] = gate.features
    assert door.edge is not None
    low = do(gate, SetWallTop(base_revision=0, edges=(door.edge,), top_ft=5))
    through = [Point(s, 3) for s in door.edge.sides()]
    [step] = flight_steps(low, through)
    assert step.wall_blocks is False and step.door == door
    a, b = (coords.label(s) for s in door.edge.sides())
    pair = token("hero", a, 10, "party"), token("goblin", b, 0, "hostile")
    line = sight_between(put(low, *pair), *pair)
    assert line is not None and line.obstruction == "none"


def test_the_scene_in_words_tells_heights() -> None:
    snap = explored(
        put(
            ground(),
            HERO,
            token("bat", "E9", 15, "hostile"),
            features=(
                beam(9).model_copy(update={"label": "roof beam"}),
                door(width_ft=3, height_ft=6).model_copy(update={"state": "closed"}),
            ),
        )
    )
    text = text_view(player_snapshot(snap), label="yard")
    assert "hostile bat (creature:bat) at E9, in the air, 15 ft up" in text
    assert "hero to bat: 20 ft" in text
    assert "roof beam at E6, 9 ft up" in text
    assert "oak door: closed, by E5, 3 ft wide and 6 ft high" in text


def test_placing_a_token_checks_the_height_it_is_placed_at() -> None:
    snap = put(ground(), GOBLIN)
    bat = token("bat", "E6", 10, "neutral")
    assert do(snap, PlaceToken(base_revision=0, token=bat)).token("bat") == bat
    standing = token("rat", "E6", 0, "neutral")
    assert "occupied" in refused(snap, PlaceToken(base_revision=0, token=standing))
    assert footprint_free(snap, HERO, (4, 5), z_ft=5) is None


def test_a_shut_door_is_in_the_way_as_high_as_its_opening() -> None:
    shut = Feature(
        feature_id="gate",
        kind="door",
        edge=Edge(orient="v", col=5, row=4),
        state="closed",
        height_ft=12,
    )
    snap = put(ground(), token("hero", "E5", 0, "party"), features=(shut,))
    for z, blocks in ((1, True), (11, True), (12, None)):
        [step] = flight_steps(snap, (Point((4, 4), z), Point((5, 4), z)))
        assert step.wall_blocks is blocks


# -- an answer is saved, so it is asked once -----------------------------------


def _asked(snap: Snapshot, *path: tuple[str, int]) -> tuple[heights.Missing, ...]:
    points = [Point(coords.parse(s), z) for s, z in path]
    return tuple(m for step in flight_steps(snap, points) for m in step.missing)


@pytest.mark.parametrize(
    ("z", "bottom", "top", "ends"),
    [
        (9, 8, 10, 10),  # nearest above it
        (4, 8, 10, 3),  # nearest beneath it
        (4, 4, 10, 10),  # no space beneath: the floor is a foot too low
        (15, 8, 10, 15),  # clear of it already
    ],
)
def test_what_the_story_adds_where_someone_flies_is_flown_round(
    z: int, bottom: int, top: int, ends: int
) -> None:
    snap = put(ground(), token("bat", "E6", z, "neutral"))
    after = do(snap, AddFeature(base_revision=0, feature=beam(bottom, top)))
    assert after.tokens[0].z_ft == ends
    # The same for a beam already there whose height is told later.
    untold = put(snap, *snap.tokens, features=(beam(30, 31),))
    size = SetExtent(base_revision=0, thing_id="beam", bottom_ft=bottom, top_ft=top)
    assert do(untold, size).tokens[0].z_ft == ends


def test_a_change_that_leaves_someone_no_height_is_refused() -> None:
    """A balcony told to be 4 ft over the floor, with 2 ft above it and
    someone beneath (Codex review of PR 267)."""
    deck = Level(
        level_id="deck",
        kind="balcony",
        squares=(coords.parse("C3"),),
        height_ft=10,
        underside_ft=9,
    )
    under = token("hero", "C3", 0, "party").model_copy(update={"z_ft": 0})
    yard = put(ground(indoors=True), under, levels=(deck,))
    lower = SetExtent(base_revision=0, thing_id="deck", bottom_ft=4)
    tight = do(yard, SetCeiling(base_revision=0, area_id="yard", ceiling_ft=12))
    assert "no height to stand" in refused(tight, lower)
    roomy = do(yard, SetCeiling(base_revision=0, area_id="yard", ceiling_ft=15))
    done = do(roomy, lower)
    assert heights.z_of(done, done.tokens[0]) == 10


def test_steps_on_foot_in_an_unjudged_flight_are_checked_too() -> None:
    """A walk before take-off or after landing, unless whoever judged it
    already did."""
    crate = thing("crate", "F6", 3)
    snap = put(ground(), HERO, features=(crate,))
    corner = put(wall(ground(), LINE), HERO)
    for truth, route in ((snap, "E5 F6"), (corner, "E5 F6")):
        assert refused(truth, move(route, 0, 0))
        judged = move(route, 0, 0).model_copy(update={"judged": True})
        assert do(truth, judged)


def test_no_one_is_placed_where_there_is_no_height_to_stand() -> None:
    deck = Level(
        level_id="deck",
        kind="balcony",
        squares=(coords.parse("C3"),),
        height_ft=10,
        underside_ft=9,
    )
    yard = put(ground(indoors=True), levels=(deck,))
    low = do(yard, SetCeiling(base_revision=0, area_id="yard", ceiling_ft=12))
    bat = PlaceToken(base_revision=0, token=token("bat", "C3", 0, "neutral"))
    assert "there isn't the height" in refused(low, bat)
    under = bat.token.model_copy(update={"z_ft": 0})
    assert do(low, PlaceToken(base_revision=0, token=under)).tokens == (under,)
    assert do(yard, bat).tokens == (bat.token,)


def test_a_beam_told_to_be_lower_waits_for_who_stands_there() -> None:
    """Codex review of PR 267."""
    hero = token("hero", "E6", 0, "party")
    snap = put(ground(), hero, features=(beam(8, 10),))

    def lower(bottom: int) -> SetExtent:
        return SetExtent(base_revision=0, thing_id="beam", bottom_ft=bottom)

    assert "no height to stand" in refused(snap, lower(4))
    assert do(snap, lower(5)).tokens == (hero,)
    # Someone it already hung through doesn't hold up what is told next.
    inside = put(snap, hero, features=(beam(4, 10),))
    assert do(inside, lower(3)).tokens == (hero,)


def test_a_low_ceiling_told_of_leaves_no_one_through_it() -> None:
    """Whoever stood on the balcony is beneath it, or the ceiling waits."""
    deck = Level(
        level_id="deck",
        kind="balcony",
        squares=(coords.parse("C3"),),
        height_ft=10,
        underside_ft=9,
    )
    yard = put(ground(indoors=True), token("hero", "C3", 0, "party"), levels=(deck,))
    low = SetCeiling(base_revision=0, area_id="yard", ceiling_ft=12)
    after = do(yard, low)
    assert heights.z_of(after, after.tokens[0]) == 0
    no_room = yard.model_copy(
        update={"levels": (deck.model_copy(update={"underside_ft": 4}),)}
    )
    assert "no height to stand" in refused(no_room, low)


def test_a_balcony_told_of_where_someone_flies_is_flown_round() -> None:
    snap = put(ground(), token("bat", "C3", 7, "neutral"))
    deck = Level(
        level_id="deck",
        kind="balcony",
        squares=(coords.parse("C3"),),
        height_ft=10,
        underside_ft=9,
    )
    after = do(snap, AddLevel(base_revision=0, level=deck))
    # On top, 3 ft up, or beneath it, 3 ft down: the lower of two as near.
    assert after.tokens[0].z_ft == 4


def test_no_one_is_lowered_into_a_beam() -> None:
    """Down is checked as up is; the story may land someone past a beam, not
    in it (Codex review of PR 267)."""
    snap = put(ground(), token("bat", "E6", 15, "neutral"), features=(beam(8, 10),))

    def down(z: int, *, judged: bool) -> SetElevation:
        return SetElevation(base_revision=0, token_id="bat", z_ft=z, judged=judged)

    for judged in (True, False):
        assert "in the way" in refused(snap, down(6, judged=judged))
        assert do(snap, down(10, judged=judged)).tokens[0].z_ft == 10
    assert "in the way" in refused(snap, down(0, judged=False))
    assert do(snap, down(0, judged=True)).tokens[0].z_ft is None


def test_each_answer_is_saved_and_not_asked_again() -> None:
    balcony = BALCONY.model_copy(update={"underside_ft": None})
    snap = put(
        ground(indoors=True),
        token("hero", "D5", 0, "party"),
        features=(thing("crate", "E8", None),),
        levels=(balcony,),
    )
    path = (("D8", 5), ("E8", 5))
    asked = _asked(snap, *path)
    assert {m.fact for m in asked} == {"ceiling", "top"}
    for missing in asked:
        answer = 40 if missing.fact == "ceiling" else 4
        snap = do(snap, heights.answered(snap, missing, answer, base_revision=0))
    assert _asked(snap, *path) == ()
    under = heights.Missing("underside", balcony.level_id)
    after = do(snap, heights.answered(snap, under, 8, base_revision=0))
    level = after.level(balcony.level_id)
    assert level is not None
    assert level.underside_ft == 8
    sky = heights.answered(
        ground(indoors=True), heights.Missing("ceiling", "yard"), None, base_revision=0
    )
    assert do(ground(indoors=True), sky).areas[0].open_above


def test_a_walls_answer_is_for_the_whole_of_it() -> None:
    lines = [Edge(orient="v", col=5, row=r) for r in range(2, 7)]
    snap = wall(ground(), *lines)
    [asked] = _asked(snap, ("E5", 5), ("F5", 5))
    assert asked == heights.Missing("wall_top", "v:5:4")
    after = do(snap, heights.answered(snap, asked, 10, base_revision=0))
    assert _asked(after, ("E3", 5), ("F3", 5)) == ()
    assert [after.wall_top(e) for e in lines] == [10] * 5
    full = do(snap, heights.answered(snap, asked, None, base_revision=0))
    assert full.wall_top(lines[0]) == "full"


def test_a_thing_told_lower_than_the_floor_it_is_on_is_in_no_ones_way() -> None:
    """A crate 3 ft high under a deck nobody said has space beneath it."""
    crate = thing("crate", "F5", 3)
    for z in (10, 15):
        deck = BALCONY.model_copy(
            update={"squares": ((5, 4),), "height_ft": 10, "underside_ft": None}
        )
        snap = put(ground(), HERO, features=(crate,), levels=(deck,))
        up = token("hero", "E5", z, "party")
        assert (
            flight.path_refusal(
                snap, up, [Point((4, 4), z), Point((5, 4), z)], judged=True
            )
            is None
        )


def test_a_beam_of_unknown_underside_is_asked_about_beneath_a_balcony_too() -> None:
    """Codex review of PR 267: the balcony says nothing of the beam."""
    hung = Feature(feature_id="beam", kind="beam", squares=((5, 4),), blocks_step=True)
    deck = BALCONY.model_copy(
        update={"squares": ((5, 4),), "height_ft": 10, "underside_ft": 9}
    )
    base = put(ground(), HERO, features=(hung,))
    for snap in (base, base.model_copy(update={"levels": (deck,)})):
        [step] = flight_steps(snap, [Point((4, 4), 0), Point((5, 4), 2)])
        assert heights.Missing("underside", "beam") in step.missing
        # Above its known top, it is not in the way however low it hangs.
        topped = hung.model_copy(update={"top_ft": 2})
        over = snap.model_copy(update={"features": (topped,)})
        [step] = flight_steps(over, [Point((4, 4), 0), Point((5, 4), 2)])
        assert step.missing == ()
        # On the floor, or on the balcony, no one walks into it.
        for z in heights.surfaces(snap, (5, 4)):
            [step] = flight_steps(snap, [Point((4, 4), z), Point((5, 4), z)])
            assert step.missing == ()


@pytest.mark.parametrize("sight", ["full", "none"])
def test_a_solid_beam_between_two_on_one_square_hides_them(sight: Any) -> None:
    """Codex review of PR 267: straight up through what is overhead."""
    beam_ = Feature(
        feature_id="beam",
        kind="beam",
        squares=((4, 4),),
        blocks_step=True,
        blocks_sight=sight,
        bottom_ft=8,
        top_ft=10,
    )
    bat = token("bat", "E5", 15, "hostile")
    snap = explored(put(ground(), HERO, bat, features=(beam_,)))
    line = sight_between(snap, *snap.tokens)
    assert line is not None and line.clear is (sight == "none")
    assert bool(seen_squares(snap, *snap.tokens)) is (sight == "none")
    assert bool(player_snapshot(snap).token("bat")) is (sight == "none")
    # From the side the beam hides neither of them, nor its own square.
    aside = token("elf", "A5", 0, "party")
    for other in snap.tokens:
        assert seen_squares(snap, aside, other)
    assert (4, 4) in visible_squares(snap, (0, 4))


YARD_LONG = tuple((7, r) for r in range(SIZE))


@pytest.mark.parametrize("kind", ["balcony", "platform"])
def test_a_balcony_of_unknown_thickness_hides_no_one_past_it(kind: Any) -> None:
    """Between two on the floor it is as on a flat map, and is named."""
    goblin = token("goblin", "K5", 0, "hostile")
    over = Level(level_id="deck", kind=kind, squares=YARD_LONG, height_ft=10)
    snap = put(ground(), HERO, goblin, levels=(over,))
    line = sight_between(snap, HERO, goblin)
    assert line is not None
    assert (line.clear, line.obstruction) == (True, "none")
    assert line.unknown == ("underside:deck",)
    assert player_snapshot(snap).token("goblin") is not None
    # Its top still hides who is on the floor from who is up past it.
    up = token("hero", "E5", 30, "party")
    near = token("goblin", "I5", 0, "hostile")
    assert not seen_squares(put(snap, up, near), up, near)
    # A dais or a ledge is solid from the floor up.
    dais = over.model_copy(update={"kind": "dais"})
    solid = sight_between(put(snap, HERO, goblin, levels=(dais,)), HERO, goblin)
    assert solid is not None and not solid.clear


@pytest.mark.parametrize("hidden", [False, True])
def test_a_large_creature_beside_a_pit_sees_and_is_seen_from_the_floor(
    hidden: bool,
) -> None:
    pit = with_pit(ground(), "G5", 60, "shaft", hidden)
    ogre = token("ogre", "F5", 0, "party", 2)
    goblin = token("goblin", "K9", 0, "hostile")
    assert heights.span_ft(put(pit, ogre), ogre) == (0, 10)
    seen = visible_squares(pit, (5, 4), viewer_ft=heights.span_ft(pit, ogre))
    assert len(seen) == SIZE * SIZE
    assert player_snapshot(put(pit, ogre, goblin)).token("goblin") is not None


def test_a_known_deck_overhead_settles_the_height_in_a_room_of_unknown_height() -> None:
    deck = BALCONY.model_copy(update={"squares": ((4, 4), (5, 4))})
    snap = put(ground(indoors=True), HERO, levels=(deck,))
    path = [Point((4, 4), 5), Point((5, 4), 5)]
    assert flight.path_refusal(snap, HERO, path) is None
    # Beside the deck, the room's own ceiling is still what counts.
    out = [Point((4, 4), 5), Point((3, 4), 5)]
    assert flight.path_refusal(snap, HERO, out) is not None


def test_a_large_creature_seen_on_a_ledge_no_one_has_seen_is_shown_up_there() -> None:
    ogre = token("ogre", "C3", 0, "hostile", 2)
    kael = token("kael", "A1", 0, "party")
    ledge = Level(level_id="loft", kind="ledge", squares=((2, 2),), height_ft=25)
    pillar = thing("pillar", "B2", "full").model_copy(update={"blocks_sight": "full"})
    snap = put(ground(), kael, ogre, levels=(ledge,), features=(pillar,))
    seen = player_snapshot(snap)
    found = seen.token("ogre")
    assert found is not None and seen.levels == ()
    assert heights.z_of(seen, found) == 25
