"""Burning -- #231 M2 gear (``glossary.burning``, typed since C27).

The effective binding's own components:

* ``burning_damage``: a typed damage fact (1d4 Fire) that ``recurs`` at the
  start of each of the burning subject's turns. Rolled by code on its
  ``begin_turn`` edge (:func:`at_turn_start`), before any death save.
* ``self_extinguish``: the subject takes the typed action and gains the
  typed condition (Prone) to end it (``burning`` operation, ``self``).
* ``ambient_extinguish``: something around the subject ends it (doused,
  submerged). Whether that happened is the GameMaster's statement
  (``burning`` operation, ``ambient``); no cost.

Burning is kept as one active effect per subject (``burning:<subject id>``);
starting it again while it burns changes nothing (it does not stack).
"""

from __future__ import annotations

import json
from typing import Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ActionEconomyFact,
    ConditionEffectFact,
    ConditionKind,
    DamageFact,
    RecurrenceBoundary,
    RollActor,
)
from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource
from afterworlds.models.enums import ConditionVisibility, RollPurpose
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = ["at_turn_start", "burning", "cost", "start", "take"]

BURNING = "glossary.burning"
DAMAGE = "burning_damage"
PREFIX = "burning:"


def _refuse(detail: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION) -> Any:
    return AdjudicationRefusal(kind, detail)


def _component(index: Any, key: str) -> Any:
    found = index.component(BURNING, key) if index is not None else None
    if found is None:
        raise _refuse(f"{BURNING}/{key} is untyped", RefusalKind.MISSING_AUTHORITY)
    return found


def _one(found: Any, kind: type) -> Any:
    facts = [f.fact for f in found.facts if isinstance(f.fact, kind)]
    if len(facts) != 1:
        raise _refuse(
            f"{BURNING}/{found.semantic_key} types no single {kind.__name__}",
            RefusalKind.MISSING_AUTHORITY,
        )
    return facts[0]


def _effect(
    subject: TurnSubject, op: Literal["apply_effect", "end_effect"], value: str
) -> SheetEffect:
    from afterworlds.pipeline.rpg.attacks import subject_key

    return SheetEffect(
        target="burning",
        operation=op,
        value_json=value,
        subject_kind=subject_key(subject)[0],  # type: ignore[arg-type]
        subject_id=subject.subject_id,
    )


def burning(subject: TurnSubject) -> ActiveEffect | None:
    return next(
        (
            e
            for e in subject.stored.state.active_effects or ()
            if e.instance_id.startswith(PREFIX)
        ),
        None,
    )


def start(subject: TurnSubject) -> list[SheetEffect]:
    """*subject* starts Burning, unless it already burns (it doesn't stack)."""
    _component(subject.index, DAMAGE)
    if burning(subject) is not None:
        return []
    effect = ActiveEffect(
        instance_id=f"{PREFIX}{subject.subject_id}",
        source=GrantSource(record_key=BURNING, component_key=DAMAGE),
        concentration=False,
    )
    return [_effect(subject, "apply_effect", effect.model_dump_json())]


