"""Light sources in play -- #231 M2 gear (``light_source``).

Everything is the binding's typed gear (schema 40, recorded in C28):

* ``light_emission`` on the source: its Bright Light radius and Dim Light
  beyond (a Bullseye Lantern's as a Cone), and how long it lasts (a Candle's
  or Torch's hour) or the fuel it burns (a Lamp's or Lantern's Oil).
* ``kindling`` on the Tinderbox: lighting a Candle, Lamp, Lantern or Torch
  with it takes a Bonus Action. Lighting without a held Tinderbox is not
  typed, so it is refused.
* ``fuel_duration`` on Oil: a flask burns 6 hours in a Lamp or Lantern, not
  necessarily at once (``cumulative``); putting it out is the Utilize action.
  The oil left in a Lamp or Lantern is kept on that item, in seconds
  (``charges_remaining``); lighting one with none left spends a held flask.
* ``light_mode`` on the Hooded Lantern: lowering or raising the hood is a
  Bonus Action, lowered giving Dim Light in its typed radius.

Time is the GameMaster's (Owner ruling A): the total seconds a source has
burned are attested for its instance (``light:<item id>``), never derived
from rounds; a total never moves back. At the typed duration the source goes
out: a Candle or Torch is used up (one of the held stack), a Lamp's or
Lantern's oil is gone. A Candle or Torch has no typed way to be put out, so
it is refused.

Which spaces are bright or dim stays the GameMaster's statement to
:mod:`.vision` (the scene lists what burns and its radii).

shortcut: one lit source per held stack (``light:<item id>``); split a
stack of Torches into items when play lights two at once.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    FuelDurationFact,
    KindlingFact,
    LightEmissionFact,
    LightModeFact,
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
from afterworlds.services.dnd5e_state.turn import ITEM_QUANTITY, TurnCharacter

__all__ = ["burning", "cost", "take"]

GEAR = "equipment.adventuring_gear"
TINDERBOX = (GEAR, "tinderbox")
OIL = (GEAR, "oil")
HOURS = {"hour": 3600, "minute": 60}


def _refuse(detail: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION) -> Any:
    return AdjudicationRefusal(kind, detail)


def _where(item: Any) -> tuple[str, str]:
    return item.record_key, item.component_key or item.record_key.rsplit(".", 1)[-1]


#: The schema-40 class of each family read here.
_CLASSES: dict[str, type] = {
    "light_emission": LightEmissionFact,
    "kindling": KindlingFact,
    "fuel_duration": FuelDurationFact,
    "light_mode": LightModeFact,
}


def _typed(index: Any, where: tuple[str, str], family: str) -> list[Any]:
    found = index.component(*where)
    return [
        ef.fact
        for ef in (found.facts if found else ())
        if isinstance(ef.fact, _CLASSES[family])
    ]


def _one(index: Any, where: tuple[str, str], family: str) -> Any:
    facts = _typed(index, where, family)
    if len(facts) != 1:
        raise _refuse(
            f"{where[0]}/{where[1]} types no single {family} under this binding",
            RefusalKind.MISSING_AUTHORITY,
        )
    return facts[0]


def _held(character: TurnCharacter, item_id: Any, what: str) -> Any:
    item = next((i for i in character.items if i.item_id == item_id), None)
    if item_id is None or item is None:
        raise _refuse(f"name a {what} the character holds")
    return item


def _instance(item: Any) -> str:
    return f"light:{item.item_id}"


def _hood(item: Any) -> str:
    return f"hood:{item.item_id}"


def burning(character: Any, prefix: str = "light:") -> list[ActiveEffect]:
    """*character*'s lit sources (or lowered hoods, *prefix* ``hood:``)."""
    return [
        e
        for e in character.stored.state.active_effects or ()
        if e.instance_id.startswith(prefix)
    ]


def shown(subject: Any) -> list[dict[str, Any]]:
    """What *subject* has burning, for the GameMaster's scene: its typed
    radii (the hood's Dim Light when lowered), time burned and oil left."""
    index = subject.index
    if index is None:
        return []
    hoods = {e.instance_id for e in burning(subject, "hood:")}
    out = []
    for e in burning(subject):
        item = next((i for i in subject.items if i.item_id == e.item_id), None)
        if item is None:
            continue
        where = _where(item)
        emits = _typed(index, where, "light_emission")
        if len(emits) != 1:
            continue
        row: dict[str, Any] = {
            "item_id": str(item.item_id),
            "item": f"{where[0]}/{where[1]}",
            "bright_radius_ft": emits[0].bright_radius_ft,
            "dim_beyond_ft": emits[0].dim_beyond_ft,
            "elapsed_seconds": e.elapsed_seconds,
        }
        if getattr(emits[0], "cone", False):
            row["cone"] = True
        if item.charges_remaining is not None:
            row["oil_left_seconds"] = item.charges_remaining
        if _hood(item) in hoods:
            modes = _typed(index, where, "light_mode")
            row |= {"bright_radius_ft": 0, "dim_beyond_ft": 0, "hood_lowered": True}
            if len(modes) == 1:
                row["dim_radius_ft"] = modes[0].dim_radius_ft
        out.append(row)
    return out


