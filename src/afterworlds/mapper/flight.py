"""Flight on the map: the answers a rules layer asks for (issue #211).

The mapper's side of the flight contract (``docs/architecture/mapper-flight.md``):
where a creature is in three dimensions, the surface under a point, and what
each step of a path through the air meets. Geometry only. Whether a creature
can fly, what a step costs, who may react to it and when it falls are the
rules layer's, which asks these questions of the player projection for what
the player is told and of the truth for what happens.

:meth:`Step.wire` is the contract's step record. Where the map knows more
than the contract's first examples carry, the record adds a field and says so
in that document: ``obstacle.bottom_ft`` for something held up off the floor,
``door`` for the opening a step passes through, and ``missing`` naming each
height the record doesn't hold, so the answer to a question can be saved.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from afterworlds.mapper import coords, heights
from afterworlds.mapper.geometry import edge_between, edge_fact
from afterworlds.mapper.heights import Headroom, Missing
from afterworlds.mapper.models import (
    FEET_PER_SQUARE,
    Feature,
    Snapshot,
    Square,
    Token,
    Top,
    door_size,
    token_squares,
)

CONTRACT = "afterworlds.flight/1"


@dataclass(frozen=True)
class Point:
    square: Square
    z_ft: int

    def wire(self) -> dict[str, object]:
        return {"square": coords.label(self.square), "z_ft": self.z_ft}


@dataclass(frozen=True)
class Position:
    square: Square
    z_ft: int
    surface_ft: int

    def wire(self) -> dict[str, object]:
        return {
            "square": coords.label(self.square),
            "z_ft": self.z_ft,
            "surface_ft": self.surface_ft,
        }


@dataclass(frozen=True)
class Occupant:
    token_id: str
    side: str
    z_ft: int
    footprint: int

    def wire(self) -> dict[str, object]:
        return {
            "token_id": self.token_id,
            "side": self.side,
            "z_ft": self.z_ft,
            "footprint": self.footprint,
        }


@dataclass(frozen=True)
class Obstacle:
    """A thing that can't be stepped through where the step ends."""

    feature_id: str
    top_ft: Top | Literal["unknown"]
    bottom_ft: int | None = None
    #: Whether it is in the way at the step's height (``None``: not known).
    blocks: bool | None = False

    def wire(self) -> dict[str, object]:
        top: object = None if self.top_ft == "full" else self.top_ft
        body: dict[str, object] = {"feature_id": self.feature_id, "top_ft": top}
        if self.bottom_ft is not None:
            body["bottom_ft"] = self.bottom_ft
        return body


@dataclass(frozen=True)
class Step:
    start: Point
    end: Point
    on_map: bool
    end_char: str
    wall_crossed: bool
    corner_blocked: bool
    surface_ft: int | None
    headroom: Headroom
    obstacle: Obstacle | None
    pit_id: str | None
    occupants: tuple[Occupant, ...]
    #: The top of the wall crossed; ``"full"`` for one with no end.
    wall_top_ft: Top | Literal["unknown"] = "full"
    #: The open doorway passed through.
    door: Feature | None = None
    missing: tuple[Missing, ...] = ()
    #: Whether the wall crossed is in the way at this height.
    wall_blocks: bool | None = False

    def wire(self) -> dict[str, object]:
        body: dict[str, object] = {
            "from": self.start.wire(),
            "to": self.end.wire(),
            "on_map": self.on_map,
            "end_char": self.end_char,
            "wall_crossed": self.wall_crossed,
            "corner_blocked": self.corner_blocked,
            "surface_ft": self.surface_ft,
            "headroom": self.headroom.wire(),
            "obstacle": self.obstacle.wire() if self.obstacle is not None else None,
            "pit_id": self.pit_id,
            "occupants": [o.wire() for o in self.occupants],
        }
        if self.wall_crossed and self.wall_top_ft != "full":
            body["wall_top_ft"] = self.wall_top_ft
        if self.door is not None:
            width, height = door_size(self.door)
            body["door"] = {
                "feature_id": self.door.feature_id,
                "width_ft": width,
                "height_ft": height,
            }
        if self.missing:
            body["missing"] = [m.wire() for m in self.missing]
        return body


