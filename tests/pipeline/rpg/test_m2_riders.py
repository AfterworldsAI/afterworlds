"""CRD Issue 15d (#231) M2: the attack riders — Reckless Attack, Berserker
Frenzy, Steady Aim, Cunning Strike and Hunter's Prey (its rest swap too).

Positive cases run on the selected release (C28) as recorded and certified:
nothing injected. Negative cases strip the rule's facts from it explicitly
(:func:`tests.pipeline.rpg.c28_martial.untyped`); each then refuses before any
die. Nothing here is acceptance.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, RestKind
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ChoiceRecord,
    Encounter,
    GrantSource,
    InitiativeEntry,
    OptionChoice,
    SubjectReference,
    TurnCoordination,
    TurnUse,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.rpg import economy, feature_options, rest, riders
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
    _roll_key,
    _service,
    _swing,
    _turn,
    _wolf,
)
from tests.pipeline.rpg.test_rage import _with_state, selected_index
from tests.pipeline.rpg.test_rage_combat import CLUB, DAGGER, _raging
from tests.pipeline.rpg.test_relentless_persistent_rage import berserker
from tests.pipeline.rpg.test_weapon_attacks import _proposal

RECKLESS_SRC = f"{riders.RECKLESS}/reckless_attack"
#: Hunter's Prey's rows (:data:`c28_martial.RIDERS`' last three).
_PREY = c28_martial.RIDERS[-3:]


@pytest.fixture(scope="module")
def selected() -> Any:
    return selected_index()


def _untyped(*where: tuple[str, str]) -> Any:
    return c28_martial.untyped(selected_index(), *where)


def _me(character: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _used(character: TurnCharacter, *keys: str) -> tuple[TurnUse, ...]:
    return tuple(TurnUse(instance=1, subject=_me(character), key=k) for k in keys)


def _applied(record: Any, target: str) -> list[dict[str, Any]]:
    return [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation in ("apply_effect", "apply_condition") and e.target == target
    ]


def _no_die(call: Any) -> Any:
    dice = MagicMock()
    refused = _refusal(lambda: call(dice))
    dice.roll.assert_not_called()
    return refused


# ---------------------------------------------------------------------------
# Reckless Attack and Frenzy
# ---------------------------------------------------------------------------


def _barbarian(index: Any, *, rage: bool = True) -> TurnCharacter:
    """A Berserker 3 (Strength 16) holding a Club and a Dagger, raging
    (entered turn 1)."""
    raging = _on(_raging(items=(CLUB, DAGGER)), index)
    character = _with_state(raging, classes=berserker(raging))
    if not rage:
        character = _with_state(character, active_effects=())
    return character


def _reckless(barbarian: TurnCharacter) -> TurnCharacter:
    """*barbarian* after attacking recklessly in turn 1 (until its next)."""
    from afterworlds.pipeline.rpg.attacks import _until_start_of

    effect = _until_start_of(
        barbarian, riders.RECKLESS, "reckless_attack", barbarian, _turn(barbarian)
    )
    applied = json.loads(effect.value_json)
    from afterworlds.models.dnd5e_state import ActiveEffect

    held = (*(barbarian.stored.state.active_effects or ()), ActiveEffect(**applied))
    return _with_state(barbarian, active_effects=held)


def test_the_riders_are_read_on_the_selected_release_and_absent_untyped(
    selected: Any,
) -> None:
    barbarian = _barbarian(selected).stored.state
    assert riders.reckless(selected, barbarian) is not None
    frenzy = riders.frenzy(selected, barbarian, 2)
    assert frenzy is not None and (frenzy.count, frenzy.die) == (2, 6)
    rogue = _character({"cls": "classes.rogue", "level": 5, "species": "human"})
    rogue_state = rogue.stored.state
    assert riders.steady_aim(selected, rogue_state) is not None
    trip = riders.cunning_strike(selected, rogue_state, "trip")
    assert trip is not None
    assert (trip.cost, trip.save, trip.max_size) == (1, AbilityScore.DEXTERITY, "large")
    assert trip.dc == 8 + 3 + (rogue_state.ability_scores.dexterity - 10) // 2  # type: ignore[union-attr]
    assert riders.prey_options(selected) == (
        ("colossus_slayer", "horde_breaker"),
        ("short_rest", "long_rest"),
    )
    c27 = _untyped(*c28_martial.RIDERS)
    assert riders.reckless(c27, barbarian) is None
    assert riders.steady_aim(c27, rogue_state) is None
    assert riders.cunning_strike(c27, rogue_state, "trip") is None
    assert riders.prey_options(c27) == ((), ())


def test_reckless_attack_refuses_before_any_die_untyped() -> None:
    barbarian = _barbarian(_untyped((riders.RECKLESS, "reckless_attack")))
    wolf = _wolf()
    refused = _no_die(
        lambda dice: _resolve(
            barbarian, wolf, _swing(barbarian, wolf, reckless_attack=True), dice
        )
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert riders.RECKLESS in refused.detail


def test_reckless_attack_gives_advantage_frenzy_and_lasts(selected: Any) -> None:
    barbarian, wolf = _barbarian(selected), _wolf()
    dice = Script([3, 15, 2, 4, 5])
    record = _resolve(
        barbarian,
        wolf,
        _swing(barbarian, wolf, reckless_attack=True, target_is_enemy=True),
        dice,
    )
    # Advantage, the Club's die, then Frenzy's Rage Damage count of d6s.
    assert dice.calls == ["2d20kh1", "1d4", "2d6"]
    provenance = json.loads(record.modifiers_json)
    assert RECKLESS_SRC in provenance["advantage_sources"]
    assert provenance["riders"]["frenzy"] == {"dice": "2d6", "rolled": [4, 5]}
    assert riders.FRENZY_USE in _keys(record)
    (effect,) = _applied(record, "reckless_attack")
    assert effect["ends"]["turn"]["boundary"] == "start"
    assert effect["ends"]["turn"]["of"]["subject_id"] == str(barbarian.subject_id)


def test_frenzy_is_once_per_turn_and_only_while_raging(selected: Any) -> None:
    wolf = _wolf()
    reckless = _reckless(_barbarian(selected))
    dice = Script([3, 15, 2])
    record = _resolve(
        reckless,
        wolf,
        _swing(reckless, wolf, target_is_enemy=True),
        dice,
        _turn(reckless, _used(reckless, riders.FRENZY_USE)),
    )
    assert dice.calls == ["2d20kh1", "1d4"]  # Advantage stands, no Frenzy
    assert riders.FRENZY_USE not in _keys(record)
    calm = _barbarian(selected, rage=False)
    dice = Script([3, 15, 2])
    _resolve(calm, wolf, _swing(calm, wolf, reckless_attack=True), dice)
    assert dice.calls == ["2d20kh1", "1d4"]


def test_an_earlier_dexterity_hit_leaves_frenzy_for_a_strength_hit(
    selected: Any,
) -> None:
    """Codex reading of classes.md:357: Frenzy goes to the first target hit
    with a Strength-based attack; a Dexterity hit before it takes nothing."""
    barbarian, wolf = _barbarian(selected), _wolf()
    stab = _proposal(
        wolf,
        barbarian.items[1],
        ability="dexterity",
        reckless_attack=True,
        target_is_enemy=True,
    )
    dice = Script([15, 2])
    record = _resolve(barbarian, wolf, stab, dice)
    assert dice.calls == ["1d20", "1d4"]  # no Advantage (Dexterity), no Frenzy
    assert riders.FRENZY_USE not in _keys(record)
    reckless = _reckless(barbarian)
    dice = Script([3, 15, 2, 4, 5])
    record = _resolve(
        reckless,
        wolf,
        _swing(reckless, wolf, target_is_enemy=True),
        dice,
        _turn(reckless, _used(reckless, _roll_key(1, reckless))),
    )
    assert dice.calls == ["2d20kh1", "1d4", "2d6"]
    assert riders.FRENZY_USE in _keys(record)


def test_reckless_attack_is_decided_on_the_first_attack_roll_only(
    selected: Any,
) -> None:
    barbarian, wolf = _barbarian(selected), _wolf()
    later = _turn(barbarian, _used(barbarian, _roll_key(1, barbarian)))
    refused = _no_die(
        lambda dice: _resolve(
            barbarian,
            wolf,
            _swing(barbarian, wolf, reckless_attack=True),
            dice,
            later,
        )
    )
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "first attack roll" in refused.detail
    # On another creature's turn (an Opportunity Attack) it is not decided.
    refused = _no_die(
        lambda dice: _resolve(
            barbarian,
            wolf,
            _swing(barbarian, wolf, reckless_attack=True),
            dice,
            _turn(wolf),
        )
    )
    assert "own turn" in refused.detail


def test_an_untyped_frenzy_refuses_a_reckless_berserkers_attack(selected: Any) -> None:
    only_reckless = _untyped((riders.FRENZY, "frenzy"))
    barbarian, wolf = _barbarian(only_reckless), _wolf()
    refused = _no_die(
        lambda dice: _resolve(
            barbarian, wolf, _swing(barbarian, wolf, reckless_attack=True), dice
        )
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert riders.FRENZY in refused.detail


def test_attacks_against_a_reckless_barbarian_have_advantage(selected: Any) -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.attacks import subject_key
    from tests.pipeline.rpg.test_creature_attacks import _bite

    reckless = _reckless(_barbarian(selected))
    wolf = _wolf()
    dice = Script([2, 3, 2])
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(wolf, reckless, target_light="bright"),
        reckless,
        None,
        dice,
        gm_cheating=False,
        subjects={subject_key(wolf): wolf},
        coordination=_turn(wolf),
    )
    assert dice.calls[0] == "2d20kh1"
    assert RECKLESS_SRC in json.loads(record.modifiers_json)["advantage_sources"]


# ---------------------------------------------------------------------------
# Steady Aim
# ---------------------------------------------------------------------------


def _rogue(index: Any, level: int = 5, **spec: Any) -> TurnCharacter:
    return _on(
        _character(
            {
                "cls": "classes.rogue",
                "level": level,
                "sub": "classes.rogue.thief",
                "species": "human",
                "items": ["equipment.weapons.dagger"],
                **spec,
            }
        ),
        index,
    )


def _in_combat(actor: Any, moved: int = 0, uses: tuple[TurnUse, ...] = ()) -> Any:
    me = _me(actor)
    return TurnCoordination(
        active=ActiveTurn(subject=me, instance=1),
        next_instance=2,
        uses=uses,
        encounter=Encounter(
            encounter_id=uuid4(),
            order=(InitiativeEntry(subject=me, total=15),),
            movement_spent_ft=moved,
        ),
    )


def test_steady_aim_takes_the_bonus_action_and_sets_speed_0(selected: Any) -> None:
    rogue, wolf = _rogue(selected, level=3), _wolf()
    aimed = _swing(rogue, wolf, ability="dexterity", steady_aim=True)
    dice = Script([3, 15, 2], ["no_sneak_attack"])
    record = _resolve(rogue, wolf, aimed, dice, _in_combat(rogue))
    assert dice.calls[:1] == ["2d20kh1"]
    (effect,) = _applied(record, "steady_aim")
    assert effect["ends"]["turn"] == {
        "boundary": "end",
        "of": {"kind": "character", "subject_id": str(rogue.subject_id)},
        "created_in_turn": None,
    }
    uses = economy.costs(aimed, rogue, {}, _in_combat(rogue))
    assert [u.key for u in uses][:2] == [riders.STEADY_AIM_USE, economy.BONUS_ACTION]


def test_steady_aim_refuses_after_moving_or_outside_combat(selected: Any) -> None:
    rogue, wolf = _rogue(selected, level=3), _wolf()
    aimed = _swing(rogue, wolf, ability="dexterity", steady_aim=True)
    refused = _no_die(
        lambda dice: _resolve(rogue, wolf, aimed, dice, _in_combat(rogue, moved=10))
    )
    assert "hasn't moved" in refused.detail
    refused = _no_die(lambda dice: _resolve(rogue, wolf, aimed, dice))
    assert refused.kind is RefusalKind.MISSING_STATE
    # Sneak Attack typed, Steady Aim not: Steady Aim's own refusal.
    untyped = _rogue(_untyped((riders.STEADY_AIM, "steady_aim")), level=3)
    plain = _swing(untyped, wolf, ability="dexterity", steady_aim=True)
    refused = _no_die(
        lambda dice: _resolve(untyped, wolf, plain, dice, _in_combat(untyped))
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert riders.STEADY_AIM in refused.detail


def test_a_withdraw_this_turn_refuses_steady_aim_though_no_feet_were_spent(
    selected: Any,
) -> None:
    """#231 M2 party lane: Withdraw "you move" with none of the turn's
    movement spent; its record's use is what Steady Aim reads."""
    from afterworlds.pipeline.rpg.withdraw import MOVED

    rogue, wolf = _rogue(selected, level=3), _wolf()
    aimed = _swing(rogue, wolf, ability="dexterity", steady_aim=True)
    moved = (TurnUse(instance=1, subject=_me(rogue), key=MOVED),)
    refused = _no_die(
        lambda dice: _resolve(rogue, wolf, aimed, dice, _in_combat(rogue, uses=moved))
    )
    assert "hasn't moved" in refused.detail


