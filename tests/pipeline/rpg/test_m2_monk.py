"""CRD Issue 15d (#231) M2: a Monk's Focus on its attacks — Flurry of Blows,
Stunning Strike (both outcomes) and Open Hand Technique (Addle, Push,
Topple), and the Focus packages' readers for the movement lane.

Positive cases run on the selected release (C28) as recorded and
certified: nothing injected. With the lane's rows stripped from it explicitly
(:func:`tests.pipeline.rpg.c28_martial.untyped`) each refuses before any die.
Nothing here is acceptance.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionKind,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnBoundEnd,
    TurnUse,
)
from afterworlds.pipeline.rpg import attacks, caller, creature_moves, economy, martial
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m2_martial import (
    Script,
    _keys,
    _on,
    _refusal,
    _resolve,
    _service,
    _turn,
    _wolf,
)
from tests.pipeline.rpg.test_m2_martial_arts import _punch
from tests.pipeline.rpg.test_rage import selected_index

FOCUS = "classes.monk:focus_points"
OPEN_HAND = "classes.monk.warrior_of_the_open_hand"


@pytest.fixture(scope="module")
def selected() -> Any:
    return selected_index()


@pytest.fixture(scope="module")
def untyped() -> Any:
    """Explicit mutation: the selected release with every martial-lane row
    (:data:`c28_martial.MARTIAL`) typing nothing."""
    return c28_martial.untyped(selected_index(), *c28_martial.MARTIAL)


def _monk(level: int, index: Any, **spec: Any) -> TurnCharacter:
    sub = OPEN_HAND if level >= 3 else None
    return _on(
        _character(
            {
                "cls": "classes.monk",
                "level": level,
                "species": "human",
                "sub": sub,
                **spec,
            }
        ),
        index,
    )


def _focus_left(monk: TurnCharacter, left: int) -> TurnCharacter:
    counters = tuple(
        (
            c.model_copy(update={"expended": (c.maximum or 0) - left})
            if c.counter_id == FOCUS
            else c
        )
        for c in monk.stored.state.usage_counters or ()
    )
    state = monk.stored.state.model_copy(update={"usage_counters": counters})
    return dataclasses.replace(
        monk, stored=dataclasses.replace(monk.stored, state=state)
    )


def _uses(monk: TurnCharacter, *keys: str) -> tuple[TurnUse, ...]:
    me = SubjectReference(kind="character", subject_id=monk.subject_id)
    return tuple(TurnUse(instance=1, subject=me, key=k) for k in keys)


def _writes(record: Any) -> list[int]:
    """The Focus counter's absolute ``expended`` writes, in order."""
    return [
        json.loads(e.value_json)["expended"]
        for e in record.sheet_effects
        if e.target == "usage_counter" and FOCUS in e.value_json
    ]


# ---------------------------------------------------------------------------
# Readers and the tool schema
# ---------------------------------------------------------------------------


def test_the_focus_features_are_read_and_absent_untyped(
    selected: Any, untyped: Any
) -> None:
    state = _monk(5, selected).stored.state
    held = martial.focus(selected, state)
    assert held is not None and held.counter_id == FOCUS
    flurry = martial.flurry(selected, state)
    assert flurry is not None and (flurry.times, flurry.cost) == (2, 1)
    assert martial.stunning_strike(selected, state) is not None
    hand = martial.open_hand(selected, state)
    assert hand is not None and hand.push_ft == 15
    wind = martial.focus_package(selected, state, "step_of_the_wind")
    assert wind is not None and wind.takes == ("glossary.dash", "glossary.disengage")
    assert wind.jump_distance_doubled
    for reader in (martial.focus, martial.flurry, martial.stunning_strike):
        assert reader(untyped, state) is None


def test_the_gamemaster_tool_states_the_martial_fields() -> None:
    fields = caller._WEAPON_ATTACK_SCHEMA["properties"]  # noqa: SLF001
    for name in (
        "allies_within_5_feet_of_target",
        "stunning_strike",
        "open_hand_technique",
    ):
        assert name in fields
    assert {"martial_arts", "flurry_of_blows"} <= set(
        fields["extra"]["oneOf"][0]["enum"]
    )


# ---------------------------------------------------------------------------
# Flurry of Blows
# ---------------------------------------------------------------------------


