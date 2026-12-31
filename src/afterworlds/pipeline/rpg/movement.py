"""Movement adjudication over mapper queries (issue #211, Movement Rules doc).

Sojourn's rules, not the mapper's: the mapper reports geometry and this module
decides legality, cost and consequences in code, with no model call per
square. Rules meaning comes from the active Rules Package (SRD 5.2.1 in this
repository). Structured facts are read from the package; rules the package
holds only as prose are encoded here, each citing its record, and
``tests/pipeline/rpg/test_movement_rules.py`` fails if either changes.

A route is resolved twice over the same code. The preview walks it over the
player snapshot, so nothing hidden shapes a cost, a warning or a refusal.
Resolution walks it over the truth, with the player snapshot saying what the
mover knew: an unspotted pit ends the move there (a planned jump needs a pit
the mover can see), and a creature the mover couldn't see stops it short.

During an encounter (ADR-015b 15b-48) a move is priced against the movement
left in the mover's active turn (``MoverProfile.spent_ft``) and its spend is
recorded with the Turn; outside one, against its whole movement. Stand-ins
still (issue #211): no Reactions, so Disengage is recorded but changes nothing
yet; a Dash is reported in the outcome but not spent on the coordination
document.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush
from typing import Any

from afterworlds.mapper import coords, heights
from afterworlds.mapper.geometry import chebyshev, edge_between, edge_fact, is_door
from afterworlds.mapper.models import (
    FEET_PER_SQUARE,
    SIZES,
    Area,
    Feature,
    Level,
    MarkExplored,
    MoveToken,
    Pit,
    SetElevation,
    SetFeatureState,
    SetHidden,
    Snapshot,
    SpatialUpdate,
    Square,
    Token,
    door_lines,
    door_sides,
    token_squares,
)
from afterworlds.mapper.updates import footprint_free
from afterworlds.mapper.views import Allowance, party_sight
from afterworlds.models.enums import RollPurpose
from afterworlds.pipeline.rpg.dice import DiceService, RollRequest, request

#: ``(record, component) -> typed facts`` of the active Rules Package.
FactLookup = Callable[[str, str], Sequence[object]]

# -- citations -------------------------------------------------------------

#: Every movement rule and the Rules Package record it comes from
#: (record › component in the accepted oracle).
CITATIONS: dict[str, tuple[str, str]] = {
    "square_size": ("play.combat", "grid"),
    "entering_a_square": ("play.combat", "grid"),
    "corners": ("play.combat", "grid"),
    "creature_size": ("play.combat", "creature_size"),
    "moving_around_creatures": ("play.combat", "moving_around"),
    "ending_in_occupied_space": ("play.combat", "ending_in_occupied_space"),
    "breaking_up_move": ("play.combat", "breaking_up_move"),
    "difficult_terrain_cost": ("glossary.difficult_terrain", "extra_cost"),
    "difficult_spaces": ("glossary.difficult_terrain", "difficult_spaces"),
    "climbing_cost": ("glossary.climbing", "extra_cost"),
    "swimming_cost": ("glossary.swimming", "extra_cost"),
    "crawling_cost": ("glossary.crawling", "extra_cost"),
    "prone_movement": ("glossary.prone", "restricted_movement"),
    "exhaustion_speed": ("glossary.exhaustion", "speed_reduced"),
    "dash": ("glossary.dash", "extra_movement"),
    "dash_special_speed": ("glossary.dash", "special_speed"),
    "speed_switching": ("glossary.speed", "switching"),
    "disengage": ("glossary.disengage", "no_opportunity_attacks"),
    "long_jump": ("glossary.long_jump", "jump_distance"),
    "difficult_landing": ("glossary.long_jump", "difficult_landing"),
    "high_jump": ("glossary.high_jump", "jump_height"),
    "fall_damage": ("glossary.falling", "fall_damage"),
    "prone_on_landing": ("glossary.falling", "prone_on_landing"),
}

#: Rules the package holds only as prose: the qualified prose source and the
#: sentence each rule encodes. A test reads the source and fails if a sentence
#: is gone.
PROSE: dict[str, tuple[str, str]] = {
    "dash_special_speed": (
        "rules-glossary.md",
        "If you have a special speed, such as a Fly Speed or Swim Speed, you can"
        " use that speed instead of your Speed when you take this action. You"
        " choose which speed to use each time you take it.",
    ),
    "square_size": ("playing-the-game.md", "Each square represents 5 feet."),
    "entering_a_square": (
        "playing-the-game.md",
        "It costs 1 square of movement to enter an unoccupied square that's"
        " adjacent to your space (orthogonally or diagonally adjacent).",
    ),
    "corners": (
        "playing-the-game.md",
        "Diagonal movement can't cross the corner of a wall, a large tree, or"
        " another terrain feature that fills its space.",
    ),
    "moving_around_creatures": (
        "playing-the-game.md",
        "Another creature's space is Difficult Terrain for you unless that"
        " creature is Tiny or your ally.",
    ),
    "moving_through_creatures": (
        "playing-the-game.md",
        "During your move, you can pass through the space of an ally, a"
        ' creature that has the Incapacitated condition (see "Rules Glossary"),'
        " a Tiny creature, or a creature that is two sizes larger or smaller"
        " than you.",
    ),
    "difficult_landing": (
        "rules-glossary.md",
        "If you land in Difficult Terrain, you must succeed on a DC 10 Dexterity"
        " (Acrobatics) check or have the Prone condition.",
    ),
    "prone_movement": (
        "rules-glossary.md",
        "_Restricted Movement._ Your only movement options are to crawl or to"
        " spend an amount of movement equal to half your Speed (round down) to"
        " right yourself and thereby end the condition.",
    ),
    "difficult_spaces": (
        "rules-glossary.md",
        "- A narrow opening sized for a creature one size smaller than you",
    ),
    "difficult_spaces_liquid": (
        "rules-glossary.md",
        "- Liquid that's between shin- and waist-deep",
    ),
    "long_jump": (
        "rules-glossary.md",
        "When you make a standing Long Jump, you can leap only half that"
        " distance. Either way, each foot you jump costs a foot of movement.",
    ),
    "high_jump": (
        "rules-glossary.md",
        "you leap into the air a number of feet equal to 3 plus your Strength"
        " modifier (minimum of 0 feet) if you move at least 10 feet on foot"
        " immediately before the jump.",
    ),
}

#: The Owner's house rule (Nov 26): the 2014 squeezing penalty. Its movement
#: half is the Package's own (a narrow opening one size smaller is Difficult
#: Terrain); the combat half is not in the Package.
HOUSE_RULE_SQUEEZING = (
    "House rule (Owner, Nov 26): while squeezing, the creature has Disadvantage"
    " on attack rolls and Dexterity saving throws, and attack rolls against it"
    " have Advantage."
)

# Player-safe refusal reasons: a fixed list, each from player-visible facts.
WALL = "wall in the way"
CORNER = "corner cut"
SOLID = "solid square"
LOCKED = "door locked"
SECOND_DOOR = "second door needs an action"
#: The stop reason of a move a GameMaster creature's readied door stopped
#: (issue #211 M2c): the door shut across the rest of the route.
DOOR_SHUT_PREFIX = "door_shut:"
OCCUPIED_END = "square occupied at the end"
NO_ROOM = "no room to end there"
OVER_BUDGET = "over the movement budget"
OFF_MAP = "off the map"
STALE = "the scene changed since you looked"
NOT_YOURS = "not your character"
TOO_FAR_TO_JUMP = "too far to jump"
TOO_NARROW = "too narrow"
NOT_A_STEP = "not a step"
NOT_AT_START = "the route doesn't start at your character"
THROUGH_CREATURE = "can't move through that creature"
DIFFICULT_LANDING = "can't land a jump in difficult terrain"
ONLY_CRAWLING = "while Prone you can only crawl"
PIT_JUMP = "can't jump from the bottom of a pit"
EFFECT_HELD = "an effect on you changes how you move"
#: Moving through the air is not played yet: a flight begun would have no
#: rule to end it (issue #211, flight).
#: A climb with a balcony over it: it goes round, not through.
THROUGH_FLOOR = "a floor in the way overhead"
IN_THE_AIR = "in the air: a move from here is a flight, with its heights"
REFUSALS = frozenset(
    {
        EFFECT_HELD,
        IN_THE_AIR,
        ONLY_CRAWLING,
        PIT_JUMP,
        THROUGH_CREATURE,
        DIFFICULT_LANDING,
        WALL,
        CORNER,
        SOLID,
        THROUGH_FLOOR,
        LOCKED,
        SECOND_DOOR,
        OCCUPIED_END,
        OVER_BUDGET,
        OFF_MAP,
        STALE,
        NOT_YOURS,
        TOO_FAR_TO_JUMP,
        TOO_NARROW,
        NOT_A_STEP,
        NOT_AT_START,
    }
)


class RulesChanged(Exception):
    """The Rules Package no longer states a movement fact as encoded."""


@dataclass(frozen=True)
class MovementRules:
    """The movement facts read from the active Rules Package."""

    difficult_extra_per_ft: int
    climb_extra_per_ft: int
    swim_extra_per_ft: int
    crawl_extra_per_ft: int
    dash_adds_own_speed: bool
    disengage_avoids_opportunity_attacks: bool
    fall_die: str
    fall_dice_per_ft: int
    fall_max_dice: int
    fall_leaves_prone: bool
    difficult_landing_dc: int
    #: Prose-encoded (see :data:`PROSE`).
    square_ft: int = FEET_PER_SQUARE
    jump_run_up_ft: int = 10
    high_jump_base_ft: int = 3


def lookup_from_index(index: object) -> FactLookup:
    """The runtime lookup over a character's effective authority index."""
    from afterworlds.pipeline.rpg.defense import facts_of

    def lookup(record: str, component: str) -> Sequence[object]:
        return facts_of(index, record, component)  # type: ignore[arg-type]

    return lookup


def _one(lookup: FactLookup, rule: str, family: str) -> Any:
    record, component = CITATIONS[rule]
    facts = [f for f in lookup(record, component) if _family(f) == family]
    if len(facts) != 1:
        raise RulesChanged(f"{record} › {component}: expected one {family} fact")
    return facts[0]


def _family(fact: object) -> str:
    fam = getattr(type(fact), "FAMILY", None)
    return str(fam) if fam is not None else ""


def _attr(fact: object, name: str) -> object:
    value = getattr(fact, name)
    return getattr(value, "value", value)


def _surcharge(lookup: FactLookup, rule: str) -> int:
    fact = _one(lookup, rule, "movement_cost")
    if _attr(fact, "kind") != "per_foot_surcharge" or _attr(fact, "amount") != "feet":
        raise RulesChanged(f"{CITATIONS[rule]}: not a per-foot surcharge")
    feet = fact.feet
    if not isinstance(feet, int):
        raise RulesChanged(f"{CITATIONS[rule]}: no surcharge in feet")
    return feet


