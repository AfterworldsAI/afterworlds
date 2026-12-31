"""Flight on the map: the RPG side of ``afterworlds.flight/1`` (#231 M2).

Owner decision B (30 December 2026): the mapper's heights are Claude Duet's,
and this module consumes them through the contract in
``review-15d-m2/flight/duet-interface.md``. It decides; it stores nothing.
Altitude lives only on the mapper's revision. A path is priced twice, as
:func:`.movement.planned` walks a route: the player projection refuses, and
the truth only reveals.

No production code binds :class:`FlightGeometry` yet, so a spoken flight on
the map is refused by name (:data:`FLIGHT_WAITS`) and never walked as if on
flat ground. The rules marked R in the handoff are implementation readings
(R1 and R7 as Codex's review resolved them, not Owner rulings). The
contract's examples are the tests' fixtures
(``review-15d-m2/flight/fixtures/flight-v1.json``).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from afterworlds.mapper import coords
from afterworlds.mapper.models import FEET_PER_SQUARE, SIZES, Snapshot, Square
from afterworlds.pipeline.rpg.movement import (
    _FOOTPRINT_SIZE,
    CORNER,
    NOT_A_STEP,
    OCCUPIED_END,
    OFF_MAP,
    ONLY_CRAWLING,
    OVER_BUDGET,
    SOLID,
    THROUGH_CREATURE,
    WALL,
    FactLookup,
    FallRoll,
    MovementRules,
    MoverProfile,
    RulesChanged,
)

CONTRACT = "afterworlds.flight/1"

#: The flight rules, each with its record (C27: prose only) and sentence;
#: ``tests/pipeline/rpg/test_flight_contract.py`` fails if one changes.
PROSE: dict[str, tuple[str, str, str]] = {
    "falls_unless_hover": (
        "glossary.flying",
        "falling",
        "While flying, you fall if you have the Incapacitated or Prone condition"
        " or your Fly Speed is reduced to 0. You can stay aloft in those"
        " circumstances if you can hover.",
    ),
    "stays_aloft": (
        "glossary.fly_speed",
        "fly_speed_use",
        "While you have a Fly Speed, you can stay aloft until you land, fall, or"
        " die.",
    ),
    "hover": (
        "glossary.hover",
        "hovering",
        "Hovering while flying prevents you from falling in certain circumstances.",
    ),
}

#: Player-safe refusals (with :mod:`.movement`'s own).
FLIGHT_WAITS = "moving through the air isn't on the map yet"
NO_FLY_SPEED = "no Fly Speed"
CEILING_LOW = "ceiling too low"
HEADROOM_UNKNOWN = "headroom not on the map"
IN_THE_WAY = "something in the way at that height"
BELOW_GROUND = "below the ground"
INTO_WATER = "flying doesn't swim"
WRONG_CONTRACT = "the map answered another flight contract"
#: A route without heights for a token aloft (handoff §2): never a landing.
AIRBORNE = "a route without heights can't move a creature that is aloft"
TOP_UNKNOWN = "how high that reaches isn't on the map"
#: Questions the map can't settle (status ``"ask"``): the GameMaster's
#: clarification path decides, never a refusal or a guess.
_ASKS = frozenset({HEADROOM_UNKNOWN, TOP_UNKNOWN})

Cause = Literal["prone", "incapacitated", "speed_0", "flight_ended"]

#: Where the typed rules sit (C28 ``flight_rule``, schema 40).
_FALLING = ("glossary.flying", "falling")
_HOVERING = ("glossary.hover", "hovering")
_FLY_SPEED = ("glossary.fly_speed", "fly_speed_use")


@dataclass(frozen=True)
class FlightRules:
    """The typed rules of losing flight (R7), read by :func:`flight_rules`.
    Under C27 nothing is typed and there is no reading here: the prose in
    :data:`PROSE` cites them, and no product fallback encodes them."""

    #: The conditions on which a flier falls (``falls_on_trigger``).
    fall_conditions: frozenset[str]
    fall_on_fly_speed_zero: bool
    #: Hover holds a flier aloft against those triggers
    #: (``hover_holds_aloft``, on Flying and on Hover).
    hover_holds: bool


def _value(v: object) -> object:
    return getattr(v, "value", v)


def _flight_facts(lookup: FactLookup, where: tuple[str, str]) -> list[Any]:
    return [
        f
        for f in lookup(*where)
        if str(getattr(type(f), "FAMILY", "")) == "flight_rule"
    ]


def flight_rules(lookup: FactLookup) -> FlightRules:
    """Read the schema 40 ``flight_rule`` facts (by family name: the landed
    class's ``FAMILY``, so a contract lookup's facts read alike).
    :class:`.movement.RulesChanged`
    when any is missing or says something else: a flight is never adjudicated
    on an untyped or changed rule."""
    falling = _flight_facts(lookup, _FALLING)
    triggers = [f for f in falling if _value(f.rule) == "falls_on_trigger"]
    if len(triggers) != 1:
        raise RulesChanged("glossary.flying › falling: expected one falls_on_trigger")
    trigger = triggers[0]
    conditions = frozenset(str(_value(c)) for c in trigger.fall_conditions)
    if not conditions and not trigger.fall_on_fly_speed_zero:
        raise RulesChanged("glossary.flying › falling: no trigger")
    holds = [
        f
        for where in (_FALLING, _HOVERING)
        for f in _flight_facts(lookup, where)
        if _value(f.rule) == "hover_holds_aloft"
    ]
    for f in holds:
        against = f.hover_holds_against
        if against is None or (against.record_key, against.component_key) != _FALLING:
            raise RulesChanged("hover_holds_aloft: not against Flying's falls")
    if len(holds) != 2:
        raise RulesChanged("hover_holds_aloft: expected it on Flying and on Hover")
    aloft = [
        f
        for f in _flight_facts(lookup, _FLY_SPEED)
        if _value(f.rule) == "aloft_until_land_fall_or_die"
    ]
    if len(aloft) != 1:
        raise RulesChanged("glossary.fly_speed: expected aloft_until_land_fall_or_die")
    return FlightRules(
        fall_conditions=conditions,
        fall_on_fly_speed_zero=bool(trigger.fall_on_fly_speed_zero),
        hover_holds=True,
    )


@dataclass(frozen=True)
class Point:
    square: Square
    z_ft: int

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Point:
        return cls(coords.parse(str(d["square"])), int(d["z_ft"]))

    def to_json(self) -> dict[str, object]:
        return {"square": coords.label(self.square), "z_ft": self.z_ft}


@dataclass(frozen=True)
class Occupant:
    token_id: str
    side: str
    z_ft: int
    footprint: int


@dataclass(frozen=True)
class FlightStep:
    """One step record of ``afterworlds.flight/1`` (handoff §3)."""

    start: Point
    end: Point
    on_map: bool
    end_char: str
    wall_crossed: bool
    corner_blocked: bool
    surface_ft: int | None
    headroom: Literal["open", "ceiling", "unknown"]
    ceiling_ft: int | None
    #: The obstacle on the end square, if any, and its top.
    obstacle: str | None
    obstacle_top_ft: Top
    pit_id: str | None
    occupants: tuple[Occupant, ...]
    #: The crossed wall's top (handoff §3); absent on the wire, full height.
    wall_top_ft: Top = None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> FlightStep:
        room = d["headroom"]
        kind = room["kind"]
        if kind not in ("open", "ceiling", "unknown"):
            raise ValueError(f"headroom kind {kind!r}")
        obstacle = d.get("obstacle")
        return cls(
            start=Point.from_json(d["from"]),
            end=Point.from_json(d["to"]),
            on_map=bool(d["on_map"]),
            end_char=str(d["end_char"]),
            wall_crossed=bool(d["wall_crossed"]),
            corner_blocked=bool(d["corner_blocked"]),
            surface_ft=None if d["surface_ft"] is None else int(d["surface_ft"]),
            headroom=kind,
            ceiling_ft=int(room["ceiling_ft"]) if kind == "ceiling" else None,
            obstacle=None if obstacle is None else str(obstacle["feature_id"]),
            obstacle_top_ft=None if obstacle is None else _top(obstacle["top_ft"]),
            pit_id=d.get("pit_id"),
            occupants=tuple(
                Occupant(
                    str(o["token_id"]),
                    str(o["side"]),
                    int(o["z_ft"]),
                    int(o["footprint"]),
                )
                for o in d.get("occupants", ())
            ),
            wall_top_ft=_top(d.get("wall_top_ft")),
        )


#: A top: feet, ``None`` for full height (to the ceiling), or ``"unknown"``.
Top = int | Literal["unknown"] | None


def _top(value: object) -> Top:
    if value is None:
        return None
    if value == "unknown":
        return "unknown"
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"top {value!r}")
    return value


def steps_from_json(contract: str, steps: Sequence[dict[str, Any]]) -> list[FlightStep]:
    """*steps* under *contract*, refusing any other version."""
    if contract != CONTRACT:
        raise ValueError(WRONG_CONTRACT)
    return [FlightStep.from_json(s) for s in steps]


class FlightGeometry(Protocol):
    """What Duet's mapper answers (handoff §3). Nothing binds it yet: the
    tests feed :func:`price` the fixtures' step records directly."""

    contract: str

    def position(self, snap: Snapshot, token_id: str) -> tuple[Point, int] | None:
        """The token's point and the surface under it."""

    def surface_ft(self, snap: Snapshot, square: Square) -> int | None: ...

    def flight_steps(
        self, snap: Snapshot, path: Sequence[Point], footprint: int
    ) -> Sequence[FlightStep]: ...