def test_flurry_is_two_strikes_for_one_bonus_action_and_one_focus(
    selected: Any,
) -> None:
    monk, wolf = _monk(2, selected), _wolf()
    flurry = _punch(monk, wolf, extra="flurry_of_blows")
    result = _service(monk, [wolf], flurry, flurry)
    first, second = result.proposals
    assert _keys(first) == [f"{economy.FLURRY}#1", economy.BONUS_ACTION]
    assert _keys(second) == [f"{economy.FLURRY}#2"]
    # Focus is spent by the first strike, hit or miss, never the second.
    miss = _resolve(monk, wolf, flurry, Script([2]))
    assert _writes(miss) == [1]
    after = _resolve(
        monk, wolf, flurry, Script([2]), _turn(monk, _uses(monk, f"{economy.FLURRY}#1"))
    )
    assert _writes(after) == []
    # A third strike is refused before any die.
    refused = _refusal(lambda: _service(monk, [wolf], flurry, flurry, flurry))
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "2 Unarmed Strikes" in refused.detail


def test_flurry_and_the_martial_arts_strike_share_the_one_bonus_action(
    selected: Any,
) -> None:
    monk, wolf = _monk(2, selected), _wolf()
    refused = _refusal(
        lambda: _service(
            monk,
            [wolf],
            _punch(monk, wolf, extra="martial_arts"),
            _punch(monk, wolf, extra="flurry_of_blows"),
        )
    )
    assert "already used" in refused.detail


