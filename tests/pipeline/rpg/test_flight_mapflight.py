"""#231 M2 flight: the RPG consumer against Duet's real map (#267).

Every map here is built of the mapper's own models (with Duet's fixture
builder for the joint cases), asked through
:class:`afterworlds.mapper.flight.MapFlight` for the truth and for the player
projection, priced by :func:`flight.price_on`, and its staged updates applied
to that disposable revision with the mapper's ``apply_all``. No step record
is written by hand. These are diagnostics of the two sides' methods, not
acceptance (handoff §9): nothing here binds the map in a Turn.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.mapper import coords
from afterworlds.mapper.flight import MapFlight
from afterworlds.mapper.models import Edge, Feature, Level, MoveToken, Pit, Snapshot
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.mapper.views import player_snapshot
from afterworlds.pipeline.rpg import flight
from afterworlds.pipeline.rpg.flight import Flier, Point
from afterworlds.pipeline.rpg.movement import (
    SOLID,
    THROUGH_CREATURE,
    TOO_NARROW,
    WALL,
    MoveIntent,
    MoverProfile,
    Walk,
    resolve,
    walk,
)
from tests.mapper.test_flight_contract import CASES, build, ground, path_of, token
from tests.pipeline.rpg.movement_support import rules
from tests.pipeline.rpg.test_flight_contract import _check, _flier, typed_rules

#: Tokens the party doesn't see, as Duet's own projection test hides them.
UNSEEN = {"F16-stops-before-two-shared-spaces": {"goblin"}}
PRICED = [i for i, c in CASES.items() if "steps" in c]


def _truth(case_id: str) -> Snapshot:
    case = CASES[case_id]
    snap = build(case, case["steps"])
    unseen = UNSEEN.get(case_id, set())
    return snap.model_copy(
        update={
            "tokens": tuple(
                t.model_copy(update={"hidden": t.token_id in unseen})
                for t in snap.tokens
            )
        }
    )


def _maps(
    snap: Snapshot, sees: set[tuple[int, int]] | None = None
) -> tuple[MapFlight, MapFlight]:
    return MapFlight(player_snapshot(snap, sees=sees)), MapFlight(snap)


def _path(*points: tuple[str, int]) -> list[Point]:
    return [Point(coords.parse(s), z) for s, z in points]


def _fly(
    snap: Snapshot,
    who: Flier,
    path: list[Point],
    dash_ft: int = 0,
    sees: set[tuple[int, int]] | None = None,
) -> flight.FlightPlan:
    known, truth = _maps(snap, sees)
    return flight.price_on(known, truth, who, path, rules(), dash_ft=dash_ft)


#: Joint cases whose path the map's own sight doesn't show the party
#: (``flight267.md`` gap 4); they're flown with the path seen, as the case
#: says the party knows it.
SEEN_PATH = {"F21-over-a-low-wall"}


def _joint(case_id: str, *, seen: bool | None = None) -> tuple[Snapshot, Any]:
    """A joint case flown on its map, seen as the map's own sight sees it."""
    case = CASES[case_id]
    snap = _truth(case_id)
    path = [Point.from_json(p) for p in path_of(case["steps"])]
    if seen is None:
        seen = case_id in SEEN_PATH
    sees = {p.square for p in path} if seen else None
    return snap, _fly(snap, _flier(case), path, case["intent"]["dash_ft"], sees)


def test_behind_a_low_wall_the_map_s_sight_leaves_the_far_square_unknown() -> None:
    """Gap 4 as evidence: on the map's default sight the party doesn't see
    B1, so the flight refuses as walking refuses an unknown square; with
    B1 seen, it flies over the wall."""
    case_id = "F21-over-a-low-wall"
    unseen = _joint(case_id, seen=False)[1]
    assert (unseen.status, unseen.refused) == ("refused", SOLID)
    assert _joint(case_id, seen=True)[1].status == "completed"


def _apply(snap: Snapshot, plan_updates: list[dict[str, object]]) -> Snapshot:
    return apply_all(
        snap, flight.staged(plan_updates, 0), current_revision=0, seed=1
    )  # type: ignore[arg-type]


def _at(snap: Snapshot, token_id: str = "hero") -> dict[str, object] | None:
    return MapFlight(snap).position(token_id)


