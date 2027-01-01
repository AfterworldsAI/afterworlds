"""CRD Issue 15d (#231 M2): Step of the Wind's paid half as a real move
payment (``classes.md``:5089). For a Focus Point the Monk takes both the
Disengage and Dash actions as one Bonus Action, and its jump distance is
doubled for the turn; the free half (the Dash alone as a Bonus Action) is
the grant :func:`.economy.movement_grants` reads.

Paid only when the words name the Focus Point. Long Jump reach doubles;
High Jump is left as printed (this lane's reading, recorded in the notes).

Positive cases run on the selected release (C28) as recorded and
certified: nothing injected. With Step of the Wind stripped from it
explicitly (:func:`tests.pipeline.rpg.c28_martial.untyped`) the paid half
refuses before anything moves. Nothing here is acceptance.
"""

from __future__ import annotations

import dataclasses
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.mapper import views
from afterworlds.mapper.models import MoveToken
from afterworlds.models.dnd5e_state import SubjectReference, TurnUse
from afterworlds.pipeline.orchestrator.service import (
    EncounterMove,
    _moved_on,
    _with_focus_step,
)
from afterworlds.pipeline.rpg import economy, movement
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.economy import (
    ACTION,
    BONUS_ACTION,
    DASHED,
    DISENGAGED,
    STEPPED,
    movement_actions,
    step_for_focus,
)
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from afterworlds.pipeline.rpg.movement import (
    MoveIntent,
    MoverProfile,
    focus_spend,
    says_bonus_action,
    says_focus_step,
    walk,
)
from afterworlds.pipeline.rpg.service import _move_paid
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_m2_martial import _turn
from tests.pipeline.rpg.test_m2_monk import FOCUS, _focus_left, _monk
from tests.pipeline.rpg.test_movement import _truth, _with, rules
from tests.pipeline.rpg.test_rage import selected_index


@pytest.fixture(scope="module")
def selected() -> Any:
    return selected_index()


def _me(monk: Any) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=monk.subject_id)


def _used(monk: Any, *keys: str) -> Any:
    me = _me(monk)
    return _turn(monk, tuple(TurnUse(instance=1, subject=me, key=k) for k in keys))


def _stepped(spent: int = 30) -> Any:
    return SimpleNamespace(
        movement_spent_ft=spent,
        dash=True,
        disengage=True,
        bonus_action=True,
        focus_step=True,
        token_id="hero",
        updates=(),
    )


def _expended(effect: Any) -> int:
    return int(json.loads(effect.value_json)["expended"])


# -- the words ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "how"),
    [
        # The explicit paid instruction, at a clause's start: paid.
        ("I use Step of the Wind, spending a focus point, and run.", "paid"),
        ("Step of the Wind for focus: I dash past them.", "paid"),
        ("I spend 1 ki on step of the wind and go.", "paid"),
        ("To the door. I spend a Focus Point on Step of the Wind.", "paid"),
        # No Focus named: the free half (its Dash alone).
        ("I use Step of the Wind to dash to the door.", "free"),
        ("I dash for the door, focused.", None),
        # Any other words naming Focus are clarified, never guessed: Codex
        # 17:06's negative controls and 17:24's two regressions among them.
        ("I use Step of the Wind without spending Focus to Dash to B4", "ask"),
        ("I use Step of the Wind to Dash to B4. Save my Focus points.", "ask"),
        (
            "I spend a Focus Point on Stunning Strike. Then I use Step of the "
            "Wind to dash to B4.",
            "ask",
        ),
        (
            "I use Step of the Wind to dash to B4. Can I spend a Focus Point "
            "next turn?",
            "ask",
        ),
        ("Step of the Wind, but don't use any ki, just dash.", "ask"),
        ("Step of the Wind but I won't spend Focus", "ask"),
        ("I don't spend a Focus Point on Step of the Wind.", "ask"),
        ("Should I spend a Focus Point on Step of the Wind?", "ask"),
        ("If I can, I spend a Focus Point on Step of the Wind.", "ask"),
        ("Step of the Wind with Focus to B4", "ask"),
        ("I use Step of the Wind (focus) and go to B4.", "ask"),
        ("Save my ki; I spend a Focus Point on Step of the Wind.", "ask"),
        ("I spend a Focus Point. Then Step of the Wind to the door.", "ask"),
    ],
)
def test_only_an_explicit_paid_instruction_pays(text: str, how: str | None) -> None:
    assert focus_spend(text) == how
    assert says_focus_step(text) is (how == "paid")
    if how is not None:
        assert says_bonus_action(text)


