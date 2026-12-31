"""Heights over one revision: what stands where, up and down (issue #211).

Exact feet, no rule. A creature's space is a cube on its footprint, five feet
high for each square across. What the record doesn't hold is answered as
unknown, with the name of the missing fact, never as a guess: a rules layer
that needs it asks, and the answer is saved with ``set_ceiling``,
``set_extent`` or ``set_wall_top`` so it is never asked again.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from afterworlds.mapper.models import (
    FEET_PER_SQUARE,
    Edge,
    Feature,
    Level,
    SetCeiling,
    SetExtent,
    SetWallTop,
    Snapshot,
    Square,
    Token,
    Top,
    door_size,
    token_squares,
)

_SOLID = "# "
#: Levels that may have open space beneath them, so one whose underside the
#: story never gave leaves that space unknown.
OPEN_KINDS = frozenset({"balcony", "platform"})
_PASSABLE = frozenset({"open", "broken"})


@dataclass(frozen=True)
class Missing:
    """A height the record doesn't hold: which fact, of what."""

    fact: Literal["ceiling", "underside", "top", "wall_top"]
    thing: str

    def wire(self) -> dict[str, str]:
        return {"fact": self.fact, "thing": self.thing}


def edge_key(edge: Edge) -> str:
    """A wall line's name in a :class:`Missing` (``"v:8:4"``)."""
    return f"{edge.orient}:{edge.col}:{edge.row}"


# -- surfaces ----------------------------------------------------------------


def levels_at(snap: Snapshot, square: Square) -> list[Level]:
    return [lv for lv in snap.levels if square in lv.squares]


def floor_ft(snap: Snapshot, square: Square) -> int:
    """The lowest place to stand at *square*: a pit's floor, the top of
    whatever is solid from the floor up, or the floor. A level whose
    underside isn't known counts as solid until it is."""
    base = ground_ft(snap, square)
    if not snap.levels:
        return base
    solid = [lv.height_ft for lv in levels_at(snap, square) if lv.underside_ft is None]
    return max([base, *solid])


def ground_ft(snap: Snapshot, square: Square) -> int:
    """The floor itself at *square*, or a pit's, with nothing raised."""
    pit = snap.pit_at(square) if snap.pits else None
    return -pit.depth_ft if pit is not None else 0


def held_over(snap: Snapshot, square: Square, z_ft: int) -> bool:
    """Whether something raised at *square* (a bridge over a pit) has its top
    at *z_ft* or under it."""
    return any(lv.height_ft <= z_ft for lv in levels_at(snap, square))


def slabs(snap: Snapshot, square: Square) -> list[tuple[int, int, Level]]:
    """``(underside, top, level)`` for each level held up over *square*,
    lowest first."""
    if not snap.levels:
        return []
    floor = floor_ft(snap, square)
    out = [
        (lv.underside_ft, lv.height_ft, lv)
        for lv in levels_at(snap, square)
        if lv.underside_ft is not None and lv.height_ft > floor
    ]
    return sorted(out, key=lambda s: s[:2])


def surfaces(snap: Snapshot, square: Square) -> tuple[int, ...]:
    """Every height a creature can stand at on *square*, lowest first."""
    return tuple(
        sorted({floor_ft(snap, square), *(top for _, top, _ in slabs(snap, square))})
    )


def surface_ft(
    snap: Snapshot, square: Square, below_ft: int | None = None
) -> int | None:
    """The highest surface at *square*, or with *below_ft* the highest at or
    below that height (the lowest there is, when none is: a point inside
    something solid is below its surface). ``None`` for rock or off the map."""
    if snap.char(square) in _SOLID:
        return None
    found = surfaces(snap, square)
    if below_ft is None:
        return found[-1]
    under = [h for h in found if h <= below_ft]
    return under[-1] if under else found[0]


def _under(snap: Snapshot, squares: Iterable[Square], z_ft: int) -> int:
    """The surface under a footprint at *z_ft*: the highest of its squares'."""
    out = []
    for s in squares:
        found = surfaces(snap, s)
        under = [h for h in found if h <= z_ft]
        out.append(under[-1] if under else found[0])
    return max(out)


