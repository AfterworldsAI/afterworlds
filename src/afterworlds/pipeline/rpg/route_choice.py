"""A move into an area that is still a sketch (issue #211, acceptance 8 and
15; ADR-015b 15b-47).

A move named in words ("I head into the mill") whose destination is an area
with no squares yet asks the mapper to refine it, twice at most, each try
with a fresh derived seed (map generation doc). The refinement is staged
with the Turn, so it commits or rolls back with it.

When both tries are refused, Sojourn works from coarse facts: each recorded
way into the area that the Sojourner knows is a candidate, walked as a
gridded route to the near side of the way and then a coarse hop through it.
The candidates are judged on what the Sojourner knows (the player view), so
whether Sojourn asks reveals nothing hidden. One candidate, or candidates
that end alike, settle the move (acceptance 8). Candidates that differ
(where they end, a reach they leave, a pit they cross, whether the movement
left covers them) leave the route to the Sojourner: play waits for "Path A or
Path B" (15b-47).

Every reading here is the mapper's and this module's (surfaced in the PR):
"materially different" compares the outcomes listed above; a closed way
stops the mover at it, the way unchanged, as the coarse fallback already
read; the mover arrives in the area's first recorded zone.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from afterworlds.mapper import coords
from afterworlds.mapper.models import (
    Area,
    RefineArea,
    Snapshot,
    Square,
)
from afterworlds.mapper.refine import refine_attempts
from afterworlds.models.rpg import PlayerRoute
from afterworlds.pipeline.rpg.coarse_fallback import NO_WAY, NO_ZONE
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest
from afterworlds.pipeline.rpg.movement import (
    CoarseHop,
    MoveIntent,
    MovementRules,
    MoverProfile,
    can_cross,
    crossing_ft,
    route_through,
    walk,
    way_fits,
)
from afterworlds.pipeline.rpg.reactions import DEFAULT_REACH_FT, along, leaves_reach

#: ``(truth, update, seed) -> (refined, update that worked, reasons)``.
Refiner = Callable[
    [Snapshot, RefineArea, int],
    tuple[Snapshot | None, RefineArea | None, tuple[str, ...]],
]

#: The prompt the Sojourner answers (15b-47).
PROMPT = "Which way did you mean?"
#: Where a route choice's decision points in the rules (the movement doc).
SOURCE = ("issue-211", "route_choice")


def refine(
    truth: Snapshot, update: RefineArea, seed: int
) -> tuple[Snapshot | None, RefineArea | None, tuple[str, ...]]:
    """The production refiner: the mapper's two tries."""
    return refine_attempts(truth, update, seed=seed)


@dataclass(frozen=True)
class RouteCandidate:
    """One way into the area, as the Sojourner would be shown it."""

    option_id: str
    letter: str
    #: The gridded route, the mover's square first, then the coarse hop.
    route: tuple[Square, ...]
    hop: CoarseHop
    #: Player-visible words for it ("by the mill door").
    summary: str
    #: The way's player-visible label ("mill door").
    via_label: str = ""

    def intent(self, *, dash: bool, disengage: bool, source: str) -> MoveIntent:
        return MoveIntent(
            route=self.route,
            dash=dash,
            disengage=disengage,
            source=source,
            coarse_hop=self.hop,
        )

    def as_json(self) -> dict[str, object]:
        return {
            "option_id": self.option_id,
            "letter": self.letter,
            "summary": self.summary,
            "via_label": self.via_label,
            "squares": [coords.label(s) for s in self.route],
            "via": self.hop.via,
            "area": self.hop.area,
            "zone": self.hop.zone,
            "crossing": coords.label(self.hop.crossing),
        }

    @staticmethod
    def from_json(data: dict[str, object]) -> RouteCandidate:
        squares = data["squares"]
        assert isinstance(squares, list)  # noqa: S101 — written by as_json
        return RouteCandidate(
            option_id=str(data["option_id"]),
            letter=str(data["letter"]),
            summary=str(data["summary"]),
            via_label=str(data.get("via_label", "")),
            route=tuple(coords.parse(str(s)) for s in squares),
            hop=CoarseHop(
                via=str(data["via"]),
                area=str(data["area"]),
                zone=str(data["zone"]),
                crossing=coords.parse(str(data["crossing"])),
                passable=bool(data.get("passable", True)),
            ),
        )