# ---------------------------------------------------------------------------
# Cunning Strike
# ---------------------------------------------------------------------------


def _strike(rogue: TurnCharacter, wolf: Any, option: str, **kw: Any) -> Any:
    return _swing(rogue, wolf, ability="dexterity", cunning_strike=option, **kw)


def test_trip_pays_a_sneak_die_and_knocks_the_target_prone(selected: Any) -> None:
    rogue, wolf = _rogue(selected), _wolf(conditions=["restrained"])
    # Advantage; the Dagger; Sneak Attack's 3d6 less Trip's 1d6; the
    # Restrained wolf's Dexterity save, at Disadvantage: 2.
    dice = Script([3, 15, 2, 4, 5, 2, 2], ["sneak_attack"])
    record = _resolve(rogue, wolf, _strike(rogue, wolf, "trip"), dice)
    assert dice.calls[:3] == ["2d20kh1", "1d4", "2d6"]
    assert "Cunning Strike's trip for 1d6" in dice.asked[0].prompt
    provenance = json.loads(record.modifiers_json)
    assert provenance["sneak_attack"]["cunning_strike_paid"] == "1d6"
    assert provenance["riders"]["cunning_strike"]["result"] == "prone"
    (prone,) = _applied(record, "prone")
    assert prone["source"]["record_key"] == riders.CUNNING_STRIKE