def _top_of(snap: Snapshot, squares: Iterable[Square]) -> int:
    return max(surfaces(snap, s)[-1] for s in squares)


# -- creatures ---------------------------------------------------------------


def body_ft(footprint: int) -> int:
    """How high a creature's space is: a cube on its footprint."""
    return footprint * FEET_PER_SQUARE


def z_of(snap: Snapshot, token: Token) -> int | None:
    """The bottom of *token*'s space in feet; ``None`` while it has no
    square."""
    if token.square is None:
        return None
    if token.z_ft is not None:
        return token.z_ft
    return _top_of(snap, token_squares(token))


def as_told(snap: Snapshot) -> Snapshot:
    """*snap* without the pits no one has found: the floor as the party, and
    the story told to it, takes it to be."""
    if not any(p.hidden for p in snap.pits):
        return snap
    return snap.model_copy(update={"pits": tuple(p for p in snap.pits if not p.hidden)})


def surface_under(snap: Snapshot, token: Token) -> int | None:
    """The surface beneath *token* (what it stands on, or would land on)."""
    z = z_of(snap, token)
    return None if z is None else _under(snap, token_squares(token), z)


def is_aloft(snap: Snapshot, token: Token) -> bool:
    """Whether *token* is in the air: placed, and on no surface."""
    z = z_of(snap, token)
    return z is not None and z != surface_under(snap, token)


def span_ft(snap: Snapshot, token: Token) -> tuple[int, int] | None:
    """``(bottom, top)`` of *token*'s space. One standing across uneven
    ground takes from the lowest square under it to its full height above
    the highest; a pit beside its feet is not under them."""
    z = z_of(snap, token)
    if z is None:
        return None
    low = z
    if token.z_ft is None:
        tops = ((s, surfaces(snap, s)[-1]) for s in token_squares(token))
        low = min([z, *(top for s, top in tops if not over_pit(snap, s, top))])
    return low, z + body_ft(token.footprint)


def at_height(snap: Snapshot, token: Token, square: Square, z_ft: int) -> Token:
    """*token* at *square* with its bottom at *z_ft*, as the record keeps it:
    no height for one on its square's top surface."""
    placed = token.model_copy(update={"square": square, "z_ft": None})
    standing = _top_of(snap, token_squares(placed))
    return placed.model_copy(update={"z_ft": None if z_ft == standing else z_ft})


def footing(snap: Snapshot, squares: Sequence[Square], near_ft: int, body: int) -> int:
    """The surface a creature *body* feet high steps onto at *squares* from
    *near_ft*: the nearest one it has the height to stand on, the lower of
    two as near. With no room on any but the top, the top."""
    each = [surfaces(snap, s) for s in squares]
    top = max(found[-1] for found in each)
    if all(len(found) == 1 for found in each):
        return top
    options = footholds(snap, squares)
    fits = [h for h in options if room_to_stand(snap, squares, h, body)]
    return min(fits or [top], key=lambda h: (abs(h - near_ft), h))


def footholds(snap: Snapshot, squares: Sequence[Square]) -> frozenset[int]:
    """Every height a creature covering *squares* could stand at: on the
    highest surface under it."""
    return frozenset(
        _under(snap, squares, h) for s in squares for h in surfaces(snap, s)
    )


def clear_of_levels(
    snap: Snapshot, squares: Iterable[Square], z_ft: int, body: int
) -> bool:
    """Whether no raised level cuts through a space *body* feet high whose
    bottom is at *z_ft* over *squares*."""
    return not any(
        low < z_ft + body and z_ft < high
        for s in squares
        for low, high, _ in slabs(snap, s)
    )


def room_to_stand(
    snap: Snapshot, squares: Sequence[Square], z_ft: int, body: int
) -> bool:
    """Whether a creature *body* feet high has the height to stand at *z_ft*
    on *squares*: no raised level cuts through it, and above the floor no
    known ceiling does (one lower than a creature on the floor is a crawl the
    rules or the story judge)."""
    if not clear_of_levels(snap, squares, z_ft, body):
        return False
    if z_ft <= max(ground_ft(snap, s) for s in squares):
        return True
    areas = (snap.area_at(s) for s in squares)
    return not any(
        a is not None and a.ceiling_ft is not None and a.ceiling_ft < z_ft + body
        for a in areas
    )


