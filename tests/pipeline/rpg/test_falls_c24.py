"""CRD Issue 15d (#231 M1), C24: Slow Fall and the Ring of Feather Falling
change a fall's damage (``falls.fall_record``).

Authority: the recorded, selected C24 (``c24_index`` asserts the recorded
facts these tests assume). The historical C23 behaviour is checked on the
selected release with the two components as superseded C23 recorded them
(``as_c23``, from the pinned C23 file): untyped, each keeps its refusal
before any effect.

* Slow Fall (``classes.md``:5117): *"You can take a Reaction when you fall to
  reduce any damage you take from the fall by an amount equal to five times
  your Monk level."* The player's to take; outside an encounter (no Reaction
  is tracked there) it is asked, and in one, or where the Turn did not say,
  the fall refuses.
* Ring of Feather Falling (``magic-items.md``:3568): *"When you fall while
  wearing this ring, you descend 60 feet per round and take no damage from
  falling."* Worn and attuned; a fall deeper than one round's descent lands
  in a later round and refuses.
"""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ActionEconomyFact,
    ClassLevelMultiple,
    ConditionKind,
    FallDamageReductionFact,
    SlowedDescentFact,
)
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import falls
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.damage import DamageTaken, take_damage
from afterworlds.pipeline.rpg.movement import FallRoll
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, ItemInstance
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_certification import _superseded_c23_index
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

SLOW = (falls.SLOW_FALL, "slow_fall")
RING = (falls.RING, "ring_of_feather_falling")


# -- Recorded C24 facts, and the historical C23 components ----------------------


def recorded(part: tuple[str, str], family: str) -> EffectiveFact:
    """The one fact of *family* the selected release records on *part*."""
    component = selected_index().component(*part)
    assert component is not None, part
    [found] = [ef for ef in component.facts if ef.fact.FAMILY.value == family]
    return found


def as_c23(
    *parts: tuple[str, str], base: AuthorityIndex | None = None
) -> AuthorityIndex:
    """*base* (the selected release) with the components at *parts* as the
    superseded C23 recorded them, from its pinned file: the historical
    untyped witness under the certified projection (C23's own binding is
    refused every operation, ``test_certification``)."""
    index, before = base or selected_index(), _superseded_c23_index()
    records = dict(index.records)
    for record_key, component in parts:
        old = before.component(record_key, component)
        assert old is not None, (record_key, component)
        records[record_key] = dataclasses.replace(
            records[record_key],
            components=tuple(
                old if c.semantic_key == component else c
                for c in records[record_key].components
            ),
        )
    return dataclasses.replace(index, records=records)


def dropping(
    index: AuthorityIndex, part: tuple[str, str], *fact_keys: str
) -> AuthorityIndex:
    """*index* with *part*'s facts at *fact_keys* removed (a partial typing)."""
    records = dict(index.records)
    record = records[part[0]]
    records[part[0]] = dataclasses.replace(
        record,
        components=tuple(
            (
                dataclasses.replace(
                    c, facts=tuple(f for f in c.facts if f.fact_key not in fact_keys)
                )
                if c.semantic_key == part[1]
                else c
            )
            for c in record.components
        ),
    )
    return dataclasses.replace(index, records=records)


def adding(
    facts: dict[tuple[str, str], tuple[object, ...]], base: AuthorityIndex
) -> AuthorityIndex:
    """*base* with *facts* appended to each named component, in memory."""
    records = dict(base.records)
    for (record_key, component), added in facts.items():
        record = records[record_key]
        components = []
        for c in record.components:
            if c.semantic_key == component:
                extra = tuple(
                    EffectiveFact(fact_key=f"c24:{component}:{i}", fact=f)  # type: ignore[arg-type]
                    for i, f in enumerate(added)
                )
                c = dataclasses.replace(c, facts=(*c.facts, *extra))
            components.append(c)
        records[record_key] = dataclasses.replace(record, components=tuple(components))
    return dataclasses.replace(base, records=records)


@cache
def c24_index() -> AuthorityIndex:
    """The selected release, recording C24's fall facts as these tests
    assume them (nothing injected)."""
    assert recorded(SLOW, "action_economy").fact == ActionEconomyFact(
        cost=ActionCost.REACTION
    )
    assert recorded(SLOW, "fall_damage_reduction").fact == FallDamageReductionFact(
        reduced_by=ClassLevelMultiple(class_record_key="classes.monk", times=5)
    )
    assert recorded(RING, "slowed_descent").fact == SlowedDescentFact(feet_per_round=60)
    return selected_index()


