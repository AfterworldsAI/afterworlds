"""The Fighter's half-Speed moves (#231 M2 AC3): Remarkable Athlete's after
a Critical Hit and Tactical Shift's after Second Wind.

"In addition, immediately after you score a Critical Hit, you can move up to
half your Speed without provoking Opportunity Attacks" (``classes.md``:4799)
and "Whenever you activate your Second Wind with a Bonus Action, you can move
up to half your Speed without provoking Opportunity Attacks" (:4757). C29
types each ``half_speed_unprovoked_move``, after ``critical_hit_scored`` and
``second_wind_activated_with_bonus_action``.

Each is a real choice at its moment, never forced and never silently lost:

* On a mapped scene the operation names the squares the holder would move
  through (``athlete_route`` on the attack, ``tactical_route`` on the
  ``second_wind``), planned before any die by :mod:`.withdraw` on the
  creature planner's half-Speed, no-Opportunity-Attack budget, and staged
  only if the holder then chooses to move. An eligible operation that names
  neither squares nor the player's advance decline (``athlete_move`` /
  ``tactical_move`` false) is refused before any die: a provider omission
  is never a lost move.
* Off the map nothing needs naming: the moment offers the move up to half
  the sheet's Speed, where to narrated; ``athlete_move`` / ``tactical_move``
  true states it, false declines it in advance.
* At the moment the holder (a companion's, the GameMaster) chooses to move
  or stay; with no decision source the holder stays. Every holder's record
  names the outcome, including why nothing was offered (declined, a
  Reaction's attack, a hidden roll, a Grapple or Shove, no half Speed).

A holder whose release does not type its move refuses before any die.

Visibility: the hero's own Second Wind is never hidden (a hidden one is
refused before any die), nor is the hero's own melee attack
(``service._decisions_offered``). A hidden ranged attack, kept for an
outcome the character can't observe, offers nothing and asks nothing, so
no hidden hit is betrayed. A companion's visibility stays the GameMaster's.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    HalfSpeedUnprovokedMoveFact,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide


@dataclass(frozen=True)
class Feature:
    """One typed half-Speed move: where it is typed and how it is stated."""

    record: str
    component: str
    after: str
    name: str
    #: The moment, as the question names it.
    moment: str
    route_field: str
    move_field: str
    move_id: str
    stay_id: str

    @property
    def key(self) -> str:
        """The record's key on the operation that offers it."""
        return self.component

    @property
    def where(self) -> str:
        return f"{self.record}/{self.component}"


ATHLETE = Feature(
    "classes.fighter.champion.remarkable_athlete",
    "remarkable_athlete",
    "critical_hit_scored",
    "Remarkable Athlete",
    "A Critical Hit",
    "athlete_route",
    "athlete_move",
    "athlete_move",
    "athlete_stay",
)
TACTICAL_SHIFT = Feature(
    "classes.fighter.tactical_shift",
    "tactical_shift",
    "second_wind_activated_with_bonus_action",
    "Tactical Shift",
    "Second Wind",
    "tactical_route",
    "tactical_move",
    "tactical_move",
    "tactical_stay",
)
FEATURES = (ATHLETE, TACTICAL_SHIFT)
#: The move outcome ``source`` each feature's planned move takes.
SOURCES = frozenset(f.key for f in FEATURES)

REMARKABLE_ATHLETE = ATHLETE.record
WHERE = ATHLETE.where
KEY = ATHLETE.key
MOVE, STAY = ATHLETE.move_id, ATHLETE.stay_id


@dataclass(frozen=True)
class Plan:
    """A holder's operation: what it stated before any die, and authority."""

    feature: Feature
    route: tuple[str, ...] | None
    #: ``athlete_move`` / ``tactical_move`` true: off the map, stated.
    off_map: bool
    #: Off the map: half the sheet's walking Speed, in feet.
    half_ft: int | None
    authorities: dict[str, str]
    #: Why nothing is offered; ``None`` when the moment offers the move.
    withheld: str | None = None

    @property
    def stated(self) -> bool:
        return self.route is not None or self.off_map

    @property
    def unstated_offer(self) -> bool:
        """Offered with nothing named: off the map only (on a map
        :func:`.withdraw.plan_turn` refuses it before any die)."""
        return not self.stated and self.withheld is None


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def feature_of(proposal: RollProposal) -> Feature | None:
    """The feature whose move *proposal*'s operation may offer."""
    if proposal.weapon_attack is not None:
        return ATHLETE
    if proposal.operation == "second_wind":
        return TACTICAL_SHIFT
    return None


def statement(
    feature: Feature, proposal: RollProposal
) -> tuple[tuple[str, ...] | None, bool | None]:
    """*proposal*'s squares and its stated move (true, false or unstated)."""
    holder: Any = proposal.weapon_attack if feature is ATHLETE else proposal
    return getattr(holder, feature.route_field), getattr(holder, feature.move_field)


def typed(index: Any, feature: Feature = ATHLETE) -> dict[str, str] | None:
    """The move's authority when typed exactly as this module executes it;
    ``None`` when the release types no move. Any other shape refuses."""
    from afterworlds.pipeline.rpg.martial import typed_facts

    rows = typed_facts(
        index, feature.record, feature.component, HalfSpeedUnprovokedMoveFact
    )
    if not rows:
        return None
    after = getattr(rows[0].after, "value", rows[0].after)
    if len(rows) != 1 or after != feature.after:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{feature.where}'s move is typed in a shape this operation does not "
            "execute",
        )
    return {f"feature:{feature.record}": certify_template(index, feature.record)}


