"""CRD Issue 15d (#231) — NEGATIVE ONLY: in-memory shapes no release
records, kept apart from the positive evidence for the C21 inventory.

Each case rewrites a fact (or drops a held contributor) in memory and
checks the reader refuses, or shows the wrong answer a hold prevents. None
of it is evidence that a release types anything; the positive cases read the
recorded, selected release in ``test_danger_sense``, ``test_regeneration`` and
``test_undead_fortitude``."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageState,
    Applicability,
    CreatureRegenerationFact,
    ZeroHitPointSaveFact,
)
from afterworlds.pipeline.rpg import damage, saves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.saves import DANGER_SENSE
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_danger_sense import (
    _DEX_ADVANTAGE,
    _UNLESS_INCAPACITATED,
    _dex,
    _refused,
)
from tests.pipeline.rpg.test_rage import _barbarian, c20_index, selected_index
from tests.pipeline.rpg.test_regeneration import C21, SLASHING, TROLL
from tests.pipeline.rpg.test_undead_fortitude import _zombie
from tests.pipeline.rpg.test_weapon_attacks import _creature

# ---------------------------------------------------------------------------
# Danger Sense
# ---------------------------------------------------------------------------


def _danger_sense_as(
    facts: tuple[Any, ...], applies_when: Applicability | None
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
                        EffectiveFact(
                            fact_key=f"negative-shape:danger_sense:{i}", fact=f
                        )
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
def test_another_typed_danger_sense_shape_refuses(
    facts: tuple[Any, ...], applies_when: Applicability | None
) -> None:
    index = _danger_sense_as(facts, applies_when)
    refusal = _refused(_barbarian(level=2, index=index))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "shape" in refusal.detail


def test_the_hold_is_what_stops_a_plain_roll_on_c20(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: with Danger Sense dropped from the held
    contributors, an untyped binding would roll a plain d20 the source
    says has Advantage. The hold is what stops that wrong answer."""
    monkeypatch.delitem(saves.SAVE_CONTRIBUTORS, DANGER_SENSE)
    prepared = _dex(_barbarian(level=2, index=c20_index()))
    assert prepared.expression == "1d20"  # the wrong answer the hold prevents


# ---------------------------------------------------------------------------
# Regeneration and Undead Fortitude: a fact rewritten at the damage seam
# ---------------------------------------------------------------------------


def _replace_at_damage_seam(
    monkeypatch: pytest.MonkeyPatch, kind: type, replacement: Any
) -> None:
    real = damage.facts_of

    def facts(index: Any, record: str, *rest: Any) -> Any:
        return [
            replacement if isinstance(f, kind) else f
            for f in real(index, record, *rest)
        ]

    monkeypatch.setattr(damage, "facts_of", facts)


def test_a_regeneration_shape_not_executed_here_refuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changed = dataclasses.replace(C21[TROLL], suppressed_turn=None)
    _replace_at_damage_seam(monkeypatch, CreatureRegenerationFact, changed)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(_creature(template=TROLL), SLASHING)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_an_undead_fortitude_shape_not_executed_here_refuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    zombie = _zombie()
    found = damage.undead_fortitude(zombie)
    assert found is not None
    changed = dataclasses.replace(
        found[1],
        on_success=dataclasses.replace(
            found[1].on_success, instead_of_zero_hit_points=False
        ),
    )
    _replace_at_damage_seam(monkeypatch, ZeroHitPointSaveFact, changed)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(zombie, SLASHING)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
