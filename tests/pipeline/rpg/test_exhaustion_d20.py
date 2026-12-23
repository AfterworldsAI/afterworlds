"""CRD Issue 15d (#231 M1): Exhaustion's D20 Test reduction executes.

``rules-glossary.md``:778-782 — *"Each time you receive it, you gain 1
Exhaustion level"*; *"When you make a D20 Test, the roll is reduced by 2
times your Exhaustion level"*; *"Your Speed is reduced by ... 5 times your
Exhaustion level"*. Read from the typed ``glossary.exhaustion /
d20_tests_affected`` scaling fact: the reduction joins the total, the die's
natural face (critical hit, natural 1 and 20 on a death save) is unchanged.
A Troll missing a limb (Loathsome Limbs, trait-sourced Exhaustion) can act.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, ConditionKind
from afterworlds.models.dnd5e_state import ConditionInstance, GrantSource
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg import encounters, lifecycle, saves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import (
    EXHAUSTION_D20,
    d20_reduction,
    effective,
)
from afterworlds.pipeline.rpg.movement import MoverProfile, under_conditions
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_creature_attacks import _resolve as _creature_resolve
from tests.pipeline.rpg.test_creature_attacks import _subjects as _creatures
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _run,
)

TROLL = "monsters.troll.troll"


def _level(level: int, source: str | None = TROLL) -> ConditionInstance:
    """An Exhaustion instance: the Troll's own (Loathsome Limbs, trait-sourced,
    per the troll contract) or an external one (a hazard)."""
    return ConditionInstance(
        instance_id=str(uuid4()),
        condition=ConditionKind.EXHAUSTION,
        visibility=ConditionVisibility.VISIBLE,
        level=level,
        source=(
            GrantSource(record_key=source, component_key="traits")
            if source == TROLL
            else GrantSource(record_key=source) if source else None
        ),
    )


def _with(subject: Any, *conditions: ConditionInstance) -> Any:
    state = subject.stored.state.model_copy(update={"conditions": conditions})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _troll(*conditions: ConditionInstance) -> TurnCreature:
    return _with(_creature(template=TROLL, hp=94), *conditions)  # type: ignore[no-any-return]


def _reduction(subject: Any) -> int:
    return d20_reduction(effective(subject, subject.index), subject.index)


# -- the typed reduction --------------------------------------------------


def test_unexhausted_is_zero_and_each_level_takes_two() -> None:
    assert _reduction(_troll()) == 0
    assert _reduction(_troll(_level(1))) == -2
    assert _reduction(_troll(_level(3))) == -6


def test_held_and_external_levels_are_cumulative() -> None:
    """A limb's level and a hazard's (``glossary.dehydration``) add up."""
    both = _troll(_level(1), _level(2, "glossary.dehydration"))
    assert _reduction(both) == -6


def test_level_six_is_death_and_refuses() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _reduction(_troll(_level(1), _level(5, "glossary.dehydration")))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_an_untyped_reduction_refuses_rather_than_being_ignored() -> None:
    """Controlled negative: without the typed component the reduction is not
    silently 0 for an exhausted subject."""
    troll = _troll(_level(1))
    index = troll.index
    assert index is not None
    record, component = EXHAUSTION_D20.split("/")
    held = index.records[record]
    stripped = dataclasses.replace(
        held,
        components=tuple(c for c in held.components if c.semantic_key != component),
    )
    bare = dataclasses.replace(index, records={**index.records, record: stripped})
    with pytest.raises(AdjudicationRefusal) as caught:
        d20_reduction(effective(troll, bare), bare)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert d20_reduction(effective(_troll(), bare), bare) == 0  # unexhausted


# -- a Troll missing a limb acts --------------------------------------------


def _rend(troll: TurnCreature, face: int) -> Any:
    wizard = _attacker(size="medium")
    proposal = _bite(troll, wizard, entry="Rend", target_within_5_feet=True)
    return _creature_resolve(
        proposal, wizard, _creatures(troll), _dice((face,), (3, 3))
    )


def test_an_exhausted_troll_attacks_with_its_roll_reduced() -> None:
    plain, limb = _rend(_troll(), 10), _rend(_troll(_level(1)), 10)
    assert limb.total == plain.total - 2
    provenance = json.loads(limb.modifiers_json)
    assert provenance["exhaustion"] == -2
    assert "exhaustion" not in json.loads(plain.modifiers_json)
    # The same face hits unexhausted and misses exhausted at that AC.
    ac = provenance["target_ac"]
    face = ac - plain.total + 10  # the face whose plain total meets the AC
    assert _rend(_troll(), face).outcome == "success"
    assert _rend(_troll(_level(1)), face).outcome == "failure"


def test_the_natural_face_is_unchanged() -> None:
    """A natural 20 still crits and a natural 1 still misses."""
    assert _rend(_troll(_level(2)), 20).outcome == "critical_success"
    assert _rend(_troll(_level(2)), 1).outcome == "failure"


def test_an_exhausted_troll_saves_with_its_roll_reduced() -> None:
    plain = saves.prepare(_troll(), AbilityScore.CONSTITUTION, 15, "x")
    tired = saves.prepare(_troll(_level(1)), AbilityScore.CONSTITUTION, 15, "x")
    assert tired.breakdown["exhaustion"] == -2
    assert tired.modifier == plain.modifier - 2


def _initiative(troll: TurnCreature) -> encounters.InitiativeGroup:
    ref = SubjectRef(kind="creature", subject_id=troll.subject_id)
    return encounters._creature((ref,), troll, False)  # noqa: SLF001


def test_an_exhausted_troll_rolls_initiative_apart_and_lower() -> None:
    plain, tired = _initiative(_troll()), _initiative(_troll(_level(1)))
    assert tired.modifier == plain.modifier - 2
    assert tired.breakdown["exhaustion"] == -2
    # It never shares the unexhausted Trolls' roll.
    assert not encounters._identical(plain, tired)  # noqa: SLF001
    assert encounters._identical(plain, _initiative(_troll()))  # noqa: SLF001


def test_speed_counts_held_and_external_levels() -> None:
    base = MoverProfile(token_id="troll", walk_ft=30, strength=18)
    moved = under_conditions(base, _troll(_level(1), _level(2, "glossary.dehydration")))
    assert moved is not None and moved.walk_ft == 15


# -- characters: attack, attack against, death save ------------------------


def test_an_exhausted_character_attacks_with_its_roll_reduced() -> None:
    wolf = _creature()
    plain = _run(_attacker(CLUB), wolf, _proposal(wolf), _dice((11,), (3,)))
    tired_attacker = _attacker(CLUB, conditions=(_level(1, "glossary.dehydration"),))
    tired = _run(tired_attacker, wolf, _proposal(wolf), _dice((11,), (3,)))
    assert json.loads(tired.modifiers_json)["breakdown"]["exhaustion"] == -2
    assert (plain.total, tired.total) == (12, 10)
    assert (plain.outcome, tired.outcome) == ("success", "failure")  # wolf AC 12
    crit = _run(tired_attacker, wolf, _proposal(wolf), _dice((20,), (1, 1)))
    assert crit.outcome == "critical_success"


def test_a_targets_exhaustion_leaves_the_attack_roll_alone() -> None:
    """Formerly an over-refusal: attacking a Troll missing a limb."""
    whole = _troll()
    plain = _run(_attacker(CLUB), whole, _proposal(whole), _dice((19,), (3,)))
    limb = _troll(_level(1))
    record = _run(_attacker(CLUB), limb, _proposal(limb), _dice((19,), (3,)))
    # A hit, so the exhausted target's damage path runs too.
    assert (plain.outcome, record.outcome) == ("success", "success")
    assert record.total == plain.total
    assert [e.target for e in record.sheet_effects] == [
        e.target for e in plain.sheet_effects
    ]
    assert "exhaustion" not in json.loads(record.modifiers_json)["breakdown"]


def _dying(*extra: ConditionInstance) -> Any:
    wizard = _attacker()
    state = wizard.stored.state
    assert state.hit_points is not None
    down = ConditionInstance(
        instance_id="down",
        condition=ConditionKind.UNCONSCIOUS,
        visibility=ConditionVisibility.VISIBLE,
    )
    return _with(
        dataclasses.replace(
            wizard,
            stored=dataclasses.replace(
                wizard.stored,
                state=state.model_copy(
                    update={
                        "hit_points": state.hit_points.model_copy(update={"current": 0})
                    }
                ),
            ),
        ),
        down,
        *extra,
    )


def test_a_death_save_is_reduced_but_its_naturals_stand() -> None:
    plain = lifecycle.roll(lifecycle.prepare(_dying()), _dice((10,)))
    prepared = lifecycle.prepare(_dying(_level(1, "glossary.dehydration")))
    tired = lifecycle.roll(prepared, _dice((10,)))
    assert (plain.outcome, plain.total) == ("success", 10)
    assert (tired.chosen, tired.total) == (10, 8)
    assert tired.outcome == "failure"
    assert json.loads(tired.provenance_json())["exhaustion"] == -2
    regained = lifecycle.roll(prepared, _dice((20,)))
    assert regained.outcome == "regained_hit_points"