# -- the payment --------------------------------------------------------------


def test_the_package_takes_one_bonus_action_for_both() -> None:
    me = SubjectReference(kind="character", subject_id=uuid4())
    uses = movement_actions(me, [], True, True, bonus=True, package=True)
    assert [u.key for u in uses] == [BONUS_ACTION, DASHED, DISENGAGED, STEPPED]
    # A later leg of the same turn: already paid, nothing again.
    assert (
        movement_actions(
            me, [*(u.key for u in uses)], True, True, bonus=True, package=True
        )
        == []
    )
    # The action stays free for an attack.
    assert ACTION not in [u.key for u in uses]
    with pytest.raises(AdjudicationRefusal, match="as one Bonus Action"):
        movement_actions(me, [], True, False, bonus=True, package=True)


def test_the_focus_point_is_spent_once(selected: Any) -> None:
    monk = _monk(2, selected)
    [counter] = [
        c for c in monk.stored.state.usage_counters or () if c.counter_id == FOCUS
    ]
    spend = step_for_focus(monk)
    assert spend.target == "usage_counter" and FOCUS in spend.value_json
    assert _expended(spend) == counter.expended + 1
    with pytest.raises(AdjudicationRefusal):
        step_for_focus(_focus_left(monk, 0))


def test_untyped_the_paid_half_is_refused() -> None:
    untyped = c28_martial.untyped(
        selected_index(), ("classes.monk.monks_focus", "step_of_the_wind")
    )
    with pytest.raises(AdjudicationRefusal):
        step_for_focus(_monk(2, untyped))


def test_the_sojourners_paid_step_is_paid_before_any_die(selected: Any) -> None:
    monk = _monk(2, selected)
    after = _move_paid(_used(monk), monk, _stepped())
    used = economy._used(after, _me(monk))
    assert sorted(used) == sorted([BONUS_ACTION, DASHED, DISENGAGED, STEPPED])
    # A second leg of the turn charges nothing again.
    assert _move_paid(after, monk, _stepped()) == after
    # The Bonus Action already spent (Flurry, say): refused before any die.
    with pytest.raises(AdjudicationRefusal, match="already used"):
        _move_paid(_used(monk, BONUS_ACTION), monk, _stepped())


def test_the_commit_records_the_package_once() -> None:
    me = SubjectReference(kind="character", subject_id=uuid4())
    from tests.pipeline.orchestrator.test_encounter_movement import _active

    move = EncounterMove(
        me,
        30,
        spent_at_pricing=0,
        dash=True,
        disengage=True,
        bonus_action=True,
        focus_step=True,
    )
    after, events = _moved_on(_active(me, 0), move)
    assert [e.kind for e in events] == ["move", "use", "use", "use", "use"]
    again, more = _moved_on(after, dataclasses.replace(move, spent_at_pricing=30))
    assert [e.kind for e in more] == ["move"]  # the later leg: no second payment
    assert economy._used(again, me).count(BONUS_ACTION) == 1


# -- the Focus Point's record with the Turn ------------------------------------


def test_the_focus_point_is_its_own_record_with_the_turn(selected: Any) -> None:
    monk = _monk(2, selected)
    result = _with_focus_step(
        AdjudicationPassResult(proposals=(), writer_views=()),
        monk,
        paid=False,
        gm_cheating=False,
    )
    assert not isinstance(result, str)
    [record] = result.proposals
    [spend] = record.sheet_effects
    assert spend == step_for_focus(monk)
    assert json.loads(record.modifiers_json)["operation"] == "step_of_the_wind"
    [view] = result.writer_views
    assert "Focus Point" in view.player_facing_summary


def test_a_later_leg_spends_no_second_focus_point(selected: Any) -> None:
    """*paid*: the move was priced on a turn that had already taken it."""
    monk = _monk(2, selected)
    plain = AdjudicationPassResult(proposals=(), writer_views=())
    assert _with_focus_step(plain, monk, paid=True, gm_cheating=False) is plain


