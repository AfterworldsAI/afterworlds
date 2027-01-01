"""Gear used on oneself or one's weapon -- #231 M2 gear (``gear_use``).

The binding's typed ``gear_rule`` facts (schema 40, by rule):

* Antitoxin, ``drink_for_condition_save_advantage``: drinking a vial (its
  typed cost, a Bonus Action) gives Advantage on saving throws to avoid or
  end the typed condition (Poisoned) for its typed time (an hour). Read by
  :func:`advantage` from :func:`.saves.prepare`: a save whose causing
  effect imposes that condition (a repeat save to end it passes it too).
* Basic Poison, ``coat_weapon_or_ammunition``: a vial (its typed cost, a
  Bonus Action) coats one weapon or up to the typed number of ammunition
  pieces. ``coated_hit_extra_damage``: a hit with it dealing one of the
  typed damage types deals the typed extra dice (1d4 Poison).
  ``coating_potency``: it lasts its typed time (a minute) or until its
  damage is dealt. Read by :func:`coating` from :func:`.attacks.roll`.

Time is the GameMaster's attested total per instance (Owner ruling A),
never derived from rounds; at the typed duration the effect ends.

shortcut: coated ammunition is spent first from its stack (one coating per
attack); record which pieces when play needs mixed volleys.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    GearRuleFact,
)
from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.services.dnd5e_state.turn import (
    ITEM_QUANTITY,
    TurnCharacter,
    TurnSubject,
)

__all__ = ["advantage", "coating", "cost", "spend_coating", "take"]

ANTITOXIN = ("equipment.adventuring_gear.antitoxin", "antitoxin")
POISON = ("equipment.adventuring_gear.poison_basic", "poison_basic")
SECONDS = {"hour": 3600, "minute": 60}


def _refuse(detail: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION) -> Any:
    return AdjudicationRefusal(kind, detail)


def _rule(index: Any, where: tuple[str, str], rule: str) -> Any | None:
    found = index.component(*where) if index is not None else None
    facts = [
        ef.fact
        for ef in (found.facts if found else ())
        if isinstance(ef.fact, GearRuleFact) and ef.fact.rule == rule
    ]
    return facts[0] if len(facts) == 1 else None


def _typed(index: Any, where: tuple[str, str], rule: str) -> Any:
    fact = _rule(index, where, rule)
    if fact is None:
        raise _refuse(
            f"{where[0]}/{where[1]} types no single {rule} under this binding",
            RefusalKind.MISSING_AUTHORITY,
        )
    return fact


def _seconds(lasts: Any) -> int:
    unit = str(
        getattr(getattr(lasts, "unit", None), "value", getattr(lasts, "unit", ""))
    )
    if unit not in SECONDS or not isinstance(getattr(lasts, "amount", None), int):
        raise _refuse("the effect's duration is untyped", RefusalKind.MISSING_AUTHORITY)
    return int(lasts.amount) * SECONDS[unit]


def _mine(subject: TurnSubject, prefix: str) -> list[ActiveEffect]:
    return [
        e
        for e in subject.stored.state.active_effects or ()
        if e.instance_id.startswith(prefix)
    ]


def _effect(
    character: TurnSubject, op: Literal["apply_effect", "end_effect"], value: str
) -> SheetEffect:
    from afterworlds.pipeline.rpg.attacks import subject_key

    return SheetEffect(
        target="gear_use",
        operation=op,
        value_json=value,
        subject_kind=subject_key(character)[0],  # type: ignore[arg-type]
        subject_id=character.subject_id,
    )


def _end(character: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return _effect(
        character, "end_effect", json.dumps({"instance_id": effect.instance_id})
    )


def advantage(subject: TurnSubject, imposes: frozenset[ConditionKind]) -> list[str]:
    """Antitoxin's Advantage source for a save against what it names."""
    if not imposes or not _mine(subject, "antitoxin:"):
        return []
    fact = _rule(subject.index, ANTITOXIN, "drink_for_condition_save_advantage")
    if fact is None:
        return []
    kind = ConditionKind(getattr(fact.condition, "value", fact.condition))
    return [f"{ANTITOXIN[0]}/{ANTITOXIN[1]}"] if kind in imposes else []


def coating(
    actor: TurnSubject, item_ids: tuple[Any, ...], damage_type: str
) -> tuple[ActiveEffect, Any] | None:
    """A Basic Poison coating on an item this attack uses, and its typed
    extra dice, when the attack's damage type is one it adds to."""
    coats = [
        e
        for e in _mine(actor, "poison:")
        if e.item_id is not None and e.item_id in item_ids
    ]
    if not coats:
        return None
    fact = _typed(actor.index, POISON, "coated_hit_extra_damage")
    types = {str(getattr(t, "value", t)) for t in fact.on_damage_types}
    return (coats[0], fact) if damage_type in types else None