def bound(geometry: object | None) -> bool:
    """Whether *geometry* (the scene service's ``flight_geometry`` binding)
    answers this contract: ``None``, as every scene has today, or another
    contract is not, so nothing a flight would need is admitted."""
    return (
        geometry is not None
        and getattr(geometry, "contract", None) == CONTRACT
        and all(
            callable(getattr(geometry, name, None))
            for name in ("position", "surface_ft", "flight_steps")
        )
    )


# -- the flier -----------------------------------------------------------------


@dataclass(frozen=True)
class Flier:
    token_id: str
    fly_ft: int
    hover: bool
    footprint: int
    side: str
    spent_ft: int = 0
    crawling: bool = False
    held: str | None = None
    #: As :class:`.movement.MoverProfile`'s, for passing other creatures.
    size: str = "medium"
    through_footprint: int = 0
    incapacitated: frozenset[str] = frozenset()
    dead: frozenset[str] = frozenset()

    @property
    def height_ft(self) -> int:
        """R2: a creature's space is a cube."""
        return self.footprint * FEET_PER_SQUARE


def flier(profile: MoverProfile, *, footprint: int, side: str) -> Flier:
    return Flier(
        token_id=profile.token_id,
        fly_ft=profile.fly_ft,
        hover=profile.hover,
        footprint=footprint,
        side=side,
        spent_ft=profile.spent_ft,
        crawling=profile.crawling,
        held=profile.held,
        size=profile.size,
        through_footprint=profile.through_footprint,
        incapacitated=profile.incapacitated,
        dead=profile.dead,
    )