def load_rules(lookup: FactLookup) -> MovementRules:
    """Read every structured movement fact; :class:`RulesChanged` when one is
    missing or says something else."""
    dash = _one(lookup, "dash", "movement_allowance")
    if _attr(dash, "basis") != "own_speed":
        raise RulesChanged("glossary.dash › extra_movement: not the mover's own Speed")
    switch = _one(lookup, "speed_switching", "speed_switch_limit")
    if (
        _attr(switch, "accounting") != "subtract_distance_already_moved"
        or _attr(switch, "when_nonpositive") != "forbids_using_the_new_speed"
    ):
        raise RulesChanged("glossary.speed › switching: not the distance moved")
    disengage = _one(lookup, "disengage", "reaction_provocation")
    if _attr(disengage, "reaction") != "opportunity_attack" or disengage.provokes:
        raise RulesChanged("glossary.disengage: still provokes Opportunity Attacks")
    fall = _one(lookup, "fall_damage", "damage")
    dice, per = fall.dice, fall.per
    if dice is None or per is None or fall.maximum_dice is None:
        raise RulesChanged("glossary.falling › fall_damage: not dice per distance")
    if _attr(per, "basis") != "distance_fallen" or _attr(per, "unit") != "foot":
        raise RulesChanged("glossary.falling › fall_damage: not per foot fallen")
    prone = _one(lookup, "prone_on_landing", "condition_effect")
    landing = _one(lookup, "difficult_landing", "ability_check")
    return MovementRules(
        difficult_extra_per_ft=_surcharge(lookup, "difficult_terrain_cost"),
        climb_extra_per_ft=_surcharge(lookup, "climbing_cost"),
        swim_extra_per_ft=_surcharge(lookup, "swimming_cost"),
        crawl_extra_per_ft=_surcharge(lookup, "crawling_cost"),
        dash_adds_own_speed=True,
        disengage_avoids_opportunity_attacks=True,
        fall_die=f"d{str(_attr(dice, 'die')).lstrip('d')}",
        fall_dice_per_ft=int(per.amount),
        fall_max_dice=int(fall.maximum_dice),
        fall_leaves_prone=(
            _attr(prone, "condition") == "prone" and _attr(prone, "effect") == "applies"
        ),
        difficult_landing_dc=int(landing.dc_value),
    )


# -- the mover -------------------------------------------------------------


@dataclass(frozen=True)
class MoverProfile:
    """What adjudication reads about the mover: from the character sheet for
    a Sojourner, from the creature's state for Sojourn's own creatures."""

    token_id: str
    walk_ft: int
    strength: int
    size: str = "medium"
    swim_ft: int = 0
    climb_ft: int = 0
    #: #231 M2: a Fly Speed and whether it hovers. Only :mod:`.flight` reads
    #: them; a walk never flies (``flight.FLIGHT_WAITS`` until Duet's heights).
    fly_ft: int = 0
    hover: bool = False
    #: Prone: crawling is the only movement (``glossary.prone ›
    #: restricted_movement``); righting itself is Sojourn's, not priced here.
    crawling: bool = False
    #: A player-safe reason the move can't be priced (an active effect this
    #: doesn't execute may change Speed); every route is refused with it.
    held: str | None = None
    #: Movement already spent in the mover's active turn of an encounter
    #: (ADR-015b 15b-48): it counts against whichever speed a step uses
    #: (glossary.speed › switching). Dash's extra movement is unchanged.
    spent_ft: int = 0
    #: CRD Issue 15d: whether the move is made in a tracked encounter, as the
    #: Turn read its coordination; ``None`` when none was read. A fall carries
    #: it (:attr:`FallRoll.encounter`).
    encounter: bool | None = None
    #: Issue #211 M2c3: committed movement whose entry lets the mover pass
    #: through the spaces of smaller creatures (Trampling Charge: "Medium or
    #: smaller"), as the largest footprint, in squares, it may pass through
    #: whichever side the token is on; 0 for none (:mod:`.committed`).
    through_footprint: int = 0
    #: Other creatures' tokens, by token id, that are Incapacitated (recorded
    #: or implied, as Unconscious implies it) or at 0 Hit Points: the mover
    #: passes through their space, Difficult Terrain unless an ally, but
    #: can't end there (``play.combat › moving_around``). Filled by the Turn,
    #: which reads every creature's state; the map holds neither fact.
    incapacitated: frozenset[str] = frozenset()
    #: Tokens of the dead: a body is no creature, so the mover passes it and
    #: may end on it, and its space is Difficult Terrain (the Owner's call;
    #: the SRD says nothing of bodies' space).
    dead: frozenset[str] = frozenset()
    #: #231 M2: a Monk's Step of the Wind for Focus doubled its jump distance
    #: for the turn (``bonus_action_package.jump_distance_doubled``): the
    #: Long Jump's reach. The High Jump is a height, not a distance, and is
    #: left as printed (this lane's reading).
    jump_doubled: bool = False
    #: #231 M2 (grapple lane): the token of a creature the mover grapples and
    #: drags (``glossary.grappled › movable``), and the extra feet each foot
    #: of movement costs for it (0 when it is Tiny or two sizes smaller):
    #: :func:`.grapple_moves.dragging` sets both. It follows in the mover's
    #: steps, ending on the square the mover left last.
    dragging: str | None = None
    drag_extra_per_ft: int = 0
    #: #231 M2 (#267): a player-safe reason the Fly Speed can't fly under this
    #: binding (its rules or source not certified): a flight is refused with
    #: it, a walk is not (:func:`.flight.flier`).
    flight_held: str | None = None

    @property
    def strength_mod(self) -> int:
        return (self.strength - 10) // 2

    @property
    def dash_ft(self) -> int:
        """Dash's extra movement: the mover chooses which of its speeds Dash
        uses (``glossary.dash › special_speed``), and the largest is never
        worse for it."""
        return max(self.walk_ft, self.swim_ft, self.climb_ft)


#: A profile that no budget limits, keeping which special speeds it has.
_UNBOUNDED = 10**6


def _roomy(profile: MoverProfile) -> MoverProfile:
    return replace(
        profile,
        walk_ft=_UNBOUNDED,
        swim_ft=_UNBOUNDED if profile.swim_ft else 0,
        climb_ft=_UNBOUNDED if profile.climb_ft else 0,
        fly_ft=_UNBOUNDED if profile.fly_ft else 0,
    )


def profile_from_state(token_id: str, state: object) -> MoverProfile | None:
    """A profile from a ``Dnd5eCharacterState``; ``None`` when it records no
    walking Speed or Strength (the move then can't be priced)."""
    speeds = getattr(state, "speeds", None) or ()
    scores = getattr(state, "ability_scores", None)
    feet = {str(_attr(s, "mode")): int(s.feet) for s in speeds}
    if "walk" not in feet or scores is None:
        return None
    size = getattr(state, "size", None)
    return MoverProfile(
        token_id=token_id,
        walk_ft=feet["walk"],
        strength=int(scores.strength),
        size=str(getattr(size, "value", size)) if size is not None else "medium",
        swim_ft=feet.get("swim", 0),
        climb_ft=feet.get("climb", 0),
        fly_ft=feet.get("fly", 0),
        hover=any(str(_attr(s, "mode")) == "fly" and bool(s.hover) for s in speeds),
    )


def under_conditions(profile: MoverProfile, subject: object) -> MoverProfile | None:
    """*profile* under the conditions *subject* (a Turn subject) has,
    recorded or implied, read through its exact authority: a typed
    ``speed_modification`` sets Speed (``glossary.grappled › speed_0`` and
    four more), Exhaustion's ``scaling`` reduces every Speed by its level
    (the change propagates, ``glossary.speed``), and Prone leaves only
    crawling. ``None`` when the conditions can't be read; :class:`RulesChanged`
    when a condition states a speed rule this doesn't encode."""
    from afterworlds.ingestion.mechanical.representation import (
        ConditionKind,
        ScalingDirection,
        ScalingEffect,
        ScalingFact,
        SpeedChange,
        SpeedModificationFact,
    )
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.conditions import effective

    index = getattr(subject, "index", None)
    if index is None:
        return None
    try:
        found = effective(subject, index)  # type: ignore[arg-type]
    except AdjudicationRefusal:
        return None
    stopped, reduced, crawling = False, 0, False
    for eff in found:
        record = index.record(f"glossary.{eff.condition.value}")
        if record is None:
            return None
        if eff.condition is ConditionKind.PRONE:
            crawling = True
        for component in record.components:
            for ef in component.facts:
                fact = ef.fact
                where = f"{record.semantic_key} › {component.semantic_key}"
                if isinstance(fact, SpeedModificationFact):
                    if not (
                        component.applies_when is None
                        and ef.qualifier is None
                        and fact.change is SpeedChange.SET_TO
                        and fact.feet == 0
                        and fact.mode is None
                        and not fact.can_increase
                    ):
                        raise RulesChanged(f"{where}: not Speed 0 that can't increase")
                    stopped = True
                elif (
                    isinstance(fact, ScalingFact) and fact.effect is ScalingEffect.SPEED
                ):
                    level = eff.instance.level if eff.instance is not None else None
                    if (
                        component.applies_when is not None
                        or fact.direction is not ScalingDirection.DECREASE
                        or fact.amount is None
                        or level is None
                    ):
                        raise RulesChanged(f"{where}: not a per-level reduction")
                    reduced += fact.amount * max(0, level - fact.threshold)
    if stopped:
        return replace(
            profile, walk_ft=0, swim_ft=0, climb_ft=0, fly_ft=0, crawling=crawling
        )
    return replace(
        profile,
        walk_ft=max(0, profile.walk_ft - reduced),
        swim_ft=max(0, profile.swim_ft - reduced),
        climb_ft=max(0, profile.climb_ft - reduced),
        fly_ft=max(0, profile.fly_ft - reduced),
        crawling=crawling,
    )


@dataclass(frozen=True)
class CoarseHop:
    """The end of a move into an area that is still a sketch (issue #211,
    acceptance 8 and 15): after the gridded route, through the recorded way
    *via* into the area's zone *zone*. *crossing* is the square across the
    way's line, which the record does not grid; stepping toward it leaves
    any reach the route's last square is in. A closed way stops the mover at
    it, the way unchanged."""

    via: str
    area: str
    zone: str
    crossing: Square
    #: Whether the way lets the mover through (an open or broken door).
    passable: bool = True


def crossing_ft(
    profile: MoverProfile, rules: MovementRules, fits: str | None = None
) -> int | None:
    """What the step through a coarse hop's way costs: one square on foot,
    crawled at crawling's cost (``glossary.prone › restricted_movement``).
    The record grids nothing past the way, so nothing else is priced but the
    way itself, as a gridded step through it is: a way built for *fits*, one
    size smaller than the mover, is squeezed through as Difficult Terrain;
    one smaller still is too narrow (``None``)."""
    crawl = rules.crawl_extra_per_ft if profile.crawling else 0
    crawl += profile.drag_extra_per_ft  # #231 M2: a drag's surcharge adds too
    if fits is not None:
        gap = SIZES.index(profile.size) - SIZES.index(fits)
        if gap > 1:
            return None
        if gap == 1:
            return rules.square_ft * (1 + rules.difficult_extra_per_ft + crawl)
    return rules.square_ft * (1 + crawl)


def way_fits(snap: Snapshot, via: str) -> str | None:
    """The size the recorded way *via* is built for, if *snap* knows it."""
    way = snap.feature(via)
    return way.fits if way is not None else None


def squeezes_through(profile: MoverProfile, fits: str | None) -> bool:
    """Whether the mover squeezes through a way built for *fits*."""
    return fits is not None and SIZES.index(profile.size) - SIZES.index(fits) == 1


def can_cross(
    profile: MoverProfile,
    rules: MovementRules,
    walked_ft: int,
    *,
    dash: bool,
    fits: str | None = None,
) -> bool:
    """Whether the mover has the movement left, after *walked_ft* of the
    gridded route on top of what it already spent this turn, for the step
    through a coarse hop's way (issue #211), and fits through it (*fits*,
    the size the way is built for, if known). It is taken on foot, so it
    counts against the mover's Speed, plus Dash's extra movement."""
    cost = crossing_ft(profile, rules, fits)
    if cost is None:
        return False
    extra = profile.dash_ft if dash else 0
    return profile.spent_ft + walked_ft + cost <= profile.walk_ft + extra


