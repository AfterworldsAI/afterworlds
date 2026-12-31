"""Walking where the map has more than one height (issue #211, flight): on
top of a balcony or beneath it, past those above and below, and reach and
sight that count up and down. No one flies in RPG Mode yet."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import coords, flight, heights
from afterworlds.mapper.geometry import sight_between
from afterworlds.mapper.models import (
    Edge,
    Feature,
    Level,
    MoveToken,
    Pit,
    Revision,
    Snapshot,
    Token,
    WallTop,
)
from afterworlds.mapper.updates import UpdateRefused, apply_all
from afterworlds.mapper.views import player_snapshot
from afterworlds.pipeline.rpg.committed import entered
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.movement import (
    CORNER,
    DIFFICULT_LANDING,
    IN_THE_AIR,
    NO_ROOM,
    OCCUPIED_END,
    OVER_BUDGET,
    SOLID,
    THROUGH_CREATURE,
    THROUGH_FLOOR,
    TOO_FAR_TO_JUMP,
    WALL,
    CoarseHop,
    MoveIntent,
    MoveOutcome,
    MoverProfile,
    allowance,
    crossing_stop,
    preview,
    resolve,
    route_from_words,
)
from afterworlds.pipeline.rpg.reactions import along, leaves_reach
from afterworlds.pipeline.rpg.spatial_claims import (
    ClaimContradictsGeometry,
    SpatialClaim,
    check_claim,
)
from afterworlds.pipeline.rpg.spatial_turn import (
    Mover,
    RouteRefused,
    SceneTurn,
    SpatialTurnService,
    _surfaces,
)
from tests.mapper.test_flight_contract import ground, thing, token, with_pit
from tests.mapper.test_heights import doorway
from tests.pipeline.rpg.movement_support import rules

HERO = MoverProfile(token_id="hero", walk_ft=60, strength=10)
GALLERY = tuple(coords.parse(s) for s in ("H4", "H5", "H6", "I4", "I5", "I6"))


def sq(*labels: str) -> tuple[tuple[int, int], ...]:
    return tuple(coords.parse(s) for s in labels)


def scene(*tokens: Token, things: tuple[Feature, ...] = (), top: int = 10) -> Snapshot:
    """A yard with a gallery *top* ft up, open beneath, two squares deep."""
    return ground().model_copy(
        update={
            "tokens": tokens,
            "features": things,
            "levels": (
                Level(
                    level_id="gallery",
                    kind="balcony",
                    label="gallery",
                    squares=GALLERY,
                    height_ft=top,
                    underside_ft=top - 1,
                ),
            ),
        }
    )


def go(snap: Snapshot, *route: str, **intent: Any) -> MoveOutcome:
    return resolve(
        snap,
        snap,
        HERO,
        rules(),
        MoveIntent(route=sq(*route), **intent),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )


def after(snap: Snapshot, outcome: MoveOutcome) -> Snapshot:
    return apply_all(snap, outcome.updates, current_revision=0, seed=1)


def z(snap: Snapshot, token_id: str = "hero") -> int | None:
    found = snap.token(token_id)
    assert found is not None
    return heights.z_of(snap, found)


ON_TOP = {"surfaces": tuple((s, 10) for s in GALLERY)}
WALKER = token("hero", "F5", 0, "party")


def test_a_walker_goes_beneath_a_balcony_it_does_not_climb() -> None:
    snap = scene(WALKER)
    done = go(snap, "F5", "G5", "H5", "I5")
    assert (done.status, done.movement_spent_ft) == ("completed", 15)
    assert z(after(snap, done)) == 0


def test_a_walker_climbs_onto_the_balcony_it_chose() -> None:
    snap = scene(WALKER)
    done = go(snap, "F5", "G5", "H5", "I5", **ON_TOP)
    # Two squares on foot and 10 ft climbed at 1 extra foot each, then on.
    assert (done.status, done.movement_spent_ft) == ("completed", 35)
    up = after(snap, done)
    assert z(up) == 10
    hero = up.token("hero")
    assert hero is not None
    assert hero.z_ft is None  # on its square's top surface
    # And down again: on the gallery it stays up, and off it climbs down.
    along_it = go(up, "I5", "H5")
    assert (along_it.movement_spent_ft, z(after(up, along_it))) == (5, 10)
    down = go(up, "I5", "H5", "G5")
    assert (down.movement_spent_ft, z(after(up, down))) == (30, 0)


def test_a_surface_that_is_not_there_is_refused() -> None:
    snap = scene(WALKER)
    refused = go(snap, "F5", "G5", "H5", surfaces=((coords.parse("H5"), 7),))
    assert refused.refused == "no room to end there"


def test_there_has_to_be_the_height_to_walk_beneath() -> None:
    snap = scene(WALKER, top=5)  # 4 ft beneath it
    low = go(snap, "F5", "G5", "H5")
    # Too low to walk under, so the step is up onto it.
    assert z(after(snap, low)) == 5


def test_a_creature_above_or_beneath_is_not_in_the_way() -> None:
    guard = token("guard", "H5", 0, "hostile")  # on top, as H5's surface
    snap = scene(WALKER, guard)
    under = go(snap, "F5", "G5", "H5", "I5")
    assert (under.status, under.movement_spent_ft) == ("completed", 15)
    ends = go(snap, "F5", "G5", "H5")
    assert ends.status == "completed"
    # Up there, it is.
    assert go(snap, "F5", "G5", "H5", **ON_TOP).refused == OCCUPIED_END
    assert go(snap, "F5", "G5", "H5", "I5", **ON_TOP).refused == THROUGH_CREATURE


def test_an_unseen_creature_overhead_does_not_stop_the_move() -> None:
    lurker = token("lurker", "H5", 0, "hostile").model_copy(update={"hidden": True})
    truth = scene(WALKER, lurker)
    known = scene(WALKER)
    done = resolve(
        truth,
        known,
        HERO,
        rules(),
        MoveIntent(route=sq("F5", "G5", "H5", "I5")),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert (done.status, done.movement_spent_ft) == ("completed", 15)


def test_a_beam_overhead_is_not_a_solid_square() -> None:
    beam = thing("beam", "G5", 10).model_copy(update={"kind": "beam", "bottom_ft": 9})
    assert go(scene(WALKER, things=(beam,)), "F5", "G5").status == "completed"
    low = beam.model_copy(update={"bottom_ft": 3})
    assert go(scene(WALKER, things=(low,)), "F5", "G5").refused == SOLID


def test_a_statue_beneath_the_balcony_is_not_in_the_way_on_it() -> None:
    snap = scene(WALKER, things=(thing("statue", "H5", None),))
    assert go(snap, "F5", "G5", "H5").refused == SOLID
    assert go(snap, "F5", "G5", "H5", **ON_TOP).status == "completed"


def test_climbing_costs_its_movement() -> None:
    slow = MoverProfile(token_id="hero", walk_ft=30, strength=10)
    route = MoveIntent(route=sq("F5", "G5", "H5", "I5"), **ON_TOP)
    assert preview(scene(WALKER), slow, rules(), route).refused == OVER_BUDGET


@pytest.mark.parametrize(
    ("words", "end"),
    [
        ("I climb onto the gallery", 10),
        ("I run up to the gallery", 10),
        ("I duck under the gallery", 0),
        ("I walk beneath the gallery", 0),
    ],
)
def test_words_say_on_top_or_beneath(words: str, end: int) -> None:
    snap = scene(WALKER)
    found = route_from_words(words, snap, HERO, rules())
    assert found is not None
    assert found.route[-1] == coords.parse("H5")
    done = resolve(
        snap,
        snap,
        HERO,
        rules(),
        MoveIntent(route=found.route, surfaces=found.surfaces),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert z(after(snap, done)) == end


@pytest.mark.parametrize(
    ("words", "height"),
    [
        ("I climb onto the gallery at H5", 10),
        ("I walk to I5, on top of the gallery", 10),
        ("I run to H5 beneath the gallery", 0),
        ("I walk to D5, not under the gallery", None),
    ],
)
def test_the_side_of_the_balcony_goes_with_a_named_square(
    words: str, height: int | None
) -> None:
    """Codex review of PR 267."""
    found = route_from_words(words, scene(WALKER), HERO, rules())
    assert found is not None
    end = found.route[-1]
    assert dict(found.surfaces).get(end) == height
    assert bool(found.surfaces) is (height is not None)


def test_a_place_named_beside_the_balcony_is_still_the_place() -> None:
    statue = thing("statue", "C5", None).model_copy(update={"label": "statue"})
    snap = scene(WALKER, things=(statue,))
    found = route_from_words(
        "I walk to the statue under the gallery", snap, HERO, rules()
    )
    assert found is not None
    assert (found.destination, found.surfaces) == ("statue", ())


# -- drawn with heights --------------------------------------------------------


def test_a_drawn_route_says_which_surface() -> None:
    snap = scene(WALKER)
    route = sq("F5", "G5", "H5")
    assert _surfaces(snap, WALKER, route, None) == ()
    assert _surfaces(snap, WALKER, route, (0, 0, 0)) == ()
    assert _surfaces(snap, WALKER, route, (0, 0, 10)) == ((coords.parse("H5"), 10),)


def over_the_crates(ledge_at: str = "B5") -> Snapshot:
    """A ledge up to a gallery that runs over a row of 3 ft crates: the only
    way across is on top, though its first column is reached beneath too."""
    rows = [f"{r + 1}" for r in range(len(ground().terrain))]
    crates = Feature(
        feature_id="crates",
        kind="other",
        label="crates",
        squares=sq(*(f"D{r}" for r in rows)),
        blocks_step=True,
        top_ft=3,
    )
    ledge = Level(
        level_id="ledge",
        kind="ledge",
        label="ledge",
        squares=sq(ledge_at),
        height_ft=10,
    )
    deck = Level(
        level_id="deck",
        kind="balcony",
        label="deck",
        squares=sq(*(f"{c}{r}" for c in "CD" for r in rows)),
        height_ft=10,
        underside_ft=9,
    )
    snap = scene(token("hero", "A5", 0, "party"), things=(crates,))
    return snap.model_copy(update={"levels": (ledge, deck)})


def test_a_way_on_top_is_found_past_a_cheaper_way_beneath() -> None:
    """Two heights at one square are two places to go on from (Codex review of
    PR 267)."""
    snap = over_the_crates()
    seen = allowance(snap, HERO, rules())
    assert "E5" in seen.costs, sorted(seen.costs)
    done = go(snap, *seen.routes["E5"])
    assert done.refused is None
    assert done.movement_spent_ft == seen.costs["E5"]


def bridge_over_a_wall(top: int) -> Snapshot:
    """A 10 ft deck from B to E over a wall *top* ft high between C and D."""
    edges = tuple(Edge(orient="v", col=3, row=r) for r in range(len(ground().vwalls)))
    deck = Level(
        level_id="deck",
        kind="balcony",
        label="deck",
        squares=sq(*(f"{c}{r}" for c in "BCDE" for r in (4, 5))),
        height_ft=10,
        underside_ft=9,
    )
    return ground().model_copy(
        update={
            "vwalls": tuple(r[:3] + "|" + r[4:] for r in ground().vwalls),
            "wall_tops": tuple(WallTop(edge=e, top_ft=top) for e in edges),
            "levels": (deck,),
            "tokens": (
                token("hero", "B5", 10, "party").model_copy(update={"z_ft": None}),
            ),
        }
    )


def test_a_bridge_is_walked_over_a_low_wall() -> None:
    """Straight and across its corners; one that reaches the deck still
    stops the walk (Codex review of PR 267)."""
    low, high = bridge_over_a_wall(3), bridge_over_a_wall(12)
    for route in (("B5", "C5", "D5", "E5"), ("B5", "C5", "D4", "E5")):
        done = go(low, *route)
        assert done.refused is None
        assert z(after(low, done)) == 10
        assert go(high, *route).refused is not None
    assert "E5" in allowance(low, HERO, rules()).costs
    # Beneath the deck the same wall is a wall.
    [hero] = low.tokens
    under = low.model_copy(update={"tokens": (hero.model_copy(update={"z_ft": 0}),)})
    assert go(under, "B5", "C5", "D5").refused == WALL


def test_a_walk_up_and_down_again_is_saved_as_it_went() -> None:
    """Over a wall by way of the deck, though it ends where a walk along the
    floor would (Codex review of PR 267)."""
    snap = bridge_over_a_wall(3)
    [hero] = snap.tokens
    snap = snap.model_copy(
        update={"tokens": (hero.model_copy(update={"square": coords.parse("A5")}),)}
    )
    route = sq("A5", "B5", "C5", "D5", "E5", "F5")
    chosen = _surfaces(snap, snap.tokens[0], route, (0, 10, 10, 10, 10, 0))
    done = go(snap, "A5", "B5", "C5", "D5", "E5", "F5", surfaces=chosen, dash=True)
    assert done.refused is None
    moved = after(snap, done).tokens[0]
    assert (moved.square, moved.z_ft) == (coords.parse("F5"), None)


def test_a_wide_mover_may_stand_on_what_part_of_it_is_over() -> None:
    """Its north-west square has only the floor (Codex review of PR 267)."""
    gallery = Level(
        level_id="gallery",
        kind="balcony",
        label="gallery",
        squares=sq("C1", "C2"),
        height_ft=15,
        underside_ft=14,
    )
    ogre = token("hero", "A1", 0, "party", footprint=2)
    snap = scene(ogre).model_copy(update={"levels": (gallery,)})
    chosen = _surfaces(snap, ogre, sq("A1", "B1"), (0, 15))
    assert chosen == ((coords.parse("B1"), 15),)
    done = go(snap, "A1", "B1", surfaces=chosen, dash=True)
    assert done.refused is None
    assert z(after(snap, done)) == 15


def under_a_ceiling(ceiling: int) -> Snapshot:
    """A 5 ft balcony at B5, open 4 ft beneath, under a ceiling."""
    low = Level(
        level_id="low",
        kind="balcony",
        label="low",
        squares=sq("B5"),
        height_ft=5,
        underside_ft=4,
    )
    snap = scene(token("hero", "A5", 0, "party"))
    return snap.model_copy(
        update={
            "levels": (low,),
            "areas": tuple(
                a.model_copy(update={"ceiling_ft": ceiling}) for a in snap.areas
            ),
        }
    )


def test_no_one_walks_where_there_is_no_height_to_stand() -> None:
    """Neither beneath nor on top (Codex review of PR 267)."""
    snap = under_a_ceiling(8)
    assert go(snap, "A5", "B5").refused == NO_ROOM
    assert "B5" not in allowance(snap, HERO, rules()).costs
    assert go(under_a_ceiling(10), "A5", "B5").refused is None


def test_a_walk_goes_beneath_a_balcony_with_no_room_on_top() -> None:
    snap = scene(token("hero", "G5", 0, "party"))
    snap = snap.model_copy(
        update={
            "areas": tuple(a.model_copy(update={"ceiling_ft": 12}) for a in snap.areas)
        }
    )
    [hero] = snap.tokens
    top = snap.model_copy(update={"tokens": (hero.model_copy(update={"z_ft": 8}),)})
    # Nearer the top, but there are only 2 ft above it.
    assert heights.footing(top, sq("H5"), 8, 5) == 0


def test_a_chosen_top_needs_the_height_to_stand() -> None:
    snap = scene(WALKER)
    low = snap.model_copy(
        update={
            "areas": tuple(a.model_copy(update={"ceiling_ft": 12}) for a in snap.areas)
        }
    )
    onto = ((coords.parse("H5"), 10),)
    assert go(snap, "F5", "G5", "H5", surfaces=onto).refused is None
    assert go(low, "F5", "G5", "H5", surfaces=onto).refused == NO_ROOM


def test_a_later_choice_is_kept_after_an_earlier_one() -> None:
    """Off a 20 ft balcony to the floor beneath a 10 ft one, whose top is
    nearer (Codex review of PR 267)."""
    high = Level(
        level_id="high",
        kind="balcony",
        label="loft",
        squares=sq("G5"),
        height_ft=20,
        underside_ft=19,
    )
    low = Level(
        level_id="low",
        kind="balcony",
        label="stand",
        squares=sq("H5"),
        height_ft=10,
        underside_ft=9,
    )
    snap = scene(WALKER).model_copy(update={"levels": (high, low)})
    route = sq("F5", "G5", "H5")
    chosen = _surfaces(snap, WALKER, route, (0, 20, 0))
    assert chosen == ((sq("G5")[0], 20), (sq("H5")[0], 0))
    assert heights.crossing_heights(snap, WALKER, route, dict(chosen)) == (0, 20, 0)
    onto = _surfaces(snap, WALKER, route, (0, 20, 10))
    assert heights.crossing_heights(snap, WALKER, route, dict(onto)) == (0, 20, 10)


@pytest.mark.parametrize("z_ft", [(0, 5, 10), (0, 0, 7), (0, 0, 15), (0, 5, 0)])
def test_a_drawn_flight_is_refused_not_begun(z_ft: tuple[int, ...]) -> None:
    snap = scene(WALKER)
    with pytest.raises(RouteRefused) as caught:
        _surfaces(snap, WALKER, sq("F5", "G5", "H5"), z_ft)
    assert caught.value.reason == IN_THE_AIR


def test_whoever_is_in_the_air_does_not_walk() -> None:
    aloft = scene(token("hero", "F5", 20, "party"))
    done = go(aloft, "F5", "G5")
    assert (done.refused, done.updates) == (IN_THE_AIR, ())


def test_a_resumed_climb_ends_on_top_of_whoever_is_beneath() -> None:
    """Going on after a pause ends where the whole move would have (Codex
    review of PR 267)."""
    snap = scene(
        WALKER, token("guard", "H5", 0, "hostile").model_copy(update={"z_ft": 0})
    )
    onto = ((coords.parse("H5"), 10),)
    whole = go(snap, "F5", "G5", "H5", surfaces=onto)
    assert (whole.status, whole.movement_spent_ft) == ("completed", 30)
    turn = SceneTurn(
        record=None,  # type: ignore[arg-type]
        revision=Revision(
            map_id=uuid4(),
            revision=0,
            parent_revision=None,
            turn_id=None,
            snapshot=snap,
            content_hash="",
        ),
        player=snap,
        scene_text="",
        mover=Mover(profile=HERO, rules=rules(), roller=("character", "hero")),
        intent=MoveIntent(route=sq("F5", "G5", "H5"), surfaces=onto),
    )
    service = object.__new__(SpatialTurnService)  # walk_on reads only the scene
    assert turn.mover is not None
    [(_, rest)] = service.walk_on(turn, ((turn.mover, None, ""),))[0]
    assert (rest.travelled, rest.movement_spent_ft) == (whole.travelled, 30)
    # Beneath, the guard is in the way of ending there.
    below = replace(turn, intent=replace(turn.intent, surfaces=()))  # type: ignore[type-var]
    [(_, kept)] = service.walk_on(below, ((turn.mover, None, ""),))[0]
    assert kept.travelled == sq("F5", "G5")


def over_a_doorway(top: int | None = None, **size: Any) -> Snapshot:
    """A deck 10 ft up on both sides of a wall, with an open door below."""
    base = doorway(**size)
    line = Edge(orient="v", col=5, row=4)
    deck = Level(
        level_id="deck",
        kind="balcony",
        label="deck",
        squares=sq("E5", "F5"),
        height_ft=10,
        underside_ft=9,
    )
    return base.model_copy(
        update={
            "tokens": (token("hero", "E5", 0, "party"),),
            "levels": (deck,),
            "wall_tops": (WallTop(edge=line, top_ft=top),) if top is not None else (),
        }
    )


def test_no_one_walks_through_the_wall_above_an_open_door() -> None:
    """Codex review of PR 267: from balcony to balcony, over the doorway."""
    move = MoveToken(base_revision=0, token_id="hero", route=sq("E5", "F5"))
    snap = over_a_doorway()
    assert go(snap, "E5", "F5").refused == WALL
    assert allowance(snap, HERO, rules()).routes.get("F5") != ("E5", "F5")
    for z_ft in (None, (10, 10)):
        for judged in (False, True):
            said = move.model_copy(
                update={"z_ft": z_ft, "judged": judged and z_ft is not None}
            )
            with pytest.raises(UpdateRefused, match="wall"):
                apply_all(snap, [said], current_revision=0, seed=1)


@pytest.mark.parametrize("snap", [over_a_doorway(8), over_a_doorway(height_ft=15)])
def test_a_deck_over_a_low_wall_or_at_a_tall_doorway_is_walked(snap: Snapshot) -> None:
    done = go(snap, "E5", "F5")
    assert done.refused is None
    assert z(after(snap, done)) == 10


def test_beneath_the_deck_the_doorway_is_walked_through() -> None:
    snap = over_a_doorway()
    [hero] = snap.tokens
    below = snap.model_copy(update={"tokens": (hero.model_copy(update={"z_ft": 0}),)})
    done = go(below, "E5", "F5")
    assert done.refused is None
    assert z(after(below, done)) == 0


# -- a bridge over a pit -----------------------------------------------------------


def chasm(at: str = "B5", *, top: int = 10, depth: int = 20) -> Snapshot:
    """A pit across D to F, with a bridge *top* ft up from C to G over it."""
    base = ground()
    squares = sq("D5", "E5", "F5", "D6", "E6", "F6")
    rows = [list(r) for r in base.terrain]
    for c, r in squares:
        rows[r][c] = "_"
    bridge = Level(
        level_id="bridge",
        kind="platform",
        label="bridge",
        squares=sq("C5", "D5", "E5", "F5", "G5"),
        height_ft=top,
        underside_ft=top - 1,
    )
    return base.model_copy(
        update={
            "terrain": tuple("".join(r) for r in rows),
            "pits": (Pit(pit_id="chasm", squares=squares, depth_ft=depth),),
            "levels": (bridge,),
            "tokens": (token("hero", at, 0, "party"),),
        }
    )


ACROSS = ("C5", "D5", "E5", "F5", "G5")


def test_a_bridge_carries_a_walker_across_a_pit() -> None:
    """On top they walk it square by square; no jump, and no fall."""
    snap = chasm("C5")
    done = go(snap, *ACROSS)
    assert (done.status, done.movement_spent_ft) == ("completed", 20)
    assert z(after(snap, done)) == 10
    offered = allowance(snap, HERO, rules())
    assert offered.costs["G5"] == 20
    halfway = go(snap, *ACROSS[:3])
    assert halfway.refused is None
    moved = after(snap, halfway)
    assert z(moved) == 10
    # And from the middle of it, on.
    assert go(moved, *ACROSS[2:]).refused is None


def test_a_low_bridge_is_stepped_onto_and_a_high_one_is_not() -> None:
    low = chasm("C6", top=2)
    done = go(low, "C6", "D5", "E5")
    assert done.refused is None
    assert z(after(low, done)) == 2
    # 10 ft up, the pit beneath is what the walk meets, unless they climb.
    high = chasm("C6")
    assert go(high, "C6", "D5", "E5").refused is not None
    climbed = go(high, "C6", "D5", surfaces=((coords.parse("D5"), 10),))
    assert climbed.refused is None
    assert z(after(high, climbed)) == 10


def test_a_pit_beneath_a_high_balcony_is_still_jumped() -> None:
    """The far side is reached at the floor, never up on the balcony."""
    snap = chasm("C6")
    strong = replace(HERO, strength=40)
    route = sq("C6", "D5", "E5", "F5", "G6")
    done = resolve(
        snap,
        snap,
        strong,
        rules(),
        MoveIntent(route=route),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert done.refused is None
    assert z(after(snap, done)) == 0
    assert heights.crossing_heights(snap, snap.tokens[0], route) == (0,) * 5


def test_a_jump_does_not_land_up_on_a_balcony() -> None:
    """A long jump goes across: its landing is no more than a step higher or
    lower than where it starts."""
    base = chasm("C6")
    [bridge] = base.levels
    ledge = bridge.model_copy(update={"squares": sq("G6")})
    snap = base.model_copy(update={"levels": (ledge,)})
    strong = replace(HERO, strength=40)

    def jump(*surfaces: tuple[tuple[int, int], int]) -> MoveOutcome:
        return resolve(
            snap,
            snap,
            strong,
            rules(),
            MoveIntent(route=sq("C6", "D6", "E6", "F6", "G6"), surfaces=surfaces),
            dice=SystemRandomDiceService(1),
            roller=("character", "hero"),
            revision=0,
        )

    assert jump().refused is None
    assert z(after(snap, jump())) == 0
    assert jump((coords.parse("G6"), 10)).refused == TOO_FAR_TO_JUMP


def over_the_pit(
    first: int, far: int, *others: Token, top: int | None = None, under: bool = False
) -> Snapshot:
    """A pit at B5 between a dais *first* ft up at A5 and one *far* ft up at
    C5 (a balcony, open beneath, when *under*), with a wall *top* ft high
    before the second."""
    base = ground()
    rows = [list(r) for r in base.terrain]
    [(c, r)] = sq("B5")
    rows[r][c] = "_"
    line = Edge(orient="v", col=2, row=4)
    walls = [list(w) for w in base.vwalls]
    if top is not None:
        walls[4][2] = "|"

    def raised(name: str, at: str, height: int, *, hollow: bool = False) -> Level:
        return Level(
            level_id=name,
            kind="balcony" if hollow else "dais",
            label=name,
            squares=sq(at),
            height_ft=height,
            underside_ft=height - 1 if hollow else None,
        )

    return base.model_copy(
        update={
            "terrain": tuple("".join(x) for x in rows),
            "vwalls": tuple("".join(w) for w in walls),
            "wall_tops": (WallTop(edge=line, top_ft=top),) if top is not None else (),
            "pits": (Pit(pit_id="p", squares=sq("B5"), depth_ft=10),),
            "levels": (
                raised("near", "A5", first),
                raised("far", "C5", far, hollow=under),
            ),
            "tokens": (token("hero", "A5", 0, "party"), *others),
        }
    )


@pytest.mark.parametrize(("top", "refused"), [(5, None), (8, WALL)])
def test_a_jump_down_clears_only_a_wall_below_where_it_lands(
    top: int, refused: str | None
) -> None:
    """Codex review of PR 267: from 10 ft to 5 ft, as the record checks it."""
    snap = over_the_pit(10, 5, top=top)
    done = go(snap, "A5", "B5", "C5")
    assert done.refused == refused
    if refused is None:
        assert z(after(snap, done)) == 5


def test_a_jump_onto_a_balcony_is_priced_on_top_of_it() -> None:
    """Whoever is beneath it makes no difficult landing (Codex review of PR
    267); whoever is on it does."""
    onto = ((coords.parse("C5"), 10),)
    guard = token("guard", "C5", 0, "hostile")
    beneath = over_the_pit(5, 10, guard.model_copy(update={"z_ft": 0}), under=True)
    done = go(beneath, "A5", "B5", "C5", surfaces=onto)
    assert (done.refused, done.movement_spent_ft) == (None, 10)
    on_it = over_the_pit(5, 10, guard, under=True)
    assert go(on_it, "A5", "B5", "C5", surfaces=onto).refused == DIFFICULT_LANDING


def test_a_jump_does_not_go_through_someone_in_the_air_over_the_pit() -> None:
    down = over_the_pit(5, 5, token("bat", "B5", -10, "hostile"))
    assert go(down, "A5", "B5", "C5").refused is None
    level = over_the_pit(5, 5, token("bat", "B5", 5, "hostile"))
    assert go(level, "A5", "B5", "C5").refused == THROUGH_CREATURE
    [hero, bat] = level.tokens
    truth = level.model_copy(
        update={"tokens": (hero, bat.model_copy(update={"hidden": True}))}
    )
    met = resolve(
        truth,
        level.model_copy(update={"tokens": (hero,)}),
        HERO,
        rules(),
        MoveIntent(route=sq("A5", "B5", "C5")),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert (met.stopped_by, met.travelled) == ("creature:bat", sq("A5"))


@pytest.mark.parametrize(("under", "refused"), [(4, NO_ROOM), (5, None)])
def test_a_jump_needs_the_height_over_every_square_of_the_pit(
    under: int, refused: str | None
) -> None:
    """Codex review of PR 267: beneath a balcony over the pit."""
    base = over_the_pit(5, 5).model_copy(update={"levels": ()})
    balcony = Level(
        level_id="low",
        kind="balcony",
        label="low",
        squares=sq("B5"),
        height_ft=under + 2,
        underside_ft=under,
    )
    snap = base.model_copy(update={"levels": (balcony,)})
    assert go(snap, "A5", "B5", "C5").refused == refused


def test_a_climb_down_onto_a_hidden_pit_falls_into_it() -> None:
    """From 10 ft up on a gallery onto what looks like floor."""
    base = chasm("C5", top=10)
    [pit], [bridge] = base.pits, base.levels
    truth = base.model_copy(
        update={
            "pits": (pit.model_copy(update={"hidden": True, "disguise": "."}),),
            "levels": (bridge.model_copy(update={"squares": sq("C5")}),),
        }
    )
    known = player_snapshot(truth)
    fell = resolve(
        truth,
        known,
        HERO,
        rules(),
        MoveIntent(route=sq("C5", "D5"), surfaces=((coords.parse("D5"), 0),)),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert fell.stopped_by == "pit:chasm"
    assert z(after(truth, fell)) == -20


def test_a_solid_step_over_a_pit_is_no_pit() -> None:
    """Down from a gallery onto a block that fills the pit, however far."""
    base = chasm("C5")
    [bridge] = base.levels
    block = Level(
        level_id="block", kind="dais", label="block", squares=sq("D5"), height_ft=2
    )
    gallery = bridge.model_copy(update={"squares": sq("C5")})
    snap = base.model_copy(update={"levels": (gallery, block)})
    done = go(snap, "C5", "D5")
    assert done.refused is None
    assert z(after(snap, done)) == 2


def test_a_fall_past_a_low_bridge_is_recorded_in_the_pit() -> None:
    """The walker keeps to what looks like floor beside a step up; the record
    has them in the pit, not on the step."""
    base = chasm("C6", top=2)
    [pit], [bridge] = base.pits, base.levels
    raised = bridge.model_copy(update={"height_ft": 6, "underside_ft": 5})
    truth = base.model_copy(
        update={
            "pits": (pit.model_copy(update={"hidden": True, "disguise": "."}),),
            "levels": (
                raised,
                raised.model_copy(
                    update={
                        "level_id": "low",
                        "squares": sq("C6"),
                        "height_ft": 3,
                        "underside_ft": None,
                    }
                ),
            ),
        }
    )
    known = player_snapshot(truth)
    fell = resolve(
        truth,
        known,
        HERO,
        rules(),
        MoveIntent(route=sq("C6", "D5"), surfaces=((coords.parse("D5"), 0),)),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert fell.stopped_by == "pit:chasm"
    assert z(after(truth, fell)) == -20


def test_a_pit_no_one_sees_opens_only_beneath_the_bridge() -> None:
    hidden = chasm("C5")
    [pit] = hidden.pits
    truth = hidden.model_copy(
        update={"pits": (pit.model_copy(update={"hidden": True, "disguise": "."}),)}
    )
    known = player_snapshot(truth)
    assert not known.pits

    def walk(truth: Snapshot, known: Snapshot, *route: str) -> MoveOutcome:
        return resolve(
            truth,
            known,
            HERO,
            rules(),
            MoveIntent(route=sq(*route)),
            dice=SystemRandomDiceService(1),
            roller=("character", "hero"),
            revision=0,
        )

    assert walk(truth, known, *ACROSS).status == "completed"
    [hero] = truth.tokens
    low = truth.model_copy(update={"tokens": (hero.model_copy(update={"z_ft": 0}),)})
    fell = walk(low, player_snapshot(low), *ACROSS)
    assert fell.stopped_by == "pit:chasm"
    assert z(after(low, fell)) == -20


# -- reach, distance and cover -------------------------------------------------


def test_reach_counts_up_and_down() -> None:
    # The guard on the gallery, 10 ft up, is 10 ft from whoever walks below.
    guard = token("guard", "H5", 0, "hostile")
    snap = scene(WALKER, guard)
    path = along(snap, WALKER, sq("G5", "F5"))
    assert not leaves_reach(snap, path, guard, 5)
    assert leaves_reach(snap, along(snap, WALKER, sq("G5", "F5", "E5")), guard, 10)
    level = snap.model_copy(update={"levels": ()})
    assert leaves_reach(level, along(level, WALKER, sq("G5", "F5")), guard, 5)


def test_a_claim_is_held_to_the_distance_up_and_down() -> None:
    guard = token("guard", "H5", 0, "hostile")
    snap = scene(token("hero", "G5", 0, "party"), guard)
    check_claim(snap, SpatialClaim("hero", "guard", distance_ft=10))
    with pytest.raises(ClaimContradictsGeometry):
        check_claim(snap, SpatialClaim("hero", "guard", distance_ft=5))


def test_a_claim_of_cover_is_held_to_what_a_thing_screens() -> None:
    pillar = thing("pillar", "F5", 3).model_copy(
        update={"cover_geometry": "full", "blocks_sight": "full"}
    )
    snap = ground().model_copy(
        update={
            "tokens": (token("hero", "E5", 0, "party"), token("g", "G5", 0, "hostile")),
            "features": (pillar,),
        }
    )
    check_claim(snap, SpatialClaim("hero", "g", cover="half"))
    for wrong in ("none", "total"):
        with pytest.raises(ClaimContradictsGeometry):
            check_claim(snap, SpatialClaim("hero", "g", cover=wrong))


def test_a_claim_of_cover_reads_a_pillar_beneath_a_balcony_as_sight_does() -> None:
    """Codex review of PR 267: between a 5 ft and an 8 ft dais, the one cover
    the map shows is accepted."""
    pillar = thing("pillar", "B1", None).model_copy(
        update={"cover_geometry": "full", "blocks_sight": "full"}
    )

    def raised(name: str, at: str, height: int, under: int | None) -> Level:
        return Level(
            level_id=name,
            kind="dais" if under is None else "balcony",
            label=name,
            squares=sq(at),
            height_ft=height,
            underside_ft=under,
        )

    a, b = token("hero", "A1", 0, "party"), token("g", "C1", 0, "hostile")
    snap = ground().model_copy(
        update={
            "tokens": (a, b),
            "features": (pillar,),
            "levels": (
                raised("near", "A1", 5, None),
                raised("over", "B1", 10, 9),
                raised("far", "C1", 8, None),
            ),
        }
    )
    line = sight_between(snap, a, b)
    assert line is not None and line.clear
    held = []
    for cover in ("none", "half", "three_quarters", "total"):
        try:
            check_claim(snap, SpatialClaim("hero", "g", cover=cover))
        except ClaimContradictsGeometry:
            continue
        held.append(cover)
    assert held == [line.screened]


def test_a_jumped_pit_is_crossed_at_the_height_of_its_edge() -> None:
    from tests.mapper.test_flight_contract import with_pit

    snap = with_pit(scene(WALKER), "E5", 30, "pit", False)
    at = along(snap, WALKER, sq("F5", "E5", "D5"))
    assert [heights.z_of(snap, t) for t in at] == [0, 0, 0]
    assert isinstance(at[0], Token)


def test_the_record_keeps_an_ordinary_walk_as_it_was() -> None:
    [move] = go(scene(WALKER), "F5", "G5").updates
    assert isinstance(move, MoveToken)
    assert "z_ft" not in move.model_dump()


LEDGE = Level(
    level_id="ledge",
    kind="ledge",
    label="ledge",
    squares=sq("J4", "J5", "J6"),
    height_ft=10,
)


def beneath(at: str = "H5") -> Snapshot:
    under = token("hero", at, 0, "party").model_copy(update={"z_ft": 0})
    snap = scene(under)
    return snap.model_copy(update={"levels": (*snap.levels, LEDGE)})


@pytest.mark.parametrize(
    ("snap", "route", "onto"),
    [
        (beneath(), ("H5", "I5", "J5"), {}),  # up from beneath, onto the ledge
        (beneath("I5"), ("I5", "H5"), ON_TOP),
        (beneath("I5"), ("I5", "J5"), {}),
    ],
)
def test_no_one_climbs_through_a_balcony(
    snap: Snapshot, route: tuple[str, ...], onto: dict[str, Any]
) -> None:
    """Only from beside it: from beneath, the balcony itself is in the way."""
    done = go(snap, *route, **onto)
    assert done.refused == THROUGH_FLOOR
    [hero] = snap.tokens
    path = [flight.Point(sq(route[-2])[0], 0), flight.Point(sq(route[-1])[0], 10)]
    there = hero.model_copy(update={"square": path[0].square})
    for judged in (False, True):
        assert flight.path_refusal(snap, there, path, judged=judged) == (
            1,
            flight.THROUGH_FLOOR,
        )
    offered = allowance(snap, HERO, rules()).routes.get("J5", ())
    assert offered[-2:] != ("I5", "J5")


def test_no_one_climbs_down_through_the_deck_they_stand_on() -> None:
    """The door is beneath the deck: at the deck's height it is all wall."""
    snap = over_a_doorway()
    deck = snap.levels[0].model_copy(update={"squares": sq("E5")})
    assert go(snap.model_copy(update={"levels": (deck,)}), "E5", "F5").refused == WALL