def spend_coating(actor: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    """Its damage dealt: this coating ends (``coating_potency``)."""
    return _end(actor, effect)


def cost(proposal: RollProposal) -> str | None:
    sel = proposal.gear_use
    return None if sel is None or sel.mode == "elapsed" else "bonus_action"


def _held(character: TurnCharacter, item_id: Any, what: str) -> Any:
    item = next((i for i in character.items if i.item_id == item_id), None)
    if item is None or item.quantity < 1:
        raise _refuse(f"name {what} the character holds")
    return item


def _spend(character: TurnCharacter, item: Any) -> SheetEffect:
    return SheetEffect(
        target=ITEM_QUANTITY,
        operation="delta",
        value_json=json.dumps({"item_id": str(item.item_id), "spend": 1}),
        subject_kind="character",
        subject_id=character.subject_id,
    )


def take(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject] | None = None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """Drink Antitoxin, coat a weapon or ammunition with Basic Poison, or
    attest the time one has lasted (Oil on a creature too, which *sel.subject*
    names among *subjects*). Refuses before any effect."""
    sel = proposal.gear_use
    if sel is None:
        raise _refuse("gear_use names the item and what is done")
    index = character.index
    if index is None:
        raise _refuse("the binding was not resolved", RefusalKind.MISSING_AUTHORITY)
    certificate = certify(Operation.GEAR_USE, index)
    effects: list[SheetEffect] = []
    record: dict[str, object] = {"mode": sel.mode}
    if sel.mode == "drink":
        vial = _held(character, sel.item_id, "a vial of Antitoxin")
        where = (
            vial.record_key,
            vial.component_key or vial.record_key.rsplit(".", 1)[-1],
        )
        if where != ANTITOXIN:
            raise _refuse("only Antitoxin is drunk this way")
        fact = _typed(index, where, "drink_for_condition_save_advantage")
        _seconds(fact.lasts)
        effects += [_end(character, e) for e in _mine(character, "antitoxin:")]
        effects.append(_spend(character, vial))
        drunk = ActiveEffect(
            instance_id=f"antitoxin:{character.subject_id}",
            source=GrantSource(record_key=where[0], component_key=where[1]),
            concentration=False,
            elapsed_seconds=0,
        )
        effects.append(_effect(character, "apply_effect", drunk.model_dump_json()))
        record |= {"result": "drunk", "instance_id": drunk.instance_id}
        authority = where[0]
    elif sel.mode == "coat":
        vial = _held(character, sel.item_id, "a vial of Basic Poison")
        where = (
            vial.record_key,
            vial.component_key or vial.record_key.rsplit(".", 1)[-1],
        )
        if where != POISON:
            raise _refuse("only Basic Poison coats this way")
        fact = _typed(index, where, "coat_weapon_or_ammunition")
        _seconds(_typed(index, where, "coating_potency").lasts)
        coated = _held(character, sel.coated_item_id, "the weapon or ammunition coated")
        from afterworlds.ingestion.mechanical.representation import (
            AmmunitionSupplyFact,
        )
        from afterworlds.pipeline.rpg.defense import facts_of

        # Typed ammunition (``ammunition_supply``), as an attack reads it.
        ammunition = any(
            isinstance(f, AmmunitionSupplyFact)
            for f in facts_of(index, coated.record_key)
        )
        weapon = coated.record_key.startswith("equipment.weapons.") and not ammunition
        limit = fact.ammunition if ammunition else fact.weapons if weapon else None
        if not isinstance(limit, int):
            raise _refuse("Basic Poison coats a weapon or ammunition")
        pieces = sel.pieces
        if pieces > limit or pieces > coated.quantity:
            raise _refuse(
                f"a vial coats at most {limit} of it ({coated.quantity} held)"
            )
        if _mine(character, f"poison:{coated.item_id}"):
            raise _refuse("it is already coated")
        effects.append(_spend(character, vial))
        for n in range(pieces):
            coat = ActiveEffect(
                instance_id=f"poison:{coated.item_id}:{n}",
                source=GrantSource(record_key=where[0], component_key=where[1]),
                concentration=False,
                item_id=coated.item_id,
                elapsed_seconds=0,
            )
            effects.append(_effect(character, "apply_effect", coat.model_dump_json()))
        record |= {"result": "coated", "item_id": str(coated.item_id), "pieces": pieces}
        authority = where[0]
    else:
        att = proposal.attestation
        if att is None or att.elapsed_seconds is None:
            raise _refuse("attest the instance and its total elapsed seconds")
        owner: TurnSubject | None = character
        if sel.subject is not None and sel.subject.subject_id != character.subject_id:
            owner = (subjects or {}).get(
                (sel.subject.kind, str(sel.subject.subject_id))
            )
        if owner is None:
            raise _refuse("whose instance it is is read for this Turn")
        found = [
            e
            for e in owner.stored.state.active_effects or ()
            if e.instance_id == att.instance_id
            and e.instance_id.startswith(("antitoxin:", "poison:", "oil:"))
        ]
        if not found:
            raise _refuse("no Antitoxin, coating or Oil has that instance")
        effect = found[0]
        if att.elapsed_seconds < (effect.elapsed_seconds or 0):
            raise _refuse("the attested total never moves back")
        where = (effect.source.record_key, effect.source.component_key or "")
        if effect.instance_id.startswith("oil:"):
            from afterworlds.pipeline.rpg.thrown import coating

            # Oil dries after its typed minutes (``thrown_item_save.coating``).
            limit = int(coating(owner, effect).dries_after_minutes) * SECONDS["minute"]
        else:
            rule = (
                "drink_for_condition_save_advantage"
                if where == ANTITOXIN
                else "coating_potency"
            )
            limit = _seconds(_typed(index, where, rule).lasts)
        # Every piece of one coating shares its time.
        group = (
            _mine(owner, effect.instance_id.rsplit(":", 1)[0])
            if effect.instance_id.startswith("poison:")
            else [effect]
        )
        for e in group:
            effects.append(_end(owner, e))
            if att.elapsed_seconds < limit:
                kept = e.model_copy(update={"elapsed_seconds": att.elapsed_seconds})
                effects.append(_effect(owner, "apply_effect", kept.model_dump_json()))
        record |= {
            "result": "lasting" if att.elapsed_seconds < limit else "ended",
            "elapsed_seconds": att.elapsed_seconds,
            "limit_seconds": limit,
        }
        authority = where[0]
    return tuple(effects), json.dumps(
        {
            "operation": Operation.GEAR_USE.value,
            "certificate": certificate.as_json(),
            "authorities": {"item": certify_template(index, authority)},
            "gear_use": record,
        },
        sort_keys=True,
    )