def test_on_a_critical_hit_the_paid_die_is_removed_before_doubling(
    selected: Any,
) -> None:
    """Codex reading of classes.md:6998 with playing-the-game.md:1160: Trip's
    1d6 leaves Sneak Attack's 3d6 at 2d6 before rolling, which a Critical Hit
    rolls twice: 4d6 (not 3d6 × 2 − 1d6 = 5d6)."""
    rogue, wolf = _rogue(selected), _wolf(conditions=["restrained"])
    dice = Script([20, 20, 2, 2, 1, 1, 1, 1, 20, 20], ["sneak_attack"])
    record = _resolve(rogue, wolf, _strike(rogue, wolf, "trip"), dice)
    assert dice.calls[:3] == ["2d20kh1", "2d4", "4d6"]
    assert json.loads(record.modifiers_json)["sneak_attack"]["dice"] == "4d6"


@pytest.mark.parametrize(("preference", "tripped"), [("apply", True), (None, False)])
def test_a_hidden_heros_cunning_strike_follows_the_sneak_preference(
    selected: Any, preference: str | None, tripped: bool
) -> None:
    """The hero's hidden hit asks nothing: the standing Sneak Attack
    preference decides, and Cunning Strike rides on it."""
    rogue = _with_state(_rogue(selected), sneak_attack_hidden_hit=preference)
    wolf = _wolf(conditions=["restrained"])
    hidden = _strike(rogue, wolf, "trip").model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    dice = Script([3, 15, 2, 4, 5, 2, 2], ["sneak_attack"])
    record = _resolve(rogue, wolf, hidden, dice)
    assert dice.asked == []
    assert bool(_applied(record, "prone")) is tripped


def test_a_hidden_companions_cunning_strike_is_the_gamemasters(
    selected: Any,
) -> None:
    """A companion's choice is the GameMaster's, asked even after a hidden
    die (the sequence routes the decider there)."""
    from dataclasses import replace

    from afterworlds.services.companions import treatment_of

    rogue = replace(
        _rogue(selected), zero_hit_point_treatment=treatment_of("character")
    )
    wolf = _wolf(conditions=["restrained"])
    hidden = _strike(rogue, wolf, "trip").model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    dice = Script([3, 15, 2, 4, 5, 2, 2], ["sneak_attack"])
    record = _resolve(rogue, wolf, hidden, dice)
    (asked,) = dice.asked
    assert "Cunning Strike's trip" in asked.prompt
    assert _applied(record, "prone")


def test_steady_aims_speed_is_0_not_a_held_move(selected: Any) -> None:
    from afterworlds.models.dnd5e_state import ActiveEffect
    from afterworlds.pipeline.rpg.attacks import _until_end_of_turn
    from afterworlds.pipeline.rpg.spatial_turn import price_character

    rogue = _rogue(selected, level=3)
    before = price_character(rogue)
    assert before is not None and before[0].walk_ft > 0
    aim = _until_end_of_turn(rogue, riders.STEADY_AIM, "steady_aim")
    aimed = _with_state(
        rogue, active_effects=(ActiveEffect(**json.loads(aim.value_json)),)
    )
    priced = price_character(aimed)
    assert priced is not None
    profile = priced[0]
    from afterworlds.pipeline.rpg.movement import EFFECT_HELD

    assert (profile.walk_ft, profile.climb_ft, profile.swim_ft) == (0, 0, 0)
    # Not the generic "an effect on you" hold (the Thief's own Jumper hold,
    # Second-Story Work, is another lane's and stays as it was).
    assert profile.held != EFFECT_HELD
    assert profile.held == before[0].held


def test_the_heros_own_move_this_turn_refuses_steady_aim() -> None:
    from types import SimpleNamespace

    from afterworlds.models.rpg import RollProposal, WeaponAttackSelection

    aimed = MagicMock(spec=RollProposal)
    aimed.actor = None
    aimed.weapon_attack = MagicMock(spec=WeaponAttackSelection, steady_aim=True)
    refused = _refusal(
        lambda: riders.refuse_aim_after_move(
            [aimed], SimpleNamespace(movement_spent_ft=10)
        )
    )
    assert "hasn't moved" in refused.detail
    riders.refuse_aim_after_move([aimed], SimpleNamespace(movement_spent_ft=0))
    riders.refuse_aim_after_move([aimed], None)


def test_a_declined_sneak_attack_spends_no_cunning_strike(selected: Any) -> None:
    rogue, wolf = _rogue(selected), _wolf(conditions=["restrained"])
    dice = Script([3, 15, 2], ["no_sneak_attack"])
    record = _resolve(rogue, wolf, _strike(rogue, wolf, "trip"), dice)
    assert dice.calls == ["2d20kh1", "1d4"]  # no save rolled
    result = json.loads(record.modifiers_json)["riders"]["cunning_strike"]
    assert result["result"] == "not_used"
    assert _applied(record, "prone") == []