@pytest.mark.parametrize("on", ["B1", "C1", "B2", "C2"])
def test_a_wide_creature_walks_under_a_beam_with_all_of_its_squares(on: str) -> None:
    """Codex review of PR 267: C2 is under the body, not the anchor."""
    big = token("hero", "A1", 0, "party", footprint=2)
    profile = replace(HERO, size="large")
    beam = Feature(
        feature_id="beam",
        kind="beam",
        squares=sq(on),
        blocks_step=True,
        bottom_ft=8,
        top_ft=10,
    )
    for bottom, refused in ((8, SOLID), (10, None)):
        low = beam.model_copy(update={"bottom_ft": bottom, "top_ft": bottom + 2})
        snap = ground().model_copy(update={"tokens": (big,), "features": (low,)})
        done = resolve(
            snap,
            snap,
            profile,
            rules(),
            MoveIntent(route=sq("A1", "B1")),
            dice=SystemRandomDiceService(1),
            roller=("character", "hero"),
            revision=0,
        )
        assert done.refused == refused


def test_climbing_down_onto_a_hidden_pit_leaves_reach_as_on_the_floor() -> None:
    """The mover doesn't know of the pit, so it steps down, not across."""
    base = scene(token("hero", "H5", 0, "party"), token("goblin", "H4", 0, "hostile"))
    truth = with_pit(base, "G5", 10, "trap", True)
    hero, goblin = truth.tokens
    path = along(truth, hero, sq("H5", "G5"))
    assert [heights.z_of(truth, t) for t in path] == [10, 0]
    assert leaves_reach(truth, path, goblin, 5)