#: Why a move stops on a route's last square with too little movement left
#: for the step through a coarse hop's way.
OUT_OF_MOVEMENT = "out_of_movement"


def crossing_stop(
    snap: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    hop: CoarseHop,
    walked_ft: int,
    *,
    dash: bool,
    leaving: tuple[Square, int] | None = None,
) -> str | None:
    """Why the mover, after *walked_ft* of the gridded route, could not take
    the step through *hop*'s way as *snap* has the way: shut
    (``way:<label>``), too narrow (``narrow:<label>``), not at the height the
    mover is as it leaves the route's last square (*leaving*, with its feet;
    ``above:<label>``) or too little movement left (:data:`OUT_OF_MOVEMENT`);
    ``None`` when it can (issue #211)."""
    way = snap.feature(hop.via)
    label = way.label if way is not None and way.label else hop.via
    if way is not None and way.state not in (None, "open", "broken"):
        return f"way:{label}"
    fits = way.fits if way is not None else None
    if crossing_ft(profile, rules, fits) is None:
        return f"narrow:{label}"
    mover = snap.token(profile.token_id)
    if leaving is not None and way is not None and mover is not None:
        square, at_ft = leaving
        body = heights.body_ft(mover.footprint)
        if any(
            heights.above_doorway(snap, e, body, at_ft)
            for e in door_lines(way)
            if square in e.sides()
        ):
            return f"above:{label}"
    if not can_cross(profile, rules, walked_ft, dash=dash, fits=fits):
        return OUT_OF_MOVEMENT
    return None


def left_from(
    snap: Snapshot, token_id: str, w: Walk, end: Square
) -> tuple[Square, int]:
    """Where *w* leaves the mover and how high, for :func:`crossing_stop`."""
    if w.steps:
        return end, w.steps[-1].z_ft
    mover = snap.token(token_id)
    return end, (heights.z_of(snap, mover) if mover is not None else None) or 0


@dataclass(frozen=True)
class MoveIntent:
    route: tuple[Square, ...]
    dash: bool = False
    disengage: bool = False
    #: ``drawn`` or ``words``: recorded, never changes the resolution.
    source: str = "drawn"
    #: #231 M2-DSH-01: the Sojourner takes the Dash or Disengage as a Bonus
    #: Action, through a feature that grants it; else each takes the action.
    bonus_action: bool = False
    #: #231 M2: both as one Bonus Action for a Focus Point (Step of the
    #: Wind's paid option, named in the words; never assumed).
    focus_step: bool = False
    #: What the move already carried when this route starts (``Walk.carry``:
    #: doors opened, squares on foot toward a run-up). A paused move's rest
    #: walks on from where it stopped, not from a standstill (issue #211 M2b2).
    carried: tuple[int, int] = (0, 0)
    #: Where the move goes on into an area still sketched (issue #211).
    coarse_hop: CoarseHop | None = None
    #: The surface the mover chose on squares that have more than one (on top
    #: of a balcony, or beneath it), as ``(square, feet)``; on any other it
    #: steps to the one nearest where it stands.
    surfaces: tuple[tuple[Square, int], ...] = ()
    #: #231 M2: a flight (:func:`.flight.flown`): the height at each point of
    #: *route*, which may name a square twice to climb or sink in it. Empty
    #: for a walk.
    z_ft: tuple[int, ...] = ()

    def leg(self, start: int, stop: int | None = None) -> MoveIntent:
        """The intent along *route*[start:stop], a flight's heights with it."""
        return replace(self, route=self.route[start:stop], z_ft=self.z_ft[start:stop])


# -- walking ---------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    square: Square
    cost_ft: int
    cumulative_ft: int
    difficult: bool = False
    squeezing: bool = False
    jump_ft: int = 0
    climb_ft: int = 0
    door_opened: str | None = None
    uses_dash: bool = False
    #: Squares passed over on the way to *square* (a jumped pit), so the
    #: saved move stays a chain of adjacent squares; they cost nothing more.
    through: tuple[Square, ...] = ()
    #: How high the surface it stands on there is.
    z_ft: int = 0


@dataclass(frozen=True)
class Walk:
    steps: tuple[Step, ...]
    refused: str | None = None
    refused_at: Square | None = None
    stopped_by: str | None = None
    stopped_at: Square | None = None
    pit_id: str | None = None
    warnings: tuple[tuple[str, str], ...] = ()
    #: Besides movement spent, what a further step's legality and price
    #: depend on at the end of a full walk: doors opened, and squares moved
    #: on foot toward a run-up (capped where it stops mattering). The allowance's
    #: search keys on it, so a route that keeps more of either survives.
    carry: tuple[int, ...] = ()
    #: The move was stopped because the cost of creatures passed through
    #: unseen used up its movement (a Dash may still carry it further).
    spent_unseen: bool = False
    #: A flight's: hidden pits found under its landing (R6), never fallen
    #: into.
    revealed: tuple[str, ...] = ()

    @property
    def cost_ft(self) -> int:
        return self.steps[-1].cumulative_ft if self.steps else 0


def _blocked(snap: Snapshot, square: Square, z_ft: int, body: int) -> bool:
    """Whether a thing at *square* is in the way of a creature *body* feet
    high standing at *z_ft*: one overhead is not."""
    return heights.thing_blocking(snap, square, (z_ft, z_ft + body)) is not None


def _overhead(snap: Snapshot, squares: Iterable[Square], z_ft: int, body: int) -> bool:
    """Whether a thing held up over any of *squares* is known to be in the way
    of a creature *body* feet high standing at *z_ft*."""
    return any(
        f.blocks_step
        and f.bottom_ft is not None
        and s in f.squares
        and heights.in_the_way(snap, f, s, (z_ft, z_ft + body))
        for f in snap.features
        for s in squares
    )


def _fits_on(snap: Snapshot, a: Square, b: Square) -> str | None:
    """The size a step's narrowest opening is built for, if any."""
    fits = [f.fits for f in snap.features if f.fits and b in f.squares]
    if a[0] == b[0] or a[1] == b[1]:
        door = snap.door_at(edge_between(a, b))
        if door is not None and door.fits:
            fits.append(door.fits)
    known = [s for s in fits if s is not None]
    return min(known, key=SIZES.index) if known else None


def _corner_cut(
    snap: Snapshot, a: Square, b: Square, z_ft: int, body: int, from_ft: int
) -> bool:
    n1, n2 = (b[0], a[1]), (a[0], b[1])
    lines = (
        edge_between(a, n1),
        edge_between(a, n2),
        edge_between(n1, b),
        edge_between(n2, b),
    )
    if any(
        (edge_fact(snap, e).wall or snap.door_at(e) is not None)
        and not heights.passes_over(snap, e, from_ft, z_ft)
        for e in lines
    ):
        return True
    # Past a thing at either height, and at any between them.
    span = (min(from_ft, z_ft), max(from_ft, z_ft) + body)
    return any(
        snap.char(n) in "# " or heights.thing_blocking(snap, n, span) is not None
        for n in (n1, n2)
    )