def through_level(
    snap: Snapshot,
    a: Iterable[Square],
    a_ft: int,
    b: Iterable[Square],
    b_ft: int,
) -> bool:
    """Whether a climb on foot between squares *a*, *a_ft* up, and *b*, *b_ft*
    up, goes through a raised level: one over the lower of the two, where the
    climb is, with its underside between them. Up from beside a balcony, or
    down to beside it, meets none."""
    low, high = min(a_ft, b_ft), max(a_ft, b_ft)
    if low == high or not snap.levels:
        return False
    lower = a if a_ft < b_ft else b
    return any(low <= under <= high for s in lower for under, _, _ in slabs(snap, s))


def cramped(snap: Snapshot, token: Token) -> bool:
    """Whether *token* stands where it hasn't the height to."""
    z = z_of(snap, token)
    if z is None or is_aloft(snap, token):
        return False
    body = body_ft(token.footprint)
    return not room_to_stand(snap, token_squares(token), z, body)


def crossing_heights(
    snap: Snapshot,
    token: Token,
    route: Sequence[Square],
    surfaces_: Mapping[Square, int] | None = None,
) -> tuple[int, ...]:
    """As :func:`walked_heights`, for a mover that jumps the pits on its way:
    over one it doesn't start in, it is as high as before it, unless it walks
    a level that crosses the pit (:func:`bridge_ft`)."""
    chosen = surfaces_ or {}
    body = body_ft(token.footprint)
    out: list[int] = []
    start = snap.pit_at(route[0]) if route else None
    inside = False
    here = token
    for i, square in enumerate(route):
        pit = snap.pit_at(square)
        if i and pit is not None and not (inside and pit == start):
            under = token_squares(token.model_copy(update={"square": square}))
            way = [s for s in under if snap.on_map(s)]
            on = bridge_ft(snap, square, way, out[-1], body, chosen.get(square))
            out.append(out[-1] if on is None else on)
            inside = False
            continue
        if i:
            here = at_height(snap, token, route[i - 1], out[-1])
        step = route[max(0, i - 1) : i + 1]
        out.append(walked_heights(snap, here, step, chosen)[-1])
        inside = (inside or not i) and over_pit(snap, square, out[-1])
    return tuple(out)


def over_pit(snap: Snapshot, square: Square, z_ft: int) -> bool:
    """Whether what is beneath someone *z_ft* up at *square* is a pit's floor,
    with no level across the pit to hold them."""
    pit = snap.pit_at(square) if snap.pits else None
    return pit is not None and surface_ft(snap, square, z_ft) == -pit.depth_ft


def bridge_ft(
    snap: Snapshot,
    square: Square,
    squares: Sequence[Square],
    near_ft: int,
    body: int,
    chosen: int | None = None,
) -> int | None:
    """How high the level is that carries a walker *near_ft* up across the pit
    at *square* (their space covers *squares*): the one *chosen*, or one no
    more than a step up or down; one solid down to the pit's floor leaves no
    pit there. ``None`` when it is the pit that is crossed, so it is
    jumped."""
    if chosen is not None:
        return None if over_pit(snap, square, chosen) else chosen
    if not levels_at(snap, square):
        return None
    z = footing(snap, squares, near_ft, body)
    if over_pit(snap, square, z):
        return None
    open_beneath = over_pit(snap, square, floor_ft(snap, square))
    return None if open_beneath and abs(z - near_ft) > FEET_PER_SQUARE else z


def walked_heights(
    snap: Snapshot,
    token: Token,
    route: Sequence[Square],
    surfaces_: Mapping[Square, int] | None = None,
) -> tuple[int, ...]:
    """The height at each square of *route* for *token* walking it from where
    it is: on each square the surface nearest the last, or the one
    *surfaces_* names for that square."""
    chosen = surfaces_ or {}
    body = body_ft(token.footprint)
    here = z_of(snap, token)
    out: list[int] = []
    for i, square in enumerate(route):
        squares = token_squares(token.model_copy(update={"square": square}))
        if any(not snap.on_map(s) for s in squares):
            squares = [square]
        if i == 0 and here is not None and square == token.square:
            z = here
        elif square in chosen:
            z = chosen[square]
        else:
            z = footing(snap, squares, here if here is not None else 0, body)
        out.append(z)
        here = z
    return tuple(out)


