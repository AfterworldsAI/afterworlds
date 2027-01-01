"""#231 M2 AC3: a Long Rest's ability-score restoration, both ways.

Fills the open items on ``glossary.long_rest/benefits``
(``review-15d-m2/inventory/README.md``). The existing untyped-restoration
witness stops at its first reason, a reduced Hit Point maximum, so the
ability score was never the refusal proven. Here a reduced score is the only
thing a Long Rest would restore:

* without the typed ``restore_reduced_ability_scores`` it refuses by name,
  writing nothing;
* a raised score (a positive adjustment) is not a reduction: it neither
  triggers that refusal nor is removed;
* on the selected C29 release only the reduction ends.

Real C29 index and builders; the negative control removes the recovery facts
in memory (``test_m2_recovery.untyped``). Focused diagnostics only.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.dnd5e_state import AbilityAdjustment, GrantSource
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_m2_recovery import (
    _hero,
    _long,
    _refused,
    pending,  # noqa: F401 - fixture
    reader_only,  # noqa: F401 - fixture
    untyped,
)
from tests.pipeline.rpg.test_rage import _with_state


def _adjusted(character: TurnCharacter, amount: int) -> TurnCharacter:
    """*character* with one more Strength adjustment of *amount*."""
    extra = AbilityAdjustment(
        ability="strength",  # type: ignore[arg-type]
        amount=amount,
        source=GrantSource(
            record_key=(
                "glossary.ability_score_reduction" if amount < 0 else "test.boon"
            )
        ),
    )
    held = character.stored.state.ability_adjustments or ()
    return _with_state(character, ability_adjustments=(*held, extra))


def _amounts(character: TurnCharacter) -> list[int]:
    return [a.amount for a in character.stored.state.ability_adjustments or ()]


@pytest.mark.usefixtures("reader_only")
def test_an_untyped_score_restoration_refuses_by_name_and_writes_nothing() -> None:
    drained = _adjusted(_hero(untyped()), -2)  # nothing else to restore
    detail = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, lambda: _long(drained))
    assert "an ability score of the character is reduced" in detail
    assert "nothing was written" in detail
    assert "Hit Point maximum" not in detail  # the score is the reason


@pytest.mark.usefixtures("reader_only")
def test_a_raised_score_is_not_a_reduction_and_is_kept() -> None:
    """Untyped, a positive adjustment alone triggers no refusal."""
    boosted = _adjusted(_hero(untyped()), 2)
    after, record = _long(boosted)
    assert _amounts(after) == _amounts(boosted)
    assert "ability_adjustments" not in record.get("restored", [])


def test_on_c29_only_the_reduction_ends(pending: Any) -> None:  # noqa: F811
    hero = _hero(pending)
    both = _adjusted(_adjusted(hero, 2), -2)
    after, record = _long(both)
    assert _amounts(after) == _amounts(hero) + [2]
    assert record["restored"] == ["ability_adjustments"]