HERO = Flier(token_id="hero", fly_ft=30, hover=False, footprint=1, side="party")


@pytest.mark.parametrize("case_id", PRICED)
def test_each_joint_case_priced_through_the_real_map(case_id: str) -> None:
    _check(_joint(case_id)[1], CASES[case_id]["expect"])


@pytest.mark.parametrize("case_id", PRICED)
def test_a_flight_s_staged_updates_are_taken_by_the_record(case_id: str) -> None:
    """Completed or stopped, the record takes the move as staged (never
    ``judged``) and the map then has the flier where the plan ended; refused
    or asked about, nothing is staged."""
    snap, plan = _joint(case_id)
    if plan.status in ("refused", "ask"):
        assert plan.updates() == []
        return
    staged = flight.staged(plan.updates(), 0)
    assert all(not getattr(u, "judged", False) for u in staged)
    after = _apply(snap, plan.updates())
    at = _at(after)
    assert at is not None
    assert Point.from_json(at) == plan.end


def test_nothing_hidden_reaches_what_the_player_is_told() -> None:
    for case_id in (
        "F4-landing-on-a-hidden-pit",
        "F16-stops-before-two-shared-spaces",
        "F19-hidden-beam",
    ):
        plan = _joint(case_id)[1]
        told = json.dumps([plan.outcome(), plan.refused, plan.missing])
        for secret in ("pit_hidden", "goblin", "beam_hidden"):
            assert secret not in told, (case_id, told)


# -- heights the joint cases don't reach -------------------------------------


def _beam(**over: Any) -> Feature:
    fields: dict[str, Any] = {
        "feature_id": "beam",
        "kind": "beam",
        "squares": (coords.parse("C1"),),
        "blocks_step": True,
    }
    return Feature(**{**fields, **over})


@pytest.mark.parametrize(
    ("z", "status"), [(3, "completed"), (5, "refused"), (10, "completed")]
)
def test_a_beam_is_flown_under_and_over_but_not_through(z: int, status: str) -> None:
    snap = ground().model_copy(
        update={
            "features": (_beam(bottom_ft=8, top_ft=10),),
            "tokens": (token("hero", "B1", z, "party"),),
        }
    )
    plan = _fly(snap, HERO, _path(("B1", z), ("C1", z)))
    assert plan.status == status, plan
    if status == "refused":
        assert plan.refused == flight.IN_THE_WAY


def test_an_unknown_height_is_asked_and_named_from_the_player_s_map() -> None:
    snap = ground().model_copy(
        update={
            "features": (_beam(),),  # a beam overhead, underside never given
            "tokens": (token("hero", "B1", 5, "party"),),
        }
    )
    plan = _fly(snap, HERO, _path(("B1", 5), ("C1", 5)))
    assert (plan.status, plan.refused) == ("ask", flight.TOP_UNKNOWN)
    assert plan.missing == (("underside", "beam"),)
    assert plan.updates() == [] and plan.outcome()["movement_spent_ft"] == 0


def test_a_hidden_thing_of_unknown_height_only_stops_and_is_not_named() -> None:
    snap = ground().model_copy(
        update={
            "features": (_beam(feature_id="rafter", hidden=True),),
            "tokens": (token("hero", "A1", 5, "party"),),
        }
    )
    plan = _fly(snap, HERO, _path(("A1", 5), ("B1", 5), ("C1", 5)))
    assert plan.status == "stopped" and plan.end == _path(("B1", 5))[0]
    assert plan.missing == ()
    assert "rafter" not in json.dumps(plan.outcome())
    assert plan.outcome()["stopped_by"] == "something unseen in the way"


def _balcony() -> Level:
    return Level(
        level_id="gallery",
        kind="balcony",
        squares=(coords.parse("C1"),),
        height_ft=12,
        underside_ft=10,
    )