def walked_to(
    snap: Snapshot,
    token: Token,
    route: Sequence[Square],
    surfaces_: Mapping[Square, int] | None = None,
) -> Token:
    """*token* at the end of *route* walked from where it is; in the pit, when
    the route ends over one."""
    if not route:
        return token
    z = crossing_heights(snap, token, route, surfaces_)[-1]
    there = at_height(snap, token, route[-1], z)
    under = surface_under(snap, there)
    return there if under in (None, z) else at_height(snap, token, route[-1], under)


def overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """Whether two heights ranges share any space (touching is not)."""
    return a[0] < b[1] and b[0] < a[1]


def sharing_space(snap: Snapshot, token: Token) -> list[Token]:
    """The other tokens whose space *token*'s overlaps where it is placed:
    the same square and the same height."""
    mine, span = set(token_squares(token)), span_ft(snap, token)
    out = []
    for t in snap.tokens:
        if t.token_id == token.token_id or not mine.intersection(token_squares(t)):
            continue
        theirs = span_ft(snap, t)
        if span is None or theirs is None or overlaps(span, theirs):
            out.append(t)
    return out


def distance_between_ft(snap: Snapshot, a: Token, b: Token) -> int | None:
    """The distance between two creatures' spaces, up and down included: the
    larger of the squares between them, counted as the grid counts them, and
    the height between them, which is 5 ft when one is just above the other
    and the exact space between plus 5 ft otherwise. On level ground it is
    the grid distance. ``None`` when either has no square."""
    one, other = token_squares(a), token_squares(b)
    first, second = span_ft(snap, a), span_ft(snap, b)
    if first is None or second is None:
        return None
    across = min(max(abs(p[0] - q[0]), abs(p[1] - q[1])) for p in one for q in other)
    return max(across * FEET_PER_SQUARE, rise_between_ft(first, second))


def rise_between_ft(a: tuple[int, int], b: tuple[int, int]) -> int:
    """The up-and-down part of :func:`distance_between_ft`."""
    if overlaps(a, b):
        return 0
    return max(a[0] - b[1], b[0] - a[1]) + FEET_PER_SQUARE


# -- what fills the space ------------------------------------------------------


def base_ft(snap: Snapshot, feature: Feature, square: Square) -> int:
    """Where a thing's bottom is at *square*: its underside, or the floor."""
    if feature.bottom_ft is not None:
        return feature.bottom_ft
    return floor_ft(snap, square)


def hangs_unknown(feature: Feature) -> bool:
    """A beam overhead whose underside the story never gave."""
    return feature.kind == "beam" and feature.bottom_ft is None


def unknown_height(feature: Feature) -> Missing:
    """The height of *feature* that :func:`in_the_way` turned on."""
    if hangs_unknown(feature):
        return Missing("underside", feature.feature_id)
    return Missing("top", feature.feature_id)


def in_the_way(
    snap: Snapshot, feature: Feature, square: Square, span: tuple[int, int]
) -> bool | None:
    """Whether *feature*, which can't be stepped through, takes up space at
    *square* within *span*; ``None`` when that turns on its unknown top."""
    low, high = span
    if isinstance(feature.top_ft, int) and low >= feature.top_ft:
        return False
    if hangs_unknown(feature):
        # Overhead, the story said, but not how far: anyone on the floor
        # or on something raised walks beneath it.
        under = [h for h in surfaces(snap, square) if h <= low]
        return False if not under or under[-1] == low else None
    base = base_ft(snap, feature, square)
    if high <= base:
        return False
    if feature.top_ft == "full" or low <= base:
        return True  # its bottom is within them, however high it goes
    if feature.top_ft is None:
        if any(base < under <= low for under, _, _ in slabs(snap, square)):
            return False  # it stands beneath the level they are on
        return None
    return True


