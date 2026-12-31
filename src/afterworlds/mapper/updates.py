"""Apply typed spatial updates with coherence checks (issue #211).

Only Sojourn proposes updates. The mapper checks that each is coherent (the
door exists, the square is on the map, the revision is current) and either
applies it to the Turn's staged snapshot or refuses with a reason Sojourn can
act on. A refusal is not an error.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from afterworlds.mapper import coords, flight, heights
from afterworlds.mapper.geometry import chebyshev, edge_between, edge_fact
from afterworlds.mapper.models import (
    DOOR_KINDS,
    DOOR_STATES,
    FEET_PER_SQUARE,
    SUN_CHARS,
    TERRAIN_CHARS,
    TRAP_STATES,
    AddArea,
    AddFeature,
    AddLevel,
    AddPit,
    Area,
    CoarseLayer,
    CoarsePlacement,
    Edge,
    Feature,
    Level,
    MarkExplored,
    MoveToken,
    Pit,
    PlaceCoarse,
    PlaceToken,
    RebindToken,
    RefineArea,
    Relate,
    RemoveFeature,
    RemoveToken,
    SetCeiling,
    SetElevation,
    SetExtent,
    SetFeatureState,
    SetHidden,
    SetLight,
    SetSun,
    SetTerrain,
    SetWallTop,
    SetZone,
    Snapshot,
    SpatialUpdate,
    Square,
    Token,
    Top,
    WallTop,
    door_lines,
    door_width_squares,
    token_squares,
)


class UpdateRefused(Exception):
    """A typed update the record cannot take, with a player-safe reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


MAP_MOVED_ON = "the map moved on"
#: A move that gives no heights can't bring down a creature in the air.
AIRBORNE = "it is in the air; a move from there gives its heights"