def test_under_a_balcony_over_it_and_landing_on_it() -> None:
    snap = ground().model_copy(update={"levels": (_balcony(),)})

    def at(z: int) -> Snapshot:
        return snap.model_copy(update={"tokens": (token("hero", "B1", z, "party"),)})

    under = _fly(at(5), HERO, _path(("B1", 5), ("C1", 5)))
    assert (under.status, under.landed) == ("completed", False)
    into = _fly(at(10), HERO, _path(("B1", 10), ("C1", 10)))
    assert (into.status, into.refused) == ("refused", flight.CEILING_LOW)
    onto = _fly(at(15), HERO, _path(("B1", 15), ("C1", 12)))
    assert (onto.status, onto.landed) == ("completed", True)
    after = _apply(at(15), onto.updates())
    assert _at(after) == {"square": "C1", "z_ft": 12, "surface_ft": 12}


def _doorway() -> Snapshot:
    room = ground(indoors=True, ceiling_ft=20)
    rows = [list(r) for r in room.vwalls]
    rows[0][2] = "|"
    door = Feature(
        feature_id="door",
        kind="door",
        edge=Edge(orient="v", col=2, row=0),
        state="open",
    )
    return room.model_copy(
        update={"vwalls": tuple("".join(r) for r in rows), "features": (door,)}
    )


def test_through_an_open_doorway_and_not_the_wall_above_it() -> None:
    def at(z: int) -> Snapshot:
        return _doorway().model_copy(
            update={"tokens": (token("hero", "B1", z, "party"),)}
        )

    low = _fly(at(1), HERO, _path(("B1", 1), ("C1", 1)))
    assert low.status == "completed"
    assert _maps(at(1))[1].flight_steps(
        [p.to_json() for p in _path(("B1", 1), ("C1", 1))], token_id="hero"
    )[0]["door"] == {"feature_id": "door", "width_ft": 5, "height_ft": 7}
    high = _fly(at(5), HERO, _path(("B1", 5), ("C1", 5)))
    assert (high.status, high.refused) == ("refused", WALL)


def test_a_large_flier_goes_through_a_narrow_doorway_unsqueezed_for_now() -> None:
    """Pins gap 2 (fails open): the wire's ``door`` carries no ``fits``,
    walking squeezes only on ``fits`` (``movement._fits_on``), so a Large
    flier passes a 5-by-7 doorway at plain cost. Change with the wire."""
    snap = _doorway().model_copy(
        update={"tokens": (token("hero", "B1", 0, "party", 2),)}
    )
    large = dataclasses.replace(HERO, footprint=2, size="large")
    path = _path(("B1", 0), ("C1", 0))
    # On the map's own sight C2, behind the wall, is unknown (gap 4).
    assert _fly(snap, large, path).refused == SOLID
    sees = {(c, r) for c in range(1, 4) for r in range(2)}
    plan = _fly(snap, large, path, sees=sees)
    assert (plan.status, plan.cost_ft) == ("completed", 5)


@pytest.mark.parametrize("z", [0, 5])
def test_beneath_a_balcony_of_unknown_underside_is_asked(z: int) -> None:
    """The map holds the balcony solid until its underside is told, and names
    the missing fact: asked, at any height, never refused as below ground."""
    gallery = _balcony().model_copy(update={"underside_ft": None})
    snap = ground().model_copy(
        update={"levels": (gallery,), "tokens": (token("hero", "B1", z, "party"),)}
    )
    plan = _fly(snap, HERO, _path(("B1", z), ("C1", z)))
    assert (plan.status, plan.refused) == ("ask", flight.UNDERSIDE_UNKNOWN)
    assert plan.missing == (("underside", "gallery"),)
    assert plan.updates() == []


def test_a_climb_across_a_low_wall_must_clear_it_at_both_ends() -> None:
    """A wall 10 ft high is crossed from 10 ft, not from 5 up to 10."""
    snap = _truth("F21-over-a-low-wall")
    snap = snap.model_copy(update={"tokens": (token("hero", "A1", 5, "party"),)})
    path = _path(("A1", 5), ("B1", 10))
    plan = _fly(snap, HERO, path, sees={p.square for p in path})
    assert (plan.status, plan.refused) == ("refused", WALL)