def thing_blocking(
    snap: Snapshot, square: Square, span: tuple[int, int]
) -> Feature | None:
    """A thing a creature filling *span* at *square* can't step through; one
    whose top isn't known counts."""
    return next(
        (
            f
            for f in snap.features
            if f.blocks_step
            and square in f.squares
            and in_the_way(snap, f, square, span) is not False
        ),
        None,
    )


def blocks_standing(snap: Snapshot, square: Square, footprint: int = 1) -> bool:
    """Whether a thing there keeps a creature from standing at *square*: one
    overhead that leaves it the height doesn't."""
    floor = floor_ft(snap, square)
    return thing_blocking(snap, square, (floor, floor + body_ft(footprint))) is not None


@dataclass(frozen=True)
class Headroom:
    """What is above a point: open sky, a ceiling (or the underside of
    something held up) at a height, or not known."""

    kind: Literal["open", "ceiling", "unknown"]
    ceiling_ft: int | None = None
    missing: tuple[Missing, ...] = ()

    def wire(self) -> dict[str, object]:
        if self.kind == "ceiling":
            return {"kind": "ceiling", "ceiling_ft": self.ceiling_ft}
        return {"kind": self.kind}


def headroom(
    snap: Snapshot, squares: Iterable[Square], z_ft: int, body: int
) -> Headroom:
    """What is above a creature *body* feet high at *z_ft* on *squares*. A
    known ceiling too low for it is the answer even where another height is
    unknown; otherwise an unknown one is."""
    known: list[int] = []
    missing: list[Missing] = []
    for square in squares:
        area = snap.area_at(square)
        overhead = [low for low, high, _ in slabs(snap, square) if z_ft < high]
        known += overhead
        if overhead and (area is None or area.ceiling_ft is None):
            pass  # the ceiling is above what is known to be overhead
        elif area is None:
            missing.append(Missing("ceiling", ""))
        elif area.ceiling_ft is not None:
            known.append(area.ceiling_ft)
        elif area.indoors and not area.open_above:
            missing.append(Missing("ceiling", area.area_id))
        for lv in levels_at(snap, square):
            if (
                lv.underside_ft is None
                and lv.kind in OPEN_KINDS
                and z_ft < lv.height_ft
            ):
                missing.append(Missing("underside", lv.level_id))
    lowest = min(known, default=None)
    if lowest is not None and lowest < z_ft + body:
        return Headroom("ceiling", lowest)
    if missing:
        return Headroom("unknown", None, tuple(dict.fromkeys(missing)))
    if lowest is not None:
        return Headroom("ceiling", lowest)
    return Headroom("open")


# -- walls and doors -------------------------------------------------------------


@dataclass(frozen=True)
class LineFact:
    """What a creature filling some span meets crossing one grid line."""

    #: ``None``: it turns on a height the record doesn't hold.
    blocked: bool | None
    #: Something stands on the line: a wall, a shut door, or the wall over an
    #: open one.
    crossed: bool = False
    top_ft: Top | None = None
    #: The open doorway passed through, if any.
    door: Feature | None = None
    missing: tuple[Missing, ...] = ()


def wall_top(snap: Snapshot, edge: Edge) -> Top | None:
    """How high the wall on *edge* reaches: the story's height, all the way
    up beside an indoor space, or ``None`` when nothing says."""
    stated = snap.wall_top(edge)
    if stated is not None:
        return stated
    for side in edge.sides():
        area = snap.area_at(side)
        if area is not None and area.indoors:
            return "full"
    return None


def passes_over(snap: Snapshot, edge: Edge, *z_ft: int) -> bool:
    """Whether someone going across *edge* on foot, with their feet at
    *z_ft* on either side, walks above the wall there: only one known to end
    below them both."""
    top = wall_top(snap, edge) if snap.wall_tops else None
    return isinstance(top, int) and min(z_ft) >= top