_KIT = "equipment.tools.poisoners_kit"


def _poisoner(index: Any) -> TurnCharacter:
    return _rogue(index, items=["equipment.weapons.dagger", _KIT])


def test_poison_poisons_for_its_minute_with_a_repeat_save(selected: Any) -> None:
    rogue, wolf = _poisoner(selected), _wolf(conditions=["restrained"])
    # Advantage; the Dagger; Sneak Attack's 3d6 less Poison's 1d6; the wolf's
    # Constitution save (Restrained is no Disadvantage there): 2.
    dice = Script([3, 15, 2, 4, 5, 2], ["sneak_attack"])
    record = _resolve(rogue, wolf, _strike(rogue, wolf, "poison"), dice)
    assert dice.calls == ["2d20kh1", "1d4", "2d6", "1d20"]
    result = json.loads(record.modifiers_json)["riders"]["cunning_strike"]
    assert result["result"] == "poisoned"
    (poisoned,) = _applied(record, "poisoned")
    rule = riders.cunning_strike(selected, rogue.stored.state, "poison")
    assert rule is not None
    assert poisoned["repeat_save"] == {"ability": "constitution", "dc": rule.dc}
    assert poisoned["ends"] == {"kind": "timed", "amount": 1, "unit": "minute"}
    assert poisoned["source"]["component_key"] == "poison_cost_1d6"


