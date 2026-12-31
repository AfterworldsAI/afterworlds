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
from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.mapper import coords, store
from afterworlds.mapper.geometry import edge_between, edge_fact, is_door
from afterworlds.mapper.models import (
    MapRecord,
    MarkExplored,
    MoveToken,
    RefineArea,
    Revision,
    Snapshot,
    SpatialUpdate,
    Square,
    Token,
    door_sides,
)
from afterworlds.mapper.narration import slug
from afterworlds.mapper.updates import UpdateRefused, footprint_free
from afterworlds.mapper.views import (
    MAX_ROUTE_SQUARES,
    Allowance,
    party_sight,
    player_snapshot,
    player_view,
    text_view,
)
from afterworlds.models.session import BranchNode
from afterworlds.models.spatial_narration import StopReport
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


def _pit_squares(snap: Snapshot) -> frozenset[Square]:
    return frozenset(s for p in snap.pits for s in p.squares)


def _solid(snap: Snapshot, square: Square) -> bool:
    """Rock, the map's edge, or a thing that blocks a step."""
    return snap.char(square) in "# " or any(
        f.blocks_step and square in f.squares for f in snap.features
    )


def _cuts_corner(snap: Snapshot, a: Square, b: Square) -> bool:
    """A diagonal step from *a* to *b* passes a wall or door on a corner
    line, or a solid square beside it."""
    n1, n2 = (b[0], a[1]), (a[0], b[1])
    for x, y in ((a, n1), (a, n2), (n1, b), (n2, b)):
        fact = edge_fact(snap, edge_between(x, y))
        if fact.wall or fact.door is not None:
            return True
    return _solid(snap, n1) or _solid(snap, n2)


def step_refusal(
    snap: Snapshot, a: Square, b: Square, *, floor: frozenset[Square]
) -> str | None:
    """Why a step from *a* to *b* can't be drawn on *snap* (a player
    snapshot), or ``None``. Doors are drawn through in any state: whether a
    shut one opens is the story's. A pit square is drawn onto only from the
    pit's own floor (*floor*, where the route starts)."""
    if max(abs(a[0] - b[0]), abs(a[1] - b[1])) != 1:
        return NOT_A_STEP
    if not snap.on_map(b):
        return OFF_MAP
    if _solid(snap, b):
        return SOLID
    if b in _pit_squares(snap) and b not in floor:
        return PIT_IN_WAY
    if a[0] == b[0] or a[1] == b[1]:
        fact = edge_fact(snap, edge_between(a, b))
        if fact.wall and (fact.door is None or fact.door.hidden):
            return WALL
        return None
    return CORNER if _cuts_corner(snap, a, b) else None


def _floor(snap: Snapshot, start: Square) -> frozenset[Square]:
    pit = snap.pit_at(start)
    return frozenset(pit.squares) if pit is not None else frozenset()


def judged_allowance(player: Snapshot, token: Token) -> Allowance:
    """Where the Sojourner could draw to on *player*: every known square a
    route of drawable steps reaches and they could stand on, with the
    shortest such route. ``speed_ft`` and ``dash_ft`` are 0 and ``costs``
    are drawn distances only: the story judges how far they get."""
    out = Allowance(token_id=token.token_id, speed_ft=0, dash_ft=0, judged=True)
    if token.square is None:
        return out
    start = token.square
    floor = _floor(player, start)
    routes: dict[Square, tuple[Square, ...]] = {start: (start,)}
    queue = deque([start])
    while queue:
        here = queue.popleft()
        if len(routes[here]) >= MAX_ROUTE_SQUARES:
            continue  # no longer route can be sent
        for dc, dr in _NEIGHBOURS:
            nxt = (here[0] + dc, here[1] + dr)
            if nxt in routes or step_refusal(player, here, nxt, floor=floor):
                continue
            routes[nxt] = (*routes[here], nxt)
            queue.append(nxt)
    ends = {
        s: r
        for s, r in routes.items()
        if s != start and footprint_free(player, token, s) is None
    }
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


