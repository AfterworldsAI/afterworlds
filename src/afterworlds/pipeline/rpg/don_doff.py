"""Donning and doffing armor and a Shield the character holds -- #231 M2.

"The category determines how long it takes to don or doff the armor"
(``equipment.md``:451): Light 1 minute either way (:474), Medium 5 to don
and 1 to doff (:501), Heavy 10 and 5 (:544), a Shield the Utilize action
(:579). "A creature can wear only one suit of armor at a time and wield only
one Shield at a time" (:602).

Worn is the item's ``equipped`` flag, which Armor Class, the untrained-armor
penalty and the Strength requirement's Speed hold already read
(:mod:`.defense`, :func:`.spatial_turn.speed_hold`). Those are consequences of
wearing, not bars to donning, so neither training nor Strength refuses here.

Nothing is assumed: the times are read from the binding's typed
``armor_don_doff`` on ``equipment.armor.category`` (schema 40, recorded in
C28: rows of minutes per category, and the Shield's action); untyped (C27), a change
refuses by name. Weapons are not handled here: by Owner decision 2026-10-12
the GameMaster's hand facts, not ``equipped``, say what is in hand
(:mod:`.hands`).

The ``don_doff`` operation (:func:`take`), on the standing Owner decision for
game time (#231 ruling A: the GameMaster determines elapsed time, code
enforces the source's):

* A Shield is donned or doffed at once with the Utilize action; in a tracked
  encounter that is the character's action on its own turn
  (:func:`takes_action`, spent by :mod:`.economy`).
* Armor takes minutes. ``don``/``doff`` begins the change outside a tracked
  encounter, recorded on the sheet as an active effect
  (:func:`in_progress`) carrying the total time spent on it as the
  GameMaster attests it (``elapsed``: never back, a repeat adds nothing).
  Only when that total reaches the category's minutes is the item worn (or
  no longer worn), legality judged again then. Until then Armor Class reads
  it as before: a suit being donned is not worn, one being doffed still is.
* A change in progress is carried through combat and across pause and
  reload as stored; no time is attested inside a tracked encounter (what a
  turn spent on armor costs is untyped), so it resumes after. ``abandon``
  stops it, nothing changed: the interrupted action.
* Time attested on armor never runs past another effect's own clock: while
  the character has a standing time-capped effect (Rage and the like, its
  ``elapsed_seconds``), an attestation adding time refuses until that effect
  has ended. shortcut: no armor time passes during Rage, Draconic Flight or
  Large Form (a one-way check, so a completed Heavy don never has to end a
  Rage here); relax it with a cross-clock rule if play needs one.
"""

from __future__ import annotations

import json
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    ArmorClassFormulaFact,
    ArmorDonDoffFact,
)
from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource, TurnCoordination
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.services.dnd5e_state.turn import (
    ITEM_QUANTITY,
    TurnCharacter,
    TurnSubject,
)

__all__ = [
    "ARMOR",
    "FAMILY",
    "RULE",
    "SHIELD",
    "change",
    "in_progress",
    "take",
    "takes_action",
    "times",
]

ARMOR = "equipment.armor"
SHIELD = "equipment.armor.shield"
#: Where the candidate types the rule: the armor table's category paragraph.
RULE = "equipment.armor.category"
FAMILY = "armor_don_doff"
UTILIZE = "glossary.utilize"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _value(v: Any) -> str:
    return str(getattr(v, "value", v))


def times(character: TurnCharacter) -> dict[str, dict[str, dict[str, Any]]]:
    """The typed time to don and to doff, per armor category and the Shield:
    ``{"heavy": {"don": {"minutes": 10}, "doff": {"minutes": 5}}, "shield":
    {"don": {"action": ...}, ...}}``. Empty unless the binding types exactly
    one rule; a category its rows type twice is dropped, so it refuses
    rather than picking one."""
    assert character.index is not None  # noqa: S101 -- a loaded character
    rules = [
        f for f in facts_of(character.index, RULE) if isinstance(f, ArmorDonDoffFact)
    ]
    if len(rules) != 1:
        return {}
    found: dict[str, dict[str, dict[str, Any]]] = {}
    twice: set[str] = set()
    for row in rules[0].rows:
        category = _value(row.category)
        if category in found:
            twice.add(category)
        found[category] = {
            "don": {"minutes": row.don_minutes},
            "doff": {"minutes": row.doff_minutes},
        }
    action = getattr(rules[0], "shield_action", None)
    if action is not None:
        found["shield"] = {"don": {"action": action}, "doff": {"action": action}}
    return {k: v for k, v in found.items() if k not in twice}


def _category(character: TurnCharacter, record: str) -> str:
    if record == SHIELD:
        return "shield"
    assert character.index is not None  # noqa: S101
    formulas = [
        f
        for f in facts_of(character.index, record)
        if isinstance(f, ArmorClassFormulaFact)
    ]
    if len(formulas) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{record} types no single armor row, so its category is unknown",
        )
    return _value(formulas[0].category)