@cache
def c23_index() -> AuthorityIndex:
    """The selected release with both components as superseded C23 recorded
    them: untyped, with their C23 refusals."""
    index = as_c23(SLOW, RING)
    for part in (SLOW, RING):
        component = index.component(*part)
        assert component is not None
        assert not [
            ef
            for ef in component.facts
            if ef.fact.FAMILY.value in {"fall_damage_reduction", "slowed_descent"}
        ]
    return index


# -- Subjects and dice ---------------------------------------------------------


def ring(hero: TurnCharacter, *, attuned: bool = True) -> ItemInstance:
    return ItemInstance(
        item_id=uuid4(),
        story_id=uuid4(),
        record_key=falls.RING,
        component_key=None,
        quantity=1,
        holder=Holder(HolderKind.CHARACTER, hero.subject_id),
        equipped=True,
        attuned_subject_id=hero.subject_id if attuned else None,
        charges_remaining=None,
        applied_poison_record_key=None,
        revision=1,
    )


def monk(
    level: int = 4,
    index: AuthorityIndex | None = None,
    *,
    hp: int = 30,
    **update: Any,
) -> TurnCharacter:
    index = index or c24_index()
    state = legal_character(index, "classes.monk", level)
    points = state.hit_points
    assert points is not None
    state = state.model_copy(
        update={
            "hit_points": points.model_copy(
                update={"current": hp, "maximum": max(hp, points.maximum)}
            ),
            **update,
        }
    )
    return srd_character(state, index=index)


def wizard(index: AuthorityIndex | None = None) -> TurnCharacter:
    index = index or c24_index()
    return srd_character(legal_character(index, "classes.wizard", 3), index=index)


def wearing(hero: TurnCharacter, *, attuned: bool = True) -> TurnCharacter:
    return dataclasses.replace(hero, items=(*hero.items, ring(hero, attuned=attuned)))


