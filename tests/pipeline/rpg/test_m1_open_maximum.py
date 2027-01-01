"""CRD Issue 15d (#231) M1 AC2, seam level: no consequential result read from
a Hit Point maximum an unrecorded increase may still raise
(``open_maximum``).

The bare Sage (``test_m1_open_increase_sheet._bare_sage``): Constitution 13,
7 Hit Points at Wizard 1, its background increase (Constitution,
Intelligence or Wisdom; at most +2 to Constitution) unrecorded. A +1 or +2
makes Constitution 14 or 15, so the maximum may be 8
(``character-creation.md``:810). Each guard refuses only where the outcome
differs within 7-8. A sheet that records the increase is the control.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, RestKind
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    GrantSource,
    HitPoints,
)
from afterworlds.pipeline.rpg import open_maximum, rest
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.test_m1_open_increase_sheet import _bare_sage

SAGE = "character_origins.sage/ability_scores"
SAGE_SOURCE = GrantSource(
    record_key="character_origins.sage", component_key="ability_scores"
)


def _at(state: Dnd5eCharacterState, current: int, temporary: int = 0) -> TurnCharacter:
    assert state.hit_points is not None
    hp = state.hit_points.model_copy(
        update={"current": current, "temporary": temporary}
    )
    return srd_character(
        state.model_copy(update={"hit_points": hp}), index=selected_index()
    )


def _recorded() -> Dnd5eCharacterState:
    """The control: the same Sage with Intelligence +2 and Wisdom +1 recorded."""
    return _bare_sage().model_copy(
        update={
            "ability_adjustments": (
                AbilityAdjustment(
                    ability=AbilityScore.INTELLIGENCE, amount=2, source=SAGE_SOURCE
                ),
                AbilityAdjustment(
                    ability=AbilityScore.WISDOM, amount=1, source=SAGE_SOURCE
                ),
            )
        }
    )


def _refused(call: object, *args: object) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call(*args)  # type: ignore[operator]
    assert caught.value.kind is RefusalKind.MISSING_STATE
    detail = caught.value.detail
    assert detail.startswith(f"{SAGE} gives an ability score increase the sheet")
    assert "make the choice on the sheet first" in detail
    assert detail.endswith("which a Constitution increase raises")
    return detail


def test_the_rise_is_one_per_level_when_constitution_can_move_its_modifier() -> None:
    index = selected_index()
    assert open_maximum.rise(index, _bare_sage()) == 1
    three = _bare_sage().model_copy(
        update={
            "classes": tuple(
                c.model_copy(update={"level": 3}) for c in _bare_sage().classes or ()
            )
        }
    )
    assert open_maximum.rise(index, three) == 3
    assert open_maximum.rise(index, _recorded()) == 0


@pytest.mark.parametrize(
    ("current", "temporary", "most", "lethal"),
    [
        (7, 0, 14, True),  # 14 - 7 = 7: massive damage on the stored maximum
        (7, 0, 13, False),  # 6 remains past 0: no death, whatever the maximum
        (7, 1, 14, False),  # Temporary Hit Points absorb the 1
        (0, 0, 7, True),  # at 0 Hit Points, damage equal to the maximum kills
        (0, 0, 6, False),
        (7, 0, None, True),  # an unknown bound counts as able
    ],
)
def test_damage_that_can_kill_by_the_maximum_refuses_before_any_die(
    current: int, temporary: int, most: int | None, lethal: bool
) -> None:
    target = _at(_bare_sage(), current, temporary)
    if lethal:
        detail = _refused(open_maximum.before_damage, target, most, False)
        assert "this damage can reach the Hit Point maximum" in detail
    else:
        open_maximum.before_damage(target, most, False)
    # Recorded, the same damage is judged on the true maximum as before.
    open_maximum.before_damage(_at(_recorded(), current, temporary), most, False)


def test_an_attack_that_kills_at_zero_does_not_read_the_maximum() -> None:
    open_maximum.before_damage(_at(_bare_sage(), 7), 100, True)


def test_the_resolution_backstop_refuses_a_death_by_the_maximum() -> None:
    _refused(open_maximum.unanswered_death, _at(_bare_sage(), 1))
    open_maximum.unanswered_death(_at(_recorded(), 1))


@pytest.mark.parametrize(
    ("current", "differs"),
    [(4, True), (3, False), (5, False)],  # 2 x 4 = 8: Bloodied only at 8
)
def test_a_bloodied_read_refuses_only_where_the_raised_maximum_changes_it(
    current: int, differs: bool
) -> None:
    subject = _at(_bare_sage(), current)
    if differs:
        _refused(open_maximum.refuse_bloodied_read, subject)
    else:
        open_maximum.refuse_bloodied_read(subject)
    open_maximum.refuse_bloodied_read(_at(_recorded(), current))


def test_a_missing_hit_points_read_refuses_only_at_the_stored_maximum() -> None:
    _refused(open_maximum.refuse_missing_read, _at(_bare_sage(), 7))
    open_maximum.refuse_missing_read(_at(_bare_sage(), 6))
    open_maximum.refuse_missing_read(_at(_recorded(), 7))


def _long_rest(character: TurnCharacter) -> object:
    proposal = SimpleNamespace(
        hit_point_dice=None, rest_options="decline", attestation=None
    )
    assert character.index is not None
    return rest._benefits(
        character.index, character, RestKind.LONG_REST, proposal, None  # type: ignore[arg-type]
    )


def test_a_long_rest_asks_for_the_choice_its_full_restoration_turns_on() -> None:
    detail = _refused(_long_rest, _at(_bare_sage(), 3))
    assert "a Long Rest restores Hit Points to the Hit Point maximum" in detail
    benefits = _long_rest(_at(_recorded(), 3))
    assert getattr(benefits, "hit_points_before") == 3  # noqa: B009


def test_a_later_damaging_operation_of_the_turn_is_held() -> None:
    """The Turn's preflights read the Turn's Hit Points; an earlier hit can
    lower them, so later damage to this sheet needs a later turn
    (``adapter.prose_held_targets``, read by the service with ``touched``).
    A contest it is party to deals no damage and is not held."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    def held(state: Dnd5eCharacterState, proposal: object) -> set[tuple[str, str]]:
        character = _at(state, 7)
        me.subject_id = character.subject_id
        return adapter.prose_held_targets(proposal, character, {})  # type: ignore[arg-type]

    me = SimpleNamespace(kind="character", subject_id=None)
    wolf = SimpleNamespace(kind="creature", subject_id="wolf")
    bite = SimpleNamespace(
        weapon_attack=None,
        creature_attack=SimpleNamespace(attacker=wolf, target=me),
        creature_save_effect=None,
        contest=None,
        operation="creature_attack",
        subject=None,
    )
    grapple = SimpleNamespace(
        weapon_attack=None,
        creature_attack=None,
        creature_save_effect=None,
        contest=SimpleNamespace(
            initiator=SimpleNamespace(subject=wolf),
            resister=SimpleNamespace(subject=me),
        ),
        operation="contest",
        subject=None,
    )
    adapter = D20RulesSystemAdapter()

    assert held(_bare_sage(), bite) == {("character", str(me.subject_id))}
    assert held(_recorded(), bite) == set()
    assert held(_bare_sage(), grapple) == set()


def test_the_stored_maximum_is_never_replaced() -> None:
    """Nothing the guards read is written: current and maximum stay as stored."""
    subject = _at(_bare_sage(), 4)
    with pytest.raises(AdjudicationRefusal):
        open_maximum.refuse_bloodied_read(subject)
    assert subject.stored.state.hit_points == HitPoints(
        current=4, maximum=7, temporary=0
    )
