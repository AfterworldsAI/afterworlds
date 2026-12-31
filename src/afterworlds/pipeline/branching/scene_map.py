"""Drawn moves on a Branching story's map, and its per-branch scene (issue
#211; ADR-015 Decision 14).

A Branching story keeps the same map as an RPG story (Decision 13), and the
Sojourner can draw a move on it. Nothing prices the move: the story judges how
far they get. Sojourn checks only what the drawing can know, the geometry of
squares the Sojourner knows, the way the RPG pre-check does, and tells every
pass the route and what lies along it. After the narration, the move goes as
far as the prose let it: to the line's end, or to the thing the Extractor says
the prose stopped them beside, and never through a door the story left shut
or a wall. The mapper records the result; nothing here adjudicates.

Per-branch history: every read and every staged revision is on the Turn's
branch, the nodes from the story's root to its own node. While the story has
no recorded branch tree (no going back to a fork exists before v1, ADR-016
Decision 6), that is the story read as one line.
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import pairwise
from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.mapper import coords, flight, heights, store
from afterworlds.mapper.geometry import edge_between, edge_fact, is_door
from afterworlds.mapper.models import (
    Edge,
    MapRecord,
    MarkExplored,
    MoveToken,
    RefineArea,
    Revision,
    SetElevation,
    Snapshot,
    SpatialUpdate,
    Square,
    Token,
    door_sides,
    door_size,
)
from afterworlds.mapper.narration import slug, translate
from afterworlds.mapper.updates import UpdateRefused, footprint_free, raised_to
from afterworlds.mapper.views import (
    MAX_ROUTE_SQUARES,
    Allowance,
    party_sight,
    player_snapshot,
    player_view,
    text_view,
)
from afterworlds.models.session import BranchNode
from afterworlds.models.spatial_narration import HeightReport, SpatialReport, StopReport
from afterworlds.persistence.crud.session_state import (
    get_branching_session_state_by_story,
)
from afterworlds.pipeline.rpg.movement import (
    CORNER,
    NOT_A_STEP,
    NOT_AT_START,
    OCCUPIED_END,
    OFF_MAP,
    SOLID,
    STALE,
    WALL,
)
from afterworlds.pipeline.rpg.route_choice import Refiner
from afterworlds.pipeline.rpg.route_choice import refine as _refine_twice
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute, RouteRefused

logger = logging.getLogger(__name__)

#: The Sojourner's place on the map is not yet a square: the room is still a
#: sketch, laid out with the Turn after the story puts them there.
NOT_LAID_OUT = "the room you're in isn't laid out yet; it will be after this Turn"
#: The story hasn't put the Sojourner on this map.
NOT_HERE = "you aren't on this map yet"
#: A pit the drawing crosses: crossing it is the story's to judge from words.
PIT_IN_WAY = "a pit is in the way; say how you cross it"
#: A route needs somewhere to go.
TOO_SHORT = "a route needs at least two squares"
#: A route square that isn't one.
NOT_A_SQUARE = "not a square on this map"
#: A line with heights that don't match its squares.
NOT_A_HEIGHT = "a route gives a height for each of its squares"
#: Shown with the view: there is no movement budget in Branching.
JUDGED = "The story judges how far you get."

_NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
#: Feet per square, for the drawn distance only (nothing is spent).
_FT = 5


def party_ref(story_id: UUID) -> str:
    """The Sojourner's token on a Branching story's map (issue #211 M4)."""
    return f"party:{story_id}"


# -- branches -------------------------------------------------------------


def branch_path(session: Session, story_id: UUID, node_id: UUID | None) -> store.Path:
    """The nodes from the story's root to *node_id*, as a :data:`store.Path`,
    or ``None`` (the record read as one line) while the story's branch tree
    doesn't hold that node."""
    if node_id is None:
        return None
    state = get_branching_session_state_by_story(session, story_id)
    if state is None:
        return None
    return path_in(state.branch_tree.nodes, node_id)


def path_in(nodes: Mapping[str, BranchNode], node_id: UUID) -> store.Path:
    """*node_id*'s ancestry in a branch tree's ``nodes`` (each with
    ``next_node_ids``), itself included; ``None`` when the tree lacks it."""
    key = str(node_id)
    if key not in nodes:
        return None
    parent: dict[str, str] = {}
    for parent_key, node in nodes.items():
        for child in node.next_node_ids:
            parent.setdefault(str(child), parent_key)
    path = [key]
    while path[-1] in parent and parent[path[-1]] not in path:
        path.append(parent[path[-1]])
    return frozenset(path)


# -- drawing ----------------------------------------------------------------


def _pit_in_way(
    snap: Snapshot, a: Square, b: Square, from_ft: int | None, z_ft: int | None
) -> bool:
    """Whether a step on foot to *b*, *z_ft* up, meets a pit there: not on a
    level that crosses it, nor along its own floor from *a*."""
    pit = snap.pit_at(b)
    if pit is None or (z_ft is not None and not heights.over_pit(snap, b, z_ft)):
        return False
    return snap.pit_at(a) != pit or from_ft != -pit.depth_ft


def _solid(snap: Snapshot, square: Square, span: tuple[int, int] | None = None) -> bool:
    """Rock, the map's edge, or a thing that blocks a step for someone whose
    space is *span* (standing there, by default): one overhead doesn't."""
    if snap.char(square) in "# ":
        return True
    if span is None:
        floor = heights.floor_ft(snap, square)
        span = (floor, floor + heights.body_ft(1))
    return heights.thing_blocking(snap, square, span) is not None


def _cuts_corner(
    snap: Snapshot,
    a: Square,
    b: Square,
    span: tuple[int, int] | None = None,
    from_ft: int | None = None,
) -> bool:
    """A diagonal step from *a* (*from_ft* up, or as *span*) to *b* passes a
    wall or door on a corner line it isn't above, or a solid square beside
    it."""
    n1, n2 = (b[0], a[1]), (a[0], b[1])
    for x, y in ((a, n1), (a, n2), (n1, b), (n2, b)):
        edge = edge_between(x, y)
        fact = edge_fact(snap, edge)
        if fact.wall or fact.door is not None:
            if span is not None and _over(snap, edge, from_ft, span[0]):
                continue
            return True
    return _solid(snap, n1, span) or _solid(snap, n2, span)


def _over(snap: Snapshot, edge: Edge, from_ft: int | None, z_ft: int) -> bool:
    """Whether a step on foot to *z_ft* walks above the wall on *edge*."""
    return heights.passes_over(snap, edge, z_ft if from_ft is None else from_ft, z_ft)


def step_refusal(
    snap: Snapshot,
    a: Square,
    b: Square,
    *,
    z_ft: int | None = None,
    from_ft: int | None = None,
) -> str | None:
    """Why a step on foot from *a* to *b* can't be drawn on *snap* (a player
    snapshot), or ``None``. It goes from *from_ft* up to the surface *z_ft*
    up, where there is more than one. Doors are drawn through in any state: whether a
    shut one opens is the story's. A pit square is drawn onto only along
    the pit's own floor, or on a level that crosses it."""
    if max(abs(a[0] - b[0]), abs(a[1] - b[1])) != 1:
        return NOT_A_STEP
    if not snap.on_map(b):
        return OFF_MAP
    span = None if z_ft is None else (z_ft, z_ft + heights.body_ft(1))
    if _solid(snap, b, span):
        return SOLID
    if z_ft is not None and not heights.room_to_stand(
        snap, [b], z_ft, heights.body_ft(1)
    ):
        return flight.TOO_LOW
    if (
        z_ft is not None
        and from_ft is not None
        and heights.through_level(snap, [a], from_ft, [b], z_ft)
    ):
        return flight.THROUGH_FLOOR
    if _pit_in_way(snap, a, b, from_ft, z_ft):
        return PIT_IN_WAY
    if a[0] == b[0] or a[1] == b[1]:
        edge = edge_between(a, b)
        fact = edge_fact(snap, edge)
        if fact.wall and (fact.door is None or fact.door.hidden):
            over = z_ft is not None and _over(snap, edge, from_ft, z_ft)
            return None if over else WALL
        if z_ft is not None and heights.above_doorway(
            snap, edge, heights.body_ft(1), z_ft if from_ft is None else from_ft, z_ft
        ):
            return WALL
        return None
    return CORNER if _cuts_corner(snap, a, b, span, from_ft) else None


def _step_heights(
    snap: Snapshot, token: Token, route: Sequence[Square]
) -> tuple[int, ...] | None:
    """How high *token* is along a route drawn without heights: ``None`` for
    one on foot, which steps to the surface nearest each time; for one in
    the air, as high as it is."""
    if not heights.is_aloft(snap, token):
        return None
    z = heights.z_of(snap, token)
    assert z is not None  # noqa: S101 — it has a square
    return (z,) * len(route)


def _doors_open(snap: Snapshot) -> Snapshot:
    """*snap* with every door the Sojourner knows open: whether a shut one
    opens is the story's, so a flight is drawn through its opening."""
    return snap.model_copy(
        update={
            "features": tuple(
                (
                    f.model_copy(update={"state": "open"})
                    if is_door(f) and not f.hidden
                    else f
                )
                for f in snap.features
            )
        }
    )


def _air_refusal(
    snap: Snapshot,
    token: Token,
    route: Sequence[Square],
    z_ft: Sequence[int],
) -> tuple[int, str] | None:
    """The first step of a route with heights that can't be taken on *snap*,
    and why: only what is known can stop it, since a height the story hasn't
    given is the story's to judge. The steps on foot are checked as any move on
    foot is: no pit, corner or thing, and the height to stand. Sinking into a
    pit through the air is not refused."""
    path = [flight.Point(s, z) for s, z in zip(route, z_ft, strict=True)]
    for i, (a, b) in enumerate(zip(path, path[1:], strict=False), start=1):
        if a.square == b.square or not (
            flight.stands(snap, token, a) and flight.stands(snap, token, b)
        ):
            continue
        reason = step_refusal(snap, a.square, b.square, z_ft=b.z_ft, from_ft=a.z_ft)
        if reason is not None:
            first = flight.path_refusal(snap, token, path[: i + 1], judged=True)
            return first if first is not None and first[0] < i else (i, reason)
    return flight.path_refusal(snap, token, path, judged=True)


def judged_allowance(player: Snapshot, token: Token) -> Allowance:
    """Where the Sojourner could draw to on *player*: every known square a
    route of drawable steps reaches and they could stand on, with the
    shortest such route; in the air, one at the height they are.
    ``speed_ft`` and ``dash_ft`` are 0 and ``costs`` are drawn distances
    only: the story judges how far they get, and whether they fly."""
    out = Allowance(
        token_id=token.token_id, speed_ft=0, dash_ft=0, judged=True, flying=True
    )
    if token.square is None:
        return out
    start = token.square
    aloft = heights.is_aloft(player, token)
    opened = _doors_open(player)
    at_start = heights.z_of(player, token) or 0
    #: The shortest way to each square at each height it is reached at: from
    #: on top of a balcony the line goes on where from beneath it can't.
    routes: dict[tuple[Square, int], tuple[Square, ...]] = {(start, at_start): (start,)}
    queue = deque(routes)
    while queue:
        here, high = queue.popleft()
        route = routes[(here, high)]
        if len(route) >= MAX_ROUTE_SQUARES:
            continue  # no longer route can be sent
        for dc, dr in _NEIGHBOURS:
            nxt = (here[0] + dc, here[1] + dr)
            if nxt in route or not player.on_map(nxt):
                continue
            if aloft:
                z = at_start
                if (nxt, z) in routes:
                    continue
                if _air_refusal(opened, token, (here, nxt), (z, z)):
                    continue
            else:
                here_at = heights.at_height(player, token, here, high)
                z = heights.crossing_heights(player, here_at, (here, nxt))[-1]
                if (nxt, z) in routes:
                    continue
                if step_refusal(player, here, nxt, z_ft=z, from_ft=high):
                    continue
            routes[(nxt, z)] = (*route, nxt)
            queue.append((nxt, z))
    ends: dict[Square, tuple[Square, ...]] = {}
    for (s, z), r in routes.items():  # shortest first
        if (
            s != start
            and s not in ends
            and footprint_free(player, token, s, z_ft=z) is None
        ):
            ends[s] = r
    return replace(
        out,
        costs={coords.label(s): _FT * (len(r) - 1) for s, r in ends.items()},
        routes={
            coords.label(s): tuple(coords.label(q) for q in r) for s, r in ends.items()
        },
    )


@dataclass(frozen=True)
class BranchingMove:
    """A drawn move checked on the Turn's map, for after the narration."""

    map_id: UUID
    route: tuple[Square, ...]
    token_id: str
    #: How high the Sojourner is at each square, when the line says or they
    #: were in the air; ``None`` for a line on foot.
    z_ft: tuple[int, ...] | None = None


@dataclass(frozen=True)
class BranchingScene:
    """What Turn preparation read on a Branching story's map."""

    record: MapRecord
    revision: Revision
    scene_text: str
    move: BranchingMove | None = None
    move_text: str | None = None

    def planner_text(self) -> str:
        """The scene and the drawn move, with nothing about how it ends."""
        if self.move_text is None:
            return self.scene_text
        return f"{self.scene_text}\n{self.move_text}"


def move_text(
    player: Snapshot,
    mover: Token,
    route: Sequence[Square],
    z_ft: Sequence[int] | None = None,
) -> str:
    """*mover*'s drawn move as every pass reads it: the route, how high it goes,
    what it passes, over or under, and the doors it crosses, and that the
    story judges how far it gets and whether the Sojourner can fly it."""
    at = _heights_along(player, mover, route, z_ft)
    aloft = [
        heights.is_aloft(player, heights.at_height(player, mover, s, z))
        for s, z in zip(route, at, strict=True)
    ]
    flies = any(aloft)
    squares = " ".join(
        (
            f"{coords.label(s)} ({_height_words(player, mover, s, z)})"
            if z_ft is not None
            else coords.label(s)
        )
        for s, z in zip(route, at, strict=True)
    )
    passed: list[str] = []
    seen: set[str] = set()

    def note(key: str, text: str) -> None:
        if key not in seen:
            seen.add(key)
            passed.append(text)

    near = {
        (s[0] + dc, s[1] + dr) for s in route for dc in (-1, 0, 1) for dr in (-1, 0, 1)
    }

    def how(at_squares: Sequence[Square], low: int, high: int | None) -> str:
        """``passes``, or over or under what reaches from *low* to *high* ft
        where the line crosses its own squares at another height."""
        crossed = [
            z for s, z in zip(route, at, strict=True) if s in at_squares and z_ft
        ]
        if crossed and high is not None and min(crossed) >= high:
            return "passes over"
        if crossed and max(crossed) + heights.body_ft(1) <= low:
            return "passes under"
        return "passes"

    for (a, low), (b, high) in pairwise(zip(route, at, strict=True)):
        if (a[0] == b[0]) == (a[1] == b[1]):
            continue  # straight up or down, or across a corner: no line crossed
        door = player.door_at(edge_between(a, b))
        if door is None or door.hidden:
            continue
        name = door.label or door.feature_id
        opening = heights.sill_ft(player, door) + door_size(door)[1]
        if min(low, high) >= opening:
            note(door.feature_id, f"passes over {name}")
        else:
            note(door.feature_id, f"crosses {name} ({door.state or 'closed'})")
    for f in player.features:
        if f.hidden or is_door(f) or not f.squares:
            continue
        if any(s in near for s in f.squares):
            base = heights.base_ft(player, f, f.squares[0])
            top = f.top_ft if isinstance(f.top_ft, int) else None
            note(
                f.feature_id,
                f"{how(f.squares, base, top)} {f.label or f.feature_id}",
            )
    for p in player.pits:
        if any(s in near for s in p.squares):
            note(
                p.pit_id,
                f"{how(p.squares, -p.depth_ft, 0)} pit {p.label or p.pit_id},"
                f" {p.depth_ft} ft deep",
            )
    for lv in player.levels:
        if any(s in near for s in lv.squares):
            under = lv.underside_ft if lv.underside_ft is not None else 0
            verb = how(lv.squares, under, lv.height_ft)
            if any(
                s in lv.squares and z == lv.height_ft and not up
                for s, z, up in zip(route[1:], at[1:], aloft[1:], strict=True)
            ):
                verb = "goes onto"
            note(lv.level_id, f"{verb} {lv.label or lv.level_id}")
    for t in player.tokens:
        if t.token_id == mover.token_id or t.square is None:
            continue
        if any(s in near for s in [t.square]):
            span = heights.span_ft(player, t)
            assert span is not None  # noqa: S101 — it has a square
            note(t.token_id, f"{how([t.square], *span)} {t.label or t.token_id}")
    lines = [f"Intended move (drawn): You along {squares}."]
    if passed:
        lines.append("Along the way it " + "; ".join(passed) + ".")
    if flies:
        end = (
            "ends in the air"
            if aloft[-1]
            else "ends standing at " + coords.label(route[-1])
        )
        lines.append(
            f"The line goes through the air and {end}. Whether the Sojourner can"
            " fly it, from what the story has established of them, is the"
            " story's to judge."
        )
    lines.append(
        "The story judges how far the Sojourner gets. Sojourn moves them to"
        " the end of the line unless the prose stops them short; say where."
    )
    return "\n".join(lines)


def _height_words(player: Snapshot, mover: Token, square: Square, z_ft: int) -> str:
    """How high *mover* is at *square*, counted as the scene and the story's
    own reports count it: from what is beneath them there."""
    there = heights.at_height(player, mover, square, z_ft)
    under = heights.surface_under(player, there)
    if under is not None and under != z_ft:
        return f"{z_ft - under} ft up"
    if heights.over_pit(player, square, z_ft):
        pit = player.pit_at(square)
        assert pit is not None  # noqa: S101 — it is over one
        return f"down in {pit.label or pit.pit_id}"
    level = next(
        (lv for lv in heights.levels_at(player, square) if lv.height_ft == z_ft), None
    )
    return "0 ft up" if level is None else f"on {level.label or level.level_id}"


def _heights_along(
    snap: Snapshot,
    mover: Token,
    route: Sequence[Square],
    z_ft: Sequence[int] | None,
) -> Sequence[int]:
    """How high the mover is at each square of *route*: as drawn, or on the
    surfaces a move on foot takes."""
    if z_ft is not None:
        return z_ft
    return heights.crossing_heights(snap, mover, route)


# -- settling the move after the narration ---------------------------------


def _named(truth: Snapshot, name: str) -> tuple[list[Square], int]:
    """Where the move stops when the prose stops it beside *name*: the
    thing's squares and how near counts as beside them (a door's two
    adjoining squares already are beside it; anything else, within one
    square). No squares when the map doesn't show it."""
    want = slug(name)
    if not want:
        return [], 0

    def matches(*labels: str) -> bool:
        return any(label and slug(label) == want for label in labels)

    for f in truth.features:
        if not f.hidden and matches(f.label, f.feature_id):
            if f.squares:
                return list(f.squares), 1
            if f.edge is not None:
                return [s for sides in door_sides(f) for s in sides], 0
    for p in truth.pits:
        if not p.hidden and matches(p.label, p.pit_id):
            return list(p.squares), 1
    for lv in truth.levels:
        if matches(lv.label, lv.level_id):
            return list(lv.squares), 1
    for t in truth.tokens:
        if t.square is not None and not t.hidden and matches(t.label, t.token_id):
            return [t.square], 1
    return [], 0


@dataclass(frozen=True)
class Settled:
    """Where a drawn move ended after the narration: the update to stage, or
    ``None`` when the Sojourner stays put, and why."""

    update: MoveToken | None
    note: str


def settle(
    truth: Snapshot,
    move: BranchingMove,
    stops: Sequence[StopReport],
    *,
    revision: int,
) -> Settled:
    """The drawn move as far as the prose let it go, on *truth* as the
    narration left it. A ``stop`` cuts the line at the first square beside
    what it names, the start included; with nothing named, or a line that
    never comes beside it, the Sojourner went nowhere. The move
    then ends before any step the narration left closed: a shut or locked
    door, a wall, a solid square or a pit; and backs off to a square the
    Sojourner can stand on."""
    token = truth.token(move.token_id)
    route = move.route
    if token is None or token.square != route[0]:
        return Settled(None, "the Sojourner isn't where the drawn move started")
    stop = stops[0] if stops else None
    if stop is not None:
        if not stop.beside:
            return Settled(None, "the story kept the Sojourner where they were")
        target, near = _named(truth, stop.beside)
        if not target:
            return Settled(
                None,
                f"the story stopped the move beside {stop.beside}, which the map"
                " doesn't show; the Sojourner stays where they were",
            )
        cut = next(
            (
                i
                for i, s in enumerate(route)
                if any(max(abs(s[0] - t[0]), abs(s[1] - t[1])) <= near for t in target)
            ),
            None,
        )
        if cut is None:
            # The mapper doesn't guess where along the line the prose meant.
            return Settled(
                None,
                f"the story stopped the move beside {stop.beside}, which the"
                " drawn line never reaches; the Sojourner stays where they were",
            )
        if cut == 0:
            return Settled(
                None,
                f"the story stopped the Sojourner beside {stop.beside}, where"
                " they started",
            )
        route = route[: cut + 1]
    if move.z_ft is not None:
        return _settle_in_the_air(truth, token, move, route, revision)
    at = heights.crossing_heights(truth, token, route)
    kept = [route[0]]
    for a, b, was, z in zip(route, route[1:], at, at[1:], strict=False):
        span = (z, z + heights.body_ft(1))
        if (
            not truth.on_map(b)
            or _solid(truth, b, span)
            or not heights.room_to_stand(truth, [b], z, heights.body_ft(1))
            or _pit_in_way(truth, a, b, was, z)
            or heights.through_level(truth, [a], was, [b], z)
        ):
            break
        if a[0] == b[0] or a[1] == b[1]:
            edge = edge_between(a, b)
            if edge_fact(truth, edge).blocks and not _over(truth, edge, was, z):
                break
            if heights.above_doorway(truth, edge, heights.body_ft(1), was, z):
                break
        elif _cuts_corner(truth, a, b, span, was):
            break  # the same corner rule as drawing, on what the story left
        kept.append(b)
    while (
        len(kept) > 1
        and footprint_free(truth, token, kept[-1], z_ft=at[len(kept) - 1]) is not None
    ):
        kept.pop()
    if len(kept) < 2:
        return Settled(None, "nothing let the Sojourner leave their square")
    short = "" if len(kept) == len(move.route) else " (stopped short)"
    # Set down over a pit no one has found, they are in the air as the map has
    # it: the walk on from there goes with its heights.
    over = heights.is_aloft(truth, token)
    return Settled(
        MoveToken(
            base_revision=revision,
            token_id=token.token_id,
            route=tuple(kept),
            z_ft=at[: len(kept)] if over else None,
            judged=over,
        ),
        f"moved to {coords.label(kept[-1])}{short}",
    )


def _settle_in_the_air(
    truth: Snapshot,
    token: Token,
    move: BranchingMove,
    route: tuple[Square, ...],
    revision: int,
) -> Settled:
    """As :func:`settle`, for a line with heights: it ends before the first
    step that can't be taken at its height, in the air if that is where it
    was. The prose says so when the Sojourner falls."""
    assert move.z_ft is not None  # noqa: S101 — the caller checked
    # From as high as the narration left the square it starts on, where the
    # story raised a ledge there; the first step is checked like any other.
    here = heights.z_of(truth, token)
    assert here is not None  # noqa: S101 — it is on the route's first square
    z_ft = (here, *move.z_ft[1 : len(route)])
    stopped = _air_refusal(truth, token, route, z_ft)
    end = len(route) if stopped is None else stopped[0]
    while (
        end > 1
        and footprint_free(truth, token, route[end - 1], z_ft=z_ft[end - 1]) is not None
    ):
        end -= 1
    if end < 2:
        return Settled(None, "nothing let the Sojourner leave their square")
    short = "" if end == len(move.route) else " (stopped short)"
    return Settled(
        MoveToken(
            base_revision=revision,
            token_id=token.token_id,
            route=route[:end],
            z_ft=z_ft[:end],
            judged=True,
        ),
        f"moved to {coords.label(route[end - 1])}, {z_ft[end - 1]} ft up{short}",
    )


def settle_heights(
    truth: Snapshot, token_id: str, reports: Sequence[HeightReport], *, revision: int
) -> SetElevation | MoveToken | None:
    """Where the prose leaves the Sojourner up and down once a drawn move has
    settled (it lands them, or drops them): the last it says, over the square
    the move ended on; ``None`` when that is where they are."""
    token = truth.token(token_id)
    if token is None or not reports:
        return None
    return raised_to(truth, token, reports[-1].height_ft, base_revision=revision)


def explored(truth: Snapshot, revision: int) -> MarkExplored | None:
    """The squares the party now sees that it hadn't explored."""
    seen = [s for s in sorted(party_sight(truth)) if not truth.is_explored(s)]
    if not seen:
        return None
    return MarkExplored(base_revision=revision, squares=tuple(seen))


def explored_along(
    truth: Snapshot, move: MoveToken, revision: int
) -> MarkExplored | None:
    """The squares the party saw from any square of *move*'s route that it
    hadn't explored: in a dark room, the squares beside each step."""
    mover = truth.token(move.token_id)
    unseen = {
        (c, r)
        for r in range(truth.height)
        for c in range(truth.width)
        if not truth.is_explored((c, r))
    }
    if mover is None or not unseen:
        return None
    seen: set[Square] = set()
    along = _heights_along(truth, mover, move.route, move.z_ft)
    for square, z in zip(move.route, along, strict=True):
        at = truth.model_copy(
            update={
                "tokens": tuple(
                    (
                        heights.at_height(truth, t, square, z)
                        if t.token_id == move.token_id
                        else t
                    )
                    for t in truth.tokens
                )
            }
        )
        seen |= party_sight(at, among=unseen - seen)
    if not seen:
        return None
    return MarkExplored(base_revision=revision, squares=tuple(sorted(seen)))


# -- the service ------------------------------------------------------------


class BranchingSceneService:
    """A Branching story's map: its view with a judged allowance, the drawn
    route's checks, and what the Turn stages after the narration."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        *,
        clock: Callable[[], datetime] | None = None,
        refiner: Refiner | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._refiner: Refiner = refiner or _refine_twice

    # -- reads ----------------------------------------------------------------

    def _read(
        self, story_id: UUID, node_id: UUID | None
    ) -> tuple[MapRecord, Revision] | None:
        session = self._session_factory()
        try:
            if node_id is None:
                state = get_branching_session_state_by_story(session, story_id)
                node_id = state.current_node_id if state is not None else None
            path = branch_path(session, story_id, node_id)
            return store.active_scene(session, story_id, path)
        finally:
            session.rollback()
            session.close()

    @staticmethod
    def _view(
        story_id: UUID, record: MapRecord, revision: Revision
    ) -> tuple[dict[str, object], Snapshot, Token | None]:
        player = player_snapshot(revision.snapshot)
        token = player.token_by_ref(party_ref(story_id))
        body = player_view(
            player,
            viewer=token.token_id if token is not None else "party",
            map_id=str(record.map_id),
            revision=revision.revision,
            label=record.label,
            allowance=judged_allowance(player, token) if token is not None else None,
        )
        return body, player, token

    def view(
        self, story_id: UUID, node_id: UUID | None = None
    ) -> dict[str, object] | None:
        """The player view the browser gets (read-only), or ``None`` before
        the story has a place."""
        scene = self._read(story_id, node_id)
        if scene is None:
            return None
        return self._view(story_id, *scene)[0]

    def check(
        self, story_id: UUID, drawn: DrawnRoute, node_id: UUID | None = None
    ) -> BranchingScene:
        """The drawn route's pre-check: staleness, where it starts, and that
        each step can be drawn on what the Sojourner knows. Raises
        :class:`RouteRefused` with a player-safe reason."""
        scene = self._read(story_id, node_id)
        if scene is None:
            raise RouteRefused(STALE)
        record, revision = scene
        body, player, token = self._view(story_id, record, revision)
        if drawn.view_hash is not None and drawn.view_hash != body["view_hash"]:
            raise RouteRefused(STALE)
        if token is None:
            raise RouteRefused(NOT_HERE)
        if token.square is None:
            raise RouteRefused(NOT_LAID_OUT)
        try:
            route = tuple(coords.parse(s) for s in drawn.squares)
        except ValueError as exc:
            raise RouteRefused(NOT_A_SQUARE) from exc
        if len(route) < 2:
            raise RouteRefused(TOO_SHORT)
        if route[0] != token.square:
            raise RouteRefused(NOT_AT_START, coords.label(route[0]))
        z_ft = drawn.z_ft or _step_heights(player, token, route)
        if z_ft is not None and len(z_ft) != len(route):
            raise RouteRefused(NOT_A_HEIGHT)
        if z_ft is not None and z_ft[0] != heights.z_of(player, token):
            raise RouteRefused(NOT_AT_START, coords.label(route[0]))
        at = _heights_along(player, token, route, z_ft)
        if z_ft is not None:
            stopped = _air_refusal(_doors_open(player), token, route, z_ft)
            if stopped is not None:
                raise RouteRefused(stopped[1], coords.label(route[stopped[0]]))
        else:
            for a, b, was, z in zip(route, route[1:], at, at[1:], strict=False):
                reason = step_refusal(player, a, b, z_ft=z, from_ft=was)
                if reason is not None:
                    raise RouteRefused(reason, coords.label(b))
        if footprint_free(player, token, route[-1], z_ft=at[-1]) is not None:
            raise RouteRefused(OCCUPIED_END, coords.label(route[-1]))
        move = BranchingMove(
            map_id=record.map_id, route=route, token_id=token.token_id, z_ft=z_ft
        )
        return BranchingScene(
            record,
            revision,
            text_view(player, label=record.label),
            move,
            move_text(player, token, route, z_ft),
        )

    def prepare(
        self,
        story_id: UUID,
        node_id: UUID | None,
        drawn: DrawnRoute | None = None,
    ) -> BranchingScene | None:
        """The scene every pass gets, with the drawn move when there is one.
        ``None`` before the story has a place (a drawn route then is stale).
        Raises :class:`RouteRefused` for a route the check refuses."""
        if drawn is not None:
            return self.check(story_id, drawn, node_id)
        scene = self._read(story_id, node_id)
        if scene is None:
            return None
        record, revision = scene
        player = player_snapshot(revision.snapshot)
        return BranchingScene(record, revision, text_view(player, label=record.label))

    # -- after the narration ----------------------------------------------------

    def after_narration(
        self,
        session: Session,
        story_id: UUID,
        *,
        path: store.Path,
        node_id: UUID | None,
        turn_id: UUID | None,
        move: BranchingMove | None,
        stops: Sequence[StopReport],
        rises: Sequence[HeightReport] = (),
        again: Sequence[SpatialReport] = (),
    ) -> list[str]:
        """Stage, in the Turn's *session*, the drawn move as far as the prose
        let it go, leave the Sojourner as high as the prose left them
        (*rises*), tell the map what it couldn't take while they were still
        where they started (*again*), then lay out the room the Sojourner
        stands in if it is still a sketch, so the next move can be drawn.
        Returns notes on what it did or dropped; raises only for a store
        failure."""
        notes: list[str] = []
        if move is None and stops:
            notes.append("a stop was reported with no drawn move; nothing moved")
        scene = store.active_scene(session, story_id, path)
        if scene is None:
            return notes
        record, revision = scene
        now = self._clock()
        if move is not None:
            if record.map_id != move.map_id:
                notes.append("the story took the Sojourner to another place")
            else:
                settled = settle(
                    revision.snapshot, move, stops, revision=revision.revision
                )
                notes.append(settled.note)
                if settled.update is not None:
                    revision = self._stage(
                        session,
                        record,
                        revision,
                        [settled.update],
                        path,
                        node_id,
                        turn_id,
                        now,
                        notes,
                    )
        if move is not None and rises:
            lifted: list[SpatialUpdate] = []
            you = revision.snapshot.token_by_ref(party_ref(story_id))
            if record.map_id == move.map_id:
                up = settle_heights(
                    revision.snapshot, move.token_id, rises, revision=revision.revision
                )
                lifted = [up] if up is not None else []
            elif you is not None:
                # In another place now, which may still be a sketch.
                told = translate(
                    revision.snapshot,
                    [rises[-1].model_copy(update={"who": you.token_id})],
                    revision=revision.revision,
                    seed=record.seed,
                    judged=True,
                )
                lifted = told.updates
                notes.extend(told.refused)
            if lifted:
                revision = self._stage(
                    session,
                    record,
                    revision,
                    lifted,
                    path,
                    node_id,
                    turn_id,
                    now,
                    notes,
                )
        if move is not None and again:
            after = translate(
                revision.snapshot,
                again,
                revision=revision.revision,
                seed=record.seed,
                judged=True,
            )
            if after.updates:
                revision = self._stage(
                    session,
                    record,
                    revision,
                    after.updates,
                    path,
                    node_id,
                    turn_id,
                    now,
                    notes,
                )
        laid = self._lay_out(story_id, record, revision)
        if laid:
            revision = self._stage(
                session, record, revision, laid, path, node_id, turn_id, now, notes
            )
        return notes

    def _lay_out(
        self, story_id: UUID, record: MapRecord, revision: Revision
    ) -> list[SpatialUpdate]:
        """The updates that lay out the sketched room the Sojourner stands
        in, putting them on a square; or none."""
        truth = revision.snapshot
        token = truth.token_by_ref(party_ref(story_id))
        if token is None or token.square is not None:
            return []
        placement = next(
            (p for p in truth.coarse.placements if p.token_id == token.token_id),
            None,
        )
        zones = {z.zone_id: z.area_id for z in truth.coarse.zones}
        area = (
            truth.area(zones[placement.zone_id])
            if placement is not None and placement.zone_id in zones
            else None
        )
        if area is None or area.level == "gridded":
            return []
        update = RefineArea(
            base_revision=revision.revision, area=area.area_id, seed_placements=True
        )
        refined, used, reasons = self._refiner(truth, update, record.seed)
        if refined is None or used is None:
            logger.info(
                "branching room %s stays sketched for story %s: %s",
                area.area_id,
                story_id,
                "; ".join(reasons),
            )
            return []
        out: list[SpatialUpdate] = [used]
        seen = explored(refined, revision.revision)
        if seen is not None:
            out.append(seen)
        return out

    @staticmethod
    def _stage(
        session: Session,
        record: MapRecord,
        revision: Revision,
        updates: list[SpatialUpdate],
        path: store.Path,
        node_id: UUID | None,
        turn_id: UUID | None,
        now: datetime,
        notes: list[str],
    ) -> Revision:
        moved = next((u for u in updates if isinstance(u, MoveToken)), None)
        if moved is not None:
            seen = explored_along(revision.snapshot, moved, revision.revision)
            if seen is not None:
                updates = [*updates, seen]
        try:
            return store.stage_revision(
                session,
                map_id=record.map_id,
                updates=updates,
                base_revision=revision.revision,
                now=now,
                turn_id=turn_id,
                node_id=node_id,
                path=path,
            )
        except UpdateRefused as exc:
            notes.append(f"the map couldn't take it: {exc}")
            return revision


__all__ = [
    "JUDGED",
    "NOT_HERE",
    "NOT_LAID_OUT",
    "PIT_IN_WAY",
    "BranchingMove",
    "BranchingScene",
    "BranchingSceneService",
    "Settled",
    "branch_path",
    "explored_along",
    "judged_allowance",
    "move_text",
    "party_ref",
    "path_in",
    "settle",
    "settle_heights",
    "step_refusal",
]
