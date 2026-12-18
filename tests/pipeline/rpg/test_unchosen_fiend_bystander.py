"""#231 M1 follow-up: a story Warlock 3+ whose sheet leaves its subclass
unchosen could hold Dark One's Blessing, so the service reads it like a
holder (``RpgAdjudicationPassService._load_blessing_holders``) and
``fiend.refuse_before`` refuses a possible nearby drop before any die;
stated elsewhere, or a drop that cannot happen, rolls."""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.pipeline.rpg import fiend
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg.test_fiend_c24 import (
    CLUB,
    _attack,
    _creature,
    _near,
    _proposal,
    _service_run,
    _warlock,
)


def _unchosen(level: int = 3) -> Any:
    return _warlock(level, sub=None)


def _wizard() -> Any:
    from tests.pipeline.rpg.test_weapon_attacks import _attacker

    return _attacker(CLUB)


def _refused(result: Any, dice: Any, holder: Any) -> AdjudicationRefusal:
    assert isinstance(result, AdjudicationRefusal), result
    assert dice.calls == []  # before any die
    assert str(holder.subject_id) not in result.detail
    return result


def _rolled(result: Any, dice: Any) -> None:
    assert not isinstance(result, AdjudicationRefusal), result
    assert dice.calls


def test_the_fixture_is_an_unchosen_warlock_that_could_hold_it() -> None:
    holder = _unchosen()
    assert not fiend.holds(holder) and fiend.may_hold(holder)
    assert not fiend.may_hold(_unchosen(2))  # below the subclass level
    assert not fiend.may_hold(_warlock())  # chosen: a holder, not a candidate


def test_an_unstated_story_bystander_refuses_a_possible_drop() -> None:
    holder, wolf, wizard = _unchosen(), _creature(2), _wizard()
    result, dice = _service_run(wizard, wolf, [holder, wizard], [_attack(wolf)])
    refusal = _refused(result, dice, holder)
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "dark_ones_blessing" in refusal.detail


def test_named_beside_the_drop_it_refuses() -> None:
    holder, wolf, wizard = _unchosen(), _creature(2), _wizard()
    named = _attack(wolf, enemies_within_10_feet=_near((holder, wolf)))
    result, dice = _service_run(wizard, wolf, [holder, wizard], [named])
    _refused(result, dice, holder)


def test_stated_out_of_range_the_drop_rolls() -> None:
    holder, wolf, wizard = _unchosen(), _creature(2), _wizard()
    elsewhere = _attack(wolf, enemies_within_10_feet=())
    _rolled(*_service_run(wizard, wolf, [holder, wizard], [elsewhere]))


def test_a_hit_that_cannot_drop_rolls() -> None:
    holder, wolf, wizard = _unchosen(), _creature(60, maximum=60), _wizard()
    _rolled(*_service_run(wizard, wolf, [holder, wizard], [_attack(wolf)]))


def test_below_the_subclass_level_it_is_no_question() -> None:
    wolf, wizard = _creature(2), _wizard()
    _rolled(*_service_run(wizard, wolf, [_unchosen(2), wizard], [_attack(wolf)]))


def test_unloaded_it_would_be_silently_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Control: without the candidate read, the same unstated drop rolls."""
    monkeypatch.setattr(fiend, "may_hold", lambda _subject: False)
    holder, wolf, wizard = _unchosen(), _creature(2), _wizard()
    _rolled(*_service_run(wizard, wolf, [holder, wizard], [_attack(wolf)]))


def test_an_unresolved_warlock_without_a_subclass_refuses_rather_than_omit() -> None:
    import dataclasses

    unread = dataclasses.replace(_unchosen(), index=None)
    wolf, wizard = _creature(2), _wizard()
    result, dice = _service_run(wizard, wolf, [unread, wizard], [_attack(wolf)])
    assert isinstance(result, AdjudicationRefusal), result
    assert result.kind is RefusalKind.MISSING_AUTHORITY and dice.calls == []


def _two_weapons(holder: Any, **facts: Any) -> tuple[Any, Any]:
    """The club, then Light's dagger, at a wolf neither alone can drop: the
    dagger's drop is judged on Hit Points the club lowers."""
    from tests.pipeline.rpg.test_weapon_attacks import DAGGER, hands_for
    from tests.rpg_characters import srd_character

    armed = _wizard()
    wizard = srd_character(
        armed.stored.state, items=(*armed.items, DAGGER), index=armed.index
    )
    wolf = _creature(16, maximum=16)
    both = hands_for(CLUB, DAGGER)
    first = _proposal(wolf, CLUB, hands=both, **facts)
    second = _proposal(
        wolf, DAGGER, hands=both, extra="light", ability="dexterity", **facts
    )
    return _service_run(wizard, wolf, [holder, wizard], [first, second])


def test_a_drop_an_earlier_operation_makes_possible_needs_a_later_turn() -> None:
    holder = _unchosen()
    result, dice = _two_weapons(holder)
    refusal = _refused(result, dice, holder)
    assert refusal.kind is RefusalKind.INVALID_SELECTION
    assert "enemies_within_10_feet" in refusal.detail
    _rolled(*_two_weapons(holder, enemies_within_10_feet=()))