def _fuelled(index: Any, where: tuple[str, str]) -> Any | None:
    """Oil's typed burn in this source, or ``None`` when it burns none."""
    for fact in _typed(index, OIL, "fuel_duration"):
        if any(
            (r.record_key, r.component_key) == where
            for r in getattr(fact, "in_any_of", ())
        ):
            return fact
    return None


def cost(proposal: RollProposal) -> str | None:
    """The action economy a light-source proposal spends in a tracked
    encounter: ``bonus_action`` (lighting with a Tinderbox; the hood),
    ``action`` (putting out a Lamp or Lantern: Utilize), or ``None``."""
    sel = proposal.light
    if sel is None or sel.mode == "elapsed":
        return None
    return "action" if sel.mode == "extinguish" else "bonus_action"


def _effect(
    character: TurnCharacter,
    op: Literal["apply_effect", "end_effect"],
    value: str,
) -> SheetEffect:
    return SheetEffect(
        target="light_source",
        operation=op,
        value_json=value,
        subject_kind="character",
        subject_id=character.subject_id,
    )


def _item_effect(character: TurnCharacter, value: dict[str, Any]) -> SheetEffect:
    return SheetEffect(
        target=ITEM_QUANTITY,
        operation="delta",
        value_json=json.dumps(value),
        subject_kind="character",
        subject_id=character.subject_id,
    )


def _seconds(proposal: RollProposal, instance: str) -> int | None:
    att = proposal.attestation
    if att is None:
        return None
    if att.instance_id != instance or att.elapsed_seconds is None:
        raise _refuse(
            f"attest the total seconds {instance!r} has burned: attestation "
            "instance_id and elapsed_seconds"
        )
    return att.elapsed_seconds


