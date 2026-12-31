"""#231 M2 gear: Antitoxin, Basic Poison and the Torch as a weapon.

The candidate's own ``gear_rule`` and ``item_weapon_use`` facts
(``equipment.md`` Antitoxin, Basic Poison, Torch), asserted recorded in the selected C28
index.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    fact_from_payload,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import GearUseSelection, LifecycleAttestation, RollProposal
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.saves import prepare as prepare_save
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.pipeline.rpg import c28_pending
from tests.pipeline.rpg.test_weapon_attacks import (
    _creature,
    _dice,
    _fighter,
    _proposal,
    _run,
)
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

GEAR = "equipment.adventuring_gear"
FAMILIES = ("gear_rule", "item_weapon_use")
NAMES = ("antitoxin", "poison_basic", "torch")


def _index() -> Any:
    found: dict[tuple[str, str], list[object]] = {}
    for e in c28_pending._entries():  # noqa: SLF001
        if e["fact"]["family"] in FAMILIES and e["component_key"] in NAMES:
            found.setdefault((e["record_key"], e["component_key"]), []).append(
                fact_from_payload(e["fact"])
            )
    return c28_pending.recorded(real_index(), found)


INDEX = None


def _gear(name: str, quantity: int = 1) -> Any:
    return dataclasses.replace(item(f"{GEAR}.{name}", quantity), component_key=name)


def _hero(*items: Any) -> Any:
    global INDEX
    INDEX = INDEX or _index()
    return dataclasses.replace(_fighter(*items), index=INDEX)


def _saver(*items: Any) -> Any:
    """A legal Fighter 1 (its save proficiencies chosen), for saves."""
    global INDEX
    INDEX = INDEX or _index()
    state = legal_character(real_index(), "classes.fighter", 1)
    return srd_character(state, items=items, index=INDEX)


def _wolf() -> Any:
    return dataclasses.replace(_creature("animals.wolf", hp=30), index=INDEX)


def _use(mode: str, seconds: int | None = None, **ids: Any) -> RollProposal:
    return RollProposal(
        check_label="Gear",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="gear_use",
        gear_use=GearUseSelection(mode=mode, **ids),
        attestation=(
            None
            if seconds is None
            else LifecycleAttestation(
                instance_id=ids.pop("instance"), elapsed_seconds=seconds
            )
        ),
    )


def _apply(hero: Any, proposal: RollProposal) -> tuple[Any, dict[str, Any]]:
    record = D20RulesSystemAdapter().resolve_roll(proposal, hero, None, None, False)
    return with_effects(hero, list(record.sheet_effects)), json.loads(
        record.modifiers_json
    )


def _elapsed(instance: str, seconds: int) -> RollProposal:
    return RollProposal(
        check_label="Gear",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="gear_use",
        gear_use=GearUseSelection(mode="elapsed"),
        attestation=LifecycleAttestation(instance_id=instance, elapsed_seconds=seconds),
    )


def test_antitoxin_gives_advantage_against_poisoned_for_its_hour() -> None:
    vial = _gear("antitoxin")
    hero = _saver(vial)
    poisoned = frozenset({ConditionKind.POISONED})
    before = prepare_save(hero, AbilityScore.CONSTITUTION, 10, "x", poisoned)
    hero, done = _apply(hero, _use("drink", item_id=vial.item_id))
    assert done["gear_use"]["result"] == "drunk"
    assert not [i for i in hero.items if i.item_id == vial.item_id]
    source = f"{GEAR}.antitoxin/antitoxin"
    save = prepare_save(hero, AbilityScore.CONSTITUTION, 10, "x", poisoned)
    assert source in save.advantage_sources and source not in before.advantage_sources
    plain = prepare_save(hero, AbilityScore.CONSTITUTION, 10, "x")
    assert source not in plain.advantage_sources
    instance = done["gear_use"]["instance_id"]
    hero, done = _apply(hero, _elapsed(instance, 1800))
    assert done["gear_use"]["result"] == "lasting"
    with pytest.raises(AdjudicationRefusal, match="never moves back"):
        _apply(hero, _elapsed(instance, 60))
    hero, done = _apply(hero, _elapsed(instance, 3600))
    assert done["gear_use"]["result"] == "ended"
    save = prepare_save(hero, AbilityScore.CONSTITUTION, 10, "x", poisoned)
    assert source not in save.advantage_sources


def test_basic_poison_adds_its_dice_to_the_next_piercing_hit_then_ends() -> None:
    dagger, vial = item("equipment.weapons.spear"), _gear("poison_basic")
    hero = _hero(dagger, vial)
    hero, done = _apply(
        hero, _use("coat", item_id=vial.item_id, coated_item_id=dagger.item_id)
    )
    assert done["gear_use"]["result"] == "coated"
    other = _gear("poison_basic")
    with pytest.raises(AdjudicationRefusal, match="at most 1"):
        _apply(
            _hero(dagger, other),
            _use(
                "coat", item_id=other.item_id, coated_item_id=dagger.item_id, pieces=2
            ),
        )
    with pytest.raises(AdjudicationRefusal, match="already coated"):
        _apply(
            dataclasses.replace(hero, items=(*hero.items, other)),
            _use("coat", item_id=other.item_id, coated_item_id=dagger.item_id),
        )
    wolf = _wolf()
    record = _run(hero, wolf, _proposal(wolf, dagger), _dice((18,), (3,)))
    out = json.loads(record.modifiers_json)
    assert "basic_poison" in json.dumps(out)
    after = with_effects(hero, list(record.sheet_effects))
    assert not [
        e for e in after.stored.state.active_effects or () if "poison:" in e.instance_id
    ]
    hit = with_effects(
        wolf, [e for e in record.sheet_effects if e.subject_id == wolf.subject_id]
    )
    plain = _run(after, wolf, _proposal(wolf, dagger), _dice((18,), (3,)))
    assert "basic_poison" not in plain.modifiers_json
    plain_hit = with_effects(
        wolf, [e for e in plain.sheet_effects if e.subject_id == wolf.subject_id]
    )
    lost = 30 - hit.stored.state.hit_points.current
    assert lost == 30 - plain_hit.stored.state.hit_points.current + 3


def test_a_coated_hit_s_pre_roll_bound_counts_its_poison_dice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dark One's Blessing is read before any die on the hit's most: a
    coating's 1d4 Poison (doubled on a Critical, as the rider dice are) is
    in it, and Poison among the types (no false "can't drop")."""
    from afterworlds.ingestion.mechanical.representation import DamageType
    from afterworlds.pipeline.rpg import fiend

    seen: list[tuple[int | None, tuple[Any, ...]]] = []

    def spy(victim: Any, most: Any, *args: Any, types: Any, **kwargs: Any) -> Any:
        seen.append((most, tuple(types)))
        return ()

    monkeypatch.setattr(fiend, "refuse_before", spy)
    spear, vial = item("equipment.weapons.spear"), _gear("poison_basic")
    plain = _hero(spear, vial)
    coated, _ = _apply(
        plain, _use("coat", item_id=vial.item_id, coated_item_id=spear.item_id)
    )
    wolf = _wolf()
    _run(plain, wolf, _proposal(wolf, spear), _dice((18,), (3,)))
    _run(coated, wolf, _proposal(wolf, spear), _dice((18,), (3,)))
    (bare, bare_types), (most, types) = seen
    assert bare is not None and most == bare + 2 * 4
    assert DamageType.POISON in types and DamageType.POISON not in bare_types


def test_a_torch_is_a_simple_melee_weapon_dealing_its_typed_fire() -> None:
    torch = _gear("torch")
    hero, wolf = _hero(torch), _wolf()
    record = _run(hero, wolf, _proposal(wolf, torch), _dice((18,)))
    out = json.loads(record.modifiers_json)
    assert out["weapon"] == f"{GEAR}.torch"
    assert record.outcome in ("success", "critical_success")
    hit = with_effects(
        wolf, [e for e in record.sheet_effects if e.subject_id == wolf.subject_id]
    )
    assert hit.stored.state.hit_points.current < 30  # its typed flat damage