def change(
    character: TurnCharacter,
    item_id: object,
    *,
    don: bool,
    in_encounter: bool,
) -> tuple[SheetEffect, dict[str, Any]]:
    """Don (or doff) the armor or Shield *item_id* that *character* holds:
    the ``equipped`` write and its record, which names the time it takes or
    the Utilize action it spends (the caller's economy spends that). Refused
    before any write: an item not held, not armor, a stack, a change already
    made, a second suit or Shield, an untyped time, or minutes inside a
    tracked encounter."""
    index = character.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character's binding was not read")
    item = next((i for i in character.items if str(i.item_id) == str(item_id)), None)
    if item is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the character holds no such item")
    verb = "don" if don else "doff"
    if not item.record_key.startswith(ARMOR + "."):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{item.record_key} is not armor or a Shield; a weapon in hand is "
            "the GameMaster's hand facts, not donned",
        )
    if item.quantity != 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a stack of {item.quantity} {item.record_key} is not one item to {verb}",
        )
    if item.equipped is don:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{item.record_key} is already {'worn' if don else 'not worn'}",
        )
    category = _category(character, item.record_key)
    if don:
        worn = [
            i
            for i in character.items
            if i.equipped
            and i.record_key.startswith(ARMOR + ".")
            and (i.record_key == SHIELD) is (category == "shield")
        ]
        if worn:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a creature can wear only one suit of armor at a time and wield "
                f"only one Shield at a time (equipment.md:602); {worn[0].record_key} "
                f"is {'wielded' if category == 'shield' else 'worn'}",
            )
    rule = times(character).get(category)
    if rule is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"this binding types no time to {verb} {category} armor "
            "(armor_don_doff); nothing was written",
        )
    minutes, action = rule[verb].get("minutes"), rule[verb].get("action")
    if (minutes is None) is (action is None) or action not in (None, UTILIZE):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the binding's time to {verb} {category} armor is neither minutes "
            "nor the Utilize action",
        )
    if minutes is not None and in_encounter:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"to {verb} {category} armor takes {minutes} minutes, which no turn of "
            "a tracked encounter holds",
        )
    effect = SheetEffect(
        target=ITEM_QUANTITY,
        operation="set",
        value_json=json.dumps({"item_id": str(item.item_id), "equipped": don}),
        subject_kind="character",
        subject_id=character.subject_id,
    )
    return effect, {
        "item_id": str(item.item_id),
        "record": item.record_key,
        "category": category,
        "donned" if don else "doffed": True,
        **({"minutes": int(minutes)} if minutes is not None else {"action": UTILIZE}),
        "authorities": {
            f"source:{item.record_key}": certify_template(index, item.record_key),
            f"source:{RULE}": certify_template(index, RULE),
        },
    }


# -- the operation ---------------------------------------------------------

_PROCESS = GrantSource(record_key=RULE, component_key="category")


def in_progress(subject: TurnSubject) -> ActiveEffect | None:
    """*subject*'s change of armor in progress, if any (one at a time)."""
    found = [
        e for e in subject.stored.state.active_effects or () if e.source == _PROCESS
    ]
    if len(found) > 1:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the character records two changes of armor"
        )
    return found[0] if found else None


def _item(proposal: RollProposal, character: TurnCharacter) -> Any:
    item = next(
        (i for i in character.items if i.item_id == proposal.armor_item_id), None
    )
    if proposal.armor_item_id is None or item is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "don_doff names armor_item_id, armor or a Shield the character holds",
        )
    return item


def takes_action(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> bool:
    """Whether *proposal* spends the character's action: a Shield donned or
    doffed (the Utilize action) inside a tracked encounter."""
    if document.encounter is None or proposal.don_doff not in ("don", "doff"):
        return False
    return bool(_item(proposal, actor).record_key == SHIELD)


def _apply(character: TurnCharacter, effect: ActiveEffect) -> SheetEffect:
    return SheetEffect(
        target="don_doff",
        operation="apply_effect",
        value_json=effect.model_dump_json(),
        subject_kind="character",
        subject_id=character.subject_id,
    )


def _end(character: TurnCharacter, effect: ActiveEffect) -> SheetEffect:
    return SheetEffect(
        target="don_doff",
        operation="end_effect",
        value_json=json.dumps({"instance_id": effect.instance_id}),
        subject_kind="character",
        subject_id=character.subject_id,
    )


def _seconds(proposal: RollProposal, instance_id: str) -> int:
    """The GameMaster's attested total, for the change *instance_id*."""
    att = proposal.attestation
    if (
        att is None
        or att.elapsed_seconds is None
        or att.elapsed_hours is not None
        or att.instance_id != instance_id
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"attest the total seconds spent on {instance_id!r}: attestation "
            "instance_id and elapsed_seconds",
        )
    return att.elapsed_seconds


def _own_clock_only(character: TurnCharacter) -> None:
    """Refuse while another standing effect keeps its own attested clock:
    time spent on armor would pass for it unrecorded. A lit light source's
    burn (:mod:`.light`) only needs its own total attested as well, and
    ends nothing about the armor, so it does not block."""
    for e in character.stored.state.active_effects or ():
        if e.instance_id.startswith("light:"):
            continue
        if e.source != _PROCESS and e.elapsed_seconds is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{e.source.record_key} ({e.instance_id}) keeps its own attested "
                "game time, and no time spent on armor passes while it lasts: "
                "it must have ended first",
            )