def test_the_turns_operations_read_the_pool_after_the_step(selected: Any) -> None:
    """The Step's absolute write comes first; a Flurry's or a Stunning
    Strike's, computed from the pool after it, comes later and holds it."""
    from afterworlds.pipeline.orchestrator.service import _focus_spent

    monk = _monk(2, selected)
    after = _focus_spent(monk)
    assert not isinstance(after, str)
    [before_c] = [
        c for c in monk.stored.state.usage_counters or () if c.counter_id == FOCUS
    ]
    [after_c] = [
        c for c in after.stored.state.usage_counters or () if c.counter_id == FOCUS
    ]
    assert after_c.expended == before_c.expended + 1
    # A second Focus Point spent by the Turn's operations starts from it.
    assert _expended(step_for_focus(after)) == before_c.expended + 2
    assert isinstance(_focus_spent(_focus_left(monk, 0)), str)


def test_a_turn_with_a_sequence_is_refused() -> None:
    """Its ledger doesn't carry the Focus write yet: refused, not recorded
    (a paused move, a player-rolled attack, any selected decision)."""
    sequenced = AdjudicationPassResult(proposals=(), writer_views=()).model_copy(
        update={"sequence": MagicMock()}  # no validation: only its presence
    )
    why = _with_focus_step(sequenced, MagicMock(), paid=False, gm_cheating=False)
    assert isinstance(why, str) and "action sequence" in why


def test_with_no_focus_left_the_turn_is_refused(selected: Any) -> None:
    why = _with_focus_step(
        AdjudicationPassResult(proposals=(), writer_views=()),
        _focus_left(_monk(2, selected), 0),
        paid=False,
        gm_cheating=False,
    )
    assert isinstance(why, str)


# -- the jump -----------------------------------------------------------------


def test_the_long_jump_doubles() -> None:
    """Strength 8: a standing Long Jump of 4 ft can't clear the 5-ft pit at
    B8; doubled for the turn, 8 ft does."""
    truth = _truth()
    moved = _with(
        truth,
        MoveToken(base_revision=0, token_id="hero", route=((1, 4), (1, 5), (1, 6))),
    )
    player = views.player_snapshot(moved)
    standing = MoveIntent(route=((1, 6), (1, 7), (1, 8)))
    weak = MoverProfile(token_id="hero", walk_ft=30, strength=8)
    assert walk(player, player, weak, rules(), standing).refused == (
        movement.TOO_FAR_TO_JUMP
    )
    doubled = MoverProfile(token_id="hero", walk_ft=30, strength=8, jump_doubled=True)
    out = walk(player, player, doubled, rules(), standing)
    assert out.refused is None


# -- a companion (the GameMaster's side) ---------------------------------------


def _monk_wren(selected: Any, level: int = 2) -> Any:
    """The mill yard with Wren a Monk *level* companion (the selected release)."""
    from afterworlds.ingestion.mechanical.representation import DieSize
    from tests.pipeline.rpg.test_companion_moves import COMPANION, _yard
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import legal_character

    yard = _yard()
    state = legal_character(selected, "classes.monk", level, hit_die=DieSize.D8)
    monk = dataclasses.replace(
        srd_character(state, index=selected), zero_hit_point_treatment=COMPANION
    )
    old = f"character:{yard.wren.subject_id}"
    tokens = tuple(
        (
            t.model_copy(update={"ref": f"character:{monk.subject_id}"})
            if t.ref == old
            else t
        )
        for t in yard.snap.tokens
    )
    yard.wren, yard.snap = monk, yard.snap.model_copy(update={"tokens": tokens})
    return yard


def test_a_monk_companions_free_half_is_its_bonus_action_dash(selected: Any) -> None:
    from tests.pipeline.rpg.test_companion_moves import _adjudicate, _combat, _move

    yard = _monk_wren(selected)
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    result = _adjudicate(
        yard, document, [_move(yard.wren, "H9", dash=True, bonus_action=True)]
    )
    [moved] = result.proposals
    assert [u.key for u in moved.turn_uses] == [BONUS_ACTION, DASHED]
    assert not any(e.target == "usage_counter" for e in moved.sheet_effects)


def test_a_companions_focus_is_never_inferred(selected: Any) -> None:
    """The GameMaster's choice stays its own: without ``focus_step``, Dash
    and Disengage as Bonus Actions are each a free half's grant (Step of
    the Wind's, Patient Defense's), so both in one move take two Bonus
    Actions and the second is refused; nothing is spent."""
    from tests.pipeline.rpg.test_companion_moves import _combat, _move, _refused

    yard = _monk_wren(selected)
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    both = _move(yard.wren, "H9", "H10", dash=True, disengage=True, bonus_action=True)
    assert "one_bonus_action was already used" in _refused(yard, document, [both])


