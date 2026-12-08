"""Apply typed spatial updates with coherence checks (issue #211).

Only Sojourn proposes updates. The mapper checks that each is coherent (the
door exists, the square is on the map, the revision is current) and either
applies it to the Turn's staged snapshot or refuses with a reason Sojourn can
act on. A refusal is not an error.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from typing import Any

from afterworlds.mapper import coords
from afterworlds.mapper.geometry import chebyshev, edge_between, edge_fact
from afterworlds.mapper.models import (
    DOOR_KINDS,
    DOOR_STATES,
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
    SetFeatureState,
    SetHidden,
    SetLight,
    SetSun,
    SetTerrain,
    SetZone,
    Snapshot,
    SpatialUpdate,
    Square,
    Token,
    token_squares,
)


class UpdateRefused(Exception):
    """A typed update the record cannot take, with a player-safe reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


MAP_MOVED_ON = "the map moved on"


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
) -> str | None:
    """``None`` when *token* fits at *square*, else a reason. Tokens in
    *sharing* may share the square (the rules layer judged them no creature
    holding it, as a dead one's body)."""
    shared = set(sharing)
    probe = token.model_copy(update={"square": square})
    for s in token_squares(probe):
        if not snap.on_map(s):
            who = token.label or token.token_id
            return f"{coords.label(square)} has no room for {who}"
        if snap.char(s) in "# ":
            return f"{coords.label(s)} is solid"
        for other in snap.tokens:
            if other.token_id in (token.token_id, ignore) or other.token_id in shared:
                continue
            if s in token_squares(other):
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
    return snap.model_copy(update={"levels": (*snap.levels, level)})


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
        if any(t.square is not None and sq in token_squares(t) for t in snap.tokens):
            raise UpdateRefused(f"something stands at {coords.label(sq)}")
        if any(sq in lv.squares for lv in snap.levels) or any(
            sq in f.squares for f in snap.features
        ):
            raise UpdateRefused(f"{name} can't open under {coords.label(sq)}")
        rows[sq[1]][sq[0]] = "_"
    return snap.model_copy(
        update={
            "pits": (*snap.pits, pit),
            "terrain": tuple("".join(r) for r in rows),
        }
    )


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
    return snap.model_copy(update={"tokens": (*snap.tokens, u.token)})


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
    for a, b in zip(u.route, u.route[1:], strict=False):
        if chebyshev(a, b) != 1:
            raise UpdateRefused(f"{coords.label(a)} to {coords.label(b)} is not a step")
        if snap.char(b) in "# ":
            raise UpdateRefused(f"{coords.label(b)} is solid")
        if a[0] != b[0] and a[1] != b[1]:
            continue
        if edge_fact(snap, edge_between(a, b)).blocks:
            raise UpdateRefused(f"a wall is in the way at {coords.label(b)}")
    reason = footprint_free(snap, token, u.route[-1], sharing=u.sharing)
    if reason is not None:
        raise UpdateRefused(reason)
    coarse = snap.coarse.model_copy(
        update={
            "placements": tuple(
                p for p in snap.coarse.placements if p.token_id != u.token_id
            )
        }
    )
    moved = _replace_token(snap, token.model_copy(update={"square": u.route[-1]}))
    return moved.model_copy(update={"coarse": coarse})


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
    return snap.model_copy(update={"features": (*snap.features, u.feature)})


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