def above_doorway(snap: Snapshot, edge: Edge, body: int, *z_ft: int) -> bool:
    """Whether someone *body* feet high going across *edge* on foot, with
    their feet at *z_ft* on either side, meets the wall over the door there
    and not its opening. On the threshold no one does: whether they fit
    through is Sojourn's."""
    door = snap.door_at(edge)
    if door is None or door.hidden:
        return False
    # A step up or down is taken on the threshold; a climb is on the lower
    # side, so the line itself is crossed at the height of the higher.
    climbs = max(z_ft) - min(z_ft) > FEET_PER_SQUARE
    at, sill = max(z_ft) if climbs else min(z_ft), sill_ft(snap, door)
    if body > FEET_PER_SQUARE:
        # A big creature's feet are on its highest square, which may be a
        # step up beside the door.
        sill = max(sill, min(at, sill + FEET_PER_SQUARE))
    if at <= sill or at + body <= sill + door_size(door)[1]:
        return False
    return not no_lintel(snap, edge, door) and not passes_over(snap, edge, at)


def no_lintel(snap: Snapshot, edge: Edge, door: Feature) -> bool:
    """Whether the wall *door* stands in is known to end no higher than its
    opening, so nothing is over it."""
    top = wall_top(snap, edge) if snap.wall_tops else None
    return isinstance(top, int) and top <= sill_ft(snap, door) + door_size(door)[1]


def sill_ft(snap: Snapshot, door: Feature) -> int:
    """The bottom of a door's opening: its raised sill, or the floor it
    opens on (the higher of its two sides')."""
    if door.bottom_ft is not None:
        return door.bottom_ft
    if door.edge is None:
        return 0
    return max(
        (max(0, floor_ft(snap, s)) for s in door.edge.sides() if snap.on_map(s)),
        default=0,
    )


def opening(snap: Snapshot, edge: Edge) -> Feature | None:
    """The doorway standing open on *edge*, if one does."""
    door = snap.door_at(edge)
    if door is None or door.hidden or door.state not in _PASSABLE:
        return None
    return door


def line_fact(
    snap: Snapshot, edge: Edge, span: tuple[int, int], *, level: bool = True
) -> LineFact:
    """What a creature filling *span* meets crossing *edge*. Not *level*, it
    rises or sinks as it crosses, and *span* takes in both ends."""
    in_range = (
        0 <= edge.row <= snap.height and 0 <= edge.col < snap.width
        if edge.orient == "h"
        else 0 <= edge.row < snap.height and 0 <= edge.col <= snap.width
    )
    door = snap.door_at(edge)
    shown = door if door is not None and not door.hidden else None
    standing = in_range and snap.wall(edge)
    if shown is None and not standing:
        return LineFact(False)
    low, high = span
    top = wall_top(snap, edge)
    if isinstance(top, int) and low >= top:
        return LineFact(False, crossed=standing or shown is not None, top_ft=top)
    if shown is not None and opening(snap, edge) is not None:
        sill = sill_ft(snap, shown)
        if low == sill and level:
            # On the threshold: whoever walks through a doorway passes,
            # and whether it is too small for them is Sojourn's.
            return LineFact(False, door=shown)
        if low >= sill and (
            high <= sill + door_size(shown)[1] or no_lintel(snap, edge, shown)
        ):
            return LineFact(False, door=shown)
    if top is None:
        floors = [
            floor_ft(snap, s)
            for s in edge.sides()
            if snap.on_map(s) and snap.char(s) not in _SOLID
        ]
        shut = shown is not None and opening(snap, edge) is None
        if shut and shown is not None:
            # A shut door stands as high as its opening, whatever the wall.
            floors.append(sill_ft(snap, shown) + door_size(shown)[1] - 1)
        if low <= max([0, *floors]):
            return LineFact(True, crossed=True)
        return LineFact(
            None, crossed=True, missing=(Missing("wall_top", edge_key(edge)),)
        )
    return LineFact(True, crossed=True, top_ft=top)


def _line_between(a: Square, b: Square) -> Edge:
    if a[1] == b[1]:
        return Edge(orient="v", col=max(a[0], b[0]), row=a[1])
    return Edge(orient="h", col=a[0], row=max(a[1], b[1]))


def _cell_blocks(
    snap: Snapshot, square: Square, span: tuple[int, int]
) -> tuple[bool | None, tuple[Missing, ...]]:
    """Whether the square beside a diagonal step fills the corner."""
    if snap.char(square) in _SOLID:
        return True, ()
    found: bool | None = False
    missing: list[Missing] = []
    for f in snap.features:
        if not f.blocks_step or square not in f.squares:
            continue
        meets = in_the_way(snap, f, square, span)
        if meets:
            return True, ()
        if meets is None:
            found = None
            missing.append(unknown_height(f))
    return found, tuple(missing)


