"""Weapon masteries' standing effects — CRD Issue 15c.

Sap, Slow and Vex leave an active effect that lasts until an edge of the
wielder's turn (contract G2). Each is reviewed for every roll it could touch:

* Sap — its holder's next attack roll has Disadvantage, then it is spent;
* Vex — its holder's next attack roll against the named creature has
  Advantage, then it is spent;
* Slow — a Speed reduction only; no roll.

Every other active effect still refuses the rolls it could change
(:func:`other_effects`). The masteries a weapon attack executes are in
:mod:`.attacks`.
"""

from __future__ import annotations

import json
from typing import Literal

from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject

__all__ = [
    "MASTERY_EFFECTS",
    "attack_effects",
    "expiring",
    "new_effect",
    "other_effects",
    "reference",
]

_SAP, _SLOW, _VEX = (f"equipment.weapons.{m}" for m in ("sap", "slow", "vex"))
#: The masteries whose standing effects are executed where they apply.
MASTERY_EFFECTS: frozenset[str] = frozenset({_SAP, _SLOW, _VEX})
#: #231 M2 everyday: other reviewed effects, executed only where they apply:
#: Help on its enemy changes an ally's attack roll against it, read by
#: :func:`.everyday.help_effects` (weapon attacks; no creature is an ally).
#: #231 M2 martial: a resisted Stunning Strike (the next attack roll against
#: its holder, :mod:`.attacks`) and Open Hand's Addle (no Opportunity
#: Attacks, :func:`.creature_moves._can_react`) change none of its holder's.
EXECUTED_ELSEWHERE: frozenset[str] = frozenset(
    {
        "glossary.help",
        "classes.monk.stunning_strike",
        "classes.monk.warrior_of_the_open_hand.open_hand_technique",
        # #231 M2 (:mod:`.species_traits`): Draconic Flight and Large Form,
        # read where they act (Speed, size, Strength checks); Stonecunning's
        # Tremorsense changes no executed roll (no sense is modelled).
        "character_origins.dragonborn",
        "character_origins.goliath",
        "character_origins.dwarf",
        # #231 M2 gear (:mod:`.don_doff`): a change of armor in progress
        # changes no roll; worn is the item's ``equipped`` flag.
        "equipment.armor.category",
        # #231 M2 riders (:mod:`.riders`): Reckless Attack changes attack
        # rolls only (its holder's, :mod:`.attacks`; against it, there and
        # :mod:`.creature_attacks`); Steady Aim's Speed 0 holds the hero's
        # movement (:mod:`.spatial_turn`) and changes no roll.
        "classes.barbarian.reckless_attack",
        "classes.rogue.steady_aim",
        # #231 M2 Paladin (:mod:`.channel_divinity`): Divine Sense changes no
        # roll; Sacred Weapon changes only its weapon's attacks (:mod:`.attacks`).
        "classes.paladin.channel_divinity",
        "classes.paladin.oath_of_devotion.sacred_weapon",
    }
)


#: #231 M2 gear (:mod:`.light`): a lit source or lowered hood changes no
#: roll (light is the GameMaster's statement to :mod:`.vision`). By instance,
#: since a Lamp's record is the whole Adventuring Gear record. Oil's extra
#: Fire damage is :func:`.damage.take_damage`'s; a placed hazard and the
#: Speed 0 it leaves are :mod:`.hazards`' (Speed read by the movers).
EXECUTED_INSTANCES = (
    "light:",
    "hood:",
    "burning:",
    "antitoxin:",
    "poison:",
    "oil:",
    "hazard:",
    "hazard_speed:",
)


#: The Slow mastery's standing effect, as :func:`new_effect` records it.
SLOW_SOURCE = (_SLOW, "slow")


def slow_ft(subject: TurnSubject) -> int | None:
    """The Slow mastery's Speed reduction on *subject*: 0 when none stands;
    its typed reduction per standing Slow, never past its typed maximum
    (equipment.md: hit several times, the reduction doesn't exceed 10 ft);
    ``None`` when one stands but the binding types neither."""
    standing = sum(
        (e.source.record_key, e.source.component_key) == SLOW_SOURCE
        for e in subject.stored.state.active_effects or ()
    )
    if not standing:
        return 0
    if subject.index is None:
        return None
    from afterworlds.ingestion.mechanical.representation import MasteryEffectFact
    from afterworlds.pipeline.rpg.defense import facts_of

    rules = [
        f
        for f in facts_of(subject.index, *SLOW_SOURCE)
        if isinstance(f, MasteryEffectFact)
    ]
    if len(rules) != 1:
        return None
    per, most = rules[0].speed_reduction_ft, rules[0].maximum_reduction_ft
    if not (isinstance(per, int) and per > 0 and isinstance(most, int) and most > 0):
        return None
    return min(per * standing, most)


