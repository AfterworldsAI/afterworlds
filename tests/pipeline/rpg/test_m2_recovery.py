"""The recovery lane — CRD Issue 15d (#231) M2, D4.

Focused positive and negative proofs for the shared healing primitive and
its consumers (:mod:`afterworlds.pipeline.rpg.recovery`, the rest benefits
in :mod:`afterworlds.pipeline.rpg.rest`). The rules are schema 40 facts the
selected C28 release types itself (equal to the reviewed candidate's); every
positive case runs on it. The negative controls remove those facts in memory
(:func:`untyped`), and each consumer then refuses by name before any die.
Nothing here is acceptance or a recording.
"""

from __future__ import annotations

import dataclasses
import functools
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    DieSize,
    FeatureUsesFact,
    HealingFact,
    HealingPoolFact,
    HitPointDiceSpendFact,
    ItemStabilizationFact,
    ItemUsesFact,
    RestBenefitFact,
)
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    ConditionInstance,
    DeathState,
    GrantSource,
    UsageCounter,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import DiceResult, SubjectRef
from afterworlds.pipeline.rpg import recovery, rest
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.c28_selected import as_candidate, without
from tests.pipeline.rpg.test_rage import _with_state, selected_index
from tests.pipeline.rpg.test_rest import (
    CALM,
    ELF,
    HUMAN,
    _barb,
    _long_finish,
    _species,
    _step,
)
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

HOUR = 3600
POTION = "equipment.adventuring_gear.potion_of_healing"


class Script:
    """Dice and decisions in order; records every question asked."""

    def __init__(self, faces: list[int], answers: list[str | None]) -> None:
        self.faces, self.answers = list(faces), list(answers)
        self.asked: list[Any] = []

    def roll(self, expression: str) -> DiceResult:
        count = int(expression.split("d")[0] or 1)
        drawn = tuple(self.faces.pop(0) for _ in range(count))
        return DiceResult(expression=expression, raw_rolls=drawn, chosen=drawn[0])

    def decide(self, described: Any) -> str | None:
        self.asked.append(described)
        return self.answers.pop(0)


class NoDice:
    def roll(self, expression: str) -> DiceResult:
        raise AssertionError("no die is drawn before the preflight passes")


#: The recovery lane's schema 40 facts on the selected release.
RECOVERY_FACTS: tuple[tuple[str, str, type], ...] = (
    ("glossary.short_rest", "benefits", HitPointDiceSpendFact),
    ("glossary.long_rest", "benefits", RestBenefitFact),
    ("play.damage_and_healing", "duration", RestBenefitFact),
    ("classes.fighter.second_wind", "second_wind", HealingFact),
    ("classes.fighter.second_wind", "second_wind", FeatureUsesFact),
    ("classes.paladin.lay_on_hands", "lay_on_hands", HealingPoolFact),
    (POTION, "potion_of_healing", HealingFact),
    ("equipment.adventuring_gear.healers_kit", "healers_kit", ItemUsesFact),
    ("equipment.adventuring_gear.healers_kit", "healers_kit", ItemStabilizationFact),
    ("classes.fighter.action_surge", "action_surge", FeatureUsesFact),
    ("classes.monk.monks_focus", "monks_focus", FeatureUsesFact),
    ("classes.paladin.channel_divinity", "channel_divinity", FeatureUsesFact),
)


@functools.lru_cache(maxsize=1)
def untyped() -> Any:
    """The selected release less every recovery fact, in memory: the
    negative control (a binding that types none, as C27 did)."""
    index = selected_index()
    for record, component, kind in RECOVERY_FACTS:
        index = without(index, record, component, kind)
    return index


@pytest.fixture
def pending() -> Any:
    """The selected C28 release, which types the recovery rules itself."""
    return selected_index()