class Deciding:
    """A decision source answering *answer* to every question it is asked."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.asked: list[Any] = []

    def decide(self, described: Any) -> str:
        self.asked.append(described)
        return self.answer

    def roll(self, expression: str) -> DiceResult:  # pragma: no cover - no die
        raise AssertionError(f"no die is drawn here ({expression})")


def fall(depth: int = 60, total: int = 25, **kw: Any) -> FallRoll:
    count = min(20, depth // 10)
    return FallRoll(
        depth_ft=depth,
        expression=f"{count}d6",
        raw_rolls=(total,),
        total=total,
        prone=True,
        **kw,
    )


OUTSIDE = fall(encounter=False)


def _facts(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)  # type: ignore[no-any-return]


def _hp(hero: TurnCharacter) -> int:
    points = hero.stored.state.hit_points
    assert points is not None
    return points.current


def _prone(hero: TurnCharacter, record: Any) -> bool:
    after = with_effects(hero, list(record.sheet_effects))
    return any(
        c.condition is ConditionKind.PRONE for c in after.stored.state.conditions or ()
    )


# -- Ring of Feather Falling ---------------------------------------------------


@pytest.mark.parametrize("depth", [10, 60])
def test_an_attuned_ring_takes_no_damage_and_lands_standing(depth: int) -> None:
    hero = wearing(wizard())
    rolled = fall(depth, 9)
    record, view = falls.fall_record(rolled, hero, gm_cheating=False)
    facts = _facts(record)
    # The move's die stays on the record; nothing is taken from it.
    assert (record.expression, record.raw_rolls, record.total) == (
        rolled.expression,
        (9,),
        9,
    )
    assert record.sheet_effects == ()
    assert facts["damage"]["taken"] == 0
    assert facts["damage"]["prevented_by"] == f"{falls.RING}/ring_of_feather_falling"
    assert facts["damage"]["feet_per_round"] == 60
    assert facts["prone"] == "no_damage"
    assert view.player_facing_summary == (
        f"Fell {depth} ft, descended slowly with the Ring of Feather Falling and "
        "took no damage."
    )


def test_a_ring_fall_deeper_than_one_rounds_descent_refuses() -> None:
    """Descending 60 ft per round, a 70-ft fall lands next round; the move
    put the token at the bottom now, so the fall refuses, nothing written."""
    with pytest.raises(AdjudicationRefusal) as refused:
        falls.fall_record(fall(70, 9), wearing(wizard()), gm_cheating=False)
    assert refused.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert falls.RING in refused.value.detail and "later round" in refused.value.detail


def test_an_unattuned_ring_gives_nothing_and_the_fall_rolls() -> None:
    hero = wearing(wizard(), attuned=False)
    record, _ = falls.fall_record(fall(20, 7), hero, gm_cheating=False)
    assert _facts(record)["damage"]["taken"] == 7
    assert _prone(hero, record)


def test_an_untyped_ring_still_refuses_before_any_effect() -> None:
    hero = wearing(wizard(c23_index()))
    with pytest.raises(AdjudicationRefusal, match=falls.RING):
        falls.fall_record(fall(20, 7), hero, gm_cheating=False)


def test_a_ring_typed_in_another_shape_refuses() -> None:
    """The recorded descent typed twice."""
    twice = adding({RING: (recorded(RING, "slowed_descent").fact,)}, c24_index())
    hero = wearing(wizard(twice))
    with pytest.raises(AdjudicationRefusal, match="shape") as refused:
        falls.fall_record(fall(20, 7), hero, gm_cheating=False)
    assert falls.RING in refused.value.detail


def test_an_attuned_ring_not_worn_gives_nothing() -> None:
    hero = wizard()
    off = dataclasses.replace(ring(hero), equipped=False)
    record, _ = falls.fall_record(
        fall(20, 7), dataclasses.replace(hero, items=(off,)), gm_cheating=False
    )
    assert _facts(record)["damage"]["taken"] == 7


@pytest.mark.parametrize("overridden", [falls.RING, falls.SLOW_FALL])
def test_an_overridden_record_refuses_before_any_effect(overridden: str) -> None:
    index = dataclasses.replace(c24_index(), overridden=frozenset({overridden}))
    hero = wearing(wizard(index)) if overridden == falls.RING else monk(4, index)
    dice = Deciding(falls.USE_SLOW_FALL)
    with pytest.raises(AdjudicationRefusal) as refused:
        falls.fall_record(OUTSIDE, hero, gm_cheating=False, dice=dice)  # type: ignore[arg-type]
    assert refused.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert dice.asked == []


def test_relentless_rage_is_judged_on_either_slow_fall_amount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The full 25 kills outright; the reduced 5 drops it to 0: Relentless
    Rage could be asked, so its aura preflight must run before the question."""
    from afterworlds.pipeline.rpg import rage

    monkeypatch.setattr(rage, "relentless_holder", lambda _m: True)
    outcomes = {25: "died_massive_damage", 5: "unconscious_and_dying"}

    def judged(_target: Any, amount: int, *_a: Any, **_k: Any) -> DamageTaken:
        return DamageTaken(amount, amount, (), outcomes[amount], ())

    monkeypatch.setattr(falls, "take_damage", judged)
    assert falls.relentless_asked(OUTSIDE, monk(4))
    assert not falls.relentless_asked(OUTSIDE, monk(3))  # no Slow Fall: 25 only


def test_the_ring_asks_no_relentless_rage_question() -> None:
    hero = wearing(wizard())
    assert not falls.relentless_asked(fall(20, 7), hero)


# -- Slow Fall: offered, taken, declined ---------------------------------------


def test_slow_fall_used_reduces_by_five_times_the_monk_level() -> None:
    hero = monk(4)
    dice = Deciding(falls.USE_SLOW_FALL)
    record, view = falls.fall_record(
        OUTSIDE, hero, gm_cheating=False, dice=dice  # type: ignore[arg-type]
    )
    [asked] = dice.asked
    assert asked.decider == ("character", str(hero.subject_id))
    assert [o.option_id for o in asked.options] == ["slow_fall", "full_damage"]
    assert "by 20" in asked.prompt and asked.source_refs == (
        f"{falls.SLOW_FALL}/slow_fall",
    )
    facts = _facts(record)
    assert facts["damage"]["taken"] == 5  # 25 - 20
    assert facts["damage"]["slow_fall"]["result"] == "used"
    assert facts["damage"]["slow_fall"]["reaction"] == "not_tracked"
    assert _hp(with_effects(hero, list(record.sheet_effects))) == 25
    assert facts["prone"] == "applied"
    assert view.player_facing_summary == (
        "Fell 60 ft, used Slow Fall to reduce the damage by 20, took 5 bludgeoning "
        "damage, landed Prone. Your Hit Points: 30 → 25."
    )


