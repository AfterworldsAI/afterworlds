"""#231 M2 gear on ordinary delivered Turns: ``don_doff`` and ``item_grant``.

Through the orchestrator, the real adjudication pass and the store
(``test_reroll_turn._world``), each sheet and holding read back from the
store after every Turn: armor begun, carried over a reload and worn only
once the GameMaster's attested time reaches the source's minutes (Armor
Class then, not before); a Turn refused after a change writes nothing (the
interrupted action keeps its state); the GameMaster's grant creates new,
unworn items once per key and changes nothing held; coins it grants reach
the stored purse once.

Authority: the selected C28 release, with the candidate's own payloads
(:mod:`tests.pipeline.rpg.c28_pending`) added only where it lacks them.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import Currency
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.defense import armor_class
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_reroll_turn import (
    _audit,
    _delivered,
    _World,
    faces,  # noqa: F401 - fixture
)
from tests.pipeline.rpg.c28_pending import recorded
from tests.pipeline.rpg.test_m2_don_doff import TABLE, WHERE
from tests.pipeline.rpg.test_m2_gear_aid import CROWBAR, _candidate
from tests.pipeline.rpg.test_rage import selected_index

CHAIN = "equipment.armor.chain_mail"
LONGSWORD = "equipment.weapons.longsword"


@pytest.fixture()
def world(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[_World]:
    index = recorded(
        selected_index(), {WHERE: [TABLE], (CROWBAR, "crowbar"): _candidate(CROWBAR)}
    )
    made = reroll._world(  # noqa: SLF001
        session_factory, monkeypatch, index=index, species=None
    )
    with session_factory() as s:
        create_item(
            s,
            index,
            Holder(HolderKind.CHARACTER, made.rig.sheet.sheet_id),
            CHAIN,
            now="t",
        )
        s.commit()
    yield made
    made.rig.orch.close()


def _chain(world: _World) -> Any:
    [chain] = [i for i in world.adjudication.character().items if i.record_key == CHAIN]
    return chain


def _armor(world: _World, mode: str, seconds: int | None = None) -> dict[str, Any]:
    chain = _chain(world)
    verb = "don" if mode == "elapsed" else mode
    return {
        "check_label": "Armor",
        "subsystem_tag": "armor",
        "visibility": "shown",
        "operation": "don_doff",
        "don_doff": mode,
        "armor_item_id": str(chain.item_id),
        **(
            {}
            if seconds is None
            else {
                "attestation": {
                    "instance_id": f"{verb}:{chain.item_id}",
                    "elapsed_seconds": seconds,
                }
            }
        ),
    }


def _grant(world: _World, key: str = "crypt-chest", **updates: Any) -> dict[str, Any]:
    return {
        "check_label": "Gear received",
        "subsystem_tag": "gear",
        "visibility": "shown",
        "operation": "item_grant",
        "item_grant": {
            "grant_key": key,
            "reason": "found in the crypt's iron chest",
            "recipient": {"kind": "character", "subject_id": str(world.me.subject_id)},
            "items": [{"record_key": LONGSWORD, "quantity": 2}],
            **updates,
        },
    }


def _companion_with_chain(world: _World) -> UUID:
    """A registered companion (``test_companion_turn._companion``) holding
    its club and an unworn suit of Chain Mail."""
    sheet = party._companion(world)  # noqa: SLF001
    with world.rig.session_factory() as s:
        create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, sheet),
            CHAIN,
            now="t",
        )
        s.commit()
    return sheet


def _items(world: _World, sheet: UUID) -> list[Any]:
    with world.rig.session_factory() as s:
        return list(items_held_by(s, Holder(HolderKind.CHARACTER, sheet)))


def test_a_companion_dons_its_own_armor_and_receives_its_own_grant(
    world: _World,
) -> None:
    """The companion as ``actor`` begins and finishes its own don (the
    GameMaster's attested time); the GameMaster's grant names it as the
    recipient. Each lands on the companion's own sheet and holdings, read
    back from the store; the hero's are untouched."""
    sheet = _companion_with_chain(world)
    hero_items, hero_state = _held(world), world.state()
    [chain] = [i for i in _items(world, sheet) if i.record_key == CHAIN]

    def as_companion(mode: str, seconds: int | None = None) -> dict[str, Any]:
        roll = {
            "check_label": "Armor",
            "subsystem_tag": "armor",
            "visibility": "shown",
            "operation": "don_doff",
            "don_doff": mode,
            "armor_item_id": str(chain.item_id),
        }
        if seconds is not None:
            roll["attestation"] = {
                "instance_id": f"don:{chain.item_id}",
                "elapsed_seconds": seconds,
            }
        return party._as(roll, sheet)  # noqa: SLF001

    for roll in (as_companion("don"), as_companion("elapsed", 600)):
        party._provide(world, party._GameMaster([roll]))  # noqa: SLF001
        _delivered(world.rig.turn("Tamsin buckles on her mail."))
    [worn] = [i for i in _items(world, sheet) if i.record_key == CHAIN]
    assert worn.equipped
    grant = _grant(world, key="tamsin-pay")
    grant["item_grant"]["recipient"]["subject_id"] = str(sheet)
    party._provide(world, party._GameMaster([grant]))  # noqa: SLF001
    _delivered(world.rig.turn("We pay Tamsin in steel."))
    swords = [i for i in _items(world, sheet) if i.record_key == LONGSWORD]
    assert len(swords) == 2 and not any(i.equipped for i in swords)
    [record] = party._sheet(world, sheet).state.item_grants  # noqa: SLF001
    assert record.grant_key == "tamsin-pay"
    assert (_held(world), world.state()) == (hero_items, hero_state)


def _turn(world: _World, *rolls: dict[str, Any]) -> Any:
    world.adjudication.rolls = list(rolls)
    return world.rig.turn("I see to my gear.")


def _held(world: _World) -> list[tuple[str, str, bool, int]]:
    return sorted(
        (str(i.item_id), i.record_key, i.equipped, i.revision)
        for i in world.adjudication.character().items
    )


def _records(world: _World, operation: str) -> list[dict[str, Any]]:
    loaded = (json.loads(r.modifiers_json) for r in _audit(world))
    return [
        m for m in loaded if isinstance(m, dict) and m.get("operation") == operation
    ]


def test_chain_mail_is_worn_only_after_ten_attested_minutes(world: _World) -> None:
    plain = armor_class(world.adjudication.character())
    _delivered(_turn(world, _armor(world, "don")))
    # Reloaded from the store: the change is in progress, the mail not worn.
    hero = world.adjudication.character()
    [change] = [
        e
        for e in world.state().active_effects
        if e.source.record_key == "equipment.armor.category"
    ]
    assert (change.instance_id, change.elapsed_seconds) == (
        f"don:{_chain(world).item_id}",
        0,
    )
    assert not _chain(world).equipped and armor_class(hero).source == plain.source
    _delivered(_turn(world, _armor(world, "elapsed", 420)))
    assert not _chain(world).equipped
    _delivered(_turn(world, _armor(world, "elapsed", 600)))
    assert _chain(world).equipped and not [
        e
        for e in world.state().active_effects
        if e.source.record_key == "equipment.armor.category"
    ]
    worn = armor_class(world.adjudication.character())
    assert worn.source == CHAIN and worn.breakdown["armor_base"] == 16
    results = [r["result"] for r in _records(world, "don_doff")]
    assert results == ["begun", "recorded", "completed"]


def test_a_refused_turn_leaves_the_interrupted_change_as_it_was(
    world: _World,
) -> None:
    _delivered(_turn(world, _armor(world, "don")))
    held, state = _held(world), world.state()
    # The completing attestation, then a grant the binding refuses: the
    # whole Turn fails, nothing of it is written.
    bad = _grant(world, items=[{"record_key": "equipment.weapons.vorpal_spoon"}])
    result = _turn(world, _armor(world, "elapsed", 600), bad)
    assert result.disposition is not PipelineDisposition.DELIVERED
    assert "vorpal_spoon" in (result.pipeline_error_summary or "")
    assert (_held(world), world.state()) == (held, state)
    # Then abandoned: nothing changed, the mail unworn.
    _delivered(_turn(world, _armor(world, "abandon")))
    assert not _chain(world).equipped
    assert not [
        e
        for e in world.state().active_effects
        if e.source.record_key == "equipment.armor.category"
    ]


def test_a_grant_creates_new_unworn_items_once_per_key(world: _World) -> None:
    before = _held(world)
    _delivered(_turn(world, _grant(world)))
    after = _held(world)
    added = [h for h in after if h not in before]
    assert sorted((r, w, v) for _, r, w, v in added) == [
        (LONGSWORD, False, 1),
        (LONGSWORD, False, 1),
    ]
    assert set(before) <= set(after)  # nothing held changed
    [record] = world.state().item_grants
    assert record.grant_key == "crypt-chest"
    assert {str(i) for i in record.item_ids} == {i for i, *_ in added}
    [evidence] = [r["gamemaster_item_grant"] for r in _records(world, "item_grant")]
    assert evidence["reason"] == "found in the crypt's iron chest"
    assert evidence["recipient"] == f"character:{world.me.subject_id}"
    assert {c["item_id"] for c in evidence["created"]} == {i for i, *_ in added}
    # The same key again is refused before any write.
    again = _turn(world, _grant(world))
    assert again.disposition is not PipelineDisposition.DELIVERED
    assert "already granted" in (again.pipeline_error_summary or "")
    assert _held(world) == after and len(world.state().item_grants) == 1
    # Another key is another grant.
    _delivered(_turn(world, _grant(world, key="merchant-gift")))
    assert len(_held(world)) == len(after) + 2


def test_a_granted_crowbar_then_aids_the_heros_strength_check(world: _World) -> None:
    """The GameMaster grants a Crowbar found in play; a later Turn's Strength
    check names it (the leverage applies): the roll records its Advantage."""
    crowbar = {"record_key": CROWBAR, "component_key": "crowbar"}
    _delivered(_turn(world, _grant(world, key="cellar-crowbar", items=[crowbar])))
    [held] = [
        i for i in world.adjudication.character().items if i.record_key == CROWBAR
    ]
    check = {
        "check_label": "Force the door",
        "subsystem_tag": "check",
        "visibility": "shown",
        "operation": "difficulty_check",
        "ability": "strength",
        "difficulty": "medium",
        "aid_item_id": str(held.item_id),
    }
    _delivered(_turn(world, check))
    [made] = _records(world, "difficulty_check")
    assert CROWBAR in made["advantage_sources"]
    assert f"item:{CROWBAR}" in made["authorities"]


@pytest.fixture()
def shop(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[_World]:
    """A world whose binding types the candidate's table prices and coins."""
    from tests.services.dnd5e_state.test_starting_equipment import gear_index

    made = reroll._world(  # noqa: SLF001
        session_factory, monkeypatch, index=gear_index(selected_index()), species=None
    )
    yield made
    made.rig.orch.close()


def test_the_hero_buys_what_the_sojourner_asked_and_a_companion_is_bought_for(
    shop: _World,
) -> None:
    """A bounty in coins, then the Sojourner's own purchase at the chandler
    the GameMaster names (table price, the purse's coins, change back), then
    the GameMaster's purchase for a companion from its own purse. Every
    sheet, purse and holding is read back from the store."""
    world = shop
    _delivered(_turn(world, _grant(world, key="bounty", items=[], coins={"gp": 5})))
    purse = {str(k): v for k, v in world.state().currency.items()}
    held = _held(world)
    me = {"kind": "character", "subject_id": str(world.me.subject_id)}
    buy = {
        "check_label": "Purchase",
        "subsystem_tag": "gear",
        "visibility": "shown",
        "operation": "purchase",
        "purchase": {
            "purchase_key": "chandler-rope",
            "buyer": me,
            "available_from": "the chandler on Wick Street",
            "items": [{"record_key": "equipment.adventuring_gear.rope"}],
            "pays": {"gp": 1},
            "player_request": "buy a rope",
        },
    }
    world.adjudication.rolls = [buy]
    # Not asked for this Turn: refused, nothing written.
    refused = world.rig.turn("I look over the chandler's wares.")
    assert "word for word" in (refused.pipeline_error_summary or "")
    assert world.state().purchases is None
    world.adjudication.rolls = [buy]
    _delivered(world.rig.turn("I buy a rope from the chandler."))
    stored = {str(k): v for k, v in world.state().currency.items()}
    assert stored["gp"] == purse["gp"] - 1
    [bought] = [h for h in _held(world) if h not in held]
    assert bought[1] == "equipment.adventuring_gear.rope"
    [evidence] = [r["purchase"] for r in _records(world, "purchase")]
    assert evidence["table_price_gp"] == "1" and evidence["authorized_by"] == (
        "player_request"
    )
    world.adjudication.rolls = [buy]
    again = world.rig.turn("I buy a rope from the chandler.")
    assert "already bought" in (again.pipeline_error_summary or "")
    # The GameMaster buys for a companion, from the companion's purse.
    sheet = party._companion(world)  # noqa: SLF001
    pay = _grant(world, key="tamsin-pay", items=[], coins={"cp": 3})
    pay["item_grant"]["recipient"]["subject_id"] = str(sheet)
    party._provide(world, party._GameMaster([pay]))  # noqa: SLF001
    _delivered(world.rig.turn("We pay Tamsin a few coppers."))
    before = party._sheet(world, sheet).state.currency  # noqa: SLF001
    theirs = json.loads(json.dumps(buy))
    theirs["purchase"] |= {
        "purchase_key": "tamsin-torch",
        "buyer": {"kind": "character", "subject_id": str(sheet)},
        "items": [{"record_key": "equipment.adventuring_gear.torch"}],
        "pays": {"cp": 1},
        "player_request": None,
    }
    party._provide(world, party._GameMaster([theirs]))  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin picks up a torch."))
    after = party._sheet(world, sheet).state  # noqa: SLF001
    assert after.currency[Currency.CP] == before[Currency.CP] - 1
    assert {str(k): v for k, v in world.state().currency.items()} == stored


@pytest.fixture()
def dark(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[_World]:
    """A world whose binding types the candidate's light, fuel and kindling."""
    from tests.pipeline.rpg.test_m2_light import _index

    made = reroll._world(  # noqa: SLF001
        session_factory, monkeypatch, index=_index(selected_index()), species=None
    )
    yield made
    made.rig.orch.close()


def test_a_torch_lit_in_one_turn_burns_out_after_the_attested_hour(
    dark: _World,
) -> None:
    """Granted a Torch and a Tinderbox, the hero lights it; the GameMaster's
    attested time carries over Turns and reload until the hour is up and the
    Torch is gone, read back from the store each time."""
    world = dark
    kit = [
        {"record_key": "equipment.adventuring_gear.torch"},
        {"record_key": "equipment.adventuring_gear", "component_key": "tinderbox"},
    ]
    _delivered(_turn(world, _grant(world, key="crypt-kit", items=kit)))
    hero = world.adjudication.character()
    [torch] = [i for i in hero.items if i.record_key.endswith(".torch")]
    [box] = [i for i in hero.items if i.component_key == "tinderbox"]

    def handle(mode: str, seconds: int | None = None) -> dict[str, Any]:
        roll: dict[str, Any] = {
            "check_label": "Light",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "light_source",
            "light": {"mode": mode, "item_id": str(torch.item_id)},
        }
        if mode == "light":
            roll["light"]["tinderbox_item_id"] = str(box.item_id)
        if seconds is not None:
            roll["attestation"] = {
                "instance_id": f"light:{torch.item_id}",
                "elapsed_seconds": seconds,
            }
        return roll

    _delivered(_turn(world, handle("light")))
    [lit] = [
        e for e in world.state().active_effects if e.instance_id.startswith("light:")
    ]
    assert lit.elapsed_seconds == 0
    _delivered(_turn(world, handle("elapsed", 2400)))
    [lit] = [
        e for e in world.state().active_effects if e.instance_id.startswith("light:")
    ]
    assert lit.elapsed_seconds == 2400
    _delivered(_turn(world, handle("elapsed", 3600)))
    assert not [
        e for e in world.state().active_effects if e.instance_id.startswith("light:")
    ]
    assert not [
        i for i in world.adjudication.character().items if i.item_id == torch.item_id
    ]
    results = [r["light_source"]["result"] for r in _records(world, "light_source")]
    assert results == ["lit", "burning", "burned_out"]


def test_a_reward_in_coins_reaches_the_stored_purse_once(world: _World) -> None:
    held, purse = _held(world), dict(world.state().currency or {})
    reward = _grant(world, key="bounty", items=[], coins={"gp": 30, "sp": 5})
    _delivered(_turn(world, reward))
    stored = {str(k): v for k, v in (world.state().currency or {}).items()}
    assert stored["gp"] == purse.get(Currency.GP, 0) + 30
    assert stored["sp"] == purse.get(Currency.SP, 0) + 5
    assert _held(world) == held  # coins only
    [evidence] = [r["gamemaster_item_grant"] for r in _records(world, "item_grant")]
    assert evidence["coins"] == {"gp": 30, "sp": 5}
    again = _turn(world, reward)
    assert "already granted" in (again.pipeline_error_summary or "")
    assert {str(k): v for k, v in world.state().currency.items()} == stored


@pytest.fixture()
def armed(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[_World]:
    """A world whose binding types the candidate's thrown flasks and Net."""
    from tests.pipeline.rpg.test_m2_thrown import _index

    made = reroll._world(  # noqa: SLF001
        session_factory, monkeypatch, index=_index(selected_index()), species=None
    )
    yield made
    made.rig.orch.close()


def test_a_flask_of_acid_thrown_on_the_heros_turn_is_spent_and_lands(
    armed: _World,
) -> None:
    """Granted two flasks, the hero throws one at the wolf on its own turn
    in place of an attack: one flask left, the wolf's stored Hit Points
    lower by exactly the recorded damage on a failed save, unchanged on a
    success; a throw out of the typed range is refused and writes nothing."""
    world = armed
    two = [{"record_key": "equipment.adventuring_gear.acid", "quantity": 2}]
    _delivered(_turn(world, _grant(world, key="alchemist-gift", items=two)))
    [acid] = [
        i for i in world.adjudication.character().items if i.record_key.endswith("acid")
    ]

    def throw(feet: int) -> dict[str, Any]:
        return {
            "check_label": "Throw",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "thrown_item",
            "thrown": {
                "item_id": str(acid.item_id),
                "target": {"kind": "creature", "subject_id": str(world.wolf)},
                "target_seen": True,
                "distance_ft": feet,
            },
        }

    begin = reroll._edge("begin_turn", world.me)  # noqa: SLF001
    hp = world.wolf_hp()
    refused = _turn(world, begin, throw(25))
    assert "reaches 20 feet" in (refused.pipeline_error_summary or "")
    assert world.wolf_hp() == hp
    _delivered(_turn(world, begin, throw(15)))
    [left] = [
        i for i in world.adjudication.character().items if i.item_id == acid.item_id
    ]
    assert left.quantity == 1
    [done] = _records(world, "thrown_item")
    assert "beast" not in json.dumps(done).lower()  # no creature type stated
    if done["result"] == "damaged":
        assert world.wolf_hp() == max(0, hp - done["damage_rolled"])
    else:
        assert done["result"] == "resisted" and world.wolf_hp() == hp


def _wolf_conditions(world: _World) -> list[Any]:
    with world.rig.session_factory() as s:
        stored = state_store.get_creature(s, world.wolf)
    assert stored is not None
    return list(stored.state.conditions or ())


def test_a_net_holds_the_wolf_across_turns_until_it_breaks_free(
    armed: _World, faces: list[int]  # noqa: F811 - the fixture
) -> None:
    """The hero's Net (in place of an attack) Restrains the wolf on its
    failed save, kept in the store; the hero's club attack on it still
    resolves; on the wolf's own turn its action and Strength (Athletics)
    check against the Net's typed DC 10 frees it, read back each time."""
    world = armed
    net = [{"record_key": "equipment.adventuring_gear.net"}]
    _delivered(_turn(world, _grant(world, key="fisher-net", items=net)))
    [held] = [
        i for i in world.adjudication.character().items if i.record_key.endswith("net")
    ]
    edge = reroll._edge  # noqa: SLF001
    wolf = {"kind": "creature", "subject_id": str(world.wolf)}
    throw = {
        "check_label": "Throw",
        "subsystem_tag": "gear",
        "visibility": "shown",
        "operation": "thrown_item",
        "thrown": {
            "item_id": str(held.item_id),
            "target": wolf,
            "target_seen": True,
            "distance_ft": 10,
        },
    }
    faces[:] = [1]  # the wolf's Dexterity save fails
    _delivered(_turn(world, edge("begin_turn", world.me), throw))
    [netted] = _wolf_conditions(world)
    assert netted.condition.value == "restrained"
    assert netted.source.component_key == "net"
    hero = world.adjudication.character()
    assert not [i for i in hero.items if i.item_id == held.item_id]
    club = reroll._club(world)  # noqa: SLF001
    # The throw was the Attack action's one attack (no Extra Attack).
    refused = _turn(world, club)
    assert "allows 1 attack roll" in (refused.pipeline_error_summary or "")
    free = {
        "check_label": "Free from the Net",
        "subsystem_tag": "gear",
        "visibility": "shown",
        "operation": "thrown_item",
        "net_escape": {"restrained": wolf, "escaper": wolf},
    }
    faces[:] = [2]  # the wolf's own check fails: still held
    turn = (edge("end_turn", world.me), edge("begin_turn", world.foe), free)
    _delivered(_turn(world, *turn))
    assert _wolf_conditions(world) == [netted]
    # The hero's next turn: its club attack on the netted wolf resolves.
    faces[:] = [15, 15]
    turn = (edge("end_turn", world.foe), edge("begin_turn", world.me), club)
    _delivered(_turn(world, *turn))
    assert _wolf_conditions(world) == [netted]
    faces[:] = [19]
    turn = (edge("end_turn", world.me), edge("begin_turn", world.foe), free)
    _delivered(_turn(world, *turn))
    assert _wolf_conditions(world) == []
    escapes = [r for r in _records(world, "thrown_item") if "net_escape" in r]
    assert [r["net_escape"]["result"] for r in escapes] == ["held", "freed"]
    assert escapes[0]["net_escape"]["dc"] == 10


def _wolf_burning(world: _World) -> bool:
    with world.rig.session_factory() as s:
        stored = state_store.get_creature(s, world.wolf)
    assert stored is not None
    effects = stored.state.active_effects or ()
    return any(e.instance_id.startswith("burning:") for e in effects)


def test_alchemists_fire_burns_the_wolf_at_its_turn_start_until_put_out(
    armed: _World, faces: list[int]  # noqa: F811 - the fixture
) -> None:
    """The hero's Alchemist's Fire sets the wolf Burning (stored); its turn
    begins with Burning's typed 1d4 Fire rolled by code; it puts the fire
    out with its own action and drops Prone, read back from the store."""
    world = armed
    fire = [{"record_key": "equipment.adventuring_gear.alchemists_fire"}]
    _delivered(_turn(world, _grant(world, key="alchemist-fire", items=fire)))
    [flask] = [
        i
        for i in world.adjudication.character().items
        if i.record_key.endswith("alchemists_fire")
    ]
    edge = reroll._edge  # noqa: SLF001
    wolf = {"kind": "creature", "subject_id": str(world.wolf)}
    throw = {
        "check_label": "Throw",
        "subsystem_tag": "gear",
        "visibility": "shown",
        "operation": "thrown_item",
        "thrown": {
            "item_id": str(flask.item_id),
            "target": wolf,
            "target_seen": True,
            "distance_ft": 10,
        },
    }
    hp = world.wolf_hp()
    faces[:] = [1]  # the wolf's save fails; the 1d4 is 3 (others)
    _delivered(_turn(world, edge("begin_turn", world.me), throw))
    assert _wolf_burning(world) and world.wolf_hp() == hp - 3
    # The wolf's turn begins: Burning's 1d4 Fire (3), rolled by code.
    _delivered(_turn(world, edge("end_turn", world.me), edge("begin_turn", world.foe)))
    assert world.wolf_hp() == hp - 6 and _wolf_burning(world)
    [began] = [r for r in _records(world, "begin_turn") if "burning" in r]
    assert began["burning"]["damage_rolled"] == 3
    put_out = {
        "check_label": "Put out the fire",
        "subsystem_tag": "gear",
        "visibility": "shown",
        "operation": "burning",
        "burning": {"subject": wolf, "how": "self"},
    }
    _delivered(_turn(world, put_out))
    assert not _wolf_burning(world)
    assert [c.condition.value for c in _wolf_conditions(world)] == ["prone"]
    # Its next turn begins with no Burning damage.
    _delivered(_turn(world, edge("end_turn", world.foe), edge("begin_turn", world.me)))
    _delivered(_turn(world, edge("end_turn", world.me), edge("begin_turn", world.foe)))
    assert world.wolf_hp() == hp - 6


@pytest.fixture()
def strewn(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[_World]:
    """A world whose binding types the candidate's thrown flasks and hazards."""
    from tests.pipeline.rpg.test_m2_hazards import _index as hazards
    from tests.pipeline.rpg.test_m2_thrown import _index as thrown

    made = reroll._world(  # noqa: SLF001
        session_factory,
        monkeypatch,
        index=hazards(thrown(selected_index())),
        species=None,
    )
    yield made
    made.rig.orch.close()


def _wolf_effects(world: _World) -> list[str]:
    with world.rig.session_factory() as s:
        stored = state_store.get_creature(s, world.wolf)
    assert stored is not None
    return [e.instance_id for e in stored.state.active_effects or ()]


def test_caltrops_spread_on_the_heros_turn_stop_the_wolf_that_enters(
    strewn: _World, faces: list[int]  # noqa: F811 - the fixture
) -> None:
    """Off the map: the hero spreads granted Caltrops with its action (the
    GameMaster's stated 5 feet); on the wolf's turn the GameMaster states it
    enters: its failed DC 15 save costs 1 Hit Point and leaves its Speed 0,
    stored, until the start of its next turn; a second entry that turn is
    refused and writes nothing. Read back from the store each time."""
    world = strewn
    bag = [{"record_key": "equipment.adventuring_gear.caltrops"}]
    item_grant = _grant(world, key="caltrops", items=bag)
    # On the map: refused by name before any spend (the areas are Duet's).
    _delivered(_turn(world, item_grant))
    [held] = [
        i
        for i in world.adjudication.character().items
        if i.record_key.endswith("caltrops")
    ]
    on_map = _turn(
        world,
        reroll._edge("begin_turn", world.me),  # noqa: SLF001
        {
            "check_label": "Caltrops",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "hazard",
            "hazard": {"mode": "place", "item_id": str(held.item_id), "distance_ft": 5},
        },
    )
    assert "wait for the mapper" in (on_map.pipeline_error_summary or "")
    assert not world.state().active_effects
    # The same story told without a map (no scene service).
    world.rig.orch._spatial = None  # noqa: SLF001
    edge = reroll._edge  # noqa: SLF001
    wolf = {"kind": "creature", "subject_id": str(world.wolf)}

    def hazard(**sel: Any) -> dict[str, Any]:
        return {
            "check_label": "Caltrops",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "hazard",
            "hazard": sel,
        }

    place = hazard(mode="place", item_id=str(held.item_id), distance_ft=5)
    _delivered(_turn(world, edge("begin_turn", world.me), place))
    [placed] = [r["hazard"] for r in _records(world, "hazard")]
    spread = placed["instance_id"]
    assert any(e.instance_id == spread for e in world.state().active_effects)
    hp = world.wolf_hp()
    enter = hazard(mode="enter", hazard=spread, subject=wolf)
    faces[:] = [1]  # the wolf's Dexterity save fails
    turn = (edge("end_turn", world.me), edge("begin_turn", world.foe), enter)
    _delivered(_turn(world, *turn))
    assert world.wolf_hp() == hp - 1
    stopped = f"hazard_speed:{world.wolf}"
    assert stopped in _wolf_effects(world)
    again = _turn(world, enter)  # the same turn: "first time on a turn" only
    # Refused ("already used this turn"; the party hears a generic line).
    assert again.disposition is not PipelineDisposition.DELIVERED
    assert world.wolf_hp() == hp - 1
    # Speed 0 lasts through the hero's turn, to the start of the wolf's next.
    _delivered(_turn(world, edge("end_turn", world.foe), edge("begin_turn", world.me)))
    assert stopped in _wolf_effects(world)
    _delivered(_turn(world, edge("end_turn", world.me), edge("begin_turn", world.foe)))
    assert stopped not in _wolf_effects(world)
    results = [r["hazard"]["result"] for r in _records(world, "hazard")]
    assert results == ["placed", "failed"]


def test_lit_oil_burns_once_per_turn_and_goes_out_after_its_rounds(
    strewn: _World,
) -> None:
    """Off the map: the hero pours and lights Oil on its turn; the wolf
    entering takes the typed 5 Fire; on its own turn ending there it takes 5
    once, a second entry that turn refused; the real end edges carry the
    fire to the end of the hero's turn two rounds on, then it is gone from
    the store."""
    world = strewn
    world.rig.orch._spatial = None  # noqa: SLF001 - a story told without a map
    oil = [{"record_key": "equipment.adventuring_gear", "component_key": "oil"}]
    _delivered(_turn(world, _grant(world, key="oil", items=oil)))
    [flask] = [
        i for i in world.adjudication.character().items if i.component_key == "oil"
    ]
    edge = reroll._edge  # noqa: SLF001
    wolf = {"kind": "creature", "subject_id": str(world.wolf)}

    def hazard(**sel: Any) -> dict[str, Any]:
        return {
            "check_label": "Oil",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "hazard",
            "hazard": sel,
        }

    place = hazard(
        mode="place", item_id=str(flask.item_id), distance_ft=5, level_ground=True
    )
    _delivered(_turn(world, edge("begin_turn", world.me), place))
    [placed] = [r["hazard"] for r in _records(world, "hazard")]
    pool = placed["instance_id"]
    _delivered(_turn(world, hazard(mode="light", hazard=pool)))

    def burning_pool() -> list[str]:
        return [
            e.started_marker or ""
            for e in world.state().active_effects
            if e.instance_id == pool
        ]

    assert burning_pool() == ["rounds:2"]
    hp = world.wolf_hp()
    _delivered(_turn(world, hazard(mode="enter", hazard=pool, subject=wolf)))
    assert world.wolf_hp() == hp - 5
    end_there = hazard(mode="end_turn", hazard=pool, subject=wolf)
    turn = (edge("end_turn", world.me), edge("begin_turn", world.foe), end_there)
    _delivered(_turn(world, *turn))
    assert world.wolf_hp() == hp - 10
    again = _turn(world, hazard(mode="enter", hazard=pool, subject=wolf))
    assert again.disposition is not PipelineDisposition.DELIVERED
    assert world.wolf_hp() == hp - 10 and burning_pool() == ["rounds:2"]
    # Round 1 ends with the hero's next turn; round 2 with the one after.
    _delivered(_turn(world, edge("end_turn", world.foe), edge("begin_turn", world.me)))
    _delivered(_turn(world, edge("end_turn", world.me)))
    assert burning_pool() == ["rounds:1"]
    _delivered(_turn(world, edge("begin_turn", world.foe), edge("end_turn", world.foe)))
    _delivered(_turn(world, edge("begin_turn", world.me), edge("end_turn", world.me)))
    assert burning_pool() == []
    results = [r["hazard"]["result"] for r in _records(world, "hazard")]
    assert results == ["placed", "lit", "burned", "burned"]


def test_oil_on_the_wolf_adds_its_fire_to_alchemists_fire(
    strewn: _World, faces: list[int]  # noqa: F811 - the fixture
) -> None:
    """The hero douses the wolf with Oil, then (next turn) throws Alchemist's
    Fire: the stored Hit Points drop by the fire's 3 and the oil's typed 5,
    and the wolf's turn-start Burning adds the oil's 5 again."""
    world = strewn
    kit = [
        {"record_key": "equipment.adventuring_gear", "component_key": "oil"},
        {"record_key": "equipment.adventuring_gear.alchemists_fire"},
    ]
    _delivered(_turn(world, _grant(world, key="oil-and-fire", items=kit)))
    hero = world.adjudication.character()
    [oil] = [i for i in hero.items if i.component_key == "oil"]
    [flask] = [i for i in hero.items if i.record_key.endswith("alchemists_fire")]
    edge = reroll._edge  # noqa: SLF001
    wolf = {"kind": "creature", "subject_id": str(world.wolf)}

    def throw(thing: Any) -> dict[str, Any]:
        return {
            "check_label": "Throw",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "thrown_item",
            "thrown": {
                "item_id": str(thing.item_id),
                "target": wolf,
                "target_seen": True,
                "distance_ft": 10,
            },
        }

    faces[:] = [1]
    _delivered(_turn(world, edge("begin_turn", world.me), throw(oil)))
    assert f"oil:{world.wolf}" in _wolf_effects(world)
    hp = world.wolf_hp()
    faces[:] = [1]
    turn = (edge("end_turn", world.me), edge("begin_turn", world.foe))
    _delivered(_turn(world, *turn))
    turn = (edge("end_turn", world.foe), edge("begin_turn", world.me), throw(flask))
    _delivered(_turn(world, *turn))
    assert world.wolf_hp() == hp - 8
    [lit] = [r for r in _records(world, "thrown_item") if r.get("burning")]
    assert lit["damage"]["burning_oil"]["extra"] == 5
    _delivered(_turn(world, edge("end_turn", world.me), edge("begin_turn", world.foe)))
    assert world.wolf_hp() == hp - 16  # Burning's 3 and the oil's 5