@pytest.fixture
def reader_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Behind ``rest``'s certificate: :func:`untyped` changes components it
    governs, so the real certificate refuses first (proven by
    :func:`test_an_override_of_a_governed_rest_fact_refuses_certification`);
    here it is checked against the selected release, so each reader's own
    named refusal is proven too."""
    original = rest.certify
    monkeypatch.setattr(
        rest,
        "certify",
        lambda op, index: original(
            op, selected_index() if index is untyped() else index
        ),
    )


def test_an_override_of_a_governed_rest_fact_refuses_certification() -> None:
    hurt = _hp(_hero(untyped()), maximum=40, current=5)
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        lambda: rest.prepare(_step("start", rest="short"), hurt),
    )
    assert "an override changed a governing component" in detail


@pytest.mark.parametrize(("record", "component", "kind"), RECOVERY_FACTS)
def test_the_selected_release_types_each_fact_as_the_candidate(
    record: str, component: str, kind: type
) -> None:
    assert as_candidate(selected_index(), record, component, kind)


def _hero(index: Any, level: int = 3) -> TurnCharacter:
    """A Barbarian *level* whose Hit Point Dice are its class's d12s."""
    state = legal_character(
        real_index(), "classes.barbarian", level, hit_die=DieSize.D12
    )
    return srd_character(state, index=index)


def _hp(character: TurnCharacter, **update: Any) -> TurnCharacter:
    hp = character.stored.state.hit_points
    assert hp is not None
    return _with_state(character, hit_points=hp.model_copy(update=update))


def _current(character: TurnCharacter) -> int:
    hp = character.stored.state.hit_points
    assert hp is not None
    return hp.current


def _refused(kind: RefusalKind, call: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is kind, caught.value
    return str(caught.value)


def _dying(character: TurnCharacter) -> TurnCharacter:
    fall = ConditionInstance(
        instance_id="fall",
        condition=ConditionKind.UNCONSCIOUS,
        visibility=ConditionVisibility.VISIBLE,
        source=GrantSource(
            record_key="play.damage_and_healing", component_key="falling_unconscious"
        ),
    )
    down = _hp(character, current=0)
    return _with_state(
        down,
        conditions=(fall,),
        death_state=DeathState(successes=1, failures=2, stable=False, dead=False),
    )


# ---------------------------------------------------------------------------
# The healing primitive
# ---------------------------------------------------------------------------


def test_healing_stops_at_the_effective_maximum() -> None:
    hero = _hp(_barb(), maximum=40, current=10, maximum_reduction=5)
    healed = recovery.heal(hero, 100, by="test")
    after = with_effects(hero, list(healed.effects))
    assert _current(after) == 35 == healed.record["after"]
    assert healed.record["regained"] == 25
    # At the ceiling already: nothing written.
    assert recovery.heal(after, 3, by="test").effects == ()


def test_regaining_at_zero_resets_death_saves_and_ends_the_fall() -> None:
    dying = _dying(_barb())
    after = with_effects(dying, list(recovery.heal(dying, 4, by="test").effects))
    state = after.stored.state
    assert _current(after) == 4
    assert state.death_state == DeathState(
        successes=0, failures=0, stable=False, dead=False
    )
    held = {c.condition for c in state.conditions or ()}
    assert ConditionKind.UNCONSCIOUS not in held and ConditionKind.PRONE in held


def test_the_dead_regain_nothing() -> None:
    dead = _with_state(
        _dying(_barb()),
        death_state=DeathState(successes=0, failures=3, stable=False, dead=True),
    )
    assert "dead" in _refused(
        RefusalKind.INVALID_SELECTION, lambda: recovery.heal(dead, 5, by="test")
    )


# ---------------------------------------------------------------------------
# The selected release: every consumer refuses by name, before any die
# ---------------------------------------------------------------------------


def test_without_the_typed_facts_every_consumer_refuses_before_any_die() -> None:
    index = untyped()
    fighter = srd_character(legal_character(real_index(), "classes.fighter", 2))
    paladin = srd_character(legal_character(real_index(), "classes.paladin", 2))
    potion = item(POTION)
    holder = dataclasses.replace(fighter, items=(potion,))
    for call in (
        lambda: recovery.second_wind(index, fighter, NoDice()),
        lambda: recovery.lay_on_hands(index, paladin, paladin, NoDice()),
        lambda: recovery.healing_item(index, holder, potion.item_id, holder, NoDice()),
        lambda: recovery.hit_point_dice(index, fighter, NoDice()),
    ):
        detail = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, call)
        assert "under this binding" in detail


