"""One Grapple per Hand for a creature grappler — CRD Issue 15d (#231 M2).

rules-glossary.md:840: a part holds one creature and can't target another
until that grapple ends. The part count is the stat block's (*"from one of
two claws"*) or, unprinted, the GameMaster's; never an assumed two hands."""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import ConditionInstance, GraspingPart
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import CreatureAttackSelection
from afterworlds.pipeline.rpg import grasp
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.services.dnd5e_state.turn import TurnCreature, with_effects
from tests.pipeline.rpg.test_creature_attacks import (
    _bite,
    _medium_wizard,
    _refused,
    _resolve,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice

BUGBEAR = "monsters.bugbears.bugbear_warrior"


def _grab(bugbear: TurnCreature, target: TurnCreature, **facts: Any) -> Any:
    return _bite(bugbear, target, entry="Grab", target_within_5_feet=True, **facts)


def _held_by(bugbear: TurnCreature, target: TurnCreature, part: int) -> TurnCreature:
    """*target* after the Bugbear's Grab hits it with hand *part* of two."""
    record = _resolve(
        _grab(bugbear, target, grasp_parts=2, grasp_part=part),
        _medium_wizard(),
        _subjects(bugbear, target),
        _dice((19,), (1,)),
    )
    [value] = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_condition"
    ]
    assert value["grasping_part"] == {"entry": "Grab", "part": part, "of": 2}
    return with_effects(target, list(record.sheet_effects))


def test_each_hand_the_gamemaster_names_holds_one_creature() -> None:
    bugbear = _creature(BUGBEAR, hp=40)
    first, second = _creature(hp=40), _creature(hp=40)
    first = _held_by(bugbear, first, 1)
    everyone = _subjects(bugbear, first, second)
    wizard = _medium_wizard()
    # The holding hand can't target another creature (:840) ...
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        _grab(bugbear, second, grasp_parts=2, grasp_part=1),
        wizard,
        everyone,
    )
    assert "already grapples another creature" in refusal.detail
    # ... but it can attack the creature it holds, and the other hand is free.
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    adapter = D20RulesSystemAdapter()
    adapter.require_supported(
        _grab(bugbear, first, grasp_parts=2, grasp_part=1), wizard, everyone
    )
    adapter.require_supported(
        _grab(bugbear, second, grasp_parts=2, grasp_part=2), wizard, everyone
    )
    # The count stated with the standing grapple can't change under it.
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        _grab(bugbear, second, grasp_parts=3, grasp_part=3),
        wizard,
        everyone,
    )
    assert "was stated to grapple with 2 part(s)" in refusal.detail


def test_a_second_part_may_hold_the_same_creature() -> None:
    """:840 bars a holding part from targeting *another* creature; a free
    hand may grapple the one already held (two instances, each escaped on
    its own, test_grapple)."""
    bugbear, wolf = _creature(BUGBEAR, hp=40), _creature(hp=40)
    wolf = _held_by(bugbear, wolf, 1)
    record = _resolve(
        _grab(bugbear, wolf, grasp_parts=2, grasp_part=2),
        _medium_wizard(),
        _subjects(bugbear, wolf),
        _dice((19,), (1,)),
    )
    [value] = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_condition"
    ]
    assert value["grasping_part"] == {"entry": "Grab", "part": 2, "of": 2}


def test_a_part_is_free_again_once_its_grapple_ends() -> None:
    bugbear = _creature(BUGBEAR, hp=40)
    first, second = _creature(hp=40), _creature(hp=40)
    first = _held_by(bugbear, first, 1)
    [held] = [c for c in first.stored.state.conditions or () if c.grasping_part]
    from afterworlds.models.rpg import SheetEffect

    first = with_effects(
        first,
        [
            SheetEffect(
                target="condition",
                operation="clear_condition",
                value_json=json.dumps({"instance_id": held.instance_id}),
                subject_kind="creature",
                subject_id=first.subject_id,
            )
        ],
    )
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    D20RulesSystemAdapter().require_supported(
        _grab(bugbear, second, grasp_parts=2, grasp_part=1),
        _medium_wizard(),
        _subjects(bugbear, first, second),
    )