def test_slow_fall_that_takes_all_the_damage_leaves_no_prone() -> None:
    hero = monk(4)
    record, _ = falls.fall_record(
        fall(encounter=False, total=12),
        hero,
        gm_cheating=False,
        dice=Deciding(falls.USE_SLOW_FALL),  # type: ignore[arg-type]
    )
    facts = _facts(record)
    assert facts["damage"]["taken"] == 0 and facts["prone"] == "no_damage"
    assert record.sheet_effects == ()


def test_declined_slow_fall_takes_the_full_damage() -> None:
    hero = monk(4)
    record, _ = falls.fall_record(
        OUTSIDE, hero, gm_cheating=False, dice=Deciding(falls.FULL_DAMAGE)  # type: ignore[arg-type]
    )
    facts = _facts(record)
    assert facts["damage"]["taken"] == 25
    assert facts["damage"]["slow_fall"]["result"] == "declined"


def test_the_reduction_applies_before_resistance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``playing-the-game.md``:1189: the reduction (an adjustment) first,
    Resistance second: the damage step receives the reduced amount."""
    amounts: list[int] = []
    real = take_damage

    def spy(target: Any, amount: int, *a: Any, **k: Any) -> Any:
        amounts.append(amount)
        return real(target, amount, *a, **k)

    monkeypatch.setattr(falls, "take_damage", spy)
    falls.fall_record(
        OUTSIDE, monk(4), gm_cheating=False, dice=Deciding(falls.USE_SLOW_FALL)  # type: ignore[arg-type]
    )
    assert amounts[-1] == 5


def test_an_answer_that_is_no_option_refuses() -> None:
    with pytest.raises(AdjudicationRefusal, match="not a Slow Fall option"):
        falls.fall_record(
            OUTSIDE, monk(4), gm_cheating=False, dice=Deciding("other")  # type: ignore[arg-type]
        )


# -- Slow Fall: eligibility and availability -----------------------------------


def test_a_monk_below_level_4_has_no_slow_fall() -> None:
    dice = Deciding(falls.USE_SLOW_FALL)
    record, _ = falls.fall_record(
        OUTSIDE, monk(3), gm_cheating=False, dice=dice  # type: ignore[arg-type]
    )
    assert dice.asked == []
    assert _facts(record)["damage"]["taken"] == 25
    assert "slow_fall" not in _facts(record)["damage"]


def test_a_monk_who_cannot_react_is_not_asked() -> None:
    stunned = ConditionInstance(
        instance_id="s1",
        condition=ConditionKind.INCAPACITATED,
        visibility=ConditionVisibility.VISIBLE,
    )
    dice = Deciding(falls.USE_SLOW_FALL)
    record, _ = falls.fall_record(
        OUTSIDE, monk(4, conditions=(stunned,)), gm_cheating=False, dice=dice  # type: ignore[arg-type]
    )
    assert dice.asked == []
    damage = _facts(record)["damage"]
    assert damage["taken"] == 25
    assert damage["slow_fall"] == damage["slow_fall"] | {
        "result": "not_offered",
        "reason": "cannot_react",
    }


@pytest.mark.parametrize(
    ("encounter", "says"),
    [(True, "tracked encounter"), (None, "did not establish")],
)
def test_slow_fall_refuses_where_the_reaction_is_not_established(
    encounter: bool | None, says: str
) -> None:
    dice = Deciding(falls.USE_SLOW_FALL)
    with pytest.raises(AdjudicationRefusal) as refused:
        falls.fall_record(
            fall(encounter=encounter), monk(4), gm_cheating=False, dice=dice  # type: ignore[arg-type]
        )
    assert refused.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert says in refused.value.detail and falls.SLOW_FALL in refused.value.detail
    assert dice.asked == []


def test_slow_fall_without_a_decision_source_refuses() -> None:
    with pytest.raises(AdjudicationRefusal, match="decision source"):
        falls.fall_record(OUTSIDE, monk(4), gm_cheating=False)


def test_an_untyped_slow_fall_still_refuses_before_any_effect() -> None:
    with pytest.raises(AdjudicationRefusal, match=falls.SLOW_FALL):
        falls.fall_record(OUTSIDE, monk(4, c23_index()), gm_cheating=False)


def test_a_slow_fall_without_its_reaction_fact_refuses() -> None:
    """The recorded reduction with its recorded Reaction fact removed."""
    bare = dropping(c24_index(), SLOW, recorded(SLOW, "action_economy").fact_key)
    with pytest.raises(AdjudicationRefusal, match="shape") as refused:
        falls.fall_record(OUTSIDE, monk(4, bare), gm_cheating=False)
    assert falls.SLOW_FALL in refused.value.detail


def test_a_short_fall_asks_nothing() -> None:
    short = FallRoll(depth_ft=5, expression="", raw_rolls=(), total=0, prone=False)
    dice = Deciding(falls.USE_SLOW_FALL)
    record, _ = falls.fall_record(short, monk(4), gm_cheating=False, dice=dice)  # type: ignore[arg-type]
    assert dice.asked == [] and record.sheet_effects == ()


def test_the_ring_answers_before_slow_fall_is_asked() -> None:
    dice = Deciding(falls.USE_SLOW_FALL)
    record, _ = falls.fall_record(
        OUTSIDE, wearing(monk(4)), gm_cheating=False, dice=dice  # type: ignore[arg-type]
    )
    assert dice.asked == []
    assert _facts(record)["damage"]["prevented_by"]


def test_an_unsettleable_prone_refuses_before_slow_fall_is_asked() -> None:
    """Prone's authority is settled for both answers before the question."""
    hero = monk(4, condition_immunities=(ConditionKind.PRONE,))
    dice = Deciding(falls.USE_SLOW_FALL)
    with pytest.raises(AdjudicationRefusal):
        falls.fall_record(OUTSIDE, hero, gm_cheating=False, dice=dice)  # type: ignore[arg-type]
    assert dice.asked == []