@pytest.mark.parametrize("n", range(2))
def test_pushed_aloft_on_the_map_keeps_its_height(n: int) -> None:
    """F13 (R11) on the map: the push keeps its height, stops before the
    pillar, and the record takes the same-height move."""
    case = CASES["F13-pushed-aloft"]
    push = case["pushes"][n]
    snap = build(case, push["steps"])
    path = [Point.from_json(p) for p in path_of(push["steps"])]
    who = _flier(case)
    moved = flight.pushed(flight.steps_on(MapFlight(snap), path, 1, "hero"), who)
    end = moved[-1] if moved else path[0]
    assert end == Point.from_json(push["expect"]["end"])
    if moved:
        route = (path[0], *moved)
        snap = _apply(
            snap,
            [
                {
                    "op": "move_token",
                    "token_id": "hero",
                    "route": [coords.label(p.square) for p in route],
                    "z_ft": [p.z_ft for p in route],
                }
            ],
        )
        assert Point.from_json(_at(snap) or {}) == end


def test_climbing_early_or_late_is_asked_when_the_map_makes_it_matter() -> None:
    crate = Feature(
        feature_id="crate",
        kind="other",
        squares=(coords.parse("B1"),),
        blocks_step=True,
        top_ft=8,
    )
    route = [coords.parse(s) for s in ("A1", "B1", "C1")]

    def both(snap: Snapshot) -> tuple[Any, Any]:
        snap = snap.model_copy(update={"tokens": (token("hero", "A1", 0, "party"),)})
        early, late = (
            _fly(snap, HERO, list(flight.canonical_path(route, 0, 15, late=x)))
            for x in (False, True)
        )
        return early, late

    open_early, open_late = both(ground())
    assert not flight.choice_matters(open_early, open_late)
    early, late = both(ground().model_copy(update={"features": (crate,)}))
    assert (early.status, early.refused) == ("refused", flight.IN_THE_WAY)
    assert late.status == "completed"
    assert flight.choice_matters(early, late)


def test_a_large_flier_meets_a_creature_on_any_of_its_squares_at_height() -> None:
    bat = token("bat", "C2", 10, "hostile")
    large = dataclasses.replace(HERO, footprint=2, size="large")

    def at(z: int) -> Snapshot:
        return ground().model_copy(
            update={"tokens": (token("hero", "A1", z, "party", 2), bat)}
        )

    through = _fly(at(5), large, _path(("A1", 5), ("B1", 5)))
    assert (through.status, through.refused) == ("refused", THROUGH_CREATURE)
    over = _fly(at(15), large, _path(("A1", 15), ("B1", 15)))
    assert over.status == "completed"
    assert Point.from_json(_at(_apply(at(15), over.updates())) or {}) == over.end


def test_ending_in_a_body_s_space_is_staged_as_shared() -> None:
    snap = ground().model_copy(
        update={
            "tokens": (
                token("hero", "A1", 5, "party"),
                token("goblin", "B1", 0, "hostile"),
            )
        }
    )
    dead = dataclasses.replace(HERO, dead=frozenset({"goblin"}))
    plan = _fly(snap, dead, _path(("A1", 5), ("B1", 0)))
    assert plan.status == "completed" and plan.bodies[-1] == ("goblin",)
    assert plan.updates()[0]["sharing"] == ["goblin"]
    assert _at(_apply(snap, plan.updates())) == {
        "square": "B1",
        "z_ft": 0,
        "surface_ft": 0,
    }
    unshared = [{k: v for k, v in plan.updates()[0].items() if k != "sharing"}]
    with pytest.raises(UpdateRefused):
        _apply(snap, unshared)


# -- reach, falls and the record ---------------------------------------------


def test_straight_up_out_of_reach_provokes_on_the_map_s_distance() -> None:
    case = CASES["F2-straight-up-leaves-reach"]
    r = case["reactor"]
    hero = token("hero", "H9", 0, "party")
    goblin = token(r["token_id"], r["square"], r["z_ft"], "hostile", r["footprint"])
    snap = ground().model_copy(update={"tokens": (hero, goblin)})
    path = [Point.from_json(p) for p in case["path"]]
    at = flight.leaves_reach_at(snap, hero, path, goblin, r["reach_ft"])
    assert at == case["expect"]["leaves_reach_at_step"]


