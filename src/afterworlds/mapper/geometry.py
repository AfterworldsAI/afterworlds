"""Geometric queries over one revision (issue #211). Decides nothing.

Every query reads one :class:`~afterworlds.mapper.models.Snapshot`. Callers
that must see only what the Sojourner knows pass the player projection
(:func:`afterworlds.mapper.views.player_snapshot`) instead of the truth, so a
preview and the true resolution run the same code.

Sight runs on a doubled grid: square ``(c, r)`` is cell ``(2c+1, 2r+1)``,
the line above it ``(2c+1, 2r)``, the line left of it ``(2c, 2r+1)`` and
grid points ``(2c, 2r)``, so walls on grid lines block it (data model, Light
and sight). python-tcod computes field of view and lines.

Where the record holds a height that matters (a raised level, a pit, a wall
or thing with a known top, a door's opening, a creature in the air), sight is
checked up and down too: from the viewer's eyes to four points up the target.
What is only as high as it is known to be blocks only that far; what has no
known height blocks as it does on a flat map, and is named in
:attr:`SightLine.unknown` when a height would settle it. A map with none of
these gives exactly the flat answers.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

import numpy as np
import numpy.typing as npt
import tcod.los
import tcod.map
from tcod import libtcodpy

from afterworlds.mapper import heights
from afterworlds.mapper.models import (
    DOOR_KINDS,
    FEET_PER_SQUARE,
    Edge,
    Feature,
    Snapshot,
    Square,
    Token,
    door_lines,
    door_size,
    token_squares,
)

_SOLID = frozenset("# ")
_PASSABLE_DOOR_STATES = frozenset({"open", "broken"})
_COVER_ORDER = ("none", "half", "three_quarters", "full")


def chebyshev(a: Square, b: Square) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def distance_ft(a: Square, b: Square) -> int:
    """Grid distance: every step, diagonal or not, is one 5-ft square."""
    return chebyshev(a, b) * FEET_PER_SQUARE


def distance_to_token_ft(square: Square, token: Token) -> int | None:
    """The grid distance from a square to *token*, across only: the distance
    between two creatures, up and down included, is
    :func:`afterworlds.mapper.heights.distance_between_ft`."""
    squares = token_squares(token)
    if not squares:
        return None
    return min(distance_ft(square, s) for s in squares)


def edge_between(a: Square, b: Square) -> Edge:
    """The grid line between two orthogonally adjacent squares."""
    (ac, ar), (bc, br) = a, b
    if br == ar and bc == ac + 1:
        return Edge(orient="v", col=bc, row=ar)
    if br == ar and bc == ac - 1:
        return Edge(orient="v", col=ac, row=ar)
    if bc == ac and br == ar + 1:
        return Edge(orient="h", col=ac, row=br)
    if bc == ac and br == ar - 1:
        return Edge(orient="h", col=ac, row=ar)
    raise ValueError(f"{a} and {b} are not orthogonally adjacent")


@dataclass(frozen=True)
class EdgeFact:
    edge: Edge
    wall: bool
    door: Feature | None

    @property
    def blocks(self) -> bool:
        """Blocks a step geometrically: a wall with no door, or a door that is
        not open or broken, or a hidden secret door (still a wall)."""
        if self.door is not None and not self.door.hidden:
            return self.door.state not in _PASSABLE_DOOR_STATES
        return self.wall


def edge_fact(snap: Snapshot, edge: Edge) -> EdgeFact:
    in_range = (
        0 <= edge.row <= snap.height and 0 <= edge.col < snap.width
        if edge.orient == "h"
        else 0 <= edge.row < snap.height and 0 <= edge.col <= snap.width
    )
    wall = snap.wall(edge) if in_range else False
    return EdgeFact(edge=edge, wall=wall, door=snap.door_at(edge))


@dataclass(frozen=True)
class StepFacts:
    """What one step touches. ``crossed`` is the line an orthogonal step
    crosses; ``corner`` the four lines meeting at the grid point a diagonal
    step passes, and ``flanks`` its two orthogonal neighbours."""

    start: Square
    end: Square
    diagonal: bool
    crossed: EdgeFact | None
    corner: tuple[EdgeFact, ...]
    flanks: tuple[Square, Square] | None
    end_char: str
    on_map: bool
    rise_ft: int
    pit_id: str | None
    occupants: tuple[str, ...]


def step_facts(snap: Snapshot, start: Square, end: Square) -> StepFacts:
    dx, dy = end[0] - start[0], end[1] - start[1]
    if max(abs(dx), abs(dy)) != 1:
        raise ValueError(f"{start} -> {end} is not one step")
    diagonal = dx != 0 and dy != 0
    crossed: EdgeFact | None = None
    corner: tuple[EdgeFact, ...] = ()
    flanks: tuple[Square, Square] | None = None
    if diagonal:
        n1 = (start[0] + dx, start[1])
        n2 = (start[0], start[1] + dy)
        flanks = (n1, n2)
        corner = tuple(
            edge_fact(snap, edge_between(a, b))
            for a, b in ((start, n1), (start, n2), (n1, end), (n2, end))
        )
    else:
        crossed = edge_fact(snap, edge_between(start, end))
    pit = snap.pit_at(end)
    return StepFacts(
        start=start,
        end=end,
        diagonal=diagonal,
        crossed=crossed,
        corner=corner,
        flanks=flanks,
        end_char=snap.char(end),
        on_map=snap.on_map(end),
        rise_ft=snap.height_at(end) - snap.height_at(start),
        pit_id=pit.pit_id if pit is not None else None,
        occupants=tuple(t.token_id for t in snap.tokens if end in token_squares(t)),
    )


def route_facts(snap: Snapshot, route: tuple[Square, ...]) -> list[StepFacts]:
    """Per-step geometry of a route that starts at ``route[0]``."""
    return [step_facts(snap, a, b) for a, b in zip(route, route[1:], strict=False)]


def leaves_distance(
    snap: Snapshot,
    mover: Token,
    path: Sequence[tuple[Square, int | None]],
    around: Token,
    distance_ft_: int,
) -> int | None:
    """The index of the first step that takes *mover* along *path* (each
    square with its height, ``None`` for the square's surface) from within
    *distance_ft_* of *around* to beyond it, up and down included: straight
    up counts (Sojourn supplies the distance and decides what crossing it
    means)."""

    def gap(square: Square, z_ft: int | None) -> int | None:
        placed = mover.model_copy(update={"square": square, "z_ft": z_ft})
        return heights.distance_between_ft(snap, placed, around)

    for i, (a, b) in enumerate(zip(path, path[1:], strict=False)):
        before, after = gap(*a), gap(*b)
        if before is None or after is None:
            return None
        if before <= distance_ft_ < after:
            return i
    return None


# -- sight -----------------------------------------------------------------


def _square_cell(square: Square) -> tuple[int, int]:
    return 2 * square[0] + 1, 2 * square[1] + 1


def transparency(snap: Snapshot, *, limited: bool = True) -> npt.NDArray[np.bool_]:
    """The doubled grid, indexed ``[y, x]``; True where sight passes. Without
    *limited*, what is known to reach only so high (or to hang above the
    floor) is left out, for :class:`_Relief` to judge."""
    w2, h2 = 2 * snap.width + 1, 2 * snap.height + 1
    grid = np.ones((h2, w2), dtype=bool)
    for r in range(snap.height):
        for c in range(snap.width):
            if snap.terrain[r][c] in _SOLID:
                grid[2 * r + 1, 2 * c + 1] = False
    for f in snap.features:
        if f.blocks_sight == "full" and (limited or not _limited_thing(f)):
            for c, r in f.squares:
                grid[2 * r + 1, 2 * c + 1] = False
    for r in range(snap.height + 1):
        for c in range(snap.width):
            edge = Edge(orient="h", col=c, row=r)
            if not edge_fact(snap, edge).blocks:
                continue
            if not limited and isinstance(heights.wall_top(snap, edge), int):
                continue
            grid[2 * r, 2 * c + 1] = False
            grid[2 * r, 2 * c] = False
            grid[2 * r, 2 * c + 2] = False
    for r in range(snap.height):
        for c in range(snap.width + 1):
            edge = Edge(orient="v", col=c, row=r)
            if not edge_fact(snap, edge).blocks:
                continue
            if not limited and isinstance(heights.wall_top(snap, edge), int):
                continue
            grid[2 * r + 1, 2 * c] = False
            grid[2 * r, 2 * c] = False
            grid[2 * r + 2, 2 * c] = False
    return grid


def _capped(snap: Snapshot) -> Snapshot:
    """*snap* for sight: a thing of unknown height that stands beneath a
    raised level reaches no higher than that level, so it hides no one on
    top. One beneath levels of two heights is a piece under each."""
    if not any(lv.underside_ft is not None for lv in snap.levels):
        return snap
    out: list[Feature] = []
    for f in snap.features:
        if f.top_ft is not None or heights.hangs_unknown(f):
            out.append(f)
            continue
        pieces: dict[int | None, list[Square]] = {}
        for s in f.squares:
            pieces.setdefault(_cap(snap, f, s), []).append(s)
        if not any(top is not None for top in pieces):
            out.append(f)
            continue
        out += [
            f.model_copy(update={"squares": tuple(squares), "top_ft": top})
            for top, squares in pieces.items()
        ]
    return snap.model_copy(update={"features": tuple(out)})


def _cap(snap: Snapshot, feature: Feature, square: Square) -> int | None:
    base = heights.base_ft(snap, feature, square)
    over = (low for low, _, _ in heights.slabs(snap, square) if low > base)
    return min(over, default=None)


def screens_by_height(feature: Feature) -> bool:
    """Whether how much *feature* covers is worked out from how high it is
    (``SightLine.screened``), not taken from its ``cover_geometry``."""
    return feature.blocks_sight == "full" and _limited_thing(feature)


def _limited_thing(feature: Feature) -> bool:
    return isinstance(feature.top_ft, int) or feature.bottom_ft is not None


_LOW, _HIGH = float("-inf"), float("inf")
#: Where up a target the four lines of sight go, as parts of its height.
_AIM = (1 / 8, 3 / 8, 5 / 8, 7 / 8)
#: How far up a creature its eyes are.
_EYES = 0.8
#: How thick a floor whose underside nobody gave is, for sight past it.
_THIN_FT = 1
#: A thing of unknown height is taken as reaching past anyone
#: standing beside it; only a line above that turns on the height.
_STANDING_FT = 5


@dataclass(frozen=True)
class _Part:
    """Something between *low* and *high* feet in one cell."""

    low: float
    high: float
    what: str
    #: Ground and raised levels, by level: a square is seen by its own top.
    level: str | None = None
    #: Whether a flat map blocks the whole cell for it: a wall or a thing
    #: that only its known height lets anyone see past.
    flat: bool = False


class _Relief:
    """What a snapshot holds that blocks sight only between two heights."""

    def __init__(self, snap: Snapshot) -> None:
        self.snap = snap
        self.cells: dict[tuple[int, int], tuple[_Part, ...]] = {}
        self.things: dict[Square, list[_Part]] = {}
        self.lines: dict[tuple[int, int], list[_Part]] = {}
        for f in snap.features:
            if screens_by_height(f):
                top = f.top_ft if isinstance(f.top_ft, int) else _HIGH
                for s in f.squares:
                    low = f.bottom_ft if f.bottom_ft is not None else _LOW
                    part = _Part(low, top, "solid", flat=True)
                    self.things.setdefault(s, []).append(part)
            if is_door(f) and not f.hidden:
                sill = heights.sill_ft(snap, f)
                for e in door_lines(f):
                    if edge_fact(snap, e).blocks:
                        continue
                    wall = heights.wall_top(snap, e)
                    high = float(wall) if isinstance(wall, int) else _HIGH
                    top = sill + door_size(f)[1]
                    if high > top:
                        self._stand(e, _Part(top, high, "wall"))
                    if sill:
                        self._stand(e, _Part(_LOW, sill, "wall"))
        for w in snap.wall_tops:
            if isinstance(w.top_ft, int) and edge_fact(snap, w.edge).blocks:
                self._stand(w.edge, _Part(_LOW, w.top_ft, "wall", flat=True))
        self.uneven = any(lv.squares for lv in snap.levels) or any(
            p.squares for p in snap.pits
        )
        self.flat = [
            (cell, p.low, p.high)
            for cell, parts in (
                *self.lines.items(),
                *((_square_cell(sq), parts) for sq, parts in self.things.items()),
            )
            for p in parts
            if p.flat
        ]
        self.open = transparency(snap, limited=False)
        self.whole = transparency(snap) if self.flat else self.open
        #: The cells that hold anything besides level floor.
        self.rough = np.zeros(self.open.shape, dtype=np.bool_)
        for x, y in self.lines:
            self.rough[y, x] = True
        raised = (s for lv in snap.levels for s in lv.squares)
        dug = (s for p in snap.pits for s in p.squares)
        for c, r in (*raised, *dug):
            self.rough[2 * r : 2 * r + 3, 2 * c : 2 * c + 3] = True
        for c, r in self.things:
            self.rough[2 * r + 1, 2 * c + 1] = True

    def _stand(self, edge: Edge, part: _Part) -> None:
        """Put *part* along *edge*: on the line and at both its ends, where a
        diagonal line of sight passes."""
        x, y = _edge_cell(edge)
        ends = (
            ((x - 1, y), (x + 1, y)) if edge.orient == "h" else ((x, y - 1), (x, y + 1))
        )
        for cell in ((x, y), *ends):
            self.lines.setdefault(cell, []).append(part)

    def __bool__(self) -> bool:
        return bool(self.things or self.lines or self.uneven)

    def _placed(self, cell: tuple[int, int]) -> list[_Part]:
        """The walls, doorways and things in one cell, without the ground."""
        x, y = cell
        if x % 2 and y % 2:
            return self.things.get((x // 2, y // 2), [])
        return self.lines.get(cell, [])

    def hides(
        self, viewer: Square, target: Square, eye: float, aim: float
    ) -> npt.NDArray[np.bool_]:
        """The doubled grid for one line's height all along: what a flat map
        blocks lets sight past where the line runs over it or beneath it."""
        grid = self.open.copy()
        (x0, y0), (x1, y1) = _square_cell(viewer), _square_cell(target)
        dx, dy = x1 - x0, y1 - y0
        length = max(abs(dx), abs(dy)) or 1
        near = abs(aim - eye) / (2 * length)
        for (x, y), low, high in self.flat:
            t = ((x - x0) * dx + (y - y0) * dy) / ((dx * dx + dy * dy) or 1)
            at = eye + (aim - eye) * min(1.0, max(0.0, t))
            if low < at + near and at - near < high:
                grid[y, x] = False
        return grid

    def _ground(self, square: Square) -> list[_Part]:
        snap = self.snap
        out = []
        floor: float = heights.ground_ft(snap, square)
        for lv in heights.levels_at(snap, square):
            low: float = _LOW
            if lv.underside_ft is not None:
                low = lv.underside_ft
            elif lv.kind in heights.OPEN_KINDS:
                # Open beneath, the story said, but not from how high: only
                # its top counts until it does.
                low = lv.height_ft - _THIN_FT
            if low == _LOW:
                floor = _LOW
            out.append(_Part(low, lv.height_ft, "solid", lv.level_id))
        if floor != _LOW:
            out.append(_Part(_LOW, floor, "solid", "floor"))
        return out

    def at(self, cell: tuple[int, int]) -> tuple[_Part, ...]:
        """The parts in one cell of the doubled grid. Ground on a line counts
        only where the squares on both sides have it."""
        found = self.cells.get(cell)
        if found is not None:
            return found
        x, y = cell
        parts: list[_Part] = []
        if x % 2 and y % 2:
            square = ((x - 1) // 2, (y - 1) // 2)
            parts += self.things.get(square, [])
            if self.uneven:
                parts += self._ground(square)
        else:
            parts += self.lines.get(cell, [])
            if self.uneven:
                cols = [(x - 1) // 2] if x % 2 else [x // 2 - 1, x // 2]
                rows = [(y - 1) // 2] if y % 2 else [y // 2 - 1, y // 2]
                near = [(c, r) for c in cols for r in rows if self.snap.on_map((c, r))]
                grounds = [self._ground(s) for s in near]
                if grounds:
                    both = [p for p in grounds[0] if all(p in g for g in grounds[1:])]
                    parts += both
                    if not any(p.low == _LOW for p in both):
                        # Uneven across the line: the lower side's ground.
                        base = min(
                            max(p.high for p in g if p.low == _LOW) for g in grounds
                        )
                        parts.append(_Part(_LOW, base, "solid", "floor"))
        out = tuple(parts)
        self.cells[cell] = out
        return out

    def stopped(
        self,
        cells: Sequence[tuple[int, int]],
        eye: float,
        aim: float,
        own: frozenset[str] = frozenset(),
        *,
        flat: bool = True,
        ends: bool = True,
        among: Iterable[int] | None = None,
    ) -> str | None:
        """What stops the line from *eye* feet at the first cell to *aim* at
        the last, or ``None``. *own* names levels that don't count: the ones
        the square aimed at belongs to. Without *flat*, what a flat map blocks
        too is left out, but for a thing wholly above or below whoever is at
        either end of the line; without *ends*, so are the ends of walls.
        *among* gives the only cells to look at, by index."""
        last = len(cells) - 1
        for i in range(len(cells)) if among is None else among:
            cell = cells[i]
            parts = self.at(cell)
            if not parts:
                continue
            t0 = max(0.0, (i - 0.5) / last) if last else 0.0
            t1 = min(1.0, (i + 0.5) / last) if last else 1.0
            a, b = eye + (aim - eye) * t0, eye + (aim - eye) * t1
            low, high = min(a, b), max(a, b) + 1e-9
            corner = not (cell[0] % 2 or cell[1] % 2)
            for p in parts:
                if p.level in own:
                    continue
                if p.flat and not flat:
                    at = [eye] * (i == 0) + [aim] * (i == last)
                    if not at or any(p.low < z < p.high for z in at):
                        continue
                if corner and p.what == "wall" and not ends:
                    continue
                if low < p.high and p.low < high:
                    return p.what
        return None


def _edge_cell(edge: Edge) -> tuple[int, int]:
    if edge.orient == "h":
        return 2 * edge.col + 1, 2 * edge.row
    return 2 * edge.col, 2 * edge.row + 1


@lru_cache(maxsize=1 << 14)
def _line(dx: int, dy: int) -> npt.NDArray[np.intp]:
    """The cells of a line from the origin, as rows of x and y."""
    return np.asarray(tcod.los.bresenham((0, 0), (dx, dy)), dtype=np.intp).T


def _cells(origin: Square, target: Square) -> list[tuple[int, int]]:
    line = tcod.los.bresenham(_square_cell(origin), _square_cell(target)).tolist()
    return [(x, y) for x, y in line]


def _relief_of(snap: Snapshot) -> _Relief:
    """The relief of *snap*, kept for the next look at the same ground: a move
    is seen from every square of its route."""
    global _last_relief
    ground = (
        snap.terrain,
        snap.hwalls,
        snap.vwalls,
        snap.wall_tops,
        snap.levels,
        snap.pits,
        snap.features,
        snap.areas,
    )
    kept = _last_relief
    if kept is not None and all(a is b for a, b in zip(kept[0], ground, strict=True)):
        return kept[1]
    relief = _Relief(_capped(snap))
    _last_relief = (ground, relief)
    return relief


_last_relief: tuple[tuple[object, ...], _Relief] | None = None


def _fov(grid: npt.NDArray[np.bool_], viewer: Square) -> npt.NDArray[np.bool_]:
    vx, vy = _square_cell(viewer)
    return tcod.map.compute_fov(
        grid,
        (vy, vx),
        radius=0,
        light_walls=True,
        algorithm=libtcodpy.FOV_SYMMETRIC_SHADOWCAST,
    )


class _Sight:
    """What someone on one square sees across a relief."""

    def __init__(self, relief: _Relief, viewer: Square) -> None:
        self.relief = relief
        self.viewer = viewer
        #: Seen past everything whose known height might let it be, and seen
        #: with all of that in the way.
        self.open = _fov(relief.open, viewer)
        self.whole = _fov(relief.whole, viewer) if relief.flat else self.open

    def reaches(
        self,
        square: Square,
        eye: float,
        aims: Sequence[float],
        own: frozenset[str] = frozenset(),
    ) -> bool:
        """Whether a line from *eye* feet to any of *aims* at *square* gets
        there. Where a flat map shows the square, walls and things don't hide
        it; where one doesn't, the line has to pass over or beneath them."""
        x, y = _square_cell(square)
        shown = bool(self.whole[y, x])
        if not shown and not self.open[y, x]:
            return False
        relief, (x0, y0) = self.relief, _square_cell(self.viewer)
        xs, ys = _line(x - x0, y - y0)
        rough = np.flatnonzero(relief.rough[ys + y0, xs + x0]).tolist()
        above = eye > 0 and min(aims) > 0
        if shown and above and not rough:
            return True
        cells = [
            (a + x0, b + y0) for a, b in zip(xs.tolist(), ys.tolist(), strict=True)
        ]
        placed = [p for i in rough for p in relief._placed(cells[i])]
        ends = (cells[0], cells[-1])
        if (
            shown
            and not relief.uneven
            and all(p.flat for p in placed)
            and not any(relief._placed(c) for c in ends)
        ):
            return True
        crossed = any(p.flat for p in placed)
        for aim in aims:
            if relief.stopped(
                cells, eye, aim, own, flat=not shown, among=rough if above else None
            ):
                continue
            if shown or crossed:
                return True
            # What hides it is beside the line, not on it.
            if _fov(relief.hides(self.viewer, square, eye, aim), self.viewer)[y, x]:
                return True
        return False


def _standing_span(snap: Snapshot, square: Square) -> tuple[int, int]:
    top = heights.surfaces(snap, square)[-1]
    return top, top + FEET_PER_SQUARE


def _eye(span: tuple[int, int]) -> float:
    return span[0] + _EYES * (span[1] - span[0])


def visible_squares(
    snap: Snapshot,
    viewer: Square,
    *,
    viewer_ft: tuple[int, int] | None = None,
    among: Collection[Square] | None = None,
) -> frozenset[Square]:
    """Squares geometrically visible from *viewer* (light and senses are
    Sojourn's), by someone whose space is *viewer_ft* (standing there, when
    not given). A square counts as seen when someone standing on it would be
    at least partly in view; a raised square by its top and a pit by its
    mouth, so a ledge or a pit in view is seen to be there. Whether a
    creature on it is seen is :func:`seen_squares`. The floor beneath a balcony
    counts for its square as the top does. With *among*, only those squares
    are looked for."""
    relief = _relief_of(snap)
    snap = relief.snap
    sight = _Sight(relief, viewer)
    if not relief:
        seen = sight.whole
        return frozenset(
            (c, r)
            for r in range(snap.height)
            for c in range(snap.width)
            if seen[2 * r + 1, 2 * c + 1] and (among is None or (c, r) in among)
        )
    seen = sight.open | sight.whole
    eye = _eye(viewer_ft or _standing_span(snap, viewer))
    out = set()
    for r in range(snap.height):
        for c in range(snap.width):
            if not seen[2 * r + 1, 2 * c + 1]:
                continue
            square = (c, r)
            if among is not None and square not in among:
                continue
            rock = snap.terrain[r][c] in _SOLID
            if square == viewer or (rock and sight.whole[2 * r + 1, 2 * c + 1]):
                out.add(square)
                continue
            # By its top, or by the floor beneath what is raised over it.
            *lower, top = heights.surfaces(snap, square)
            levels = heights.levels_at(snap, square)
            for surface, own in (
                (top, frozenset(lv.level_id for lv in levels)),
                *((low, frozenset[str]()) for low in lower),
            ):
                floor = max(0, surface)
                aims = [floor + part * FEET_PER_SQUARE for part in _AIM]
                if sight.reaches(square, eye, aims, own):
                    out.add(square)
                    break
    return frozenset(out)


def seen_squares(snap: Snapshot, viewer: Token, target: Token) -> frozenset[Square]:
    """The squares of *target* that *viewer* geometrically sees it on, up and
    down included; empty when it sees none of it. Light and senses are
    Sojourn's."""
    eyes, body = heights.span_ft(snap, viewer), heights.span_ft(snap, target)
    if eyes is None or body is None:
        return frozenset()
    relief = _relief_of(snap)
    snap = relief.snap
    aims = [body[0] + part * (body[1] - body[0]) for part in _AIM]
    out: set[Square] = set()
    for origin in token_squares(viewer):
        sight = _Sight(relief, origin)
        for square in token_squares(target):
            if square in out or not snap.on_map(square):
                continue
            if sight.reaches(square, _eye(eyes), aims):
                out.add(square)
    return frozenset(out)


def lit_areas(snap: Snapshot) -> frozenset[str]:
    """v1 light: an area is lit when any light source or torch is in it
    (Owner decision, Nov 26). Outdoor areas count as lit."""
    lit: set[str] = set()
    for area in snap.areas:
        if not area.indoors:
            lit.add(area.area_id)
            continue
        if any(
            f.emits_light and any(area.contains(s) for s in f.squares)
            for f in snap.features
        ) or any(
            t.carries_light and t.square is not None and area.contains(t.square)
            for t in snap.tokens
        ):
            lit.add(area.area_id)
    return frozenset(lit)


@dataclass(frozen=True)
class SightLine:
    """Geometry from placement only (issue #211, Cover and range): Sojourn
    decides Cover degree, range band and Disadvantage, and may not contradict
    these facts."""

    clear: bool
    passes_through: tuple[str, ...]
    #: How much of the target the line's obstructions screen.
    obstruction: Literal["none", "half", "three_quarters", "full"]
    distance_ft: int
    corners: int = 0
    creatures: tuple[str, ...] = field(default=())
    #: How much of the target walls, ground and solid things screen by
    #: themselves, where their height leaves some of it showing.
    screened: Literal["none", "half", "three_quarters", "full"] = "none"
    #: As :attr:`screened`, with the stated cover of everything the line
    #: meets whose height doesn't settle it; creatures aside.
    objects: Literal["none", "half", "three_quarters", "full"] = "none"
    #: Things the line meets whose height isn't known and would settle it;
    #: each counts as it would on a flat map until someone says.
    unknown: tuple[str, ...] = ()


#: What part of the target hidden lines leave: none, a quarter, half, three
#: quarters, all (play.combat's cover table asks for half and three quarters;
#: which degree applies is Sojourn's).
_SCREENS = ("none", "none", "half", "three_quarters", "full")


def sight_line(
    snap: Snapshot,
    origin: Square,
    target: Square,
    *,
    ignore: tuple[str, ...] = (),
    origin_ft: tuple[int, int] | None = None,
    target_ft: tuple[int, int] | None = None,
) -> SightLine:
    """What lies between someone at *origin* and someone at *target*, whose
    spaces are *origin_ft* and *target_ft* (standing on their squares, when
    not given)."""
    relief = _relief_of(snap)
    if relief.snap.features is not snap.features:
        snap = snap.model_copy(update={"features": relief.snap.features})
    grid = relief.open
    eyes = origin_ft or _standing_span(snap, origin)
    body = target_ft or _standing_span(snap, target)
    cells = _cells(origin, target)
    last = len(cells) - 1
    through: list[str] = []
    creatures: list[str] = []
    unknown: list[str] = []
    worst = objects = "none"
    clear = True
    corners = 0

    def heights_at(i: int) -> tuple[float, float]:
        """The lowest and highest the lines pass over cell *i*."""
        ends = [body[0] + part * (body[1] - body[0]) for part in _AIM]
        t = i / last if last else 0.0
        at = [_eye(eyes) + (end - _eye(eyes)) * t for end in ends]
        return min(at), max(at)

    for i, (x, y) in enumerate(cells[1:-1], start=1):
        low, high = heights_at(i)
        if x % 2 == 0 and y % 2 == 0:
            if not grid[y, x] or any(
                p.what == "wall" and low < p.high and p.low < high
                for p in relief.lines.get((x, y), [])
            ):
                corners += 1
                through.append("corner")
            continue
        if not grid[y, x]:
            clear = False
            through.append("wall" if (x % 2 == 0 or y % 2 == 0) else "solid")
            unknown += _unknown_at(snap, (x, y), high)
            continue
        if x % 2 == 1 and y % 2 == 1:
            sq = ((x - 1) // 2, (y - 1) // 2)
            unknown += [
                f"underside:{lv.level_id}"
                for lv in heights.levels_at(snap, sq)
                if lv.underside_ft is None
                and lv.kind in heights.OPEN_KINDS
                and low < lv.height_ft - _THIN_FT
            ]
            for f in snap.features:
                if sq not in f.squares or f.cover_geometry == "none":
                    continue
                if _limited_thing(f):
                    bottom = heights.base_ft(snap, f, sq)
                    top = f.top_ft if isinstance(f.top_ft, int) else _HIGH
                    if low >= top or high <= bottom:
                        continue
                elif low > heights.floor_ft(snap, sq) + _STANDING_FT:
                    unknown.append(f"top:{f.feature_id}")
                through.append(f"feature:{f.feature_id}")
                if screens_by_height(f):
                    continue  # how much it screens is worked out below
                objects = _worse(objects, f.cover_geometry)
            for t in snap.tokens:
                if t.token_id in ignore or sq not in token_squares(t):
                    continue
                span = heights.span_ft(snap, t)
                if span is not None and (low >= span[1] or high <= span[0]):
                    continue
                creatures.append(t.token_id)
                through.append(f"creature:{t.token_id}")
                worst = _worse(worst, "half")
        else:
            unknown += _unknown_at(snap, (x, y), high)
    screened = "none"
    if relief and clear:
        stops = [
            relief.stopped(
                cells, _eye(eyes), body[0] + part * (body[1] - body[0]), ends=False
            )
            for part in _AIM
        ]
        blocked = [s for s in stops if s is not None]
        through += blocked
        screened = _SCREENS[len(blocked)]
        objects = _worse(objects, screened)
        clear = len(blocked) < len(_AIM)
    worst = _worse(worst, objects)
    if not clear:
        worst = screened = objects = "full"
    return SightLine(
        clear=clear,
        passes_through=tuple(dict.fromkeys(through)),
        obstruction=worst,  # type: ignore[arg-type]
        distance_ft=max(
            distance_ft(origin, target), heights.rise_between_ft(eyes, body)
        ),
        corners=corners,
        creatures=tuple(dict.fromkeys(creatures)),
        screened=screened,  # type: ignore[arg-type]
        objects=objects,  # type: ignore[arg-type]
        unknown=tuple(dict.fromkeys(unknown)),
    )


def _unknown_at(snap: Snapshot, cell: tuple[int, int], high: float) -> list[str]:
    """The thing at *cell* whose unknown height would settle a line passing
    *high* feet up: above anyone standing beside it."""
    x, y = cell
    if x % 2 and y % 2:
        square = ((x - 1) // 2, (y - 1) // 2)
        if snap.char(square) in _SOLID:
            return []
        if high <= heights.floor_ft(snap, square) + _STANDING_FT:
            return []
        return [
            f"top:{f.feature_id}"
            for f in snap.features
            if square in f.squares and f.blocks_sight == "full" and f.top_ft is None
        ]
    if y % 2:
        edge = Edge(orient="v", col=x // 2, row=(y - 1) // 2)
    else:
        edge = Edge(orient="h", col=(x - 1) // 2, row=y // 2)
    floors = [heights.floor_ft(snap, s) for s in edge.sides() if snap.on_map(s)]
    if high <= max([0, *floors]) + _STANDING_FT:
        return []
    if edge_fact(snap, edge).blocks and heights.wall_top(snap, edge) is None:
        return [f"wall_top:{heights.edge_key(edge)}"]
    return []


def sight_between(
    snap: Snapshot, viewer: Token, target: Token, *, ignore: tuple[str, ...] = ()
) -> SightLine | None:
    """:func:`sight_line` between two placed creatures where they are, up and
    down included; ``None`` when either has no square."""
    if viewer.square is None or target.square is None:
        return None
    return sight_line(
        snap,
        viewer.square,
        target.square,
        ignore=ignore,
        origin_ft=heights.span_ft(snap, viewer),
        target_ft=heights.span_ft(snap, target),
    )


def _worse(a: str, b: str) -> str:
    return a if _COVER_ORDER.index(a) >= _COVER_ORDER.index(b) else b


def is_door(feature: Feature) -> bool:
    return feature.kind in DOOR_KINDS
