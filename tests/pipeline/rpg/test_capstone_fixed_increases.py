"""#231 M1: the class capstones' fixed ability increases (CRD Issue 15d).

Primal Champion (``classes.md``:347, Barbarian 20): "Your Strength and
Constitution scores increase by 4, to a maximum of 25." Body and Mind
(:5181, Monk 20): "Your Dexterity and Wisdom scores increase by 4, to a
maximum of 25." Stored scores are base scores, and the selected C25 types
neither increase, so before this guard a holder's score read 4 low with no
refusal: Initiative, checks, saves, attacks, Armor Class and the Hit Point
maximum's Constitution. Each affected read now refuses by name; every other
ability, and the same class at 19, reads as before.
"""

from __future__ import annotations

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
)
from afterworlds.pipeline.rpg import checks, grants, sheet_legality
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from tests.pipeline.rpg.test_bounded_checks import _op
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

S, D, C, W = (
    AbilityScore.STRENGTH,
    AbilityScore.DEXTERITY,
    AbilityScore.CONSTITUTION,
    AbilityScore.WISDOM,
)
#: class, subclass, Hit Die, capstone, the abilities it increases.
CAPSTONES = [
    pytest.param(
        "classes.barbarian",
        "classes.barbarian.path_of_the_berserker",
        DieSize.D12,
        "classes.barbarian.primal_champion",
        (S, C),
        id="primal-champion",
    ),
    pytest.param(
        "classes.monk",
        "classes.monk.warrior_of_the_open_hand",
        DieSize.D8,
        "classes.monk.body_and_mind",
        (D, W),
        id="body-and-mind",
    ),
]


def _sheet(cls: str, sub: str, die: DieSize, level: int) -> Dnd5eCharacterState:
    """A legal sheet with its Hit Points recorded as fixed gains."""
    state = legal_character(selected_index(), cls, level, subclass=sub, hit_die=die)
    gains = (HitPointGain(method="level_1"),) + (HitPointGain(method="fixed"),) * (
        level - 1
    )
    return state.model_copy(update={"hit_point_gains": gains})


def _read(state: Dnd5eCharacterState, ability: AbilityScore) -> int:
    return grants.ability_score(selected_index(), state, ability)[0]


def _total(state: Dnd5eCharacterState, ability: AbilityScore) -> int:
    """The base score plus its recorded increases (the builders' Sage)."""
    return getattr(state.ability_scores, ability.value) + sum(
        a.amount for a in state.ability_adjustments or () if a.ability is ability
    )


@pytest.mark.parametrize(("cls", "sub", "die", "capstone", "reaches"), CAPSTONES)
def test_the_selected_release_types_no_capstone_increase(
    cls: str, sub: str, die: DieSize, capstone: str, reaches: tuple[AbilityScore, ...]
) -> None:
    """The premise: an increase the sheet could record has nothing to cite."""
    record = selected_index().record(capstone)
    assert record is not None
    assert [f for c in record.components for f in c.facts] == []


@pytest.mark.parametrize(("cls", "sub", "die", "capstone", "reaches"), CAPSTONES)
def test_a_level_20_holders_increased_scores_refuse_by_name(
    cls: str, sub: str, die: DieSize, capstone: str, reaches: tuple[AbilityScore, ...]
) -> None:
    twenty = _sheet(cls, sub, die, 20)
    for ability in reaches:
        with pytest.raises(AdjudicationRefusal) as caught:
            _read(twenty, ability)
        assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
        assert capstone in caught.value.detail
        assert ability.value in caught.value.detail
    # Not a global refusal: the other four abilities read their recorded
    # total (base plus the Sage's increase).
    for ability in set(AbilityScore) - set(reaches):
        assert _read(twenty, ability) == _total(twenty, ability)


@pytest.mark.parametrize(("cls", "sub", "die", "capstone", "reaches"), CAPSTONES)
def test_at_level_19_the_same_scores_read(
    cls: str, sub: str, die: DieSize, capstone: str, reaches: tuple[AbilityScore, ...]
) -> None:
    nineteen = _sheet(cls, sub, die, 19)
    for ability in reaches:
        assert _read(nineteen, ability) == _total(nineteen, ability)


