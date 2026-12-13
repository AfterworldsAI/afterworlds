"""CRD Issue 15d — Danger Sense (``classes.md``:270): *"You have Advantage
on Dexterity saving throws unless you have the Incapacitated condition."*

C21 types it as one Advantage on the holder's own Dexterity saves, applying
unless Incapacitated; every positive case reads the recorded, selected
release (checked equal to that shape below). The superseded C20 (its pinned
file) leaves the component prose: there a Barbarian 2+'s Dexterity save
refuses on it, and a story still bound to C20 is refused at the release.
Other typed shapes and the hold control are in-memory negatives, kept apart
in ``test_shape_negatives``."""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    Applicability,
    ApplicabilityKind,
    ConditionKind,
    RollActor,
    RollContext,
    RollSpec,
)
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
    DiceResult,
    RollProposal,
)
from afterworlds.pipeline.rpg import saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.saves import DANGER_SENSE
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_creature_attacks import _ref
from tests.pipeline.rpg.test_rage import (
    C20_PROJECTION,
    _barbarian,
    c20_index,
    selected_index,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature

SOURCE = f"{DANGER_SENSE}/danger_sense"
_DEX_ADVANTAGE = AdvantageFact(
    state=AdvantageState.ADVANTAGE,
    roll=RollSpec(
        actor=RollActor.SUBJECT,
        context=RollContext.SAVING_THROW,
        ability=AbilityScore.DEXTERITY,
    ),
)
_UNLESS_INCAPACITATED = Applicability(
    kind=ApplicabilityKind.CONDITION_STATE,
    condition=ConditionKind.INCAPACITATED,
    negated=True,
)


def _condition(
    kind: str, visibility: ConditionVisibility = ConditionVisibility.VISIBLE
) -> ConditionInstance:
    return ConditionInstance(
        instance_id=kind,
        condition=kind,  # type: ignore[arg-type]
        visibility=visibility,
    )


def _dex(character: TurnCharacter, **kw: Any) -> saves.PreparedSave:
    return saves.prepare(character, AbilityScore.DEXTERITY, 15, "test", **kw)


def _refused(character: TurnCharacter) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        _dex(character)
    return caught.value


# ---------------------------------------------------------------------------
# The save
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [2, 5, 20])
def test_a_barbarian_2_plus_has_advantage_on_dexterity_saves(level: int) -> None:
    prepared = _dex(_barbarian(level=level, index=selected_index()))
    assert prepared.advantage_sources == (SOURCE,)
    assert prepared.expression == "2d20kh1"
    assert f"feature:{DANGER_SENSE}" in prepared.authorities
    rolled = saves.roll(prepared, _rolls(4, 17))
    assert rolled.chosen == 17
    assert rolled.provenance()["advantage_sources"] == [SOURCE]


def test_a_barbarian_1_has_not_gained_it() -> None:
    prepared = _dex(_barbarian(level=1, index=selected_index()))
    assert prepared.advantage_sources == () and prepared.expression == "1d20"
    assert f"feature:{DANGER_SENSE}" not in prepared.authorities


@pytest.mark.parametrize(
    "ability",
    [a for a in AbilityScore if a is not AbilityScore.DEXTERITY],
)
def test_other_saves_are_untouched(ability: AbilityScore) -> None:
    prepared = saves.prepare(
        _barbarian(level=2, index=selected_index()), ability, 15, "test"
    )
    assert SOURCE not in prepared.advantage_sources
    assert f"feature:{DANGER_SENSE}" not in prepared.authorities


@pytest.mark.parametrize(
    "visibility", [ConditionVisibility.VISIBLE, ConditionVisibility.HIDDEN]
)
def test_incapacitated_has_no_advantage(visibility: ConditionVisibility) -> None:
    """A recorded Incapacitated suppresses it whoever can see the
    condition; the feature still governs the result, so its digest stays."""
    barbarian = _barbarian(
        level=2,
        index=selected_index(),
        conditions=(_condition("incapacitated", visibility),),
    )
    prepared = _dex(barbarian)
    assert prepared.advantage_sources == () and prepared.expression == "1d20"
    assert f"feature:{DANGER_SENSE}" in prepared.authorities


@pytest.mark.parametrize("kind", ["paralyzed", "stunned", "unconscious", "petrified"])
def test_a_condition_bringing_incapacitated_fails_without_advantage(kind: str) -> None:
    barbarian = _barbarian(
        level=2, index=selected_index(), conditions=(_condition(kind),)
    )
    prepared = _dex(barbarian)
    assert SOURCE not in prepared.advantage_sources
    assert prepared.automatic_failure
    dice = _rolls(20, 20)
    assert not saves.roll(prepared, dice).succeeded
    dice.roll.assert_not_called()