def prepare(proposal: RollProposal, actor: Any) -> Plan | None:
    """Before any die: the holder's :class:`Plan`, ``None`` for a non-holder.
    Refuses a move stated by a non-holder, a holder's operation on a release
    that does not type the move, and a stated move this moment can't make
    (hidden, a Reaction's, a Grapple's or Shove's, off the map with no half
    Speed)."""
    from afterworlds.pipeline.rpg.martial import class_level

    feature = feature_of(proposal)
    if feature is None:
        return None
    route, move = statement(feature, proposal)
    stated = route is not None or move is True
    index, state = actor.index, actor.stored.state
    if class_level(index, state, feature.record) is None:
        if stated:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{feature.name}'s move belongs to a character who has gained "
                f"it, and this one has not ({feature.route_field} and "
                f"{feature.move_field} stay null)",
            )
        return None
    authorities = typed(index, feature)
    if authorities is None:
        # Every such operation could offer it, so an untyped move would be
        # omitted silently: held, as Improved Critical's was.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{feature.where}'s move is not typed under this rules release, and "
            "this operation could offer it",
        )

    def plan(withheld: str | None, half: int | None = None) -> Plan:
        return Plan(feature, route, move is True, half, authorities, withheld)

    if (
        feature is TACTICAL_SHIFT
        and proposal.actor is None
        and proposal.visibility is RollVisibility.HIDDEN
    ):
        # The hero's own Second Wind is taken knowingly, so hiding it would
        # silently withhold the move; a companion's visibility stays the
        # GameMaster's (its move is then withheld, below).
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the Sojourner's own Second Wind is a Bonus Action they take "
            "knowingly, and Tactical Shift's move follows it: propose it shown",
        )
    if move is False:
        return plan("declined")
    sel = proposal.weapon_attack
    if sel is not None and sel.unarmed_strike in ("grapple_option", "shove_option"):
        if stated:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a Grapple or Shove rolls no attack, so it scores no Critical "
                "Hit for Remarkable Athlete's move",
            )
        return plan("no_attack_roll")
    if stated and sel is not None and sel.withdraw_route is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "one attack states one move after it: Withdraw's or Remarkable "
            "Athlete's, not both",
        )
    if proposal.reaction_to is not None:
        if stated:
            # shortcut: a Reaction's Critical Hit falls on another creature's
            # turn, mid-move; staging a move there waits on that sequence.
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "Remarkable Athlete's move after a Reaction's Critical Hit is "
                "not staged yet: leave athlete_route and athlete_move out of a "
                "Reaction",
            )
        return plan("reaction")
    if proposal.visibility is RollVisibility.HIDDEN:
        if stated:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{feature.name}'s move would reveal a hidden roll: make it shown",
            )
        return plan("hidden")
    if route is not None:
        return plan(None)  # the map's planner prices it (:mod:`.withdraw`)
    if move is True:
        return plan(None, _half_speed(actor, feature))
    try:
        half = _half_speed(actor, feature)
    except AdjudicationRefusal:
        return plan("no_half_speed")  # nothing to offer, named in the record
    return plan(None, half)


def _half_speed(actor: Any, feature: Feature = ATHLETE) -> int:
    """Half the character's walking Speed as its conditions leave it."""
    from afterworlds.pipeline.rpg.spatial_turn import price_character

    priced = price_character(actor)
    if priced is None or priced[0].held is not None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{feature.name}'s move is half the character's Speed, which can't "
            "be read from its sheet",
        )
    half = int(priced[0].walk_ft) // 2
    if half < 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character's Speed is 0, so {feature.name} has no half Speed "
            "to move",
        )
    return half


def outcome(plan: Plan | None, dice: Any, actor: Any) -> dict[str, object] | None:
    """At the moment (a holder's Critical Hit, Second Wind activated): the
    holder's choice and its record."""
    if plan is None:
        return None
    if plan.withheld is not None:
        return {"offered": False, "reason": plan.withheld}
    feature = plan.feature
    where_to = f"to {plan.route[-1]}" if plan.route else f"up to {plan.half_ft} feet"
    answer = decide(
        dice,
        DecisionRequest(
            decider=("character", str(actor.subject_id)),
            prompt=(
                f"{feature.moment}: {feature.name} lets you move {where_to} "
                "without provoking Opportunity Attacks. Move now?"
            ),
            options=(
                DecisionOption(feature.move_id, f"Move {where_to}", ()),
                DecisionOption(feature.stay_id, "Stay where you are", ()),
            ),
            source_refs=(feature.where,),
        ),
    )
    result: dict[str, object] = {
        "offered": True,
        "result": "moved" if answer == feature.move_id else "stayed",
        "by": "asked" if answer else "not_asked",
    }
    if plan.route:
        result["to"] = plan.route[-1]
    else:
        result |= {"off_map": True, "up_to_ft": plan.half_ft}
    if plan.unstated_offer:
        result["stated"] = False  # the engine offered what the operation left out
    return result


def taken(record: Any) -> tuple[Feature, dict[str, Any]] | None:
    """The feature and move outcome *record* (a resolved operation) holds."""
    data = json.loads(getattr(record, "modifiers_json", None) or "{}")
    if not isinstance(data, dict):
        return None
    for feature in FEATURES:
        found = data.get(feature.key)
        if isinstance(found, dict):
            return feature, found
    return None


def moved_on_map(record: Any) -> bool:
    """Whether *record* took a mapped half-Speed move."""
    found = taken(record)
    return (
        found is not None
        and found[1].get("result") == "moved"
        and not found[1].get("off_map")
    )