def content_hash(snapshot: Snapshot) -> str:
    encoded = json.dumps(
        snapshot.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def apply_all(
    snapshot: Snapshot,
    updates: Iterable[SpatialUpdate],
    *,
    current_revision: int,
    seed: int,
) -> Snapshot:
    """Every update in order, or :class:`UpdateRefused` for the first that
    fails (nothing is applied then: the caller keeps *snapshot*)."""
    for update in updates:
        snapshot = apply(snapshot, update, current_revision=current_revision, seed=seed)
    return snapshot


def apply(
    snapshot: Snapshot, update: SpatialUpdate, *, current_revision: int, seed: int
) -> Snapshot:
    if update.base_revision != current_revision:
        raise UpdateRefused(MAP_MOVED_ON)
    if isinstance(update, RefineArea):
        from afterworlds.mapper.refine import refine_area

        return refine_area(snapshot, update, seed=seed)
    handler = _HANDLERS[type(update)]
    return handler(snapshot, update)


# -- helpers ---------------------------------------------------------------


def _ids(snap: Snapshot) -> set[str]:
    return (
        {f.feature_id for f in snap.features}
        | {p.pit_id for p in snap.pits}
        | {t.token_id for t in snap.tokens}
        | {z.zone_id for z in snap.coarse.zones}
        | {a.area_id for a in snap.areas}
        | {lv.level_id for lv in snap.levels}
    )


def _require_on_map(snap: Snapshot, squares: Iterable[Square]) -> None:
    for s in squares:
        if not snap.on_map(s):
            raise UpdateRefused(
                f"{coords.label(s) if min(s) >= 0 else s} is off the map"
            )


def footprint_free(
    snap: Snapshot,
    token: Token,
    square: Square,
    *,
    ignore: str | None = None,
    sharing: Iterable[str] = (),
    z_ft: int | None = None,
) -> str | None:
    """``None`` when *token* fits at *square*, else a reason. Tokens in
    *sharing* may share the square (the rules layer judged them no creature
    holding it, as a dead one's body). With *z_ft* its bottom is that high;
    without, it stands where walking from where it is would put it. Another
    creature holds the square only where their heights overlap, so one in the
    air leaves the floor beneath it free."""
    shared = set(sharing)
    probe = token.model_copy(update={"square": square, "z_ft": None})
    reach = token_squares(probe)
    span: tuple[int, int] | None = None
    if all(snap.on_map(s) for s in reach):
        here = heights.z_of(snap, token)
        if z_ft is None and square == token.square:
            z_ft = here
        elif z_ft is None and here is not None:
            body = heights.body_ft(token.footprint)
            z_ft = heights.footing(snap, reach, here, body)
        if z_ft is not None:
            probe = heights.at_height(snap, token, square, z_ft)
        span = heights.span_ft(snap, probe)
    for s in token_squares(probe):
        if not snap.on_map(s):
            who = token.label or token.token_id
            return f"{coords.label(square)} has no room for {who}"
        if snap.char(s) in "# ":
            return f"{coords.label(s)} is solid"
        for other in snap.tokens:
            if other.token_id in (token.token_id, ignore) or other.token_id in shared:
                continue
            theirs = heights.span_ft(snap, other)
            if s in token_squares(other) and (
                span is None or theirs is None or heights.overlaps(span, theirs)
            ):
                return (
                    f"{coords.label(s)} is occupied by {other.label or other.token_id}"
                )
    return None


def _replace_token(snap: Snapshot, token: Token) -> Snapshot:
    return snap.model_copy(
        update={
            "tokens": tuple(
                token if t.token_id == token.token_id else t for t in snap.tokens
            )
        }
    )


# -- handlers --------------------------------------------------------------

#: Squares kept clear north and west of a story's first area, so rooms the
#: story later joins on those sides fit without moving anything committed.
ROOM_MARGIN = 20


def _grow(snap: Snapshot, width: int, height: int) -> Snapshot:
    """*snap* padded east and south to at least *width* by *height*; every
    square keeps its coordinates."""
    w, h = max(snap.width, width), max(snap.height, height)
    if (w, h) == (snap.width, snap.height):
        return snap

    def pad(rows: tuple[str, ...], cols: int, nrows: int, fill: str) -> tuple[str, ...]:
        out = [r.ljust(cols, fill) for r in rows]
        out += [fill * cols for _ in range(nrows - len(out))]
        return tuple(out)

    return snap.model_copy(
        update={
            "width": w,
            "height": h,
            "terrain": pad(snap.terrain, w, h, " "),
            "hwalls": pad(snap.hwalls, w, h + 1, " "),
            "vwalls": pad(snap.vwalls, w + 1, h, " "),
            "explored": pad(snap.explored, w, h, "0"),
            "sun": pad(snap.sun, w, h, " ") if snap.sun else (),
        }
    )


def _allot(snap: Snapshot, u: AddArea) -> tuple[int, int, int, int]:
    if u.beside is None:
        if not snap.areas:
            return (ROOM_MARGIN, ROOM_MARGIN, u.width, u.height)
        # Clear of everything, two squares east of the easternmost area.
        east = max(a.bounds[0] + a.bounds[2] for a in snap.areas)
        return (east + 2, ROOM_MARGIN, u.width, u.height)
    other = snap.area(u.beside)
    if other is None:
        raise UpdateRefused(f"no area {u.beside}")
    c0, r0, w, h = other.bounds
    # Centred on the side they share, so the two overlap along it.
    # Or centred on ``across``, so a door already drawn there opens into it.
    if u.side in ("north", "south"):
        col = c0 + (w - u.width) // 2
        if u.across is not None:
            col = u.across - u.width // 2
        row = r0 - u.height if u.side == "north" else r0 + h
    else:
        row = r0 + (h - u.height) // 2
        if u.across is not None:
            row = u.across - u.height // 2
        col = c0 - u.width if u.side == "west" else c0 + w
    return (col, row, u.width, u.height)


def _overlaps(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return not (
        a[0] + a[2] <= b[0]
        or b[0] + b[2] <= a[0]
        or a[1] + a[3] <= b[1]
        or b[1] + b[3] <= a[1]
    )


def _add_area(snap: Snapshot, u: AddArea) -> Snapshot:
    if u.area_id in _ids(snap):
        raise UpdateRefused(f"{u.area_id} already exists")
    bounds = _allot(snap, u)
    if bounds[0] < 0 or bounds[1] < 0:
        raise UpdateRefused(f"there is no room on the map {u.side} of {u.beside}")
    for other in snap.areas:
        if _overlaps(bounds, other.bounds):
            raise UpdateRefused(f"{u.label} would overlap {other.label}")
    grown = _grow(snap, bounds[0] + bounds[2] + 1, bounds[1] + bounds[3] + 1)
    area = Area(
        area_id=u.area_id,
        label=u.label,
        level="coarse",
        setting=u.setting,
        indoors=u.indoors,
        bounds=bounds,
        description=u.description,
        ceiling_ft=u.ceiling_ft,
        open_above=u.open_above,
    )
    return grown.model_copy(update={"areas": (*grown.areas, area)})


def _add_level(snap: Snapshot, u: AddLevel) -> Snapshot:
    level: Level = u.level
    if level.level_id in _ids(snap):
        raise UpdateRefused(f"{level.level_id} already exists")
    if level.area_id is not None:
        area = snap.area(level.area_id)
        if area is None:
            raise UpdateRefused(f"no area {level.area_id}")
        if level.squares and any(not area.contains(s) for s in level.squares):
            raise UpdateRefused(
                f"{level.label or level.level_id} isn't in {area.label}"
            )
        if not level.squares and area.level != "coarse":
            raise UpdateRefused(f"{area.label} already has squares")
    _require_on_map(snap, level.squares)
    for area in snap.areas:
        if (
            area.ceiling_ft is not None
            and level.height_ft >= area.ceiling_ft
            and (
                level.area_id == area.area_id
                or any(area.contains(s) for s in level.squares)
            )
        ):
            raise UpdateRefused(
                f"{level.label or level.level_id} is higher than the ceiling there"
            )
    after = snap.model_copy(update={"levels": (*snap.levels, level)})
    return _keep_heights(snap, after)


def _add_pit(snap: Snapshot, u: AddPit) -> Snapshot:
    pit: Pit = u.pit
    name = pit.label or pit.pit_id
    if pit.pit_id in _ids(snap):
        raise UpdateRefused(f"{pit.pit_id} already exists")
    if pit.area_id is not None:
        area = snap.area(pit.area_id)
        if area is None:
            raise UpdateRefused(f"no area {pit.area_id}")
        if pit.squares and any(not area.contains(s) for s in pit.squares):
            raise UpdateRefused(f"{name} isn't in {area.label}")
        if not pit.squares and area.level != "coarse":
            raise UpdateRefused(f"{area.label} already has squares")
    _require_on_map(snap, pit.squares)
    rows = [list(r) for r in snap.terrain]
    for sq in pit.squares:
        if snap.char(sq) in "# _" or snap.pit_at(sq) is not None:
            raise UpdateRefused(f"{name} can't open at {coords.label(sq)}")
        if any(
            t.square is not None
            and sq in token_squares(t)
            and not heights.is_aloft(snap, t)
            for t in snap.tokens
        ):
            raise UpdateRefused(f"something stands at {coords.label(sq)}")
        if any(sq in lv.squares for lv in snap.levels) or any(
            sq in f.squares for f in snap.features
        ):
            raise UpdateRefused(f"{name} can't open under {coords.label(sq)}")
        rows[sq[1]][sq[0]] = "_"
    after = snap.model_copy(
        update={
            "pits": (*snap.pits, pit),
            "terrain": tuple("".join(r) for r in rows),
        }
    )
    return _keep_heights(snap, after)


def _set_zone(snap: Snapshot, u: SetZone) -> Snapshot:
    if snap.area(u.zone.area_id) is None:
        raise UpdateRefused(f"no area {u.zone.area_id}")
    zones = tuple(z for z in snap.coarse.zones if z.zone_id != u.zone.zone_id)
    coarse = snap.coarse.model_copy(update={"zones": (*zones, u.zone)})
    return snap.model_copy(update={"coarse": coarse})


def _relate(snap: Snapshot, u: Relate) -> Snapshot:
    rel = u.relation
    known = _ids(snap)
    for thing in (rel.subject, rel.object):
        if thing not in known:
            raise UpdateRefused(f"nothing called {thing}")
    for existing in snap.coarse.relations:
        same_pair = (existing.subject, existing.object, existing.relation) == (
            rel.subject,
            rel.object,
            rel.relation,
        )
        # Two areas may be joined by more than one way (a door, a gap in a
        # wall): each such way is its own fact.
        another_way = (
            rel.relation == "joined_by"
            and existing.via != rel.via
            and _is_way(snap, existing.via)
            and _is_way(snap, rel.via)
        )
        if (
            same_pair
            and not another_way
            and (existing.via, existing.side) != (rel.via, rel.side)
        ):
            raise UpdateRefused(
                f"{rel.subject} is already {existing.relation} {rel.object}"
            )
    coarse = snap.coarse.model_copy(update={"relations": (*snap.coarse.relations, rel)})
    return snap.model_copy(update={"coarse": coarse})


def _is_way(snap: Snapshot, via: str | None) -> bool:
    """A way between two areas: anything in a wall, or a door the story
    named before its wall was drawn (issue #211 M3)."""
    feature = snap.feature(via) if via is not None else None
    return feature is not None and (
        feature.edge is not None or feature.kind in DOOR_KINDS
    )


def _without_thing(coarse: CoarseLayer, thing_id: str) -> CoarseLayer:
    """*coarse* with no fact left that names *thing_id*, which has gone: a
    relation to it can no longer hold, and a placement at it keeps only its
    zone."""
    return coarse.model_copy(
        update={
            "relations": tuple(
                r
                for r in coarse.relations
                if thing_id not in (r.subject, r.object, r.via)
            ),
            "placements": tuple(
                p.model_copy(update={"at": None}) if p.at == thing_id else p
                for p in coarse.placements
                if p.token_id != thing_id
            ),
        }
    )


def _place_coarse(snap: Snapshot, u: PlaceCoarse) -> Snapshot:
    if u.token.token_id in _ids(snap):
        raise UpdateRefused(f"{u.token.token_id} is already on the map")
    if u.placement.zone_id not in {z.zone_id for z in snap.coarse.zones}:
        raise UpdateRefused(f"no zone {u.placement.zone_id}")
    if u.token.square is not None:
        raise UpdateRefused("a coarse placement has no square")
    placement = CoarsePlacement(
        token_id=u.token.token_id,
        zone_id=u.placement.zone_id,
        at=u.placement.at,
        text=u.placement.text,
        height_ft=u.placement.height_ft,
    )
    coarse = snap.coarse.model_copy(
        update={"placements": (*snap.coarse.placements, placement)}
    )
    return snap.model_copy(update={"tokens": (*snap.tokens, u.token), "coarse": coarse})


def _place_token(snap: Snapshot, u: PlaceToken) -> Snapshot:
    if u.token.token_id in _ids(snap):
        raise UpdateRefused(f"{u.token.token_id} is already on the map")
    if u.token.square is None:
        raise UpdateRefused("place_token needs a square")
    reason = footprint_free(snap, u.token, u.token.square)
    if reason is not None:
        raise UpdateRefused(reason)
    held = flight.held_at(snap, u.token)
    if heights.cramped(snap, u.token):
        held = flight.TOO_LOW
    elif held is None and _in_a_beam(snap, u.token):
        held = flight.OBSTACLE
    if held is not None:
        raise UpdateRefused(f"{coords.label(u.token.square)}: {held}")
    return snap.model_copy(update={"tokens": (*snap.tokens, u.token)})


def _in_a_beam(snap: Snapshot, token: Token) -> bool:
    """Whether a thing held up off the floor cuts through *token*'s space."""
    span = heights.span_ft(snap, token)
    return span is not None and any(
        f.bottom_ft is not None
        and f.blocks_step
        and s in f.squares
        and heights.in_the_way(snap, f, s, span)
        for f in snap.features
        for s in token_squares(token)
    )


def _aside(
    snap: Snapshot, token: Token, up_ft: int, *, base_revision: int
) -> MoveToken | None:
    """The move that brings *token* to *up_ft* above the nearest square of the
    room with the space there, when its own hasn't it: across at the height it
    is, then straight up or down. ``None`` where the map has no way."""
    z = heights.z_of(snap, token)
    if token.square is None or z is None:
        return None
    at, told = token.square, heights.as_told(snap)
    near = [
        (at[0] + dc, at[1] + dr)
        for dc in range(-_ASIDE_WITHIN, _ASIDE_WITHIN + 1)
        for dr in range(-_ASIDE_WITHIN, _ASIDE_WITHIN + 1)
        if (dc or dr) and snap.area_at((at[0] + dc, at[1] + dr)) == snap.area_at(at)
    ]
    for square in sorted(near, key=lambda s: (chebyshev(s, at), s)):
        there = token.model_copy(update={"square": square, "z_ft": z})
        if not all(snap.on_map(s) for s in token_squares(there)):
            continue
        floor = heights.surface_under(told, there)
        if floor is None or floor > z:
            continue
        if any(
            told.pit_at(s) and not heights.held_over(told, s, floor)
            for s in token_squares(there)
        ):
            continue
        goal = _told_height(snap, there, floor, up_ft)
        route = list(_straight(at, square))
        way = FEET_PER_SQUARE if goal > z else -FEET_PER_SQUARE
        rest = [*range(z + way, goal, way), *([goal] if goal != z else [])]
        feet = [z] * len(route) + rest
        route += [square] * len(rest)
        path = [flight.Point(s, h) for s, h in zip(route, feet, strict=True)]
        body = heights.body_ft(token.footprint)
        if (
            flight.path_refusal(snap, token, path, judged=True) is None
            and heights.clear_of_levels(snap, token_squares(there), goal, body)
            and footprint_free(snap, token, square, z_ft=goal) is None
        ):
            return MoveToken(
                base_revision=base_revision,
                token_id=token.token_id,
                route=tuple(route),
                z_ft=tuple(feet),
                judged=True,
            )
    return None


def _told_height(snap: Snapshot, token: Token, floor: int, up_ft: int) -> int:
    """*up_ft* above *floor*, or up against a known ceiling lower than that."""
    if not up_ft:
        return floor
    return max(floor, flight.below_ceiling(snap, token, floor + up_ft))


def raised_to(
    snap: Snapshot, token: Token, up_ft: int, *, base_revision: int
) -> SetElevation | MoveToken | None:
    """The update that leaves *token*, on its square, *up_ft* above the surface
    beneath it as the story tells it; ``None`` when it is there. A pit no one
    has found is floor to the story, a known ceiling holds it lower, and where
    someone or something has that space it goes beside them."""
    under = heights.surface_under(heights.as_told(snap), token)
    if under is None:
        return None
    z = _told_height(snap, token, under, up_ft)
    if z == heights.z_of(snap, token):
        return None
    straight = SetElevation(
        base_revision=base_revision, token_id=token.token_id, z_ft=z, judged=True
    )
    try:
        _set_elevation(snap, straight)
    except UpdateRefused:
        return _aside(snap, token, up_ft, base_revision=base_revision) or straight
    return straight


#: How far from its square someone goes for the space to rise or land.
_ASIDE_WITHIN = 2


def _straight(a: Square, b: Square) -> Iterator[Square]:
    c, r = a
    yield a
    while (c, r) != b:
        c += (b[0] > c) - (b[0] < c)
        r += (b[1] > r) - (b[1] < r)
        yield c, r


def _remove_token(snap: Snapshot, u: RemoveToken) -> Snapshot:
    if snap.token(u.token_id) is None:
        raise UpdateRefused(f"no token {u.token_id}")
    return snap.model_copy(
        update={
            "tokens": tuple(t for t in snap.tokens if t.token_id != u.token_id),
            "coarse": _without_thing(snap.coarse, u.token_id),
        }
    )


def _move_token(snap: Snapshot, u: MoveToken) -> Snapshot:
    token = snap.token(u.token_id)
    if token is None:
        raise UpdateRefused(f"no token {u.token_id}")
    if token.square != u.route[0]:
        raise UpdateRefused(f"{token.token_id} is not at {coords.label(u.route[0])}")
    _require_on_map(snap, u.route)
    if u.z_ft is None:
        end = _walked(snap, token, u.route)
    else:
        end = _flown(snap, token, u.route, u.z_ft, u.judged)
    assert end.square is not None  # noqa: S101 — both give it one
    z = heights.z_of(snap, end)
    reason = footprint_free(snap, token, end.square, sharing=u.sharing, z_ft=z)
    if reason is not None:
        raise UpdateRefused(reason)
    coarse = snap.coarse.model_copy(
        update={
            "placements": tuple(
                p for p in snap.coarse.placements if p.token_id != u.token_id
            )
        }
    )
    return _replace_token(snap, end).model_copy(update={"coarse": coarse})


def _walked(snap: Snapshot, token: Token, route: tuple[Square, ...]) -> Token:
    """*token* at the end of a route on foot, its steps checked across only,
    as Sojourn walked them."""
    if heights.is_aloft(snap, token):
        raise UpdateRefused(f"{token.label or token.token_id}: {AIRBORNE}")
    at = heights.crossing_heights(snap, token, route)
    for i, (a, b) in enumerate(zip(route, route[1:], strict=False)):
        if chebyshev(a, b) != 1:
            raise UpdateRefused(f"{coords.label(a)} to {coords.label(b)} is not a step")
        _check_ground(snap, a, b, at[i : i + 2], heights.body_ft(token.footprint))
        if heights.through_level(snap, [a], at[i], [b], at[i + 1]):
            raise UpdateRefused(f"{coords.label(b)}: {flight.THROUGH_FLOOR}")
    return heights.walked_to(snap, token, route)


def _check_ground(
    snap: Snapshot, a: Square, b: Square, z_ft: tuple[int, ...], body: int
) -> None:
    if snap.char(b) in "# ":
        raise UpdateRefused(f"{coords.label(b)} is solid")
    if a[0] != b[0] and a[1] != b[1]:
        return
    edge = edge_between(a, b)
    walled = edge_fact(snap, edge).blocks and not heights.passes_over(snap, edge, *z_ft)
    if walled or heights.above_doorway(snap, edge, body, *z_ft):
        raise UpdateRefused(f"a wall is in the way at {coords.label(b)}")


def _flown(
    snap: Snapshot,
    token: Token,
    route: tuple[Square, ...],
    z_ft: tuple[int, ...],
    judged: bool,
) -> Token:
    """*token* at the end of a route with heights, each step checked against
    what it meets at that height. A height nothing on the map gives refuses,
    since the rules layer asks for it first and the answer is saved; not so
    for a move the story *judged*."""
    name = token.label or token.token_id
    if heights.z_of(snap, token) != z_ft[0]:
        raise UpdateRefused(f"{name} is not {z_ft[0]} ft up")
    path = [flight.Point(s, z) for s, z in zip(route, z_ft, strict=True)]
    stopped = flight.path_refusal(snap, token, path, judged=judged)
    if stopped is not None:
        raise UpdateRefused(f"{coords.label(route[stopped[0]])}: {stopped[1]}")
    return heights.at_height(snap, token, route[-1], z_ft[-1])


def _set_elevation(snap: Snapshot, u: SetElevation) -> Snapshot:
    token = snap.token(u.token_id)
    if token is None:
        raise UpdateRefused(f"no token {u.token_id}")
    if token.square is None:
        raise UpdateRefused(f"{u.token_id} has no square yet")
    here, under = heights.z_of(snap, token), heights.surface_under(snap, token)
    assert here is not None and under is not None  # noqa: S101 — it has a square
    z = under if u.z_ft is None else u.z_ft
    if z < under:
        raise UpdateRefused(f"{coords.label(token.square)}: {flight.BELOW}")
    if z > here:
        # Up: everything between has to be clear.
        way = flight.step(
            snap,
            flight.Point(token.square, here),
            flight.Point(token.square, z),
            token.footprint,
            token.token_id,
        )
        reason = flight.refusal(way, token.footprint, judged=u.judged)
        if reason is not None:
            raise UpdateRefused(f"{coords.label(token.square)}: {reason}")
        rising = (here, z + heights.body_ft(token.footprint))
        for s in token_squares(token):
            if _in_column(snap, s, rising, u.judged) or any(
                low < rising[1] and high > here
                for low, high, _ in heights.slabs(snap, s)
            ):
                raise UpdateRefused(f"{coords.label(s)}: {flight.OBSTACLE}")
    elif z < here:
        # Down: where it ends, and what is between unless the story judged it
        # (it says someone landed; they came down round the beam).
        body = heights.body_ft(token.footprint)
        falling = (z, z + body if u.judged else here + body)
        for s in token_squares(token):
            if _in_column(snap, s, falling, u.judged):
                raise UpdateRefused(f"{coords.label(s)}: {flight.OBSTACLE}")
    reason = footprint_free(snap, token, token.square, sharing=u.sharing, z_ft=z)
    if reason is not None:
        raise UpdateRefused(reason)
    return _replace_token(snap, heights.at_height(snap, token, token.square, z))


def _in_column(
    snap: Snapshot, square: Square, rising: tuple[int, int], judged: bool
) -> bool:
    """Whether a thing at *square* stops a creature going through *rising*;
    one of unknown height does, unless the story *judged* the move."""
    met = [
        heights.in_the_way(snap, f, square, rising)
        for f in snap.features
        if f.blocks_step and square in f.squares
    ]
    return True in met or (None in met and not judged)


def _keep_heights(before: Snapshot, after: Snapshot) -> Snapshot:
    """*after*, whose levels, pits or things changed from *before*, with every
    creature as high as it was where there is still space there: one on the
    floor stays on it when a balcony is raised overhead. One the change would
    leave inside something goes to the nearest height that is clear; where
    there is none the change is refused, since the story put them there."""
    for t in after.tokens:
        z = heights.z_of(before, t)
        if t.square is None or z is None:
            continue
        stood = not heights.is_aloft(before, t)
        clear = _clear_height(after, t, z, stood)
        if clear is None:
            if _fits(before, t, z, z, stood):
                name = t.label or t.token_id
                raise UpdateRefused(f"that leaves {name} no height to stand")
            # It was no better before: it stays, on top of what is solid now.
            clear = max(z, *(heights.floor_ft(after, s) for s in token_squares(t)))
        after = _replace_token(after, heights.at_height(after, t, t.square, clear))
    return after


def _fits(snap: Snapshot, token: Token, z_ft: int, was_ft: int, stood: bool) -> bool:
    """Whether *token*, *was_ft* up before, has the space at *z_ft*: in the
    air only if it was there already."""
    assert token.square is not None  # noqa: S101 — the caller checked
    squares = token_squares(token)
    body = heights.body_ft(token.footprint)
    placed = heights.at_height(snap, token, token.square, z_ft)
    if z_ft != was_ft and heights.sharing_space(snap, placed):
        return False
    if heights.is_aloft(snap, placed):
        return not stood and flight.held_at(snap, placed) is None
    if any(heights.thing_blocking(snap, s, (z_ft, z_ft + body)) for s in squares):
        return False
    return z_ft in heights.footholds(snap, squares) and heights.room_to_stand(
        snap, squares, z_ft, body
    )


def _clear_height(snap: Snapshot, token: Token, z_ft: int, stood: bool) -> int | None:
    """The nearest height to *z_ft* with the space for *token*: on a surface,
    or in the air above or beneath what is in the way."""
    squares = token_squares(token)
    body = heights.body_ft(token.footprint)
    options = {z_ft, *heights.footholds(snap, squares)}
    for s in squares:
        for f in snap.features:
            if f.blocks_step and s in f.squares:
                if isinstance(f.top_ft, int):
                    options.add(f.top_ft)
                if f.bottom_ft is not None:
                    options.add(f.bottom_ft - body)
        for low, high, _ in heights.slabs(snap, s):
            options.update((high, low - body))
    return min(
        (z for z in options if _fits(snap, token, z, z_ft, stood)),
        key=lambda z: (abs(z - z_ft), z),
        default=None,
    )


def _set_ceiling(snap: Snapshot, u: SetCeiling) -> Snapshot:
    area = snap.area(u.area_id)
    if area is None:
        raise UpdateRefused(f"no area {u.area_id}")
    if u.ceiling_ft is not None:
        for lv in snap.levels:
            if lv.height_ft >= u.ceiling_ft and (
                lv.area_id == area.area_id or any(area.contains(s) for s in lv.squares)
            ):
                raise UpdateRefused(
                    f"{lv.label or lv.level_id} is higher than that ceiling"
                )
        for t in snap.tokens:
            span = heights.span_ft(snap, t)
            if (
                span is not None
                and heights.is_aloft(snap, t)
                and span[1] > u.ceiling_ft
                and any(area.contains(s) for s in token_squares(t))
            ):
                raise UpdateRefused(
                    f"{t.label or t.token_id} is higher than that ceiling"
                )
    changed = area.model_copy(
        update={"ceiling_ft": u.ceiling_ft, "open_above": u.open_above}
    )
    after = snap.model_copy(
        update={
            "areas": tuple(
                changed if a.area_id == area.area_id else a for a in snap.areas
            )
        }
    )
    return _keep_heights(snap, after)


def _set_extent(snap: Snapshot, u: SetExtent) -> Snapshot:
    feature = snap.feature(u.thing_id)
    if feature is not None:
        return _size_feature(snap, feature, u)
    level = snap.level(u.thing_id)
    if level is None:
        raise UpdateRefused(f"nothing called {u.thing_id}")
    name = level.label or level.level_id
    if u.bottom_ft is None or any(
        v is not None for v in (u.width_ft, u.height_ft, u.top_ft)
    ):
        raise UpdateRefused(f"{name} takes only its underside")
    if not 1 <= u.bottom_ft < level.height_ft:
        raise UpdateRefused(f"{name}'s underside is below its top and off the floor")
    after = snap.model_copy(
        update={
            "levels": tuple(
                (
                    lv.model_copy(update={"underside_ft": u.bottom_ft})
                    if lv.level_id == level.level_id
                    else lv
                )
                for lv in snap.levels
            )
        }
    )
    return _keep_heights(snap, after)


def _size_feature(snap: Snapshot, feature: Feature, u: SetExtent) -> Snapshot:
    name = feature.label or feature.feature_id
    door = feature.kind in DOOR_KINDS
    if door and u.top_ft is not None:
        raise UpdateRefused(f"{name} takes its opening's height, not a top")
    if not door and (u.width_ft is not None or u.height_ft is not None):
        raise UpdateRefused(f"{name} has no opening to size")
    bottom = u.bottom_ft if u.bottom_ft is not None else feature.bottom_ft
    top: Top | None = u.top_ft if u.top_ft is not None else feature.top_ft
    if bottom is not None and isinstance(top, int) and top <= bottom:
        # Told of one end alone, past the only one the map has: that one is
        # out of date.
        if u.top_ft is None and feature.bottom_ft is None:
            top = None
        elif u.bottom_ft is None and feature.top_ft is None:
            bottom = None
    if bottom is not None and isinstance(top, int) and top <= bottom:
        raise UpdateRefused(f"{name}'s top is above its underside")
    sized = feature.model_copy(
        update={
            "bottom_ft": bottom,
            "top_ft": top,
            # Held up off the floor, it is in a flier's way.
            "blocks_step": feature.blocks_step or (not door and bottom is not None),
            "height_ft": u.height_ft if u.height_ft is not None else feature.height_ft,
        }
    )
    if u.width_ft is not None:
        sized = fit_door(snap, sized, u.width_ft)
    after = snap.model_copy(
        update={
            "features": tuple(
                sized if f.feature_id == feature.feature_id else f
                for f in snap.features
            )
        }
    )
    return _keep_heights(snap, after)


def fit_door(snap: Snapshot, door: Feature, width_ft: int) -> Feature:
    """*door* made *width_ft* wide in the wall it stands in: it keeps its own
    line and takes the wall lines beside it, on whichever side they run on.
    Refused where the wall is too short, or another door stands there."""
    want = door_width_squares(width_ft)
    if door.edge is None:
        return door.model_copy(update={"width_ft": width_ft})
    areas = _areas_beside(snap, door.edge)
    for back in range(want):
        try:
            first = door.edge.along(-back)
        except ValueError:
            break  # off the map's west or north edge
        fitted = door.model_copy(update={"edge": first, "width_ft": width_ft})
        if all(
            _wall_line(snap, e)
            and _areas_beside(snap, e) == areas
            and snap.door_at(e) in (None, snap.feature(door.feature_id))
            for e in door_lines(fitted)
            if e != door.edge
        ):
            return fitted
    raise UpdateRefused(
        f"the wall has no room for {door.label or door.feature_id} {width_ft} ft wide"
    )


def _wall_line(snap: Snapshot, e: Edge) -> bool:
    if e.orient == "h":
        return e.row <= snap.height and e.col < snap.width and snap.wall(e)
    return e.row < snap.height and e.col <= snap.width and snap.wall(e)


def _areas_beside(snap: Snapshot, e: Edge) -> tuple[str | None, ...]:
    return tuple(
        area.area_id if (area := snap.area_at(s)) is not None else None
        for s in e.sides()
    )


def _set_wall_top(snap: Snapshot, u: SetWallTop) -> Snapshot:
    for e in u.edges:
        if not _wall_line(snap, e) and snap.door_at(e) is None:
            raise UpdateRefused("there is no wall on that line")
    kept = tuple(w for w in snap.wall_tops if w.edge not in u.edges)
    added = tuple(WallTop(edge=e, top_ft=u.top_ft) for e in dict.fromkeys(u.edges))
    order = sorted(
        (*kept, *added), key=lambda w: (w.edge.orient, w.edge.row, w.edge.col)
    )
    return snap.model_copy(update={"wall_tops": tuple(order)})


def _set_feature_state(snap: Snapshot, u: SetFeatureState) -> Snapshot:
    feature = snap.feature(u.feature_id)
    if feature is None:
        raise UpdateRefused(f"no feature {u.feature_id}")
    valid = (
        DOOR_STATES
        if feature.kind in DOOR_KINDS
        else TRAP_STATES if feature.kind == "trap" else None
    )
    if valid is not None and u.state not in valid:
        raise UpdateRefused(f"{feature.kind} can't be {u.state}")
    changed = feature.model_copy(update={"state": u.state})
    return snap.model_copy(
        update={
            "features": tuple(
                changed if f.feature_id == u.feature_id else f for f in snap.features
            )
        }
    )


def _add_feature(snap: Snapshot, u: AddFeature) -> Snapshot:
    if u.feature.feature_id in _ids(snap):
        raise UpdateRefused(f"{u.feature.feature_id} already exists")
    _require_on_map(snap, u.feature.squares)
    if u.feature.edge is not None:
        a, b = u.feature.edge.sides()
        if not (snap.on_map(a) or snap.on_map(b)):
            raise UpdateRefused("that line is off the map")
    after = snap.model_copy(update={"features": (*snap.features, u.feature)})
    return _keep_heights(snap, after)


def _remove_feature(snap: Snapshot, u: RemoveFeature) -> Snapshot:
    if snap.feature(u.feature_id) is None:
        raise UpdateRefused(f"no feature {u.feature_id}")
    return snap.model_copy(
        update={
            "features": tuple(f for f in snap.features if f.feature_id != u.feature_id),
            "coarse": _without_thing(snap.coarse, u.feature_id),
        }
    )


def _set_terrain(snap: Snapshot, u: SetTerrain) -> Snapshot:
    if u.char not in TERRAIN_CHARS or u.char == " ":
        raise UpdateRefused(f"{u.char!r} is not terrain")
    _require_on_map(snap, u.squares)
    rows = [list(r) for r in snap.terrain]
    for c, r in u.squares:
        area = snap.area_at((c, r))
        if area is not None and area.level == "coarse":
            raise UpdateRefused(f"{coords.label((c, r))} is in a coarse area")
        rows[r][c] = u.char
    return snap.model_copy(update={"terrain": tuple("".join(r) for r in rows)})


def _set_hidden(snap: Snapshot, u: SetHidden) -> Snapshot:
    if snap.feature(u.thing_id) is not None:
        return snap.model_copy(
            update={
                "features": tuple(
                    (
                        f.model_copy(update={"hidden": u.hidden})
                        if f.feature_id == u.thing_id
                        else f
                    )
                    for f in snap.features
                )
            }
        )
    if any(p.pit_id == u.thing_id for p in snap.pits):
        return snap.model_copy(
            update={
                "pits": tuple(
                    (
                        p.model_copy(update={"hidden": u.hidden})
                        if p.pit_id == u.thing_id
                        else p
                    )
                    for p in snap.pits
                )
            }
        )
    token = snap.token(u.thing_id)
    if token is not None:
        return _replace_token(snap, token.model_copy(update={"hidden": u.hidden}))
    raise UpdateRefused(f"nothing called {u.thing_id}")


def _set_light(snap: Snapshot, u: SetLight) -> Snapshot:
    token = snap.token(u.thing_id)
    if token is not None:
        return _replace_token(snap, token.model_copy(update={"carries_light": u.lit}))
    if snap.feature(u.thing_id) is not None:
        return snap.model_copy(
            update={
                "features": tuple(
                    (
                        f.model_copy(update={"emits_light": u.lit})
                        if f.feature_id == u.thing_id
                        else f
                    )
                    for f in snap.features
                )
            }
        )
    raise UpdateRefused(f"nothing called {u.thing_id}")


def _mark_explored(snap: Snapshot, u: MarkExplored) -> Snapshot:
    _require_on_map(snap, u.squares)
    rows = [list(r) for r in snap.explored]
    for c, r in u.squares:
        rows[r][c] = "1"
    return snap.model_copy(update={"explored": tuple("".join(r) for r in rows)})


def _set_sun(snap: Snapshot, u: SetSun) -> Snapshot:
    """Sun or shade on *u.squares*, replacing what was there; ``"none"``
    clears it. A map left with no mark at all goes back to having no sun
    rows, so it records exactly what a map that never had any does."""
    _require_on_map(snap, u.squares)
    rows = [list(r) for r in snap.sun] or [
        [" "] * snap.width for _ in range(snap.height)
    ]
    mark = SUN_CHARS.get(u.exposure, " ")
    for c, r in u.squares:
        rows[r][c] = mark
    sun = tuple("".join(r) for r in rows)
    return snap.model_copy(
        update={"sun": sun if any(row.strip() for row in sun) else ()}
    )


def _rebind_token(snap: Snapshot, u: RebindToken) -> Snapshot:
    token = snap.token(u.token_id)
    if token is None:
        raise UpdateRefused(f"no token {u.token_id}")
    if token.ref != u.was:
        raise UpdateRefused(f"{u.token_id} no longer stands for {u.was}")
    if snap.token_by_ref(u.ref) is not None:
        raise UpdateRefused(f"{u.ref} already has a token")
    return _replace_token(snap, token.model_copy(update={"ref": u.ref}))


_HANDLERS: dict[type, Callable[[Snapshot, Any], Snapshot]] = {
    AddArea: _add_area,
    AddLevel: _add_level,
    AddPit: _add_pit,
    SetZone: _set_zone,
    Relate: _relate,
    PlaceCoarse: _place_coarse,
    PlaceToken: _place_token,
    RemoveToken: _remove_token,
    MoveToken: _move_token,
    SetElevation: _set_elevation,
    SetCeiling: _set_ceiling,
    SetExtent: _set_extent,
    SetWallTop: _set_wall_top,
    SetFeatureState: _set_feature_state,
    AddFeature: _add_feature,
    RemoveFeature: _remove_feature,
    SetTerrain: _set_terrain,
    SetHidden: _set_hidden,
    SetLight: _set_light,
    SetSun: _set_sun,
    MarkExplored: _mark_explored,
    RebindToken: _rebind_token,
}