def position(snap: Snapshot, token_id: str) -> Position | None:
    """Where *token_id* is, up and down included; ``None`` without a square."""
    token = snap.token(token_id)
    if token is None or token.square is None:
        return None
    z, under = heights.z_of(snap, token), heights.surface_under(snap, token)
    assert z is not None and under is not None  # noqa: S101 — it has a square
    return Position(token.square, z, under)


def surface_ft(
    snap: Snapshot, square: Square, below_ft: int | None = None
) -> int | None:
    """See :func:`afterworlds.mapper.heights.surface_ft`."""
    return heights.surface_ft(snap, square, below_ft)


def _squares(square: Square, footprint: int) -> list[Square]:
    c, r = square
    return [(c + dc, r + dr) for dr in range(footprint) for dc in range(footprint)]


def _is_mover(token: Token, start: Point, footprint: int, z: int | None) -> bool:
    return (
        token.square == start.square
        and token.footprint == footprint
        and z == start.z_ft
    )


def flight_steps(
    snap: Snapshot,
    path: Sequence[Point],
    footprint: int = 1,
    *,
    token_id: str | None = None,
) -> list[Step]:
    """One record for each step of *path*, in order. The mover (*token_id*,
    or the creature of that size at the path's start) is never its own
    occupant. Raises ``ValueError`` for a pair of points more than one square
    apart; how far a step may rise is the rules layer's."""
    mover = token_id
    if mover is None and path:
        mover = next(
            (
                t.token_id
                for t in snap.tokens
                if _is_mover(t, path[0], footprint, heights.z_of(snap, t))
            ),
            None,
        )
    return [
        step(snap, a, b, footprint, mover) for a, b in zip(path, path[1:], strict=False)
    ]


def step(
    snap: Snapshot, a: Point, b: Point, footprint: int = 1, mover: str | None = None
) -> Step:
    dc, dr = b.square[0] - a.square[0], b.square[1] - a.square[1]
    if max(abs(dc), abs(dr)) > 1:
        raise ValueError(f"{a} -> {b} is not one step")
    body = footprint * FEET_PER_SQUARE
    here = _squares(b.square, footprint)
    on_map = all(snap.on_map(s) for s in here)
    char = next((c for c in map(snap.char, here) if c in "# "), snap.char(b.square))
    solid = not on_map or char in "# "
    low, high = min(a.z_ft, b.z_ft), max(a.z_ft, b.z_ft) + body
    missing: list[Missing] = []

    crossed, corner = False, False
    wall_top: Top | Literal["unknown"] = "full"
    blocks: bool | None = False
    door: Feature | None = None
    pairs = [(s, (s[0] + dc, s[1] + dr)) for s in _squares(a.square, footprint)]
    straight = bool(dc) != bool(dr)
    # A creature wider than an open doorway goes through the opening or not
    # at all: whether it squeezes is the rules layer's, from the door's own
    # width, so the wall to either side isn't one it crosses.
    through = straight and any(
        heights.opening(snap, edge_between(s, t)) is not None for s, t in pairs
    )
    for s, t in pairs:
        if through and heights.opening(snap, edge_between(s, t)) is None:
            continue
        if dc and dr:
            cut, unknown = heights.corner_fact(snap, s, t, (low, high))
            if cut:
                corner = True
            elif cut is None:
                # Only an unknown height decides: the question a wall's
                # unknown top asks.
                crossed, wall_top, blocks = True, "unknown", None
                missing.extend(unknown)
        elif straight:
            line = heights.line_fact(
                snap, edge_between(s, t), (low, high), level=a.z_ft == b.z_ft
            )
            if line.door is not None and line.blocked is not True:
                door = line.door
            if line.crossed:
                top: Top | Literal["unknown"] = (
                    "unknown"
                    if line.blocked is None
                    else line.top_ft if line.top_ft is not None else "full"
                )
                crossed, wall_top = True, _higher(wall_top, top, first=not crossed)
                blocks = _worse(blocks, line.blocked)
                missing.extend(line.missing)

    surface = None if solid else heights._under(snap, here, b.z_ft)
    room = heights.headroom(snap, here, b.z_ft, body) if on_map else Headroom("open")
    missing.extend(room.missing)
    obstacle = None if solid else _obstacle(snap, here, (b.z_ft, b.z_ft + body))
    if obstacle is not None and obstacle.blocks is None:
        thing = snap.feature(obstacle.feature_id)
        assert thing is not None  # noqa: S101 — found among the features
        missing.append(heights.unknown_height(thing))
    pit = snap.pit_at(b.square)
    return Step(
        start=a,
        end=b,
        on_map=on_map,
        end_char=char,
        wall_crossed=crossed,
        corner_blocked=corner,
        surface_ft=surface,
        headroom=room,
        obstacle=obstacle,
        pit_id=pit.pit_id if pit is not None else None,
        occupants=_occupants(snap, here, mover),
        wall_top_ft=wall_top,
        door=door,
        missing=tuple(dict.fromkeys(missing)),
        wall_blocks=blocks,
    )


