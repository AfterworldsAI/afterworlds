"""Refine a coarse area into squares (map generation doc, issue #211).

Fixed facts go down first (what the story and earlier Turns established, and
what this update specifies); seeded fill supplies only what nothing
specified: python-tcod BSP indoors, tcod noise outdoors. Each area's fill
uses a seed derived from the map's seed and the area's id, so the same seed
and Turns give the same squares.

A refinement is refused, with a reason, when it would contradict a coarse
fact, name something unknown, put a door between areas that don't touch,
leave a creature no room, or leave parts of the area unreachable. Committed
detail is never moved or reshaped: only the area's unspecified squares are
filled.
"""

from __future__ import annotations

import hashlib
from collections import deque

import tcod.bsp
import tcod.noise
import tcod.random

from afterworlds.mapper import coords, flight, heights
from afterworlds.mapper.geometry import chebyshev, edge_between, edge_fact, sight_line
from afterworlds.mapper.models import (
    DOOR_KINDS,
    FEET_PER_SQUARE,
    TERRAIN_CHARS,
    Area,
    CoarsePlacement,
    Edge,
    Feature,
    RefineArea,
    Snapshot,
    Square,
    Token,
    door_lines,
    door_sides,
    door_width_squares,
    token_squares,
)

GENERATOR_VERSION = "mapper-m1-1"