@pytest.mark.parametrize(("cls", "sub", "die", "capstone", "reaches"), CAPSTONES)
def test_a_recorded_increase_still_refuses_on_its_untyped_source(
    cls: str, sub: str, die: DieSize, capstone: str, reaches: tuple[AbilityScore, ...]
) -> None:
    """Recording the +4 does not make it readable: the source types none."""
    twenty = _sheet(cls, sub, die, 20)
    recorded = twenty.model_copy(
        update={
            "ability_adjustments": (
                *(twenty.ability_adjustments or ()),
                *(
                    AbilityAdjustment(
                        ability=a,
                        amount=4,
                        maximum=25,
                        source=GrantSource(
                            record_key=capstone,
                            component_key=capstone.rsplit(".", 1)[1],
                        ),
                    )
                    for a in reaches
                ),
            )
        }
    )
    for ability in reaches:
        with pytest.raises(AdjudicationRefusal) as caught:
            _read(recorded, ability)
        assert capstone in caught.value.detail


@pytest.mark.parametrize(("cls", "sub", "die", "capstone", "reaches"), CAPSTONES)
def test_bypassing_the_guard_shows_the_silent_base_score(
    monkeypatch: pytest.MonkeyPatch,
    cls: str,
    sub: str,
    die: DieSize,
    capstone: str,
    reaches: tuple[AbilityScore, ...],
) -> None:
    """Negative control: without the guard each score silently reads its
    recorded total (8 to 15 here; the Sage's +1 Wisdom included), not the
    source's + 4 (cap 25)."""
    monkeypatch.setattr(grants, "FIXED_INCREASES", {})
    twenty = _sheet(cls, sub, die, 20)
    for ability in reaches:
        assert _read(twenty, ability) == _total(twenty, ability)


# -- Production consumers -----------------------------------------------------


def test_a_monk_20s_initiative_refuses_before_any_die_and_a_strength_check_rolls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Before the guard this Initiative prepared ``1d20`` + 2 (Dexterity 14,
    not 18). A Strength check, which Body and Mind does not reach, rolls."""
    monk = srd_character(
        _sheet("classes.monk", "classes.monk.warrior_of_the_open_hand", DieSize.D8, 20),
        index=selected_index(),
    )
    assert monk.index is not None
    certificate = certify(Operation.INITIATIVE, monk.index)
    with pytest.raises(AdjudicationRefusal, match="classes.monk.body_and_mind"):
        checks.initiative_check(monk, certificate)
    strength = _op("difficulty_check", ability="strength", difficulty="easy")
    prepared = checks.prepare(strength, monk)
    assert prepared.expression == "1d20"
    assert prepared.breakdown == {"strength_modifier": -1}  # Strength 8
    monkeypatch.setattr(grants, "FIXED_INCREASES", {})  # control: unguarded
    silent = checks.initiative_check(monk, certificate)
    assert (silent.expression, silent.breakdown) == ("1d20", {"dexterity_modifier": 2})


def test_a_barbarian_20s_hit_point_maximum_is_not_established(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Setup and revision judge the stored maximum from the Constitution
    modifier. Primal Champion raises Constitution 13 to 17 (+1 to +3), which
    changes the maximum by 2 per level. Before the guard the check stated a
    maximum from +1; now it states none, naming the capstone, and a Barbarian
    19's maximum is stated as before."""
    berserker = ("classes.barbarian", "classes.barbarian.path_of_the_berserker")
    twenty = _sheet(*berserker, DieSize.D12, 20)
    stated, why = sheet_legality.stated_maximum(selected_index(), twenty)
    assert stated is None
    assert any("classes.barbarian.primal_champion" in str(f) for f in why), why
    nineteen, _ = sheet_legality.stated_maximum(
        selected_index(), _sheet(*berserker, DieSize.D12, 19)
    )
    assert nineteen is not None
    monkeypatch.setattr(grants, "FIXED_INCREASES", {})  # control: unguarded
    wrong, _ = sheet_legality.stated_maximum(selected_index(), twenty)
    # 12 + 19 x 7 (fixed d12 gains) + 20 x 1: the +3 modifier's 40 missing.
    assert wrong == 12 + 19 * 7 + 20 * 1