#: How far one step through the air may rise or sink (the contract).
STEP_FT = 5
#: Why a point can't be reached, in words the player may read: each from the
#: snapshot it was asked of, so on the player's own it reveals nothing.
SOLID = "that is solid"
WALL = "a wall is in the way"
BELOW = "that is below the surface"
OBSTACLE = "something is in the way at that height"
TOO_LOW = "there isn't the height"
CORNER = "that cuts a corner"
THROUGH_FLOOR = "there is a floor in the way overhead"
UNKNOWN_THING = "how high something there reaches isn't known"
UNKNOWN_ROOM = "how high the space goes isn't known"
TOO_STEEP = "it rises more than one step"
NOT_A_STEP = "that is not a step"


def refusal(step: Step, footprint: int = 1, *, judged: bool = False) -> str | None:
    """Why nothing of that size can take *step*, or ``None``. A height the
    map doesn't hold refuses too, unless *judged*: the story has already
    said the creature goes there, so only what is known can stop it."""
    if not step.on_map or step.end_char in "# ":
        return SOLID
    if step.wall_blocks:
        return WALL
    if step.corner_blocked:
        return CORNER
    if step.surface_ft is not None and step.end.z_ft < step.surface_ft:
        return BELOW
    if step.obstacle is not None and step.obstacle.blocks:
        return OBSTACLE
    room, top = step.headroom, step.end.z_ft + footprint * FEET_PER_SQUARE
    if room.ceiling_ft is not None and room.ceiling_ft < top:
        return TOO_LOW
    if judged:
        return None
    if step.wall_blocks is None or (
        step.obstacle is not None and step.obstacle.blocks is None
    ):
        return UNKNOWN_THING
    if room.kind == "unknown" and step.end.z_ft != step.surface_ft:
        return UNKNOWN_ROOM
    return None


def stands(snap: Snapshot, token: Token, point: Point) -> bool:
    """Whether *token* at *point* would be standing on something: what looks
    like floor over a pit no one has found counts."""
    told = heights.as_told(snap)
    return any(
        not heights.is_aloft(
            seen, heights.at_height(seen, token, point.square, point.z_ft)
        )
        for seen in ((snap,) if told is snap else (snap, told))
    )