# -- the sequence keeps what the fall needs on resume --------------------------


@pytest.mark.parametrize("encounter", [False, True])
def test_the_stored_fall_keeps_an_established_encounter(encounter: bool) -> None:
    kept = falls.fall_stored(fall(encounter=encounter))
    assert falls.fall_from(kept).encounter is encounter


def test_the_stored_fall_omits_an_unestablished_encounter() -> None:
    kept = falls.fall_stored(fall())
    assert "encounter" not in kept and falls.fall_from(kept).encounter is None


# -- AC1: bypassing the guard on the untyped release rolls plainly -------------


def test_bypassing_the_guard_on_c23_rolls_the_fall_plainly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(falls, "refuse_fall_contributors", lambda _mover: None)
    for hero in (monk(4, c23_index()), wearing(wizard(c23_index()))):
        record, _ = falls.fall_record(OUTSIDE, hero, gm_cheating=False)
        assert _facts(record)["damage"]["taken"] == 25


def test_bypassing_the_typed_readers_on_c24_omits_both_protections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative on the recorded C24: with the typed readers
    answering "not typed" and the guard bypassed, the attuned Ring and the
    Monk 4's Slow Fall are silently missed and the full 25 lands."""
    monkeypatch.setattr(falls, "refuse_fall_contributors", lambda _mover: None)
    monkeypatch.setattr(falls, "_slow_fall", lambda *_a: None)
    monkeypatch.setattr(falls, "_descent", lambda *_a: None)
    for hero in (monk(4), wearing(wizard())):
        dice = Deciding(falls.USE_SLOW_FALL)
        record, _ = falls.fall_record(OUTSIDE, hero, gm_cheating=False, dice=dice)  # type: ignore[arg-type]
        assert _facts(record)["damage"]["taken"] == 25 and dice.asked == []


def test_the_historical_c23_components_type_neither_protection() -> None:
    """The pinned C23 file records neither fall fact; C24 records both."""
    for part, family in ((SLOW, "fall_damage_reduction"), (RING, "slowed_descent")):
        old = _superseded_c23_index().component(*part)
        assert old is not None
        assert family not in {ef.fact.FAMILY.value for ef in old.facts}
        assert recorded(part, family).fact_key