def _end(subject: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return _effect(
        subject, "end_effect", json.dumps({"instance_id": effect.instance_id})
    )


def at_turn_start(
    subject: TurnSubject, dice: Any
) -> tuple[list[SheetEffect], dict[str, object] | None]:
    """The typed damage Burning deals at the start of the burning subject's
    turn (``recurs``: start of turn, whose: subject), or nothing."""
    from afterworlds.pipeline.rpg.damage import (
        preflight,
        take_damage,
        with_relentless_rage,
        with_undead_fortitude,
    )
    from afterworlds.pipeline.rpg.dice import RollRequest, request

    if burning(subject) is None:
        return [], None
    if subject.index is None:
        raise _refuse("the binding was not resolved", RefusalKind.MISSING_AUTHORITY)
    # Certified as Burning's own operation, so the edge's pin is untouched.
    certificate = certify(Operation.BURNING, subject.index)
    found = _component(subject.index, DAMAGE)
    recurs = found.recurs
    if (
        recurs is None
        or recurs.boundary is not RecurrenceBoundary.START_OF_TURN
        or recurs.whose is not RollActor.SUBJECT
    ):
        raise _refuse(
            f"{BURNING}/{DAMAGE} types no start-of-turn recurrence",
            RefusalKind.MISSING_AUTHORITY,
        )
    fact: DamageFact = _one(found, DamageFact)
    dice_terms = fact.dice
    if dice_terms is None:
        raise _refuse(f"{BURNING}/{DAMAGE} has no dice", RefusalKind.MISSING_AUTHORITY)
    most = dice_terms.count * int(dice_terms.die.value[1:]) + dice_terms.modifier
    preflight(subject, fact.damage_type, relentless=True, most=most)
    from afterworlds.pipeline.rpg.attacks import subject_key

    drawn = request(
        dice,
        f"{dice_terms.count}{dice_terms.die.value}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=subject_key(subject),
            label="Burning damage",
            modifiers=(),
            source_refs=(f"{BURNING}/{DAMAGE}",),
        ),
    )
    amount = max(0, drawn.chosen + dice_terms.modifier)
    hit = take_damage(
        subject, amount, fact.damage_type, critical=False, relentless=True
    )
    hit = with_relentless_rage(subject, hit, dice)
    hit = with_undead_fortitude(
        subject, hit, dice, critical=False, parts=((amount, fact.damage_type),)
    )
    return list(hit.effects), {
        "certificate": certificate.as_json(),
        "source": f"{BURNING}/{DAMAGE}",
        "damage_type": fact.damage_type.value,
        "damage_rolled": amount,
        "raw_rolls": list(drawn.raw_rolls),
        "damage": hit.provenance(),
    }


def cost(proposal: RollProposal) -> ActionCost | None:
    """What putting it out spends: the typed action (``self``), or nothing."""
    sel = proposal.burning
    return ActionCost.ACTION if sel is not None and sel.how == "self" else None


def take(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> tuple[tuple[SheetEffect, ...], str]:
    """Put out a subject's Burning: its own action and Prone, or the
    GameMaster's stated surroundings. Refuses before any effect."""
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.ids import new_id

    sel = proposal.burning
    if sel is None:
        raise _refuse("a burning proposal names the subject and how it ends")
    if character.index is None:
        raise _refuse("the binding was not resolved", RefusalKind.MISSING_AUTHORITY)
    certificate = certify(Operation.BURNING, character.index)
    ref = sel.subject
    subject: TurnSubject | None = (
        character
        if ref.kind == "character" and ref.subject_id == character.subject_id
        else subjects.get((ref.kind, str(ref.subject_id)))
    )
    if subject is None:
        raise _refuse("the burning subject is read for this Turn")
    lit = burning(subject)
    if lit is None:
        raise _refuse("the subject is not Burning")
    key = "self_extinguish" if sel.how == "self" else "ambient_extinguish"
    found = _component(subject.index, key)
    effects = [_end(subject, lit)]
    if sel.how == "self":
        economy: ActionEconomyFact = _one(found, ActionEconomyFact)
        blocked = cannot_act(subject, economy.cost)
        if blocked:
            raise _refuse(f"the subject cannot take its action ({blocked})")
        prone: ConditionEffectFact = _one(found, ConditionEffectFact)
        if prone.condition is not ConditionKind.PRONE:
            raise _refuse(f"{BURNING}/{key} types an unread condition")
        already = any(
            c.condition is ConditionKind.PRONE
            for c in subject.stored.state.conditions or ()
        )
        if not already:
            from afterworlds.pipeline.rpg.attacks import subject_key

            effects.append(
                SheetEffect(
                    target=ConditionKind.PRONE.value,
                    operation="apply_condition",
                    value_json=json.dumps(
                        {
                            "instance_id": new_id(),
                            "condition": ConditionKind.PRONE.value,
                            "visibility": ConditionVisibility.VISIBLE.value,
                            "source": {"record_key": BURNING, "component_key": key},
                        }
                    ),
                    subject_kind=subject_key(subject)[0],  # type: ignore[arg-type]
                    subject_id=subject.subject_id,
                )
            )
    return tuple(effects), json.dumps(
        {
            "operation": Operation.BURNING.value,
            "certificate": certificate.as_json(),
            "burning": {
                "result": "extinguished",
                "how": sel.how,
                "source": f"{BURNING}/{key}",
                "prone": sel.how == "self",
            },
        },
        sort_keys=True,
    )
