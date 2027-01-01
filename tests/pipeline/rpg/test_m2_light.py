"""#231 M2 gear: light sources (``light_source``, :mod:`.light`).

The candidate's own light, kindling, fuel and hood facts (``equipment.md``
:1356, :1522, :1530, :1568, :1668, :1672), asserted recorded in the
selected C28 index (C27 typed none). Time is the
GameMaster's attested total (Owner ruling A).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    Encounter,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import LifecycleAttestation, LightSelection, RollProposal
from afterworlds.pipeline.rpg import economy, light, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.pipeline.rpg import c28_pending
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

GEAR = "equipment.adventuring_gear"
TORCH = (f"{GEAR}.torch", "torch")
FAMILIES = ("light_emission", "kindling", "fuel_duration", "light_mode")


def _index(base: Any = None) -> Any:
    found: dict[tuple[str, str], list[object]] = {}
    for e in c28_pending._entries():  # noqa: SLF001
        if e["fact"]["family"] in FAMILIES and e["record_key"].startswith(GEAR):
            found.setdefault((e["record_key"], e["component_key"]), []).append(
                fact_from_payload(e["fact"])
            )
    return c28_pending.recorded(base or real_index(), found)


def _gear(record: str, component: str | None = None, quantity: int = 1) -> Any:
    return dataclasses.replace(item(record, quantity), component_key=component)


def _hero(*items: Any, index: Any = None) -> Any:
    state = legal_character(real_index(), "classes.fighter", 1)
    return srd_character(state, items=items, index=index or _index())


def _op(source: Any, mode: str, seconds: int | None = None, **ids: Any) -> RollProposal:
    return RollProposal(
        check_label="Light",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="light_source",
        light=LightSelection(mode=mode, item_id=source.item_id, **ids),
        attestation=(
            None
            if seconds is None
            else LifecycleAttestation(
                instance_id=f"light:{source.item_id}", elapsed_seconds=seconds
            )
        ),
    )


def _run(hero: Any, proposal: RollProposal) -> tuple[Any, dict[str, Any]]:
    record = D20RulesSystemAdapter().resolve_roll(
        proposal, hero, None, None, False, {}, None
    )
    after = with_effects(hero, list(record.sheet_effects))
    state = type(after.stored.state).model_validate_json(
        after.stored.state.model_dump_json()
    )  # a pause and reload
    after = dataclasses.replace(
        after, stored=dataclasses.replace(after.stored, state=state)
    )
    return after, json.loads(record.modifiers_json)["light_source"]


def test_a_torch_burns_its_attested_hour_then_one_is_used_up() -> None:
    torches, box = _gear(*TORCH, quantity=10), _gear(GEAR, "tinderbox")
    hero = _hero(torches, box)
    hero, done = _run(hero, _op(torches, "light", tinderbox_item_id=box.item_id))
    assert done["result"] == "lit" and done["burns_seconds"] == 3600
    [shown] = scene._subject(hero, True)["light"]  # noqa: SLF001
    assert (shown["bright_radius_ft"], shown["dim_beyond_ft"]) == (20, 20)
    hero, done = _run(hero, _op(torches, "elapsed", 1800))
    assert (
        done["result"] == "burning" and light.burning(hero)[0].elapsed_seconds == 1800
    )
    with pytest.raises(AdjudicationRefusal, match="never moves back"):
        _run(hero, _op(torches, "elapsed", 600))
    with pytest.raises(AdjudicationRefusal, match="not typed"):
        _run(hero, _op(torches, "extinguish"))
    hero, done = _run(hero, _op(torches, "elapsed", 3600))
    assert done["result"] == "burned_out" and not light.burning(hero)
    [left] = [i for i in hero.items if i.item_id == torches.item_id]
    assert left.quantity == 9


def test_a_lamp_burns_oil_which_is_kept_when_put_out() -> None:
    lamp, oil, box = (
        _gear(GEAR, "lamp"),
        _gear(GEAR, "oil", 2),
        _gear(GEAR, "tinderbox"),
    )
    hero = _hero(lamp, oil, box)
    with pytest.raises(AdjudicationRefusal, match="flask of Oil"):
        _run(hero, _op(lamp, "light", tinderbox_item_id=box.item_id))
    hero, done = _run(
        hero,
        _op(lamp, "light", tinderbox_item_id=box.item_id, fuel_item_id=oil.item_id),
    )
    assert done["burns_seconds"] == 6 * 3600
    assert [i.quantity for i in hero.items if i.item_id == oil.item_id] == [1]
    hero, done = _run(hero, _op(lamp, "extinguish", 7200))
    assert done["oil_left_seconds"] == 4 * 3600 and not light.burning(hero)
    # Lit again: the oil left burns first, no flask spent.
    hero, done = _run(hero, _op(lamp, "light", tinderbox_item_id=box.item_id))
    assert done["burns_seconds"] == 4 * 3600 and "oil_spent" not in done
    hero, done = _run(hero, _op(lamp, "elapsed", 4 * 3600))
    assert done["result"] == "burned_out"
    [held] = [i for i in hero.items if i.item_id == lamp.item_id]
    assert held.charges_remaining == 0


def test_the_hood_dims_a_hooded_lantern_and_costs_a_bonus_action_in_combat() -> None:
    lantern, oil = _gear(GEAR, "lantern_hooded"), _gear(GEAR, "oil")
    box = _gear(GEAR, "tinderbox")
    hero = _hero(lantern, oil, box)
    lit = _op(lantern, "light", tinderbox_item_id=box.item_id, fuel_item_id=oil.item_id)
    hero, _ = _run(hero, lit)
    hero, done = _run(hero, _op(lantern, "lower_hood"))
    [shown] = scene._subject(hero, True)["light"]  # noqa: SLF001
    assert shown["hood_lowered"] and shown["dim_radius_ft"] == 5
    me = SubjectReference(kind="character", subject_id=hero.subject_id)
    fighting = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1),
        next_instance=2,
        encounter=Encounter(
            encounter_id=uuid4(), order=(InitiativeEntry(subject=me, total=10),)
        ),
    )
    [use] = economy.costs(_op(lantern, "raise_hood"), hero, {}, fighting)
    assert "bonus" in str(use).lower()
    assert economy.costs(_op(lantern, "elapsed", 60), hero, {}, fighting) == []
    with pytest.raises(AdjudicationRefusal, match="no typed hood"):
        torch = _gear(*TORCH)
        _run(_hero(torch, box), _op(torch, "lower_hood"))


def test_rolls_while_a_light_burns_are_not_refused() -> None:
    """A lit Lantern with its hood lowered changes no check, save, attack or
    Armor Class (:data:`.mastery.EXECUTED_INSTANCES`)."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg import checks, saves
    from afterworlds.pipeline.rpg.defense import armor_class
    from tests.pipeline.rpg.test_bounded_checks import _op as check

    lantern, oil = _gear(GEAR, "lantern_hooded"), _gear(GEAR, "oil")
    box, sword = _gear(GEAR, "tinderbox"), item("equipment.weapons.longsword")
    hero = _hero(lantern, oil, box, sword)
    lit = _op(lantern, "light", tinderbox_item_id=box.item_id, fuel_item_id=oil.item_id)
    hero, _ = _run(hero, lit)
    hero, _ = _run(hero, _op(lantern, "lower_hood"))
    assert len(light.burning(hero)) == 1 and light.burning(hero, "hood:")
    checks.prepare(
        check(
            "difficulty_check", ability="strength", skill="athletics", difficulty="easy"
        ),
        hero,
    )
    saves.prepare(hero, AbilityScore.DEXTERITY, 12, "test")
    armor_class(hero)
    from afterworlds.pipeline.rpg.mastery import other_effects

    # Attacks, damage, checks and defense all read effects through this.
    assert other_effects(hero) == ()


def test_without_a_tinderbox_or_under_c27_it_is_refused() -> None:
    torch, box = _gear(*TORCH), _gear(GEAR, "tinderbox")
    with pytest.raises(AdjudicationRefusal, match="Tinderbox"):
        _run(_hero(torch), _op(torch, "light"))
    untyped = c28_pending.without_families(real_index(), *FAMILIES)
    with pytest.raises(AdjudicationRefusal, match="types no single") as caught:
        _run(
            _hero(torch, box, index=untyped),
            _op(torch, "light", tinderbox_item_id=box.item_id),
        )
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