# -- pricing -------------------------------------------------------------------


@dataclass(frozen=True)
class FlightPlan:
    token_id: str
    #: ``"ask"``: the map can't settle a material fact (:attr:`refused`
    #: names it, player-safe); the GameMaster's clarification decides.
    status: Literal["completed", "stopped", "refused", "ask"]
    start: Point
    points: tuple[Point, ...]
    cost_ft: int
    landed: bool
    refused: str | None = None
    refused_at: Point | None = None
    stopped_by: str | None = None
    revealed: tuple[str, ...] = ()
    #: The movement spent to reach each point of :attr:`points`.
    costs: tuple[int, ...] = ()
    #: The Dash's extra movement the flight was priced with.
    dash_ft: int = 0
    #: Whether the flier may end at each point of :attr:`points` (no
    #: creature but a body shares its space there, on the truth).
    ends: tuple[bool, ...] = ()

    @property
    def end(self) -> Point:
        return self.points[-1] if self.points else self.start

    def interrupted(self, index: int, by: str) -> FlightPlan:
        """The flight stopped at path point *index* (0 is the start), as
        :func:`.movement.resolve`'s ``stop`` does: an Opportunity Attack
        that changed the flier comes as it leaves that point. Where the
        flier can't end there (another's space), it ends on the last point
        before it where it may: a prefix of the flown path, never a jump,
        and never more movement than reaching that point cost."""
        if self.status != "completed" or not 0 <= index < len(self.points):
            raise ValueError(f"stop {index} is not a point the flight leaves")
        if len(self.ends) != len(self.points):
            raise ValueError("the plan records no ending for each point")
        kept = index
        while kept and not self.ends[kept - 1]:
            kept -= 1
        return FlightPlan(
            self.token_id,
            "stopped",
            self.start,
            self.points[:kept],
            self.costs[kept - 1] if kept else 0,
            landed=False,
            stopped_by=by,
            costs=self.costs[:kept],
            dash_ft=self.dash_ft,
            ends=self.ends[:kept],
        )

    def outcome(self) -> dict[str, object]:
        """The player-safe record of the flight, as a walk's
        (:meth:`.movement.MoveOutcome.to_json`): ``movement_spent_ft`` is
        the meter, added to the turn's spent movement as a walk's is, so a
        reload or a resume reads it from the record, never the map."""
        return {
            "token_id": self.token_id,
            "status": self.status,
            "movement_spent_ft": self.cost_ft,
            "dash_ft": self.dash_ft,
            "final_position": self.end.to_json(),
            "interruption_point": (
                self.end.to_json() if self.status == "stopped" else None
            ),
            "stopped_by": _player_reason(self.stopped_by),
            "refused": self.refused,
            "landed": self.landed,
        }

    def continuation(
        self, *, revision: int, triggers: Sequence[tuple[str, int]]
    ) -> FlightContinuation:
        """The rest of a completed plan to pause at its first trigger
        (*triggers*: each trigger's id and the path point it comes at)."""
        if self.status != "completed" or not triggers:
            raise ValueError("only a planned flight with a trigger pauses")
        ordered = tuple(sorted(triggers, key=lambda t: t[1]))
        return FlightContinuation(
            mover_token=self.token_id,
            path=(self.start, *self.points),
            paused_at=ordered[0][1],
            triggers=ordered,
            spent_ft=self.costs[ordered[0][1] - 1] if ordered[0][1] else 0,
            dash_ft=self.dash_ft,
            revision=revision,
        )

    def updates(self) -> list[dict[str, object]]:
        """The contract updates to stage with the Turn (handoff §2)."""
        if self.status in ("refused", "ask"):
            return []
        path = (self.start, *self.points)
        out: list[dict[str, object]] = []
        if len(path) > 1:
            out.append(
                {
                    "op": "move_token",
                    "token_id": self.token_id,
                    "route": [coords.label(p.square) for p in path],
                    "z_ft": [p.z_ft for p in path],
                }
            )
        out.extend(
            {"op": "set_hidden", "thing_id": pit, "hidden": False}
            for pit in self.revealed
        )
        return out