def _paid(yard: Any, *route: str) -> dict[str, Any]:
    from tests.pipeline.rpg.test_companion_moves import _move

    return _move(
        yard.wren,
        *route,
        dash=True,
        disengage=True,
        bonus_action=True,
        focus_step=True,
    )


def _focus_writes(records: Any) -> list[int]:
    return [
        _expended(e)
        for r in records
        for e in r.sheet_effects
        if e.target == "usage_counter" and FOCUS in e.value_json
    ]


def test_the_gamemasters_paid_step_spends_one_point_and_spares_the_reach(
    selected: Any,
) -> None:
    """Leaving the goblin's reach (H8 by H9 to H10): plainly, its
    Opportunity Attack splits the move; with the paid Step, Disengage
    spares it, one Bonus Action pays both, and the Focus Point is written
    with the move."""
    from tests.pipeline.rpg.test_companion_moves import (
        _adjudicate,
        _combat,
        _move,
        _refused,
    )

    yard = _monk_wren(selected)
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    plain = _refused(yard, document, [_move(yard.wren, "H9", "H10")])
    assert "end this creature_move at H9" in plain  # the control
    result = _adjudicate(yard, document, [_paid(yard, "H9", "H10")])
    [moved] = result.proposals
    assert [u.key for u in moved.turn_uses] == [
        BONUS_ACTION,
        DASHED,
        DISENGAGED,
        STEPPED,
    ]
    assert moved.sheet_effects == (step_for_focus(yard.wren),)
    [plan] = result.creature_moves
    assert not (plan.exits or plan.triggers or plan.pause)
    assert plan.outcome.travelled[-1] == (7, 9)  # H10


def test_a_second_paid_leg_in_the_turn_spends_nothing_more(selected: Any) -> None:
    from tests.pipeline.rpg.test_companion_moves import _adjudicate, _combat

    yard = _monk_wren(selected)
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    result = _adjudicate(yard, document, [_paid(yard, "H9"), _paid(yard, "H10")])
    first, second = result.proposals
    assert second.turn_uses == () and second.sheet_effects == ()
    assert len(_focus_writes(result.proposals)) == 1


def test_with_no_focus_left_the_paid_step_is_refused_before_any_die(
    selected: Any,
) -> None:
    from tests.pipeline.rpg.test_companion_moves import _combat, _refused

    yard = _monk_wren(selected)
    yard.wren = _focus_left(yard.wren, 0)
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    assert "Focus" in _refused(yard, document, [_paid(yard, "H9", "H10")])


def _punch(yard: Any, **facts: Any) -> dict[str, Any]:
    from afterworlds.models.enums import RollVisibility
    from tests.pipeline.rpg.test_companion_moves import _sref

    return {
        "check_label": "Unarmed Strike",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "weapon_attack",
        "actor": _sref(yard.wren),
        "weapon_attack": {
            "weapon_item_id": None,
            "unarmed_strike": "damage_option",
            "target": _sref(yard.goblin),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": {"held": [], "free_hands": 2},
            **facts,
        },
    }


@pytest.mark.parametrize("left", [None, 1])
def test_a_stunning_strike_after_a_paid_step_composes_in_the_turn(
    selected: Any, left: int | None
) -> None:
    """A Monk 5 companion: the stun reads the pool after the Step's Point
    (no update lost). With one Point left, the stun has none: the Turn is
    refused whole, nothing of it kept."""
    from tests.pipeline.rpg.test_companion_moves import (
        _adjudicate,
        _combat,
        _refused,
    )

    yard = _monk_wren(selected, level=5)
    if left is not None:
        yard.wren = _focus_left(yard.wren, left)
    [counter] = [
        c for c in yard.wren.stored.state.usage_counters or () if c.counter_id == FOCUS
    ]
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    rolls = [_paid(yard, "H9"), _punch(yard, stunning_strike=True)]
    if left == 1:
        assert "Focus" in _refused(yard, document, rolls)
        return
    result = _adjudicate(yard, document, rolls, 18, 3, 2)
    assert _focus_writes(result.proposals) == [
        counter.expended + 1,
        counter.expended + 2,
    ]
