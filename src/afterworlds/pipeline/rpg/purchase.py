"""A purchase in play -- #231 M2 gear (``purchase``).

Three things stay apart:

* **The price** is the table's: each item's one typed row (the Adventuring
  Gear, weapon, armor and tool tables; the Ammunition table's bundles) by
  :func:`.starting_equipment.price`, the same as at creation. Nothing is
  haggled, discounted or invented; an unpriced or variably priced item is
  refused.
* **Availability** is the GameMaster's: ``available_from`` states who offers
  the items here. Code never decides that a shop exists or stocks them.
* **The coins** are the buyer's own: ``pays`` must be in its purse, and
  ``pays`` less ``change`` must be worth exactly the price by the typed Coin
  Values. Which coins change hands is stated, never chosen by code.

Who may spend: the hero's purse only at the Sojourner's own request this
Turn (``player_request``, quoted from their words and checked against them by
:func:`authorized`); a companion's purchase is the GameMaster's to manage.
The items are created new and unworn (a typed pack as its contents) and the
purchase recorded once per ``purchase_key``; the coins move in that same
write (``effects`` ``purchases``), which refuses a purse that cannot pay.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from fractions import Fraction
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from afterworlds.ingestion.mechanical.representation import Currency
from afterworlds.models.dnd5e_state import PurchaseRecord
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg import item_grant, starting_equipment
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.pipeline.rpg.starting_equipment import Purchase
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = ["KIND", "authorized", "take"]

KIND = "purchase"


def _refuse(detail: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION) -> Any:
    return AdjudicationRefusal(kind, detail)


def _words(text: str) -> str:
    return " ".join(text.lower().split())


def authorized(
    proposals: Sequence[RollProposal], hero: TurnCharacter, player_input: str
) -> None:
    """Before any die: the hero's purchase quotes the Sojourner's own words
    this Turn, and no key is used twice in one Turn.

    shortcut: this proves the words appeared in the input, not that the
    Sojourner saw the price and coins; ask a confirm-before-spend question
    (the service's choice-asking path) when the Owner wants that."""
    keys: set[tuple[str, str]] = set()
    for p in proposals:
        sel = p.purchase
        if sel is None:
            continue
        key = (str(sel.buyer.subject_id), sel.purchase_key)
        if key in keys:
            raise _refuse(f"purchase {sel.purchase_key!r} is named twice this Turn")
        keys.add(key)
        if sel.buyer.kind != "character" or sel.buyer.subject_id != hero.subject_id:
            continue  # a companion's purchase: the GameMaster manages it
        quote = _words(sel.player_request or "")
        if not quote or quote not in _words(player_input):
            raise _refuse(
                "the hero buys only at the Sojourner's own request: quote it in "
                "player_request, word for word from this Turn's input"
            )


def take(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``purchase`` operation's effects and record, or a refusal."""
    sel = proposal.purchase
    if sel is None:
        raise _refuse("purchase names the purchase")
    buyer = item_grant.holder(character, subjects, sel.buyer, "buyer")
    index = buyer.index
    assert index is not None  # noqa: S101 - holder() requires it
    certificate = certify(Operation.PURCHASE, index)
    if buyer is character and not (sel.player_request or "").strip():
        raise _refuse("the hero buys only at the Sojourner's own request")
    state = buyer.stored.state
    if any(p.purchase_key == sel.purchase_key for p in state.purchases or ()):
        raise _refuse(
            f"{sel.purchase_key!r} was already bought by this character; nothing "
            "was written"
        )
    total = Fraction(0)
    priced: list[dict[str, Any]] = []
    for line in sel.items:
        try:
            bought = Purchase.model_validate(line.model_dump())
        except ValidationError as exc:
            detail = f"purchase: {line.record_key}: {exc.errors()[0]['msg']}"
            raise _refuse(detail) from None
        cost, problem = starting_equipment.price(index, bought, "in play")
        if cost is None:
            raise _refuse(f"purchase: {problem}")
        total += cost
        priced.append({**line.model_dump(mode="json"), "price_gp": str(cost)})
    purse = dict(state.currency or {})
    short = [c for c, n in sel.pays.items() if purse.get(Currency(c), 0) < n]
    if short:
        raise _refuse(
            f"the buyer's purse holds fewer {', '.join(short)} than it pays",
            RefusalKind.MISSING_STATE,
        )
    paid = starting_equipment.value(dict(sel.pays), index)
    back = starting_equipment.value(dict(sel.change), index)
    if paid is None or back is None:
        raise _refuse(
            "the Coin Values rates are not typed", RefusalKind.MISSING_AUTHORITY
        )
    if paid - back != total:
        raise _refuse(
            f"the coins paid less the change are worth {_gp(paid - back)} GP, "
            f"but the table price is {_gp(total)} GP"
        )
    effects, created = item_grant.new_items(buyer, sel.items, sel.available_from, KIND)
    record = PurchaseRecord(
        purchase_key=sel.purchase_key,
        available_from=sel.available_from,
        item_ids=tuple(UUID(c["item_id"]) for c in created),
        paid={Currency(k): v for k, v in sel.pays.items()},
        change={Currency(k): v for k, v in sel.change.items()},
    )
    effects.append(
        SheetEffect(
            target="purchases",
            operation="delta",
            value_json=record.model_dump_json(),
            subject_kind="character",
            subject_id=buyer.subject_id,
        )
    )
    provenance = {
        "operation": Operation.PURCHASE.value,
        "certificate": certificate.as_json(),
        KIND: {
            "purchase_key": sel.purchase_key,
            "buyer": f"character:{buyer.subject_id}",
            "authorized_by": ("player_request" if buyer is character else "gamemaster"),
            "player_request": sel.player_request,
            "available_from": sel.available_from,
            "table_price_gp": str(total),
            "items": priced,
            "pays": sel.pays,
            "change": sel.change,
            "created": created,
        },
    }
    return tuple(effects), json.dumps(provenance, sort_keys=True)


def _gp(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{float(value):g}"