def test_hit_aloft_stopped_staged_then_knocked_down_on_the_map() -> None:
    """F14 end to end on one disposable map: the 3D exit, the stop, the
    staged stop, then the Prone fall from where the map has the flier."""
    case = CASES["F14-hit-aloft-and-knocked-down"]
    want, r = case["expect"], case["reactor"]
    ogre = token(r["token_id"], r["square"], r["z_ft"], "hostile", r["footprint"])
    snap = _truth("F14-hit-aloft-and-knocked-down")
    snap = snap.model_copy(update={"tokens": (*snap.tokens, ogre)})
    path = [Point.from_json(p) for p in path_of(case["steps"])]
    plan = _fly(snap, _flier(case), path)
    hero = snap.token("hero")
    assert hero is not None
    at = flight.leaves_reach_at(snap, hero, path, ogre, r["reach_ft"])
    assert at == want["leaves_reach_at_step"]
    stopped = plan.interrupted(at, "opportunity_attack:ogre")
    snap = _apply(snap, stopped.updates())
    assert Point.from_json(_at(snap) or {}) == Point.from_json(
        want["interrupted"]["end"]
    )
    fall, landing = flight.fall_on(
        *_maps(snap),
        "hero",
        1,
        cause="prone",
        fly_after=30,
        hover_after=False,
        rules=rules(),
        flight=typed_rules(),
    )
    down = want["knocked_prone"]
    assert fall is not None
    assert (fall.depth_ft, fall.expression, fall.prone) == (
        down["fall_ft"],
        down["dice"],
        down["prone"],
    )
    snap = _apply(snap, landing)
    assert (_at(snap) or {})["z_ft"] == 0


def _hidden_pit(at: str, depth: int) -> Snapshot:
    c, r = coords.parse(at)
    snap = ground()
    rows = [list(row) for row in snap.terrain]
    rows[r][c] = "_"
    pit = Pit(pit_id="pit_hidden", squares=((c, r),), depth_ft=depth, hidden=True)
    return snap.model_copy(
        update={"pits": (pit,), "terrain": tuple("".join(x) for x in rows)}
    )


@pytest.mark.parametrize(
    ("z", "depth", "fall_ft", "dice"), [(13, None, 13, "1d6"), (10, 10, 20, "2d6")]
)
def test_a_fall_is_exact_to_the_true_surface_and_reveals_a_pit(
    z: int, depth: int | None, fall_ft: int, dice: str
) -> None:
    snap = _hidden_pit("D3", depth) if depth else ground()
    snap = snap.model_copy(update={"tokens": (token("hero", "D3", z, "party"),)})
    fall, landing = flight.fall_on(
        *_maps(snap),
        "hero",
        1,
        cause="flight_ended",
        fly_after=0,
        hover_after=False,
        rules=rules(),
        flight=typed_rules(),
    )
    assert fall is not None and (fall.depth_ft, fall.expression) == (fall_ft, dice)
    revealed = [u for u in landing if u["op"] == "set_hidden"]
    assert revealed == (
        []
        if depth is None
        else [{"op": "set_hidden", "thing_id": "pit_hidden", "hidden": False}]
    )
    after = _apply(snap, landing)
    assert _at(after) == {
        "square": "D3",
        "z_ft": -(depth or 0),
        "surface_ft": -(depth or 0),
    }


def test_a_fall_into_a_creature_s_space_is_landed_as_shared() -> None:
    """A fall is not willed: straight down into the goblin's space, living,
    shared (``playing-the-game.md``:1015), never moved aside; the record
    takes it only so."""
    snap = ground().model_copy(
        update={
            "tokens": (
                token("hero", "D3", 20, "party"),
                token("goblin", "D3", 0, "hostile"),
            )
        }
    )
    fall, landing = flight.fall_on(
        *_maps(snap),
        "hero",
        1,
        cause="flight_ended",
        fly_after=0,
        hover_after=False,
        rules=rules(),
        flight=typed_rules(),
    )
    assert fall is not None and landing[0]["sharing"] == ["goblin"]
    after = _apply(snap, landing)
    assert (_at(after) or {})["z_ft"] == 0
    assert _at(after, "goblin") == _at(snap, "goblin")  # the goblin stays put
    unshared = [{k: v for k, v in landing[0].items() if k != "sharing"}]
    with pytest.raises(UpdateRefused):
        _apply(snap, unshared)