def _player_reason(stopped_by: str | None) -> str | None:
    """What a stop tells the player: the kind of thing, never which."""
    if stopped_by is None:
        return None
    return {
        "creature": "an unseen creature",
        "obstacle": "something unseen in the way",
        "opportunity_attack": "an Opportunity Attack",
        "out_of_movement": "no movement left",
    }.get(stopped_by.split(":", 1)[0], "the move was interrupted")


@dataclass(frozen=True)
class FlightContinuation:
    """The unfinished part of a flight a sequence paused, as intent only
    (as :class:`.steps.MoveContinuation`): the planned path, where it paused,
    the meter so far and the revision it was priced on. It stores no height
    as fact: :meth:`resumable` checks the mover is where the pause left it
    on the map as it then stands, and the rest is priced again from there,
    with the turn's spent movement as recorded (which already holds this
    flight's :attr:`spent_ft`, from :meth:`FlightPlan.outcome`)."""

    mover_token: str
    path: tuple[Point, ...]
    paused_at: int
    triggers: tuple[tuple[str, int], ...]
    spent_ft: int
    dash_ft: int
    revision: int

    def dump(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT,
            "mover_token": self.mover_token,
            "path": [p.to_json() for p in self.path],
            "paused_at": self.paused_at,
            "triggers": [list(t) for t in self.triggers],
            "spent_ft": self.spent_ft,
            "dash_ft": self.dash_ft,
            "revision": self.revision,
        }

    @classmethod
    def load(cls, data: dict[str, Any]) -> FlightContinuation:
        if data.get("contract") != CONTRACT:
            raise ValueError(WRONG_CONTRACT)
        return cls(
            mover_token=str(data["mover_token"]),
            path=tuple(Point.from_json(p) for p in data["path"]),
            paused_at=int(data["paused_at"]),
            triggers=tuple((str(t), int(i)) for t, i in data["triggers"]),
            spent_ft=int(data["spent_ft"]),
            dash_ft=int(data["dash_ft"]),
            revision=int(data["revision"]),
        )

    def remaining(self, stopped_by: str | None) -> tuple[tuple[Point, ...], int | None]:
        """The points still to fly, from the pause, and the index among them
        where a later trigger stopped the flight (``None``: it runs on)."""
        rest = self.path[self.paused_at :]
        if stopped_by is None:
            return rest, None
        return rest, max(0, dict(self.triggers)[stopped_by] - self.paused_at)

    def resumable(self, now: Point | None) -> bool:
        """Whether the mover, at *now* on the current revision, is still
        where the pause left it; if not (pushed, fallen), the rest is void."""
        return now == self.path[self.paused_at]