def test_a_charge_tramples_no_one_on_the_balcony_over_it() -> None:
    horse = token("horse", "G5", 0, "hostile")
    way = sq("G5", "H5", "I5")
    up = scene(token("hero", "H5", 0, "party"), horse)
    assert entered(up, horse, way) == ()
    under = scene(token("hero", "H5", 0, "party").model_copy(update={"z_ft": 0}), horse)
    assert [t.token_id for t in entered(under, horse, way)] == ["hero"]


def test_a_way_on_beneath_the_deck_is_no_way_on_from_the_deck() -> None:
    snap = over_a_doorway()
    [door] = snap.features
    hop = CoarseHop(
        via=door.feature_id, area="kitchen", zone="floor", crossing=sq("F5")[0]
    )
    for at_ft, why in ((10, "above:"), (0, None)):
        said = crossing_stop(
            snap, HERO, rules(), hop, 0, dash=False, leaving=(sq("E5")[0], at_ft)
        )
        assert said is None if why is None else (said or "").startswith(why)


@pytest.mark.parametrize(
    ("words", "at", "z_ft", "ends"),
    [
        ("I climb onto the gallery", "H5", 0, 10),
        ("I duck under the gallery", "H5", 10, 0),
    ],
)
def test_words_for_the_other_side_of_the_balcony_go_round(
    words: str, at: str, z_ft: int, ends: int
) -> None:
    hero = token("hero", at, 0, "party").model_copy(update={"z_ft": z_ft or 0})
    if z_ft == 10:
        hero = hero.model_copy(update={"z_ft": None})
    snap = scene(hero)
    said = route_from_words(words, snap, HERO, rules())
    assert said is not None
    done = resolve(
        snap,
        snap,
        HERO,
        rules(),
        MoveIntent(route=said.route, surfaces=said.surfaces),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert done.refused is None
    assert z(after(snap, done)) == ends


@pytest.mark.parametrize("depth", [5, 20])
def test_a_step_down_through_a_door_onto_a_hidden_pit_is_recorded(depth: int) -> None:
    """The door is crossed at the step's height; the fall comes after it."""
    snap = over_a_doorway()
    [deck] = snap.levels
    low = deck.model_copy(
        update={"squares": sq("E5"), "height_ft": 5, "underside_ft": 4}
    )
    truth = with_pit(
        snap.model_copy(update={"levels": (low,)}), "F5", depth, "trap", True
    )
    done = resolve(
        truth,
        player_snapshot(truth),
        HERO,
        rules(),
        MoveIntent(route=sq("E5", "F5")),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert done.stopped_by == "pit:trap"
    assert z(after(truth, done)) == -depth


@pytest.mark.parametrize("route", [("E5", "F5"), ("E5", "D5", "D6")])
def test_who_stands_over_a_pit_no_one_has_found_walks_on(
    route: tuple[str, ...],
) -> None:
    """The record has them in the air there; the walk is still a walk."""
    snap = with_pit(ground(), "E5", 20, "trap", True)
    hero = token("hero", "E5", 0, "party").model_copy(update={"z_ft": 0})
    snap = snap.model_copy(update={"tokens": (hero,)})
    done = resolve(
        snap,
        player_snapshot(snap),
        HERO,
        rules(),
        MoveIntent(route=sq(*route)),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert done.status == "completed"
    moved = after(snap, done).token("hero")
    assert moved is not None and moved.square == sq(route[-1])[0]
    assert z(after(snap, done)) == 0


@pytest.mark.parametrize("route", [("E5", "F6"), ("F6", "E5")])
def test_no_corner_is_cut_past_a_thing_at_either_end_of_the_step(
    route: tuple[str, str],
) -> None:
    walker = token("hero", route[0], 0, "party")
    ledge = Level(level_id="l", kind="ledge", squares=sq("E5", "F5"), height_ft=5)
    statue = thing("statue", "F5", "full")
    snap = ground().model_copy(
        update={"tokens": (walker,), "levels": (ledge,), "features": (statue,)}
    )
    assert go(snap, *route).refused == CORNER
    # A pillar on the floor beside a higher ledge, the same both ways.
    high = ledge.model_copy(update={"squares": sq("E5"), "height_ft": 10})
    pillar = thing("statue", "F5", 8)
    snap = snap.model_copy(update={"levels": (high,), "features": (pillar,)})
    assert go(snap, *route).refused == CORNER


def test_a_large_creature_goes_through_a_door_beside_a_low_dais() -> None:
    snap = doorway()
    [door] = snap.features
    assert door.edge is not None
    a, b = door.edge.sides()
    dais = Level(level_id="d", kind="dais", squares=((b[0], b[1] + 1),), height_ft=1)
    hero = token("hero", coords.label(a), 0, "party", 2)
    snap = snap.model_copy(update={"tokens": (hero,), "levels": (dais,)})
    big = replace(HERO, size="large")
    route = (a, b)
    assert preview(snap, big, rules(), MoveIntent(route=route)).refused is None


def test_a_large_creature_climbs_over_who_stands_beneath_its_other_half() -> None:
    """Codex review of PR 267: its body is a cube up from its feet."""
    deck = Level(
        level_id="deck",
        kind="balcony",
        squares=sq("C1", "C2"),
        height_ft=15,
        underside_ft=14,
    )
    big = token("hero", "B3", 0, "party", 2)
    goblin = token("goblin", "B2", 0, "hostile")
    snap = ground().model_copy(update={"tokens": (big, goblin), "levels": (deck,)})
    done = resolve(
        snap,
        snap,
        replace(HERO, size="large"),
        rules(),
        MoveIntent(route=sq("B3", "B2"), surfaces=((sq("B2")[0], 15),)),
        dice=SystemRandomDiceService(1),
        roller=("character", "hero"),
        revision=0,
    )
    assert done.status == "completed"
    there = after(snap, done)
    hero = there.token("hero")
    assert hero is not None and heights.span_ft(there, hero) == (15, 25)
