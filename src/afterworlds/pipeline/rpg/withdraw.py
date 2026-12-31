"""Cunning Strike's Withdraw on the map (#231 M2 party lane).

"Immediately after the attack, you move up to half your Speed without
provoking Opportunity Attacks" (schema 40, since C28:
``classes.rogue.cunning_strike/withdraw_cost_1d6``, typed as
``half_speed_unprovoked_move`` after ``cunning_strike_attack_made``).

The Rogue (the hero or a classed companion) names the squares with the
attack (``WeaponAttackSelection.withdraw_route``). The move is planned
before any die, on the map the Turn's earlier moves leave, with the
creature planner's Withdraw budget (:mod:`.spatial_turn`): half of each
Speed, none of the turn's movement spent, no Dash, no Opportunity Attack
(a Ready is still met). It is staged only when the attack's record says
Withdraw was paid (:data:`WITHDREW`): Sneak Attack dealt on the hit, which
is the attacker's own choice (a declined or missed one moves nothing). It
spends none of the turn's movement, but on the Rogue's own turn the record
takes :data:`MOVED`, so a later Steady Aim is refused; a Steady Aim already
taken (Speed 0) refuses the Withdraw.

A Turn the Sojourner's or the GameMaster's Sneak Attack answer pauses is
staged on the resume that delivers the record, planned again against the
map as it then stands; a route the map no longer allows fails that resume
whole, nothing applied (the orchestrator's ``_withdraw_rest``).

#231 M2 AC3: Remarkable Athlete's Critical Hit move and Tactical Shift's
Second Wind move are the same typed family (``half_speed_unprovoked_move``)
and take this path whole: ``athlete_route`` / ``tactical_route`` is planned
here before any die and staged when the record says the holder moved
(:mod:`.athlete`). On a mapped scene an eligible operation naming neither
squares nor an advance decline is refused, as is an off-map statement;
off the map nothing is staged.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import CreatureMoveSelection, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import athlete
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_moves import CreatureMovePlan

#: The Cunning Strike result of an attack whose Withdraw was paid.
WITHDREW = "withdrew"
#: The turn use that attack's record takes on the Rogue's own turn: the
#: Withdraw moved it though it spent no movement, so a later Steady Aim
#: ("haven't moved during this turn") is refused.
MOVED = "classes.rogue.cunning_strike/withdraw_moved"


def route_of(proposal: RollProposal) -> tuple[str, ...] | None:
    """The Withdraw, Remarkable Athlete or Tactical Shift route *proposal*
    names, else ``None`` (an attack states at most one,
    :func:`.athlete.prepare`)."""
    sel = proposal.weapon_attack
    if sel is not None and sel.cunning_strike == "withdraw" and sel.withdraw_route:
        return sel.withdraw_route
    feature = move_feature(proposal)
    return None if feature is None else athlete.statement(feature, proposal)[0]


def move_feature(proposal: RollProposal) -> athlete.Feature | None:
    """The Fighter feature whose half-Speed move *proposal* states (squares
    or ``true``), else ``None``."""
    feature = athlete.feature_of(proposal)
    if feature is None:
        return None
    route, move = athlete.statement(feature, proposal)
    return feature if route is not None or move is True else None


def is_athlete(proposal: RollProposal) -> bool:
    """Whether *proposal*'s stated move is a Fighter's half-Speed move."""
    return move_feature(proposal) is not None


def stated(proposal: RollProposal) -> bool:
    """Whether *proposal* states a move this module plans or refuses."""
    return route_of(proposal) is not None or is_athlete(proposal)


def may_offer(proposal: RollProposal) -> bool:
    """Whether *proposal*'s operation could offer a Fighter's half-Speed
    move, so :func:`plan_turn` reads it before any die."""
    return athlete.feature_of(proposal) is not None


def name_of(feature: athlete.Feature | None) -> str:
    return f"{feature.name}'s move" if feature else "Cunning Strike's Withdraw"


def withdrew(record: Any) -> bool:
    """Whether *record* paid for Withdraw or took a Fighter's mapped
    half-Speed move: its planned move is staged."""
    data = json.loads(getattr(record, "modifiers_json", None) or "{}")
    riders = data.get("riders") if isinstance(data, dict) else None
    struck = riders.get("cunning_strike") if isinstance(riders, dict) else None
    return (
        isinstance(struck, dict)
        and struck.get("option") == "withdraw"
        and struck.get("result") == WITHDREW
    ) or athlete.moved_on_map(record)


def plan(
    planner: Any,
    rogue: Any,
    route: tuple[str, ...],
    document: Any,
    before: tuple[CreatureMovePlan, ...] = (),
    *,
    feature: athlete.Feature | None = None,
) -> CreatureMovePlan:
    """*rogue*'s Withdraw (or *feature*'s half-Speed move) along *route*,
    planned by *planner* (the Turn's creature planner) on the map *before*
    leaves; refuses as it does, and while Steady Aim holds the mover's Speed
    at 0 (half of 0 is no move)."""
    from afterworlds.pipeline.rpg import riders

    if riders.holds(rogue.stored.state, riders.STEADY_AIM) is not None:
        raise _aimed(feature)
    selection = CreatureMoveSelection(
        mover=SubjectRef(kind="character", subject_id=rogue.subject_id),
        route=route,
    )
    planned: CreatureMovePlan = planner(
        selection, rogue, 0, document, before, withdraw=True
    )
    if feature is not None:
        # The same half-Speed, no-Opportunity-Attack budget; the Writer's
        # fact names the feature it was (:meth:`.spatial_turn` movement facts).
        planned = replace(planned, outcome=replace(planned.outcome, source=feature.key))
    return planned


#: The move outcome's ``source`` for Remarkable Athlete's move.
ATHLETE_SOURCE = athlete.ATHLETE.key


def _aimed(feature: athlete.Feature | None = None) -> AdjudicationRefusal:
    return AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION,
        f"Steady Aim leaves the mover's Speed 0 this turn, so {name_of(feature)} "
        "has no half Speed to move",
    )


def _refuse(detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.UNSUPPORTED_CAPABILITY, detail)


def plan_turn(
    proposals: Sequence[RollProposal],
    delivered: int,
    actor_of: Mapping[int, Any],
    planner: Any,
    moves: Mapping[int, CreatureMovePlan],
    document: Any,
    *,
    hero_paused: bool,
    pushes: bool,
) -> dict[int, CreatureMovePlan]:
    """Each Withdraw or Fighter half-Speed move in *proposals* planned before
    any die, by index; *actor_of* names each one's mover as the Turn read it.
    Refuses, before any die: a route with no map (*planner* ``None``); on a
    mapped scene an off-map statement, or a holder's eligible operation
    naming neither squares nor an advance decline (the move would be lost);
    a Steady Aim by the same mover this turn (its Speed is 0), or an
    interim shape below."""
    out: dict[int, CreatureMovePlan] = {}
    base = getattr(planner, "base", None) if planner is not None else None
    for index, proposal in enumerate(proposals):
        if index < delivered:
            continue
        if base is not None and may_offer(proposal) and not stated(proposal):
            _unnamed_on_map(proposal, actor_of.get(index))
        if not stated(proposal):
            continue
        feature = move_feature(proposal)
        name = name_of(feature)
        route = route_of(proposal)
        if route is None:
            # Off the map, the Fighter's move is narrated (:mod:`.athlete`).
            if base is not None:
                assert feature is not None  # noqa: S101 — a stated move, no route
                raise AdjudicationRefusal(
                    RefusalKind.INVALID_SELECTION,
                    f"{name} on the scene's map names its squares "
                    f"({feature.route_field}), not {feature.move_field}",
                )
            continue
        if base is None:
            raise _refuse(
                f"{name} moves the character on the scene's map, and no map is "
                "read this Turn"
            )
        if document is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                f"{name} is made in an encounter turn, and no turn coordination "
                "is read",
            )
        if proposal.visibility is RollVisibility.HIDDEN:
            # The token's move would tell the party the hidden hit landed and
            # dealt Sneak Attack (the knockout policy's reasoning).
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{name} moves the character in sight, which would reveal a "
                "hidden attack's hit: make the attack shown",
            )
        rogue = actor_of[index]
        if any(
            p.weapon_attack is not None
            and p.weapon_attack.steady_aim
            and _same(actor_of.get(i), rogue)
            for i, p in enumerate(proposals[: index + 1])
        ):
            raise _aimed(feature)
        # shortcut: each shape below would need the move re-planned on a map
        # another staged plan changes after it; lift with that staging.
        if not all(_ends_turn(p, rogue) for p in proposals[index + 1 :]):
            raise _refuse(
                f"{proposal.check_label!r} states {name}, and operations after "
                "it are read on the map before the move: make it the Turn's "
                "last operation (the mover's own end_turn may follow), and "
                "propose what follows, such as Extra Attack's next attack, in "
                "the next Turn"
            )
        if pushes:
            raise _refuse(
                f"{name} and a push on the map in one Turn are not staged "
                "together yet: push in a Turn of its own"
            )
        if hero_paused:
            raise _refuse(
                "the Sojourner's own move this Turn waits on an Opportunity "
                f"Attack, and {name} after it is not staged with its rest: "
                "state it in a Turn of its own"
            )
        before = tuple(moves[i] for i in sorted(moves) if i < index)
        if any(m.pause or m.exits or m.triggers for m in before):
            # A move an answer may stop or lapse: the map the move is
            # planned on might never be staged, or the Turn resumes on it.
            raise _refuse(
                "a creature's move earlier in this Turn waits on a Reaction, and "
                f"{name} after it is not planned on what that leaves: state it "
                "in a Turn of its own"
            )
        out[index] = plan(planner, rogue, route, document, before, feature=feature)
    return out


def _unnamed_on_map(proposal: RollProposal, mover: Any) -> None:
    """On a mapped scene, refuse a holder's operation whose half-Speed move
    the moment could offer but which names neither squares nor the
    player's advance decline: the move can't be planned after the die."""
    if mover is None or getattr(mover, "index", None) is None:
        return
    planned = athlete.prepare(proposal, mover)
    if planned is None or not planned.unstated_offer:
        return
    feature = planned.feature
    raise AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION,
        f"{proposal.check_label!r} may offer {feature.name}'s move "
        f"({feature.moment}), and on the scene's map it names the squares the "
        f"player would move through ({feature.route_field}), asked only at "
        f"that moment, or {feature.move_field} false when they decline it in "
        "advance. Squares are named on the Turn's last operation, so a "
        "holder's earlier attack declines it or moves to the next Turn",
    )


def _ends_turn(proposal: RollProposal, rogue: Any) -> bool:
    """Whether *proposal* ends *rogue*'s own turn: it reads no map, so it
    may follow the Withdraw it is staged after."""
    ref = proposal.subject
    return (
        proposal.operation == "end_turn"
        and ref is not None
        and ref.kind == "character"
        and ref.subject_id == rogue.subject_id
    )


def _same(actor: Any, rogue: Any) -> bool:
    return actor is not None and actor.subject_id == rogue.subject_id


def kept(
    planned: Mapping[int, CreatureMovePlan], records: Sequence[Any]
) -> tuple[CreatureMovePlan, ...]:
    """The planned Withdraws whose records paid for them."""
    return tuple(
        planned[i] for i in sorted(planned) if i < len(records) and withdrew(records[i])
    )
