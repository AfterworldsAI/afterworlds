"""#231 M2 gear: the GameMaster's grant of gear in play (``item_grant``),
through the adapter. Delivered Turns on the store:
``tests/pipeline/orchestrator/test_m2_gear_turns.py``.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import Currency
from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ItemGrantSelection, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import economy, item_grant
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    COMPANION_OPERATIONS,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.test_starting_equipment import EXPLORERS, gear_index

LONGSWORD = "equipment.weapons.longsword"


def _hero(index: Any = None, class_key: str = "classes.fighter") -> Any:
    index = index or real_index()
    return srd_character(legal_character(index, class_key, 1), index=index)


def _proposal(to: Any, key: str = "chest", **items: Any) -> RollProposal:
    return RollProposal(
        check_label="Gear received",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="item_grant",
        item_grant=ItemGrantSelection(
            grant_key=key,
            reason="found in the chest",
            recipient=SubjectRef(kind="character", subject_id=to.subject_id),
            items=items.get("items", ({"record_key": LONGSWORD},)),
            coins=items.get("coins"),
        ),
    )


def test_coins_are_added_to_the_purse_once_with_the_grant() -> None:
    hero = _hero()
    before = dict(hero.stored.state.currency)
    record = _run(hero, _proposal(hero, items=(), coins={"gp": 25, "sp": 4}))
    after = with_effects(hero, list(record.sheet_effects))
    purse = {str(k): v for k, v in after.stored.state.currency.items()}
    assert purse["gp"] == before.get(Currency.GP, 0) + 25 and purse["sp"] == 4
    assert after.items == hero.items  # coins only: no item created
    [granted] = after.stored.state.item_grants
    assert granted.item_ids == () and granted.coins == {"gp": 25, "sp": 4}
    provenance = json.loads(record.modifiers_json)["gamemaster_item_grant"]
    assert provenance["coins"] == {"gp": 25, "sp": 4}
    from afterworlds.pipeline.rpg import scene

    assert scene._subject(after, True)["currency"]["gp"] == purse["gp"]  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(after, _proposal(after, items=(), coins={"gp": 25}))
    assert "already granted" in caught.value.detail


def test_items_and_coins_together_and_nothing_granted_is_refused() -> None:
    hero = _hero()
    record = _run(hero, _proposal(hero, coins={"cp": 7}))
    after = with_effects(hero, list(record.sheet_effects))
    assert {i.record_key for i in after.items} - {i.record_key for i in hero.items} == {
        LONGSWORD
    }
    assert after.stored.state.currency[Currency.CP] == 7
    with pytest.raises(ValueError, match="items, coins or both"):
        _proposal(hero, items=())
    with pytest.raises(ValueError, match="1 to 1,000,000"):
        _proposal(hero, items=(), coins={"gp": 0})


def _run(actor: Any, proposal: RollProposal, *others: Any) -> Any:
    subjects = {("character", str(o.subject_id)): o for o in others}
    return D20RulesSystemAdapter().resolve_roll(
        proposal, actor, None, None, False, subjects, None
    )


def test_a_companion_receives_the_grant_and_the_hero_nothing() -> None:
    hero, companion = _hero(), _hero(class_key="classes.rogue")
    record = _run(hero, _proposal(companion), companion)
    assert {e.subject_id for e in record.sheet_effects} == {companion.subject_id}
    after = with_effects(companion, list(record.sheet_effects))
    [made] = [i for i in after.items if i not in companion.items]
    assert (made.record_key, made.equipped, made.revision) == (LONGSWORD, False, 1)
    [granted] = after.stored.state.item_grants
    assert granted.item_ids == (made.item_id,)
    provenance = json.loads(record.modifiers_json)
    assert provenance["gamemaster_item_grant"]["recipient"] == (
        f"character:{companion.subject_id}"
    )
    # The grant is the GameMaster's: it spends nothing and no companion takes it.
    assert economy.costs(_proposal(companion), hero, {}, TurnCoordination()) == []
    assert Operation.ITEM_GRANT.value not in COMPANION_OPERATIONS


def test_a_typed_pack_is_granted_as_its_contents() -> None:
    index = gear_index(real_index())
    hero = _hero(index)
    record = _run(hero, _proposal(hero, items=({"record_key": EXPLORERS},)))
    after = with_effects(hero, list(record.sheet_effects))
    made = [i for i in after.items if i not in hero.items]
    assert EXPLORERS not in {i.record_key for i in made} and len(made) > 1


@pytest.mark.parametrize(
    ("items", "named"),
    [
        (({"record_key": "equipment.weapons.vorpal_spoon"},), "vorpal_spoon"),
        (({"record_key": "classes.fighter"},), "item_grant"),
    ],
)
def test_what_is_not_gear_is_refused_before_any_effect(
    items: tuple[dict[str, Any], ...], named: str
) -> None:
    hero = _hero()
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(hero, _proposal(hero, items=items))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert named in caught.value.detail
    assert "gamemaster_grants" not in caught.value.detail  # never the setup's


def test_an_unread_recipient_and_a_repeated_key_are_refused() -> None:
    hero, stranger = _hero(), _hero()
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(hero, _proposal(stranger))
    assert "recipient" in caught.value.detail
    record = _run(hero, _proposal(hero))
    granted = with_effects(hero, list(record.sheet_effects))
    from afterworlds.pipeline.rpg import scene

    shown = scene._subject(granted, True)  # noqa: SLF001
    assert shown["item_grant_keys"] == ["chest"]
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(granted, _proposal(granted))
    assert "already granted" in caught.value.detail
    assert item_grant.KIND == "gamemaster_item_grant"