# ---------------------------------------------------------------------------
# A Short Rest's Hit Point Dice: one at a time, decided after each roll
# ---------------------------------------------------------------------------


def _spend(character: TurnCharacter, dice: Any) -> tuple[TurnCharacter, Any]:
    prepared = rest.prepare(
        _step("finish", "rest-1.1", HOUR, hit_point_dice="spend", **CALM), character
    )
    effects, provenance = rest.resolve(prepared, dice)
    return with_effects(character, list(effects)), json.loads(provenance)


def _rested(character: TurnCharacter) -> TurnCharacter:
    prepared = rest.prepare(_step("start", rest="short"), character)
    effects, _ = rest.resolve(prepared)
    return with_effects(character, list(effects))


def test_hit_point_dice_are_spent_one_at_a_time(pending: Any) -> None:
    hero = _hp(_hero(pending), maximum=40, current=5)
    con = (hero.stored.state.ability_scores.constitution - 10) // 2  # type: ignore[union-attr]
    dice = Script(faces=[7, 1], answers=["d12", "d12", "stop"])
    after, record = _spend(_rested(hero), dice)
    rolled = record["hit_point_dice"]
    assert [d["face"] for d in rolled["dice"]] == [7, 1]
    assert rolled["ended"] == "stopped" and len(dice.asked) == 3
    # Each die: the face plus Constitution, at least 1.
    assert _current(after) == 5 + (7 + con) + max(1, 1 + con)
    (pool,) = after.stored.state.hit_point_dice or ()
    assert pool.expended == 2
    # Options name only dice still unspent, and always a stop.
    assert [o.option_id for o in dice.asked[0].options] == ["d12", "stop"]


def test_hit_point_dice_stop_at_the_maximum_and_without_a_choice(pending: Any) -> None:
    full = _hero(pending)
    dice = Script(faces=[], answers=[])
    _, record = _spend(_rested(full), dice)
    assert record["hit_point_dice"]["ended"] == "at_maximum" and dice.asked == []
    hurt = _hp(_hero(pending), maximum=40, current=5)
    after, record = _spend(_rested(hurt), Script(faces=[], answers=[None]))
    assert record["hit_point_dice"]["ended"] == "not_asked" and _current(after) == 5


@pytest.mark.usefixtures("reader_only")
def test_untyped_hit_point_dice_still_refuse_by_name() -> None:
    hurt = _hp(_hero(untyped()), maximum=40, current=5)
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: rest.prepare(
            _step("finish", "rest-1.1", HOUR, hit_point_dice="spend", **CALM),
            _rested(hurt),
        ),
    )
    assert "spends Hit Point Dice" in detail


# ---------------------------------------------------------------------------
# A Long Rest's fixed restorations
# ---------------------------------------------------------------------------


def _worn(character: TurnCharacter) -> TurnCharacter:
    pools = character.stored.state.hit_point_dice or ()
    worn = _hp(character, current=5, temporary=3, maximum_reduction=4)
    drained = AbilityAdjustment(
        ability="strength",  # type: ignore[arg-type]
        amount=-2,
        source=GrantSource(record_key="glossary.ability_score_reduction"),
    )
    return _with_state(
        worn,
        hit_point_dice=(pools[0].model_copy(update={"expended": 2}), *pools[1:]),
        ability_adjustments=(*(worn.stored.state.ability_adjustments or ()), drained),
    )


def _long(character: TurnCharacter) -> tuple[TurnCharacter, Any]:
    started = with_effects(
        character,
        list(rest.resolve(rest.prepare(_step("start", rest="long"), character))[0]),
    )
    effects, provenance = rest.resolve(rest.prepare(_long_finish(), started))
    return with_effects(started, list(effects)), json.loads(provenance)


