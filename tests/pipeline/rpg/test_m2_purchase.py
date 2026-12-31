"""#231 M2 gear: a purchase in play (``purchase``) through the adapter.

Table prices are the C28 candidate's typed rows (``gear_index``, in memory);
availability is the GameMaster's statement; the coins are the buyer's own.
Delivered Turns: ``tests/pipeline/orchestrator/test_m2_gear_turns.py``.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import Currency
from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import PurchaseSelection, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import economy, purchase
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.test_starting_equipment import gear_index

ROPE = {"record_key": "equipment.adventuring_gear.rope"}
TORCH = {"record_key": "equipment.adventuring_gear.torch"}
ASK = "I buy a rope and a torch"


def _hero(class_key: str = "classes.fighter") -> Any:
    index = gear_index(real_index())
    state = legal_character(real_index(), class_key, 1)
    return srd_character(state, index=index)


def _buy(buyer: Any, key: str = "chandler", **over: Any) -> RollProposal:
    fields: dict[str, Any] = {
        "purchase_key": key,
        "buyer": SubjectRef(kind="character", subject_id=buyer.subject_id),
        "available_from": "the chandler on Wick Street",
        "items": (ROPE, TORCH),
        # Rope 1 GP + Torch 1 CP = 101 CP: 2 GP handed over, 99 CP back.
        "pays": {"gp": 2},
        "change": {"sp": 9, "cp": 9},
        "player_request": ASK,
    }
    return RollProposal(
        check_label="Purchase",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="purchase",
        purchase=PurchaseSelection(**(fields | over)),
    )


def _run(actor: Any, proposal: RollProposal, *others: Any) -> Any:
    subjects = {("character", str(o.subject_id)): o for o in others}
    return D20RulesSystemAdapter().resolve_roll(
        proposal, actor, None, None, False, subjects, None
    )


def _purse(subject: Any) -> dict[str, int]:
    return {str(k): v for k, v in (subject.stored.state.currency or {}).items()}


def test_the_hero_buys_at_table_price_and_the_coins_move_once() -> None:
    hero = _hero()
    before = _purse(hero)
    record = _run(hero, _buy(hero))
    after = with_effects(hero, list(record.sheet_effects))
    made = sorted(i.record_key for i in after.items if i not in hero.items)
    assert made == [ROPE["record_key"], TORCH["record_key"]]
    assert not any(i.equipped for i in after.items if i not in hero.items)
    purse = _purse(after)
    assert purse["gp"] == before["gp"] - 2
    assert (purse["sp"], purse["cp"]) == (9, 9)
    evidence = json.loads(record.modifiers_json)["purchase"]
    assert evidence["table_price_gp"] == "101/100"
    assert evidence["available_from"] == "the chandler on Wick Street"
    assert evidence["authorized_by"] == "player_request"
    [made_record] = after.stored.state.purchases
    assert made_record.paid == {Currency.GP: 2}
    assert economy.costs(_buy(hero), hero, {}, TurnCoordination()) == []
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(after, _buy(after))
    assert "already bought" in caught.value.detail


@pytest.mark.parametrize(
    ("over", "named"),
    [
        ({"change": {"sp": 9}}, "table price is 1.01 GP"),
        ({"pays": {"gp": 99}, "change": {}}, "fewer gp"),
        (
            {"items": ({"record_key": "equipment.adventuring_gear.arcane_focus"},)},
            "no fixed price",
        ),
        (
            {
                "items": (
                    {"record_key": "equipment.adventuring_gear.arrows", "quantity": 7},
                ),
                "pays": {"gp": 1},
                "change": {},
            },
            "sold 20 at a time",
        ),
        ({"player_request": None}, "Sojourner's own request"),
        (
            {
                "items": (
                    {"record_key": "equipment.tools.dice_set", "tool_variant": "x"},
                )
            },
            "dice_set",
        ),
    ],
)
def test_what_the_table_or_the_purse_does_not_support_is_refused(
    over: dict[str, Any], named: str
) -> None:
    hero = _hero()
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(hero, _buy(hero, **over))
    assert named in caught.value.detail, caught.value.detail


def test_a_companion_buys_from_its_own_purse_and_the_hero_pays_nothing() -> None:
    hero, companion = _hero(), _hero("classes.rogue")
    record = _run(hero, _buy(companion, player_request=None), companion)
    assert {e.subject_id for e in record.sheet_effects} == {companion.subject_id}
    after = with_effects(companion, list(record.sheet_effects))
    assert _purse(after)["gp"] == _purse(companion)["gp"] - 2
    evidence = json.loads(record.modifiers_json)["purchase"]
    assert evidence["authorized_by"] == "gamemaster"


def test_the_hero_purchase_must_quote_this_turns_words() -> None:
    hero = _hero()
    purchase.authorized([_buy(hero)], hero, f"Hmm. {ASK.upper()} please!")
    with pytest.raises(AdjudicationRefusal) as caught:
        purchase.authorized([_buy(hero)], hero, "I look around the market.")
    assert "word for word" in caught.value.detail
    with pytest.raises(AdjudicationRefusal):
        purchase.authorized([_buy(hero), _buy(hero)], hero, ASK)
    companion = _hero("classes.rogue")
    purchase.authorized([_buy(companion, player_request=None)], hero, "anything")


def test_the_write_refuses_a_purse_that_cannot_pay() -> None:
    hero = _hero()
    record = _run(hero, _buy(hero))
    poorer = hero.stored.state.model_copy(update={"currency": {Currency.GP: 1}})
    import dataclasses

    broke = dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=poorer)
    )
    with pytest.raises(ValueError, match="cannot pay"):
        with_effects(broke, list(record.sheet_effects))