def _overlaps(z: int, height: int, other: Occupant) -> bool:
    top = other.z_ft + other.footprint * FEET_PER_SQUARE
    return z < top and other.z_ft < z + height


def _sizes_apart(size: str, footprint: int) -> bool:
    """Two or more sizes apart (``play.combat › moving_around``); a 1-square
    token fixes no size, so it is never assumed apart (as :mod:`.movement`)."""
    other = _FOOTPRINT_SIZE.get(footprint)
    if other is None or size not in SIZES:
        return False
    return abs(SIZES.index(other) - SIZES.index(size)) >= 2


def _top_blocks(top: Top, z: int) -> str | None:
    """A thing whose top is *top*, met at height *z*: ``IN_THE_WAY``, a
    question, or ``None`` when the flier is above it."""
    if top == "unknown":
        return TOP_UNKNOWN
    return IN_THE_WAY if top is None or z < top else None


def _problem(
    step: FlightStep, who: Flier, seen_ft: int | None = None
) -> tuple[str | None, bool, str | None]:
    """Why *step* is refused (or ``None``), whether it is Difficult, and the
    thing in the way (``"creature:<id>"``, ``"obstacle:<id>"``) when one is."""
    a, b = step.start, step.end
    dc, dr = abs(b.square[0] - a.square[0]), abs(b.square[1] - a.square[1])
    dz = b.z_ft - a.z_ft
    # A gridded step: one square any way, up to 5 ft of height (R1). Heights
    # themselves are exact: a 3-ft dais is landed on at 3.
    if max(dc, dr) > 1 or abs(dz) > FEET_PER_SQUARE or (dc == dr == dz == 0):
        return NOT_A_STEP, False, None
    if not step.on_map:
        return OFF_MAP, False, None
    if step.end_char in "# " or step.surface_ft is None:
        return SOLID, False, None
    if step.wall_crossed:
        over = _top_blocks(step.wall_top_ft, min(a.z_ft, b.z_ft))
        if over is not None:
            return (WALL if over == IN_THE_WAY else over), False, None
    if step.corner_blocked:
        return CORNER, False, None
    if b.z_ft < step.surface_ft:
        return BELOW_GROUND, False, None
    aloft = b.z_ft > step.surface_ft
    # Headroom is asked about only above the surface the flier knows: over a
    # hidden pit's disguise it believes it stands (R6), and isn't asked.
    if b.z_ft > (step.surface_ft if seen_ft is None else seen_ft) and (
        step.headroom == "unknown"
    ):
        return HEADROOM_UNKNOWN, False, None
    if step.ceiling_ft is not None and b.z_ft + who.height_ft > step.ceiling_ft:
        return CEILING_LOW, False, None
    if step.obstacle is not None:
        over = _top_blocks(step.obstacle_top_ft, b.z_ft)
        if over is not None:
            return over, False, f"obstacle:{step.obstacle}"
    # R4: the surface's own terrain only where the step ends on it.
    difficult = not aloft and step.end_char in ",~"
    if not aloft and step.end_char == "=":
        return INTO_WATER, False, None
    for o in step.occupants:
        if o.token_id == who.token_id or not _overlaps(b.z_ft, who.height_ft, o):
            continue
        # As movement's _passable and _enter_cost, at the creature's height.
        ally = o.side == who.side
        body = o.token_id in who.dead
        if not ally or body:
            difficult = True
        if (
            ally
            or body
            or o.token_id in who.incapacitated
            or o.footprint <= who.through_footprint
            or _sizes_apart(who.size, o.footprint)
        ):
            continue
        return THROUGH_CREATURE, False, f"creature:{o.token_id}"
    return None, difficult, None