def test_a_long_rest_restores_the_maximum_dice_scores_and_ends_temporary_hp(
    pending: Any,
) -> None:
    before = _worn(_hero(pending))
    after, record = _long(before)
    hp = after.stored.state.hit_points
    assert hp is not None
    assert (hp.current, hp.temporary, hp.maximum_reduction) == (hp.maximum, 0, None)
    assert all(p.expended == 0 for p in after.stored.state.hit_point_dice or ())
    assert not [a for a in after.stored.state.ability_adjustments or () if a.amount < 0]
    assert record["restored"] == [
        "hit_point_maximum_reduction",
        "temporary_hp",
        "hit_point_dice",
        "ability_adjustments",
    ]
    assert {"source:glossary.long_rest", "source:play.damage_and_healing"} <= set(
        record["authorities"]
    )


@pytest.mark.usefixtures("reader_only")
def test_each_untyped_restoration_still_refuses_by_name() -> None:
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: _long(_worn(_hero(untyped()))),
    )
    assert "Hit Point maximum is reduced" in detail and "nothing was written" in detail


# ---------------------------------------------------------------------------
# Second Wind
# ---------------------------------------------------------------------------


def _fighter(index: Any, level: int = 2) -> TurnCharacter:
    state = legal_character(real_index(), "classes.fighter", level, hit_die=DieSize.D10)
    return _hp(srd_character(state, index=index), maximum=40, current=3)


def test_second_wind_heals_d10_plus_the_fighter_level_and_spends_a_use(
    pending: Any,
) -> None:
    fighter = _fighter(pending)
    effects, record = recovery.second_wind(pending, fighter, Script([6], []))
    after = with_effects(fighter, list(effects))
    assert _current(after) == 3 + 6 + 2 and record["class_level"] == 2
    (uses,) = [
        c
        for c in after.stored.state.usage_counters or ()
        if c.entitlement_key == "second_wind"
    ]
    assert uses.expended == 1 and uses.maximum == 2
    spent = with_effects(
        after,
        [*recovery.second_wind(pending, after, Script([1], []))[0]],
    )
    assert "no use of Second Wind is left" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.second_wind(pending, spent, NoDice()),
    )


# ---------------------------------------------------------------------------
# Lay on Hands (Owner ruling, 27 December 2026)
# ---------------------------------------------------------------------------


POISONED = ConditionInstance(
    instance_id="venom",
    condition=ConditionKind.POISONED,
    visibility=ConditionVisibility.VISIBLE,
)


def _paladin(index: Any, level: int = 2) -> TurnCharacter:
    """A Paladin created at *level* under *index*: on the candidate its pool
    is recorded full at creation (``rpg_setup`` runs the same)."""
    state = legal_character(index, "classes.paladin", level, hit_die=DieSize.D10)
    state = recovery.created_pool(index, state)
    return _hp(srd_character(state, index=index), current=4)


def test_the_pool_is_recorded_at_the_gain_and_never_assumed(pending: Any) -> None:
    built = _paladin(pending, 3)
    pool = _pool(built)
    assert pool is not None and (pool.maximum, pool.expended) == (15, 0)
    # The gain that brings Lay on Hands (Paladin 1) records it full.
    (first,) = recovery.gained_pool(pending, [], "classes.paladin", 1)
    assert (first.maximum, first.expended) == (5, 0)
    assert recovery.gained_pool(pending, [], "classes.fighter", 1) == []
    # A later gain grows the maximum and keeps what was drawn.
    drawn = [pool.model_copy(update={"expended": 4})]
    (grown,) = recovery.gained_pool(pending, drawn, "classes.paladin", 4)
    assert (grown.maximum, grown.expended) == (20, 4)
    # Unrecorded at a later gain: still unrecorded (what was drawn is unknown).
    assert recovery.gained_pool(pending, [], "classes.paladin", 4) == []
    # A sheet without the pool refuses before any choice: no free pool.
    bare = _with_state(
        built,
        usage_counters=tuple(
            c
            for c in built.stored.state.usage_counters or ()
            if c.counter_id != recovery.LAY_ON_HANDS_COUNTER
        ),
    )
    assert "records no Lay on Hands pool" in _refused(
        RefusalKind.MISSING_STATE,
        lambda: recovery.lay_on_hands(pending, bare, bare, NoDice()),
    )
    # The Long Rest that replenishes it records it full.
    rested, record = _long(_hp(bare, current=bare.stored.state.hit_points.maximum))  # type: ignore[union-attr]
    assert record["recorded_pool"] == {
        "counter": recovery.LAY_ON_HANDS_COUNTER,
        "full": 15,
    }
    again = _pool(rested)
    assert again is not None and (again.maximum, again.expended) == (15, 0)
    # A binding typing no pool: nothing is recorded or assumed.
    plain = _paladin(untyped(), 3)
    assert _pool(plain) is None