def path_refusal(
    snap: Snapshot, token: Token, path: Sequence[Point], *, judged: bool = False
) -> tuple[int, str] | None:
    """The first step of *path* that *token* can't take, as its end's index
    and why. A step from one surface to another beside it is on foot, however
    far it climbs; what that costs is the rules layer's."""
    for i, (a, b) in enumerate(zip(path, path[1:], strict=False), start=1):
        dc, dr = b.square[0] - a.square[0], b.square[1] - a.square[1]
        if max(abs(dc), abs(dr)) > 1 or a == b:
            return i, NOT_A_STEP
        if not all(snap.on_map(s) for s in _squares(b.square, token.footprint)):
            return i, SOLID
        found = step(snap, a, b, token.footprint, token.token_id)
        if (dc or dr) and stands(snap, token, a) and stands(snap, token, b):
            if heights.through_level(
                snap,
                _squares(a.square, token.footprint),
                a.z_ft,
                _squares(b.square, token.footprint),
                b.z_ft,
            ):
                return i, THROUGH_FLOOR
            ground = _on_foot(snap, a, b, heights.body_ft(token.footprint))
            if ground is not None:
                return i, ground
            # A judged walk was already checked by whoever judged it, on
            # what its walker knew.
            if not judged:
                if _wall_beside(snap, a, b, token.footprint):
                    return i, WALL
                if found.corner_blocked:
                    return i, CORNER
                if found.obstacle is not None and found.obstacle.blocks:
                    return i, OBSTACLE
                if not heights.room_to_stand(
                    snap,
                    _squares(b.square, token.footprint),
                    b.z_ft,
                    heights.body_ft(token.footprint),
                ):
                    return i, TOO_LOW
            continue
        if abs(a.z_ft - b.z_ft) > STEP_FT:
            return i, TOO_STEEP
        low, high = min(a.z_ft, b.z_ft), max(a.z_ft, b.z_ft)
        if not (dc or dr) and any(
            low < top and under < high
            for s in _squares(b.square, token.footprint)
            for under, top, _ in heights.slabs(snap, s)
        ):
            return i, THROUGH_FLOOR
        reason = refusal(found, token.footprint, judged=judged)
        if reason is not None:
            return i, reason
    return None


def held_at(snap: Snapshot, token: Token) -> str | None:
    """Why *token* can't be where it is placed, in the air, or ``None``; what
    the map doesn't hold is no reason."""
    z = heights.z_of(snap, token)
    if token.square is None or z is None or not heights.is_aloft(snap, token):
        return None
    spot = Point(token.square, z)
    return refusal(
        step(snap, spot, spot, token.footprint, token.token_id),
        token.footprint,
        judged=True,
    )


def below_ceiling(snap: Snapshot, token: Token, z_ft: int) -> int:
    """*z_ft*, or as high as *token* gets up against a known ceiling lower than
    that where it is placed."""
    body = heights.body_ft(token.footprint)
    areas = (snap.area_at(s) for s in token_squares(token))
    ceilings = [a.ceiling_ft for a in areas if a is not None and a.ceiling_ft]
    return min([z_ft, *(c - body for c in ceilings)])


def raised(snap: Snapshot, token: Token, up_ft: int) -> Token | None:
    """*token*, standing where it is placed, *up_ft* above the surface there,
    or up against a known ceiling lower than that; ``None`` where something
    else is in the way at that height."""
    under = heights.surface_under(heights.as_told(snap), token)
    if token.square is None or under is None:
        return token
    z = below_ceiling(snap, token, under + up_ft)
    if z <= under:
        return token
    up = heights.at_height(snap, token, token.square, z)
    return None if held_at(snap, up) is not None else up


def _on_foot(snap: Snapshot, a: Point, b: Point, body: int) -> str | None:
    """What stops a step on foot, as the record checks one."""
    here, nxt = a.square, b.square
    if snap.char(nxt) in "# ":
        return SOLID
    if here[0] != nxt[0] and here[1] != nxt[1]:
        return None
    edge = edge_between(here, nxt)
    if edge_fact(snap, edge).blocks and not heights.passes_over(
        snap, edge, a.z_ft, b.z_ft
    ):
        return WALL
    if heights.above_doorway(snap, edge, body, a.z_ft, b.z_ft):
        return WALL
    return None