def _sharer(step: FlightStep, who: Flier) -> str | None:
    """A creature the flier can't end its move inside (``play.combat ›
    ending_in_occupied_space``): any but a body."""
    for o in step.occupants:
        if (
            o.token_id != who.token_id
            and o.token_id not in who.dead
            and _overlaps(step.end.z_ft, who.height_ft, o)
        ):
            return o.token_id
    return None


def budget_ft(who: Flier, dash_ft: int = 0) -> int:
    """R8, R9: the Fly Speed plus any Dash's extra movement (in the speed the
    mover chose for it, ``glossary.dash``), less what this turn already
    spent in any speed (``glossary.speed › switching``). Never clipped
    before the Dash is added: a mover that walked 40 of its 30 + 30 has 20
    left to fly at 30, not 30."""
    return who.fly_ft + dash_ft - who.spent_ft


def _walk(
    steps: Sequence[FlightStep],
    who: Flier,
    rules: MovementRules,
    *,
    dash_ft: int,
    seen: Sequence[FlightStep] | None = None,
) -> tuple[list[tuple[Point, int]], str | None, Point | None, str | None]:
    """Each point reached with the cost so far, and any refusal with its
    point and the thing in the way."""
    if who.held is not None:
        return [], who.held, None, None
    if who.crawling:
        return [], ONLY_CRAWLING, None, None
    if who.fly_ft <= 0:
        return [], NO_FLY_SPEED, None, None
    budget = budget_ft(who, dash_ft)
    reached: list[tuple[Point, int]] = []
    cost = 0
    for i, step in enumerate(steps):
        seen_ft = None if seen is None else seen[i].surface_ft
        problem, difficult, thing = _problem(step, who, seen_ft)
        if problem is not None:
            return reached, problem, step.end, thing
        extra = rules.difficult_extra_per_ft * rules.square_ft if difficult else 0
        if cost + rules.square_ft + extra > budget:
            return reached, OVER_BUDGET, step.end, None
        cost += rules.square_ft + extra
        reached.append((step.end, cost))
    if steps and (sharer := _sharer(steps[-1], who)) is not None:
        return reached, OCCUPIED_END, steps[-1].end, f"creature:{sharer}"
    return reached, None, None, None


def price(
    known: Sequence[FlightStep],
    truth: Sequence[FlightStep],
    who: Flier,
    rules: MovementRules,
    *,
    dash_ft: int = 0,
) -> FlightPlan:
    """The flight along one path: refused (or asked about) on what the flier
    could know, then flown over the truth, where a hidden thing only stops
    it or is revealed. *dash_ft* is a Dash's extra movement (0 for none)."""
    if not truth or [s.end for s in known] != [s.end for s in truth]:
        raise ValueError("the two answers are not for the same path")
    start = truth[0].start
    reached, refused, at, _ = _walk(known, who, rules, dash_ft=dash_ft)
    if refused is not None:
        status: Literal["refused", "ask"] = "ask" if refused in _ASKS else "refused"
        return FlightPlan(who.token_id, status, start, (), 0, False, refused, at)
    reached, stopped, _, thing = _walk(truth, who, rules, dash_ft=dash_ft, seen=known)
    if stopped is not None:
        if thing is not None:
            by = thing
        elif stopped == OVER_BUDGET:
            by = "out_of_movement"  # an unseen creature's space was Difficult
        else:
            # Only a hidden thing may differ from what the flier knew.
            raise ValueError(f"the map's two answers disagree: {stopped}")
        kept = len(reached)
        # Never ending inside a creature, however many stand in a row.
        while kept and _sharer(truth[kept - 1], who) is not None:
            kept -= 1
        return FlightPlan(
            who.token_id,
            "stopped",
            start,
            tuple(p for p, _ in reached[:kept]),
            reached[kept - 1][1] if kept else 0,
            False,
            stopped_by=by,
            revealed=(by.split(":", 1)[1],) if ":" in by else (),
            costs=tuple(c for _, c in reached[:kept]),
            dash_ft=dash_ft,
            ends=tuple(_sharer(t, who) is None for t in truth[:kept]),
        )
    last = truth[-1]
    # R6: a hidden pit under a planned landing: no ground, and nothing falls.
    revealed = tuple(
        t.pit_id
        for k, t in zip(known, truth, strict=True)
        if t.pit_id is not None
        and k.pit_id is None
        and k.surface_ft == t.end.z_ft
        and t.surface_ft is not None
        and t.surface_ft < t.end.z_ft
    )
    return FlightPlan(
        who.token_id,
        "completed",
        start,
        tuple(p for p, _ in reached),
        reached[-1][1],
        landed=last.surface_ft == last.end.z_ft,
        revealed=revealed,
        costs=tuple(c for _, c in reached),
        dash_ft=dash_ft,
        ends=tuple(_sharer(t, who) is None for t in truth),
    )


