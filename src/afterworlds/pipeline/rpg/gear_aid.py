"""Gear that aids an ability check -- #231 M2 gear (``aid_item_id``).

The GameMaster names a held item on a check when the fiction meets its
source's condition (a Crowbar's leverage can be applied; an accurate
nonfiction Book about the topic is consulted; an accurate Map of the place
is consulted). That judgement is the GameMaster's; what the item then gives
is the binding's: an ``advantage`` fact on the subject's ability check of
that ability (Crowbar, ``equipment.md``:1396), or an ``item_check_bonus`` to
checks of that ability and one of its skills (Book +5, :1336; Map +5,
:1548). An item that types neither for this check is refused, never ignored.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    ItemCheckBonusFact,
    Skill,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = ["check_aid"]

GEAR = "equipment.adventuring_gear."


def _value(v: Any) -> str | None:
    return None if v is None else str(getattr(v, "value", v))


def check_aid(
    character: TurnCharacter,
    item_id: UUID,
    ability: AbilityScore,
    skill: Skill | None,
) -> tuple[str | None, dict[str, int], dict[str, str]]:
    """The Advantage source, the bonuses and the authority the held item
    *item_id* gives this check, or a typed refusal."""
    index = character.index
    assert index is not None  # noqa: S101 - a prepared check read it
    held = [i for i in character.items if i.item_id == item_id]
    if not held:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            f"aid_item_id {item_id} is not an item this character holds",
        )
    item = held[0]
    where = item.record_key
    if not where.startswith(GEAR):
        # Worn, attuned or weapon benefits have their own rules and paths.
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"aid_item_id names {where}; only adventuring gear aids a check here",
        )
    edge: str | None = None
    bonuses: dict[str, int] = {}
    for f in facts_of(index, item.record_key):
        roll = getattr(f, "roll", None)
        if (
            isinstance(f, AdvantageFact)
            and _value(getattr(f, "state", None)) == "advantage"
            and _value(getattr(roll, "context", None)) == "ability_check"
            and _value(getattr(roll, "actor", None)) == "subject"
            and _value(getattr(roll, "ability", None)) == ability.value
            and _value(getattr(roll, "skill", None)) in (None, _value(skill))
        ):
            edge = where
        elif (
            isinstance(f, ItemCheckBonusFact)
            and _value(f.ability) == ability.value
            and skill is not None
            and skill.value in {_value(s) for s in f.skills}
        ):
            # Keyed by the item's name: the roll card labels it ("Book").
            bonuses[where.rpartition(".")[2]] = f.bonus
    if edge is None and not bonuses:
        named = ability.value + (f" ({skill.value})" if skill else "")
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{where} types nothing for a {named} check under this binding",
        )
    return (
        edge,
        bonuses,
        {f"item:{item.record_key}": certify_template(index, item.record_key)},
    )