class RefinementFailed(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def area_seed(map_seed: int, area_id: str, attempt: int = 0) -> int:
    digest = hashlib.sha256(f"{map_seed}:{area_id}:{attempt}".encode()).digest()
    return int.from_bytes(digest[:4], "big")


def refine_area(snap: Snapshot, update: RefineArea, *, seed: int) -> Snapshot:
    """*snap* with *update*'s area gridded, or :class:`UpdateRefused`. The
    update's own ``attempt`` picks the derived seed, so a revision replays."""
    from afterworlds.mapper.updates import UpdateRefused

    try:
        return _refine(snap, update, area_seed(seed, update.area, update.attempt))
    except RefinementFailed as exc:
        raise UpdateRefused(exc.reason) from exc


def _refine(snap: Snapshot, u: RefineArea, seed: int) -> Snapshot:
    area = snap.area(u.area)
    if area is None:
        raise RefinementFailed(f"nothing called {u.area}")
    if area.level != "coarse":
        raise RefinementFailed(f"{area.label} already has squares")
    c0, r0, w, h = area.bounds
    if c0 < 0 or r0 < 0 or c0 + w > snap.width or r0 + h > snap.height:
        raise RefinementFailed("the map would exceed its bounds")
    setting = u.setting or area.setting
    if u.seed_placements or any(
        not p.squares and p.area_id == area.area_id for p in snap.pits
    ):
        # Things the story named here but nothing laid out (a door in a
        # wall, a ledge, a rope at the ledge) get seeded squares first, so
        # every later step treats them as fixed (issue #211 M3).
        snap = _seeded_features(snap, area, _stated_solid(area, u), seed)

    rows = [list(r) for r in snap.terrain]
    # 1. Fixed terrain this update states.
    if u.terrain is not None:
        if len(u.terrain) != h or any(len(line) != w for line in u.terrain):
            raise RefinementFailed(f"the terrain doesn't fit {area.label}")
        for dr, line in enumerate(u.terrain):
            for dc, ch in enumerate(line):
                if ch not in TERRAIN_CHARS:
                    raise RefinementFailed(f"{ch!r} is not terrain")
                if ch != " ":
                    rows[r0 + dr][c0 + dc] = ch
    # 2. Pits: every pit inside the area, with its depth (pydantic requires it).
    for pit in u.pits:
        for s in pit.squares:
            if not area.contains(s):
                raise RefinementFailed(f"pit {pit.pit_id} doesn't fit {area.label}")
            rows[s[1]][s[0]] = "_"
    # Pits the story named here and seeding just dug stay open whatever
    # terrain the update states (issue #211 M4).
    for pit in snap.pits:
        for s in pit.squares:
            if area.contains(s):
                rows[s[1]][s[0]] = "_"
    # Raised levels too: a refinement changes only its own area.
    for level in u.levels:
        if any(not area.contains(s) for s in level.squares):
            raise RefinementFailed(f"level {level.level_id} doesn't fit {area.label}")
    # 3. Seeded fill of what nothing specified.
    fill = _fill(area, setting, seed)
    for (c, r), ch in fill.items():
        if rows[r][c] == " ":
            rows[r][c] = ch
    terrain = tuple("".join(r) for r in rows)

    # 4. Walls: indoors, the area's boundary, then any the update names.
    hwalls = [list(r) for r in snap.hwalls]
    vwalls = [list(r) for r in snap.vwalls]
    walls = list(u.walls)
    for e in walls:
        # A wall the update names sits inside the area or on its boundary, so
        # committed geography elsewhere keeps its routes.
        if not _touches(area, e):
            raise RefinementFailed(f"a wall isn't in {area.label}")
    if area.indoors:
        walls.extend(_boundary(area))
    for e in walls:
        _set_wall(snap, hwalls, vwalls, e)

    # 5. Features and doors.
    features = list(snap.features)
    known_ids = {f.feature_id for f in features}
    for f in u.features:
        if f.feature_id in known_ids:
            raise RefinementFailed(f"{f.feature_id} already exists")
        for s in f.squares:
            if not area.contains(s):
                raise RefinementFailed(f"{f.label or f.feature_id} doesn't fit")
        if f.edge is not None:
            for e in door_lines(f):
                _check_door_joins(snap, area, e)
                _set_wall(snap, hwalls, vwalls, e)
        features.append(f)
    # Doors the coarse layer already named in this area's walls keep a line.
    for f in snap.features:
        for e in door_lines(f):
            if _touches(area, e):
                _set_wall(snap, hwalls, vwalls, e)

    gridded = area.model_copy(update={"level": "gridded", "setting": setting})
    staged = snap.model_copy(
        update={
            "terrain": terrain,
            "hwalls": tuple("".join(r) for r in hwalls),
            "vwalls": tuple("".join(r) for r in vwalls),
            "areas": tuple(
                gridded if a.area_id == area.area_id else a for a in snap.areas
            ),
            "features": tuple(features),
            "pits": (*snap.pits, *u.pits),
            "levels": (*snap.levels, *u.levels),
        }
    )
    if u.light is not None:
        staged = _with_light(staged, area, u.light)

    # 6. Placements of coarse tokens.
    zone_area = {z.zone_id: z.area_id for z in snap.coarse.zones}
    placed = dict(u.placements)
    if u.seed_placements:
        placed = _seeded_placements(snap, staged, area, placed, seed)
    for token_id in placed:
        if staged.token(token_id) is None:
            raise RefinementFailed(f"nothing called {token_id}")
    tokens = []
    for t in staged.tokens:
        if t.token_id not in placed:
            tokens.append(t)
            continue
        sq = placed[t.token_id]
        if not area.contains(sq):
            raise RefinementFailed(f"{coords.label(sq)} isn't in {area.label}")
        tokens.append(t.model_copy(update={"square": sq}))
    staged = staged.model_copy(update={"tokens": tuple(tokens)})
    # A creature told of in the air goes up over the square it was given, before
    # those on the ground find their feet beneath it.
    up = {
        p.token_id: p.height_ft or 0
        for p in snap.coarse.placements
        if p.token_id in placed
    }
    for token_id in sorted(placed, key=lambda t: (not up.get(t, 0), t)):
        token = staged.token(token_id)
        assert token is not None  # noqa: S101 — checked above
        put = at_height_told(staged, token, up.get(token_id, 0))
        staged = staged.model_copy(
            update={
                "tokens": tuple(
                    put if t.token_id == token_id else t for t in staged.tokens
                )
            }
        )
    for p in snap.coarse.placements:
        in_area = zone_area.get(p.zone_id) == area.area_id
        if in_area and p.token_id not in placed:
            raise RefinementFailed(f"{p.token_id} has no square in {area.label}")
    remaining = tuple(p for p in staged.coarse.placements if p.token_id not in placed)
    staged = staged.model_copy(
        update={"coarse": staged.coarse.model_copy(update={"placements": remaining})}
    )

    # 7. Every coarse fact still holds.
    _check_coarse(snap, staged, area, placed)
    # 8. The area's open squares reach each other.
    _check_reachable(staged, area)
    return staged


def _fill(area: Area, setting: str, seed: int) -> dict[Square, str]:
    c0, r0, w, h = area.bounds
    out: dict[Square, str] = {(c, r): "." for c, r in area.squares()}
    rng = tcod.random.Random(tcod.random.MERSENNE_TWISTER, seed)
    if area.indoors:
        # BSP: split the room and leave a little rubble in one leaf, away
        # from the walls, so the fill varies with the seed but never blocks.
        bsp = tcod.bsp.BSP(x=c0, y=r0, width=w, height=h)
        bsp.split_recursive(
            depth=2,
            min_width=3,
            min_height=3,
            max_horizontal_ratio=1.5,
            max_vertical_ratio=1.5,
            seed=rng,
        )
        leaves = [n for n in bsp.inverted_level_order() if not n.children]
        if leaves and setting == "natural":
            leaf = leaves[rng.randint(0, len(leaves) - 1)]
            for c in range(leaf.x + 1, leaf.x + leaf.width - 1):
                for r in range(leaf.y + 1, leaf.y + leaf.height - 1):
                    out[(c, r)] = ","
    else:
        noise = tcod.noise.Noise(dimensions=2, seed=rng)
        for c, r in area.squares():
            if noise.get_point(c / 4.0, r / 4.0) > 0.45:
                out[(c, r)] = ","
    return out


def _boundary(area: Area) -> list[Edge]:
    c0, r0, w, h = area.bounds
    edges = [Edge(orient="h", col=c, row=r0) for c in range(c0, c0 + w)]
    edges += [Edge(orient="h", col=c, row=r0 + h) for c in range(c0, c0 + w)]
    edges += [Edge(orient="v", col=c0, row=r) for r in range(r0, r0 + h)]
    edges += [Edge(orient="v", col=c0 + w, row=r) for r in range(r0, r0 + h)]
    return edges


def _touches(area: Area, edge: Edge) -> bool:
    a, b = edge.sides()
    return area.contains(a) or area.contains(b)


def _set_wall(
    snap: Snapshot, hw: list[list[str]], vw: list[list[str]], e: Edge
) -> None:
    if e.orient == "h":
        if not (0 <= e.row <= snap.height and 0 <= e.col < snap.width):
            raise RefinementFailed("a wall is off the map")
        hw[e.row][e.col] = "-"
    else:
        if not (0 <= e.row < snap.height and 0 <= e.col <= snap.width):
            raise RefinementFailed("a wall is off the map")
        vw[e.row][e.col] = "|"


def _check_door_joins(snap: Snapshot, area: Area, edge: Edge) -> None:
    """A door sits on a line with a square on each side, one of them in the
    area being refined."""
    a, b = edge.sides()
    if not (snap.on_map(a) and snap.on_map(b)) or not (
        area.contains(a) or area.contains(b)
    ):
        raise RefinementFailed("a door joins areas that don't touch")


def _with_light(snap: Snapshot, area: Area, lit: bool) -> Snapshot:

    fid = f"light:{area.area_id}"
    features = tuple(f for f in snap.features if f.feature_id != fid)
    if lit:
        c0, r0, _, _ = area.bounds
        features = (
            *features,
            Feature(
                feature_id=fid,
                kind="light_source",
                label=f"light in {area.label}",
                squares=((c0, r0),),
                emits_light=True,
            ),
        )
    return snap.model_copy(update={"features": features})


def _seeded_placements(
    before: Snapshot,
    staged: Snapshot,
    area: Area,
    placed: dict[str, Square],
    seed: int,
) -> dict[str, Square]:
    """*placed* plus a seeded square for each coarse token in *area* that it
    leaves out: the first square, in seeded order, with room that keeps the
    token's ``at`` and its ``beside`` relations. A token beside (or at) a token
    still waiting for its square here is placed after it, and a pair beside
    each other both ways is held to it from the second one placed. A token
    with no such square is left out, and the refinement then fails naming
    it."""
    zone_area = {z.zone_id: z.area_id for z in before.coarse.zones}
    rng = tcod.random.Random(tcod.random.MERSENNE_TWISTER, seed ^ 0x5EED)
    out = dict(placed)
    taken = set(out.values())
    #: Those given a square here so far, as high as they are.
    given: dict[str, Token] = {}
    pending = [
        p
        for p in before.coarse.placements
        if zone_area.get(p.zone_id) == area.area_id
        and p.token_id not in out
        and staged.token(p.token_id) is not None
    ]
    waiting = {p.token_id for p in pending}
    besides = [
        (r.subject, r.object) for r in before.coarse.relations if r.relation == "beside"
    ]
    # A placement ``at`` a thing is held beside it the same way.
    besides += [
        (p.token_id, p.at) for p in before.coarse.placements if p.at is not None
    ]
    for p in _beside_order(pending, besides, waiting):
        token = staged.token(p.token_id)
        assert token is not None
        waiting.discard(p.token_id)
        # Each thing this token must be beside that has its place by now: the
        # objects of its own relations, and the subjects of relations naming
        # it whose token was placed first (beside, between two tokens, holds
        # both ways).
        near = [b for a, b in besides if a == p.token_id and b not in waiting]
        near += [
            a
            for a, b in besides
            if b == p.token_id and a in out and staged.token(a) is not None
        ]
        # A thing or ledge seeded beside it first, while it had no square,
        # holds it the other way (a rope beside the guard).
        near += [
            a
            for a, b in besides
            if b == p.token_id and staged.token(a) is None and _placed(staged, a)
        ]
        squares = area.squares()
        order = sorted(squares, key=lambda s: (rng.randint(0, 1 << 30), s))
        # On what is raised there, or above a pit or someone else's square,
        # when no other is left.
        order.sort(key=lambda s: s in taken or staged.pit_at(s) is not None)
        for sq in order:
            if sq in taken and not p.height_ft and not heights.levels_at(staged, sq):
                continue
            trial = token.model_copy(update={"square": sq})
            others = tuple(
                given.get(t.token_id)
                or (
                    t.model_copy(update={"square": out[t.token_id]})
                    if t.token_id in out
                    else t
                )
                for t in staged.tokens
                if t.token_id != token.token_id
            )
            probe = staged.model_copy(update={"tokens": (*others, trial)})
            try:
                trial = at_height_told(probe, trial, p.height_ft or 0)
            except RefinementFailed:
                continue
            if any(not _beside(probe, sq, b) for b in near):
                continue
            out[p.token_id] = sq
            given[p.token_id] = trial
            taken.add(sq)
            break
    return out


def clear_aloft(
    snap: Snapshot, area: Area, token: Token, up_ft: int, near: str | None
) -> Token | None:
    """*token*, given a square of *area*, *up_ft* above it (standing, for 0):
    there if that is
    clear, else above the nearest square that is (beside *near*, when it is
    given); ``None`` when none is."""
    at = token.square
    assert at is not None  # noqa: S101 — the caller placed it
    for sq in sorted(
        area.squares(),
        key=lambda s: (snap.pit_at(s) is not None, chebyshev(s, at), s),
    ):
        trial = token.model_copy(update={"square": sq})
        if near is not None and _placed(snap, near) and not _beside(snap, sq, near):
            continue
        try:
            return at_height_told(snap, trial, up_ft)
        except RefinementFailed:
            continue
    return None


def _beside_order(
    pending: list[CoarsePlacement],
    besides: list[tuple[str, str]],
    waiting: set[str],
) -> list[CoarsePlacement]:
    """*pending* with each token after the waiting tokens it must be beside,
    in their own order otherwise. A loop of such relations is broken at its
    first token in that order."""
    by_id = {p.token_id: p for p in pending}
    done: set[str] = set()
    out: list[CoarsePlacement] = []

    def visit(token_id: str, seen: frozenset[str]) -> None:
        if token_id in done or token_id in seen:
            return
        for a, b in besides:
            if a == token_id and b in waiting and b in by_id:
                visit(b, seen | {token_id})
        if token_id not in done:
            done.add(token_id)
            out.append(by_id[token_id])

    for p in pending:
        visit(p.token_id, frozenset())
    return out


def _flat(snap: Snapshot, thing: str) -> Snapshot:
    """*snap* with no raised levels and *thing* of no stated height, so what
    lies across the floor between two creatures counts however low or high it
    is."""
    return snap.model_copy(
        update={
            "levels": (),
            "features": tuple(
                (
                    f.model_copy(update={"top_ft": None, "bottom_ft": None})
                    if f.feature_id == thing
                    else f
                )
                for f in snap.features
            ),
        }
    )


def at_height_told(snap: Snapshot, token: Token, up_ft: int) -> Token:
    """*token* at the square it was given, *up_ft* above what is there, or
    standing for 0. In the air it needs the space there and none on the ground
    below. Raises :class:`RefinementFailed` where there isn't any."""
    if not up_ft:
        return standing(snap, token)
    _check_ground(snap, token)
    aloft = flight.raised(snap, token.model_copy(update={"z_ft": None}), up_ft)
    if aloft is None or not heights.is_aloft(snap, aloft):
        # Too low over the top of what is raised there: up from beneath it.
        aloft = flight.raised(snap, standing(snap, token), up_ft)
    if aloft is None or heights.sharing_space(snap, aloft):
        raise RefinementFailed(
            f"{token.label or token.token_id} has no room {up_ft} ft up at"
            f" {coords.label(token.square or (0, 0))}"
        )
    return aloft


def standing(snap: Snapshot, token: Token) -> Token:
    """*token* standing at the square it was given: on top, or where there
    isn't the space there, on the highest surface beneath that has it. Raises
    :class:`RefinementFailed` when none does."""
    assert token.square is not None  # noqa: S101 — the caller placed it
    top = token.model_copy(update={"z_ft": None})
    try:
        _check_room(snap, top)
        return top
    except RefinementFailed as exc:
        squares = [s for s in token_squares(token) if snap.on_map(s)]
        if len(squares) < len(token_squares(token)):
            raise
        for z in sorted(heights.footholds(snap, squares), reverse=True)[1:]:
            lower = heights.at_height(snap, token, token.square, z)
            try:
                _check_room(snap, lower)
            except RefinementFailed:
                continue
            return lower
        raise exc


def _check_ground(snap: Snapshot, token: Token, stands_ft: int | None = None) -> None:
    """Refuses rock or the map's edge under *token*, and for one that stands,
    at *stands_ft*, a pit with nothing over it to stand on."""
    for s in token_squares(token):
        if (
            not snap.on_map(s)
            or snap.char(s) == "#"
            or (
                stands_ft is not None
                and snap.char(s) == "_"
                and not heights.held_over(snap, s, stands_ft)
            )
        ):
            raise RefinementFailed(
                f"{token.label or token.token_id} has no room at {coords.label(s)}"
            )


def _check_room(snap: Snapshot, token: Token) -> None:
    z = heights.z_of(snap, token) or 0
    _check_ground(snap, token, z)
    span = (z, z + heights.body_ft(token.footprint))
    for s in token_squares(token):
        for other in snap.tokens:
            theirs = heights.span_ft(snap, other)
            if (
                other.token_id != token.token_id
                and s in token_squares(other)
                and (theirs is None or heights.overlaps(span, theirs))
            ):
                raise RefinementFailed(
                    f"{token.label or token.token_id} has no room at {coords.label(s)}"
                )
        # A thing no one can step into (a pillar, a boulder) holds its square;
        # a beam overhead leaves it free.
        if heights.thing_blocking(snap, s, span) is not None:
            raise RefinementFailed(
                f"{token.label or token.token_id} has no room at {coords.label(s)}"
            )
    # On or beneath a balcony only with the height to stand.
    if heights.cramped(snap, token) and token.square is not None:
        raise RefinementFailed(
            f"{token.label or token.token_id} has no room at"
            f" {coords.label(token.square)}"
        )


def _check_coarse(
    before: Snapshot, after: Snapshot, area: Area, placed: dict[str, Square]
) -> None:
    zones = {z.zone_id: z for z in before.coarse.zones}
    for p in before.coarse.placements:
        if p.token_id not in placed:
            continue
        sq = placed[p.token_id]
        zone = zones.get(p.zone_id)
        if zone is not None and zone.area_id != area.area_id:
            raise RefinementFailed(f"{p.token_id} would leave {zone.label}")
        if p.at is not None and not _beside(after, sq, p.at):
            raise RefinementFailed(f"{p.token_id} would no longer be at {p.at}")
    for rel in before.coarse.relations:
        if rel.relation == "across" and rel.via is not None:
            a, b = after.token(rel.subject), after.token(rel.object)
            if a is None or b is None or a.square is None or b.square is None:
                continue
            line = sight_line(_flat(after, rel.via), a.square, b.square)
            if f"feature:{rel.via}" not in line.passes_through:
                raise RefinementFailed(
                    f"{rel.via} would no longer lie between {rel.subject} and"
                    f" {rel.object}"
                )
        elif rel.relation == "in_wall" and rel.side is not None:
            f = after.feature(rel.subject)
            target = after.area(rel.object)
            if f is None or f.edge is None or target is None:
                continue
            if target.area_id == area.area_id and _side_of(target, f.edge) != rel.side:
                raise RefinementFailed(
                    f"{f.label or f.feature_id} would leave the {rel.side} wall"
                )
        elif rel.relation == "beside":
            t = after.token(rel.subject)
            placed_here = (
                t is not None and t.square is not None and rel.subject in placed
            )
            if placed_here and not _beside(after, t.square, rel.object):  # type: ignore[union-attr,arg-type]
                raise RefinementFailed(
                    f"{rel.subject} would no longer be beside {rel.object}"
                )
            # A thing beside a creature placed here: some square of the thing
            # is beside it (beside holds both ways).
            f = after.feature(rel.subject)
            if (
                f is not None
                and f.squares
                and rel.object in placed
                and not any(_beside(after, sq, rel.object) for sq in f.squares)
            ):
                raise RefinementFailed(
                    f"{f.label or f.feature_id} would no longer be beside"
                    f" {rel.object}"
                )


def _stated_solid(area: Area, u: RefineArea) -> set[Square]:
    """The squares *u* itself claims: its solid terrain, and the squares of
    the pits, levels and things it places, so nothing the story named is
    seeded on top of them (issue #211 M4)."""
    solid: set[Square] = set()
    for pit in u.pits:
        solid.update(pit.squares)
    for lv in u.levels:
        solid.update(lv.squares)
    for f in u.features:
        solid.update(f.squares)
    if u.terrain is not None:
        c0, r0, _, _ = area.bounds
        for dr, line in enumerate(u.terrain):
            for dc, ch in enumerate(line):
                if ch == "#":
                    solid.add((c0 + dc, r0 + dr))
    return solid


def settle(snap: Snapshot, area_id: str, seed: int) -> Snapshot:
    """*snap* with a place for each thing the story named in an area that
    already has squares (a rope tied at a ledge after the room was drawn):
    squares for a ledge along its wall, a line for a door, a free floor
    square for anything else, chosen as refinement chooses them. Committed
    geography never moves. Raises :class:`RefinementFailed` for an area
    without squares or a thing with no place that keeps its facts."""
    area = snap.area(area_id)
    if area is None:
        raise RefinementFailed(f"nothing called {area_id}")
    if area.level != "gridded":
        raise RefinementFailed(f"{area.label} has no squares yet")
    solid = {
        sq
        for sq in area.squares()
        if snap.char(sq) in "# _" or snap.pit_at(sq) is not None
    }
    for t in snap.tokens:
        solid.update(token_squares(t))
    for f in snap.features:
        if f.blocks_step:
            solid.update(sq for sq in f.squares if heights.blocks_standing(snap, sq))
    coarse = {lv.level_id for lv in snap.levels if not lv.squares}
    settled = _seeded_features(snap, area, solid, seed)
    for lv in settled.levels:
        if lv.level_id in coarse and any(sq in solid for sq in lv.squares):
            raise RefinementFailed(f"{lv.label or lv.level_id} has no room here")
    return settled


def _seeded_features(
    snap: Snapshot, area: Area, solid: set[Square], seed: int
) -> Snapshot:
    """*snap* with squares for each coarse level held to *area*, a line for
    each coarse door in one of its walls, the squares of each pit held to it,
    and a square for each other coarse feature inside it, in that order, so a
    thing beside a ledge, a door or a pit finds it placed. Each choice is the
    first, in seeded order, that keeps the thing's coarse facts and avoids
    *solid*; a thing with no such place is left coarse and the refinement
    then fails naming it."""
    rng = tcod.random.Random(tcod.random.MERSENNE_TWISTER, seed ^ 0xFEA7)
    rels = snap.coarse.relations
    besides = [(r.subject, r.object) for r in rels if r.relation == "beside"]
    besides += [(r.object, r.subject) for r in rels if r.relation == "beside"]

    # 1. Levels: a strip two squares deep along the named wall (or the north
    # wall), short of the corners where the side is long enough.
    levels = list(snap.levels)
    taken: set[Square] = set()
    for i, lv in enumerate(levels):
        if lv.squares or lv.area_id != area.area_id:
            continue
        squares = _strip(area, lv.along or "north", 2)
        levels[i] = lv.model_copy(update={"squares": tuple(squares)})
        taken |= set(squares)
    snap = snap.model_copy(update={"levels": tuple(levels)})

    # 2. Doors: a line on the named wall, where any area it joins lies on
    # the far side.
    features = list(snap.features)
    for i, f in enumerate(features):
        if f.squares or f.edge is not None or f.kind not in DOOR_KINDS:
            continue
        wall = next(
            (
                r
                for r in rels
                if r.relation == "in_wall" and r.subject == f.feature_id and r.side
            ),
            None,
        )
        joined_areas = {
            a
            for r in rels
            if r.relation == "joined_by" and r.via == f.feature_id
            for a in (r.subject, r.object)
        }
        if wall is None and area.area_id not in joined_areas:
            continue
        if (
            wall is not None
            and wall.object != area.area_id
            and (area.area_id not in joined_areas)
        ):
            continue
        # As wide as the story made it, or as much of that as the wall holds.
        edges: list[Edge] = []
        fitted = f
        for n in range(door_width_squares(f.width_ft), 0, -1):
            if n != door_width_squares(f.width_ft):
                fitted = f.model_copy(update={"width_ft": n * FEET_PER_SQUARE})
            edges = _door_lines(snap, area, wall, joined_areas - {area.area_id}, n)
            if edges:
                break
        if not edges:
            # Left coarse it would never be drawn: this attempt fails.
            raise RefinementFailed(
                f"{f.label or f.feature_id} has no place in a wall of {area.label}"
            )
        pick = edges[rng.randint(0, len(edges) - 1)]
        features[i] = fitted.model_copy(update={"edge": pick})
        # The next door in this wall sees this one's line as taken.
        snap = snap.model_copy(update={"features": tuple(features)})
    snap = snap.model_copy(update={"features": tuple(features)})

    # 3. Pits the story named here (issue #211 M4): dug inside the room,
    # clear of its walls and its ledges, before the things that may stand
    # beside them.
    snap = _dug_pits(snap, area, taken | solid, rng)
    for p in snap.pits:
        taken |= set(p.squares)

    # 4. Everything else inside the area: a free floor square, beside
    # whatever it must be beside that has its place by now.
    inside = {
        r.subject for r in rels if r.relation == "inside" and r.object == area.area_id
    }
    features = list(snap.features)
    for f in features:
        if f.bottom_ft is None:
            taken |= set(f.squares)
    for i, f in enumerate(features):
        if f.squares or f.edge is not None or f.feature_id not in inside:
            continue
        near = [b for a, b in besides if a == f.feature_id]
        if f.kind == "beam":
            features[i] = f.model_copy(update={"squares": _span(snap, area, near, rng)})
            continue
        order = sorted(area.squares(), key=lambda q: (rng.randint(0, 1 << 30), q))
        probe = snap.model_copy(update={"features": tuple(features)})
        for sq in order:
            if sq in taken or sq in solid:
                continue
            if any(not _beside(probe, sq, b) for b in near if _placed(probe, b)):
                continue
            features[i] = f.model_copy(update={"squares": (sq,)})
            taken.add(sq)
            break
        else:
            # The area would be drawn without it, and a drawn area is never
            # drawn again: this attempt fails, and the map stays coarse if
            # every attempt does.
            raise RefinementFailed(
                f"{f.label or f.feature_id} has no room in {area.label}"
            )
    return snap.model_copy(update={"features": tuple(features)})


def _span(
    snap: Snapshot, area: Area, near: list[str], rng: tcod.random.Random
) -> tuple[Square, ...]:
    """The squares a beam crosses: from wall to wall the shorter way, beside
    what the story put it beside where it can be, and clear of the room's
    raised levels where there is a line that is. It hangs over the floor, so
    what stands there doesn't matter."""
    c0, r0, w, h = area.bounds
    if w <= h:
        lines = [[(c, r) for c in range(c0, c0 + w)] for r in range(r0, r0 + h)]
    else:
        lines = [[(c, r) for r in range(r0, r0 + h)] for c in range(c0, c0 + w)]
    raised = {s for lv in snap.levels for s in lv.squares}

    def worse(line: list[Square]) -> tuple[int, int, int]:
        away = sum(
            1
            for b in near
            if _placed(snap, b) and not any(_beside(snap, s, b) for s in line)
        )
        return away, sum(1 for s in line if s in raised), rng.randint(0, 1 << 30)

    return tuple(min(lines, key=worse))


def _pit_shape(width_ft: int, *, indoors: bool) -> list[Square]:
    """The squares, from (0, 0), of a pit *width_ft* across: a square
    indoors, a rough circle outdoors (Owner rule, Nov 24)."""
    n = max(1, width_ft // 5)
    block = [(c, r) for r in range(n) for c in range(n)]
    if indoors or n < 3:
        return block
    mid = (n - 1) / 2
    return [(c, r) for c, r in block if (c - mid) ** 2 + (r - mid) ** 2 <= (n / 2) ** 2]


def _dug_pits(
    snap: Snapshot, area: Area, avoid: set[Square], rng: tcod.random.Random
) -> Snapshot:
    pits = list(snap.pits)
    rows = [list(r) for r in snap.terrain]
    c0, r0, w, h = area.bounds
    # Never dug under committed geography: a ledge, a thing or a creature
    # already on the grid keeps its squares (a pit told of after the room
    # was drawn, issue #211 M4).
    avoid = set(avoid)
    for lv in snap.levels:
        avoid |= set(lv.squares)
    for f in snap.features:
        avoid |= set(f.squares)
    for t in snap.tokens:
        if t.square is not None:
            avoid |= set(token_squares(t))
    for i, pit in enumerate(pits):
        if pit.squares or pit.area_id != area.area_id:
            continue
        shape = _pit_shape(pit.width_ft, indoors=area.indoors)
        span = max(max(c for c, _ in shape), max(r for _, r in shape)) + 1
        # A square's ring of floor around it, so a door or the way across
        # the room is never dug away.
        corners = [
            (c, r)
            for r in range(r0 + 1, r0 + h - span)
            for c in range(c0 + 1, c0 + w - span)
        ]
        order = sorted(corners, key=lambda q: (rng.randint(0, 1 << 30), q))
        for c, r in order:
            squares = [(c + dc, r + dr) for dc, dr in shape]
            if any(sq in avoid or rows[sq[1]][sq[0]] == "#" for sq in squares):
                continue
            pits[i] = pit.model_copy(update={"squares": tuple(squares)})
            avoid |= set(squares)
            for sc, sr in squares:
                rows[sr][sc] = "_"
            break
        else:
            raise RefinementFailed(
                f"{pit.label or pit.pit_id} has no room in {area.label}"
            )
    return snap.model_copy(
        update={"pits": tuple(pits), "terrain": tuple("".join(r) for r in rows)}
    )


def _placed(snap: Snapshot, thing: str) -> bool:
    f = snap.feature(thing)
    if f is not None:
        return bool(f.squares) or f.edge is not None
    lv = next((x for x in snap.levels if x.level_id == thing), None)
    if lv is not None:
        return bool(lv.squares)
    pit = next((p for p in snap.pits if p.pit_id == thing), None)
    if pit is not None:
        return bool(pit.squares)
    t = snap.token(thing)
    return t is not None and t.square is not None


def _strip(area: Area, side: str, depth: int) -> list[Square]:
    c0, r0, w, h = area.bounds
    depth = max(1, min(depth, (h if side in ("north", "south") else w) // 2))
    if side in ("north", "south"):
        inset = 1 if w >= 6 else 0
        rows = (
            range(r0, r0 + depth) if side == "north" else range(r0 + h - depth, r0 + h)
        )
        return [(c, r) for r in rows for c in range(c0 + inset, c0 + w - inset)]
    inset = 1 if h >= 6 else 0
    cols = range(c0, c0 + depth) if side == "west" else range(c0 + w - depth, c0 + w)
    return [(c, r) for r in range(r0 + inset, r0 + h - inset) for c in cols]


def _door_lines(
    snap: Snapshot, area: Area, wall: object, others: set[str], width: int = 1
) -> list[Edge]:
    """The lines a coarse door may take: on *wall*'s side of its area, with
    one of *others* (the areas it joins) on the far side when it names any,
    and never at a corner. For a door *width* squares wide, the first of its
    lines, where all of them fit."""
    from afterworlds.mapper.models import Relation

    candidates = [e for e in _boundary(area)]
    if isinstance(wall, Relation) and wall.side is not None:
        target = snap.area(wall.object)
        if target is not None:
            candidates = [
                e for e in _boundary(target) if _side_of(target, e) == wall.side
            ]
    out = []
    for e in candidates:
        a, b = e.sides()
        if not (snap.on_map(a) and snap.on_map(b)):
            continue
        if not (area.contains(a) or area.contains(b)):
            continue
        far = b if area.contains(a) else a
        if others:
            far_area = snap.area_at(far)
            if far_area is None or far_area.area_id not in others:
                continue
        if snap.door_at(e) is not None:
            continue
        out.append(e)
    # Keep clear of corners where there is room.
    inner = [e for e in out if not _at_corner(area, e)]

    def runs(lines: list[Edge]) -> list[Edge]:
        return [e for e in lines if all(e.along(i) in lines for i in range(width))]

    return runs(inner) or runs(out)


def _at_corner(area: Area, e: Edge) -> bool:
    c0, r0, w, h = area.bounds
    if e.orient == "h":
        return e.col in (c0, c0 + w - 1)
    return e.row in (r0, r0 + h - 1)


def _beside(snap: Snapshot, square: Square, thing: str) -> bool:
    lv = next((x for x in snap.levels if x.level_id == thing), None)
    if lv is not None:
        return any(
            max(abs(square[0] - s[0]), abs(square[1] - s[1])) <= 1 for s in lv.squares
        )
    f = snap.feature(thing)
    if f is not None:
        near = set(f.squares)
        for sides in door_sides(f):
            near |= set(sides)
        return any(max(abs(square[0] - s[0]), abs(square[1] - s[1])) <= 1 for s in near)
    t = snap.token(thing)
    if t is not None and t.square is not None:
        return any(
            max(abs(square[0] - s[0]), abs(square[1] - s[1])) <= 1
            for s in token_squares(t)
        )
    pit = next((p for p in snap.pits if p.pit_id == thing), None)
    if pit is not None:
        # Beside a pit: at its rim (issue #211 M4).
        return any(
            max(abs(square[0] - s[0]), abs(square[1] - s[1])) <= 1 for s in pit.squares
        )
    return False


def _side_of(area: Area, edge: Edge) -> str | None:
    c0, r0, w, h = area.bounds
    if edge.orient == "h" and edge.row == r0:
        return "north"
    if edge.orient == "h" and edge.row == r0 + h:
        return "south"
    if edge.orient == "v" and edge.col == c0:
        return "west"
    if edge.orient == "v" and edge.col == c0 + w:
        return "east"
    return None


def _check_reachable(snap: Snapshot, area: Area) -> None:
    open_squares = [s for s in area.squares() if snap.char(s) not in "# "]
    if not open_squares:
        raise RefinementFailed(f"{area.label} has no floor")
    start = open_squares[0]
    seen = {start}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (cur[0] + dc, cur[1] + dr)
            if nxt in seen or not area.contains(nxt) or snap.char(nxt) in "# ":
                continue
            fact = edge_fact(snap, edge_between(cur, nxt))
            if fact.wall and fact.door is None:
                continue
            seen.add(nxt)
            queue.append(nxt)
    if len(seen) != len(open_squares):
        raise RefinementFailed("the areas are unreachable from each other")


#: Refinement is tried this many times, each with a fresh derived seed,
#: before Sojourn falls back to coarse facts (map generation doc).
REFINE_ATTEMPTS = 2


def refine_with_retry(
    snap: Snapshot, update: RefineArea, *, seed: int
) -> tuple[Snapshot | None, tuple[str, ...]]:
    """*snap* with *update*'s area gridded, trying up to
    :data:`REFINE_ATTEMPTS` derived seeds. ``(None, reasons)`` when every
    attempt was refused; the caller then works from coarse facts only."""
    refined, _, reasons = refine_attempts(snap, update, seed=seed)
    return refined, reasons


def refine_attempts(
    snap: Snapshot, update: RefineArea, *, seed: int
) -> tuple[Snapshot | None, RefineArea | None, tuple[str, ...]]:
    """As :func:`refine_with_retry`, with the update that succeeded (its
    ``attempt`` set, so staging it replays the same squares)."""
    reasons: list[str] = []
    for attempt in range(REFINE_ATTEMPTS):
        tried = update.model_copy(update={"attempt": attempt})
        try:
            return _refine(snap, tried, area_seed(seed, tried.area, attempt)), tried, ()
        except RefinementFailed as exc:
            reasons.append(exc.reason)
    return None, None, tuple(reasons)