def test_poison_needs_a_poisoners_kit_and_refuses_untyped(selected: Any) -> None:
    wolf = _wolf(conditions=["restrained"])
    rogue = _rogue(selected)  # a Dagger, no kit
    refused = _no_die(
        lambda dice: _resolve(rogue, wolf, _strike(rogue, wolf, "poison"), dice)
    )
    assert refused.kind is RefusalKind.INVALID_SELECTION and _KIT in refused.detail
    c27 = _poisoner(_untyped((riders.CUNNING_STRIKE, "poison_cost_1d6")))
    refused = _no_die(
        lambda dice: _resolve(c27, wolf, _strike(c27, wolf, "poison"), dice)
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def _poisoned_wolf(selected: Any, *extra: Any) -> tuple[Any, Any]:
    """A wolf the Rogue's Poison held (and *extra* conditions), and that
    Poisoned instance as recorded."""
    from dataclasses import replace

    from afterworlds.models.dnd5e_state import ConditionInstance

    rogue, wolf = _poisoner(selected), _wolf(conditions=["restrained"])
    dice = Script([3, 15, 2, 4, 5, 2], ["sneak_attack"])
    record = _resolve(rogue, wolf, _strike(rogue, wolf, "poison"), dice)
    (poisoned,) = _applied(record, "poisoned")
    held = ConditionInstance.model_validate({"instance_id": "poison-1", **poisoned})
    assert held.elapsed_seconds == 0  # timed from now
    state = wolf.stored.state.model_copy(
        update={"conditions": (*(wolf.stored.state.conditions or ()), held, *extra)}
    )
    return replace(wolf, stored=replace(wolf.stored, state=state)), held


def _attest(instance_id: str, seconds: int | None = None, **more: Any) -> Any:
    from afterworlds.models.rpg import LifecycleAttestation

    return LifecycleAttestation(
        instance_id=instance_id, elapsed_seconds=seconds, **more
    )


def _after(subject: Any, effects: list[Any]) -> list[str]:
    """The instance ids of *subject*'s Poisoned conditions after *effects*."""
    from afterworlds.services.dnd5e_state.turn import with_effects

    after = with_effects(subject, effects).stored.state.conditions or ()
    return [c.instance_id for c in after if c.condition.value == "poisoned"]


@pytest.mark.parametrize(("face", "ended"), [(18, True), (2, False)])
def test_the_poisoned_target_repeats_the_save_at_its_turns_end(
    selected: Any, face: int, ended: bool
) -> None:
    sick, held = _poisoned_wolf(selected)
    roll = Script([face])
    attested = _attest(held.instance_id, 12)
    riders.check_repeat_saves(sick, (attested,), "end")
    effects, saves = riders.repeat_saves(sick, roll, (attested,))
    assert roll.calls == ["1d20"]
    [save] = saves
    assert save["result"] == ("ended" if ended else "stays")
    assert (save["elapsed_seconds_before"], save["elapsed_seconds"]) == (0, 12)
    assert save["longest_seconds"] == 60  # its recorded 1 minute
    assert _after(sick, effects) == ([] if ended else [held.instance_id])
    if not ended:
        # The attested total is kept on the same instance, for the next edge.
        from afterworlds.services.dnd5e_state.turn import with_effects

        [kept] = [
            c
            for c in with_effects(sick, effects).stored.state.conditions or ()
            if c.instance_id == held.instance_id
        ]
        assert kept.elapsed_seconds == 12 and kept.repeat_save == held.repeat_save
    # A subject without a repeated save draws nothing and needs no time.
    wolf = _wolf()
    riders.check_repeat_saves(wolf, (), "end")
    assert riders.repeat_saves(wolf, Script([])) == ([], [])


@pytest.mark.parametrize("seconds", [60, 90])
def test_poison_expires_at_its_minute_with_no_save(selected: Any, seconds: int) -> None:
    from afterworlds.models.dnd5e_state import ConditionInstance, ConditionVisibility

    # Another source's Poisoned on the same wolf stays through it all.
    other = ConditionInstance(
        instance_id="other-poison",
        condition="poisoned",
        visibility=ConditionVisibility.VISIBLE,
    )
    sick, held = _poisoned_wolf(selected, other)
    attested = _attest(held.instance_id, seconds)
    riders.check_repeat_saves(sick, (attested,), "end")
    roll = Script([])
    effects, records = riders.repeat_saves(sick, roll, (attested,))
    assert roll.calls == []  # no save after its end
    assert [r["result"] for r in records] == ["expired"]
    assert _after(sick, effects) == ["other-poison"]
    # Certain, so the Turn's later checks read it gone.
    assert riders.expiring(sick, (attested,)) == effects
    assert riders.expiring(sick, (_attest(held.instance_id, 59),)) == []
    # A save that ends it likewise leaves the other one.
    effects, _ = riders.repeat_saves(
        sick, Script([18]), (_attest(held.instance_id, 6),)
    )
    assert _after(sick, effects) == ["other-poison"]


@pytest.mark.parametrize(
    ("case", "kind", "words"),
    [
        ("unattested", RefusalKind.MISSING_STATE, "attestation"),
        ("other_instance", RefusalKind.INVALID_SELECTION, "is not a condition"),
        ("backwards", RefusalKind.INVALID_SELECTION, "only moves forward"),
        ("hours", RefusalKind.INVALID_SELECTION, "total seconds"),
        ("at_turn_start", RefusalKind.INVALID_SELECTION, "end_turn"),
        # Each timed Poison keeps its own time: the second one is unattested.
        ("two_timed", RefusalKind.MISSING_STATE, "'second'"),
        ("twice", RefusalKind.INVALID_SELECTION, "attested once"),
    ],
)
def test_a_poisoned_turns_end_refuses_before_any_die(
    selected: Any, case: str, kind: RefusalKind, words: str
) -> None:
    sick, held = _poisoned_wolf(selected)
    if case == "backwards":
        sick, held = _poisoned_wolf(
            selected, held.model_copy(update={"instance_id": "x"})
        )
        sick = _with_conditions(
            sick,
            [
                (
                    c.model_copy(update={"elapsed_seconds": 30})
                    if c.instance_id == held.instance_id
                    else c
                )
                for c in sick.stored.state.conditions
                if c.instance_id != "x"
            ],
        )
    if case == "two_timed":
        sick, held = _poisoned_wolf(
            selected, held.model_copy(update={"instance_id": "second"})
        )
    attested = {
        "unattested": None,
        "other_instance": _attest("other-poison", 6),
        "backwards": _attest(held.instance_id, 12),
        "hours": _attest(held.instance_id, None, elapsed_hours=1),
        "at_turn_start": _attest(held.instance_id, 6),
        "two_timed": _attest(held.instance_id, 6),
        "twice": _attest(held.instance_id, 6),
    }[case]
    timed = () if attested is None else (attested,) * (2 if case == "twice" else 1)
    edge = "begin" if case == "at_turn_start" else "end"
    refused = _refusal(lambda: riders.check_repeat_saves(sick, timed, edge))
    assert refused.kind is kind and words in refused.detail, refused.detail


def test_the_gamemaster_sees_the_poisoned_instance_and_its_time(
    selected: Any,
) -> None:
    from afterworlds.pipeline.rpg import scene

    sick, held = _poisoned_wolf(selected)
    timed = sick.stored.state.conditions[-1].model_copy(update={"elapsed_seconds": 12})
    shown = scene._subject(  # noqa: SLF001
        _with_conditions(sick, [*sick.stored.state.conditions[:-1], timed]), False
    )["conditions"]
    [poisoned] = [c for c in shown if c["condition"] == "poisoned"]
    assert poisoned["instance_id"] == held.instance_id
    assert poisoned["elapsed_seconds"] == 12
    assert poisoned["source"] == f"{riders.CUNNING_STRIKE}/poison_cost_1d6"
    # Untimed conditions show no time.
    assert all("elapsed_seconds" not in c for c in shown if c is not poisoned)


def test_a_second_poison_is_its_own_instance(selected: Any) -> None:
    """Poisoned again (by this Rogue or another; the record is the same), the
    creature holds a second instance with its own minute; the first stays."""
    sick, held = _poisoned_wolf(selected)
    rogue = _poisoner(selected)
    dice = Script([3, 15, 2, 4, 5, 2], ["sneak_attack"])
    record = _resolve(rogue, sick, _strike(rogue, sick, "poison"), dice)
    (second,) = _applied(record, "poisoned")
    assert second["elapsed_seconds"] == 0 and second["instance_id"] != held.instance_id
    assert second["ends"]["amount"] == 1 and second["ends"]["unit"] == "minute"


def _twice_poisoned(selected: Any, first_seconds: int) -> tuple[Any, Any, Any]:
    """A wolf two Poisons hold, the first already timed *first_seconds*."""
    sick, first = _poisoned_wolf(selected)
    second = first.model_copy(update={"instance_id": "second"})
    first = first.model_copy(update={"elapsed_seconds": first_seconds})
    rest = [
        c for c in sick.stored.state.conditions if c.instance_id != first.instance_id
    ]
    return _with_conditions(sick, [*rest, first, second]), first, second


def test_two_poisons_keep_their_own_durations(selected: Any) -> None:
    """At the end of the wolf's turn each instance is timed and saved for on
    its own: the older one reaches its minute and ends with no save; the
    newer one's save is rolled, and its failure keeps only it."""
    sick, first, second = _twice_poisoned(selected, 54)
    timed = (_attest(first.instance_id, 60), _attest(second.instance_id, 6))
    riders.check_repeat_saves(sick, timed, "end")
    roll = Script([2])
    effects, records = riders.repeat_saves(sick, roll, timed)
    assert roll.calls == ["1d20"]  # one save: the expired one rolls none
    assert {r["instance_id"]: r["result"] for r in records} == {
        first.instance_id: "expired",
        "second": "stays",
    }
    assert _after(sick, effects) == ["second"]
    assert riders.expiring(sick, timed) == [effects[0]]
    # The newer one's own success ends it and leaves the older one.
    timed = (_attest(first.instance_id, 59), _attest(second.instance_id, 5))
    effects, records = riders.repeat_saves(sick, Script([2, 18]), timed)
    assert [r["result"] for r in records] == ["stays", "ended"]
    assert _after(sick, effects) == [first.instance_id]


def test_further_attestations_belong_to_an_end_turn() -> None:
    from pydantic import ValidationError

    from afterworlds.models.rpg import RollProposal

    base = {
        "operation": "end_turn",
        "subsystem_tag": "attestation",
        "check_label": "turn end",
        "visibility": "shown",
        "attestations": [{"instance_id": "b", "elapsed_seconds": 6}],
    }
    with pytest.raises(ValidationError, match="beside"):
        RollProposal.model_validate(base)  # no attestation beside it
    with pytest.raises(ValidationError, match="end_turn"):
        RollProposal.model_validate(
            {
                **base,
                "operation": "begin_turn",
                "attestation": {"instance_id": "a", "elapsed_seconds": 6},
            }
        )


def test_a_doubly_poisoned_attacker_has_disadvantage_once(selected: Any) -> None:
    """Poisoned twice is Poisoned (rules-glossary.md:495): one Disadvantage."""
    from afterworlds.models.dnd5e_state import ConditionInstance, ConditionVisibility

    rogue, wolf = _poisoner(selected), _wolf()
    sick = _with_conditions(
        rogue,
        [
            *(rogue.stored.state.conditions or ()),
            *(
                ConditionInstance(
                    instance_id=i,
                    condition="poisoned",
                    visibility=ConditionVisibility.VISIBLE,
                )
                for i in ("p1", "p2")
            ),
        ],
    )
    dice = Script([3, 2])
    _resolve(sick, wolf, _strike(sick, wolf, None), dice)
    assert dice.calls[0] == "2d20kl1"


def _with_conditions(subject: Any, conditions: list[Any]) -> Any:
    from dataclasses import replace

    state = subject.stored.state.model_copy(update={"conditions": tuple(conditions)})
    return replace(subject, stored=replace(subject.stored, state=state))


def test_a_poison_and_its_targets_turn_end_need_two_turns(selected: Any) -> None:
    from types import SimpleNamespace

    rogue, wolf = _poisoner(selected), _wolf()
    strike = _strike(rogue, wolf, "poison")
    # Only its operation and subject are read.
    end: Any = SimpleNamespace(operation="end_turn", subject=_ref(wolf))
    refused = _refusal(lambda: riders.poison_then_edge(end, [strike]))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    riders.poison_then_edge(end, [])
    riders.poison_then_edge(end, [_strike(rogue, wolf, "trip")])


def test_withdraw_refuses_by_name_before_any_die(selected: Any) -> None:
    rogue, wolf = _rogue(selected), _wolf(conditions=["restrained"])
    refused = _no_die(
        lambda dice: _resolve(rogue, wolf, _strike(rogue, wolf, "withdraw"), dice)
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "moves the Rogue" in refused.detail


@pytest.mark.parametrize(
    ("answer", "hp", "result"),
    [
        ("sneak_attack", None, "withdrew"),
        # Withdraw moves the Rogue whether or not the target survives.
        ("sneak_attack", 1, "withdrew"),
        ("no_sneak_attack", None, "not_used"),
    ],
)
def test_withdraw_is_paid_from_sneak_attack_with_no_save(
    selected: Any, answer: str, hp: int | None, result: str
) -> None:
    """The attack side of Withdraw (the move is the party lane's
    :mod:`.withdraw`, staged on this result alone)."""
    from afterworlds.pipeline.rpg import withdraw

    rogue = _rogue(selected)
    wolf = _wolf(conditions=["restrained"], **({"hp": hp} if hp else {}))
    strike = _strike(rogue, wolf, "withdraw", withdraw_route=("B4",))
    dice = Script([3, 15, 2, 4, 5], [answer])
    record = _resolve(rogue, wolf, strike, dice)
    # No save is rolled for it; paid, Sneak Attack's 3d6 lose Withdraw's 1d6.
    paid = answer == "sneak_attack"
    assert dice.calls == ["2d20kh1", "1d4", *(["2d6"] if paid else [])]
    provenance = json.loads(record.modifiers_json)
    struck = provenance["riders"]["cunning_strike"]
    assert (struck["option"], struck["result"]) == ("withdraw", result)
    assert withdraw.withdrew(record) is paid
    if paid:
        assert provenance["sneak_attack"]["cunning_strike_paid"] == "1d6"


def test_a_missed_withdraw_moves_nothing(selected: Any) -> None:
    from afterworlds.pipeline.rpg import withdraw

    rogue, wolf = _rogue(selected), _wolf(conditions=["restrained"])
    strike = _strike(rogue, wolf, "withdraw", withdraw_route=("B4",))
    dice = Script([1, 2])  # Advantage: both faces miss
    record = _resolve(rogue, wolf, strike, dice)
    assert dice.calls == ["2d20kh1"] and not withdraw.withdrew(record)


def test_cunning_strike_needs_sneak_attack_the_feature_and_a_small_target(
    selected: Any,
) -> None:
    wolf = _wolf(conditions=["restrained"])
    club_rogue = _on(
        _character(
            {
                "cls": "classes.rogue",
                "level": 5,
                "species": "human",
                "items": ["equipment.weapons.club"],
            }
        ),
        selected,
    )
    refused = _no_die(
        lambda dice: _resolve(
            club_rogue,
            wolf,
            _swing(club_rogue, wolf, cunning_strike="trip"),
            dice,
        )
    )
    assert "Sneak Attack" in refused.detail
    novice = _rogue(selected, level=3)  # Cunning Strike comes at level 5
    refused = _no_die(
        lambda dice: _resolve(novice, wolf, _strike(novice, wolf, "trip"), dice)
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

    giant = _creature(
        {
            "creature": "monsters.red_dragons.ancient_red_dragon",  # Gargantuan
            "hp": 500,
            "conditions": ["restrained"],
        }
    )
    rogue = _rogue(selected)
    refused = _no_die(
        lambda dice: _resolve(rogue, giant, _strike(rogue, giant, "trip"), dice)
    )
    assert "large or smaller" in refused.detail


# ---------------------------------------------------------------------------
# Hunter's Prey
# ---------------------------------------------------------------------------


def _hunter(index: Any, option: str | None) -> TurnCharacter:
    ranger = _on(
        _character(
            {
                "cls": "classes.ranger",
                "level": 3,
                "sub": "classes.ranger.hunter",
                "species": "human",
                "items": ["equipment.weapons.dagger"],
            }
        ),
        index,
    )
    kept = tuple(
        c
        for c in ranger.stored.state.choices or ()
        if c.source.record_key != riders.HUNTERS_PREY
    )
    ranger = _with_state(ranger, choices=kept)
    if option is None:
        return ranger
    state = ranger.stored.state
    if feature_options.choices(index, state):  # typed: as the sheet records it
        made, _ = feature_options.chosen(
            index,
            state,
            (feature_options.key(riders.HUNTERS_PREY, riders.PREY_COMPONENT, option),),
        )
        return _with_state(ranger, choices=made.choices)
    chosen = ChoiceRecord(  # C27: the same shape, which C27 cannot admit
        choice_id=f"{riders.HUNTERS_PREY}:{riders.PREY_COMPONENT}",
        source=GrantSource(
            record_key=riders.HUNTERS_PREY, component_key=riders.PREY_COMPONENT
        ),
        schema_id="c27",
        selected=(OptionChoice(option_key=option),),
    )
    return _with_state(ranger, choices=(*kept, chosen))


def _stab(ranger: TurnCharacter, wolf: Any) -> Any:
    return _swing(ranger, wolf, ability="dexterity")


def test_colossus_slayer_adds_its_die_once_per_turn(selected: Any) -> None:
    ranger = _hunter(selected, "colossus_slayer")
    hurt = _wolf(hp=30, max_hp=60)
    dice = Script([15, 2, 6])
    record = _resolve(ranger, hurt, _stab(ranger, hurt), dice)
    assert dice.calls == ["1d20", "1d4", "1d8"]
    assert riders.COLOSSUS_USE in _keys(record)
    assert json.loads(record.modifiers_json)["riders"]["colossus_slayer"] == {
        "dice": "1d8",
        "rolled": [6],
    }
    dice = Script([15, 2])
    _resolve(
        ranger,
        hurt,
        _stab(ranger, hurt),
        dice,
        _turn(ranger, _used(ranger, riders.COLOSSUS_USE)),
    )
    assert dice.calls == ["1d20", "1d4"]
    unhurt = _wolf()
    dice = Script([15, 2])
    _resolve(ranger, unhurt, _stab(ranger, unhurt), dice)
    assert dice.calls == ["1d20", "1d4"]


def test_hunters_prey_refuses_by_name_where_it_is_not_executed(
    selected: Any,
) -> None:
    wolf = _wolf(hp=30, max_hp=60)
    for index, option, words in (
        (selected, None, "records no"),
        (_untyped(*_PREY), "horde_breaker", riders.HUNTERS_PREY),
        (_untyped(*_PREY), "colossus_slayer", riders.HUNTERS_PREY),
    ):
        ranger = _hunter(index, option)
        refused = _no_die(
            lambda dice, r=ranger: _resolve(r, wolf, _stab(r, wolf), dice)
        )
        assert words in refused.detail


def _ref(subject: Any) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=subject.subject_id)


def _horde(ranger: TurnCharacter, target: Any, **facts: Any) -> Any:
    facts.setdefault("horde_breaker_within_5_feet", True)
    return _stab_with(ranger, target, extra="horde_breaker", **facts)


def _stab_with(ranger: TurnCharacter, target: Any, **facts: Any) -> Any:
    return _swing(ranger, target, ability="dexterity", **facts)


def _weapon(ranger: TurnCharacter) -> str:
    sel = _stab(ranger, _wolf()).weapon_attack
    return str(sel.weapon_item_id)


def _attacked(ranger: TurnCharacter, target: Any, n: int = 0, weapon: str = "") -> str:
    """The turn record's *n*-th attack key of *ranger* (its dagger by default)."""
    used = [f"{riders.HORDE_ATTACK}{i}:x>y" for i in range(n)]
    return riders.horde_attack(used, weapon or _weapon(ranger), _ref(target))


def _unarmed(proposal: Any, option: str) -> Any:
    """*proposal* as an Unarmed Strike of *option* (economy reads only this)."""
    sel = proposal.weapon_attack.model_copy(update={"unarmed_strike": option})
    return proposal.model_copy(update={"weapon_attack": sel})


def test_a_horde_breaker_hunters_own_turn_attacks_are_recorded(
    selected: Any,
) -> None:
    wolf = _wolf()
    ranger = _hunter(selected, "horde_breaker")

    def keys(proposal: Any, *used: str) -> list[str]:
        uses = economy.costs(proposal, ranger, {}, _turn(ranger, _used(ranger, *used)))
        return [u.key for u in uses if u.key.startswith(riders.HUNTERS_PREY)]

    mark = riders.horde_attacked(_ref(wolf))
    # The creature, once, and the attack itself, in order.
    assert keys(_stab(ranger, wolf)) == [mark, _attacked(ranger, wolf)]
    first = _attacked(ranger, wolf)
    assert keys(_stab(ranger, wolf), mark, first) == [_attacked(ranger, wolf, 1)]
    # Every Unarmed Strike is "a melee attack" (rules-glossary.md:1493): its
    # creature counts as attacked, recorded as no weapon.
    for option in ("damage_option", "grapple_option", "shove_option"):
        assert keys(_unarmed(_stab(ranger, wolf), option)) == [
            mark,
            _attacked(ranger, wolf, weapon=riders.UNARMED),
        ]
    # A Colossus Slayer Hunter's uses are as before.
    other = _hunter(selected, "colossus_slayer")
    uses = economy.costs(_stab(other, wolf), other, {}, _turn(other))
    assert not any(u.key.startswith(riders.HUNTERS_PREY) for u in uses)


def test_horde_breaker_follows_an_attack_once_per_turn(selected: Any) -> None:
    ranger = _hunter(selected, "horde_breaker")
    wolf, second = _wolf(), _wolf()
    turn = _turn(
        ranger,
        _used(
            ranger,
            _roll_key(1, ranger),
            riders.horde_attacked(_ref(wolf)),
            _attacked(ranger, wolf),
        ),
    )
    # No action or attack roll of its own: its use, the new mark, the attack.
    uses = economy.costs(_horde(ranger, second), ranger, {}, turn)
    assert [u.key for u in uses] == [
        riders.HORDE_USE,
        riders.horde_attacked(_ref(second)),
        _attacked(ranger, second, 1),
    ]
    dice = Script([15, 2])
    _resolve(ranger, second, _horde(ranger, second), dice, turn)
    assert dice.calls == ["1d20", "1d4"]
    # Through the service: right after the attack (hit or miss), same weapon.
    result = _service(
        ranger, [wolf, second], _stab(ranger, wolf), _horde(ranger, second)
    )
    _, follow = result.proposals
    assert riders.HORDE_USE in _keys(follow) and follow.total is not None


def test_horde_breaker_follows_an_earlier_deliverys_attack(selected: Any) -> None:
    """First in its Turn, it follows the latest attack the turn's record holds,
    persisted from an earlier delivery of the same turn."""
    ranger = _hunter(selected, "horde_breaker")
    wolf, second = _wolf(), _wolf()
    earlier = _turn(
        ranger,
        _used(
            ranger,
            economy.ACTION,
            _roll_key(1, ranger),
            riders.horde_attacked(_ref(wolf)),
            _attacked(ranger, wolf),
        ),
    )
    result = _service(ranger, [wolf, second], _horde(ranger, second), document=earlier)
    (follow,) = result.proposals
    assert riders.HORDE_USE in _keys(follow) and follow.total is not None
    # Once on the turn: a turn whose record holds its use refuses another.
    used = _turn(ranger, (*earlier.uses, *_used(ranger, riders.HORDE_USE)))
    refused = _refusal(
        lambda: _service(ranger, [wolf, second], _horde(ranger, second), document=used)
    )
    assert riders.HORDE_USE in refused.detail or "already" in refused.detail


@pytest.mark.parametrize(
    ("case", "kind", "words"),
    [
        ("unstated", RefusalKind.MISSING_STATE, "within 5 feet"),
        ("far", RefusalKind.INVALID_SELECTION, "within 5 feet"),
        ("colossus", RefusalKind.INVALID_SELECTION, "Horde Breaker held"),
    ],
)
def test_horde_breaker_refuses_before_any_die(
    selected: Any, case: str, kind: RefusalKind, words: str
) -> None:
    second = _wolf()
    option = "colossus_slayer" if case == "colossus" else "horde_breaker"
    ranger = _hunter(selected, option)
    within = {"unstated": None, "far": False}.get(case, True)
    proposal = _horde(ranger, second, horde_breaker_within_5_feet=within)
    turn = _turn(ranger, _used(ranger, _roll_key(1, ranger)))
    refused = _no_die(lambda dice: _resolve(ranger, second, proposal, dice, turn))
    assert refused.kind is kind and words in refused.detail, refused.detail


@pytest.mark.parametrize(
    ("case", "words"),
    [
        ("no_attack", "latest attack this turn"),
        ("other_weapon", "same weapon"),
        ("unarmed", "same weapon"),
        ("attacked_earlier", "hasn't attacked this turn"),
        ("is_the_original", "hasn't attacked this turn"),
        ("off_turn", "own turns"),
    ],
)
def test_horde_breakers_turn_record_refuses_it(
    selected: Any, case: str, words: str
) -> None:
    wolf, second = _wolf(), _wolf()
    ranger = _hunter(selected, "horde_breaker")
    marked = riders.horde_attacked(_ref(wolf))
    trail = {
        "no_attack": (),
        "other_weapon": (marked, _attacked(ranger, wolf, weapon=str(uuid4()))),
        "unarmed": (marked, _attacked(ranger, wolf, weapon=riders.UNARMED)),
        # Second attacked first, by any attack (a Shove counts), then the wolf.
        "attacked_earlier": (
            riders.horde_attacked(_ref(second)),
            _attacked(ranger, second, weapon=riders.UNARMED),
            marked,
            _attacked(ranger, wolf, 1),
        ),
        "is_the_original": (
            riders.horde_attacked(_ref(second)),
            _attacked(ranger, second),
        ),
        "off_turn": (),
    }[case]
    turn = _turn(second) if case == "off_turn" else _turn(ranger, _used(ranger, *trail))
    refused = _refusal(lambda: economy.costs(_horde(ranger, second), ranger, {}, turn))
    assert refused.kind is RefusalKind.INVALID_SELECTION and words in refused.detail


@pytest.mark.parametrize("order", ["alone", "same_target", "twice"])
def test_horde_breaker_must_follow_an_attack_on_another_creature(
    selected: Any, order: str
) -> None:
    ranger = _hunter(selected, "horde_breaker")
    wolf, second, third = _wolf(), _wolf(), _wolf()
    proposals = {
        # Nothing in the turn's record to follow.
        "alone": [_horde(ranger, second)],
        "same_target": [_stab(ranger, wolf), _horde(ranger, wolf)],
        "twice": [
            _stab(ranger, wolf),
            _horde(ranger, second),
            _horde(ranger, third),
        ],
    }[order]
    refused = _refusal(lambda: _service(ranger, [wolf, second, third], *proposals))
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "Horde Breaker" in refused.detail


class _Map:
    """A placement stub: every pair *feet* apart; *hidden* hides them all."""

    def __init__(self, feet: int | None, hidden: bool = False) -> None:
        self._feet, self._hidden = feet, hidden

    def feet(self, _a: Any, _b: Any) -> int | None:
        return self._feet

    def hidden(self, _subjects: Any) -> bool:
        return self._hidden


def test_the_map_checks_horde_breakers_5_feet_from_the_original_target(
    selected: Any,
) -> None:
    ranger = _hunter(selected, "horde_breaker")
    wolf, second = _wolf(), _wolf()
    turn = _turn(
        ranger,
        _used(ranger, riders.horde_attacked(_ref(wolf)), _attacked(ranger, wolf)),
    )
    proposal = _horde(ranger, second)

    def check(placement: Any, document: Any = turn, *subjects: Any) -> None:
        riders.check_horde_map(
            proposal, document, subjects or (ranger, wolf, second), placement
        )

    refused = _refusal(lambda: check(_Map(10)))
    assert "10 feet from the original target" in refused.detail
    hidden = _refusal(lambda: check(_Map(10, hidden=True)))
    assert hidden.detail == "this action can't be resolved here yet"
    # Within 5 feet, no map, an unplaced pair or an original target not read
    # this Turn: the GameMaster's statement stands.
    check(_Map(5))
    check(None)
    check(_Map(None))
    check(_Map(10), turn, ranger, second)


def test_horde_breaker_is_made_with_a_weapon(selected: Any) -> None:
    ranger = _hunter(selected, "horde_breaker")
    second = _wolf()
    proposal = _unarmed(_horde(ranger, second), "damage_option")
    refused = _no_die(lambda dice: _resolve(ranger, second, proposal, dice))
    assert refused.kind is RefusalKind.INVALID_SELECTION


def test_a_rest_can_replace_the_hunters_prey_option(selected: Any) -> None:
    ranger = _hunter(selected, "colossus_slayer")
    state = ranger.stored.state
    _, swaps, held = rest._options(state, selected, RestKind.SHORT_REST, "take")
    assert riders.HUNTERS_PREY in swaps
    assert not any(riders.HUNTERS_PREY in n for n in held)
    effects, record = rest._prey_swap(ranger, Script([], ["horde_breaker"]))
    assert record["result"] == "replaced" and record["to"] == "horde_breaker"
    (effect,) = effects
    after = json.loads(effect.value_json)
    assert after["selected"] == [{"kind": "option", "option_key": "horde_breaker"}]
    _, kept = rest._prey_swap(ranger, Script([], ["keep"]))
    assert kept["result"] == "kept"
    # Untyped, the change stays held: named, not executed.
    untyped = _untyped(*_PREY)
    c27 = _hunter(untyped, "colossus_slayer")
    _, swaps, _ = rest._options(c27.stored.state, untyped, RestKind.SHORT_REST, "take")
    assert riders.HUNTERS_PREY not in swaps
