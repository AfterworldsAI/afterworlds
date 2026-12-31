"""#231 M2 gear: thrown flasks and Nets (``thrown_item``, :mod:`.thrown`).

The candidate's own ``thrown_item_save`` and ``thrown_restraint`` facts
(``equipment.md`` Acid, Alchemist's Fire, Holy Water, Oil, Net), asserted
recorded in the selected C28 index (C27 typed none).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DamageType,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    Encounter,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    BurningSelection,
    GearUseSelection,
    LifecycleAttestation,
    NetEscapeSelection,
    RollProposal,
    SubjectRef,
    ThrownSelection,
)
from afterworlds.pipeline.rpg import burning, economy, thrown
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.damage import take_damage
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.pipeline.rpg import c28_pending
from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

GEAR = "equipment.adventuring_gear"
FAMILIES = ("thrown_item_save", "thrown_restraint")


def _index(base: Any = None) -> Any:
    found: dict[tuple[str, str], list[object]] = {}
    for e in c28_pending._entries():  # noqa: SLF001
        if e["fact"]["family"] in FAMILIES and e["record_key"].startswith(GEAR):
            found.setdefault((e["record_key"], e["component_key"]), []).append(
                fact_from_payload(e["fact"])
            )
    return c28_pending.recorded(base or real_index(), found)


def _gear(name: str, quantity: int = 1, record: str | None = None) -> Any:
    return dataclasses.replace(
        item(record or f"{GEAR}.{name}", quantity), component_key=name
    )


def _hero(*items: Any, index: Any = None) -> Any:
    state = legal_character(real_index(), "classes.fighter", 1)
    return srd_character(state, items=items, index=index or _index())


def _target(template: str, hp: int = 30) -> Any:
    found = _creature(template, hp=hp)
    return dataclasses.replace(found, index=_index())


def _op(thing: Any, target: Any, seen: bool = True, feet: int = 10) -> RollProposal:
    return RollProposal(
        check_label="Throw",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="thrown_item",
        thrown=ThrownSelection(
            item_id=thing.item_id,
            target=SubjectRef(kind="creature", subject_id=target.subject_id),
            target_seen=seen,
            distance_ft=feet,
        ),
    )


def _run(hero: Any, target: Any, proposal: RollProposal, dice: Any) -> Any:
    subjects = {("creature", str(target.subject_id)): target}
    record = D20RulesSystemAdapter().resolve_roll(
        proposal, hero, None, dice, False, subjects, None
    )
    return record, json.loads(record.modifiers_json)


def _held(hero: Any, thing: Any) -> int:
    return sum(
        i.quantity
        for i in with_effects(hero, list(_last.sheet_effects)).items
        if i.item_id == thing.item_id
    )


_last: Any = None


def test_acid_on_a_failed_save_deals_its_typed_damage_and_is_spent() -> None:
    global _last
    acid = _gear("acid", 2)
    hero, wolf = _hero(acid), _target("animals.wolf")
    _last, done = _run(hero, wolf, _op(acid, wolf), _dice((2,), (3, 4)))
    assert done["result"] == "damaged" and done["damage_rolled"] == 7
    assert done["damage_type"] == "acid" and done["save"]["ability"] == "dexterity"
    # 8 + the thrower's Dexterity modifier + Proficiency Bonus (2 at level 1)
    dex = ability_score(real_index(), hero.stored.state, AbilityScore.DEXTERITY)[0]
    assert done["dc"] == done["save"]["dc"] == 8 + (dex - 10) // 2 + 2
    assert _held(hero, acid) == 1


def test_a_made_save_spends_the_flask_and_deals_nothing() -> None:
    global _last
    acid = _gear("acid")
    hero, wolf = _hero(acid), _target("animals.wolf")
    _last, done = _run(hero, wolf, _op(acid, wolf), _dice((20,), (6, 6)))
    assert done["result"] == "resisted" and "damage" not in done
    assert _held(hero, acid) == 0


def test_holy_water_harms_only_its_typed_creature_types() -> None:
    global _last
    water = _gear("holy_water")
    hero = _hero(water)
    zombie, wolf = _target("monsters.zombies.zombie"), _target("animals.wolf")
    _last, done = _run(hero, zombie, _op(water, zombie), _dice((1,), (5, 5)))
    assert done["result"] == "damaged" and done["damage_type"] == "radiant"
    # Thrown at a Beast (equipment.md:1496: any creature it sees): the save
    # is rolled; a failure harms nothing and the record never states a type.
    _last, done = _run(hero, wolf, _op(water, wolf), _dice((1,), (5, 5)))
    assert done["result"] == "unharmed" and "save" in done
    assert [e.target for e in _last.sheet_effects] == ["item_quantity"]
    assert "beast" not in json.dumps(done).lower()
    _last, done = _run(hero, wolf, _op(water, wolf), _dice((20,), (5, 5)))
    assert done["result"] == "resisted"


def _escape(restrained: Any, escaper: Any, feet: int = 0) -> RollProposal:
    return RollProposal(
        check_label="Free from the Net",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="thrown_item",
        net_escape=NetEscapeSelection(
            restrained=SubjectRef(kind="creature", subject_id=restrained.subject_id),
            escaper=SubjectRef(
                kind="creature" if escaper is restrained else "character",
                subject_id=escaper.subject_id,
            ),
            distance_ft=feet,
        ),
    )


def test_a_net_restrains_and_is_escaped_by_the_creature_or_a_helper() -> None:
    global _last
    net = _gear("net")
    hero, wolf = _hero(net), _target("animals.wolf")
    _last, done = _run(hero, wolf, _op(net, wolf), _dice((1,)))
    assert done["result"] == "restrained" and _held(hero, net) == 0
    [applied] = [e for e in _last.sheet_effects if e.operation == "apply_condition"]
    netted = with_effects(wolf, [applied])
    [held] = netted.stored.state.conditions
    assert held.source.component_key == "net" and held.escape_dc is None
    # The wolf's own Strength (Athletics) check against the typed DC 10.
    record, out = _run(hero, netted, _escape(netted, netted), _dice((2,)))
    assert out["net_escape"]["result"] == "held" and not record.sheet_effects
    assert out["net_escape"]["dc"] == 10
    record, out = _run(hero, netted, _escape(netted, netted), _dice((19,)))
    assert out["net_escape"]["result"] == "freed"
    assert not with_effects(netted, list(record.sheet_effects)).stored.state.conditions
    # A helper: within the typed 5 feet only.
    with pytest.raises(AdjudicationRefusal, match="within 5 feet"):
        _run(hero, netted, _escape(netted, hero, feet=10), _dice((19,)))
    record, out = _run(hero, netted, _escape(netted, hero, feet=5), _dice((19,)))
    assert out["net_escape"]["result"] == "freed"
    with pytest.raises(AdjudicationRefusal, match="not held by a Net"):
        _run(hero, wolf, _escape(wolf, wolf), _dice((19,)))


def test_a_huge_creature_is_unaffected_by_a_net() -> None:
    net = _gear("net")
    hero, giant = _hero(net), _target("monsters.red_dragons.ancient_red_dragon", 500)
    _, done = _run(hero, giant, _op(net, giant), _dice((1,)))
    assert done["result"] == "unaffected" and "save" not in done


@pytest.mark.parametrize(
    ("name", "seen", "feet", "match"),
    [
        ("acid", False, 10, "must see"),
        ("acid", True, 25, "reaches 20 feet"),
    ],
)
def test_refusals_before_any_die(name: str, seen: bool, feet: int, match: str) -> None:
    thing = _gear(name)
    hero, wolf = _hero(thing), _target("animals.wolf")
    with pytest.raises(AdjudicationRefusal, match=match):
        _run(hero, wolf, _op(thing, wolf, seen, feet), _dice((1,)))


def _put_out(subject: Any, how: str) -> RollProposal:
    return RollProposal(
        check_label="Put out the fire",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="burning",
        burning=BurningSelection(
            subject=SubjectRef(kind="creature", subject_id=subject.subject_id),
            how=how,
        ),
    )


def test_alchemists_fire_burns_until_put_out_and_burns_each_turn_start() -> None:
    global _last
    fire = _gear("alchemists_fire", 2)
    hero, wolf = _hero(fire), _target("animals.wolf")
    _last, done = _run(hero, wolf, _op(fire, wolf), _dice((1,), (3,)))
    assert done["result"] == "damaged" and done["damage_rolled"] == 3
    assert done["burning"] == "started"
    lit = with_effects(wolf, list(_last.sheet_effects[1:]))
    assert (
        burning.burning(lit) is not None and lit.stored.state.hit_points.current == 27
    )
    # Again while it burns: damage, but Burning doesn't stack.
    _last, done = _run(hero, lit, _op(fire, lit), _dice((1,), (2,)))
    assert done["burning"] == "already_burning"
    # The start of its turn: the typed 1d4 Fire, rolled by code.
    effects, record = burning.at_turn_start(lit, _dice((1,), (4,)))
    assert record is not None and record["damage_rolled"] == 4
    assert with_effects(lit, effects).stored.state.hit_points.current == 23
    assert burning.at_turn_start(wolf, _dice((1,), (4,))) == ([], None)
    # Put out by its own action: Prone, and no longer Burning.
    record_, out = _run(hero, lit, _put_out(lit, "self"), _dice((1,)))
    after = with_effects(lit, list(record_.sheet_effects))
    assert burning.burning(after) is None and out["burning"]["prone"]
    assert [c.condition.value for c in after.stored.state.conditions] == ["prone"]
    # Doused (the GameMaster's statement): no Prone.
    record_, _ = _run(hero, lit, _put_out(lit, "ambient"), _dice((1,)))
    after = with_effects(lit, list(record_.sheet_effects))
    assert burning.burning(after) is None and not after.stored.state.conditions
    with pytest.raises(AdjudicationRefusal, match="not Burning"):
        _run(hero, wolf, _put_out(wolf, "self"), _dice((1,)))


def _dried(subject: Any, instance: str, seconds: int) -> RollProposal:
    return RollProposal(
        check_label="Oil dries",
        subsystem_tag="gear",
        visibility=RollVisibility.SHOWN,
        operation="gear_use",
        gear_use=GearUseSelection(
            mode="elapsed",
            subject=SubjectRef(kind="creature", subject_id=subject.subject_id),
        ),
        attestation=LifecycleAttestation(instance_id=instance, elapsed_seconds=seconds),
    )


def test_thrown_oil_adds_its_fire_to_any_fire_damage_until_it_dries() -> None:
    global _last
    oil, fire = _gear("oil", 2, record=GEAR), _gear("alchemists_fire", 2)
    hero, wolf = _hero(oil, fire), _target("animals.wolf")
    # Oil (no sight needed, typed): a made save leaves it dry.
    _last, done = _run(hero, wolf, _op(oil, wolf, seen=False), _dice((20,)))
    assert done["result"] == "resisted" and _held(hero, oil) == 1
    _last, done = _run(hero, wolf, _op(oil, wolf), _dice((1,)))
    assert done["result"] == "oiled" and not done.get("damage")
    oiled = with_effects(wolf, list(_last.sheet_effects[1:]))
    assert thrown.oiled(oiled) is not None
    # Doused again: one coating, its drying restarted, never two.
    _last, _ = _run(hero, oiled, _op(oil, oiled), _dice((1,)))
    again = with_effects(oiled, list(_last.sheet_effects[1:]))
    assert (
        len([e for e in again.stored.state.active_effects if "oil:" in e.instance_id])
        == 1
    )
    # Alchemist's Fire: 3 Fire rolled, the oil's typed 5 with it.
    _last, done = _run(hero, oiled, _op(fire, oiled), _dice((1,), (3,)))
    assert done["damage"]["burning_oil"]["extra"] == 5
    assert done["damage"]["taken"] == 8
    lit = with_effects(oiled, list(_last.sheet_effects[1:]))
    assert lit.stored.state.hit_points.current == 22
    # Burning at its turn start is Fire damage too: the oil adds again.
    effects, record = burning.at_turn_start(lit, _dice((1,), (2,)))
    assert record is not None and record["damage"]["taken"] == 7
    # Reading: the typed coating ends only by drying, so burning keeps it.
    assert thrown.oiled(with_effects(lit, effects)) is not None
    # Dried at the GameMaster's attested minute: it ends; never moves back.
    instance = thrown.oiled(lit)[0].instance_id  # type: ignore[index]
    record_, out = _run(hero, lit, _dried(lit, instance, 30), _dice((1,)))
    assert out["gear_use"]["result"] == "lasting"
    dry_soon = with_effects(lit, list(record_.sheet_effects))
    with pytest.raises(AdjudicationRefusal, match="never moves back"):
        _run(hero, dry_soon, _dried(dry_soon, instance, 10), _dice((1,)))
    record_, out = _run(hero, dry_soon, _dried(dry_soon, instance, 60), _dice((1,)))
    assert (
        out["gear_use"]["result"] == "ended" and out["gear_use"]["limit_seconds"] == 60
    )
    dry = with_effects(dry_soon, list(record_.sheet_effects))
    assert thrown.oiled(dry) is None
    effects, record = burning.at_turn_start(dry, _dice((1,), (2,)))
    assert record is not None and record["damage"]["taken"] == 2


def test_every_pre_roll_bound_counts_the_oil_on_fire() -> None:
    """Dark One's Blessing reads whether the damage could drop the target
    before any die: on an oiled target, Fire's most includes the oil's typed
    5 (and a type chosen at use may be Fire); other types do not."""
    from afterworlds.pipeline.rpg import fiend
    from afterworlds.pipeline.rpg.damage import extra_most

    oil = _gear("oil", record=GEAR)
    hero, wolf = _hero(oil), _target("animals.wolf", hp=8)
    record, _ = _run(hero, wolf, _op(oil, wolf), _dice((1,)))
    oiled = with_effects(wolf, list(record.sheet_effects[1:]))
    assert extra_most(oiled, DamageType.FIRE) == 5
    assert extra_most(oiled, DamageType.COLD) == extra_most(wolf, DamageType.FIRE) == 0
    could = fiend._could_drop  # noqa: SLF001
    assert could(oiled, 3, (DamageType.FIRE,)) and not could(
        wolf, 3, (DamageType.FIRE,)
    )
    assert not could(oiled, 3, (DamageType.COLD,))
    assert could(oiled, 3, (None,)) and not could(wolf, 3, (None,))
    # Mixed: a Skeleton (13 HP, Bludgeoning vulnerability) hit for at most 5,
    # Bludgeoning and Fire: 4 Bludgeoning doubled, 1 Fire and the oil's 5 is
    # 14. The bound is the hit's own largest (10) plus the oil after Fire's
    # response (5): 15. At most 3 the truth is 10 and the bound 11: no drop.
    skeleton = dataclasses.replace(
        _creature("monsters.skeletons.skeleton", hp=13), index=_index()
    )
    record, _ = _run(hero, skeleton, _op(oil, skeleton), _dice((1,)))
    oiled = with_effects(skeleton, list(record.sheet_effects[1:]))
    mixed = (DamageType.BLUDGEONING, DamageType.FIRE)
    assert could(oiled, 5, mixed) and not could(skeleton, 5, mixed)
    assert not could(oiled, 3, mixed)
    # Fire-immune (a Hell Hound, 8 HP here): the oil adds nothing.
    hound = _target("monsters.hell_hound.hell_hound", 8)
    record, _ = _run(hero, hound, _op(oil, hound), _dice((1,)))
    oiled_hound = with_effects(hound, list(record.sheet_effects[1:]))
    assert extra_most(oiled_hound, DamageType.FIRE) == 5
    cold_fire = (DamageType.COLD, DamageType.FIRE)
    assert not could(oiled_hound, 3, cold_fire)


def test_every_preflight_pass_of_a_fire_hit_carries_the_oil(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``damage.preflight`` checks each type in turn with the whole most: on a
    Bludgeoning and Fire hit, the Bludgeoning pass's bound carries the oil
    after Fire's response too, so a Vulnerable type can't under-bound."""
    from afterworlds.pipeline.rpg import damage, prose_holds

    seen: list[int | None] = []
    monkeypatch.setattr(
        prose_holds, "refuse_drop", lambda _t, most, **_k: seen.append(most)
    )
    oil = _gear("oil", record=GEAR)
    hero = _hero(oil)
    skeleton = dataclasses.replace(
        _creature("monsters.skeletons.skeleton", hp=13), index=_index()
    )
    record, _ = _run(hero, skeleton, _op(oil, skeleton), _dice((1,)))
    oiled = with_effects(skeleton, list(record.sheet_effects[1:]))
    mixed = (DamageType.BLUDGEONING, DamageType.FIRE)
    for kind in mixed:
        damage.preflight(oiled, kind, most=5, hit_types=mixed)
    damage.preflight(oiled, DamageType.BLUDGEONING, most=5)  # Bludgeoning alone
    assert seen == [10 + 5, 5 + 5, 10]


