"""#231 M2 gear: Caltrops, Ball Bearings and Oil spread on the ground
(``hazard``, :mod:`.hazards`), off the map. The candidate's own
``area_hazard`` and ``burning_area`` facts, asserted recorded in the
selected C28 index (C27 typed none). No square is stated
anywhere: the GameMaster's statements are the distance, level ground,
lighting and who entered."""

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
from afterworlds.models.rpg import (
    HazardSelection,
    LifecycleAttestation,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg import economy, hazards, mastery
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_moves import price_creature
from afterworlds.services.dnd5e_state.coordination import EdgeRefused, take_use
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.pipeline.rpg import c28_pending
from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

GEAR = "equipment.adventuring_gear"
FAMILIES = ("area_hazard", "burning_area")


def _index(base: Any = None) -> Any:
    found: dict[tuple[str, str], list[object]] = {}
    for e in c28_pending._entries():  # noqa: SLF001
        if e["fact"]["family"] in FAMILIES:
            found.setdefault((e["record_key"], e["component_key"]), []).append(
                fact_from_payload(e["fact"])
            )
    return c28_pending.recorded(base or real_index(), found)


INDEX: Any = None


def _ix() -> Any:
    global INDEX
    INDEX = INDEX or _index()
    return INDEX


def _gear(name: str, record: str | None = None) -> Any:
    return dataclasses.replace(item(record or f"{GEAR}.{name}", 1), component_key=name)


def _hero(*items: Any) -> Any:
    state = legal_character(real_index(), "classes.fighter", 1)
    return srd_character(state, items=items, index=_ix())


def _wolf() -> Any:
    return dataclasses.replace(_creature("animals.wolf", hp=30), index=_ix())


def _ref(subject: Any, kind: str = "creature") -> SubjectRef:
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _op(seconds: int | None = None, **sel: Any) -> RollProposal:
    instance = sel.get("hazard")
    return RollProposal(
        check_label="Hazard",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="hazard",
        hazard=HazardSelection(**sel),
        attestation=(
            None
            if seconds is None
            else LifecycleAttestation(instance_id=instance, elapsed_seconds=seconds)
        ),
    )


def _turn(subject: Any, kind: str, instance: int) -> TurnCoordination:
    me = SubjectReference(kind=kind, subject_id=subject.subject_id)
    return TurnCoordination(
        active=ActiveTurn(subject=me, instance=instance),
        next_instance=instance + 1,
        encounter=Encounter(
            encounter_id=uuid4(), order=(InitiativeEntry(subject=me, total=10),)
        ),
    )


def _run(
    hero: Any, proposal: RollProposal, dice: Any, *others: Any, turn: Any = None
) -> tuple[Any, Any, dict[str, Any]]:
    subjects = {("creature", str(o.subject_id)): o for o in others}
    record = D20RulesSystemAdapter().resolve_roll(
        proposal, hero, None, dice, False, subjects, turn
    )
    effects = list(record.sheet_effects)
    after = [with_effects(s, effects) for s in (hero, *others)]
    return record, after, json.loads(record.modifiers_json)["hazard"]


def _placed(hero: Any, thing: Any, feet: int, **more: Any) -> tuple[Any, str]:
    _, (hero,), done = _run(
        hero, _op(mode="place", item_id=thing.item_id, distance_ft=feet, **more), None
    )
    assert done["result"] == "placed"
    return hero, done["instance_id"]


def test_caltrops_hurt_and_stop_an_entering_creature_until_its_next_turn() -> None:
    bag = _gear("caltrops")
    hero, wolf = _hero(bag), _wolf()
    with pytest.raises(AdjudicationRefusal, match="within 5 feet"):
        _run(hero, _op(mode="place", item_id=bag.item_id, distance_ft=10), None)
    hero, spread = _placed(hero, bag, 5)
    # Still the placer's, marked placed: not spread twice.
    assert [i.quantity for i in hero.items if i.item_id == bag.item_id] == [1]
    with pytest.raises(AdjudicationRefusal, match="already spread"):
        _run(hero, _op(mode="place", item_id=bag.item_id, distance_ft=5), None)
    enter = _op(mode="enter", hazard=spread, subject=_ref(wolf))
    # The wolf fails the typed DC 15 Dexterity save: 1 Piercing, Speed 0.
    _, (_, hurt), done = _run(hero, enter, _dice((1,)), wolf)
    assert done["dc"] == 15 and done["result"] == "failed" and done["speed_zero"]
    assert hurt.stored.state.hit_points.current == 29
    assert hazards.speed_zero(hurt) and price_creature(hurt)[0].walk_ft == 0
    # Priced, not held as an unexecuted effect (gear changes no other Speed).
    assert price_creature(hurt)[0].held is None
    # It ends at the start of the wolf's next turn (mastery's turn edge).
    ends = mastery.expiring(hurt, "begin", mastery.reference(hurt), 7)
    assert not hazards.speed_zero(with_effects(hurt, ends))
    _, (_, safe), done = _run(hero, enter, _dice((20,)), wolf)
    assert done["result"] == "resisted" and not hazards.speed_zero(safe)
    # Recovered: 10 typed minutes, attested; not in a tracked encounter.
    recover = _op(seconds=599, mode="recover", hazard=spread)
    with pytest.raises(AdjudicationRefusal, match="10 minutes"):
        _run(hero, recover, None)
    _, (back,), done = _run(hero, _op(seconds=600, mode="recover", hazard=spread), None)
    assert done["result"] == "recovered" and not hazards._hazards(back)  # noqa: SLF001


def test_ball_bearings_need_level_ground_and_leave_a_failed_saver_prone() -> None:
    pouch = _gear("ball_bearings")
    hero, wolf = _hero(pouch), _wolf()
    with pytest.raises(AdjudicationRefusal, match="level ground"):
        _run(hero, _op(mode="place", item_id=pouch.item_id, distance_ft=10), None)
    hero, spread = _placed(hero, pouch, 10, level_ground=True)
    enter = _op(mode="enter", hazard=spread, subject=_ref(wolf))
    _, (_, down), done = _run(hero, enter, _dice((1,)), wolf)
    assert done["dc"] == 10 and done["condition"] == "prone"
    assert [c.condition.value for c in down.stored.state.conditions] == ["prone"]
    _, (_, still), done = _run(hero, enter, _dice((1,)), down)
    assert done["condition"] == "already" and len(still.stored.state.conditions) == 1
    assert "speed_zero" not in done


def test_oil_poured_lit_burns_entering_creatures_for_its_typed_rounds() -> None:
    oil = _gear("oil", record=GEAR)
    hero, wolf = _hero(oil), _wolf()
    hero, pool = _placed(hero, oil, 5, level_ground=True)
    assert not [i for i in hero.items if i.item_id == oil.item_id]  # spent
    enter = _op(mode="enter", hazard=pool, subject=_ref(wolf))
    with pytest.raises(AdjudicationRefusal, match="not lit"):
        _run(hero, enter, None, wolf)
    with pytest.raises(AdjudicationRefusal, match="during a turn"):
        _run(hero, _op(mode="light", hazard=pool), None)
    mine = _turn(hero, "character", 2)
    _, (hero,), done = _run(hero, _op(mode="light", hazard=pool), None, turn=mine)
    assert done["result"] == "lit" and done["rounds"] == 2
    _, (_, burned), done = _run(hero, enter, None, wolf)
    assert done["result"] == "burned" and done["damage"]["taken"] == 5
    assert burned.stored.state.hit_points.current == 25
    # A turn's end in it: only the creature's own turn.
    with pytest.raises(AdjudicationRefusal, match="own turn"):
        _run(
            hero,
            _op(mode="end_turn", hazard=pool, subject=_ref(wolf)),
            None,
            wolf,
            turn=mine,
        )
    # Rounds counted on the lighter's turns: the end of its next turn passes
    # one round (burns on), the one after ends it.
    me = mastery.reference(hero)
    ended = mastery.expiring(hero, "end", me, 2)
    assert ended == []  # the turn it was lit in
    ended = mastery.expiring(hero, "end", me, 4)
    on = hazards.burn_on(ended, (hero,), 4)
    burning_on = with_effects(hero, [*ended, *on])
    assert [hazards._rounds(e) for e in hazards._hazards(burning_on)] == [
        1
    ]  # noqa: SLF001
    ended = mastery.expiring(burning_on, "end", me, 6)
    assert hazards.burn_on(ended, (burning_on,), 6) == []
    assert not hazards._hazards(with_effects(burning_on, ended))  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal, match="not recovered"):
        _run(hero, _op(seconds=600, mode="recover", hazard=pool), None)