@pytest.mark.parametrize("kind", ["blinded", "deafened", "prone", "frightened"])
def test_other_conditions_keep_it(kind: str) -> None:
    """SRD 5.2.1 names only Incapacitated (not the earlier Blinded or
    Deafened exceptions)."""
    barbarian = _barbarian(
        level=2, index=selected_index(), conditions=(_condition(kind),)
    )
    assert SOURCE in _dex(barbarian).advantage_sources


def test_restrained_cancels_it_to_a_normal_roll() -> None:
    barbarian = _barbarian(
        level=2, index=selected_index(), conditions=(_condition("restrained"),)
    )
    prepared = _dex(barbarian)
    assert SOURCE in prepared.advantage_sources
    assert any(
        s.startswith("glossary.restrained/") for s in prepared.disadvantage_sources
    )
    assert prepared.expression == "1d20"


def test_it_and_rage_both_apply_while_raging() -> None:
    raging = _barbarian(level=3, index=selected_index(), raging=True)
    assert _dex(raging).advantage_sources == (SOURCE,)
    strength = saves.prepare(raging, AbilityScore.STRENGTH, 15, "test")
    assert SOURCE not in strength.advantage_sources
    assert strength.expression == "2d20kh1"


# ---------------------------------------------------------------------------
# Authority
# ---------------------------------------------------------------------------


def test_untyped_c20_still_refuses_on_it() -> None:
    refusal = _refused(_barbarian(level=2, index=c20_index()))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert DANGER_SENSE in refusal.detail


def test_the_selected_release_types_the_agreed_shape() -> None:
    found = selected_index().component(DANGER_SENSE, "danger_sense")
    assert found is not None
    assert [f.fact for f in found.facts] == [_DEX_ADVANTAGE]
    assert found.applies_when == _UNLESS_INCAPACITATED
    assert found.handling is ComponentHandling.MIXED


def test_an_override_on_the_feature_refuses() -> None:
    index = dataclasses.replace(selected_index(), overridden=frozenset({DANGER_SENSE}))
    refusal = _refused(_barbarian(level=2, index=index))
    assert refusal.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


# ---------------------------------------------------------------------------
# A monster's Dexterity save effect: the Elephant's Trample
# ---------------------------------------------------------------------------

ELEPHANT = "animals.elephant"


def _rolls(*d20s: int) -> MagicMock:
    dice = MagicMock()
    calls: list[str] = []
    dice.calls = calls

    def roll(expression: str) -> DiceResult:
        calls.append(expression)
        if "d20" in expression:
            raw = d20s[:2] if expression.startswith("2") else d20s[:1]
            keep = max if "kh" in expression else min
            return DiceResult(expression=expression, raw_rolls=raw, chosen=keep(raw))
        return DiceResult(expression=expression, raw_rolls=(5, 5), chosen=10)

    dice.roll.side_effect = roll
    return dice


def _trample(
    barbarian: TurnCharacter, dice: MagicMock
) -> tuple[dict[str, Any], TurnCreature]:
    elephant = _creature(ELEPHANT, hp=76)
    proposal = RollProposal(
        check_label="Trample",
        subsystem_tag="trample",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(elephant), entry="Trample", targets=(_ref(barbarian),)
        ),
    )
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        barbarian,
        None,
        dice,
        False,
        {("creature", str(elephant.subject_id)): elephant},
    )
    [target] = json.loads(record.modifiers_json)["targets"]
    return target, elephant


def test_a_prone_barbarian_2_saves_against_trample_with_advantage() -> None:
    barbarian = _barbarian(
        level=2, index=selected_index(), conditions=(_condition("prone"),)
    )
    dice = _rolls(3, 19)
    target, _ = _trample(barbarian, dice)
    save = target["save"]
    assert save["ability"] == "dexterity"
    assert save["advantage_sources"] == [SOURCE]
    assert save["raw_rolls"] == [3, 19] and save["outcome"] == "success"
    assert f"feature:{DANGER_SENSE}" in save["authorities"]
    assert [c for c in dice.calls if "d20" in c] == ["2d20kh1"]


def test_a_prone_and_incapacitated_barbarian_saves_against_trample_normally() -> None:
    barbarian = _barbarian(
        level=2,
        index=selected_index(),
        conditions=(_condition("prone"), _condition("incapacitated")),
    )
    dice = _rolls(3, 19)
    target, _ = _trample(barbarian, dice)
    assert target["save"]["advantage_sources"] == []
    assert target["save"]["outcome"] == "failure"
    assert [c for c in dice.calls if "d20" in c] == ["1d20"]


def test_trample_on_c20_refuses_a_barbarian_2_before_any_die() -> None:
    """A story still bound to the superseded C20 is refused at the release
    (its Danger Sense reader refuses too: ``test_untyped_c20…``)."""
    barbarian = _barbarian(
        level=2, index=c20_index(), conditions=(_condition("prone"),)
    )
    dice = _rolls(3, 19)
    with pytest.raises(AdjudicationRefusal) as caught:
        _trample(barbarian, dice)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"projection {C20_PROJECTION}" in caught.value.detail
    dice.roll.assert_not_called()
