"""What the Sojourner may see (data model, The player view; issue #211).

The server builds the player view from the committed revision. The browser
is never sent the truth to hide: hidden features, pits and creatures are
taken out here, unexplored squares are blank, and other creatures appear only
while the party sees them. A secret door's line is already a wall in the wall
layer, so hiding the door leaves a plain wall; a hidden pit's squares show
its ``disguise``.

Previews, warnings, refusal reasons and the staleness hash are all computed
from :func:`player_snapshot`, so a map with hidden things gives the same bytes
as the same map without them (acceptance 4).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field

from afterworlds.mapper import coords, heights
from afterworlds.mapper.geometry import (
    is_door,
    lit_areas,
    seen_squares,
    sight_between,
    visible_squares,
)
from afterworlds.mapper.models import (
    SUN_CHARS,
    Area,
    Feature,
    Level,
    Snapshot,
    Square,
    Token,
    door_sides,
    token_squares,
)

PARTY = "party"


def party_sight(
    truth: Snapshot, *, among: Collection[Square] | None = None
) -> frozenset[Square]:
    """Squares the party sees now, or those of *among* it does: geometric
    sight from each party token, limited to lit areas and the squares beside
    the viewer (v1 light is all or nothing per room; senses beyond that are
    Sojourn's)."""
    lit = lit_areas(truth)
    seen: set[Square] = set()
    for t in truth.tokens:
        if t.side != PARTY or t.square is None or t.hidden:
            continue
        span = heights.span_ft(truth, t)
        for s in visible_squares(truth, t.square, viewer_ft=span, among=among):
            area = truth.area_at(s)
            near = max(abs(s[0] - t.square[0]), abs(s[1] - t.square[1])) <= 1
            if near or (area is not None and area.area_id in lit):
                seen.add(s)
    return frozenset(seen)


def party_sees(truth: Snapshot, target: Token) -> bool:
    """Whether the party sees *target* now, where it is, up and down
    included: someone in it has a clear line to some of the creature, on a
    lit square or beside them. A creature down in a hidden pit is under what
    hides the pit."""
    if any(
        p.hidden and set(token_squares(target)) & set(p.squares) for p in truth.pits
    ):
        z = heights.z_of(truth, target)
        if z is not None and z < 0:
            return False
    lit = lit_areas(truth)
    for t in truth.tokens:
        if t.side != PARTY or t.square is None or t.hidden:
            continue
        seen = seen_squares(truth, t, target)
        if not seen:
            continue
        near = heights.distance_between_ft(truth, t, target)
        if near is not None and near <= BESIDE_FT:
            return True
        for s in seen:
            area = truth.area_at(s)
            if area is not None and area.area_id in lit:
                return True
    return False


#: Beside someone: the next square, or just above or below.
BESIDE_FT = 5

#: The ref of a token the narration put on the map (issue #211 M3); its game
#: creature, if any, is made elsewhere.
STORY_REF = "story:"


def player_snapshot(
    truth: Snapshot, *, sees: Iterable[Square] | None = None
) -> Snapshot:
    """The truth with everything the party doesn't know taken out.

    *sees* is the set of squares the party sees now (default
    :func:`party_sight`); party tokens are always shown, other creatures only
    when they are seen where they are (:func:`party_sees`; with *sees* given,
    when one of their squares is in it)."""
    seen = frozenset(party_sight(truth) if sees is None else sees)
    known = {
        (c, r)
        for r in range(truth.height)
        for c in range(truth.width)
        if truth.is_explored((c, r)) or (c, r) in seen
    }

    terrain = [list(" " * truth.width) for _ in range(truth.height)]
    for c, r in known:
        terrain[r][c] = truth.terrain[r][c]
    pits = []
    for p in truth.pits:
        if p.hidden:
            for c, r in p.squares:
                if (c, r) in known:
                    terrain[r][c] = p.disguise
        elif any(s in known for s in p.squares) or not p.squares:
            # A pit with no squares yet is one the story told of (issue
            # #211 M4): known at the story's precision.
            pits.append(p)

    def touches_known(a: Square, b: Square) -> bool:
        return a in known or b in known

    hwalls = [list(" " * truth.width) for _ in range(truth.height + 1)]
    for r in range(truth.height + 1):
        for c in range(truth.width):
            if truth.hwalls[r][c] == "-" and touches_known((c, r - 1), (c, r)):
                hwalls[r][c] = "-"
    vwalls = [list(" " * (truth.width + 1)) for _ in range(truth.height)]
    for r in range(truth.height):
        for c in range(truth.width + 1):
            if truth.vwalls[r][c] == "|" and touches_known((c - 1, r), (c, r)):
                vwalls[r][c] = "|"

    features = []
    for f in truth.features:
        if f.hidden:
            continue
        if f.edge is not None:
            if any(touches_known(*sides) for sides in door_sides(f)):
                features.append(f)
        elif any(s in known for s in f.squares):
            features.append(f)
        elif not f.squares:
            # Named by the story and not yet drawn (issue #211 M3): the party
            # heard of it, so it is known at the story's precision.
            features.append(f)

    def shown(t: Token) -> bool:
        if t.hidden:
            return False
        if t.side == PARTY:
            return True
        if t.square is None and t.ref.startswith(STORY_REF):
            # A creature the narration placed, at the narration's precision.
            return True
        if sees is None:
            return party_sees(truth, t)
        return any(s in seen for s in token_squares(t))

    def ceiling_known(area: Area) -> bool:
        """A ceiling is seen by whoever has seen into the space, or is in it."""
        if any(s in known for s in area.squares()):
            return True
        zones = {z.zone_id for z in truth.coarse.zones if z.area_id == area.area_id}
        party = {t.token_id for t in truth.tokens if t.side == PARTY}
        return any(
            p.zone_id in zones and p.token_id in party for p in truth.coarse.placements
        )

    areas = tuple(
        (
            a
            if (a.ceiling_ft is None and not a.open_above) or ceiling_known(a)
            else a.model_copy(update={"ceiling_ft": None, "open_above": False})
        )
        for a in truth.areas
    )
    wall_tops = tuple(w for w in truth.wall_tops if touches_known(*w.edge.sides()))
    tokens = tuple(t for t in truth.tokens if shown(t))
    token_ids = {t.token_id for t in tokens}
    levels = tuple(
        lv
        for lv in truth.levels
        # A coarse level is the story's own description (issue #211 M3).
        if not lv.squares or any(s in known for s in lv.squares)
    )
    visible_ids = (
        {f.feature_id for f in features}
        | {p.pit_id for p in pits}
        | {lv.level_id for lv in levels}
        | token_ids
        | {a.area_id for a in truth.areas}
        | {z.zone_id for z in truth.coarse.zones}
    )
    coarse = truth.coarse.model_copy(
        update={
            "relations": tuple(
                rel
                for rel in truth.coarse.relations
                if rel.subject in visible_ids
                and rel.object in visible_ids
                and (rel.via is None or rel.via in visible_ids)
            ),
            "placements": tuple(
                p for p in truth.coarse.placements if p.token_id in token_ids
            ),
        }
    )
    sun: tuple[str, ...] = ()
    if truth.sun:
        sun_rows = [list(" " * truth.width) for _ in range(truth.height)]
        for c, r in known:
            sun_rows[r][c] = truth.sun[r][c]
        joined = tuple("".join(r) for r in sun_rows)
        sun = joined if any(row.strip() for row in joined) else ()
    player = truth.model_copy(
        update={
            "areas": areas,
            "wall_tops": wall_tops,
            "terrain": tuple("".join(r) for r in terrain),
            "sun": sun,
            "hwalls": tuple("".join(r) for r in hwalls),
            "vwalls": tuple("".join(r) for r in vwalls),
            "features": tuple(features),
            "pits": tuple(pits),
            "levels": levels,
            "tokens": tokens,
            "coarse": coarse,
        }
    )

    def as_seen(t: Token) -> Token:
        """A creature standing on what the party takes for the floor (over a
        hidden pit, say) is shown standing, so its height gives nothing away;
        one seen up on what they haven't seen is shown as high as it is."""
        z = heights.z_of(truth, t)
        if t.square is None or z is None:
            return t
        if t.z_ft is None and z <= (heights.z_of(player, t) or 0):
            return t
        return heights.at_height(player, t, t.square, z)

    return player.model_copy(update={"tokens": tuple(map(as_seen, player.tokens))})


#: The most squares a drawn route may hold, its start included: what the
#: scene API accepts, so no view offers a route the Turn would refuse.
MAX_ROUTE_SQUARES = 64


@dataclass(frozen=True)
class Allowance:
    """The movement allowance Sojourn puts in the view for the Sojourner's own
    token (path drawing doc): reachable squares with their cost in feet, the
    route each cost was priced on, and warnings keyed by square label.
    Computed from player-visible facts."""

    token_id: str
    speed_ft: int
    dash_ft: int
    costs: dict[str, int] = field(default_factory=dict)
    warnings: dict[str, str] = field(default_factory=dict)
    #: The route, start square first, that each square's cost was priced on.
    #: Cost and Dash depend on the way taken, so the browser fills a far tap
    #: from this and never rebuilds a route from costs.
    routes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: A Branching story's allowance (issue #211, ADR-015 Decision 14): no
    #: movement is priced or spent, the story judges how far a move gets,
    #: and ``costs`` are drawn distances only.
    judged: bool = False
    #: Whether a route may be drawn through the air, with heights. Never in
    #: RPG Mode while no flight rule is played there.
    flying: bool = False

    def as_json(self) -> dict[str, object]:
        body: dict[str, object] = {
            "token_id": self.token_id,
            "speed_ft": self.speed_ft,
            "dash_ft": self.dash_ft,
            "costs": dict(sorted(self.costs.items())),
            "warnings": dict(sorted(self.warnings.items())),
            "routes": {k: list(v) for k, v in sorted(self.routes.items())},
        }
        if self.judged:
            # Only when set, so every RPG view (and its hash) is unchanged.
            body["judged"] = True
        if self.flying:
            body["flying"] = True
        return body


def player_view(
    player: Snapshot,
    *,
    viewer: str,
    map_id: str,
    revision: int,
    label: str,
    allowance: Allowance | None = None,
) -> dict[str, object]:
    """The JSON the browser gets, with its staleness hash. *player* must
    already be a :func:`player_snapshot`."""
    body: dict[str, object] = {
        "map_id": map_id,
        "label": label,
        "revision": revision,
        "viewer": viewer,
        "snapshot": player.model_dump(mode="json"),
        "allowance": allowance.as_json() if allowance is not None else None,
    }
    body["view_hash"] = view_hash(body)
    return body


def view_hash(body: dict[str, object]) -> str:
    """sha256 over the canonical view, without its own hash. Keyed by viewer,
    so per-player fog can follow."""
    stripped = {k: v for k, v in body.items() if k != "view_hash"}
    encoded = json.dumps(stripped, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def text_view(player: Snapshot, *, label: str) -> str:
    """The scene as words for Turn preparation (the volatile suffix, which the
    Planner and the Writer share): the party-visible projection only."""
    lines = [f"[Scene map: {label}]"]
    for area in player.areas:
        detail = "squares" if area.level == "gridded" else "sketch"
        lines.append(f"Area {area.area_id}: {area.label} ({detail}{_above(area)})")
    for t in player.tokens:
        where = (
            coords.label(t.square) if t.square is not None else _coarse_at(player, t)
        )
        lines.append(
            f"{t.side} {t.token_id} ({t.label or t.ref}) at {where}{_up(player, t)}"
        )
    for f in player.features:
        if is_door(f) and f.edge is not None:
            a, b = f.edge.sides()
            near = a if player.char(a) not in " " else b
            name, state = f.label or f.feature_id, f.state or "closed"
            lines.append(f"{name}: {state}, by {coords.label(near)}{_opening(f)}")
        elif f.squares:
            at = ", ".join(coords.label(s) for s in f.squares)
            lines.append(f"{f.label or f.feature_id} at {at}{_extent(f)}")
        elif is_door(f):
            # Named by the story, not yet drawn (issue #211 M3).
            lines.append(
                f"{f.label or f.feature_id}: {f.state or 'closed'}{_opening(f)}"
            )
    for lv in player.levels:
        name = lv.label or lv.level_id
        if lv.squares:
            at = ", ".join(coords.label(s) for s in lv.squares)
            lines.append(
                f"{name}: {lv.kind} {lv.height_ft} ft up{_beneath(lv)}, at {at}"
            )
        else:
            wall = f" along the {lv.along} wall" if lv.along else ""
            lines.append(
                f"{name}: {lv.kind} {lv.height_ft} ft up{_beneath(lv)},"
                f" in {lv.area_id}{wall}"
            )
    for p in player.pits:
        if p.squares:
            at = ", ".join(coords.label(s) for s in p.squares)
            lines.append(f"pit {p.pit_id} at {at}, {p.depth_ft} ft deep")
        else:
            # Named by the story, not yet dug (issue #211 M4).
            lines.append(
                f"pit {p.pit_id} ({p.label or p.pit_id}) in {p.area_id},"
                f" {p.width_ft} ft across, {p.depth_ft} ft deep"
            )
    party = [t for t in player.tokens if t.side == PARTY and t.square is not None]
    for viewer in party:
        assert viewer.square is not None
        for other in player.tokens:
            if other.side == PARTY or other.square is None:
                continue
            line = sight_between(player, viewer, other, ignore=(viewer.token_id,))
            assert line is not None  # noqa: S101 — both have squares
            dist = heights.distance_between_ft(player, viewer, other)
            unset = ", ".join(_named(player, line.unknown))
            unknown = f", not settled: the height of {unset}" if unset else ""
            lines.append(
                f"{viewer.token_id} to {other.token_id}: {dist} ft,"
                f" line {'clear' if line.clear else 'blocked'},"
                f" obstruction {line.obstruction}{unknown}"
            )
    for rel in player.coarse.relations:
        via = f" via {rel.via}" if rel.via else ""
        side = f" ({rel.side})" if rel.side else ""
        lines.append(f"{rel.subject} {rel.relation} {rel.object}{via}{side}")
    sun = sun_text(player)
    if sun:
        lines.append(f"Sun: {sun}")
    return "\n".join(lines)


def _above(area: Area) -> str:
    """The ceiling the story settled; nothing while it is unknown."""
    if area.ceiling_ft is not None:
        return f", ceiling {area.ceiling_ft} ft"
    return ", open above" if area.open_above else ""


def _up(player: Snapshot, token: Token) -> str:
    """How high a creature is, when it isn't standing on its square's top."""
    if token.z_ft is None or token.square is None:
        return ""
    under = heights.surface_under(player, token)
    if token.z_ft != under:
        return f", in the air, {token.z_ft - (under or 0)} ft up"
    over = [
        lv.label or lv.level_id
        for s in token_squares(token)
        for low, _, lv in heights.slabs(player, s)
        if low >= token.z_ft
    ]
    return f", beneath {over[0]}" if over else ""


def _opening(door: Feature) -> str:
    """The size the story gave a door, where it gave one."""
    parts = []
    if door.width_ft is not None:
        parts.append(f"{door.width_ft} ft wide")
    if door.height_ft is not None:
        parts.append(f"{door.height_ft} ft high")
    return f", {' and '.join(parts)}" if parts else ""


def _extent(thing: Feature) -> str:
    if thing.bottom_ft is not None:
        return f", {thing.bottom_ft} ft up"
    if isinstance(thing.top_ft, int):
        return f", {thing.top_ft} ft high"
    return ", up to the ceiling" if thing.top_ft == "full" else ""


def _beneath(level: Level) -> str:
    if level.underside_ft is None:
        return ""
    return f" with {level.underside_ft} ft of space beneath"


def _named(player: Snapshot, unknown: tuple[str, ...]) -> list[str]:
    """Sight's unknown heights by the names the story uses."""
    out = []
    for item in unknown:
        kind, _, thing = item.partition(":")
        feature = player.feature(thing)
        if kind == "wall_top":
            out.append("a wall")
        elif feature is not None:
            out.append(feature.label or feature.feature_id)
    return list(dict.fromkeys(out))


def sun_text(snapshot: Snapshot) -> str:
    """The story's sun and shade as square ranges, sunlit first, e.g.
    ``A1-D4 sunlit; E1-F4 shade``; empty when none is marked."""
    parts = []
    for mark, char in SUN_CHARS.items():
        rects = _rectangles(
            {
                (c, r)
                for r, row in enumerate(snapshot.sun)
                for c, ch in enumerate(row)
                if ch == char
            }
        )
        if rects:
            parts.append(f"{', '.join(rects)} {mark}")
    return "; ".join(parts)


def _rectangles(squares: set[Square]) -> list[str]:
    """*squares* as a few ``A1-D4`` ranges, reading row by row."""
    left = set(squares)
    out = []
    for r, c in sorted((r, c) for c, r in squares):
        if (c, r) not in left:
            continue
        w = 1
        while (c + w, r) in left:
            w += 1
        h = 1
        while all((c + i, r + h) in left for i in range(w)):
            h += 1
        for dr in range(h):
            for dc in range(w):
                left.discard((c + dc, r + dr))
        a, b = coords.label((c, r)), coords.label((c + w - 1, r + h - 1))
        out.append(a if a == b else f"{a}-{b}")
    return out


def _coarse_at(player: Snapshot, token: Token) -> str:
    for p in player.coarse.placements:
        if p.token_id == token.token_id:
            up = f", in the air, {p.height_ft} ft up" if p.height_ft else ""
            return f"{p.text or p.zone_id}{up}"
    return "somewhere unplaced"