def test_an_entry_is_once_per_turn_of_any_creature() -> None:
    hero, wolf = _hero(), _wolf()
    enter = _op(mode="enter", hazard="hazard:x", subject=_ref(wolf))
    mine = _turn(hero, "character", 3)
    [use] = economy.costs(enter, hero, {}, mine)
    wolf_ref = SubjectReference(kind="creature", subject_id=wolf.subject_id)
    assert use.by == wolf_ref and use.key == "hazard:x"
    after = take_use(mine, use.by, use.key)  # on the hero's turn
    with pytest.raises(EdgeRefused, match="already used"):
        take_use(after, use.by, use.key)
    assert economy.costs(enter, hero, {}, TurnCoordination()) == []
    place = _op(mode="place", item_id=uuid4(), distance_ft=5)
    assert "action" in str(economy.costs(place, hero, {}, mine))


def test_a_map_scene_refuses_every_hazard_before_any_spend() -> None:
    place = _op(mode="place", item_id=uuid4(), distance_ft=5)
    with pytest.raises(AdjudicationRefusal) as refused:
        hazards.refuse_on_map([place], True)
    assert refused.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    hazards.refuse_on_map([place], False)


def test_a_binding_typing_no_hazard_refuses_it() -> None:
    """As C27 did: no hazard family typed, placing one is refused."""
    bag = _gear("caltrops")
    state = legal_character(real_index(), "classes.fighter", 1)
    untyped = c28_pending.without_families(real_index(), *FAMILIES)
    hero = srd_character(state, items=(bag,), index=untyped)
    with pytest.raises(AdjudicationRefusal, match="types no single hazard") as refused:
        _run(hero, _op(mode="place", item_id=bag.item_id, distance_ft=5), None)
    assert refused.value.kind is RefusalKind.MISSING_AUTHORITY