def other_effects(subject: TurnSubject) -> tuple[ActiveEffect, ...]:
    """*subject*'s active effects that are not a reviewed mastery effect."""
    return tuple(
        e
        for e in subject.stored.state.active_effects or ()
        if e.source.record_key not in MASTERY_EFFECTS | EXECUTED_ELSEWHERE
        and not e.instance_id.startswith(EXECUTED_INSTANCES)
    )


def _kind(subject: TurnSubject) -> Literal["character", "creature"]:
    return "creature" if isinstance(subject, TurnCreature) else "character"


def reference(subject: TurnSubject) -> SubjectReference:
    return SubjectReference(kind=_kind(subject), subject_id=subject.subject_id)


def new_effect(
    holder: TurnSubject,
    mastery: str,
    wielder: TurnSubject,
    boundary: str,
    coordination: TurnCoordination | None,
    target: TurnSubject | None = None,
) -> SheetEffect:
    """The effect that adds *mastery*'s standing effect to *holder*, lasting
    until the *boundary* (``start``/``end``) of the wielder's next turn."""
    of = reference(wielder)
    active = coordination.active if coordination is not None else None
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(
            record_key=f"equipment.weapons.{mastery}", component_key=mastery
        ),
        concentration=False,
        caster=of,
        targets=(reference(target),) if target is not None else None,
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(
                boundary=boundary,  # type: ignore[arg-type]
                of=of,
                created_in_turn=(
                    active.instance
                    if active is not None and active.subject == of
                    else None
                ),
            ),
        ),
    )
    return SheetEffect(
        target=mastery,
        operation="apply_effect",
        value_json=effect.model_dump_json(),
        subject_kind=_kind(holder),
        subject_id=holder.subject_id,
    )


def _end(holder: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return SheetEffect(
        target=effect.source.record_key.removeprefix("equipment.weapons."),
        operation="end_effect",
        value_json=json.dumps({"instance_id": effect.instance_id}),
        subject_kind=_kind(holder),
        subject_id=holder.subject_id,
    )


def attack_effects(
    attacker: TurnSubject, target: TurnSubject
) -> tuple[list[str], list[str], list[SheetEffect]]:
    """Advantage and Disadvantage the attacker's mastery effects give this
    attack roll, and the effects that spend them."""
    advantage: list[str] = []
    disadvantage: list[str] = []
    spent: list[SheetEffect] = []
    target_ref = reference(target)
    for effect in attacker.stored.state.active_effects or ():
        key = effect.source.record_key
        if key == _SAP:
            disadvantage.append(f"{_SAP}/sap")
            spent.append(_end(attacker, effect))
        elif key == _VEX and target_ref in (effect.targets or ()):
            advantage.append(f"{_VEX}/vex")
            spent.append(_end(attacker, effect))
    return advantage, disadvantage, spent


def expiring(
    subject: TurnSubject, kind: str, of: SubjectReference, instance: int
) -> list[SheetEffect]:
    """The effects that end *subject*'s turn-bounded effects and conditions at
    this edge: a ``start`` boundary at the next ``begin`` of *of*; an ``end``
    boundary at the end of a turn of *of* after the one it began in."""
    out = []
    state = subject.stored.state
    held: list[ActiveEffect | ConditionInstance] = [
        *(state.active_effects or ()),
        *(state.conditions or ()),
    ]
    for item in held:
        turn = item.ends.turn if item.ends is not None else None
        if turn is None or turn.of != of:
            continue
        due = (kind == "begin" and turn.boundary == "start") or (
            kind == "end"
            and turn.boundary == "end"
            and (turn.created_in_turn is None or instance > turn.created_in_turn)
        )
        if not due:
            continue
        if isinstance(item, ActiveEffect):
            out.append(_end(subject, item))
        else:
            out.append(
                SheetEffect(
                    target=item.condition.value,
                    operation="clear_condition",
                    value_json=json.dumps({"instance_id": item.instance_id}),
                    subject_kind=_kind(subject),
                    subject_id=subject.subject_id,
                )
            )
    return out