def test_flurry_needs_a_focus_point_and_the_feature(selected: Any) -> None:
    wolf = _wolf()
    empty = _focus_left(_monk(2, selected), 0)
    dice = MagicMock()
    refused = _refusal(
        lambda: _resolve(
            empty, wolf, _punch(empty, wolf, extra="flurry_of_blows"), dice
        )
    )
    assert "Focus Point" in refused.detail and not dice.roll.called
    novice = _monk(1, selected)  # Monk's Focus comes at level 2
    refused = _refusal(
        lambda: _service(novice, [wolf], _punch(novice, wolf, extra="flurry_of_blows"))
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_untyped_flurry_refuses_before_any_die(untyped: Any) -> None:
    monk, wolf = _monk(2, untyped), _wolf()
    dice = MagicMock()
    refused = _refusal(
        lambda: _service(monk, [wolf], _punch(monk, wolf, extra="flurry_of_blows"))
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert not dice.roll.called


# ---------------------------------------------------------------------------
# Stunning Strike
# ---------------------------------------------------------------------------


def test_a_failed_save_leaves_the_target_stunned_till_the_monks_next_turn(
    selected: Any,
) -> None:
    monk, wolf = _monk(5, selected), _wolf()
    # Hit, the d8 Martial Arts die, then the wolf's Constitution save fails.
    dice = Script([15, 4, 2])
    record = _resolve(monk, wolf, _punch(monk, wolf, stunning_strike=True), dice)
    assert dice.calls == ["1d20", "1d8", "1d20"]
    assert _writes(record) == [1]
    assert economy.STUNNING_STRIKE_USE in _keys(record)
    [stun] = [e for e in record.sheet_effects if e.operation == "apply_condition"]
    value = json.loads(stun.value_json)
    assert value["condition"] == "stunned"
    assert value["ends"]["turn"]["boundary"] == "start"
    assert value["ends"]["turn"]["of"]["subject_id"] == str(monk.subject_id)
    monk_record = json.loads(record.modifiers_json)["monk"]["stunning_strike"]
    assert monk_record["result"] == "stunned"


def test_a_resisted_stun_halves_speed_and_gives_the_next_attack_advantage(
    selected: Any,
) -> None:
    monk, wolf = _monk(5, selected), _wolf()
    record = _resolve(
        monk, wolf, _punch(monk, wolf, stunning_strike=True), Script([15, 4, 19])
    )
    held = tuple(
        ActiveEffect.model_validate_json(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_effect"
    )
    assert [martial.stun_part(e) for e in held] == [
        martial.SPEED_HALVED,
        martial.NEXT_ATTACK_ADVANTAGE,
    ]
    slowed = _holding(wolf, *held)
    # The next attack roll against the wolf, by anyone, has Advantage and ends
    # only that part; the halved Speed lasts to the Monk's next turn start.
    other = _monk(1, selected)
    dice = Script([15, 15, 4])
    after = _resolve(other, slowed, _punch(other, slowed), dice)
    assert dice.calls[0] == "2d20kh1"
    [ended] = [e for e in after.sheet_effects if e.operation == "end_effect"]
    assert json.loads(ended.value_json)["instance_id"] == held[1].instance_id
    # A creature mover's Speed is halved, not held.
    plain, _ = creature_moves.price_creature(wolf)
    halved, _ = creature_moves.price_creature(_holding(wolf, held[0]))
    assert halved.held is None and halved.walk_ft == plain.walk_ft // 2


def test_a_resisted_stun_halves_before_a_flat_speed_reduction(selected: Any) -> None:
    """The SRD states no order; Codex's player-favorable interpretation (not
    an Owner ruling) halves the foe's Speed first, then takes the party's
    flat reductions in full: a 40-ft wolf, stunned-resisted and Slowed, keeps
    40 // 2 - 10 = 10 ft (the other order would leave 15)."""
    from afterworlds.pipeline.rpg import mastery

    monk, wolf = _monk(5, selected), _wolf()
    record = _resolve(
        monk, wolf, _punch(monk, wolf, stunning_strike=True), Script([15, 4, 19])
    )
    halved = next(
        ActiveEffect.model_validate_json(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_effect"
        and martial.stun_part(ActiveEffect.model_validate_json(e.value_json))
        == martial.SPEED_HALVED
    )
    slow = ActiveEffect.model_validate_json(
        mastery.new_effect(wolf, "slow", monk, "start", None).value_json
    )
    plain, _ = creature_moves.price_creature(wolf)
    both, _ = creature_moves.price_creature(_holding(wolf, halved, slow))
    assert plain.walk_ft == 40
    assert (both.walk_ft, both.held) == (plain.walk_ft // 2 - 10, None)


def _holding(creature: Any, *effects: ActiveEffect) -> Any:
    return dataclasses.replace(
        creature,
        stored=dataclasses.replace(
            creature.stored,
            state=creature.stored.state.model_copy(update={"active_effects": effects}),
        ),
    )


def test_a_miss_spends_no_focus_and_forces_no_save(selected: Any) -> None:
    monk, wolf = _monk(5, selected), _wolf()
    dice = Script([2])
    record = _resolve(monk, wolf, _punch(monk, wolf, stunning_strike=True), dice)
    assert dice.calls == ["1d20"] and _writes(record) == []
    assert economy.STUNNING_STRIKE_USE not in _keys(record)


def test_stunning_strike_is_once_per_turn_and_needs_focus(selected: Any) -> None:
    monk, wolf = _monk(5, selected), _wolf()
    used = _turn(monk, _uses(monk, economy.STUNNING_STRIKE_USE))
    dice = MagicMock()
    refused = _refusal(
        lambda: _resolve(
            monk, wolf, _punch(monk, wolf, stunning_strike=True), dice, used
        )
    )
    assert "used this turn" in refused.detail and not dice.roll.called
    empty = _focus_left(monk, 0)
    refused = _refusal(
        lambda: _resolve(empty, wolf, _punch(empty, wolf, stunning_strike=True), dice)
    )
    assert "Focus Point" in refused.detail and not dice.roll.called


def test_flurry_and_stunning_strike_write_both_focus_points(selected: Any) -> None:
    monk, wolf = _monk(5, selected), _wolf()
    strike = _punch(monk, wolf, extra="flurry_of_blows", stunning_strike=True)
    record = _resolve(monk, wolf, strike, Script([15, 4, 2]))
    assert _writes(record) == [1, 2]  # Flurry's, then the total with the stun's


def test_a_monk_below_level_5_has_no_stunning_strike(selected: Any) -> None:
    monk, wolf = _monk(4, selected), _wolf()
    refused = _refusal(
        lambda: _resolve(
            monk, wolf, _punch(monk, wolf, stunning_strike=True), MagicMock()
        )
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY


# ---------------------------------------------------------------------------
# Open Hand Technique
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("option", "save", "result"),
    [("topple", 2, "prone"), ("topple", 19, "resisted"), ("push", 2, "pushed")],
)
def test_open_hand_rides_a_flurry_hit(
    selected: Any, option: str, save: int, result: str
) -> None:
    monk, wolf = _monk(3, selected), _wolf()
    feet = {"open_hand_push_ft": 10} if option == "push" else {}
    strike = _punch(
        monk, wolf, extra="flurry_of_blows", open_hand_technique=option, **feet
    )
    record = _resolve(monk, wolf, strike, Script([15, 4, save]))
    hand = json.loads(record.modifiers_json)["monk"]["open_hand_technique"]
    assert hand["result"] == result
    prone = [e for e in record.sheet_effects if e.operation == "apply_condition"]
    assert bool(prone) is (result == "prone")
    # Top-level only when the push lands: grapple_moves.kept() reads it.
    top = json.loads(record.modifiers_json).get("result")
    assert top == ("pushed" if result == "pushed" else None)
    if result == "pushed":
        assert hand["feet"] == 10  # the Monk's chosen distance
        assert attacks.moved_subjects(strike) == {("creature", str(wolf.subject_id))}


def test_open_hand_push_states_its_distance_up_to_15_feet(selected: Any) -> None:
    monk, wolf = _monk(3, selected), _wolf()
    dice = MagicMock()
    for facts, detail in (
        ({"open_hand_technique": "push"}, "open_hand_push_ft"),
        ({"open_hand_technique": "topple", "open_hand_push_ft": 5}, "push only"),
    ):
        strike = _punch(monk, wolf, extra="flurry_of_blows", **facts)
        refused = _refusal(lambda s=strike: _resolve(monk, wolf, s, dice))
        assert detail in refused.detail
    assert not dice.roll.called


def test_open_hands_push_ends_the_monks_own_grapple_out_of_reach(
    selected: Any,
) -> None:
    """The grapple lane's push terms (``grapple_ops._pushed_out``): the Monk's
    grapple on the wolf ends when the push carries it beyond reach."""
    from afterworlds.models.dnd5e_state import ConditionInstance
    from afterworlds.models.enums import ConditionVisibility

    monk = _monk(3, selected)
    me = SubjectReference(kind="character", subject_id=monk.subject_id)
    wolf = _wolf()
    held = ConditionInstance(
        instance_id="g1",
        condition=ConditionKind.GRAPPLED,
        visibility=ConditionVisibility.VISIBLE,
        referent=me,
        escape_dc=12,
    )
    grappled = dataclasses.replace(
        wolf,
        stored=dataclasses.replace(
            wolf.stored,
            state=wolf.stored.state.model_copy(update={"conditions": (held,)}),
        ),
    )
    strike = _punch(
        monk,
        grappled,
        extra="flurry_of_blows",
        open_hand_technique="push",
        open_hand_push_ft=5,
    )
    record = _resolve(monk, grappled, strike, Script([15, 4, 2]))
    hand = json.loads(record.modifiers_json)["monk"]["open_hand_technique"]
    assert hand["result"] == "pushed" and len(hand["ended_by_push"]) == 1


def test_addle_keeps_the_target_from_opportunity_attacks(selected: Any) -> None:
    monk, wolf = _monk(3, selected), _wolf()
    strike = _punch(monk, wolf, extra="flurry_of_blows", open_hand_technique="addle")
    record = _resolve(monk, wolf, strike, Script([15, 4]))
    [effect] = [e for e in record.sheet_effects if e.operation == "apply_effect"]
    held = ActiveEffect.model_validate_json(effect.value_json)
    assert held.ends is not None and held.ends.turn is not None
    assert held.ends.turn.of.subject_id == wolf.subject_id  # its own next turn
    addled = dataclasses.replace(
        wolf,
        stored=dataclasses.replace(
            wolf.stored,
            state=wolf.stored.state.model_copy(update={"active_effects": (held,)}),
        ),
    )
    ref = SubjectReference(kind="creature", subject_id=wolf.subject_id)
    document = _turn(monk)
    assert creature_moves._can_react(document, ref, wolf)  # noqa: SLF001
    assert not creature_moves._can_react(document, ref, addled)  # noqa: SLF001


def test_open_hand_needs_flurry_and_the_subclass(selected: Any) -> None:
    monk, wolf = _monk(3, selected), _wolf()
    refused = _refusal(
        lambda: _resolve(
            monk, wolf, _punch(monk, wolf, open_hand_technique="topple"), MagicMock()
        )
    )
    assert "Flurry of Blows" in refused.detail
    plain = _on(
        _character({"cls": "classes.monk", "level": 2, "species": "human"}), selected
    )
    strike = _punch(
        plain,
        wolf,
        extra="flurry_of_blows",
        open_hand_technique="push",
        open_hand_push_ft=15,
    )
    refused = _refusal(lambda: _resolve(plain, wolf, strike, MagicMock()))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_effect_helpers_shape(selected: Any) -> None:
    """The Stunning Strike effect ends at the start of the Monk's turn."""
    monk, wolf = _monk(5, selected), _wolf()
    made = attacks._until_start_of(  # noqa: SLF001
        wolf, martial.STUNNING_STRIKE, "stunning_strike", monk, _turn(monk)
    )
    held = ActiveEffect.model_validate_json(made.value_json)
    assert held.ends == EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=TurnBoundEnd(
            boundary="start",  # type: ignore[arg-type]
            of=SubjectReference(kind="character", subject_id=monk.subject_id),
            created_in_turn=1,
        ),
    )
    assert held.source == GrantSource(
        record_key=martial.STUNNING_STRIKE, component_key="stunning_strike"
    )
    assert (
        ConditionKind.STUNNED
        in attacks.possible_conditions(
            _punch(monk, wolf, stunning_strike=True), {attacks.subject_key(wolf): wolf}
        )[attacks.subject_key(wolf)]
    )
