"""#231 M2 (species lane, AC3): the species save traits on the selected
release (C29), through ``saves.prepare`` and the end-of-turn repeated save.

* Gnomish Cunning (``character-origins.md``:245): C29 types three plain save
  ``advantage`` facts, Intelligence, Wisdom and Charisma; each executes on
  its own ability only.
* Fey Ancestry (:229) and Brave (:287): ``condition_save_advantage`` on a
  save to avoid *or end* Charmed / Frightened. The end is the repeated save
  (:func:`.riders.repeat_saves`), which prepares through the same path.

Controls: other abilities and conditions get none; another species gets
none; untyped, or typed in another shape, each refuses by name before any
die. Delivered Turns: ``tests/pipeline/orchestrator/test_m2_species_turns``.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    ConditionKind,
)
from afterworlds.models.dnd5e_state import ConditionInstance, RepeatSave
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import riders, saves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.c28_pending import without_families
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character

GNOME = "character_origins.gnome/gnomish_cunning"
FEY = "character_origins.elf/fey_ancestry"
BRAVE = "character_origins.halfling/brave"
MENTAL = (AbilityScore.INTELLIGENCE, AbilityScore.WISDOM, AbilityScore.CHARISMA)
PHYSICAL = (AbilityScore.STRENGTH, AbilityScore.DEXTERITY, AbilityScore.CONSTITUTION)


def _hero(species: str, **state: Any) -> TurnCharacter:
    made = _character({"cls": "classes.wizard", "level": 3, "species": species})
    if not state:
        return made
    changed = made.stored.state.model_copy(update=state)
    return dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=changed)
    )


def _refused(subject: TurnCharacter, ability: AbilityScore, *imposes: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(subject, ability, 12, "test", frozenset(imposes))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    return caught.value.detail


def _reshaped(subject: TurnCharacter, **change: Any) -> TurnCharacter:
    """*subject* on an index whose Gnomish Cunning facts carry *change*."""
    index = subject.index
    assert index is not None
    record = index.records["character_origins.gnome"]
    components = tuple(
        (
            dataclasses.replace(
                c,
                facts=tuple(
                    dataclasses.replace(ef, fact=dataclasses.replace(ef.fact, **change))
                    for ef in c.facts
                ),
            )
            if c.semantic_key == "gnomish_cunning"
            else c
        )
        for c in record.components
    )
    changed = dataclasses.replace(
        index,
        records={
            **index.records,
            "character_origins.gnome": dataclasses.replace(
                record, components=components
            ),
        },
    )
    return dataclasses.replace(subject, index=changed)


# -- Gnomish Cunning -----------------------------------------------------------


@pytest.mark.parametrize("ability", MENTAL)
def test_gnomish_cunning_gives_advantage_on_its_three_saves(
    ability: AbilityScore,
) -> None:
    gnome = _hero("gnome")
    plain = saves.prepare(_hero("human"), ability, 12, "x")
    aided = saves.prepare(gnome, ability, 12, "x")
    assert aided.advantage_sources == (GNOME,) and aided.expression == "2d20kh1"
    assert "source:character_origins.gnome" in aided.authorities
    assert GNOME not in plain.advantage_sources  # another species: none


@pytest.mark.parametrize("ability", PHYSICAL)
def test_gnomish_cunning_gives_nothing_on_other_saves(ability: AbilityScore) -> None:
    prepared = saves.prepare(_hero("gnome"), ability, 12, "x")
    assert GNOME not in prepared.advantage_sources
    assert "source:character_origins.gnome" not in prepared.authorities


def test_untyped_gnomish_cunning_refuses_its_saves_by_name() -> None:
    gnome = _hero("gnome")
    assert gnome.index is not None
    untyped = dataclasses.replace(
        gnome, index=without_families(gnome.index, "advantage")
    )
    assert GNOME in _refused(untyped, AbilityScore.WISDOM)
    assert saves.prepare(untyped, AbilityScore.DEXTERITY, 12, "x").expression == "1d20"


@pytest.mark.parametrize(
    "change",
    [{"use_limit": 1}, {"to_end_condition": ConditionKind.GRAPPLED}],
    ids=["a-use-limit", "a-condition-to-end"],
)
def test_a_save_advantage_typed_in_another_shape_stays_held(
    change: dict[str, Any],
) -> None:
    # Construction guard: the shape is the fact's own, not invented here.
    assert {f.name for f in dataclasses.fields(AdvantageFact)} >= set(change)
    held = _reshaped(_hero("gnome"), **change)
    assert GNOME in _refused(held, AbilityScore.CHARISMA)


# -- Fey Ancestry and Brave: to avoid, and to end ----------------------------


@pytest.mark.parametrize(
    ("species", "trait", "condition", "other"),
    [
        ("elf", FEY, ConditionKind.CHARMED, ConditionKind.FRIGHTENED),
        ("halfling", BRAVE, ConditionKind.FRIGHTENED, ConditionKind.CHARMED),
    ],
)
def test_a_condition_trait_aids_only_its_own_condition(
    species: str, trait: str, condition: ConditionKind, other: ConditionKind
) -> None:
    hero = _hero(species)
    aided = saves.prepare(hero, AbilityScore.WISDOM, 12, "x", frozenset({condition}))
    assert trait in aided.advantage_sources and aided.expression == "2d20kh1"
    for imposes in (frozenset({other}), frozenset()):
        prepared = saves.prepare(hero, AbilityScore.WISDOM, 12, "x", imposes)
        assert trait not in prepared.advantage_sources
    human = saves.prepare(
        _hero("human"), AbilityScore.WISDOM, 12, "x", frozenset({condition})
    )
    assert trait not in human.advantage_sources


def test_untyped_brave_refuses_by_name_only_against_frightened() -> None:
    halfling = _hero("halfling")
    assert halfling.index is not None
    untyped = dataclasses.replace(
        halfling,
        index=without_families(halfling.index, "condition_save_advantage"),
    )
    assert BRAVE in _refused(untyped, AbilityScore.WISDOM, ConditionKind.FRIGHTENED)
    charmed = frozenset({ConditionKind.CHARMED})
    assert saves.prepare(untyped, AbilityScore.WISDOM, 12, "x", charmed).modifier >= 0


def _repeating(condition: ConditionKind) -> ConditionInstance:
    return ConditionInstance(
        instance_id="held",
        condition=condition,
        visibility=ConditionVisibility.VISIBLE,
        repeat_save=RepeatSave(ability=AbilityScore.WISDOM, dc=13),
    )


def _dice(*faces: int) -> MagicMock:
    dice = MagicMock()
    dice.roll.side_effect = lambda expression: DiceResult(
        expression=expression, raw_rolls=faces, chosen=max(faces)
    )
    return dice


@pytest.mark.parametrize(
    ("species", "trait", "condition"),
    [
        ("elf", FEY, ConditionKind.CHARMED),
        ("halfling", BRAVE, ConditionKind.FRIGHTENED),
        ("human", None, ConditionKind.CHARMED),
        ("elf", None, ConditionKind.FRIGHTENED),
    ],
)
def test_the_save_to_end_the_condition_has_the_traits_advantage(
    species: str, trait: str | None, condition: ConditionKind
) -> None:
    """At the end of the holder's turn its repeated save to end the condition
    reads the same trait: the record names it and two dice are rolled; a
    success ends that instance."""
    hero = _hero(species, conditions=(_repeating(condition),))
    riders.check_repeat_saves(hero, (), "end")  # nothing held before the die
    dice = _dice(4, 18)
    effects, [record] = riders.repeat_saves(hero, dice)
    save = record["save"]
    assert isinstance(save, dict)
    if trait is None:
        assert save["advantage_sources"] == []
        dice.roll.assert_called_once_with("1d20")
    else:
        assert save["advantage_sources"] == [trait]
        dice.roll.assert_called_once_with("2d20kh1")
    assert record["result"] == "ended" and effects[0].operation == "clear_condition"