def _pool(character: TurnCharacter) -> UsageCounter | None:
    return next(
        (
            c
            for c in character.stored.state.usage_counters or ()
            if c.counter_id == recovery.LAY_ON_HANDS_COUNTER
        ),
        None,
    )


def test_lay_on_hands_cures_for_five_then_any_legal_amount(pending: Any) -> None:
    paladin = _with_state(_paladin(pending), conditions=(POISONED,))
    dice = Script([], ["cure_poisoned", "3"])
    effects, record = recovery.lay_on_hands(pending, paladin, paladin, dice)
    after = with_effects(paladin, list(effects))
    assert record["pool"] == 10 and record["drawn"] == 8
    assert not after.stored.state.conditions and _current(after) == 7
    pool = _pool(after)
    assert pool is not None and pool.expended == 8
    # With the cure paid, any amount 0..5 remains (cure and amount combine).
    assert [o.option_id for o in dice.asked[1].options] == [str(n) for n in range(6)]
    # Not Poisoned: no cure offered; any amount 1..2 of what is left.
    again = Script([], ["2"])
    effects, record = recovery.lay_on_hands(pending, after, after, again)
    assert [o.option_id for o in again.asked[0].options] == ["1", "2"]
    assert record["remaining_after"] == 0
    empty = with_effects(after, list(effects))
    assert "pool is empty" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.lay_on_hands(pending, empty, empty, NoDice()),
    )


@pytest.mark.usefixtures("reader_only")
def test_lay_on_hands_writes_nothing_unasked_and_refills_on_a_long_rest(
    pending: Any,
) -> None:
    paladin = _paladin(pending)
    _refused(
        RefusalKind.MISSING_STATE,
        lambda: recovery.lay_on_hands(pending, paladin, paladin, Script([], [None])),
    )
    effects, _ = recovery.lay_on_hands(pending, paladin, paladin, Script([], ["4"]))
    drawn = with_effects(paladin, list(effects))
    rested, _ = _long(_hp(drawn, current=drawn.stored.state.hit_points.maximum))  # type: ignore[union-attr]
    pool = _pool(rested)
    assert pool is not None and pool.expended == 0
    # Untyped, a drawn pool refuses the Long Rest by name.
    plain = dataclasses.replace(drawn, index=untyped(), stored=drawn.stored)
    assert "drawn on classes.paladin.lay_on_hands" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, lambda: _long(plain)
    )


# ---------------------------------------------------------------------------
# A Potion of Healing, drunk or administered
# ---------------------------------------------------------------------------


def test_a_potion_administered_to_a_dying_ally_wakes_it_and_is_spent_once(
    pending: Any,
) -> None:
    potion = item(POTION)
    holder = dataclasses.replace(_fighter(pending), items=(potion,))
    ally = _dying(_hp(_barb(index=pending), maximum=40))
    effects, record = recovery.healing_item(
        pending, holder, potion.item_id, ally, Script([3, 4], [])
    )
    spends = [e for e in effects if e.target == "item_quantity"]
    assert len(spends) == 1 and spends[0].subject_id == holder.subject_id
    assert record["administered"] and record["faces"] == [3, 4]
    woke = with_effects(ally, [e for e in effects if e.subject_id == ally.subject_id])
    assert _current(woke) == 3 + 4 + 2
    assert woke.stored.state.death_state == DeathState(
        successes=0, failures=0, stable=False, dead=False
    )
    held = with_effects(
        holder, [e for e in effects if e.subject_id == holder.subject_id]
    )
    assert held.items == () or held.items[0].quantity == 0
    gone = dataclasses.replace(holder, items=(dataclasses.replace(potion, quantity=0),))
    assert "is left" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: recovery.healing_item(pending, gone, potion.item_id, gone, NoDice()),
    )


