"""CRD Issue 15d (#231 Milestone 1): Regeneration and the Troll's deferred
death, on the C21 contract (schema 33 ``creature_regeneration``, agreed with
the package owner) and Codex's ruling: a Troll reduced to 0 Hit Points falls
Unconscious by the general rule and dies only if it starts its turn at 0 and
doesn't regenerate; that sets aside every other death at 0 and every death
save.

The cases read the recorded, selected release, whose facts are checked
equal to the agreed contract (:data:`C21`). The superseded C20 (its pinned
file) types none, and there the Troll's hold stands
(``test_undead_fortitude``). Shapes no release records are negatives in
``test_shape_negatives``. Sources: ``monsters-A-Z.md``:17248 (Troll),
:17329 (Troll Limb), :12637 (Oni), :15131 (Shield Guardian).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    CreatureRegenerationFact,
    DamageType,
    EntrySection,
    EntrySubject,
    RecurrenceBoundary,
    TurnOwner,
    TurnWhich,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    DeathState,
    GrantSource,
    HitPoints,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.rpg import damage, defense, lifecycle, troll_limbs
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.spatial_turn import body_state
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCreature, with_effects
from tests.pipeline.rpg.test_actor_turns import CHARACTER, _begin, _edge
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

TROLL = "monsters.troll.troll"
LIMB = "monsters.troll.troll_limb"
ONI = "monsters.oni.oni"
GUARDIAN = "monsters.shield_guardian.shield_guardian"
WOLF = "animals.wolf"
ACID, FIRE, SLASHING = DamageType.ACID, DamageType.FIRE, DamageType.SLASHING
#: A drop that cannot set up Loathsome Limbs (15+ Slashing in a turn ending
#: Bloodied, monsters-A-Z.md:17246, held by prose_holds.refuse_limbs): these
#: tests are about Regeneration, so the type is incidental (m1-playtest-combat).
BLUDGEONING = DamageType.BLUDGEONING


def _fact(hit_points: int, troll: bool) -> CreatureRegenerationFact:
    return CreatureRegenerationFact(
        entry="Regeneration",
        section=EntrySection.TRAIT,
        subject=EntrySubject.SELF,
        hit_points=hit_points,
        at=RecurrenceBoundary.START_OF_TURN,
        turn_of=TurnOwner.SOURCE,
        minimum_hit_points=None if troll else 1,
        suppressed_by=(ACID, FIRE) if troll else (),
        suppressed_turn=TurnWhich.NEXT if troll else None,
        death_only_if_starts_turn_at_zero_without_regenerating=troll,
    )


#: The contract agreed for C21 (8e, schema 33); the selected release must equal it.
C21 = {
    TROLL: _fact(15, troll=True),
    LIMB: _fact(5, troll=True),
    ONI: _fact(10, troll=False),
    GUARDIAN: _fact(10, troll=False),
}


def _at(template: str, current: int, maximum: int = 84, **state: Any) -> TurnCreature:
    base = _creature(template=template, hp=maximum, **state)
    updated = base.stored.state.model_copy(
        update={"hit_points": HitPoints(current=current, maximum=maximum, temporary=0)}
    )
    return dataclasses.replace(
        base, stored=dataclasses.replace(base.stored, state=updated)
    )


def _after(subject: TurnCreature, effects: Any) -> TurnCreature:
    return with_effects(subject, list(effects))


def _set(effects: Any) -> dict[str, Any]:
    return {e.target: json.loads(e.value_json) for e in effects if e.operation == "set"}


# ---------------------------------------------------------------------------
# The typed fact
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("template", list(C21))
def test_each_of_the_four_entries_reads_as_its_typed_fact(template: str) -> None:
    found = damage.regeneration(_creature(template=template))
    assert found == (f"{template}/Regeneration", C21[template])


@pytest.mark.parametrize("template", list(C21))
def test_a_selected_release_that_types_it_agrees(template: str) -> None:
    """The selected release (C21) types exactly the agreed contract this
    file executes."""
    index = _creature(template=template).index
    assert index is not None
    found = [
        f
        for f in defense.facts_of(index, template)
        if isinstance(f, CreatureRegenerationFact)
    ]
    assert found == [C21[template]]


@pytest.mark.parametrize("template", list(C21))
def test_the_superseded_c20_types_no_regeneration(template: str) -> None:
    from tests.pipeline.rpg.test_rage import c20_index

    assert not [
        f
        for f in defense.facts_of(c20_index(), template)
        if isinstance(f, CreatureRegenerationFact)
    ]


def test_typed_regeneration_lifts_the_hold_but_misty_escape_keeps_it() -> None:
    damage.preflight(_creature(template=TROLL), BLUDGEONING)
    damage.preflight(_creature(template=LIMB), FIRE)
    with pytest.raises(AdjudicationRefusal):
        damage.preflight(_creature(template="monsters.vampires.vampire"), SLASHING)


# ---------------------------------------------------------------------------
# Damage
# ---------------------------------------------------------------------------


def test_ordinary_damage_is_unchanged_and_marks_nothing() -> None:
    taken = damage.take_damage(_at(TROLL, 84), 10, SLASHING, critical=False)
    # C26: the Slashing is tallied for Loathsome Limbs (stamped by the Turn).
    assert taken.outcome == "damaged" and _set(taken.effects) == {
        "current_hp": 74,
        "turn_slashing": {"taken": 10},
    }


@pytest.mark.parametrize("kind", [ACID, FIRE])
def test_acid_or_fire_taken_marks_its_next_turn(kind: DamageType) -> None:
    taken = damage.take_damage(
        _at(TROLL, 84), 4, SLASHING, critical=False, more=((3, kind),)
    )
    assert _set(taken.effects) == {
        "regeneration_suppressed": True,
        "current_hp": 77,
        "turn_slashing": {"taken": 4},  # C26: its Slashing part, tallied
    }


def test_a_fire_part_of_0_marks_nothing() -> None:
    taken = damage.take_damage(
        _at(TROLL, 84), 4, SLASHING, critical=False, more=((0, FIRE),)
    )
    assert "regeneration_suppressed" not in _set(taken.effects)


@pytest.mark.parametrize(
    ("amount", "kwargs"),
    [(10, {}), (500, {}), (10, {"dies_at_zero": True}), (10, {"critical": True})],
    ids=["drop", "massive", "attack_kills_at_0", "critical"],
)
def test_a_troll_reduced_to_0_falls_unconscious_and_lives(
    amount: int, kwargs: dict[str, Any]
) -> None:
    """Monster Death, Massive Damage and an attack's own death at 0 are set
    aside: it falls Unconscious (the general rule) and is not dead."""
    troll = _at(TROLL, 5)
    critical = kwargs.pop("critical", False)
    taken = damage.take_damage(troll, amount, BLUDGEONING, critical=critical, **kwargs)
    assert taken.outcome == "unconscious_regenerating"
    after = _after(troll, taken.effects).stored.state
    assert after.hit_points.current == 0  # type: ignore[union-attr]
    assert after.death_state is not None and not after.death_state.dead
    [down] = after.conditions or ()
    assert down.condition.value == "unconscious"
    assert down.source == GrantSource(
        record_key="play.damage_and_healing", component_key="falling_unconscious"
    )
    assert damage.possible_conditions(troll) == {down.condition}
    assert body_state(_after(troll, taken.effects)) == "incapacitated"


def _c25(troll: TurnCreature) -> TurnCreature:
    """*troll* read under the recorded C25, which types no Loathsome Limbs."""
    from tests.pipeline.rpg.test_troll_limbs import c25_index

    return dataclasses.replace(troll, index=c25_index())


@pytest.mark.parametrize("current", [5, 0])
def test_slashing_that_can_set_up_loathsome_limbs_is_held(current: int) -> None:
    """On C26 the same drops by Slashing run and are tallied for the turn
    (troll_limbs). Under C25, which types no Loathsome Limbs, they are held,
    before and at resolution: the Troll would end the turn Bloodied with
    Slashing taken that no state records (m1-playtest-combat; the AC1
    loathsome_limbs row)."""
    typed = _at(TROLL, current, treatment=CHARACTER)
    damage.preflight(typed, SLASHING, most=20)
    taken = damage.take_damage(typed, 20, SLASHING, critical=False)
    assert _set(taken.effects)["turn_slashing"] == {"taken": 20}
    troll = _c25(typed)
    for check in (
        lambda: damage.preflight(troll, SLASHING, most=20),
        lambda: damage.take_damage(troll, 20, SLASHING, critical=False),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            check()
        assert "Loathsome Limbs" in caught.value.detail


def test_loathsome_limbs_caps_slashing_and_never_holds_other_damage() -> None:
    """Under C25 (no typed Loathsome Limbs) Slashing runs only from the
    maximum and under 15, so other damage can always finish the Troll's turn
    Bloodied (no deadlock on a chipped Troll). On C26 nothing is capped: the
    same Slashing runs and is tallied (troll_limbs)."""
    typed = _at(TROLL, 84, treatment=CHARACTER)
    damage.preflight(typed, SLASHING, most=15)
    chipped = _at(TROLL, 70, treatment=CHARACTER)  # 14 below its maximum
    damage.preflight(chipped, SLASHING, most=1)
    mixed = damage.take_damage(
        chipped, 5, BLUDGEONING, critical=False, more=((1, SLASHING),)
    )
    assert _set(mixed.effects)["turn_slashing"] == {"taken": 1}
    troll = _c25(typed)
    damage.preflight(troll, SLASHING, most=14)
    cut = _after(troll, damage.take_damage(troll, 14, SLASHING, critical=False).effects)
    damage.preflight(cut, BLUDGEONING, most=60)
    damage.take_damage(cut, 60, BLUDGEONING, critical=False)  # into Bloodied
    for check in (
        lambda: damage.preflight(troll, SLASHING, most=15),
        lambda: damage.preflight(cut, SLASHING, most=1),
        # a secondary Slashing part on a hit that is mostly Bludgeoning
        lambda: damage.take_damage(
            cut, 5, BLUDGEONING, critical=False, more=((1, SLASHING),)
        ),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            check()
        assert "Loathsome Limbs" in caught.value.detail


@pytest.mark.parametrize("critical", [False, True])
def test_damage_at_0_is_no_death_save_failure_and_no_death(critical: bool) -> None:
    troll = _at(TROLL, 0, treatment=CHARACTER)
    taken = damage.take_damage(troll, 200, BLUDGEONING, critical=critical)
    assert taken.outcome == "damaged_at_0_regenerating"
    assert taken.effects == ()
    fire = damage.take_damage(troll, 3, FIRE, critical=critical)
    assert _set(fire.effects) == {"regeneration_suppressed": True}


def test_the_oni_still_dies_at_0() -> None:
    """Its Regeneration needs at least 1 Hit Point and defers no death."""
    oni = _at(ONI, 3, maximum=119)
    taken = damage.take_damage(oni, 10, SLASHING, critical=False)
    assert taken.outcome == "died"
    assert damage.possible_conditions(oni) == frozenset()


# ---------------------------------------------------------------------------
# The turn's start
# ---------------------------------------------------------------------------


def _regenerate(subject: TurnCreature) -> tuple[TurnCreature, dict[str, Any] | None]:
    effects, record = damage.regenerate(subject)
    return _after(subject, effects), record


@pytest.mark.parametrize(
    ("template", "current", "after"),
    [(TROLL, 40, 55), (TROLL, 80, 84), (LIMB, 1, 6), (ONI, 50, 60), (GUARDIAN, 1, 11)],
)
def test_it_regains_its_typed_hit_points_up_to_its_maximum(
    template: str, current: int, after: int
) -> None:
    subject, record = _regenerate(_at(template, current))
    assert subject.stored.state.hit_points.current == after  # type: ignore[union-attr]
    assert record is not None and record["result"] == "regenerated"
    assert record["regained"] == after - current


def _condition(instance_id: str, kind: str, record: str, component: str) -> Any:
    return ConditionInstance(
        instance_id=instance_id,
        condition=kind,  # type: ignore[arg-type]
        visibility=ConditionVisibility.VISIBLE,
        source=GrantSource(record_key=record, component_key=component),
    )


def _with(subject: TurnCreature, *conditions: Any, **hp: int) -> TurnCreature:
    state = subject.stored.state
    update: dict[str, Any] = {"conditions": (*(state.conditions or ()), *conditions)}
    if hp:
        update["hit_points"] = state.hit_points.model_copy(update=hp)  # type: ignore[union-attr]
    return dataclasses.replace(
        subject,
        stored=dataclasses.replace(
            subject.stored, state=state.model_copy(update=update)
        ),
    )


def _down(template: str, **state: Any) -> TurnCreature:
    """*template* dropped from 5 to 0 by Bludgeoning: Unconscious by its fall."""
    creature = _at(template, 5, **state)
    fell = damage.take_damage(creature, 10, BLUDGEONING, critical=False)
    assert fell.outcome == "unconscious_regenerating"
    return _after(creature, fell.effects)


PRONE_SOURCE = GrantSource(
    record_key="glossary.unconscious", component_key="remains_prone"
)


@pytest.mark.parametrize(("template", "regains"), [(TROLL, 15), (LIMB, 5)])
def test_a_troll_at_0_regenerates_wakes_from_its_fall_only_and_lies_prone(
    template: str, regains: int
) -> None:
    """At 0, it regains its typed Hit Points: that is regaining Hit Points at
    0 (lifecycle's procedure), so the Unconscious its fall applied ends, an
    Unconscious from another source stays, and it is Prone
    (``glossary.unconscious/remains_prone``); it doesn't stand up."""
    asleep = _condition("slept", "unconscious", "spells.sleep", "effect")
    up, record = _regenerate(_with(_down(template), asleep))
    assert record is not None and record["result"] == "regenerated"
    assert record["regained"] == regains
    after = up.stored.state
    assert after.hit_points.current == regains  # type: ignore[union-attr]
    assert after.death_state == DeathState(
        successes=0, failures=0, stable=False, dead=False
    )
    kept = {c.instance_id: c for c in after.conditions or ()}
    assert kept.pop("slept") == asleep
    [prone] = kept.values()
    assert (prone.condition, prone.source) == (ConditionKind.PRONE, PRONE_SOURCE)


@pytest.mark.parametrize("template", [TROLL, LIMB])
def test_waking_keeps_an_existing_prone_and_adds_no_second(template: str) -> None:
    shoved = _condition("shoved", "prone", "glossary.shove", "prone")
    up, _ = _regenerate(_with(_down(template), shoved))
    assert [c.instance_id for c in up.stored.state.conditions or ()] == ["shoved"]


def test_a_troll_at_0_with_no_hit_point_to_regain_dies_without_waking() -> None:
    """Its effective maximum is 0 (reduced by its whole maximum): it can't
    regain even 1, so it doesn't regenerate; at 0 that is its death. It
    doesn't wake, and its turn makes no generic death save."""
    troll = _with(_down(TROLL, treatment=CHARACTER), maximum_reduction=84)
    dead, record = _regenerate(troll)
    assert record is not None
    # C26: a Loathsome Limbs holder's regaining is certified with its limbs
    # (troll_limbs.authorities); test_troll_limbs pins the digests.
    assert record.pop("authorities") == troll_limbs.authorities(troll)
    assert record == {
        "source": f"{TROLL}/Regeneration",
        "hit_points_before": 0,
        "result": "died",
        "because": "no_hit_points_to_regain",
    }
    state = dead.stored.state
    assert state.death_state is not None and state.death_state.dead
    assert [c.condition for c in state.conditions or ()] == [ConditionKind.UNCONSCIOUS]
    edge, dice = _begin(troll, d20=20)
    assert dice.calls == []  # no death save, not even a natural 20 to wake it
    assert _set(edge.sheet_effects)["death_state"]["dead"] is True
    assert "current_hp" not in _set(edge.sheet_effects)


def test_above_0_at_its_effective_maximum_it_regains_nothing_and_writes_nothing() -> (
    None
):
    troll = _with(_at(TROLL, 60), maximum_reduction=24)
    effects, record = damage.regenerate(troll)
    assert effects == ()
    assert record is not None and (record["result"], record["regained"]) == (
        "regenerated",
        0,
    )


def test_a_suppressed_troll_at_0_dies_and_the_mark_clears() -> None:
    troll = _at(TROLL, 5)
    burned = damage.take_damage(troll, 10, FIRE, critical=False)
    assert burned.outcome == "unconscious_regenerating"
    dead, record = _regenerate(_after(troll, burned.effects))
    assert record is not None and record["result"] == "died"
    state = dead.stored.state
    assert state.death_state is not None and state.death_state.dead
    assert state.regeneration_suppressed is False  # type: ignore[union-attr]


def test_a_suppressed_troll_above_0_does_not_regain_and_recovers_next_turn() -> None:
    troll = _at(TROLL, 40)
    burned = damage.take_damage(troll, 10, ACID, critical=False)
    first, record = _regenerate(_after(troll, burned.effects))
    assert record is not None and record["result"] == "suppressed"
    assert first.stored.state.hit_points.current == 30  # type: ignore[union-attr]
    second, again = _regenerate(first)
    assert again is not None and again["result"] == "regenerated"
    assert second.stored.state.hit_points.current == 45  # type: ignore[union-attr]


def test_the_mark_survives_a_reload_and_a_replay_is_a_no_op() -> None:
    troll = _at(TROLL, 40)
    burned = damage.take_damage(troll, 10, FIRE, critical=False)
    once = apply_effects(troll.stored.state, burned.effects)
    assert once.regeneration_suppressed is True  # type: ignore[union-attr]
    marks = tuple(e for e in burned.effects if e.target == "regeneration_suppressed")
    assert apply_effects(once, marks) == once
    reloaded = type(once).model_validate_json(once.model_dump_json())
    assert reloaded == once


def test_a_dead_troll_does_nothing_and_an_ordinary_creature_has_no_trait() -> None:
    troll = _at(TROLL, 5)
    burned = damage.take_damage(troll, 10, FIRE, critical=False)
    dead, _ = _regenerate(_regenerate(_after(troll, burned.effects))[0])
    assert damage.regenerate(dead) == ((), None)
    assert damage.regenerate(_creature()) == ((), None)


def test_independent_trolls_keep_their_own_marks() -> None:
    a, b = _at(TROLL, 40), _at(TROLL, 40)
    a = _after(a, damage.take_damage(a, 5, FIRE, critical=False).effects)
    b = _after(b, damage.take_damage(b, 5, BLUDGEONING, critical=False).effects)
    assert damage.regenerate(a)[1]["result"] == "suppressed"  # type: ignore[index]
    assert damage.regenerate(b)[1]["result"] == "regenerated"  # type: ignore[index]


# ---------------------------------------------------------------------------
# Through the adapter's begin_turn edge
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("template", [TROLL, LIMB])
def test_the_begin_turn_edge_settles_regeneration_before_any_death_save(
    template: str,
) -> None:
    """A Troll (or Limb) the GameMaster treats as a character, at 0: its turn
    regains its Hit Points, ends its fall's Unconscious, leaves it Prone and
    rolls no death save (the save sees what regeneration left)."""
    troll = _down(template, treatment=CHARACTER)
    record, dice = _begin(troll, d20=1)
    assert dice.calls == []
    assert _set(record.sheet_effects)["current_hp"] == C21[template].hit_points
    after = _after(troll, record.sheet_effects).stored.state
    assert [c.condition for c in after.conditions or ()] == [ConditionKind.PRONE]
    assert json.loads(record.modifiers_json)["regeneration"]["result"] == "regenerated"


def test_a_repeated_begin_turn_on_the_same_reading_settles_the_same_way() -> None:
    """A Turn refused after the edge wrote nothing: the retried edge reads the
    same state and settles the same way (only the new Prone's id is fresh).
    Once written, the next turn's start is ordinary: no second Prone."""
    troll = _down(TROLL, treatment=CHARACTER)
    first, _ = _begin(troll, d20=1)
    again, _ = _begin(troll, d20=1)

    def same(record: Any) -> Any:
        return (
            record.modifiers_json,
            [(e.target, e.operation) for e in record.sheet_effects],
            _set(record.sheet_effects),
        )

    assert same(first) == same(again)
    up = _after(troll, first.sheet_effects)
    later, record = _regenerate(up)
    assert record is not None and record["regained"] == 15
    assert later.stored.state.conditions == up.stored.state.conditions


def test_the_preflight_checks_every_rule_the_edge_could_read_at_0(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a typed Prone after Unconscious: the preflight's check refuses
    a living Troll whatever its Hit Points (an earlier operation in the Turn
    may drop it), the edge refuses one at 0, and one above 0 still regains
    (it reads no such rule). A dead Troll is settled and checks nothing."""
    real = lifecycle.facts_of

    def facts(index: Any, record: str, *rest: Any) -> Any:
        if (record, *rest) == ("glossary.unconscious", "remains_prone"):
            return []
        return real(index, record, *rest)

    monkeypatch.setattr(lifecycle, "facts_of", facts)
    for troll in (_at(TROLL, 40), _down(TROLL)):
        with pytest.raises(AdjudicationRefusal) as caught:
            damage.settles_at_turn_start(troll)
        assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    with pytest.raises(AdjudicationRefusal):
        damage.regenerate(_down(TROLL))
    assert damage.regenerate(_at(TROLL, 40))[1]["result"] == "regenerated"  # type: ignore[index]
    burned = _at(TROLL, 5)
    burned = _after(
        burned, damage.take_damage(burned, 10, FIRE, critical=False).effects
    )
    dead, _ = _regenerate(burned)
    assert damage.settles_at_turn_start(dead) is True


@pytest.mark.parametrize(
    ("template", "settles"),
    [(TROLL, True), (LIMB, True), (ONI, False), (GUARDIAN, False), (WOLF, False)],
)
def test_only_a_deferred_death_is_settled_at_the_turns_start(
    template: str, settles: bool
) -> None:
    assert damage.settles_at_turn_start(_at(template, 0, maximum=11)) is settles


def test_prone_is_possible_at_the_turns_start_only_while_it_may_wake() -> None:
    fell = _condition("fell", "unconscious", "spells.sleep", "effect")
    assert damage.may_wake_at_turn_start(_down(TROLL))
    # Dropped earlier in the Turn: the preflight view carries its Unconscious.
    assert damage.may_wake_at_turn_start(_with(_at(LIMB, 9), fell))
    assert not damage.may_wake_at_turn_start(_at(TROLL, 40))
    assert not damage.may_wake_at_turn_start(_at(ONI, 0, maximum=119))
    burned = _at(TROLL, 5)
    burned = _after(
        burned, damage.take_damage(burned, 10, FIRE, critical=False).effects
    )
    assert not damage.may_wake_at_turn_start(_regenerate(burned)[0])


def test_an_overridden_troll_template_refuses_at_its_turns_start() -> None:
    """A template an override touched is not the certified authority: its
    turn's start refuses before regenerating or rolling anything."""
    troll = _down(TROLL)
    assert troll.index is not None
    changed = dataclasses.replace(troll.index, overridden=frozenset({TROLL}))
    with pytest.raises(AdjudicationRefusal) as caught:
        _begin(dataclasses.replace(troll, index=changed), d20=20)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_a_troll_bound_to_another_release_refuses_at_its_turns_start() -> None:
    troll = _down(TROLL)
    assert troll.index is not None
    binding = troll.index.binding.model_copy(
        update={"mechanical_projection_uuid": uuid4()}
    )
    moved = dataclasses.replace(troll.index, binding=binding)
    with pytest.raises(AdjudicationRefusal) as caught:
        _begin(dataclasses.replace(troll, index=moved), d20=20)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_the_begin_turn_edge_kills_a_suppressed_troll_at_0_without_a_save() -> None:
    troll = _at(TROLL, 5, treatment=CHARACTER)
    troll = _after(troll, damage.take_damage(troll, 10, FIRE, critical=False).effects)
    record, dice = _begin(troll, d20=20)
    assert dice.calls == []
    assert _set(record.sheet_effects)["death_state"]["dead"] is True
    assert json.loads(record.modifiers_json)["regeneration"]["result"] == "died"


def _subjects(creature: TurnCreature) -> dict[tuple[str, str], Any]:
    return {("creature", str(creature.subject_id)): creature}


@pytest.mark.parametrize("template", [TROLL, LIMB])
def test_the_begin_turn_preflight_checks_no_death_save_for_a_troll_at_0(
    template: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its turn regenerates or kills it and never makes a death save, so the
    preflight checks the regain at 0, not a death save."""

    def never(_subject: Any) -> Any:
        raise AssertionError("a Troll's turn makes no death save")

    monkeypatch.setattr(lifecycle, "prepare", never)
    troll = _down(template, treatment=CHARACTER)
    D20RulesSystemAdapter().require_supported(
        _edge(troll), _attacker(), _subjects(troll)
    )


def test_prone_is_a_possible_condition_of_a_troll_waking_at_its_turn() -> None:
    troll, adapter = _down(TROLL), D20RulesSystemAdapter()
    assert adapter.possible_conditions(_edge(troll), _attacker(), _subjects(troll)) == {
        ("creature", str(troll.subject_id)): frozenset({ConditionKind.PRONE})
    }
    awake = _at(TROLL, 40)
    assert (
        adapter.possible_conditions(_edge(awake), _attacker(), _subjects(awake)) == {}
    )