@dataclass(frozen=True)
class RouteChoice:
    """A move left open by the coarse facts: the Sojourner chooses (15b-47).

    ``map_id`` and ``revision`` pin the map it was asked on: revisions count
    within one map, so both are needed for an answer after the map moved on,
    or after another scene became the active one, to be refused rather than
    resolved on another map."""

    area: str
    area_label: str
    candidates: tuple[RouteCandidate, ...]
    revision: int
    map_id: str = ""
    dash: bool = False
    disengage: bool = False
    #: #231 M2-DSH-01: the Dash or Disengage taken as a Bonus Action.
    bonus_action: bool = False

    def candidate(self, option_id: str) -> RouteCandidate | None:
        return next((c for c in self.candidates if c.option_id == option_id), None)

    def as_json(self) -> dict[str, object]:
        return {
            "area": self.area,
            "area_label": self.area_label,
            "map_id": self.map_id,
            "revision": self.revision,
            "dash": self.dash,
            "disengage": self.disengage,
            "candidates": [
                {**c.as_json(), "passable": c.hop.passable} for c in self.candidates
            ],
            # Only when set, so a choice asked before it keeps its digest.
            **({"bonus_action": True} if self.bonus_action else {}),
        }

    @staticmethod
    def from_json(data: dict[str, object]) -> RouteChoice:
        raw = data["candidates"]
        assert isinstance(raw, list)  # noqa: S101 — written by as_json
        return RouteChoice(
            area=str(data["area"]),
            area_label=str(data["area_label"]),
            revision=int(str(data["revision"])),
            map_id=str(data.get("map_id", "")),
            dash=bool(data.get("dash", False)),
            disengage=bool(data.get("disengage", False)),
            bonus_action=bool(data.get("bonus_action", False)),
            candidates=tuple(RouteCandidate.from_json(c) for c in raw),
        )

    def digest(self) -> str:
        encoded = json.dumps(self.as_json(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def text(self) -> str:
        """The choice as the Planner and the Writer may see it: player-safe."""
        options = "; ".join(f"Path {c.letter}: {c.summary}" for c in self.candidates)
        return (
            f"The Sojourner's character means to go into {self.area_label}, and "
            f"the known ways in lead to different outcomes. The move has not "
            f"happened: the Sojourner chooses the way first ({options})."
        )


def decision(choice: RouteChoice, decider: tuple[str, str]) -> DecisionRequest:
    """The pending decision a route choice puts to the Sojourner (15b-47):
    one option per way, each with its player-safe route for the map. Built
    from the stored choice alone, so a replay reproduces it exactly."""
    return DecisionRequest(
        decider=decider,
        prompt=PROMPT,
        options=tuple(
            DecisionOption(
                option_id=c.option_id,
                label=f"Path {c.letter}: {c.summary}",
                effects=(),
                route=PlayerRoute(
                    letter=c.letter,
                    summary=c.summary,
                    squares=tuple(coords.label(s) for s in c.route),
                    via_label=c.via_label or c.hop.via,
                    area_label=choice.area_label,
                    map_revision=choice.revision,
                ),
            )
            for c in choice.candidates
        ),
        source_refs=(":".join(SOURCE),),
    )


@dataclass(frozen=True)
class Settled:
    """What the coarse facts make of the move."""

    intent: MoveIntent | None = None
    choice: RouteChoice | None = None
    held: str | None = None


def known_ways(
    player: Snapshot, here: str, there: str
) -> list[tuple[str, Square, Square]]:
    """Each way the Sojourner knows between the two areas, as
    ``(feature id, near square, crossing square)``, in feature-id order."""
    out: list[tuple[str, Square, Square]] = []
    area = player.area(here)
    for rel in player.coarse.relations:
        if rel.relation != "joined_by" or {rel.subject, rel.object} != {here, there}:
            continue
        if rel.via is None:
            continue
        way = player.feature(rel.via)
        if way is None or way.edge is None or area is None:
            continue
        a, b = way.edge.sides()
        near, far = (a, b) if area.contains(a) else (b, a)
        if not area.contains(near):
            continue
        out.append((way.feature_id, near, far))
    return sorted(out)


def named_ways(
    ways: list[tuple[str, Square, Square]], named: tuple[str, ...]
) -> list[tuple[str, Square, Square]]:
    """*ways* narrowed to those the Sojourner named ("via the mill door"),
    when any is named: the move takes the way named, not one picked among
    the others (Codex round 12). All of them when none is."""
    chosen = [w for w in ways if w[0] in named]
    return chosen or ways


def _passable(player: Snapshot, via: str) -> bool:
    way = player.feature(via)
    return way is None or way.state in (None, "open", "broken")


def _letter(i: int) -> str:
    return chr(ord("A") + i)


def coarse_ways(
    player: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    so_far: tuple[Square, ...],
    area: Area,
    *,
    dash: bool,
    disengage: bool,
    source: str,
    revision: int,
    map_id: str,
    reaches: Mapping[str, tuple[int, ...]] | None = None,
    named: tuple[str, ...] = (),
    bonus_action: bool = False,
) -> Settled:
    """The move into *area* on coarse facts, judged on *player*: settled,
    a choice for the Sojourner, or held with a player-safe reason.
    *reaches* gives each creature's Opportunity Attack reaches in feet, by
    token; one not given is taken to have the 5-ft default. *named* are the
    features the Sojourner named on the way: a way among them is the one
    taken."""
    mover = player.token(profile.token_id)
    if mover is None or mover.square is None:
        return Settled(held=NO_WAY)
    here = player.area_at(mover.square)
    if here is None:
        return Settled(held=NO_WAY)
    zone = next(
        (z.zone_id for z in player.coarse.zones if z.area_id == area.area_id), None
    )
    ways = named_ways(known_ways(player, here.area_id, area.area_id), named)
    if not ways:
        return Settled(held=NO_WAY)
    if zone is None:
        return Settled(held=NO_ZONE)
    candidates: list[tuple[RouteCandidate, tuple[object, ...]]] = []
    for i, (via, near, far) in enumerate(ways):
        leg = route_through(player, profile, rules, so_far, near)
        route = (*so_far, *leg)
        way = player.feature(via)
        label = way.label if way is not None and way.label else via
        hop = CoarseHop(
            via=via,
            area=area.area_id,
            zone=zone,
            crossing=far,
            passable=_passable(player, via),
        )
        candidate = RouteCandidate(
            option_id=f"path_{_letter(i).lower()}",
            letter=_letter(i),
            route=route,
            hop=hop,
            summary=f"by the {label}",
            via_label=label,
        )
        key = _outcome(
            player,
            profile,
            rules,
            candidate,
            dash=dash,
            disengage=disengage,
            reaches=reaches or {},
        )
        candidates.append((candidate, key))
    first = candidates[0][0]
    if len({key for _, key in candidates}) == 1:
        return Settled(
            intent=replace(
                first.intent(dash=dash, disengage=disengage, source=source),
                bonus_action=bonus_action,
            )
        )
    return Settled(
        choice=RouteChoice(
            area=area.area_id,
            area_label=area.label,
            candidates=tuple(c for c, _ in candidates),
            revision=revision,
            map_id=map_id,
            dash=dash,
            disengage=disengage,
            bonus_action=bonus_action,
        )
    )


def _outcome(
    player: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    candidate: RouteCandidate,
    *,
    dash: bool,
    disengage: bool,
    reaches: Mapping[str, tuple[int, ...]],
) -> tuple[object, ...]:
    """What the Sojourner could know of a candidate's outcome: where it ends,
    whether it can be walked with the movement left, the reaches it leaves
    and the known pits it crosses. Never the true scene."""
    w = walk(
        player,
        player,
        profile,
        rules,
        replace(
            candidate.intent(dash=dash, disengage=disengage, source="words"),
            coarse_hop=None,
        ),
    )
    # Through the way only if the mover fits through it and the step
    # through fits the movement left; otherwise it stays beside the way, as
    # at a shut one.
    fits = way_fits(player, candidate.hop.via)
    narrow = crossing_ft(profile, rules, fits) is None
    through = (
        candidate.hop.passable
        and not narrow
        and (
            w.refused is not None
            or can_cross(profile, rules, w.cost_ft, dash=dash, fits=fits)
        )
    )
    beside = "way" if not candidate.hop.passable else "narrow" if narrow else "short"
    ends: tuple[str, str] = (
        ("area", candidate.hop.zone) if through else (beside, candidate.hop.via)
    )
    travelled = (
        (*candidate.route, candidate.hop.crossing) if through else candidate.route
    )
    pits = frozenset(
        p.pit_id for s in candidate.route if (p := player.pit_at(s)) is not None
    )
    return (
        ends,
        w.refused,
        _reaches_left(player, profile, travelled, disengage, reaches),
        pits,
    )


def _reaches_left(
    player: Snapshot,
    profile: MoverProfile,
    travelled: tuple[Square, ...],
    disengage: bool,
    reaches: Mapping[str, tuple[int, ...]],
) -> frozenset[tuple[str, int]]:
    """The reaches of creatures the Sojourner sees that the route leaves, by
    token and reach: each creature's own Opportunity Attack reaches, measured
    from every square of both footprints as the reaction checks measure."""
    if disengage:
        return frozenset()
    mover = player.token(profile.token_id)
    if mover is None:
        return frozenset()
    out: set[tuple[str, int]] = set()
    path = along(player, mover, travelled)
    for t in player.tokens:
        if t.token_id == mover.token_id or t.side == mover.side or t.square is None:
            continue
        for reach_ft in reaches.get(t.token_id, (DEFAULT_REACH_FT,)):
            if leaves_reach(player, path, t, reach_ft):
                out.add((t.token_id, reach_ft))
    return frozenset(out)


__all__ = [
    "PROMPT",
    "SOURCE",
    "Refiner",
    "RouteCandidate",
    "RouteChoice",
    "Settled",
    "coarse_ways",
    "decision",
    "known_ways",
    "named_ways",
    "refine",
]