def test_only_fire_damage_taken_sets_the_oil_off() -> None:
    oil = _gear("oil", record=GEAR)
    hero, wolf = _hero(oil), _target("animals.wolf")
    record, _ = _run(hero, wolf, _op(oil, wolf), _dice((1,)))
    oiled = with_effects(wolf, list(record.sheet_effects[1:]))
    taken = take_damage(oiled, 4, DamageType.COLD, critical=False)
    assert taken.burning_oil is None and taken.taken == 4
    taken = take_damage(oiled, 0, DamageType.FIRE, critical=False)
    assert taken.burning_oil is None


def test_a_binding_typing_no_throw_refuses_it() -> None:
    """As C27 did: no ``thrown_item_save`` typed, the throw is refused."""
    acid = _gear("acid")
    untyped = c28_pending.without_families(real_index(), *FAMILIES)
    hero, wolf = _hero(acid, index=untyped), _target("animals.wolf")
    with pytest.raises(AdjudicationRefusal, match="types no single throw") as refused:
        _run(hero, wolf, _op(acid, wolf), _dice((1,)))
    assert refused.value.kind is RefusalKind.MISSING_AUTHORITY


def test_it_replaces_one_attack_of_the_attack_action_on_the_own_turn() -> None:
    acid = _gear("acid")
    hero, wolf = _hero(acid), _target("animals.wolf")
    me = SubjectReference(kind="character", subject_id=hero.subject_id)
    mine = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1),
        next_instance=2,
        encounter=Encounter(
            encounter_id=uuid4(), order=(InitiativeEntry(subject=me, total=10),)
        ),
    )
    spent = economy.costs(_op(acid, wolf), hero, {}, mine)
    assert len(spent) == 2 and "attack_roll#1:thrown_item" in str(spent)
    with pytest.raises(AdjudicationRefusal, match="own turn"):
        economy.costs(_op(acid, wolf), hero, {}, TurnCoordination())