def take(
    proposal: RollProposal, character: TurnCharacter
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``light_source`` operation's effects and record, or a refusal."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    sel = proposal.light
    if sel is None:
        raise _refuse("light_source names the source and what happens")
    index = character.index
    if index is None:
        raise _refuse("the character's binding was not read", RefusalKind.MISSING_STATE)
    certificate = certify(Operation.LIGHT_SOURCE, index)
    item = _held(character, sel.item_id, "light source")
    where = _where(item)
    emits = _one(index, where, "light_emission")
    fuel = _fuelled(index, where) if getattr(emits, "fuel", None) else None
    lit = next(
        (e for e in burning(character) if e.instance_id == _instance(item)), None
    )
    if sel.mode != "elapsed" and cannot_act(character):
        raise _refuse("the character cannot act")
    effects: list[SheetEffect] = []
    record: dict[str, Any] = {"mode": sel.mode, "item": f"{where[0]}/{where[1]}"}
    if sel.mode == "light":
        if lit is not None:
            raise _refuse("it is already lit")
        box = _held(character, sel.tinderbox_item_id, "Tinderbox")
        if _where(box) != TINDERBOX:
            raise _refuse("tinderbox_item_id names no Tinderbox")
        kindling = _one(index, TINDERBOX, "kindling")
        if str(getattr(kindling, "exposed_fuel_cost", "")) != "bonus_action":
            raise _refuse(
                "the Tinderbox's cost is not typed", RefusalKind.MISSING_AUTHORITY
            )
        if getattr(emits, "fuel", None) is not None:
            if fuel is None:
                raise _refuse(
                    f"no fuel burn is typed for {where[1]}",
                    RefusalKind.MISSING_AUTHORITY,
                )
            left = item.charges_remaining or 0
            if left <= 0:
                oil = _held(character, sel.fuel_item_id, "flask of Oil")
                if _where(oil) != OIL:
                    raise _refuse("fuel_item_id names no flask of Oil")
                left = int(fuel.burns_hours) * 3600
                effects += [
                    _item_effect(character, {"item_id": str(oil.item_id), "spend": 1}),
                    _item_effect(
                        character, {"item_id": str(item.item_id), "charges": left}
                    ),
                ]
                record["oil_spent"] = str(oil.item_id)
            record["burns_seconds"] = left
        else:
            lasts = getattr(emits, "lasts", None)
            unit = str(
                getattr(
                    getattr(lasts, "unit", None), "value", getattr(lasts, "unit", "")
                )
            )
            if lasts is None or unit not in HOURS:
                raise _refuse(
                    f"how long {where[1]} burns is not typed",
                    RefusalKind.MISSING_AUTHORITY,
                )
            record["burns_seconds"] = int(lasts.amount) * HOURS[unit]
        started = _seconds(proposal, _instance(item)) or 0
        effect = ActiveEffect(
            instance_id=_instance(item),
            source=GrantSource(record_key=where[0], component_key=where[1]),
            concentration=False,
            item_id=item.item_id,
            elapsed_seconds=0,
        )
        effects.append(_effect(character, "apply_effect", effect.model_dump_json()))
        record["result"] = "lit"
        if started:
            effects += _burn(character, item, effect, started, record, fuel)
    elif sel.mode == "elapsed":
        if lit is None:
            raise _refuse("it is not lit")
        total = _seconds(proposal, _instance(item))
        if total is None:
            raise _refuse("elapsed names the attestation")
        effects += _burn(character, item, lit, total, record, fuel)
    elif sel.mode == "extinguish":
        if lit is None:
            raise _refuse("it is not lit")
        if (
            fuel is None
            or str(getattr(fuel, "extinguish_action", "")) != "glossary.utilize"
        ):
            raise _refuse(
                f"putting out {where[1]} is not typed; it burns until its time ends",
                RefusalKind.UNSUPPORTED_CAPABILITY,
            )
        total = _seconds(proposal, _instance(item))
        burned = lit.elapsed_seconds or 0 if total is None else total
        if burned < (lit.elapsed_seconds or 0):
            raise _refuse("the attested total never moves back")
        left = max(0, (item.charges_remaining or 0) - burned)
        effects += [
            _item_effect(character, {"item_id": str(item.item_id), "charges": left}),
            _effect(
                character, "end_effect", json.dumps({"instance_id": lit.instance_id})
            ),
            *_hood_off(character, item),
        ]
        record |= {"result": "out", "oil_left_seconds": left}
    else:  # lower_hood / raise_hood
        mode = _typed(index, where, "light_mode")
        if len(mode) != 1:
            raise _refuse(
                f"{where[1]} has no typed hood", RefusalKind.UNSUPPORTED_CAPABILITY
            )
        lowered = burning(character, "hood:")
        down = any(e.instance_id == _hood(item) for e in lowered)
        if sel.mode == "lower_hood":
            if down:
                raise _refuse("the hood is already lowered")
            hood = ActiveEffect(
                instance_id=_hood(item),
                source=GrantSource(record_key=where[0], component_key=where[1]),
                concentration=False,
                item_id=item.item_id,
            )
            effects.append(_effect(character, "apply_effect", hood.model_dump_json()))
        else:
            if not down:
                raise _refuse("the hood is not lowered")
            effects += _hood_off(character, item)
        record["result"] = sel.mode
    # The gear read is subject-specific authority, certified per record.
    records = {where[0], TINDERBOX[0], OIL[0]}
    provenance = {
        "operation": Operation.LIGHT_SOURCE.value,
        "certificate": certificate.as_json(),
        "authorities": {
            f"item:{r}": certify_template(index, r) for r in sorted(records)
        },
        "light_source": record,
    }
    return tuple(effects), json.dumps(provenance, sort_keys=True)


def _hood_off(character: TurnCharacter, item: Any) -> list[SheetEffect]:
    return [
        _effect(character, "end_effect", json.dumps({"instance_id": e.instance_id}))
        for e in burning(character, "hood:")
        if e.instance_id == _hood(item)
    ]


def _burn(
    character: TurnCharacter,
    item: Any,
    lit: ActiveEffect,
    total: int,
    record: dict[str, Any],
    fuel: Any | None,
) -> list[SheetEffect]:
    """The attested *total* for *lit*: recorded, or the source out at its
    typed duration (a Candle or Torch used up; a Lamp's oil gone)."""
    if total < (lit.elapsed_seconds or 0):
        raise _refuse("the attested total never moves back")
    limit = int(record.get("burns_seconds") or (item.charges_remaining or 0))
    if fuel is None and "burns_seconds" not in record:
        emits = _one(character.index, _where(item), "light_emission")
        lasts = emits.lasts
        unit = str(getattr(lasts.unit, "value", lasts.unit))
        limit = int(lasts.amount) * HOURS[unit]
    if total < limit:
        record |= {"result": record.get("result", "burning"), "elapsed_seconds": total}
        updated = lit.model_copy(update={"elapsed_seconds": total})
        return [
            _effect(
                character, "end_effect", json.dumps({"instance_id": lit.instance_id})
            ),
            _effect(character, "apply_effect", updated.model_dump_json()),
        ]
    record |= {"result": "burned_out", "elapsed_seconds": limit}
    out = [
        _effect(character, "end_effect", json.dumps({"instance_id": lit.instance_id})),
        *_hood_off(character, item),
    ]
    if fuel is None:
        out.append(_item_effect(character, {"item_id": str(item.item_id), "spend": 1}))
    else:
        out.append(
            _item_effect(character, {"item_id": str(item.item_id), "charges": 0})
        )
    return out