# ---------------------------------------------------------------------------
# A classed companion as a rest subject (A-20) and its duplicate (A-21)
# ---------------------------------------------------------------------------


def _companion(index: Any, **state: Any) -> TurnCharacter:
    built = _with_state(_barb(index=index), **state)
    stored = dataclasses.replace(built.stored, sheet_id=uuid4())
    return dataclasses.replace(
        built,
        stored=stored,
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="character"),
    )


def _companion_long(
    hero: TurnCharacter, companion: TurnCharacter, dice: Any = None
) -> tuple[TurnCharacter, TurnCharacter, Any]:
    ref = SubjectRef(kind="character", subject_id=companion.subject_id)
    subjects = {("character", str(companion.subject_id)): companion}
    start = rest.prepare(_step("start", rest="long", subject=ref), hero, subjects)
    effects, _ = rest.resolve(start)
    assert {e.subject_id for e in effects} == {companion.subject_id}
    companion = with_effects(companion, list(effects))
    subjects = {("character", str(companion.subject_id)): companion}
    finish = rest.prepare(_long_finish(subject=ref), hero, subjects)
    effects, provenance = rest.resolve(finish, dice)
    mine = [e for e in effects if e.subject_id == companion.subject_id]
    heros = [e for e in effects if e.subject_id == hero.subject_id]
    return (
        with_effects(hero, heros),
        with_effects(companion, mine),
        json.loads(provenance),
    )


def test_a_companion_rests_on_its_own_sheet() -> None:
    hero = _hp(_barb(), current=5)
    companion = _companion(selected_index())
    companion = _hp(companion, current=6)
    hero_after, mine, record = _companion_long(hero, companion)
    assert _current(mine) == mine.stored.state.hit_points.maximum  # type: ignore[union-attr]
    assert _current(hero_after) == 5  # the hero's own sheet is untouched
    assert record["subject"]["companion"] is True
    # A character that is not an open companion is never a rest subject.
    stranger = dataclasses.replace(companion, zero_hit_point_treatment=None)
    ref = SubjectRef(kind="character", subject_id=stranger.subject_id)
    assert "open classed companion" in _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: rest.prepare(
            _step("start", rest="long", subject=ref),
            hero,
            {("character", str(stranger.subject_id)): stranger},
        ),
    )


@pytest.mark.parametrize(
    ("hero_has", "answer", "hero_gets", "asked"),
    [
        (False, "give_to_hero", True, True),
        (False, "lose_duplicate", False, True),
        (True, None, True, False),
    ],
)
def test_a_companions_duplicate_may_go_to_a_hero_who_lacks_it(
    hero_has: bool, answer: str | None, hero_gets: bool, asked: bool
) -> None:
    hero = _with_state(_barb(), heroic_inspiration=hero_has)
    human = _species(_companion(selected_index()), HUMAN)
    companion = _with_state(human, heroic_inspiration=True)
    dice = Script([], [answer] if asked else [])
    hero_after, mine, record = _companion_long(hero, companion, dice)
    assert hero_after.stored.state.heroic_inspiration is hero_gets
    assert mine.stored.state.heroic_inspiration is True
    assert bool(dice.asked) is asked
    if asked:
        # The companion's choice: the sequence asks the GameMaster (A-41).
        assert dice.asked[0].decider == ("character", str(companion.subject_id))
        assert record["heroic_inspiration"]["given_to_hero"] is hero_gets


