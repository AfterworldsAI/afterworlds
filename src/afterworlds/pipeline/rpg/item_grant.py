"""The GameMaster's grant of gear in play -- #231 M2 gear (``item_grant``).

Gear a character legitimately receives in the story (found, given, bought in
the fiction), or gear its holdings are missing, is added only through this
explicit operation: a stated reason, a recipient the Turn read, and a
``grant_key`` the recipient's sheet records once (:class:`ItemGrantRecord`),
so the same grant is never applied twice. It is neither a setup's standard
starting equipment nor the setup's GameMaster extras
(:mod:`.starting_equipment`), and nothing ever adds gear retroactively.

Items are judged as the setup's grants are (identity under the binding, a
typed pack as its contents, weapons one each) and created new and unworn:
wearing armor goes through ``don_doff`` and its source time. Nothing held is
changed or removed. Coins received are added to the recipient's currency
with the same once-only record (never spent or taken away here).
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import Currency
from afterworlds.models.dnd5e_state import ItemGrantRecord
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg import starting_equipment
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.turn import (
    ITEM_QUANTITY,
    TurnCharacter,
    TurnSubject,
)

__all__ = ["KIND", "take"]

#: The evidence kind in the Turn's record: never ``starting_equipment`` or
#: ``gamemaster_grants`` (the setup's).
KIND = "gamemaster_item_grant"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def take(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``item_grant`` operation: the new items and the recipient's grant
    record, or a typed refusal before any effect."""
    grant = proposal.item_grant
    if grant is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "item_grant names the grant")
    recipient = holder(character, subjects, grant.recipient, "recipient")
    index = recipient.index
    assert index is not None  # noqa: S101 - holder() requires it
    certificate = certify(Operation.ITEM_GRANT, index)
    held = recipient.stored.state.item_grants or ()
    if any(g.grant_key == grant.grant_key for g in held):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{grant.grant_key!r} was already granted to this character; "
            "nothing was written",
        )
    label = f"character:{recipient.subject_id}"
    if recipient.stored.state.currency is None and grant.coins:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "this character's sheet records no currency to add coins to",
        )
    effects, created = (
        new_items(recipient, grant.items, grant.reason, KIND_LABEL)
        if grant.items
        else ([], [])
    )
    record = ItemGrantRecord(
        grant_key=grant.grant_key,
        reason=grant.reason,
        item_ids=tuple(UUID(c["item_id"]) for c in created),
        coins={Currency(k): v for k, v in grant.coins.items()} if grant.coins else None,
    )
    effects.append(
        SheetEffect(
            target="item_grants",
            operation="delta",
            value_json=record.model_dump_json(),
            subject_kind="character",
            subject_id=recipient.subject_id,
        )
    )
    provenance = {
        "operation": Operation.ITEM_GRANT.value,
        "certificate": certificate.as_json(),
        KIND: {
            "grant_key": grant.grant_key,
            "reason": grant.reason,
            "recipient": label,
            "stated": [i.model_dump(mode="json") for i in grant.items],
            "created": created,
            "coins": grant.coins,
        },
    }
    return tuple(effects), json.dumps(provenance, sort_keys=True)


KIND_LABEL = "item_grant"


def holder(
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    who: Any,
    role: str,
) -> TurnCharacter:
    """The hero or a classed companion the Turn read, named by *who*."""
    found = (
        character
        if who == _ref(character)
        else subjects.get((who.kind, str(who.subject_id)))
    )
    if not isinstance(found, TurnCharacter) or found.index is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the {role} is the hero or a classed companion the scene lists",
        )
    return found


def new_items(
    recipient: TurnCharacter, lines: Any, reason: str, label: str
) -> tuple[list[SheetEffect], list[dict[str, Any]]]:
    """The effects creating *lines* new and unworn for *recipient* (judged as
    the setup's grants are: identity, a typed pack as its contents, weapons
    one each), and what each created; or a refusal labelled *label*."""
    index = recipient.index
    assert index is not None  # noqa: S101 - holder() requires it
    who = f"character:{recipient.subject_id}"
    judged, _ = starting_equipment.grants(
        index,
        [
            {
                "reason": reason,
                "recipient": who,
                "items": [i.model_dump() for i in lines],
            }
        ],
        who,
    )
    if judged.problems:
        # Judged as the setup's grants are, but never labelled as one.
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "; ".join(
                p.replace(starting_equipment.GRANTS, label) for p in judged.problems
            ),
        )
    effects: list[SheetEffect] = []
    created: list[dict[str, Any]] = []
    for g in judged.grants:
        made = {
            "record_key": g.record_key,
            "component_key": g.component_key,
            "quantity": g.quantity,
            "tool_variant": None if g.tool_variant is None else str(g.tool_variant),
        }
        item_id = new_id()
        created.append({"item_id": item_id, **made})
        effects.append(
            SheetEffect(
                target=ITEM_QUANTITY,
                operation="set",
                value_json=json.dumps({"item_id": item_id, "create": made}),
                subject_kind="character",
                subject_id=recipient.subject_id,
            )
        )
    return effects, created


def _ref(character: TurnCharacter) -> Any:
    from afterworlds.models.rpg import SubjectRef

    return SubjectRef(kind="character", subject_id=character.subject_id)