def corner_fact(
    snap: Snapshot, a: Square, b: Square, span: tuple[int, int]
) -> tuple[bool | None, tuple[Missing, ...]]:
    """Whether a diagonal step from *a* to *b* cuts a corner something fills
    at that height: a wall or a door's frame on one of the four lines that
    meet there, or a square beside the step that is solid or holds a thing
    that can't be stepped through. ``None`` when an unknown height decides."""
    n1, n2 = (b[0], a[1]), (a[0], b[1])
    unknown: list[Missing] = []
    for x, y in ((a, n1), (a, n2), (n1, b), (n2, b)):
        edge = _line_between(x, y)
        if snap.door_at(edge) is None and not _wall_on(snap, edge):
            continue
        top = wall_top(snap, edge)
        if isinstance(top, int) and span[0] >= top:
            continue
        if top is None and span[0] > max(
            [0, *(floor_ft(snap, s) for s in (x, y) if snap.on_map(s))]
        ):
            unknown.append(Missing("wall_top", edge_key(edge)))
            continue
        return True, ()
    for n in (n1, n2):
        blocks, missing = _cell_blocks(snap, n, span)
        if blocks:
            return True, ()
        unknown.extend(missing)
    return (None, tuple(dict.fromkeys(unknown))) if unknown else (False, ())


def _wall_on(snap: Snapshot, edge: Edge) -> bool:
    if edge.orient == "h":
        inside = 0 <= edge.row <= snap.height and 0 <= edge.col < snap.width
    else:
        inside = 0 <= edge.row < snap.height and 0 <= edge.col <= snap.width
    return inside and snap.wall(edge)


# -- answers -------------------------------------------------------------------


def _wall_run(snap: Snapshot, edge: Edge) -> tuple[Edge, ...]:
    """The wall *edge* is part of: the lines that run on from it, straight
    and unbroken, between the same two spaces."""

    def beside(e: Edge) -> tuple[str | None, ...]:
        areas = (snap.area_at(s) for s in e.sides())
        return tuple(a.area_id if a is not None else None for a in areas)

    def stands(e: Edge) -> bool:
        across, down = (e.col, e.row) if e.orient == "h" else (e.row, e.col)
        length = snap.width if e.orient == "h" else snap.height
        depth = snap.height if e.orient == "h" else snap.width
        return across < length and down <= depth and snap.wall(e)

    run = [edge]
    for way in (-1, 1):
        i = way
        while True:
            try:
                nxt = edge.along(i)
            except ValueError:
                break  # off the map
            if not stands(nxt) or beside(nxt) != beside(edge):
                break
            run.append(nxt)
            i += way
    return tuple(sorted(run, key=lambda e: (e.row, e.col)))


def answered(
    snap: Snapshot, missing: Missing, feet: int | None, *, base_revision: int
) -> SetCeiling | SetExtent | SetWallTop:
    """The update that saves an answer to *missing*, so it isn't asked again:
    *feet*, or ``None`` for no end (open to the sky; a wall or a thing no one
    passes over). A wall's is saved for the whole of it."""
    if missing.fact == "ceiling":
        return SetCeiling(
            base_revision=base_revision,
            area_id=missing.thing,
            ceiling_ft=feet,
            open_above=feet is None,
        )
    top: Top = "full" if feet is None else feet
    if missing.fact == "wall_top":
        orient, col, row = missing.thing.split(":")
        edge = Edge(orient=orient, col=int(col), row=int(row))  # type: ignore[arg-type]
        return SetWallTop(
            base_revision=base_revision, edges=_wall_run(snap, edge), top_ft=top
        )
    if missing.fact == "top":
        return SetExtent(
            base_revision=base_revision, thing_id=missing.thing, top_ft=top
        )
    if feet is None:
        raise ValueError("an underside is so many feet up")
    return SetExtent(
        base_revision=base_revision, thing_id=missing.thing, bottom_ft=feet
    )