@pytest.mark.usefixtures("reader_only")
def test_second_wind_regains_one_use_on_a_short_rest(pending: Any) -> None:
    """The candidate's ``feature_uses`` (Short Rest: one use; Long Rest:
    all) through the rest's existing typed regain; on the selected release
    an expended Second Wind refuses the rest by name."""
    fighter = _fighter(pending)
    for _ in range(2):
        fighter = with_effects(
            fighter, list(recovery.second_wind(pending, fighter, Script([1], []))[0])
        )
    after, _ = _spend_declined(fighter)
    (uses,) = [
        c
        for c in after.stored.state.usage_counters or ()
        if c.entitlement_key == "second_wind"
    ]
    assert uses.expended == 1
    plain = dataclasses.replace(fighter, index=untyped())
    assert "expended uses of classes.fighter:second_wind" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, lambda: _spend_declined(plain)
    )


_AT_LEVEL = {
    "classes.fighter": (2, DieSize.D10),
    "classes.monk": (2, DieSize.D8),
    "classes.paladin": (3, DieSize.D10),
}


def _spent_class(index: Any, class_key: str) -> TurnCharacter:
    level, die = _AT_LEVEL[class_key]
    state = recovery.created_pool(
        index, legal_character(index, class_key, level, hit_die=die)
    )
    spent = tuple(
        c.model_copy(update={"expended": c.maximum or 0})
        for c in state.usage_counters or ()
    )
    return srd_character(
        state.model_copy(update={"usage_counters": spent}), index=index
    )


def _expended(character: TurnCharacter) -> dict[str, int]:
    return {
        c.counter_id: c.expended for c in character.stored.state.usage_counters or ()
    }


@pytest.mark.parametrize(
    ("class_key", "short", "long"),
    [
        # Action Surge: all on either rest; Second Wind: one on a Short, all on a Long.
        (
            "classes.fighter",
            {
                "classes.fighter:classes.fighter.action_surge": 0,
                "classes.fighter:second_wind": 1,
            },
            {
                "classes.fighter:classes.fighter.action_surge": 0,
                "classes.fighter:second_wind": 0,
            },
        ),
        # Monk's Focus: all on either rest.
        (
            "classes.monk",
            {"classes.monk:focus_points": 0},
            {"classes.monk:focus_points": 0},
        ),
        # Channel Divinity: one on a Short, all on a Long; Lay on Hands: Long only.
        (
            "classes.paladin",
            {"classes.paladin:channel_divinity": 1, recovery.LAY_ON_HANDS_COUNTER: 15},
            {"classes.paladin:channel_divinity": 0, recovery.LAY_ON_HANDS_COUNTER: 0},
        ),
    ],
)
@pytest.mark.usefixtures("reader_only")
def test_each_class_use_returns_as_its_candidate_regain_says(
    pending: Any, class_key: str, short: dict[str, int], long: dict[str, int]
) -> None:
    """The C28 candidate's ``feature_uses`` regains (C27's recorded family) of
    Action Surge, Monk's Focus and Channel Divinity, per counter, beside the
    others; on the selected release a spent one still refuses by name."""
    spent = _spent_class(pending, class_key)
    after, _ = _spend_declined(spent)
    assert _expended(after) == short
    rested, _ = _long(spent)
    assert _expended(rested) == long
    plain = dataclasses.replace(spent, index=untyped())
    assert "rest benefit is prose" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, lambda: _spend_declined(plain)
    )


def _spend_declined(character: TurnCharacter) -> tuple[TurnCharacter, Any]:
    started = _rested(character)
    prepared = rest.prepare(
        _step("finish", "rest-1.1", HOUR, hit_point_dice="decline", **CALM), started
    )
    effects, provenance = rest.resolve(prepared)
    return with_effects(started, list(effects)), json.loads(provenance)


# ---------------------------------------------------------------------------
# Weapon Mastery swaps on a Long Rest (C27 rest_swap: one, or any)
# ---------------------------------------------------------------------------


