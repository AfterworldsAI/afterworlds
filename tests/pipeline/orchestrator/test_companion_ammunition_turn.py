"""#231 M2 B1: a classed companion fires its own ammunition in a delivered
Turn. The Turn's ammunition preflight counts each shot against its
attacker's own sheet (it once counted every shot against the hero, so a
companion's arrows "held 0"); one is expended hit or miss, from that sheet
only; a wrong holder or a shortage is refused before any die; a failed
delivery spends nothing and its retry spends once."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.service import _ammunition_supply
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from tests.pipeline.orchestrator.test_companion_turn import (
    _as,
    _companion,
    _companion_ref,
    _GameMaster,
    _provide,
    _turn,
)
from tests.pipeline.orchestrator.test_reroll_turn import (
    _delivered,
    _edge,
    _ref,
    _World,
    faces,  # noqa: F401 - fixture
    opened,  # noqa: F401 - fixture
)

BOW, ARROWS = "equipment.weapons.shortbow", "equipment.adventuring_gear.arrows"


def _give(world: _World, sheet: UUID, record: str, **kw: Any) -> UUID:
    with world.rig.session_factory() as s:
        item = create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, sheet),
            record,
            now="t",
            **kw,
        )
        s.commit()
    return item.item_id


def _quantity(world: _World, sheet: UUID, item_id: UUID) -> int:
    with world.rig.session_factory() as s:
        items = items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
    # An item spent to none leaves the holdings.
    return next((i.quantity for i in items if i.item_id == item_id), 0)


def _archers(world: _World, companion_arrows: int) -> tuple[UUID, dict[str, UUID]]:
    """The companion with a shortbow and *companion_arrows* arrows; the hero
    with a shortbow and 5 arrows of their own."""
    sheet = _companion(world)
    hero = world.rig.sheet.sheet_id
    ids = {
        "bow": _give(world, sheet, BOW, equipped=True),
        "arrows": _give(world, sheet, ARROWS, quantity=companion_arrows),
        "hero_bow": _give(world, hero, BOW, equipped=True),
        "hero_arrows": _give(world, hero, ARROWS, quantity=5),
    }
    return sheet, ids


def _shot(world: _World, bow: UUID, arrows: UUID) -> dict[str, Any]:
    return {
        "check_label": "Shortbow shot",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": str(bow),
            "ammunition_item_id": str(arrows),
            "target": _ref(world.foe),
            "range": "within_normal_range",
            "hostiles_within_5_feet": [],
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": {"held": [{"item_id": str(bow), "hands": 2}], "free_hands": 0},
        },
    }


@pytest.mark.parametrize("d20", [18, 2], ids=["hit", "miss"])
def test_a_companions_shot_spends_its_own_arrow_hit_or_miss(
    opened: Any, faces: list[int], d20: int  # noqa: F811
) -> None:
    world = opened(_player=True)
    sheet, ids = _archers(world, companion_arrows=3)
    hero_before = world.adjudication.character().stored
    shot = _as(_shot(world, ids["bow"], ids["arrows"]), sheet)
    _provide(
        world,
        _GameMaster([_as(_edge("begin_turn", _companion_ref(sheet)), sheet), shot]),
    )
    faces[:] = [d20]
    wolf = world.wolf_hp()
    _delivered(_turn(world))
    assert _quantity(world, sheet, ids["arrows"]) == 2
    assert _quantity(world, world.rig.sheet.sheet_id, ids["hero_arrows"]) == 5
    assert (world.wolf_hp() < wolf) is (d20 == 18)
    assert world.adjudication.character().stored.revision == hero_before.revision


def test_a_companion_firing_the_heros_arrows_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_player=True)
    sheet, ids = _archers(world, companion_arrows=3)
    shot = _as(_shot(world, ids["bow"], ids["hero_arrows"]), sheet)
    _provide(
        world,
        _GameMaster([_as(_edge("begin_turn", _companion_ref(sheet)), sheet), shot]),
    )
    result = _turn(world)
    assert result.disposition is not PipelineDisposition.DELIVERED
    # The party sees a reworded refusal; the pass raised the exact one.
    assert any("holds 0 of" in str(e) for e in world.adjudication.raised)
    assert world.drawn == []  # type: ignore[attr-defined]
    assert _quantity(world, sheet, ids["arrows"]) == 3
    assert _quantity(world, world.rig.sheet.sheet_id, ids["hero_arrows"]) == 5


def test_a_failed_delivery_spends_no_arrow_and_its_retry_spends_one(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_player=True)
    sheet, ids = _archers(world, companion_arrows=1)
    rolls = [
        _as(_edge("begin_turn", _companion_ref(sheet)), sheet),
        _as(_shot(world, ids["bow"], ids["arrows"]), sheet),
    ]
    _provide(world, _GameMaster(rolls))
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    assert _turn(world).disposition is PipelineDisposition.PIPELINE_ERROR
    assert _quantity(world, sheet, ids["arrows"]) == 1
    writer.raise_exc = None
    _delivered(_turn(world))
    assert _quantity(world, sheet, ids["arrows"]) == 0
    # Reloaded, its last arrow gone: the next shot is refused before any die.
    companion = world.companion_read(world.rig.story_id, _companion_ref(sheet))  # type: ignore[attr-defined]
    subjects = {("character", str(sheet)): companion}
    again = RollProposal.model_validate(rolls[1])
    with pytest.raises(AdjudicationRefusal, match="holds 0 of"):
        _ammunition_supply([again], world.adjudication.character(), subjects)


def test_the_preflight_counts_each_attackers_own_supply(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Mixed hero and companion shots aggregate per sheet: each may fire
    what it holds; two companion shots from one arrow are refused."""
    world = opened(_player=True)
    sheet, ids = _archers(world, companion_arrows=1)
    hero = world.adjudication.character()
    companion = world.companion_read(world.rig.story_id, _companion_ref(sheet))  # type: ignore[attr-defined]
    subjects = {("character", str(sheet)): companion}
    mine = RollProposal.model_validate(
        _shot(world, ids["hero_bow"], ids["hero_arrows"])
    )
    theirs = RollProposal.model_validate(
        _as(_shot(world, ids["bow"], ids["arrows"]), sheet)
    )
    _ammunition_supply([mine, theirs, mine], hero, subjects)
    with pytest.raises(AdjudicationRefusal, match="fires 2 .* holds 1 of"):
        _ammunition_supply([theirs, mine, theirs], hero, subjects)