def _wall_beside(snap: Snapshot, a: Point, b: Point, footprint: int) -> bool:
    """Whether any square of a wide creature steps through a wall on foot;
    going through a doorway, the wall to either side isn't one it crosses."""
    dc, dr = b.square[0] - a.square[0], b.square[1] - a.square[1]
    if footprint == 1 or (dc and dr):
        return False
    pairs = [
        (Point(s, a.z_ft), Point((s[0] + dc, s[1] + dr), b.z_ft))
        for s in _squares(a.square, footprint)
    ]
    doorways = [
        p
        for p in pairs
        if heights.opening(snap, edge_between(p[0].square, p[1].square)) is not None
    ]
    body = heights.body_ft(footprint)
    return any(_on_foot(snap, s, t, body) == WALL for s, t in doorways or pairs)


def _worse(a: bool | None, b: bool | None) -> bool | None:
    if a is True or b is True:
        return True
    return None if a is None or b is None else False


def _higher(
    a: Top | Literal["unknown"], b: Top | Literal["unknown"], *, first: bool
) -> Top | Literal["unknown"]:
    if first:
        return b
    for top in ("full", "unknown"):
        if top in (a, b):
            return top
    return max(a, b)


def _obstacle(
    snap: Snapshot, squares: list[Square], span: tuple[int, int]
) -> Obstacle | None:
    """The thing on *squares* that matters most at *span*: one in the way,
    else one whose unknown top decides, else the tallest passed over. A thing
    passed under is not on the way."""
    found: list[Obstacle] = []
    for f in snap.features:
        if not f.blocks_step:
            continue
        here = [s for s in squares if s in f.squares]
        if not here:
            continue
        met = [heights.in_the_way(snap, f, s, span) for s in here]
        blocks = True if True in met else None if None in met else False
        if blocks is False and all(
            span[1] <= heights.base_ft(snap, f, s) for s in here
        ):
            continue
        top: Top | Literal["unknown"] = f.top_ft if f.top_ft is not None else "full"
        if blocks is None:
            top = "unknown"
        found.append(Obstacle(f.feature_id, top, f.bottom_ft, blocks))
    if not found:
        return None
    rank = {True: 0, None: 1, False: 2}
    return min(
        found,
        key=lambda o: (
            rank[o.blocks],
            -o.top_ft if isinstance(o.top_ft, int) else 0,
        ),
    )


def _occupants(
    snap: Snapshot, squares: list[Square], mover: str | None
) -> tuple[Occupant, ...]:
    here = set(squares)
    out = []
    for t in snap.tokens:
        if t.token_id == mover or not here.intersection(token_squares(t)):
            continue
        z = heights.z_of(snap, t)
        assert z is not None  # noqa: S101 — it covers a square
        out.append(Occupant(t.token_id, t.side, z, t.footprint))
    return tuple(out)


@dataclass(frozen=True)
class MapFlight:
    """The contract's three questions over one snapshot, in its own wire
    terms. Nothing binds it in play yet: the rules layer's side is a separate
    change, and until then a flight in RPG Mode is refused before it starts
    (``docs/architecture/mapper-flight.md``)."""

    snap: Snapshot
    contract: str = CONTRACT

    def position(self, token_id: str) -> dict[str, object] | None:
        found = position(self.snap, token_id)
        return found.wire() if found is not None else None

    def surface_ft(self, square: str) -> int | None:
        return surface_ft(self.snap, coords.parse(square))

    def flight_steps(
        self,
        path: Sequence[dict[str, Any]],
        footprint: int = 1,
        *,
        token_id: str | None = None,
    ) -> list[dict[str, object]]:
        points = [Point(coords.parse(p["square"]), int(p["z_ft"])) for p in path]
        steps = flight_steps(self.snap, points, footprint, token_id=token_id)
        return [s.wire() for s in steps]