def pushed(steps: Sequence[FlightStep], who: Flier) -> tuple[Point, ...]:
    """R11 forced movement of a creature aloft (a push, a pull): it keeps
    its height, spends no movement and needs no Fly Speed, and stops before
    the first step its space can't take. A creature on the surface is moved
    by the walking rules as today."""
    moved: list[Point] = []
    for step in steps:
        if step.end.z_ft != step.start.z_ft:
            raise ValueError("forced movement here keeps its height")
        problem, _, _ = _problem(step, who)
        if problem is not None or _sharer(step, who) is not None:
            break
        moved.append(step.end)
    return tuple(moved)


def ground_route_refusal(z_ft: int, surface_ft: int | None) -> str | None:
    """A route without heights (the walking path) for a token at *z_ft*:
    refused while it is aloft, so it never lands it implicitly (handoff
    §2); ``None`` on the surface, where it walks as today."""
    return AIRBORNE if surface_ft is None or z_ft != surface_ft else None


# -- losing flight (R7) ----------------------------------------------------------


def flight_loss(
    *,
    z_ft: int,
    surface_ft: int,
    cause: Cause,
    fly_after: int,
    hover_after: bool,
    rules: MovementRules,
    flight: FlightRules,
) -> FallRoll | None:
    """The fall when a flier aloft loses flight, resolved when it happens,
    on anyone's turn (R7), or ``None`` when it stays up. *fly_after* and
    *hover_after* are what every source still active gives once the cause
    took effect (Draconic Flight ends at Incapacitated; another Fly Speed may
    remain). A lost source falls only if no Fly Speed remains; Prone,
    Incapacitated or Speed 0 falls unless what remains hovers. The depth is
    exact; its die is rolled where every fall's is
    (:func:`.falls.fall_operation`). The triggers and hover's hold are
    *flight*'s, the typed rules (:func:`flight_rules`)."""
    depth = z_ft - surface_ft
    if depth <= 0:
        return None
    if cause == "flight_ended":
        # aloft_until_land_fall_or_die: another Fly Speed keeps it up.
        if fly_after > 0:
            return None
    else:
        trigger = (
            flight.fall_on_fly_speed_zero
            if cause == "speed_0"
            else cause in flight.fall_conditions
        )
        if not trigger or (flight.hover_holds and hover_after):
            return None
    count = min(rules.fall_max_dice, depth // rules.fall_dice_per_ft)
    return FallRoll(
        depth_ft=depth,
        expression=f"{count}{rules.fall_die}" if count else "",
        raw_rolls=(),
        total=0,
        prone=rules.fall_leaves_prone and count > 0,
    )


def landed_update(token_id: str) -> dict[str, object]:
    """A fall's landing: on the surface of its square (handoff §2)."""
    return {"op": "set_elevation", "token_id": token_id, "z_ft": None}


# -- reach (R1, R10) -----------------------------------------------------------


def _apart(a0: int, a_len: int, b0: int, b_len: int) -> int:
    """The grid distance between two spans: 0 overlapping, 5 touching (as
    adjacent squares are), else the space between them plus 5."""
    space = max(b0 - (a0 + a_len), a0 - (b0 + b_len))
    return 0 if space < 0 else space + FEET_PER_SQUARE


def gap_ft(a: Point, a_fp: int, b: Point, b_fp: int) -> int:
    """R1 (Codex's resolution: the one-square diagonal rule extended to
    adjacent heights, Playing the Game lines 923-927, alike for cost and
    range): the larger of the sideways and the vertical distance between two
    cubes. Heights are exact, never rounded to a 5-ft cell."""
    cell = FEET_PER_SQUARE
    a_len, b_len = a_fp * cell, b_fp * cell
    return max(
        _apart(a.square[0] * cell, a_len, b.square[0] * cell, b_len),
        _apart(a.square[1] * cell, a_len, b.square[1] * cell, b_len),
        _apart(a.z_ft, a_len, b.z_ft, b_len),
    )


def leaves_reach_at(
    path: Sequence[Point], mover_fp: int, other: Point, other_fp: int, reach_ft: int
) -> int | None:
    """The index of the first point whose next step leaves *reach_ft* of
    *other* (an Opportunity Attack's interruption point), or ``None``."""
    for i, (a, b) in enumerate(zip(path, path[1:], strict=False)):
        if (
            gap_ft(a, mover_fp, other, other_fp)
            <= reach_ft
            < gap_ft(b, mover_fp, other, other_fp)
        ):
            return i
    return None


# -- spoken flight (handoff §4) ------------------------------------------------

#: The Sojourner's own flight: "I fly", "we soar", "I take off" (not "take
#: off my cloak"); never another thing that flies ("arrows fly", "let fly").
_FLY = (
    r"(?:fly|soar|hover|glide|take\s+off"
    r"(?!\s+(?:my|our|his|her|its|their|the|a|an)\b))\b"
)
_FLIGHT = re.compile(
    r"\b(?:I|we)\s+(?:(?:will|then|now|quickly|can)\s+)?" + _FLY
    # "I take the Dash action and fly", "I disengage and soar": a later verb
    # of the Sojourner's own clause.
    + r"|\b(?:I|we)\b[^.!?;]{0,60}?\b(?:and|then|to)\s+(?:then\s+)?" + _FLY,
    re.IGNORECASE,
)
_HEIGHT = re.compile(
    r"\b(\d{1,3})\s*(?:feet|foot|ft)\.?\s*(?:up|high|above|in the air)\b",
    re.IGNORECASE,
)
_LAND = re.compile(r"\bland(?:s|ing)?\b", re.IGNORECASE)


def says_flight(text: str) -> bool:
    """Whether the Sojourner's words ask their character to fly."""
    return bool(_FLIGHT.search(text))


def height_from_words(text: str) -> int | None:
    """The height above the destination's surface the words ask for: ``0``
    to land, ``None`` when they name none."""
    found = _HEIGHT.search(text)
    if found is not None:
        return int(found.group(1))
    return 0 if _LAND.search(text) else None


def _toward(z: int, end_z: int) -> int:
    """Up to 5 ft from *z* toward *end_z* (exact: never past it)."""
    return z + max(-FEET_PER_SQUARE, min(FEET_PER_SQUARE, end_z - z))


def canonical_path(
    route: Sequence[Square], start_z: int, end_z: int, *, late: bool = False
) -> tuple[Point, ...]:
    """The fallback path words and a drawing share (handoff §4) when no
    waypoint names a height and no consequential choice remains: up to 5 ft
    of height on each sideways step from the start, the rest straight up or
    down at the destination. *late* climbs the other way round (straight up
    or down at the start), the alternative :func:`choice_matters` weighs."""
    if late:
        rise = canonical_path(route[::-1], end_z, start_z)[::-1]
        return tuple(rise)
    z = start_z
    out = [Point(route[0], z)]
    for square in route[1:]:
        z = _toward(z, end_z)
        out.append(Point(square, z))
    while z != end_z:
        z = _toward(z, end_z)
        out.append(Point(route[-1], z))
    return tuple(out)


def choice_matters(early: FlightPlan, late: FlightPlan) -> bool:
    """Whether climbing early or late differs in anything the player would
    care about, priced on what they can see: then the Sojourner is asked,
    never given the fallback silently."""

    def seen(p: FlightPlan) -> tuple[object, ...]:
        return (p.status, p.cost_ft, p.end, p.refused, p.landed)

    return seen(early) != seen(late)
