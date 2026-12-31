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
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import CreatureMoveSelection, RollProposal, SubjectRef
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_moves import CreatureMovePlan

#: The Cunning Strike result of an attack whose Withdraw was paid.
WITHDREW = "withdrew"
#: The turn use that attack's record takes on the Rogue's own turn: the
#: Withdraw moved it though it spent no movement, so a later Steady Aim
#: ("haven't moved during this turn") is refused.
MOVED = "classes.rogue.cunning_strike/withdraw_moved"


def route_of(proposal: RollProposal) -> tuple[str, ...] | None:
    """The Withdraw route *proposal* names, else ``None``."""
    sel = proposal.weapon_attack
    if sel is None or sel.cunning_strike != "withdraw":
        return None
    return sel.withdraw_route


def withdrew(record: Any) -> bool:
    """Whether *record* (a resolved weapon attack) paid for Withdraw."""
    data = json.loads(getattr(record, "modifiers_json", None) or "{}")
    riders = data.get("riders") if isinstance(data, dict) else None
    struck = riders.get("cunning_strike") if isinstance(riders, dict) else None
    return (
        isinstance(struck, dict)
        and struck.get("option") == "withdraw"
        and struck.get("result") == WITHDREW
    )


def plan(
    planner: Any,
    rogue: Any,
    route: tuple[str, ...],
    document: Any,
    before: tuple[CreatureMovePlan, ...] = (),
) -> CreatureMovePlan:
    """*rogue*'s Withdraw along *route*, planned by *planner* (the Turn's
    creature planner) on the map *before* leaves; refuses as it does, and
    while Steady Aim holds the Rogue's Speed at 0 (half of 0 is no move)."""
    from afterworlds.pipeline.rpg import riders

    if riders.holds(rogue.stored.state, riders.STEADY_AIM) is not None:
        raise _aimed()
    selection = CreatureMoveSelection(
        mover=SubjectRef(kind="character", subject_id=rogue.subject_id),
        route=route,
    )
    planned: CreatureMovePlan = planner(
        selection, rogue, 0, document, before, withdraw=True
    )
    return planned


def _aimed() -> AdjudicationRefusal:
    return AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION,
        "Steady Aim leaves the Rogue's Speed 0 this turn, so Withdraw has no "
        "half Speed to move",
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
    """Each Withdraw in *proposals* planned before any die, by index;
    *actor_of* names each one's Rogue as the Turn read it. Refuses, before
    any die: no map (*planner* ``None``), a Steady Aim by the same Rogue
    this turn (its Speed is 0), or an interim shape below."""
    out: dict[int, CreatureMovePlan] = {}
    for index, proposal in enumerate(proposals):
        route = route_of(proposal)
        if index < delivered or route is None:
            continue
        base = getattr(planner, "base", None) if planner is not None else None
        if base is None:
            raise _refuse(
                "Cunning Strike's Withdraw moves the Rogue on the scene's map, "
                "and no map is read this Turn"
            )
        if document is None:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_STATE,
                "Cunning Strike's Withdraw is made in an encounter turn, and no "
                "turn coordination is read",
            )
        if proposal.visibility is RollVisibility.HIDDEN:
            # The token's move would tell the party the hidden hit landed and
            # dealt Sneak Attack (the knockout policy's reasoning).
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                "Cunning Strike's Withdraw moves the Rogue in sight, which would "
                "reveal a hidden attack's hit: make the attack shown",
            )
        rogue = actor_of[index]
        if any(
            p.weapon_attack is not None
            and p.weapon_attack.steady_aim
            and _same(actor_of.get(i), rogue)
            for i, p in enumerate(proposals[: index + 1])
        ):
            raise _aimed()
        # shortcut: each shape below would need the Withdraw re-planned on a
        # map another staged plan changes after it; lift with that staging.
        if not all(_ends_turn(p, rogue) for p in proposals[index + 1 :]):
            raise _refuse(
                f"{proposal.check_label!r} withdraws the Rogue, and operations "
                "after it are read on the map before the move: make it the "
                "Turn's last operation (the Rogue's own end_turn may follow)"
            )
        if pushes:
            raise _refuse(
                "a Withdraw and a push on the map in one Turn are not staged "
                "together yet: push in a Turn of its own"
            )
        if hero_paused:
            raise _refuse(
                "the Sojourner's own move this Turn waits on an Opportunity "
                "Attack, and a Withdraw after it is not staged with its rest: "
                "withdraw in a Turn of its own"
            )
        before = tuple(moves[i] for i in sorted(moves) if i < index)
        if any(m.pause or m.exits or m.triggers for m in before):
            # A move an answer may stop or lapse: the map the Withdraw is
            # planned on might never be staged, or the Turn resumes on it.
            raise _refuse(
                "a creature's move earlier in this Turn waits on a Reaction, and "
                "a Withdraw after it is not planned on what that leaves: "
                "withdraw in a Turn of its own"
            )
        out[index] = plan(planner, rogue, route, document, before)
    return out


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