def test_a_flier_that_keeps_another_fly_speed_stays_up_and_nothing_moves() -> None:
    snap = ground().model_copy(update={"tokens": (token("hero", "D3", 20, "party"),)})
    assert flight.fall_on(
        *_maps(snap),
        "hero",
        1,
        cause="flight_ended",
        fly_after=30,
        hover_after=False,
        rules=rules(),
        flight=typed_rules(),
    ) == (None, [])


def test_a_creature_aloft_is_never_walked_down() -> None:
    snap = ground().model_copy(update={"tokens": (token("hero", "D3", 10, "party"),)})
    here = flight.position_on(MapFlight(snap), "hero")
    assert here is not None
    assert flight.ground_route_refusal(here[0].z_ft, here[1]) == flight.AIRBORNE
    walk = MoveToken(
        base_revision=0, token_id="hero", route=(coords.parse("D3"), coords.parse("D4"))
    )
    with pytest.raises(UpdateRefused):
        apply_all(snap, [walk], current_revision=0, seed=1)


def test_the_bound_check_admits_the_real_map() -> None:
    assert flight.bound(MapFlight(ground()))
    assert flight.bound(MapFlight)  # the scene service's default binding


# -- play's own path: Duet's typed steps (review resolution 1) ----------------


def _flown(
    snap: Snapshot,
    route: list[Point],
    *,
    size: str = "medium",
    dash: bool = False,
    sees: set[tuple[int, int]] | None = None,
) -> Walk:
    """*route* flown as a Turn flies it (:func:`.flight.flown`, the intent
    with heights ``walk`` hands it), on the party's map and the truth."""
    profile = MoverProfile(
        token_id="hero", walk_ft=30, strength=10, fly_ft=30, size=size
    )
    intent = MoveIntent(
        route=tuple(p.square for p in route),
        z_ft=tuple(p.z_ft for p in route),
        dash=dash,
    )
    known = player_snapshot(snap, sees=sees)
    return walk(snap, known, profile, rules(), intent)


@pytest.mark.parametrize("case_id", PRICED)
def test_each_joint_case_flies_alike_on_the_typed_steps(case_id: str) -> None:
    """The joint cases flown through the Turn's own path end where, and at
    the cost, the contract's wire answers priced them."""
    case = CASES[case_id]
    snap, plan = _joint(case_id)
    path = [Point.from_json(p) for p in path_of(case["steps"])]
    sees = {p.square for p in path} if case_id in SEEN_PATH else None
    if _flier(case).footprint != 1 or _flier(case).hover:
        pytest.skip("flown as the Sojourner's own medium, non-hovering flier")
    who = _flier(case)
    profile = MoverProfile(
        token_id=who.token_id,
        walk_ft=30,
        strength=10,
        fly_ft=who.fly_ft,
        spent_ft=who.spent_ft,
    )
    intent = MoveIntent(
        route=tuple(p.square for p in path),
        z_ft=tuple(p.z_ft for p in path),
    )
    known = player_snapshot(snap, sees=sees)
    w = walk(snap, known, profile, rules(), intent)
    if plan.status in ("refused", "ask"):
        assert (w.refused, w.steps) == (plan.refused, ()), case_id
        return
    if case["intent"]["dash_ft"]:
        pytest.skip("its Dash is priced from the flier's whole Fly Speed")
    assert w.refused is None, (case_id, w.refused)
    assert w.cost_ft == plan.cost_ft, case_id
    assert [(s.square, s.z_ft) for s in w.steps] == [
        (p.square, p.z_ft) for p in plan.points
    ], case_id


def test_the_typed_steps_keep_the_map_s_own_verdict_at_height() -> None:
    """Handoff gap 1: the wire drops whether a thing is in the way at the
    step's height; the typed step keeps it. A beam whose underside is told
    is flown under, through refused, and over, at the map's own word."""
    for z, refused in ((3, None), (5, flight.IN_THE_WAY), (10, None)):
        snap = ground().model_copy(
            update={
                "features": (_beam(bottom_ft=8, top_ft=10),),
                "tokens": (token("hero", "B1", z, "party"),),
            }
        )
        (step,) = flight.typed_steps(snap, _path(("B1", z), ("C1", z)), 1, "hero")
        assert step.typed and step.obstacle_blocks is (refused is not None)
        assert _flown(snap, _path(("B1", z), ("C1", z))).refused == refused