def walk(
    truth: Snapshot,
    known: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    intent: MoveIntent,
    *,
    check_end: bool = True,
    try_plain: bool = True,
    cross_dash: bool | None = None,
) -> Walk:
    """Walk *intent* over *truth*, with *known* saying what the mover knows.

    The preview passes the player snapshot as both; resolution passes the
    truth and the player snapshot. Without *check_end*, the last square
    isn't checked as a place to end (the allowance probes routes on).
    Without *try_plain*, a Dash intent is priced with Dash throughout
    rather than first without it (the allowance's Dash search).

    A route that goes on through a coarse hop's way the mover can take, as
    far as it knows, doesn't end on its last square: that square is passed
    like any other, so an ally may hold it (issue #211). Whoever crosses
    keeps a legal place to stop if the truth then won't let it through.
    *cross_dash* is the Dash that step is priced with (the intent's own).
    An intent with heights is a flight (:func:`.flight.flown`)."""
    if intent.z_ft:
        from afterworlds.pipeline.rpg.flight import flown

        return flown(truth, known, profile, rules, intent)
    mover = truth.token(profile.token_id)
    route = intent.route
    if mover is None or mover.square is None:
        return Walk(steps=(), refused=NOT_YOURS)
    if route[0] != mover.square:
        return Walk(steps=(), refused=NOT_AT_START, refused_at=route[0])
    if profile.held is not None:
        return Walk(steps=(), refused=profile.held, refused_at=route[0])
    standing = known.token(profile.token_id) or mover
    if heights.is_aloft(known, standing):
        return Walk(steps=(), refused=IN_THE_AIR, refused_at=route[0])
    if intent.dash and try_plain:
        # A route that fits without Dash is moved without it, so no step is
        # said to use Dash where it needn't (the cheapest speed may need it).
        plain = walk(
            truth,
            known,
            profile,
            rules,
            replace(intent, dash=False),
            check_end=check_end,
            cross_dash=True if cross_dash is None else cross_dash,
        )
        if plain.refused != OVER_BUDGET and not plain.spent_unseen:
            return plain
    # Movement spent so far counts against the speed each step uses, and
    # Dash adds the same extra movement to each (glossary.speed › switching).
    extra = profile.dash_ft if intent.dash else 0
    spent = profile.spent_ft
    steps: list[Step] = []
    warnings: list[tuple[str, str]] = []
    total = 0
    doors_opened, carried_on_foot = intent.carried
    i = 0
    # Squares moved on foot immediately before the next step, for a run-up
    # (glossary.high_jump, glossary.long_jump: "on foot immediately before
    # the jump"). A swim, a climb or a jump is not on foot, so each ends it.
    on_foot = carried_on_foot
    # A mover standing in a pit (after a fall) is at its bottom: its squares
    # are walked as its floor, and the step out climbs or jumps its depth
    # (glossary.climbing, glossary.high_jump). Once out, a pit is a pit again.
    in_pit = known.pit_at(route[0])
    if not heights.over_pit(known, route[0], heights.z_of(known, standing) or 0):
        in_pit = None  # on a level that crosses it
    body = heights.body_ft(mover.footprint)
    chosen = dict(intent.surfaces)
    #: The surface the mover stands on where the walk has got to.
    here_ft = heights.z_of(known, standing) or 0

    def surface(square: Square) -> int | None:
        """The surface the mover steps onto at *square* from where it is:
        the one it chose there, or the nearest; ``None`` when it chose one
        that isn't there or hasn't the height."""
        squares = [s for s in cover(square) if known.on_map(s)]
        if square not in chosen:
            z = heights.footing(known, squares, here_ft, body)
        else:
            z = chosen[square]
            if z not in heights.footholds(known, squares):
                return None
        return z if heights.room_to_stand(known, squares, z, body) else None

    def pit_to_jump(square: Square) -> Pit | None:
        """The known pit at *square*, unless the walk crosses it on a level."""
        pit = known.pit_at(square)
        if pit is None:
            return None
        squares = [s for s in cover(square) if known.on_map(s)]
        on = heights.bridge_ft(
            known, square, squares, here_ft, body, chosen.get(square)
        )
        return pit if on is None else None

    def refuse(reason: str, at: Square) -> Walk:
        return Walk(
            steps=tuple(steps), refused=reason, refused_at=at, warnings=tuple(warnings)
        )

    def cross(a: Square, b: Square, z: int) -> tuple[str | None, str | None]:
        """``(refusal, closed door opened)`` for one step from *a* to *b*,
        from where the mover is to height *z* there: the geometry the record
        itself checks, judged on what is known."""
        nonlocal doors_opened
        if chebyshev(a, b) != 1:
            return NOT_A_STEP, None
        if not known.on_map(b):
            return OFF_MAP, None
        if known.char(b) in "# " or _blocked(known, b, z, body):
            return SOLID, None
        if len(cover(b)) > 1 and _overhead(known, cover(b), z, body):
            return SOLID, None
        if heights.through_level(known, cover(a), here_ft, cover(b), z):
            return THROUGH_FLOOR, None
        if a[0] != b[0] and a[1] != b[1]:
            cut = _corner_cut(known, a, b, z, body, here_ft)
            return (CORNER if cut else None), None
        edge = edge_between(a, b)
        if heights.passes_over(known, edge, here_ft, z):
            return None, None
        if heights.above_doorway(known, edge, body, here_ft, z):
            return WALL, None
        fact = edge_fact(known, edge)
        door = fact.door if fact.door is not None and not fact.door.hidden else None
        if door is None:
            return (WALL if fact.wall else None), None
        if door.state == "locked":
            return LOCKED, None
        if door.state != "closed":
            return None, None
        if doors_opened:
            return SECOND_DOOR, None
        doors_opened += 1
        return None, door.feature_id

    def cover(square: Square) -> set[Square]:
        """The squares the mover's whole footprint takes at *square*."""
        assert mover is not None  # noqa: S101 — checked above
        return set(token_squares(mover.model_copy(update={"square": square})))

    def room(a: Square, b: Square) -> bool:
        """Whether the mover's whole footprint fits at *b*, judged on what is
        known; a squeeze through an opening narrower than the mover is the
        house rule's to price, so it passes here (the end still needs room)."""
        here = cover(b)
        if len(here) == 1:
            return True  # the step itself was checked square by square
        if all(known.on_map(sq) and known.char(sq) not in "# " for sq in here):
            return True
        return _enter_cost(known, profile, rules, b, a)[2] is not False

    def unseen_at(square: Square, z: int) -> list[Token]:
        return [
            t
            for t in _others_at(truth, profile, square, z)
            if known.token(t.token_id) is None
        ]

    def stop_for(creature: Token) -> Walk:
        """An unseen creature ends the move before it."""
        return stop_short(f"creature:{creature.token_id}")

    def stop_short(stopped_by: str) -> Walk:
        """A hidden thing ends the move before it, on the last square passed
        where the mover fits: passing an ally is fine, ending on one is not,
        and the record refuses it."""
        assert mover is not None  # noqa: S101 — checked above
        kept = list(steps)
        while kept and footprint_free(
            truth, mover, kept[-1].square, sharing=profile.dead, z_ft=kept[-1].z_ft
        ):
            kept.pop()
        return Walk(
            steps=tuple(kept),
            stopped_by=stopped_by,
            stopped_at=kept[-1].square if kept else route[0],
            warnings=tuple(warnings),
        )

    # Feet added to the move by creatures passed through unseen, and the
    # first of them: when that cost uses up the movement the known route
    # fitted in, the move is stopped there, never refused (a hidden thing
    # stops a move; it never refuses it).
    surcharge = 0
    surcharged_by: Token | None = None

    def spent_short() -> Walk:
        assert surcharged_by is not None  # noqa: S101 — set with surcharge
        out = stop_for(surcharged_by)
        return replace(out, spent_unseen=True)

    def fits_at(square: Square, z: int) -> bool:
        """Whether the mover fits in the pit it falls into from *z* ft up."""
        assert mover is not None  # noqa: S101 — checked above
        lands = _fallen_ft(truth, mover, square, z)
        return (
            footprint_free(truth, mover, square, sharing=profile.dead, z_ft=lands)
            is None
        )

    def hidden_pit_at(square: Square, z: int) -> Pit | None:
        pit = truth.pit_at(square)
        if pit is None or known.pit_at(square) is not None:
            return None
        return pit if heights.over_pit(truth, square, z) else None

    while i + 1 < len(route):
        a, b = route[i], route[i + 1]
        if chebyshev(a, b) != 1:
            return refuse(NOT_A_STEP, b)
        if not known.on_map(b):
            return refuse(OFF_MAP, b)
        # Over a pit not yet in, the step is taken from where the mover is.
        on_floor = in_pit is not None and b in in_pit.squares
        open_pit = None if on_floor else pit_to_jump(b)
        jumps = open_pit is not None
        stands = here_ft if jumps else surface(b)
        if stands is None:
            return refuse(NO_ROOM, b)
        refusal, door_opened = cross(a, b, stands)
        if refusal is not None:
            return refuse(refusal, b)
        if open_pit is None and not room(a, b):
            # A footprint can't pass through rock, so wherever the move is
            # cut short the record can hold the mover there.
            return refuse(NO_ROOM, b)
        # Ending on a creature is the end check's to refuse.
        mid = i + 2 < len(route)
        if open_pit is None and mid and not _passable(known, profile, b, stands):
            return refuse(THROUGH_CREATURE, b)

        # Hidden facts end the move; they never refuse it. A creature the
        # entry's terms let the mover through is entered, not run into.
        if truth is not known:
            unseen = [
                t
                for t in unseen_at(b, stands)
                if t.footprint > profile.through_footprint
                and not _passed_freely(profile, t)
            ]
            if unseen:
                return stop_for(unseen[0])
            hidden_pit = hidden_pit_at(b, stands)
            if hidden_pit is not None and not fits_at(b, stands):
                # Another creature shares the space, which the record can't
                # hold the mover in: the pit is found there, before the
                # mover steps in, and the move ends where it last fitted.
                return stop_short(f"pit:{hidden_pit.pit_id}")
            if hidden_pit is not None:
                cost = rules.square_ft
                total += cost
                steps.append(
                    Step(
                        square=b,
                        cost_ft=cost,
                        cumulative_ft=total,
                        door_opened=door_opened,
                        z_ft=stands,
                    )
                )
                return Walk(
                    steps=tuple(steps),
                    stopped_by=f"pit:{hidden_pit.pit_id}",
                    stopped_at=b,
                    pit_id=hidden_pit.pit_id,
                    warnings=tuple(warnings),
                )

        # A visible pit: a planned Long Jump over every pit square in a row.
        pit = open_pit
        if pit is not None and profile.crawling:
            return refuse(ONLY_CRAWLING, b)
        if pit is not None and in_pit is not None:
            return refuse(PIT_JUMP, b)
        if pit is not None:
            j = i + 1
            while j < len(route) and pit_to_jump(route[j]) is not None:
                j += 1
            if j >= len(route):
                return refuse(TOO_FAR_TO_JUMP, a)
            # Every step of the jump crosses the same geometry as a walk, so
            # a wall or a door between the pit squares or at the landing
            # counts too (the record refuses any it would not save): as high
            # as the take-off, and into the landing down or up to it.
            landing = route[j]
            lands = surface(landing)
            for k in range(i + 1, j):
                into = lands if k + 1 == j and lands is not None else here_ft
                refusal, opened = cross(route[k], route[k + 1], into)
                if refusal is not None:
                    return refuse(refusal, route[k + 1])
                door_opened = door_opened or opened
            over = route[i + 1 : j]
            for s in over:
                way = [q for q in cover(s) if known.on_map(q)]
                if not heights.room_to_stand(known, way, here_ft, body):
                    return refuse(NO_ROOM, s)
            if not all(_passable(known, profile, s, here_ft) for s in over):
                return refuse(THROUGH_CREATURE, over[0])
            jump_ft = (j - i - 1) * rules.square_ft
            running = on_foot * rules.square_ft >= rules.jump_run_up_ft
            reach = profile.strength if running else profile.strength // 2
            reach *= 2 if profile.jump_doubled else 1
            if jump_ft > reach:
                return refuse(TOO_FAR_TO_JUMP, a)
            if lands is None or not room(route[j - 1], landing):
                return refuse(NO_ROOM, landing)
            if abs(lands - here_ft) > rules.square_ft:
                return refuse(TOO_FAR_TO_JUMP, landing)  # across, not up
            enter, rough, squeeze = _enter_cost(
                known, profile, rules, landing, route[j - 1], z_ft=lands
            )
            if squeeze is None:
                return refuse(TOO_NARROW, landing)
            if rough:
                # glossary.long_jump › difficult_landing: a DC 10 Dexterity
                # (Acrobatics) check or Prone. The check is held in the
                # capability roster with the effect it carries, so the
                # landing is refused rather than delivered without it.
                return refuse(DIFFICULT_LANDING, landing)
            if truth is not known:
                # Something unseen holds the landing, or is in the air on the
                # way: the mover stops before the take-off, as before any
                # unseen creature.
                met = [t for s in over for t in unseen_at(s, here_ft)]
                met += unseen_at(landing, lands)
                if met:
                    return stop_for(met[0])
            landed_in = hidden_pit_at(landing, lands) if truth is not known else None
            if landed_in is not None and not fits_at(landing, lands):
                return stop_short(f"pit:{landed_in.pit_id}")
            cost = jump_ft + enter
            total += cost
            if spent + total > profile.walk_ft + extra:
                if surcharge:
                    return spent_short()
                return refuse(OVER_BUDGET, landing)
            steps.append(
                Step(
                    square=landing,
                    cost_ft=cost,
                    cumulative_ft=total,
                    jump_ft=jump_ft,
                    door_opened=door_opened,
                    uses_dash=spent + total > profile.walk_ft,
                    through=over,
                    z_ft=lands,
                )
            )
            here_ft = lands
            if landed_in is not None:
                return Walk(
                    steps=tuple(steps),
                    stopped_by=f"pit:{landed_in.pit_id}",
                    stopped_at=landing,
                    pit_id=landed_in.pit_id,
                    warnings=tuple(warnings),
                )
            on_foot = 0
            i = j
            continue

        # A creature the entry's terms let the mover through unseen still
        # holds its space: the step is priced with it there, as it would be
        # if the mover knew of it (play.combat › moving_around).
        priced = known
        passed: list[Token] = []
        if truth is not known:
            passed = unseen_at(b, stands)
            if passed:
                priced = known.model_copy(update={"tokens": (*known.tokens, *passed)})
        cost, difficult, squeezing = _enter_cost(
            priced, profile, rules, b, a, swim_speed=False, z_ft=stands
        )
        added = 0
        if passed:
            added = (
                cost
                - _enter_cost(
                    known, profile, rules, b, a, swim_speed=False, z_ft=stands
                )[0]
            )
        if squeezing is None:
            return refuse(TOO_NARROW, b)
        water = known.char(b) == "="
        climb_ft = 0
        jumped_up = 0
        rise = stands - here_ft
        if profile.crawling and (abs(rise) > 1 or water):
            # Prone: crawling only, so no jump, climb or swim.
            return refuse(ONLY_CRAWLING, b)
        if abs(rise) > 1:
            running = on_foot * rules.square_ft >= rules.jump_run_up_ft
            high = max(0, rules.high_jump_base_ft + profile.strength_mod)
            high = high if running else high // 2
            if rise > 0 and rise <= high:
                jumped_up = rise
            else:
                climb_ft = abs(rise)
        # ``(cost, speed)`` for each speed the step can be moved with: its
        # Speed pays the swimming and climbing surcharges, a Swim or Climb
        # Speed waives its own. Movement already spent counts against
        # whichever is used (glossary.speed › switching), so the cheapest
        # one that still fits leaves the most for the rest of the move.
        # Climbing costs 1 extra foot, 2 in Difficult Terrain; a Climb Speed
        # waives only the climbing foot (glossary.climbing,
        # glossary.difficult_terrain).
        terrain_ft = rules.difficult_extra_per_ft if difficult else 0
        climbing = climb_ft * (1 + rules.climb_extra_per_ft + terrain_ft)
        options = [(cost + jumped_up + climbing, profile.walk_ft)]
        if water and profile.swim_ft:
            swim, _, _ = _enter_cost(
                priced, profile, rules, b, a, swim_speed=True, z_ft=stands
            )
            options.append((swim + jumped_up + climbing, profile.swim_ft))
        if climb_ft and profile.climb_ft:
            options.append((cost + climb_ft * (1 + terrain_ft), profile.climb_ft))
        fitting = [(c, s) for c, s in options if spent + total + c <= s + extra]
        if added > 0 and surcharged_by is None:
            surcharged_by = passed[0]
        if not fitting and (surcharge or added > 0):
            return spent_short()
        if not fitting:
            return refuse(OVER_BUDGET, b)
        surcharge += added
        cost, speed = min(fitting)
        total += cost
        if difficult:
            warnings.append((coords.label(b), "difficult terrain"))
        steps.append(
            Step(
                square=b,
                cost_ft=cost,
                cumulative_ft=total,
                difficult=difficult,
                squeezing=squeezing,
                climb_ft=climb_ft,
                door_opened=door_opened,
                uses_dash=spent + total > speed,
                z_ft=stands,
            )
        )
        here_ft = stands
        on_foot = 0 if water or climb_ft or jumped_up else on_foot + 1
        if not on_floor or not heights.over_pit(known, b, stands):
            in_pit = None
        i += 1

    end = route[-1]
    hop = intent.coarse_hop
    # Through a way it can take, the route's last square is passed, not
    # ended on (play.combat › moving_around): judged on what is known, and
    # on the route as known, so a hidden thing never turns it into a refusal.
    goes_on = (
        hop is not None
        and hop.passable
        and len(route) > 1
        and _passable(known, profile, end, here_ft)
        and crossing_stop(
            known,
            profile,
            rules,
            hop,
            total - surcharge,
            dash=intent.dash if cross_dash is None else cross_dash,
            leaving=(end, here_ft),
        )
        is None
    )
    if len(route) > 1 and check_end:
        # The whole footprint has to fit where the move ends, as the record
        # checks: judged on what is known, so a refusal reveals nothing.
        here = cover(end)
        if any(not known.on_map(sq) or known.char(sq) in "# " for sq in here):
            steps.pop()
            return refuse(NO_ROOM, end)
        if not goes_on and not _can_end(known, profile, end, here_ft):
            steps.pop()
            return refuse(OCCUPIED_END, end)
        held = [t for t in unseen_at(end, here_ft) if not _a_body(profile, t)]
        if not goes_on and truth is not known and held:
            # Passing through an unseen creature is the entry's to allow;
            # ending in its space is not: the move ends where it last fitted.
            # A body holds no space, so the move may end on it.
            return stop_for(held[0])
    run_up = -(-rules.jump_run_up_ft // rules.square_ft)
    return Walk(
        steps=tuple(steps),
        warnings=tuple(warnings),
        carry=(doors_opened, min(on_foot, run_up)),
    )


def _can_end(
    snap: Snapshot, profile: MoverProfile, square: Square, z_ft: int | None = None
) -> bool:
    """Whether the mover's whole footprint fits at *square*, standing at
    *z_ft*, with no other creature in its space (``play.combat ›
    ending_in_occupied_space``)."""
    mover = snap.token(profile.token_id)
    here = (
        set(token_squares(mover.model_copy(update={"square": square})))
        if mover is not None
        else {square}
    )
    if any(not snap.on_map(sq) or snap.char(sq) in "# " for sq in here):
        return False
    others = _others_at(snap, profile, square, z_ft)
    return not [t for t in others if not _a_body(profile, t)]


def _a_body(profile: MoverProfile, token: Token) -> bool:
    """Whether *token* is a dead creature's body to *profile*'s mover."""
    return token.token_id in profile.dead


def _passed_freely(profile: MoverProfile, token: Token) -> bool:
    """Whether the mover may pass *token* whatever their sizes or sides: a
    body, or an Incapacitated creature (``play.combat › moving_around``)."""
    return token.token_id in profile.dead or token.token_id in profile.incapacitated


#: The size a token's footprint fixes: one square holds a Tiny, Small or
#: Medium creature alike, so it fixes none (play.combat › creature_size).
_FOOTPRINT_SIZE = {2: "large", 3: "huge", 4: "gargantuan"}


def _others_at(
    snap: Snapshot, profile: MoverProfile, square: Square, z_ft: int | None = None
) -> list[Token]:
    """The other tokens whose space the mover's overlaps at *square*,
    standing at *z_ft* (by default the surface nearest where it stands): one
    above or beneath it is passed freely."""
    mover = snap.token(profile.token_id)
    if mover is None:
        return [
            t
            for t in snap.tokens
            if t.token_id != profile.token_id and square in token_squares(t)
        ]
    mine = set(token_squares(mover.model_copy(update={"square": square})))
    if not any(
        t.token_id != mover.token_id and mine.intersection(token_squares(t))
        for t in snap.tokens
    ):
        return []
    if z_ft is None:
        placed = heights.walked_to(snap, mover, (square,))
    else:
        placed = heights.at_height(snap, mover, square, z_ft)
    return heights.sharing_space(snap, placed)


def _passable(
    snap: Snapshot, profile: MoverProfile, square: Square, z_ft: int | None = None
) -> bool:
    """Whether the mover may pass through every creature its footprint
    overlaps at *square* (``play.combat › moving_around``): an ally, an
    Incapacitated creature, a dead one's body, or a creature two sizes larger
    or smaller. A Tiny creature passes too, but no size below Medium is read
    here, so it is refused rather than guessed."""
    mover = snap.token(profile.token_id)
    for t in _others_at(snap, profile, square, z_ft):
        if mover is not None and t.side == mover.side:
            continue
        if _passed_freely(profile, t):
            continue
        if t.footprint <= profile.through_footprint:
            continue  # the entry's terms let it through (issue #211 M2c3)
        size = _FOOTPRINT_SIZE.get(t.footprint)
        if size is None or profile.size not in SIZES:
            return False
        if abs(SIZES.index(size) - SIZES.index(profile.size)) < 2:
            return False
    return True


def _enter_cost(
    snap: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    square: Square,
    came_from: Square,
    *,
    swim_speed: bool | None = None,
    z_ft: int | None = None,
) -> tuple[int, bool, bool | None]:
    """``(feet, difficult, squeezing)``; squeezing ``None`` means the opening
    is closed to the mover (more than one size smaller). *swim_speed* says
    whether water is swum with a Swim Speed (no surcharge); by default,
    whenever the mover has one."""
    base = rules.square_ft
    ch = snap.char(square)
    difficult = ch in ",~"
    mover = snap.token(profile.token_id)
    for t in _others_at(snap, profile, square, z_ft):
        ally = mover is not None and t.side == mover.side
        if not ally or _a_body(profile, t):
            difficult = True
    squeezing = False
    fits = _fits_on(snap, came_from, square)
    if fits is not None:
        gap = SIZES.index(profile.size) - SIZES.index(fits)
        if gap > 1:
            return base, difficult, None
        if gap == 1:
            squeezing = True
            difficult = True
    crawl = rules.crawl_extra_per_ft if profile.crawling else 0
    crawl += profile.drag_extra_per_ft  # #231 M2: a drag's surcharge adds too
    if ch == "=":
        # Swimming costs 1 extra foot, 2 in Difficult Terrain; a Swim Speed
        # waives only the swimming foot (glossary.swimming,
        # glossary.difficult_terrain).
        waived = bool(profile.swim_ft) if swim_speed is None else swim_speed
        extra = 0 if waived else rules.swim_extra_per_ft
        rough = rules.difficult_extra_per_ft if difficult else 0
        return base * (1 + extra + rough + crawl), difficult, squeezing
    if difficult:
        return base * (1 + rules.difficult_extra_per_ft + crawl), True, squeezing
    return base * (1 + crawl), False, squeezing


def squeeze_effects(squeezing: bool) -> tuple[tuple[str, str], ...]:
    """The house rule's combat half, for the dice rails to apply."""
    if not squeezing:
        return ()
    return (
        ("attack_rolls", "disadvantage"),
        ("dexterity_saving_throws", "disadvantage"),
        ("attacks_against", "advantage"),
    )


# -- preview and allowance -------------------------------------------------


@dataclass(frozen=True)
class Preview:
    cost_ft: int
    refused: str | None
    refused_at: str | None
    warnings: tuple[tuple[str, str], ...]
    uses_dash: bool


def preview(
    player: Snapshot, profile: MoverProfile, rules: MovementRules, intent: MoveIntent
) -> Preview:
    """The player-safe preview: walked over the player snapshot only."""
    w = walk(player, player, profile, rules, intent)
    return Preview(
        cost_ft=w.cost_ft,
        refused=w.refused,
        refused_at=coords.label(w.refused_at) if w.refused_at is not None else None,
        warnings=w.warnings,
        uses_dash=any(s.uses_dash for s in w.steps),
    )


def allowance(
    player: Snapshot, profile: MoverProfile, rules: MovementRules
) -> Allowance:
    """The squares the mover can reach this turn and their cost, with Dash,
    from player-visible facts (the view's movement allowance)."""
    mover = player.token(profile.token_id)
    out = Allowance(
        token_id=profile.token_id,
        speed_ft=max(0, profile.walk_ft - profile.spent_ft),
        dash_ft=profile.dash_ft,
    )
    if mover is None or mover.square is None or profile.held is not None:
        return out
    best = _reachable(player, profile, rules, mover.square)
    ends = {
        s: (c, dash)
        for s, (c, _, end, dash) in best.items()
        if end and s != mover.square
    }
    costs = {coords.label(s): c for s, (c, _) in ends.items()}
    warnings: dict[str, str] = {}
    for s, (_, dash) in ends.items():
        if dash:
            warnings[coords.label(s)] = "uses your Dash"
    routes = {coords.label(s): tuple(coords.label(q) for q in best[s][1]) for s in ends}
    return replace(out, costs=costs, warnings=warnings, routes=routes)


_NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _reachable(
    snap: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    start: Square,
    surfaces: tuple[tuple[Square, int], ...] = (),
) -> dict[Square, tuple[int, tuple[Square, ...], bool, bool]]:
    """Cheapest ``(cost, route, can_end_there, uses_dash)`` to each square
    the mover can reach, with Dash where it must, priced as the walk prices
    it; single steps only (jumps are planned by drawing over the pit).

    Two searches, each priced one way throughout so its costs add up the way
    the walk's do: without Dash, then with it. A square the first reaches
    needs no Dash, and reports that way even where Dash would be cheaper."""
    plain = _search(snap, profile, rules, start, dash=False, surfaces=surfaces)
    dashed = _search(snap, profile, rules, start, dash=True, surfaces=surfaces)
    out = {sq: (*v, False) for sq, v in plain.items()}
    for sq, v in dashed.items():
        if sq not in out or (v[2] and not out[sq][2]):
            out[sq] = (*v, True)
    return out


def _search(
    snap: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    start: Square,
    *,
    dash: bool,
    surfaces: tuple[tuple[Square, int], ...] = (),
) -> dict[Square, tuple[int, tuple[Square, ...], bool]]:
    """Cheapest ``(cost, route, can_end_there)`` to each square, every route
    priced with Dash or without it throughout. Ties prefer fewer diagonal
    steps, then the earlier neighbour order.

    A way is kept per square, how high the walker stands there, and what the
    walk carries past movement (``Walk.carry``): with those the same, every
    limit is on movement already spent, so the cheaper way leaves the most
    for any step after it. Of a square's heights, one the mover can end at is
    given first."""
    State = tuple[Square, tuple[int, ...]]
    origin: State = (start, ())
    # A mover in a pit walks its floor; any other pit square is a jump,
    # which is planned by drawing over the pit, not searched.
    start_pit = snap.pit_at(start)
    floor = frozenset(start_pit.squares) if start_pit is not None else frozenset()

    def closed(route: tuple[Square, ...], nxt: Square) -> bool:
        if nxt in route:
            return True
        if snap.pit_at(nxt) is None or heights.levels_at(snap, nxt):
            return False  # a level may cross the pit: the walk says
        return nxt not in floor or not floor.issuperset(route)

    best: dict[State, tuple[int, tuple[Square, ...], bool]] = {
        origin: (0, (start,), True)
    }
    heap: list[tuple[int, int, tuple[Square, ...], tuple[int, ...]]] = [
        (0, 0, (start,), ())
    ]
    while heap:
        cost, diag, route, carry = heappop(heap)
        here = route[-1]
        if best[(here, carry)][0] < cost:
            continue
        for dc, dr in _NEIGHBOURS:
            nxt = (here[0] + dc, here[1] + dr)
            if closed(route, nxt):
                continue
            step = _step_cost(
                snap, profile, rules, route, nxt, dash=dash, surfaces=surfaces
            )
            if step is None:
                continue
            total, end, after = step
            prior = best.get((nxt, after))
            if prior is None or total < prior[0]:
                best[(nxt, after)] = (total, (*route, nxt), end)
                nd = diag + (1 if dc and dr else 0)
                heappush(heap, (total, nd, (*route, nxt), after))
    out: dict[Square, tuple[int, tuple[Square, ...], bool]] = {}
    for (square, _), v in sorted(best.items(), key=lambda kv: (not kv[1][2], kv[1][0])):
        out.setdefault(square, v)
    return out


def _step_cost(
    snap: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    route: tuple[Square, ...],
    nxt: Square,
    *,
    dash: bool,
    surfaces: tuple[tuple[Square, int], ...] = (),
) -> tuple[int, bool, tuple[int, ...]] | None:
    """``(cost of the whole route, can_end_there, carry)``, the carry with how
    high the route ends, once *route* is
    extended by one step, priced with or without Dash throughout; ``None``
    if the step is refused or out of reach. The walk's own total is used,
    never a sum of step prices from different walks."""
    probe = MoveIntent(route=(*route, nxt), dash=dash, surfaces=surfaces)
    shifted = _with_mover_at(snap, profile.token_id, route[0])
    w = walk(shifted, shifted, profile, rules, probe, check_end=False, try_plain=False)
    if w.refused is not None or len(w.steps) != len(route):
        return None
    z_ft = w.steps[-1].z_ft
    if _can_end(shifted, profile, nxt, z_ft):
        return w.cost_ft, True, (*w.carry, z_ft)
    if not _passable(shifted, profile, nxt, z_ft):
        return None
    return w.cost_ft, False, (*w.carry, z_ft)


def _with_mover_at(
    snap: Snapshot,
    token_id: str,
    square: Square,
    route: tuple[Square, ...] = (),
    surfaces: tuple[tuple[Square, int], ...] = (),
) -> Snapshot:
    """*snap* with the mover on *square*, as high as walking *route* there
    leaves it."""
    token = snap.token(token_id)
    if token is None or token.square == square:
        return snap
    way = route if route and route[-1] == square else (square,)
    z = heights.crossing_heights(snap, token, way, dict(surfaces))[-1]
    moved = heights.at_height(snap, token, square, z)
    return snap.model_copy(
        update={
            "tokens": tuple(moved if t.token_id == token_id else t for t in snap.tokens)
        }
    )


# -- routes from words -----------------------------------------------------

# A waypoint is a place named straight after "via", "through", "by way of"
# or "past", with or without "the" between.
_VIA = re.compile(r"\b(?:via|through|by way of|past)(?:\s+the)?\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class WordsRoute:
    route: tuple[Square, ...]
    destination: str
    waypoints: tuple[str, ...]
    dash: bool
    disengage: bool
    #: The area named as the destination when it is still a sketch (coarse):
    #: *route* then ends where the waypoints leave the mover, and Sojourn
    #: refines the area or falls back to coarse facts (issue #211,
    #: acceptance 8 and 15).
    area: str | None = None
    #: Features named as waypoints, by id: a way into *area* named in the
    #: words ("via the mill door") is the way the move takes, not one picked
    #: among the area's known ways (issue #211, Codex round 12).
    ways: tuple[str, ...] = ()
    #: #231 M2-DSH-01: the words take the Dash or Disengage as a Bonus Action.
    bonus_action: bool = False
    #: #231 M2: the words spend a Focus Point on Step of the Wind.
    focus_step: bool = False
    #: As :attr:`MoveIntent.surfaces`, when the words say on top of or
    #: beneath something raised.
    surfaces: tuple[tuple[Square, int], ...] = ()


#: What the words before a balcony say of which side of it is meant.
_ONTO = re.compile(
    r"\b(?:onto|on to|up to|atop|on top of|climb(?:s|ing)?|mounts?)(?:\s+the)?\s*$"
)
_BENEATH = re.compile(r"\b(?:under|underneath|beneath|below)(?:\s+the)?\s*$")


def _onto_or_beneath(
    lowered: str, player: Snapshot, mover: Token, origin: Square
) -> tuple[str, Square, tuple[tuple[Square, int], ...]] | None:
    """The raised level the words say to go onto or beneath, as its name, the
    square of it nearest *origin*, and the surface chosen on its squares. From
    the other side of it, another of its squares: the mover goes round."""
    found: list[tuple[int, str, Level, bool]] = []
    for lv in player.levels:
        if lv.underside_ft is None or not lv.label or not lv.squares:
            continue
        for m in re.finditer(rf"\b{re.escape(lv.label.lower())}\b", lowered):
            before = lowered[: m.start()]
            if _ONTO.search(before):
                found.append((m.start(), lv.label, lv, True))
            elif _BENEATH.search(before):
                found.append((m.start(), lv.label, lv, False))
    if not found:
        return None
    _, name, level, onto = max(found, key=lambda f: f[0])
    open_ = [s for s in level.squares if player.char(s) not in "# "]
    here = heights.z_of(player, mover)
    if origin in open_ and (here == level.height_ft) is not onto:
        others = [s for s in open_ if s != origin]
    else:
        others = open_
    if not others:
        return None

    def near(s: Square) -> tuple[int, int, Square]:
        across, down = abs(s[0] - origin[0]), abs(s[1] - origin[1])
        return max(across, down), across + down, s

    goal = min(others, key=near)
    return (
        name,
        goal,
        tuple(
            (s, level.height_ft if onto else heights.floor_ft(player, s)) for s in open_
        ),
    )


def _targets(player: Snapshot) -> list[tuple[str, Square | Feature | Area]]:
    names: list[tuple[str, Square | Feature | Area]] = []
    for f in player.features:
        if f.label:
            names.append((f.label.lower(), f))
    for a in player.areas:
        label = a.label.lower().strip()
        bare = label.removeprefix("the ").strip()
        for name in {label, bare}:
            if name:
                names.append((name, a))
    return sorted(names, key=lambda n: -len(n[0]))


def route_from_words(
    text: str, player: Snapshot, profile: MoverProfile, rules: MovementRules
) -> WordsRoute | None:
    """A route from a move described in words, using only player-visible
    labels (squares like ``H5``, named features like "the mill door" and
    areas like "the mill").

    Deterministic, no model call: the destination is the last place named,
    places after "via", "through", "by way of" or "past" are waypoints, and
    each leg is the straight line (diagonals first) where it is legal, else
    the cheapest legal route. An area is reached at its nearest known open
    square; one that is still a sketch is returned as ``area`` for the caller
    to refine (it is never a waypoint). ``None`` when the words name no
    place."""
    mover = player.token(profile.token_id)
    if mover is None or mover.square is None:
        return None
    here = player.area_at(mover.square)
    lowered = text.lower()
    found: list[tuple[int, str, Square | None, bool, str | None]] = []
    named: list[tuple[int, str]] = []
    taken: list[tuple[int, int]] = []
    for name, target in _targets(player):
        for m in re.finditer(rf"\b{re.escape(name)}\b", lowered):
            if any(s < m.end() and m.start() < e for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            via = bool(_VIA.search(lowered[: m.start()]))
            if isinstance(target, Area):
                if here is not None and target.area_id == here.area_id:
                    continue
                if target.level == "coarse":
                    if not via:
                        found.append((m.start(), name, None, via, target.area_id))
                    continue
                square = _nearest_in(player, target, mover.square)
            elif isinstance(target, tuple):
                square = target
            else:
                square = _approach(player, target, mover.square)
            if square is None:
                continue
            found.append((m.start(), name, square, via, None))
            if via and isinstance(target, Feature):
                named.append((m.start(), target.feature_id))
    for m in re.finditer(r"\b([a-z]{1,2}\d{1,3})\b", lowered):
        if any(s < m.end() and m.start() < e for s, e in taken):
            continue
        square = coords.parse(m.group(1))
        if not player.on_map(square):
            continue
        via = bool(_VIA.search(lowered[: m.start()]))
        found.append((m.start(), m.group(1).upper(), square, via, None))
    found.sort(key=lambda f: f[0])
    goals = [f for f in found if not f[3]]
    surfaces: tuple[tuple[Square, int], ...] = ()
    raised = _onto_or_beneath(lowered, player, mover, mover.square)
    if not goals:
        if raised is None:
            return None
        goals = [(len(lowered), raised[0], raised[1], False, None)]
    dest = goals[-1]
    if raised is not None and any(s == dest[2] for s, _ in raised[2]):
        # "Onto the gallery at H5" names the square and the side of it.
        surfaces = raised[2]
    waypoints = [f for f in found if f[3]]
    route: tuple[Square, ...] = (mover.square,)
    legs = [*waypoints] if dest[4] is not None else [*waypoints, dest]
    for _, _, square, _, _ in legs:
        assert square is not None  # noqa: S101 — only a coarse area has none
        leg = _leg(player, profile, rules, route, square, surfaces)
        route = (*route, *leg)
    focus_step = says_focus_step(text)
    # Step of the Wind takes the Dash (free) or, for Focus, both.
    dash = focus_step or bool(re.search(r"\bdash|\bstep of the wind\b", lowered))
    disengage = focus_step or bool(re.search(r"\bdisengag", lowered))
    return WordsRoute(
        route=route,
        destination=dest[1],
        waypoints=tuple(w[1] for w in waypoints),
        dash=dash,
        disengage=disengage,
        area=dest[4],
        ways=tuple(f for _, f in sorted(named)),
        bonus_action=(dash or disengage) and says_bonus_action(text),
        focus_step=focus_step,
        surfaces=surfaces,
    )


def says_bonus_action(text: str) -> bool:
    """Whether a move's words take its Dash or Disengage as a Bonus Action
    (#231 M2-DSH-01): "as a bonus action", or the feature by name."""
    return bool(
        re.search(
            r"\b(?:bonus action|cunning action|step of the wind|patient defense)\b",
            text,
            re.I,
        )
    )


_FOCUS_NAMED = re.compile(r"\b(?:focus|ki)\b", re.I)
_STEP = re.compile(r"\bstep of the wind\b", re.I)
_ONE_POINT = r"(?:(?:a|one|1)\s+)?(?:focus|ki)(?:\s+points?)?\b"
_LEAD = r"^\s*(?:(?:and|then|so)\s+)?(?:i\s+(?:will\s+|'ll\s+)?)?"
#: The explicit paid instruction, at the start of a clause (#231 M2, Codex
#: 17:24): "[I] [use] Step of the Wind, spending a Focus Point" (or "for
#: Focus"), or "[I] spend a Focus Point on Step of the Wind".
_PAID_STEP = re.compile(
    _LEAD
    + r"(?:use\s+|take\s+)?step of the wind,?\s+(?:for|spending|by spending|paying)\s+"
    + _ONE_POINT
    + "|"
    + _LEAD
    + r"(?:spend|pay)\s+"
    + _ONE_POINT
    + r"\s+(?:on|for)\s+(?:using\s+)?step of the wind\b",
    re.I,
)


def focus_spend(text: str) -> str | None:
    """How the words take Step of the Wind (#231 M2), or ``None`` without
    the feature. The player owns the optional spend; the RPG reads only an
    unambiguous one for this move (Codex 17:24 boundary):

    * ``"free"`` (its Dash alone): no Focus named at all;
    * ``"paid"``: the words' only mention of Focus is inside an explicit
      paid-Step instruction (:data:`_PAID_STEP`) at a clause's start, and
      nothing is asked (no question mark);
    * ``"ask"``: any other words naming Focus, clarified before anything
      moves, is charged or suppresses an Opportunity Attack."""
    if not _STEP.search(text):
        return None
    named = len(_FOCUS_NAMED.findall(text))
    if named == 0:
        return "free"
    if named == 1 and "?" not in text:
        for clause in re.split(r"[.;!:]", text):
            if _PAID_STEP.search(clause):
                return "paid"
    return "ask"


def says_focus_step(text: str) -> bool:
    """Whether the words spend Focus on Step of the Wind (both Disengage and
    Dash as one Bonus Action): :func:`focus_spend` is ``"paid"``. Its free
    half (the Dash alone) is never upgraded to the paid one."""
    return focus_spend(text) == "paid"


def _nearest_in(player: Snapshot, area: Area, origin: Square) -> Square | None:
    """The known open square of *area* nearest *origin*."""
    open_ = [s for s in area.squares() if player.char(s) not in "# _"]
    return min(open_, key=lambda s: (chebyshev(s, origin), s)) if open_ else None


def _approach(player: Snapshot, feature: Feature, origin: Square) -> Square | None:
    """The square a mover heads for to reach *feature*: beside a door on the
    mover's side, else the nearest open square beside the feature."""
    if feature.edge is not None:
        options = [
            s
            for sides in door_sides(feature)
            for s in sides
            if player.on_map(s) and player.char(s) not in "# "
        ]
        if not options:
            return None
        return min(options, key=lambda s: (chebyshev(s, origin), s))
    near = {
        (s[0] + dc, s[1] + dr) for s in feature.squares for dc, dr in _NEIGHBOURS
    } - set(feature.squares)
    open_ = [s for s in near if player.on_map(s) and player.char(s) not in "# _"]
    return min(open_, key=lambda s: (chebyshev(s, origin), s)) if open_ else None


def _line(a: Square, b: Square) -> tuple[Square, ...]:
    out: list[Square] = []
    c, r = a
    while (c, r) != b:
        c += (b[0] > c) - (b[0] < c)
        r += (b[1] > r) - (b[1] < r)
        out.append((c, r))
    return tuple(out)


def _leg(
    player: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    so_far: tuple[Square, ...],
    goal: Square,
    surfaces: tuple[tuple[Square, int], ...] = (),
) -> tuple[Square, ...]:
    start = so_far[-1]
    if start == goal:
        return ()
    line = _line(start, goal)
    shifted = _with_mover_at(player, profile.token_id, so_far[0])
    roomy = _roomy(profile)
    trial = walk(
        shifted,
        shifted,
        roomy,
        rules,
        MoveIntent(route=(*so_far, *line), surfaces=surfaces),
    )
    if trial.refused is None:
        return line
    moved = _with_mover_at(player, profile.token_id, start, so_far, surfaces)
    best = _reachable(moved, roomy, rules, start, surfaces)
    if goal in best:
        return best[goal][1][1:]
    return line  # refused at Send with a player-safe reason


def route_through(
    known: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    so_far: tuple[Square, ...],
    goal: Square,
) -> tuple[Square, ...]:
    """The squares from the end of *so_far* to *goal* that a mover takes,
    judged on *known*: the straight line when it walks, else the cheapest
    route the mover can reach it by, else the line (refused when walked).
    The same query a destination named in words uses (issue #211 M2b3c1
    fills a GameMaster creature's route between the squares it names)."""
    return _leg(known, profile, rules, so_far, goal)


# -- resolution ------------------------------------------------------------


@dataclass(frozen=True)
class Consequence:
    kind: str
    detail: str
    roll_total: int | None = None
    rolls: tuple[int, ...] = ()
    citation: tuple[str, str] | None = None


@dataclass(frozen=True)
class FallRoll:
    """A fall's roll, for Sojourn's Turn to record on the dice rails' audit
    and the mover's sheet (ADR-015). The mapper never writes either."""

    depth_ft: int
    expression: str  # "" when the fall is too short to roll
    raw_rolls: tuple[int, ...]
    total: int
    prone: bool
    #: CRD Issue 15d: whether the mover falls in a tracked encounter, where
    #: its Reaction is tracked; ``None`` when the Turn did not establish it.
    #: A Reaction-taken protection (Slow Fall) executes only on ``False``.
    encounter: bool | None = None
    #: #231 M2 (#267): a fall from flight lost, with the flight authorities
    #: it was certified on (``spatial_turn.flight_authorities``), for its record.
    flight: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class MoveOutcome:
    """What adjudication settled, for the record, the Writer and the ledger."""

    token_id: str
    status: str  # "completed", "stopped" or "refused"
    route: tuple[Square, ...]
    travelled: tuple[Square, ...]
    distance_ft: int
    movement_spent_ft: int
    final_square: Square
    stopped_by: str | None
    refused: str | None
    dash: bool
    disengage: bool
    source: str
    consequences: tuple[Consequence, ...] = ()
    updates: tuple[SpatialUpdate, ...] = ()
    warnings: tuple[tuple[str, str], ...] = ()
    squeezing: bool = False
    citations: tuple[tuple[str, str], ...] = field(default=())
    fall: FallRoll | None = None
    #: The sketched area the move went on into (a coarse hop), by its label.
    entered: str | None = None
    #: #231 M2-DSH-01: its Dash or Disengage was taken as a Bonus Action.
    bonus_action: bool = False
    #: #231 M2: both, as Step of the Wind for a Focus Point.
    focus_step: bool = False

    def writer_facts(self) -> dict[str, object]:
        """The Writer's spatial facts: distance travelled, any interruption
        point, the consequences and the final position (acceptance 7)."""
        return {
            "status": self.status,
            "distance_travelled_ft": self.distance_ft,
            "final_position": (
                self.entered
                if self.entered is not None
                else coords.label(self.final_square)
            ),
            "interruption_point": (
                coords.label(self.final_square) if self.status == "stopped" else None
            ),
            "stopped_by": _player_reason(self.stopped_by),
            "refused": self.refused,
            "dash": self.dash,
            "consequences": [
                {"kind": c.kind, "detail": c.detail, "total": c.roll_total}
                for c in self.consequences
            ],
        }


def _player_reason(stopped_by: str | None) -> str | None:
    if stopped_by is None:
        return None
    kind = stopped_by.split(":", 1)[0]
    return {
        "pit": "a hidden pit",
        "creature": "an unseen creature",
        "opportunity_attack": "an Opportunity Attack",
        # Issue #211 M2c: a GameMaster creature's readied attack, or the
        # door it readied to shut across the route.
        "ready": "a readied attack",
        "door_shut": "a door shut in the way",
        # Issue #211 M2b2, interim: a resumed move that would fall stops
        # short, since the fall's die is not yet on the sequence's ledger.
        "deferred": "a step this Turn can't yet resolve",
        # A hit made the rest of the move cost more than the mover has left.
        "out_of_movement": "no movement left",
        # Issue #211: the way into a sketched area is shut.
        "way": "the way in is shut",
        # Issue #211: the way into a sketched area is built for a creature
        # two or more sizes smaller than the mover.
        "narrow": "the way in is too narrow",
        # The way in is beneath the balcony the mover is on.
        "above": "the way in is below you",
    }.get(kind, kind)


def planned(
    truth: Snapshot,
    player: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    intent: MoveIntent,
) -> tuple[Walk, tuple[Square, ...]]:
    """The walk *intent* makes and every square it passes, from where it
    starts, jumped ones included. Deterministic and dice-free: only a fall
    at its end rolls, in :func:`resolve` (issue #211 M2b checks Opportunity
    Attack triggers on these squares before any die)."""
    # What the mover could have known refuses the route first (the server
    # pre-checks the same preview); hidden things only stop it.
    w = walk(player, player, profile, rules, intent)
    if w.refused is None:
        w = walk(truth, player, profile, rules, intent)
    mover = truth.token(profile.token_id)
    start = (
        mover.square
        if mover is not None and mover.square is not None
        else intent.route[0]
    )
    if w.refused is not None:
        return w, (start,)
    return w, (start, *(sq for s in w.steps for sq in (*s.through, s.square)))


def opened_doors(w: Walk) -> tuple[tuple[int, str], ...]:
    """Each door *w* opens, with the travelled square (see :func:`planned`)
    from which it stands open: the square the mover opens it from."""
    out: list[tuple[int, str]] = []
    position = 0
    for s in w.steps:
        if s.door_opened is not None:
            out.append((position, s.door_opened))
        position += len(s.through) + 1
    return tuple(out)


def steps_through(w: Walk, index: int) -> int:
    """How many of *w*'s steps end at or before travelled square *index*: a
    move stopped there. A square passed over mid-jump stops it at the
    take-off square."""
    position, count = 0, 0
    for s in w.steps:
        position += len(s.through) + 1
        if position > index:
            break
        count += 1
    return count


def _drag_refused(
    truth: Snapshot,
    profile: MoverProfile,
    w: Walk,
    travelled: tuple[Square, ...],
) -> str | None:
    """Why the creature *profile* drags can't follow *w* (#231 M2), or
    ``None``. It steps from its square onto the mover's start, then along
    the mover's squares, ending where the mover was last before its end."""
    dragged = truth.token(profile.dragging or "")
    if dragged is None or dragged.square is None:
        return "the dragged creature has no token on the map"
    if any(s.jump_ft or s.climb_ft for s in w.steps):
        # shortcut: a jump's or climb's feet aren't surcharged for a drag;
        # price them when the drag's surcharge reaches those costs.
        return "dragging a creature over a jump or a climb isn't priced here"
    start = travelled[0]
    if chebyshev(dragged.square, start) > 1:
        return "the dragged creature isn't beside the mover to follow it"
    if len(travelled) < 2:
        return None
    end = travelled[-2]
    for t in truth.tokens:
        if t.token_id in (profile.token_id, dragged.token_id) or t.square is None:
            continue
        if end in token_squares(t):
            return (
                f"the dragged creature can't end at {coords.label(end)}, where "
                "another creature is"
            )
    return None


def resolve(
    truth: Snapshot,
    player: Snapshot,
    profile: MoverProfile,
    rules: MovementRules,
    intent: MoveIntent,
    *,
    dice: DiceService,
    roller: tuple[str, str],
    revision: int,
    stop: tuple[int, str] | None = None,
    on_entry: bool = False,
) -> MoveOutcome:
    """Resolve *intent* against the true scene and return the outcome with
    the typed updates to stage with the Turn.

    *stop* ``(index, by)`` ends the move at travelled square *index* (see
    :func:`planned`), stopped by *by*: an Opportunity Attack that changed
    the mover (issue #211 M2b). Where the mover cannot end there (an ally's
    space), it ends on the last square before it where it fits. A door the
    mover opens from a square up to the interruption point stays open, since
    the attack comes as the mover leaves the reach, after it opened the door;
    reveals and a fall happen only on the steps it still takes. With
    *on_entry* the interruption comes as the mover enters the square, as a
    Ready's trigger does (ADR-015b 15b-40/43), so a door it would open from
    that square stays shut (issue #211 M2c)."""
    w, travelled = planned(truth, player, profile, rules, intent)
    start = travelled[0]
    doors = tuple(s.door_opened for s in w.steps if s.door_opened is not None)
    if stop is not None and w.refused is None:
        if not 0 <= stop[0] < len(travelled) - 1:
            # A trigger is a square the move goes on from, never its last.
            raise ValueError(f"stop {stop[0]} is not a square the move leaves")
        # The doors the interruption point's scene has open, as
        # reactions.opportunity_triggers judged sight with them.
        doors = tuple(
            d
            for i, d in opened_doors(w)
            if i < stop[0] or (i == stop[0] and not on_entry)
        )
        kept = steps_through(w, stop[0])
        # It ends on the last square passed where the mover fits, as a hidden
        # thing's stop does: passing an ally is fine, ending on one is not.
        mover = truth.token(profile.token_id)
        assert mover is not None  # noqa: S101 — planned found the mover
        while kept and footprint_free(
            truth,
            mover,
            w.steps[kept - 1].square,
            sharing=profile.dead,
            z_ft=w.steps[kept - 1].z_ft,
        ):
            kept -= 1
        w = replace(
            w,
            steps=w.steps[:kept],
            stopped_by=stop[1],
            stopped_at=w.steps[kept - 1].square if kept else start,
            pit_id=None,
            revealed=(),
        )
        # Every square passed over, jumped ones included: the record only
        # saves a move made of adjacent steps.
        travelled = (start, *(sq for s in w.steps for sq in (*s.through, s.square)))
    if profile.dragging is not None and w.refused is None:
        # #231 M2 (grapple lane): the dragged creature can't follow this walk.
        held = _drag_refused(truth, profile, w, travelled)
        if held is not None:
            w = replace(w, refused=held)
    if w.refused is not None:
        return MoveOutcome(
            token_id=profile.token_id,
            status="refused",
            route=intent.route,
            travelled=(start,),
            distance_ft=0,
            movement_spent_ft=0,
            final_square=start,
            stopped_by=None,
            refused=w.refused,
            dash=False,
            disengage=intent.disengage,
            source=intent.source,
            warnings=w.warnings,
        )
    consequences: list[Consequence] = []
    updates: list[SpatialUpdate] = []
    # A door the route opens is opened first: the record refuses a step
    # through a closed door, and updates apply in order.
    for door in doors:
        updates.append(
            SetFeatureState(base_revision=revision, feature_id=door, state="open")
        )
        consequences.append(Consequence(kind="door_opened", detail=door))
    if len(travelled) > 1:
        ends = w.steps[-1].z_ft
        walker = truth.token(profile.token_id)
        if w.pit_id is not None and walker is not None:
            ends = _fallen_ft(truth, walker, travelled[-1], ends)
        bodies = tuple(
            t.token_id
            for t in _others_at(truth, profile, travelled[-1], ends)
            if _a_body(profile, t)
        )
        chosen = _record_heights(truth, profile, w, travelled)
        if intent.z_ft:
            # A flight's heights, never judged: the record checks every step
            # on the truth (Owner decision B: the heights are Duet's).
            chosen = {"z_ft": (intent.z_ft[0], *(s.z_ft for s in w.steps))}
        updates.append(
            MoveToken(
                base_revision=revision,
                token_id=profile.token_id,
                route=travelled,
                sharing=bodies,
                **chosen,
            )
        )
        if chosen and chosen["z_ft"][-1] != ends:
            # The step or jump ends over the pit; the fall takes them down.
            updates.append(
                SetElevation(
                    base_revision=revision,
                    token_id=profile.token_id,
                    z_ft=ends,
                    sharing=bodies,
                    judged=True,
                )
            )
        if profile.dragging is not None:
            # #231 M2: dragged in the mover's steps, provoking nothing (it is
            # moved without its own movement, playing-the-game.md:1096).
            dragged = truth.token(profile.dragging)
            assert dragged is not None and dragged.square is not None  # noqa: S101
            updates.append(
                MoveToken(
                    base_revision=revision,
                    token_id=profile.dragging,
                    route=(dragged.square, *travelled[:-1]),
                )
            )
    citations = [CITATIONS["entering_a_square"]]
    if any(s.difficult for s in w.steps):
        citations.append(CITATIONS["difficult_terrain_cost"])
    if any(s.jump_ft for s in w.steps):
        citations.append(CITATIONS["long_jump"])
    fall: FallRoll | None = None
    if w.pit_id is not None:
        pit = truth.pit_at(travelled[-1])
        assert pit is not None
        updates.append(
            SetHidden(base_revision=revision, thing_id=pit.pit_id, hidden=False)
        )
        landed, fall = _fall(pit.depth_ft, rules, dice, roller)
        fall = replace(fall, encounter=profile.encounter)
        consequences.extend(landed)
        citations.extend([CITATIONS["fall_damage"], CITATIONS["prone_on_landing"]])
    # R6: a hidden pit under a flight's landing is found; nothing falls.
    updates.extend(
        SetHidden(base_revision=revision, thing_id=pit, hidden=False)
        for pit in w.revealed
    )
    if w.stopped_by is not None and w.pit_id is None and stop is None:
        # Found before the mover reached it: revealed, nothing fallen into.
        thing = w.stopped_by.split(":", 1)[1]
        updates.append(SetHidden(base_revision=revision, thing_id=thing, hidden=False))
        consequences.append(Consequence(kind="blocked_by_unseen", detail=thing))
    squeezing = bool(w.steps) and w.steps[-1].squeezing
    if squeezing:
        consequences.append(Consequence(kind="squeezing", detail=HOUSE_RULE_SQUEEZING))
    return MoveOutcome(
        token_id=profile.token_id,
        status="stopped" if w.stopped_by is not None else "completed",
        route=intent.route,
        travelled=travelled,
        distance_ft=sum(rules.square_ft + s.jump_ft for s in w.steps),
        movement_spent_ft=w.cost_ft,
        final_square=travelled[-1],
        stopped_by=w.stopped_by,
        refused=None,
        dash=intent.dash,
        disengage=intent.disengage,
        source=intent.source,
        bonus_action=intent.bonus_action,
        focus_step=intent.focus_step,
        consequences=tuple(consequences),
        updates=tuple(updates),
        warnings=w.warnings,
        squeezing=squeezing,
        citations=tuple(dict.fromkeys(citations)),
        fall=fall,
    )


def _fallen_ft(truth: Snapshot, mover: Token, square: Square, z_ft: int) -> int:
    """Where *mover* lands that steps onto *square* at *z_ft* over a pit."""
    placed = heights.at_height(truth, mover, square, z_ft)
    under = heights.surface_under(truth, placed)
    return z_ft if under is None else under


def _record_heights(
    truth: Snapshot, profile: MoverProfile, w: Walk, travelled: tuple[Square, ...]
) -> dict[str, Any]:
    """The heights the record needs with a move on foot: none where walking
    the route takes the same surfaces anyway, else the surface at each square,
    as the mover chose them. A step or a jump onto a pit ends over it, before
    the fall."""
    mover = truth.token(profile.token_id)
    if mover is None or not w.steps:
        return {}
    # Over a pit no one has found, the record has them in the air.
    aloft = heights.is_aloft(truth, mover)
    if not aloft and not truth.levels:
        return {}
    z = [heights.z_of(truth, mover) or 0]
    for s in w.steps:
        z += [z[-1]] * len(s.through) + [s.z_ft]
    if not aloft and heights.crossing_heights(truth, mover, travelled) == tuple(z):
        return {}
    return {"z_ft": tuple(z), "judged": True}


def fall_request(depth_ft: int, roller: tuple[str, str]) -> RollRequest:
    """A fall's damage roll as the dice rails describe it, here and wherever
    a sequence puts that die on its ledger (``falls.fall_operation``)."""
    return RollRequest(
        purpose=RollPurpose.DAMAGE,
        roller=roller,
        label=f"Falling {depth_ft} ft",
        source_refs=("glossary.falling",),
    )


def _fall(
    depth_ft: int, rules: MovementRules, dice: DiceService, roller: tuple[str, str]
) -> tuple[list[Consequence], FallRoll]:
    count = min(rules.fall_max_dice, depth_ft // rules.fall_dice_per_ft)
    out: list[Consequence] = []
    rolled = FallRoll(
        depth_ft=depth_ft,
        expression="",
        raw_rolls=(),
        total=0,
        prone=rules.fall_leaves_prone and count > 0,
    )
    if count:
        result = request(
            dice, f"{count}{rules.fall_die}", fall_request(depth_ft, roller)
        )
        out.append(
            Consequence(
                kind="fall_damage",
                detail=f"{count}{rules.fall_die} bludgeoning from a {depth_ft}-ft fall",
                roll_total=result.chosen,
                rolls=tuple(result.raw_rolls),
                citation=CITATIONS["fall_damage"],
            )
        )
        rolled = replace(
            rolled,
            expression=f"{count}{rules.fall_die}",
            raw_rolls=tuple(result.raw_rolls),
            total=result.chosen,
        )
    if rules.fall_leaves_prone and count:
        # Prone only if the fall deals damage (``prone_on_landing`` applies
        # on any damage); Sojourn's record says whether it did.
        out.append(
            Consequence(
                kind="prone",
                detail="lands Prone unless it avoids all the damage",
                citation=CITATIONS["prone_on_landing"],
            )
        )
    return out, rolled


def explored_after(truth: Snapshot, revision: int) -> MarkExplored | None:
    """The squares the party now sees that it hadn't explored."""
    seen = [s for s in sorted(party_sight(truth)) if not truth.is_explored(s)]
    if not seen:
        return None
    return MarkExplored(base_revision=revision, squares=tuple(seen))


def tokens_of(snap: Snapshot, side: str) -> Iterable[Token]:
    return (t for t in snap.tokens if t.side == side)


__all__ = [
    "CITATIONS",
    "HOUSE_RULE_SQUEEZING",
    "PROSE",
    "REFUSALS",
    "Consequence",
    "FactLookup",
    "MoveIntent",
    "MoveOutcome",
    "MoverProfile",
    "MovementRules",
    "Preview",
    "RulesChanged",
    "Walk",
    "WordsRoute",
    "allowance",
    "can_cross",
    "squeezes_through",
    "way_fits",
    "crossing_ft",
    "explored_after",
    "is_door",
    "load_rules",
    "lookup_from_index",
    "preview",
    "profile_from_state",
    "resolve",
    "route_from_words",
    "route_through",
    "squeeze_effects",
    "walk",
]