def move_text(player: Snapshot, route: Sequence[Square]) -> str:
    """The drawn move as every pass reads it: the route, what it passes and
    the doors it crosses, and that the story judges how far it gets."""
    squares = " ".join(coords.label(s) for s in route)
    passed: list[str] = []
    seen: set[str] = set()

    def note(key: str, text: str) -> None:
        if key not in seen:
            seen.add(key)
            passed.append(text)

    near = {
        (s[0] + dc, s[1] + dr) for s in route for dc in (-1, 0, 1) for dr in (-1, 0, 1)
    }
    for a, b in zip(route, route[1:], strict=False):
        if a[0] == b[0] or a[1] == b[1]:
            door = player.door_at(edge_between(a, b))
            if door is not None and not door.hidden:
                name = door.label or door.feature_id
                note(door.feature_id, f"crosses {name} ({door.state or 'closed'})")
    for f in player.features:
        if f.hidden or is_door(f) or not f.squares:
            continue
        if any(s in near for s in f.squares):
            note(f.feature_id, f"passes {f.label or f.feature_id}")
    for p in player.pits:
        if any(s in near for s in p.squares):
            note(p.pit_id, f"passes pit {p.label or p.pit_id}, {p.depth_ft} ft deep")
    for lv in player.levels:
        if any(s in near for s in lv.squares):
            note(lv.level_id, f"passes {lv.label or lv.level_id}")
    mover = next((t for t in player.tokens if t.square == route[0]), None)
    for t in player.tokens:
        if t is mover or t.square is None:
            continue
        if any(s in near for s in [t.square]):
            note(t.token_id, f"passes {t.label or t.token_id}")
    lines = [f"Intended move (drawn): You along {squares}."]
    if passed:
        lines.append("Along the way it " + "; ".join(passed) + ".")
    lines.append(
        "The story judges how far the Sojourner gets. Sojourn moves them to"
        " the end of the line unless the prose stops them short; say where."
    )
    return "\n".join(lines)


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
    pits = _pit_squares(truth)
    floor = _floor(truth, route[0])
    kept = [route[0]]
    for a, b in zip(route, route[1:], strict=False):
        if not truth.on_map(b) or _solid(truth, b) or (b in pits and b not in floor):
            break
        if a[0] == b[0] or a[1] == b[1]:
            if edge_fact(truth, edge_between(a, b)).blocks:
                break
        elif _cuts_corner(truth, a, b):
            break  # the same corner rule as drawing, on what the story left
        kept.append(b)
    while len(kept) > 1 and footprint_free(truth, token, kept[-1]) is not None:
        kept.pop()
    if len(kept) < 2:
        return Settled(None, "nothing let the Sojourner leave their square")
    short = "" if len(kept) == len(move.route) else " (stopped short)"
    return Settled(
        MoveToken(base_revision=revision, token_id=token.token_id, route=tuple(kept)),
        f"moved to {coords.label(kept[-1])}{short}",
    )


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
    seen: set[Square] = set()
    for square in move.route:
        at = truth.model_copy(
            update={
                "tokens": tuple(
                    (
                        t.model_copy(update={"square": square})
                        if t.token_id == move.token_id
                        else t
                    )
                    for t in truth.tokens
                )
            }
        )
        seen |= party_sight(at)
    new = [s for s in sorted(seen) if not truth.is_explored(s)]
    if not new:
        return None
    return MarkExplored(base_revision=revision, squares=tuple(new))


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
        floor = _floor(player, route[0])
        for a, b in zip(route, route[1:], strict=False):
            reason = step_refusal(player, a, b, floor=floor)
            if reason is not None:
                raise RouteRefused(reason, coords.label(b))
        if footprint_free(player, token, route[-1]) is not None:
            raise RouteRefused(OCCUPIED_END, coords.label(route[-1]))
        move = BranchingMove(map_id=record.map_id, route=route, token_id=token.token_id)
        return BranchingScene(
            record,
            revision,
            text_view(player, label=record.label),
            move,
            move_text(player, route),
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
    ) -> list[str]:
        """Stage, in the Turn's *session*, the drawn move as far as the prose
        let it go, then lay out the room the Sojourner stands in if it is
        still a sketch, so the next move can be drawn. Returns notes on what
        it did or dropped; raises only for a store failure."""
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
    "step_refusal",
]
