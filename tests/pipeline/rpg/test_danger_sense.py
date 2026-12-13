"""CRD Issue 15d — Danger Sense (``classes.md``:270): *"You have Advantage
on Dexterity saving throws unless you have the Incapacitated condition."*

The selected C20 leaves the component prose, so a Barbarian 2+'s Dexterity
save still refuses on it. C21 (afterworlds-8e's contract; not yet recorded)
types it as one Advantage on the holder's own Dexterity saves, applying
unless Incapacitated. Temporary: :func:`c21_variant` injects that shape in
memory until C21 is recorded and selected, then this module reads it."""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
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
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_creature_attacks import _ref
from tests.pipeline.rpg.test_rage import _barbarian, selected_index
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


def _typed(
    facts: tuple[Any, ...] = (_DEX_ADVANTAGE,),
    applies_when: Applicability | None = _UNLESS_INCAPACITATED,
) -> AuthorityIndex:
    index = selected_index()
    record = index.records[DANGER_SENSE]
    records = dict(index.records)
    records[DANGER_SENSE] = dataclasses.replace(
        record,
        components=tuple(
            (
                dataclasses.replace(
                    c,
                    handling=ComponentHandling.MIXED,
                    applies_when=applies_when,
                    facts=tuple(
                        EffectiveFact(fact_key=f"c21-variant:danger_sense:{i}", fact=f)
                        for i, f in enumerate(facts)
                    ),
                )
                if c.semantic_key == "danger_sense"
                else c
            )
            for c in record.components
        ),
    )
    return dataclasses.replace(index, records=records)


@lru_cache(maxsize=1)
def c21_variant() -> AuthorityIndex:
    """The selected release with C21's Danger Sense typed, in memory."""
    return _typed()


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
    prepared = _dex(_barbarian(level=level, index=c21_variant()))
    assert prepared.advantage_sources == (SOURCE,)
    assert prepared.expression == "2d20kh1"
    assert f"feature:{DANGER_SENSE}" in prepared.authorities
    rolled = saves.roll(prepared, _rolls(4, 17))
    assert rolled.chosen == 17
    assert rolled.provenance()["advantage_sources"] == [SOURCE]


def test_a_barbarian_1_has_not_gained_it() -> None:
    prepared = _dex(_barbarian(level=1, index=c21_variant()))
    assert prepared.advantage_sources == () and prepared.expression == "1d20"
    assert f"feature:{DANGER_SENSE}" not in prepared.authorities


@pytest.mark.parametrize(
    "ability",
    [a for a in AbilityScore if a is not AbilityScore.DEXTERITY],
)
def test_other_saves_are_untouched(ability: AbilityScore) -> None:
    prepared = saves.prepare(
        _barbarian(level=2, index=c21_variant()), ability, 15, "test"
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
        index=c21_variant(),
        conditions=(_condition("incapacitated", visibility),),
    )
    prepared = _dex(barbarian)
    assert prepared.advantage_sources == () and prepared.expression == "1d20"
    assert f"feature:{DANGER_SENSE}" in prepared.authorities


@pytest.mark.parametrize("kind", ["paralyzed", "stunned", "unconscious", "petrified"])
def test_a_condition_bringing_incapacitated_fails_without_advantage(kind: str) -> None:
    barbarian = _barbarian(level=2, index=c21_variant(), conditions=(_condition(kind),))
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
    barbarian = _barbarian(level=2, index=c21_variant(), conditions=(_condition(kind),))
    assert SOURCE in _dex(barbarian).advantage_sources


def test_restrained_cancels_it_to_a_normal_roll() -> None:
    barbarian = _barbarian(
        level=2, index=c21_variant(), conditions=(_condition("restrained"),)
    )
    prepared = _dex(barbarian)
    assert SOURCE in prepared.advantage_sources
    assert any(
        s.startswith("glossary.restrained/") for s in prepared.disadvantage_sources
    )
    assert prepared.expression == "1d20"


def test_it_and_rage_both_apply_while_raging() -> None:
    raging = _barbarian(level=3, index=c21_variant(), raging=True)
    assert _dex(raging).advantage_sources == (SOURCE,)
    strength = saves.prepare(raging, AbilityScore.STRENGTH, 15, "test")
    assert SOURCE not in strength.advantage_sources
    assert strength.expression == "2d20kh1"


# ---------------------------------------------------------------------------
# Authority
# ---------------------------------------------------------------------------


def test_untyped_c20_still_refuses_on_it() -> None:
    refusal = _refused(_barbarian(level=2, index=selected_index()))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert DANGER_SENSE in refusal.detail


@pytest.mark.parametrize(
    ("facts", "applies_when"),
    [
        ((_DEX_ADVANTAGE,), None),  # unconditional: a stronger rule
        (
            (dataclasses.replace(_DEX_ADVANTAGE, state=AdvantageState.DISADVANTAGE),),
            _UNLESS_INCAPACITATED,
        ),
        (
            (
                dataclasses.replace(
                    _DEX_ADVANTAGE,
                    roll=dataclasses.replace(
                        _DEX_ADVANTAGE.roll, ability=AbilityScore.STRENGTH
                    ),
                ),
            ),
            _UNLESS_INCAPACITATED,
        ),
        ((_DEX_ADVANTAGE, _DEX_ADVANTAGE), _UNLESS_INCAPACITATED),
        (
            (_DEX_ADVANTAGE,),
            dataclasses.replace(_UNLESS_INCAPACITATED, negated=False),
        ),
    ],
)
def test_another_typed_shape_refuses(
    facts: tuple[Any, ...], applies_when: Applicability | None
) -> None:
    refusal = _refused(_barbarian(level=2, index=_typed(facts, applies_when)))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "shape" in refusal.detail


def test_an_override_on_the_feature_refuses() -> None:
    index = dataclasses.replace(c21_variant(), overridden=frozenset({DANGER_SENSE}))
    refusal = _refused(_barbarian(level=2, index=index))
    assert refusal.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_the_hold_is_what_stops_a_plain_roll_on_c20(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: with Danger Sense dropped from the held
    contributors, an untyped binding would roll a plain d20 the source
    says has Advantage. The hold is what stops that wrong answer."""
    monkeypatch.delitem(saves.SAVE_CONTRIBUTORS, DANGER_SENSE)
    prepared = _dex(_barbarian(level=2, index=selected_index()))
    assert prepared.expression == "1d20"  # the wrong answer the hold prevents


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
        level=2, index=c21_variant(), conditions=(_condition("prone"),)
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
        index=c21_variant(),
        conditions=(_condition("prone"), _condition("incapacitated")),
    )
    dice = _rolls(3, 19)
    target, _ = _trample(barbarian, dice)
    assert target["save"]["advantage_sources"] == []
    assert target["save"]["outcome"] == "failure"
    assert [c for c in dice.calls if "d20" in c] == ["1d20"]


def test_trample_on_c20_refuses_a_barbarian_2_before_any_die() -> None:
    barbarian = _barbarian(
        level=2, index=selected_index(), conditions=(_condition("prone"),)
    )
    dice = _rolls(3, 19)
    with pytest.raises(AdjudicationRefusal) as caught:
        _trample(barbarian, dice)
    assert DANGER_SENSE in caught.value.detail
    dice.roll.assert_not_called()