def take(
    proposal: RollProposal,
    character: TurnCharacter,
    coordination: TurnCoordination | None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``don_doff`` operation (module docstring). Pure: every refusal
    comes before any effect; the Shield's action is the economy's."""
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.mastery import reference

    index = character.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character's binding was not read")
    mode = proposal.don_doff
    if mode is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "don_doff names what happens")
    certificate = certify(Operation.DON_DOFF, index)
    item = _item(proposal, character)
    in_encounter = coordination is not None and coordination.encounter is not None
    standing = in_progress(character)
    provenance: dict[str, Any] = {
        "operation": Operation.DON_DOFF.value,
        "certificate": certificate.as_json(),
        "don_doff": mode,
        "item_id": str(item.item_id),
    }
    mine = (
        standing if standing is not None and standing.item_id == item.item_id else None
    )
    if mode == "abandon":
        if mine is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"no change of {item.record_key} is in progress to abandon",
            )
        provenance |= {
            "abandoned": mine.instance_id,
            "elapsed_seconds": mine.elapsed_seconds,
        }
        return (_end(character, mine),), json.dumps(provenance, sort_keys=True)
    blocked = cannot_act(character)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the character cannot act ({blocked})"
        )
    if mode == "elapsed":
        if mine is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"no change of {item.record_key} is in progress",
            )
        if in_encounter:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{mine.instance_id} waits while a tracked encounter runs: attest "
                "its time after the encounter ends, or abandon it",
            )
        total, recorded = (
            _seconds(proposal, mine.instance_id),
            mine.elapsed_seconds or 0,
        )
        if total < recorded:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{total} seconds contradicts the {recorded} already attested for "
                f"{mine.instance_id}: its time only moves forward",
            )
        don = mine.instance_id.startswith("don:")
        return _timed(character, item, don, total, mine, provenance)
    don = mode == "don"
    if standing is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{standing.instance_id} is in progress: finish or abandon it first",
        )
    effect, record = change(character, item.item_id, don=don, in_encounter=False)
    if "action" in record:  # a Shield: at once
        if proposal.attestation is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a Shield takes the Utilize action; no time is attested for it",
            )
        provenance |= record
        return (effect,), json.dumps(provenance, sort_keys=True)
    if in_encounter:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"to {'don' if don else 'doff'} {record['category']} armor takes "
            f"{record['minutes']} minutes: begin it outside a tracked encounter",
        )
    begun = ActiveEffect(
        instance_id=f"{'don' if don else 'doff'}:{item.item_id}",
        source=_PROCESS,
        concentration=False,
        caster=reference(character),
        item_id=item.item_id,
        elapsed_seconds=0,
    )
    total = 0 if proposal.attestation is None else _seconds(proposal, begun.instance_id)
    return _timed(character, item, don, total, None, provenance, begun)


def _timed(
    character: TurnCharacter,
    item: Any,
    don: bool,
    total: int,
    standing: ActiveEffect | None,
    provenance: dict[str, Any],
    begun: ActiveEffect | None = None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """A minutes-long change at *total* seconds: begun, recorded, unchanged
    or completed (the item's ``equipped`` written, its legality judged now)."""
    recorded = (standing.elapsed_seconds or 0) if standing is not None else 0
    if total > recorded:
        _own_clock_only(character)
    effect, record = change(character, item.item_id, don=don, in_encounter=False)
    required = int(record["minutes"]) * 60
    done = "donned" if don else "doffed"
    provenance |= {
        **{k: v for k, v in record.items() if k != done},
        "elapsed_seconds_before": recorded,
        "elapsed_seconds": total,
        "required_seconds": required,
    }
    ended = () if standing is None else (_end(character, standing),)
    process = standing or begun
    assert process is not None  # noqa: S101 -- begun or standing
    if total >= required:
        provenance |= {"result": "completed", done: True}
        return (*ended, effect), json.dumps(provenance, sort_keys=True)
    if standing is not None and total == recorded:
        provenance["result"] = "unchanged"
        return (), json.dumps(provenance, sort_keys=True)
    provenance |= {
        "result": "begun" if standing is None else "recorded",
        "instance_id": process.instance_id,
    }
    timed = process.model_copy(update={"elapsed_seconds": total})
    return (*ended, _apply(character, timed)), json.dumps(provenance, sort_keys=True)
