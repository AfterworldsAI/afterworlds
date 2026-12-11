"""Finishing a Short or Long Rest — CRD Issue 15d (#231).

Every case runs on the recorded, selected C18 through the adapter, with the
sheet effects applied as the store would: Rage's typed regain (one use on a
Short Rest, all on a Long Rest), a standing Rage ended before the regain,
the Long Rest's typed Hit Point restoration and 16-hour interval, the rest
consumed once, and each untyped benefit that would change the character
refused before any effect.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ActiveTurn,
    ConditionInstance,
    GrantSource,
    RestAnchors,
    TurnCoordination,
    UsageCounter,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import LifecycleAttestation, RollProposal
from afterworlds.pipeline.rpg import economy, rage
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import (
    _applied,
    _barbarian,
    _me,
    _rages,
    _resolve,
    _with_state,
)


def _rest(
    kind: str = "short",
    instance: str = "rest-1",
    dice: str | None = "decline",
    since: int | None = None,
) -> RollProposal:
    return RollProposal(
        check_label="Rest",
        subsystem_tag="rest",
        visibility=RollVisibility.SHOWN,
        operation="rest",
        rest=kind,  # type: ignore[arg-type]
        hit_point_dice=dice if kind == "short" else None,  # type: ignore[arg-type]
        attestation=LifecycleAttestation(instance_id=instance, elapsed_seconds=since),
    )


def _refused(kind: RefusalKind, character: TurnCharacter, proposal: Any) -> str:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(character, proposal)
    assert caught.value.kind is kind, caught.value
    return str(caught.value)


def _hurt(character: TurnCharacter, current: int) -> TurnCharacter:
    hp = character.stored.state.hit_points
    assert hp is not None
    return _with_state(character, hit_points=hp.model_copy(update={"current": current}))


def test_a_short_rest_gives_back_one_rage_and_is_recorded() -> None:
    barbarian = _hurt(_barbarian(expended=3), 5)
    record = _resolve(barbarian, _rest())
    after = _applied(barbarian, record)
    assert _rages(after).expended == 2
    hp = after.stored.state.hit_points
    assert hp is not None and hp.current == 5  # a Short Rest restores none
    assert after.stored.state.rest_anchors == RestAnchors(
        last_short_rest_marker="rest-1"
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["uses"] == [
        {
            "counter": _rages(barbarian).counter_id,
            "expended_before": 3,
            "expended_after": 2,
        }
    ]
    assert record.raw_rolls == ()


def test_a_long_rest_gives_back_every_rage_and_all_hit_points() -> None:
    barbarian = _hurt(_barbarian(expended=3), 5)
    after = _applied(barbarian, _resolve(barbarian, _rest("long")))
    hp = after.stored.state.hit_points
    assert hp is not None and hp.current == hp.maximum
    assert _rages(after).expended == 0
    assert after.stored.state.rest_anchors == RestAnchors(
        last_long_rest_marker="rest-1"
    )


def test_a_rest_with_nothing_spent_records_only_the_rest() -> None:
    barbarian = _barbarian()
    record = _resolve(barbarian, _rest())
    assert [e.target for e in record.sheet_effects] == ["rest_anchors"]


def test_the_same_rest_is_finished_once() -> None:
    barbarian = _barbarian(expended=3)
    once = _applied(barbarian, _resolve(barbarian, _rest()))
    detail = _refused(RefusalKind.INVALID_SELECTION, once, _rest())
    assert "already finished" in detail
    twice = _applied(once, _resolve(once, _rest(instance="rest-2")))
    assert _rages(twice).expended == 1


def test_a_standing_rage_ends_before_its_uses_come_back() -> None:
    barbarian = _barbarian(raging=True, expended=1)
    record = _resolve(barbarian, _rest())
    assert [(e.target, e.operation) for e in record.sheet_effects] == [
        ("rage", "end_effect"),
        ("usage_counter", "set"),
        ("rest_anchors", "set"),
    ]
    after = _applied(barbarian, record)
    assert rage.active(after) is None and _rages(after).expended == 0
    assert json.loads(record.modifiers_json)["rage_ended"] == "rage-1"


def test_the_player_is_asked_about_hit_point_dice_on_a_short_rest() -> None:
    barbarian = _hurt(_barbarian(), 5)
    assert "ask the player" in _refused(
        RefusalKind.INVALID_SELECTION, barbarian, _rest(dice=None)
    )
    assert "Hit Point Dice" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, barbarian, _rest(dice="spend")
    )
    bad = _rest("long").model_copy(update={"hit_point_dice": "decline"})
    _refused(RefusalKind.INVALID_SELECTION, barbarian, bad)


def test_a_rest_at_0_hit_points_or_unconscious_is_refused() -> None:
    # The 1-Hit-Point start is prose on C18: refused as untyped, not ruled.
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _hurt(_barbarian(), 0), _rest()
    )
    assert "prose" in detail
    unconscious = ConditionInstance(
        instance_id="ko",
        condition=ConditionKind.UNCONSCIOUS,
        visibility=ConditionVisibility.VISIBLE,
    )
    _refused(
        RefusalKind.INVALID_SELECTION, _barbarian(conditions=(unconscious,)), _rest()
    )


def test_a_long_rest_waits_the_typed_16_hours_after_the_last() -> None:
    rested = _with_state(
        _barbarian(expended=2),
        rest_anchors=RestAnchors(last_long_rest_marker="night-1"),
    )
    assert "attest" in _refused(RefusalKind.MISSING_STATE, rested, _rest("long"))
    _refused(RefusalKind.INVALID_SELECTION, rested, _rest("long", since=16 * 3600 - 1))
    after = _applied(rested, _resolve(rested, _rest("long", since=16 * 3600)))
    assert _rages(after).expended == 0
    # Never timed from a Long Rest the character does not record.
    _refused(
        RefusalKind.INVALID_SELECTION, _barbarian(), _rest("long", since=16 * 3600)
    )


EXHAUSTED = ConditionInstance(
    instance_id="ex",
    condition=ConditionKind.EXHAUSTION,
    visibility=ConditionVisibility.VISIBLE,
    level=1,
)


def _temporary(character: TurnCharacter) -> TurnCharacter:
    hp = character.stored.state.hit_points
    assert hp is not None
    return _with_state(character, hit_points=hp.model_copy(update={"temporary": 3}))


def _spent_dice(character: TurnCharacter) -> TurnCharacter:
    pools = character.stored.state.hit_point_dice or ()
    assert pools
    return _with_state(
        character,
        hit_point_dice=(pools[0].model_copy(update={"expended": 1}), *pools[1:]),
    )


@pytest.mark.parametrize(
    ("make", "needle"),
    [
        (_temporary, "temporary Hit Points"),
        (_spent_dice, "spent Hit Point Dice"),
        (lambda c: _barbarian(conditions=(EXHAUSTED,)), "Exhaustion"),
    ],
)
def test_untyped_long_rest_benefits_refuse_by_name_but_a_short_rest_runs(
    make: Any, needle: str
) -> None:
    character = make(_barbarian(expended=1))
    detail = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, character, _rest("long"))
    assert needle in detail and "nothing was written" in detail
    after = _applied(character, _resolve(character, _rest()))
    assert _rages(after).expended == 0


def test_a_use_whose_recovery_is_not_typed_refuses_by_name() -> None:
    barbarian = _barbarian()
    other = UsageCounter(
        counter_id="classes.fighter:second_wind",
        source=GrantSource(record_key="classes.fighter"),
        entitlement_key="second_wind",
        maximum=2,
        expended=1,
    )
    counters = (*(barbarian.stored.state.usage_counters or ()), other)
    spent = _with_state(barbarian, usage_counters=counters)
    assert "classes.fighter:second_wind" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, spent, _rest()
    )
    # Unspent, it changes nothing and the rest runs.
    unspent = _with_state(
        barbarian,
        usage_counters=(*counters[:-1], other.model_copy(update={"expended": 0})),
    )
    _resolve(unspent, _rest())


def test_another_active_effect_refuses_the_rest() -> None:
    barbarian = _barbarian()
    sap = ActiveEffect(
        instance_id="sap-1",
        source=GrantSource(record_key="equipment.weapons.sap", component_key="sap"),
        concentration=False,
    )
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _with_state(barbarian, active_effects=(sap,)),
        _rest(),
    )


def test_a_house_rule_on_the_feature_refuses_its_regain_while_not_raging() -> None:
    """The regain rests on the feature record holding ``feature_uses``, not
    only on the class: an override there is refused as an override."""
    from tests.pipeline.rpg.test_rage import c18_index

    touched = dataclasses.replace(c18_index(), overridden=frozenset({rage.RAGE}))
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _barbarian(expended=1, index=touched),
        _rest(),
    )
    assert f"an override changed {rage.RAGE}" in detail


def test_a_rest_is_not_finished_in_combat_or_on_a_turn() -> None:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    barbarian = _barbarian(expended=1)
    assert economy.costs(_rest(), barbarian, {}, TurnCoordination()) == []
    turn = TurnCoordination(
        active=ActiveTurn(subject=_me(barbarian), instance=2), next_instance=3
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        economy.costs(_rest(), barbarian, {}, turn)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_rest_names_nothing_else() -> None:
    barbarian = _barbarian()
    _refused(
        RefusalKind.INVALID_SELECTION,
        barbarian,
        _rest().model_copy(update={"rage": "enter"}),
    )
    _refused(
        RefusalKind.INVALID_SELECTION,
        barbarian,
        _rest().model_copy(update={"attestation": None}),
    )
    # A rage names no rest.
    from tests.pipeline.rpg.test_rage import _rage

    _refused(
        RefusalKind.INVALID_SELECTION,
        barbarian,
        _rage().model_copy(update={"rest": "short"}),
    )


def test_a_long_rest_restores_hit_points_only_through_the_typed_healing() -> None:
    barbarian = _hurt(_barbarian(), 1)
    record = _resolve(barbarian, _rest("long"))
    (hp,) = [e for e in record.sheet_effects if e.target == "current_hp"]
    state_hp = barbarian.stored.state.hit_points
    assert state_hp is not None
    assert (hp.operation, json.loads(hp.value_json)) == ("set", state_hp.maximum)
    assert json.loads(record.modifiers_json)["hit_points"] == {
        "before": 1,
        "after": state_hp.maximum,
    }
    assert dataclasses.is_dataclass(barbarian)
