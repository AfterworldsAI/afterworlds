"""CRD Issue 15d (#231) priority finding — Thaumaturge and Magician.

``classes.md`` Divine Order (Thaumaturge) and Primal Order (Magician) add the
Wisdom modifier (minimum +1) to Intelligence (Arcana or Religion / Nature)
checks. C10 keeps that bonus in prose, and the check path rolled those checks
without it. Until it is typed and executed, a check it can apply to is
refused before any die; every check it cannot apply to rolls as before.
"""

from __future__ import annotations

import json

import pytest

from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    Dnd5eCharacterState,
    GrantSource,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg import checks, grants
from afterworlds.pipeline.rpg.capability import RefusalKind
from tests.pipeline.rpg.test_bounded_checks import _op, _refused, _resolve
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import complete_character, real_index

CLERIC = ("classes.cleric", "classes.cleric.divine_order", "protector", "religion")
DRUID = ("classes.druid", "classes.druid.primal_order", "warden", "nature")
#: The armor training each alternative role's typed grant gives (C10).
TRAINING = {"protector": ArmorCategory.HEAVY, "warden": ArmorCategory.MEDIUM}


def _check(skill: str) -> object:
    return _op(
        "difficulty_check", ability="intelligence", skill=skill, difficulty="easy"
    )


def _caster(cls: str, *, alternative: tuple[str, str] | None = None) -> object:
    index = real_index()
    state: Dnd5eCharacterState = complete_character(index, cls, 1)
    if alternative is not None:
        feature, role = alternative
        granted = ArmorTrainingGrant(
            category=TRAINING[role],
            source=GrantSource(record_key=feature, component_key=role),
        )
        state = state.model_copy(
            update={"armor_training": (*(state.armor_training or ()), granted)}
        )
        # The production grant validator admits exactly this provenance: it
        # reads the role component's typed weapon-and-armor grant.
        assert grants.armor_training(index, state, TRAINING[role])
    return srd_character(state)


@pytest.mark.parametrize("who", [CLERIC, DRUID], ids=["thaumaturge", "magician"])
@pytest.mark.parametrize("skill", ["arcana", "own"])
def test_a_check_the_bonus_can_change_is_refused_before_any_die(
    who: tuple[str, str, str, str], skill: str
) -> None:
    cls, feature, _alternative, own = who
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _caster(cls),  # type: ignore[arg-type]
        _check(own if skill == "own" else skill),  # type: ignore[arg-type]
    )
    assert feature in refusal.detail


@pytest.mark.parametrize("who", [CLERIC, DRUID], ids=["cleric", "druid"])
def test_an_unrelated_intelligence_skill_still_rolls(
    who: tuple[str, str, str, str],
) -> None:
    record, dice = _resolve(
        _caster(who[0]), 10, proposal=_check("investigation")  # type: ignore[arg-type]
    )
    dice.roll.assert_called_once_with("1d20")
    assert record.outcome in ("success", "failure")


@pytest.mark.parametrize("who", [CLERIC, DRUID], ids=["protector", "warden"])
def test_the_alternative_role_excludes_the_bonus(
    who: tuple[str, str, str, str],
) -> None:
    cls, feature, alternative, own = who
    character = _caster(cls, alternative=(feature, alternative))
    record, _ = _resolve(character, 10, proposal=_check(own))  # type: ignore[arg-type]
    breakdown = json.loads(record.modifiers_json)["breakdown"]
    assert set(breakdown) <= {"intelligence_modifier", "proficiency_bonus"}


def test_a_character_without_the_feature_rolls_religion() -> None:
    """The level-3 Wizard holds neither order."""
    record, dice = _resolve(srd_character(), 10, proposal=_check("religion"))
    dice.roll.assert_called_once_with("1d20")


def test_bypassing_the_guard_shows_the_omission_it_prevents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: with the contributor removed from the guard, a
    Thaumaturge's Religion check rolls and its total carries no Wisdom bonus,
    which is the silently wrong result this guard stops."""
    monkeypatch.setattr(checks, "ORDER_CHECK_BONUSES", ())
    record, _ = _resolve(_caster("classes.cleric"), 10, proposal=_check("religion"))
    breakdown = json.loads(record.modifiers_json)["breakdown"]
    assert not any("wisdom" in k for k in breakdown)