class Picker:
    """Takes the first replacement offered, *changes* times, then keeps."""

    def __init__(self, changes: int) -> None:
        self.changes, self.asked = changes, []  # type: list[Any]

    def roll(self, expression: str) -> DiceResult:
        raise AssertionError("a swap rolls no die")

    def decide(self, described: Any) -> str | None:
        self.asked.append(described)
        if self.changes <= 0:
            return "keep"
        self.changes -= 1
        return str(described.options[1].option_id)


def _masteries(character: TurnCharacter) -> list[str]:
    return [
        s.record_key
        for c in character.stored.state.choices or ()
        if c.choice_id.endswith(":weapon_mastery")
        for s in c.selected
    ]


def _martial(class_key: str, level: int) -> TurnCharacter:
    """A builder character as a Halfling: the builder's High Elf brings an
    untyped Long Rest option (its cantrip) the swap tests leave out."""
    built = srd_character(legal_character(real_index(), class_key, level))
    return _species(
        _with_state(
            built,
            choices=tuple(
                c
                for c in built.stored.state.choices or ()
                if c.source.record_key != ELF
            ),
        ),
        "character_origins.halfling",
    )


def _take(character: TurnCharacter, dice: Any) -> tuple[TurnCharacter, Any]:
    started = with_effects(
        character,
        list(rest.resolve(rest.prepare(_step("start", rest="long"), character))[0]),
    )
    finish = rest.prepare(_long_finish(rest_options="take"), started)
    effects, provenance = rest.resolve(finish, dice)
    return with_effects(started, list(effects)), json.loads(provenance)


def test_a_fighter_changes_one_mastery_and_is_asked_no_more() -> None:
    fighter = _martial("classes.fighter", 1)
    before = _masteries(fighter)
    assert len(before) == 3
    dice = Picker(changes=1)
    after, record = _take(fighter, dice)
    now = _masteries(after)
    assert len(dice.asked) == 1 and dice.asked[0].options[0].option_id == "keep"
    assert now[1:] == before[1:] and now[0] != before[0] and now[0] not in before
    (swap,) = record["weapon_mastery_swaps"]
    assert swap["scope"] == "one" and swap["changes"] == [
        {"from": before[0], "to": now[0]}
    ]
    assert not [
        f
        for f in validation.validate_character(selected_index(), after.stored.state)
        if "choices" in f.path
    ]


def test_a_rogue_may_change_every_mastery_and_keeping_changes_nothing() -> None:
    rogue = _martial("classes.rogue", 1)
    before = _masteries(rogue)
    dice = Picker(changes=len(before))
    after, record = _take(rogue, dice)
    now = _masteries(after)
    assert (
        len(dice.asked) == len(before)
        and record["weapon_mastery_swaps"][0]["scope"] == "any"
    )
    assert len(set(now)) == len(now) and all(
        a != b for a, b in zip(now, before, strict=True)
    )
    kept, record = _take(rogue, Picker(changes=0))
    assert (
        _masteries(kept) == before
        and record["weapon_mastery_swaps"][0]["changes"] == []
    )


def test_an_untyped_change_beside_a_swap_is_held_without_blocking_it() -> None:
    """Each change on its own: the Paladin's typed swap runs; its prepared
    spell, untyped, is named as held, not executed, and blocks nothing."""
    paladin = _martial("classes.paladin", 2)
    before = _masteries(paladin)
    after, record = _take(paladin, Picker(changes=1))
    assert record["options_held"] == [
        "classes.paladin.spellcasting (replace a prepared spell)"
    ]
    (swap,) = record["weapon_mastery_swaps"]
    assert swap["scope"] == "any" and len(swap["changes"]) == 1
    assert _masteries(after) != before
    assert record["options_declined"] == []


def test_a_drawn_lay_on_hands_pool_is_a_valid_sheet(pending: Any) -> None:
    paladin = _paladin(pending)
    effects, _ = recovery.lay_on_hands(pending, paladin, paladin, Script([], ["4"]))
    drawn = with_effects(paladin, list(effects))
    assert not [
        f
        for f in validation.validate_character(pending, drawn.stored.state)
        if "usage_counter" in f.path
    ]