def test_an_unknown_underside_is_asked_on_the_typed_steps_too() -> None:
    snap = ground().model_copy(
        update={
            "features": (_beam(),),
            "tokens": (token("hero", "B1", 5, "party"),),
        }
    )
    (step,) = flight.typed_steps(snap, _path(("B1", 5), ("C1", 5)), 1, "hero")
    assert step.obstacle_blocks is None and ("underside", "beam") in step.missing
    assert _flown(snap, _path(("B1", 5), ("C1", 5))).refused in flight.ASKS


def test_a_drag_is_not_flown() -> None:
    """The grapple lane's drag follows a walk on the ground; a flier holding
    a creature is refused before anything is priced, staged or spent."""
    snap = ground().model_copy(
        update={
            "tokens": (
                token("hero", "B1", 0, "party"),
                token("held", "A1", 0, "hostile"),
            )
        }
    )
    profile = MoverProfile(
        token_id="hero", walk_ft=30, strength=10, fly_ft=30, dragging="held"
    )
    path = _path(("B1", 0), ("C1", 5))
    intent = MoveIntent(
        route=tuple(p.square for p in path), z_ft=tuple(p.z_ft for p in path)
    )
    w = walk(snap, player_snapshot(snap), profile, rules(), intent)
    assert (w.refused, w.steps) == (flight.DRAG_ALOFT, ())


def _sized_door(fits: str | None) -> Snapshot:
    room = _doorway()
    door = room.features[0].model_copy(update={"fits": fits})
    return room.model_copy(
        update={
            "features": (door,),
            "tokens": (token("hero", "B1", 0, "party", 2),),
        }
    )


@pytest.mark.parametrize(
    ("fits", "refused", "squeezing", "cost"),
    [
        ("medium", None, True, 10),  # one size smaller: squeezed, Difficult
        ("small", TOO_NARROW, False, 0),  # two sizes smaller: too narrow
        (None, flight.FIT_UNKNOWN, False, 0),  # unsized, too small: asked
        ("large", None, False, 5),  # built for it
    ],
)
def test_a_large_flier_through_a_doorway_reads_its_fit_as_walking_does(
    fits: str | None, refused: str | None, squeezing: bool, cost: int
) -> None:
    """Review resolution 2 (closes handoff gap 2 on play's path): the
    opening's ``fits`` (``movement._fits_on``), never assumed for an
    oversized flier when the map doesn't say."""
    sees = {(c, r) for c in range(1, 4) for r in range(2)}
    w = _flown(_sized_door(fits), _path(("B1", 0), ("C1", 0)), size="large", sees=sees)
    assert w.refused == refused
    if refused is None:
        assert (w.steps[-1].squeezing, w.cost_ft) == (squeezing, cost)


def test_a_hidden_pit_under_a_landing_is_revealed_by_the_resolved_flight() -> None:
    """R6 as the Turn stages it (``movement.resolve``): the pit is found,
    nothing falls, the heights are never judged."""
    snap = _hidden_pit("C1", 10).model_copy(
        update={"tokens": (token("hero", "A1", 0, "party"),)}
    )
    profile = MoverProfile(token_id="hero", walk_ft=30, strength=10, fly_ft=30)
    intent = MoveIntent(
        route=tuple(coords.parse(s) for s in ("A1", "B1", "C1")), z_ft=(0, 0, 0)
    )
    done = resolve(
        snap,
        player_snapshot(snap),
        profile,
        rules(),
        intent,
        dice=_NoDice(),
        roller=("character", "hero"),
        revision=0,
    )
    assert done.status == "completed" and done.fall is None
    move = next(u for u in done.updates if isinstance(u, MoveToken))
    assert move.z_ft == (0, 0, 0) and not move.judged
    assert any(
        getattr(u, "thing_id", None) == "pit_hidden" and u.hidden is False  # type: ignore[union-attr]
        for u in done.updates
    )
    after = apply_all(snap, list(done.updates), current_revision=0, seed=1)
    assert _at(after) == {"square": "C1", "z_ft": 0, "surface_ft": -10}


class _NoDice:
    def roll(self, expression: str) -> Any:
        raise AssertionError(f"nothing rolls: {expression}")

    def roll_described(self, expression: str, described: Any) -> Any:
        raise AssertionError(f"nothing rolls: {expression}")
