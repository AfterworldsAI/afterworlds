"""Heights the story and the Planner give a map (issue #211, flight)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import TypeAdapter

from afterworlds.mapper import heights
from afterworlds.mapper.models import (
    Level,
    Pit,
    PlaceToken,
    RefineArea,
    Snapshot,
    Token,
    blank_snapshot,
    door_lines,
)
from afterworlds.mapper.narration import PartyMember, Translation, translate
from afterworlds.mapper.refine import refine_area, refine_attempts
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.mapper.views import player_snapshot, text_view
from afterworlds.models.spatial_narration import PlannedHeights, SpatialReport

SEED = 42
KAEL = PartyMember(ref="character:kael-sheet", label="Kael")
_REPORTS = TypeAdapter(list[SpatialReport])
HALL: dict[str, Any] = {"kind": "room", "name": "hall", "ceiling_ft": 30}


def _tell(
    *raw: dict[str, Any],
    on: Snapshot | None = None,
    planned: tuple[PlannedHeights, ...] = (),
    judged: bool = False,
) -> Translation:
    return translate(
        on or blank_snapshot(1, 1),
        _REPORTS.validate_python(list(raw)),
        revision=0,
        seed=SEED,
        party=KAEL,
        planned=planned,
        judged=judged,
    )


def _squares(snap: Snapshot, area: str = "hall") -> Snapshot:
    refined, _, reasons = refine_attempts(
        snap, RefineArea(base_revision=0, area=area, seed_placements=True), seed=SEED
    )
    assert refined is not None, reasons
    return refined


def _tok(snap: Snapshot, label: str) -> Token:
    return next(t for t in snap.tokens if t.label == label)


def _up(snap: Snapshot, label: str) -> int:
    token = _tok(snap, label)
    z, under = heights.z_of(snap, token), heights.surface_under(snap, token)
    assert z is not None
    assert under is not None
    return z - under


# -- what the story says -------------------------------------------------------


BEAMS = tuple(
    {
        "kind": "thing",
        "name": f"{which} beam",
        "room": "hall",
        "what": "beam",
        "underside_ft": 16,
    }
    for which in ("first", "second", "third", "fourth", "fifth", "sixth", "seventh")
)


@pytest.mark.parametrize("seed", range(12))
def test_a_creature_in_the_air_is_given_a_square_clear_at_its_height(
    seed: int,
) -> None:
    """Codex review of PR 267: never landed because a beam is in the way."""
    bat = {"kind": "creature", "name": "bat", "room": "hall", "height_ft": 15}
    sketch = _tell(HALL, *BEAMS, bat).snapshot
    area = RefineArea(base_revision=0, area="hall", seed_placements=True)
    drawn, _, reasons = refine_attempts(sketch, area, seed=seed)
    assert drawn is not None, reasons
    assert _up(drawn, "bat") == 15
    # And once the room has squares.
    empty, _, _ = refine_attempts(_tell(HALL, *BEAMS).snapshot, area, seed=seed)
    assert empty is not None
    told = translate(
        empty, _REPORTS.validate_python([bat]), revision=0, seed=seed, party=KAEL
    )
    assert not told.refused
    assert _up(told.snapshot, "bat") == 15


def test_a_square_named_under_a_beam_is_refused_for_a_creature_up_there() -> None:
    bat = {"kind": "creature", "name": "bat", "room": "hall", "height_ft": 15}
    sketch = _tell(HALL, BEAMS[0], bat).snapshot
    laid = _squares(_tell(HALL, BEAMS[0]).snapshot)
    [beam] = [f for f in laid.features if f.label == "first beam"]
    named = RefineArea(
        base_revision=0,
        area="hall",
        seed_placements=True,
        placements=((_tok(sketch, "bat").token_id, beam.squares[0]),),
    )
    with pytest.raises(UpdateRefused, match="no room 15 ft up"):
        refine_area(sketch, named, seed=SEED)


def test_a_creature_told_of_above_the_ceiling_is_up_against_it() -> None:
    hall = {**HALL, "ceiling_ft": 12}
    bat = {"kind": "creature", "name": "bat", "room": "hall", "height_ft": 15}
    assert _up(_squares(_tell(hall, bat).snapshot), "bat") == 7
    drawn = _squares(_tell(hall).snapshot)
    assert _up(_tell(bat, on=drawn).snapshot, "bat") == 7


def test_a_room_with_no_space_at_that_height_says_so() -> None:
    """Beams wall to wall: the creature is there, on the floor, and noted."""
    drawn = _squares(_tell(HALL, BEAMS[0]).snapshot)
    [area] = drawn.areas
    [beam] = drawn.features
    filled = drawn.model_copy(
        update={
            "features": (beam.model_copy(update={"squares": tuple(area.squares())}),)
        }
    )
    bat = {"kind": "creature", "name": "bat", "room": "hall", "height_ft": 15}
    told = _tell(bat, on=filled)
    assert told.refused == ["bat: no space 15 ft up in hall"]
    assert _up(told.snapshot, "bat") == 0


@pytest.mark.parametrize("planned", [False, True])
def test_a_thing_told_its_underside_later_is_in_a_fliers_way(planned: bool) -> None:
    """Codex review of PR 267: as one told of with it from the start."""
    cage = {"kind": "thing", "name": "cage", "room": "hall"}
    sized = {**cage, "underside_ft": 10, "top_ft": 15}
    first = _tell(HALL, sized).snapshot.features
    before = _tell(HALL, cage).snapshot
    assert not before.features[0].blocks_step
    if planned:
        plan = PlannedHeights(name="cage", underside_ft=10, top_ft=15)
        later = _tell(on=before, planned=(plan,))
    else:
        later = _tell(sized, on=before)
    assert later.snapshot.features == first
    assert first[0].blocks_step


def test_a_room_keeps_the_ceiling_the_story_gave_it() -> None:
    snap = _tell(HALL, {"kind": "room", "name": "yard", "open_above": True}).snapshot
    hall, yard = snap.area("hall"), snap.area("yard")
    assert hall is not None
    assert yard is not None
    assert (hall.ceiling_ft, hall.open_above) == (30, False)
    assert (yard.ceiling_ft, yard.open_above) == (None, True)


def test_a_room_without_a_stated_ceiling_stays_unknown() -> None:
    area = _tell({"kind": "room", "name": "hall"}).snapshot.area("hall")
    assert area is not None
    assert area.ceiling_ft is None
    assert not area.open_above


def test_a_ceiling_told_later_settles_or_changes_the_room() -> None:
    first = _tell({"kind": "room", "name": "hall"}).snapshot
    second = _tell(HALL, on=first).snapshot
    third = _tell({**HALL, "ceiling_ft": 20}, on=second).snapshot
    opened = _tell({"kind": "room", "name": "hall", "open_above": True}, on=third)
    found = [s.area("hall") for s in (second, third, opened.snapshot)]
    assert [a.ceiling_ft for a in found if a] == [30, 20, None]
    assert found[-1] is not None
    assert found[-1].open_above
    # Told the same thing again, nothing changes.
    assert _tell(HALL, on=second).updates == []


def test_a_door_takes_the_size_the_story_gives() -> None:
    gate = {
        "kind": "door",
        "name": "gate",
        "room": "hall",
        "wall": "north",
        "width_ft": 10,
        "height_ft": 12,
    }
    coarse = _tell(HALL, gate).snapshot
    door = coarse.feature("gate")
    assert door is not None
    assert (door.width_ft, door.height_ft) == (10, 12)
    laid = _squares(coarse).feature("gate")
    assert laid is not None
    assert (laid.width_ft, laid.height_ft) == (10, 12)
    # Told again with another size.
    again = _tell({**gate, "width_ft": 15}, on=_squares(coarse)).snapshot
    door = again.feature("gate")
    assert door is not None
    assert (door.width_ft, door.height_ft) == (15, 12)


def test_a_balcony_and_a_beam_keep_their_undersides() -> None:
    snap = _tell(
        HALL,
        {
            "kind": "ledge",
            "name": "gallery",
            "room": "hall",
            "height_ft": 12,
            "shape": "balcony",
            "underside_ft": 10,
        },
        {
            "kind": "thing",
            "name": "crossbeam",
            "room": "hall",
            "what": "beam",
            "underside_ft": 15,
            "top_ft": 16,
        },
    ).snapshot
    level, beam = snap.level("gallery"), snap.feature("crossbeam")
    assert level is not None
    assert level.underside_ft == 10
    assert beam is not None
    assert (beam.kind, beam.bottom_ft, beam.top_ft) == ("beam", 15, 16)
    assert beam.blocks_step


def test_an_impossible_size_is_left_out_and_the_thing_kept() -> None:
    snap = _tell(
        HALL,
        {
            "kind": "ledge",
            "name": "gallery",
            "room": "hall",
            "height_ft": 10,
            "underside_ft": 12,
        },
        {
            "kind": "thing",
            "name": "crate",
            "room": "hall",
            "underside_ft": 5,
            "top_ft": 3,
        },
    ).snapshot
    level, crate = snap.level("gallery"), snap.feature("crate")
    assert level is not None
    assert level.underside_ft is None
    assert crate is not None
    assert (crate.bottom_ft, crate.top_ft) == (None, None)


# -- creatures in the air ------------------------------------------------------


def test_a_creature_told_of_in_the_air_is_there_once_the_room_has_squares() -> None:
    bat = {"kind": "creature", "name": "bat", "room": "hall", "height_ft": 15}
    coarse = _tell(HALL, bat).snapshot
    assert "in the air, 15 ft up" in text_view(player_snapshot(coarse), label="Hall")
    assert _up(_squares(coarse), "bat") == 15
    assert _up(_tell(bat, on=_squares(_tell(HALL).snapshot)).snapshot, "bat") == 15


def test_a_creature_rises_and_lands_as_the_story_says() -> None:
    bat = {"kind": "creature", "name": "bat", "room": "hall"}
    for start in (_tell(HALL, bat).snapshot, _squares(_tell(HALL, bat).snapshot)):
        up = _tell({"kind": "height", "who": "bat", "height_ft": 20}, on=start)
        assert up.refused == []
        down = _tell({"kind": "height", "who": "bat", "height_ft": 0}, on=up.snapshot)
        assert down.refused == []
        if _tok(start, "bat").square is not None:
            assert _up(up.snapshot, "bat") == 20
            assert _up(down.snapshot, "bat") == 0
        else:
            assert _up(_squares(up.snapshot), "bat") == 20
            assert _up(_squares(down.snapshot), "bat") == 0


def test_told_of_again_a_flying_creature_stays_as_high_as_it_was() -> None:
    bat = {"kind": "creature", "name": "bat", "room": "hall", "height_ft": 15}
    snap = _squares(_tell(HALL, bat).snapshot)
    again = _tell({"kind": "creature", "name": "bat", "room": "hall"}, on=snap)
    assert again.updates == []


def test_a_creature_can_only_be_as_high_as_the_ceiling_lets_it() -> None:
    bat = {"kind": "creature", "name": "bat", "room": "hall"}
    snap = _squares(_tell(HALL, bat).snapshot)
    out = _tell({"kind": "height", "who": "bat", "height_ft": 28}, on=snap)
    assert (out.refused, _up(out.snapshot, "bat")) == ([], 25)


def test_an_unknown_ceiling_does_not_stop_what_the_story_tells() -> None:
    plain = {"kind": "room", "name": "hall"}
    bat = {"kind": "creature", "name": "bat", "room": "hall"}
    snap = _squares(_tell(plain, bat).snapshot)
    out = _tell({"kind": "height", "who": "bat", "height_ft": 25}, on=snap)
    assert _up(out.snapshot, "bat") == 25


def test_the_party_rises_by_narration_only_where_the_story_judges() -> None:
    enter = {"kind": "enter", "place": "keep", "room": "hall"}
    snap = _squares(_tell(HALL, enter).snapshot)
    rise = {"kind": "height", "who": "Kael", "height_ft": 10}
    ruled = _tell(rise, on=snap)
    assert ruled.updates == []
    assert ruled.refused == ["Kael: moves by the rules, not by narration"]
    assert _up(_tell(rise, on=snap, judged=True).snapshot, "Kael") == 10


def test_the_games_own_creatures_rise_by_the_rules() -> None:
    snap = _squares(_tell(HALL).snapshot)
    spot = next(iter(snap.area("hall").squares()))  # type: ignore[union-attr]
    drake = Token(
        token_id="drake",
        glyph="D",
        ref="creature:drake",
        side="hostile",
        label="drake",
        square=(spot[0] + 1, spot[1] + 1),
    )
    snap = apply_all(
        snap,
        [PlaceToken(base_revision=0, token=drake)],
        current_revision=0,
        seed=SEED,
    )
    rise = {"kind": "height", "who": "drake", "height_ft": 10}
    assert _tell(rise, on=snap).refused == [
        "drake: moves by the rules, not by narration"
    ]


# -- what the Planner supplies -------------------------------------------------


def test_the_planner_gives_what_the_story_left_out() -> None:
    planned = (
        PlannedHeights(name="the hall", ceiling_ft=25),
        PlannedHeights(name="gallery", underside_ft=9),
        PlannedHeights(name="oak door", width_ft=10, height_ft=9),
        PlannedHeights(name="no such place", ceiling_ft=10),
    )
    snap = _tell(
        {"kind": "room", "name": "hall"},
        {
            "kind": "ledge",
            "name": "gallery",
            "room": "hall",
            "height_ft": 10,
            "shape": "balcony",
        },
        {"kind": "door", "name": "oak door", "room": "hall", "wall": "south"},
        planned=planned,
    )
    hall = snap.snapshot.area("hall")
    level, door = snap.snapshot.level("gallery"), snap.snapshot.feature("oak-door")
    assert hall is not None
    assert hall.ceiling_ft == 25
    assert level is not None
    assert level.underside_ft == 9
    assert door is not None
    assert (door.width_ft, door.height_ft) == (10, 9)
    assert snap.refused == []


def test_the_story_wins_over_the_planner() -> None:
    planned = (PlannedHeights(name="hall", ceiling_ft=25),)
    now = _tell(HALL, planned=planned).snapshot.area("hall")
    assert now is not None
    assert now.ceiling_ft == 30
    before = _tell(HALL).snapshot
    assert _tell(on=before, planned=planned).updates == []


def test_a_planned_height_that_cannot_be_is_dropped_quietly() -> None:
    planned = (PlannedHeights(name="hall", ceiling_ft=8),)
    out = _tell(
        {"kind": "room", "name": "hall"},
        {"kind": "ledge", "name": "shelf", "room": "hall", "height_ft": 10},
        planned=planned,
    )
    hall = out.snapshot.area("hall")
    assert hall is not None
    assert hall.ceiling_ft is None
    assert out.refused == ["hall: shelf is higher than that ceiling"]


# -- the order things are told in, and where there is the space --------------------

GALLERY = {
    "kind": "ledge",
    "name": "gallery",
    "room": "hall",
    "height_ft": 12,
    "shape": "balcony",
    "underside_ft": 10,
}
CAT = {"kind": "creature", "name": "cat", "room": "hall"}
BAT = {"kind": "creature", "name": "bat", "room": "hall"}


def _laid(snap: Snapshot, seed: int) -> Snapshot | None:
    area = RefineArea(base_revision=0, area="hall", seed_placements=True)
    return refine_attempts(snap, area, seed=seed)[0]


def _stands_clear(snap: Snapshot, label: str) -> bool:
    token = _tok(snap, label)
    span = heights.span_ft(snap, token)
    assert token.square is not None
    assert span is not None
    return not heights.cramped(snap, token) and not heights.thing_blocking(
        snap, token.square, span
    )


@pytest.mark.parametrize("seed", range(20))
def test_a_creature_told_of_by_a_balcony_too_near_the_ceiling_is_beneath_it(
    seed: int,
) -> None:
    hall = {**HALL, "ceiling_ft": 14, "size": "small"}
    empty = _laid(_tell(hall, GALLERY).snapshot, seed)
    assert empty is not None
    pair = [{**CAT, "near": "gallery"}, {**BAT, "near": "gallery"}]
    out = translate(
        empty, _REPORTS.validate_python(pair), revision=0, seed=seed, party=KAEL
    )
    assert out.refused == []
    assert all(_stands_clear(out.snapshot, who) for who in ("cat", "bat"))


@pytest.mark.parametrize("seed", range(6))
def test_a_small_room_with_a_loft_is_laid_out_with_someone_beneath_it(
    seed: int,
) -> None:
    hall = {**HALL, "ceiling_ft": 12, "width_ft": 10, "length_ft": 10}
    loft = {**GALLERY, "height_ft": 8, "underside_ft": 7}
    enter = {"kind": "enter", "place": "keep", "room": "hall"}
    drawn = _laid(_tell(hall, enter, loft, CAT, BAT).snapshot, seed)
    assert drawn is not None
    assert all(_stands_clear(drawn, who) for who in ("cat", "bat", "Kael"))


@pytest.mark.parametrize("seed", range(20))
def test_no_one_is_put_on_a_balcony_inside_a_beam(seed: int) -> None:
    hall = {**HALL, "width_ft": 25, "length_ft": 20}
    loft = {**GALLERY, "height_ft": 10, "underside_ft": 8}
    beam = {**BEAMS[0], "underside_ft": 12, "top_ft": 13}
    cat = {**CAT, "near": "gallery"}
    drawn = _laid(_tell(hall, loft, beam, cat).snapshot, seed)
    assert drawn is not None and _stands_clear(drawn, "cat")
    empty = _laid(_tell(hall, loft, beam).snapshot, seed)
    assert empty is not None
    told = translate(
        empty, _REPORTS.validate_python([cat]), revision=0, seed=seed, party=KAEL
    )
    assert told.refused == [] and _stands_clear(told.snapshot, "cat")


def test_what_a_turn_says_holds_together_in_any_order() -> None:
    """A creature lands and the ceiling is lower; it leaves, likewise."""
    up = _squares(_tell(HALL, {**BAT, "height_ft": 20}).snapshot)
    low = {**HALL, "ceiling_ft": 8}
    lands = _tell({"kind": "height", "who": "bat", "height_ft": 0}, low, on=up)
    assert (lands.refused, _up(lands.snapshot, "bat")) == ([], 0)
    leaves = _tell({"kind": "gone", "thing": "bat"}, low, on=up)
    assert (leaves.refused, leaves.snapshot.tokens) == ([], ())
    for out in (lands, leaves):
        area = out.snapshot.area("hall")
        assert area is not None and area.ceiling_ft == 8


def test_a_creature_dropped_and_gone_in_one_turn_is_not_there() -> None:
    small = {**HALL, "width_ft": 10, "length_ft": 10}
    crowd = [{**CAT, "name": f"cat {n}"} for n in range(4)]
    full = _squares(_tell(small, *crowd).snapshot)
    out = _tell(
        BAT,
        {"kind": "gone", "thing": "cat 1"},
        {"kind": "gone", "thing": "bat"},
        on=full,
    )
    assert not [t for t in out.snapshot.tokens if t.label in ("bat", "cat 1")]


def test_a_beam_told_higher_than_the_planner_put_it_is_there() -> None:
    beam = {k: v for k, v in BEAMS[0].items() if k != "underside_ft"}
    plan = PlannedHeights(name="first beam", underside_ft=10, top_ft=11)
    planned = _tell(HALL, beam, planned=(plan,)).snapshot
    told = _tell({**beam, "underside_ft": 15}, on=planned)
    [now] = told.snapshot.features
    assert (told.refused, now.bottom_ft, now.top_ft) == ([], 15, 16)
    # The Planner never moves what the story told.
    late = PlannedHeights(name="first beam", top_ft=11)
    kept = _tell(HALL, {**beam, "underside_ft": 15}, planned=(late,))
    [now] = kept.snapshot.features
    assert (now.bottom_ft, now.top_ft) == (15, None)


def test_open_country_gets_no_planned_ceiling() -> None:
    plan = PlannedHeights(name="hall", ceiling_ft=30)
    out = _tell({"kind": "room", "name": "hall", "outdoors": True}, planned=(plan,))
    [area] = out.snapshot.areas
    assert (area.ceiling_ft, out.refused) == (None, [])


def _over_a_goblin() -> Snapshot:
    goblin = {**CAT, "name": "goblin"}
    snap = _squares(_tell(HALL, {**BAT, "height_ft": 10}, goblin).snapshot)
    bat, under = _tok(snap, "bat"), _tok(snap, "goblin")
    assert under.square is not None
    placed = heights.at_height(snap, bat, under.square, 10)
    return snap.model_copy(update={"tokens": (placed, under)})


@pytest.mark.parametrize(
    "report",
    [{"kind": "height", "who": "bat", "height_ft": 0}, {**BAT, "height_ft": 0}],
)
def test_who_lands_over_someone_comes_down_beside_them(report: dict[str, Any]) -> None:
    snap = _over_a_goblin()
    out = _tell(report, on=snap)
    bat, goblin = _tok(out.snapshot, "bat"), _tok(out.snapshot, "goblin")
    assert (out.refused, _up(out.snapshot, "bat")) == ([], 0)
    assert bat.square is not None and goblin.square is not None
    apart = [abs(a - b) for a, b in zip(bat.square, goblin.square, strict=True)]
    assert max(apart) == 1


def test_the_party_told_of_as_a_creature_rises_where_the_story_judges() -> None:
    enter = {"kind": "enter", "place": "keep", "room": "hall"}
    kael = {**CAT, "name": "Kael", "height_ft": 10}
    snap = _squares(_tell(HALL, enter).snapshot)
    assert _up(_tell(kael, on=snap, judged=True).snapshot, "Kael") == 10
    assert _tell(kael, on=snap).updates == []


def test_a_door_too_wide_for_its_wall_is_as_wide_as_fits() -> None:
    gate = {"kind": "door", "name": "gate", "room": "hall", "wall": "north"}
    snap = _squares(_tell(HALL, gate).snapshot)
    out = _tell({**gate, "width_ft": 100, "height_ft": 12}, on=snap)
    [door] = out.snapshot.features
    assert door.height_ft == 12
    assert door.width_ft is not None and door.width_ft >= 40


@pytest.mark.parametrize("seed", range(12))
def test_a_wide_gate_opens_into_the_next_room_with_all_of_it(seed: int) -> None:
    gate = {
        "kind": "door",
        "name": "gate",
        "room": "hall",
        "wall": "east",
        "width_ft": 10,
    }
    snap = _laid(_tell(HALL, gate).snapshot, seed)
    assert snap is not None
    cell = {"kind": "room", "name": "cell", "width_ft": 20, "length_ft": 20}
    out = translate(
        snap,
        _REPORTS.validate_python([cell, {**gate, "leads_to": "cell"}]),
        revision=0,
        seed=seed,
        party=KAEL,
    )
    beyond = out.snapshot.area("cell")
    assert beyond is not None and out.refused == []
    [door] = out.snapshot.features
    assert all(any(beyond.contains(s) for s in e.sides()) for e in door_lines(door))
    assert any(rel.relation == "joined_by" for rel in out.snapshot.coarse.relations)


def test_a_ledge_told_of_as_a_thing_keeps_its_underside() -> None:
    bridge = {**GALLERY, "name": "bridge", "shape": "platform", "underside_ft": None}
    snap = _tell(HALL, bridge).snapshot
    again = {"kind": "thing", "name": "bridge", "room": "hall"}
    out = _tell({**again, "underside_ft": 10, "top_ft": 12}, on=snap)
    [level] = out.snapshot.levels
    assert (out.refused, level.underside_ft) == ([], 10)


def test_a_ledge_is_not_above_the_ceiling_whichever_is_told_first() -> None:
    low = {**HALL, "ceiling_ft": 10}
    first = _tell(low, GALLERY)
    assert first.snapshot.levels == () and "ceiling" in first.refused[0]
    later = _tell(low, on=_tell({"kind": "room", "name": "hall"}, GALLERY).snapshot)
    [area] = later.snapshot.areas
    assert area.ceiling_ft is None and "ceiling" in later.refused[0]


def test_a_creature_in_the_air_needs_no_room_on_the_ground_below_it() -> None:
    """Codex review of PR 267: above a low pillar, or over someone."""
    pillar = {
        "kind": "thing",
        "name": "pillar",
        "room": "hall",
        "what": "pillar",
        "top_ft": 5,
    }
    bat = {**BAT, "height_ft": 10}
    laid = _squares(_tell(HALL, pillar, CAT).snapshot)
    over_pillar = laid.features[0].squares[0]
    over_cat = _tok(laid, "cat").square
    assert over_cat is not None
    sketch = _tell(HALL, pillar, CAT, bat).snapshot
    named = RefineArea(base_revision=0, area="hall", seed_placements=True)
    for square in (over_pillar, over_cat):
        spots = {"bat": square, "cat": over_cat}
        drawn = refine_area(
            sketch,
            named.model_copy(
                update={
                    "placements": tuple(
                        (_tok(sketch, who).token_id, at) for who, at in spots.items()
                    )
                }
            ),
            seed=SEED,
        )
        assert (_tok(drawn, "bat").square, _up(drawn, "bat")) == (square, 10)
        assert _up(drawn, "cat") == 0


@pytest.mark.parametrize("seed", range(4))
def test_a_room_full_below_still_has_space_above(seed: int) -> None:
    small = {**HALL, "width_ft": 10, "length_ft": 10}
    crowd = [{**CAT, "name": f"cat {n}"} for n in range(4)]
    bat = {**BAT, "height_ft": 10}
    drawn = _laid(_tell(small, *crowd, bat).snapshot, seed)
    assert drawn is not None and _up(drawn, "bat") == 10
    full = _laid(_tell(small, *crowd).snapshot, seed)
    assert full is not None
    told = _tell(bat, on=full)
    assert (told.refused, _up(told.snapshot, "bat")) == ([], 10)
    # Four in the air over the four: each above someone else.
    flock = [{**bat, "name": f"bat {n}"} for n in range(4)]
    drawn = _laid(_tell(small, *crowd, *flock).snapshot, seed)
    assert drawn is not None
    assert len({t.square for t in drawn.tokens if t.label.startswith("bat")}) == 4


def test_what_a_turn_says_last_of_a_thing_stands_when_the_first_is_tried_again() -> (
    None
):
    """Codex review of PR 267: two ceilings, and a landing that lets the
    first in after the second."""
    up = _squares(_tell(HALL, {**BAT, "height_ft": 20}).snapshot)
    low, high = {**HALL, "ceiling_ft": 8}, {**HALL, "ceiling_ft": 40}
    lands = {"kind": "height", "who": "bat", "height_ft": 0}
    told = _tell(low, high, lands, on=up)
    area = told.snapshot.area("hall")
    assert area is not None
    assert (told.refused, area.ceiling_ft) == ([], 40)
    # What is told again after a drawn move keeps that order as well.
    waits = _tell(low, high, on=up)
    assert [r.ceiling_ft for r in waits.again] == [8, 40]  # type: ignore[union-attr]


@pytest.mark.parametrize("hidden", [False, True])
def test_a_creature_in_the_air_may_be_over_a_pit(hidden: bool) -> None:
    """Codex review of PR 267: it needs its space, not a floor."""
    bat = {**BAT, "height_ft": 20}
    pit = {"kind": "pit", "name": "shaft", "room": "hall", "depth_ft": 10}
    sketch = _tell(HALL, pit, bat).snapshot
    if hidden:
        dug = sketch.pits[0].model_copy(update={"hidden": True})
        sketch = sketch.model_copy(update={"pits": (dug,)})
    laid = _squares(sketch)
    over = laid.pits[0].squares[0]
    # Given no square by name, it goes over the floor.
    assert _tok(laid, "bat").square not in laid.pits[0].squares
    named = RefineArea(
        base_revision=0,
        area="hall",
        seed_placements=True,
        placements=((_tok(sketch, "bat").token_id, over),),
    )
    bat_ = _tok(refine_area(sketch, named, seed=SEED), "bat")
    # So far above the pit's floor, or above what looks like floor.
    assert (bat_.square, bat_.z_ft) == (over, 20 if hidden else 10)


@pytest.mark.parametrize(("start", "up_ft"), [(10, 0), (0, 10)])
def test_who_lands_or_rises_where_a_thing_is_does_so_beside_it(
    start: int, up_ft: int
) -> None:
    """Down onto a pillar, or up through a beam."""
    what = {"what": "pillar", "top_ft": 5}
    if up_ft:
        what = {"what": "beam", "underside_ft": 8, "top_ft": 9}  # type: ignore[dict-item]
    told = {"kind": "thing", "name": "post", "room": "hall", **what}
    snap = _squares(_tell(HALL, told, {**BAT, "height_ft": start}).snapshot)
    [post] = snap.features
    over = heights.at_height(snap, _tok(snap, "bat"), post.squares[0], start)
    snap = snap.model_copy(update={"tokens": (over,)})
    out = _tell({"kind": "height", "who": "bat", "height_ft": up_ft}, on=snap)
    bat = _tok(out.snapshot, "bat")
    assert (out.refused, _up(out.snapshot, "bat")) == ([], up_ft)
    assert bat.square not in post.squares
    assert _stands_clear(out.snapshot, "bat")


@pytest.mark.parametrize("hidden", [False, True])
def test_a_creature_may_stand_on_a_bridge_over_a_pit(hidden: bool) -> None:
    """Codex review of PR 267: what is over the pit holds them up."""
    pit = {"kind": "pit", "name": "shaft", "room": "hall", "depth_ft": 10}
    sketch = _tell(HALL, pit, BAT).snapshot
    dug = sketch.pits[0].model_copy(update={"hidden": hidden})
    sketch = sketch.model_copy(update={"pits": (dug,)})
    over = _squares(sketch).pits[0].squares[0]
    deck = Level(
        level_id="deck", height_ft=5, underside_ft=4, squares=(over,), area_id="hall"
    )
    bat = _tok(sketch, "bat").token_id

    def on(*levels: Level, seeded: bool = False) -> Token:
        u = RefineArea(
            base_revision=0,
            area="hall",
            seed_placements=True,
            levels=levels,
            placements=() if seeded else ((bat, over),),
        )
        return _tok(refine_area(sketch, u, seed=SEED), "bat")

    assert (on(deck).square, on(deck).z_ft) == (over, None)
    with pytest.raises(UpdateRefused, match="no room"):
        on()
    # Left to the seed, on it only when there is nowhere else.
    assert on(deck, seeded=True).square != over


def test_a_creature_comes_in_on_a_bridge_when_there_is_no_other_floor() -> None:
    snap = _squares(_tell({**HALL, "width_ft": 10, "length_ft": 10}).snapshot)
    area = snap.area("hall")
    assert area is not None
    every = area.squares()
    snap = snap.model_copy(
        update={
            "terrain": tuple(row.replace(".", "_") for row in snap.terrain),
            "pits": (Pit(pit_id="shaft", squares=every, depth_ft=10),),
            "levels": (
                Level(level_id="deck", height_ft=5, underside_ft=4, squares=every[:1]),
            ),
        }
    )
    told = _tell(BAT, on=snap)
    assert (told.refused, _tok(told.snapshot, "bat").square) == ([], every[0])
    # A second one has nowhere: the pit itself is no place to come in.
    more = _tell({**BAT, "name": "owl"}, on=told.snapshot)
    assert more.refused and more.snapshot.token("owl") is None


def test_a_creature_near_what_has_no_place_yet_still_comes_in() -> None:
    den = {"kind": "room", "name": "den"}
    snap = _squares(_tell({"kind": "room", "name": "hall"}, den).snapshot)
    gate = {"kind": "door", "name": "gate", "room": "den"}
    guard = {"kind": "creature", "name": "guard", "room": "hall", "near": "gate"}
    told = _tell(gate, guard, on=snap)
    assert (told.refused, _tok(told.snapshot, "guard").square is None) == ([], False)


def test_a_door_the_same_turn_says_is_gone_does_not_come_back() -> None:
    yard = {"kind": "room", "name": "yard"}
    hall = {"kind": "room", "name": "hall", "beside": "yard", "side": "east"}
    snap = _tell(yard, hall).snapshot
    hatch = {"kind": "door", "name": "hatch", "room": "yard", "wall": "east"}
    told = _tell(
        {**hatch, "leads_to": "den"},
        {**BAT, "room": "den"},
        {"kind": "gone", "thing": "hatch"},
        on=snap,
    )
    assert told.snapshot.features == ()


def test_the_planner_leaves_alone_what_the_story_said_and_the_map_refused() -> None:
    up = _squares(
        _tell({"kind": "room", "name": "hall"}, {**BAT, "height_ft": 20}).snapshot
    )
    told = _tell(
        {"kind": "room", "name": "hall", "ceiling_ft": 15},
        on=up,
        planned=(PlannedHeights(name="hall", ceiling_ft=40),),
    )
    area = told.snapshot.area("hall")
    assert area is not None and area.ceiling_ft is None
    assert told.refused


@pytest.mark.parametrize(
    ("first", "then", "ends"),
    [
        ({"top_ft": 12}, {"underside_ft": 15}, (15, None)),
        ({"underside_ft": 12}, {"top_ft": 10}, (None, 10)),
    ],
)
def test_a_later_word_on_one_end_leaves_the_other_unknown_when_they_clash(
    first: dict[str, int], then: dict[str, int], ends: tuple[int | None, int | None]
) -> None:
    beam = {"kind": "thing", "name": "beam", "room": "hall", "what": "beam"}
    snap = _tell(HALL, {**beam, **first}).snapshot
    told = _tell({**beam, **then}, on=snap)
    [thing] = told.snapshot.features
    assert (told.refused, (thing.bottom_ft, thing.top_ft)) == ([], ends)