@pytest.mark.parametrize(
    ("facts", "kind", "says"),
    [
        ({}, RefusalKind.MISSING_STATE, "the GameMaster states it (grasp_parts)"),
        ({"grasp_parts": 2}, RefusalKind.MISSING_STATE, "isn't stated (grasp_part)"),
        (
            {"grasp_parts": 2, "grasp_part": 3},
            RefusalKind.INVALID_SELECTION,
            "part 3 isn't one",
        ),
    ],
)
def test_an_unprinted_anatomy_is_the_gamemasters_to_state(
    facts: dict[str, int], kind: RefusalKind, says: str
) -> None:
    bugbear, wolf = _creature(BUGBEAR, hp=40), _creature(hp=40)
    refusal = _refused(
        kind, _grab(bugbear, wolf, **facts), _medium_wizard(), _subjects(bugbear, wolf)
    )
    assert says in refusal.detail


def test_one_stated_part_needs_no_number() -> None:
    bugbear, wolf = _creature(BUGBEAR, hp=40), _creature(hp=40)
    record = _resolve(
        _grab(bugbear, wolf, grasp_parts=1),
        _medium_wizard(),
        _subjects(bugbear, wolf),
        _dice((19,), (1,)),
    )
    [value] = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_condition"
    ]
    assert value["grasping_part"] == {"entry": "Grab", "part": 1, "of": 1}


def test_an_entry_that_doesnt_grapple_names_no_part() -> None:
    wolf, other = _creature(hp=40), _creature(hp=40)
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        _bite(wolf, other, grasp_part=1),
        _medium_wizard(),
        _subjects(wolf, other),
    )
    assert "doesn't grapple" in refusal.detail


def test_a_grapple_whose_part_isnt_recorded_refuses_another_target() -> None:
    bugbear, first, second = (
        _creature(BUGBEAR, hp=40),
        _creature(hp=40),
        _creature(hp=40),
    )
    old = ConditionInstance(
        instance_id="old",
        condition="grappled",  # type: ignore[arg-type]
        visibility=ConditionVisibility.VISIBLE,
        referent=reference(bugbear),
        escape_dc=12,
    )
    import dataclasses

    state = first.stored.state.model_copy(update={"conditions": (old,)})
    first = dataclasses.replace(
        first, stored=dataclasses.replace(first.stored, state=state)
    )
    refusal = _refused(
        RefusalKind.MISSING_STATE,
        _grab(bugbear, second, grasp_parts=2, grasp_part=2),
        _medium_wizard(),
        _subjects(bugbear, first, second),
    )
    assert "isn't recorded" in refusal.detail


@pytest.mark.parametrize(
    ("template", "entry", "count"),
    [
        ("animals.giant_crab", "Claw", 2),  # "from one of two claws"
        ("monsters.aboleth.aboleth", "Tentacle", 4),  # "one of four tentacles"
        ("monsters.kraken.kraken", "Tentacle", 10),  # "one of ten tentacles"
        ("monsters.barbed_devil.barbed_devil", "Claws", 1),  # "from both claws"
        ("animals.giant_octopus", "Tentacles", 1),  # "from all eight tentacles"
    ],
)
def test_a_printed_count_is_read_from_the_stat_block(
    template: str, entry: str, count: int
) -> None:
    """The recorded typed appendages; these entries themselves are still
    outside the executable roster, so their attacks refuse in play."""
    creature, wolf = _creature(template, hp=200), _creature(hp=40)
    sel: CreatureAttackSelection = _bite(creature, wolf, entry=entry).creature_attack  # type: ignore[assignment]
    assert grasp.parts(creature, sel) == count
    if count > 1:
        with pytest.raises(AdjudicationRefusal, match="prints 2|prints 4|prints 10"):
            grasp.parts(creature, sel.model_copy(update={"grasp_parts": count + 1}))
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _bite(creature, wolf, entry=entry, target_within_5_feet=False),
        _medium_wizard(),
        _subjects(creature, wolf),
    )
    assert "prints mechanics not executed here" in refusal.detail


def test_an_unprinted_part_count_on_a_typed_grapple_is_the_gamemasters() -> None:
    croc, wolf = _creature("animals.crocodile", hp=40), _creature(hp=40)
    sel: CreatureAttackSelection = _bite(croc, wolf).creature_attack  # type: ignore[assignment]
    with pytest.raises(AdjudicationRefusal, match=r"grasp_parts"):
        grasp.parts(croc, sel)
    assert grasp.parts(croc, sel.model_copy(update={"grasp_parts": 1})) == 1


def test_the_part_is_recorded_on_grappled_only() -> None:
    with pytest.raises(ValueError, match="Grappled only"):
        ConditionInstance(
            instance_id="p",
            condition="prone",  # type: ignore[arg-type]
            visibility=ConditionVisibility.VISIBLE,
            grasping_part=GraspingPart(entry="Grab", part=1, of=2),
        )
    with pytest.raises(ValueError, match="one of its entry's parts"):
        GraspingPart(entry="Grab", part=3, of=2)
