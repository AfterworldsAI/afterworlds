"""CRD Issue 15d (#231) — a creature's rest, as the GameMaster names it.

The GameMaster names the resting creature in ``subject`` and attests its
time and activity; code runs the same typed rest episode as a character's
and gives back the stat-block uses the typed limited-usage notations return
(``monsters.md``:427-433): Recharge on a Short or Long Rest, X/Day on a Long
Rest. A creature that never recorded its uses keeps them unknown until a
rest gives every one of them back.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind, DamageType
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ConditionInstance,
    CreatureState,
    GrantSource,
    SubjectReference,
    TurnCoordination,
    UsageCounter,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg import creature_effects, damage, economy, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, _initiative_stops
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_rest import CALM, DECLINE, HOUR, SLEPT, _barb, _step
from tests.pipeline.rpg.test_weapon_attacks import _creature

VROCK = "monsters.vrock.vrock"  # Spores (Recharge 6), Stunning Screech (1/Day)
WYRMLING = "monsters.black_dragons.black_dragon_wyrmling"  # Acid Breath only
ADULT = "monsters.black_dragons.adult_black_dragon"  # with legendary uses


def _counter(template: str, entry: str, maximum: int = 1) -> UsageCounter:
    return UsageCounter(
        counter_id=f"{template}/{entry}",
        source=GrantSource(record_key=template),
        maximum=maximum,
        expended=maximum,
    )


def _vrock(*spent: str, hp: int = 60, counters: bool = True) -> TurnCreature:
    """A stored Vrock (104 Hit Points) at *hp*, its *spent* entries used."""
    return _with(
        _creature(VROCK, hp=104),
        hp,
        tuple(_counter(VROCK, e) for e in spent) if counters else None,
    )


def _with(
    creature: TurnCreature, hp: int, counters: tuple[UsageCounter, ...] | None
) -> TurnCreature:
    state = creature.stored.state
    assert state.hit_points is not None
    state = state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(update={"current": hp}),
            "usage_counters": counters,
        }
    )
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


def _about(creature: TurnCreature) -> dict[str, Any]:
    return {"subject": SubjectRef(kind="creature", subject_id=creature.subject_id)}


def _resolve(
    creature: TurnCreature, proposal: Any, actor: TurnCharacter | None = None
) -> Any:
    actor = actor or _barb()
    subjects: dict[tuple[str, str], Any] = {
        ("creature", str(creature.subject_id)): creature
    }
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, actor, subjects)
    return adapter.resolve_roll(proposal, actor, None, MagicMock(), False, subjects)


def _run(creature: TurnCreature, proposal: Any) -> tuple[TurnCreature, Any]:
    record = _resolve(creature, proposal)
    # Every effect is the resting creature's own: nobody else changes.
    assert {(e.subject_kind, e.subject_id) for e in record.sheet_effects} == {
        ("creature", creature.subject_id)
    }
    state = apply_effects(creature.stored.state, record.sheet_effects)
    # As a reload reads it.
    state = CreatureState.model_validate_json(state.model_dump_json())
    return (
        dataclasses.replace(
            creature, stored=dataclasses.replace(creature.stored, state=state)
        ),
        record,
    )


def _refused(kind: RefusalKind, creature: TurnCreature, proposal: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(creature, proposal)
    assert caught.value.kind is kind, caught.value
    return str(caught.value)


def _start(creature: TurnCreature, kind: str) -> TurnCreature:
    after, _ = _run(creature, _step("start", rest=kind, **_about(creature)))
    return after


def _short(creature: TurnCreature, seconds: int = HOUR) -> Any:
    return _step("finish", "rest-1.1", seconds, **DECLINE, **CALM, **_about(creature))


def _long(creature: TurnCreature, segment: str = "rest-1.1") -> Any:
    return _step("finish", segment, 8 * HOUR, **SLEPT, **_about(creature))


def _spent(creature: TurnCreature) -> dict[str, int]:
    return {
        c.counter_id.rsplit("/", 1)[-1]: c.expended
        for c in creature.stored.state.usage_counters or ()
    }


def _hp(creature: TurnCreature) -> int:
    hp = creature.stored.state.hit_points
    assert hp is not None
    return hp.current


# ---------------------------------------------------------------------------
# What a rest gives back
# ---------------------------------------------------------------------------


def test_a_short_rest_gives_back_a_recharge_and_a_long_rest_the_daily_use() -> None:
    vrock = _start(_vrock("Spores", "Stunning Screech"), "short")
    assert vrock.stored.state.rest_anchors is not None
    rested, record = _run(vrock, _short(vrock))
    assert _spent(rested) == {"Spores": 0, "Stunning Screech": 1}
    assert _hp(rested) == 60  # a Short Rest restores no Hit Points here
    provenance = json.loads(record.modifiers_json)
    assert provenance["subject"]["subject_id"] == str(vrock.subject_id)
    assert provenance["uses"] == [
        {"counter": f"{VROCK}/Spores", "expended_before": 1, "expended_after": 0}
    ]
    assert f"source:{VROCK}" in provenance["authorities"]
    assert "source:monsters.parts_of_a_stat_block" in provenance["authorities"]
    # The screech is still spent until a Long Rest.
    with pytest.raises(AdjudicationRefusal, match="daily uses are spent"):
        creature_effects.usable(rested, "Stunning Screech")
    slept, record = _run(_start(rested, "long"), _long(rested, "rest-2.1"))
    assert _spent(slept) == {"Spores": 0, "Stunning Screech": 0}
    assert _hp(slept) == 104
    assert json.loads(record.modifiers_json)["hit_points"] == {
        "before": 60,
        "after": 104,
    }
    creature_effects.usable(slept, "Stunning Screech")


def test_the_rest_is_timed_named_once_and_never_resets_twice() -> None:
    vrock = _start(_vrock("Spores"), "short")
    assert "needs 3600 seconds" in _refused(
        RefusalKind.INVALID_SELECTION, vrock, _short(vrock, HOUR - 1)
    )
    rested, record = _run(vrock, _short(vrock))
    # The record applied again changes nothing; the step proposed again is
    # refused, as no rest runs.
    again = apply_effects(rested.stored.state, record.sheet_effects)
    assert again == rested.stored.state
    assert "no rest in progress" in _refused(
        RefusalKind.INVALID_SELECTION, rested, _short(rested)
    )
    # A use spent after the rest stays spent: no rest is running to reset it.
    spent = _with(rested, 60, (_counter(VROCK, "Spores"),))
    _refused(RefusalKind.INVALID_SELECTION, spent, _short(spent))


def test_the_gamemasters_scene_shows_the_creatures_rest_in_progress() -> None:
    # The rest-n.k each later step names is read from the creature's scene.
    vrock = _start(_vrock("Spores"), "short")
    [_, shown] = json.loads(scene.render(_barb(), [vrock], None).split("\n", 1)[1])[
        "subjects"
    ]
    assert shown["rests"]["episode"]["segment"] == "rest-1.1"


def test_the_gamemaster_answers_for_the_creature_and_untyped_benefits_refuse() -> None:
    vrock = _start(_vrock("Spores"), "short")
    no_answer = _step("finish", "rest-1.1", HOUR, **CALM, **_about(vrock))
    assert "Hit Point Dice" in _refused(RefusalKind.INVALID_SELECTION, vrock, no_answer)
    spend = _step(
        "finish", "rest-1.1", HOUR, hit_point_dice="spend", **CALM, **_about(vrock)
    )
    assert "spends Hit Point Dice" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, vrock, spend
    )
    options = _step(
        "finish", "rest-1.1", HOUR, rest_options="decline", **DECLINE, **CALM,
        **_about(vrock),
    )  # fmt: skip
    assert "no optional change" in _refused(
        RefusalKind.INVALID_SELECTION, vrock, options
    )
    sleeping = _start(_vrock(), "long")
    hurt = sleeping.stored.state.hit_points
    assert hurt is not None
    temporary = dataclasses.replace(
        sleeping,
        stored=dataclasses.replace(
            sleeping.stored,
            state=sleeping.stored.state.model_copy(
                update={"hit_points": hurt.model_copy(update={"temporary": 5})}
            ),
        ),
    )
    assert "temporary Hit Points" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, temporary, _long(temporary)
    )


def test_a_creatures_long_rest_removes_one_exhaustion_level() -> None:
    """CRD Issue 15d M2, P0-01, the creature path: the same typed removal
    as a character's, recorded in the creature's own effects; dehydration's
    level alone refuses by name."""
    tired = ConditionInstance(
        instance_id="ex",
        condition=ConditionKind.EXHAUSTION,
        visibility=ConditionVisibility.VISIBLE,
        level=3,
    )

    resting = _start(_vrock(), "long")

    def exhausted(*conditions: ConditionInstance) -> TurnCreature:
        state = resting.stored.state.model_copy(update={"conditions": conditions})
        return dataclasses.replace(
            resting, stored=dataclasses.replace(resting.stored, state=state)
        )

    slept, record = _run(exhausted(tired), _long(resting))
    assert [(c.instance_id, c.level) for c in slept.stored.state.conditions or ()] == [
        ("ex", 2)
    ]
    assert json.loads(record.modifiers_json)["exhaustion"]["level_after"] == 2
    thirst = tired.model_copy(
        update={"source": GrantSource(record_key="glossary.dehydration")}
    )
    assert "dehydration or malnutrition" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, exhausted(thirst), _long(resting)
    )


def test_only_a_creature_of_the_story_is_named_and_never_a_dead_one() -> None:
    vrock = _vrock()
    named_character = _step(
        "start",
        rest="short",
        subject=SubjectRef(kind="character", subject_id=_barb().subject_id),
    )
    assert "names a creature" in _refused(
        RefusalKind.INVALID_SELECTION, vrock, named_character
    )
    stranger = _vrock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            _step("start", rest="short", **_about(stranger)), _barb(), {}
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    state = vrock.stored.state
    assert state.death_state is not None
    dead = dataclasses.replace(
        vrock,
        stored=dataclasses.replace(
            vrock.stored,
            state=state.model_copy(
                update={
                    "death_state": state.death_state.model_copy(update={"dead": True})
                }
            ),
        ),
    )
    assert "the creature is dead" in _refused(
        RefusalKind.INVALID_SELECTION,
        dead,
        _step("start", rest="short", **_about(dead)),
    )


# ---------------------------------------------------------------------------
# Interruptions, other subjects, combat
# ---------------------------------------------------------------------------


def test_damage_and_initiative_stop_the_creatures_own_rest() -> None:
    vrock = _start(_vrock("Spores", "Stunning Screech"), "long")
    taken = damage.take_damage(vrock, 3, DamageType.SLASHING, critical=False)
    [mark] = [e for e in taken.effects if e.target == "rest_anchors"]
    assert (mark.subject_kind, mark.subject_id) == ("creature", vrock.subject_id)
    assert json.loads(mark.value_json)["episode"]["stopped_by"] == "taking_damage"
    ref = SubjectRef(kind="creature", subject_id=vrock.subject_id)
    subjects: dict[tuple[str, str], Any] = {("creature", str(vrock.subject_id)): vrock}
    [rolled] = _initiative_stops((ref,), _barb(), subjects)
    assert json.loads(rolled.value_json)["episode"]["stopped_by"] == (
        "rolling_initiative"
    )
    hit = dataclasses.replace(
        vrock,
        stored=dataclasses.replace(
            vrock.stored, state=apply_effects(vrock.stored.state, (mark,))
        ),
    )
    # Settled after a fresh hour: a Long Rest interrupted confers a Short
    # Rest's benefits, so Spores comes back and the screech does not.
    settled, record = _run(
        hit, _step("interrupt", "rest-1.1", HOUR, **DECLINE, **_about(hit))
    )
    assert json.loads(record.modifiers_json)["recorded_by"] == "application"
    assert _spent(settled) == {"Spores": 0, "Stunning Screech": 1}
    # Under the hour: nothing comes back.
    early = _start(_vrock("Spores"), "long")
    early_hit = dataclasses.replace(
        early,
        stored=dataclasses.replace(
            early.stored,
            state=apply_effects(
                early.stored.state,
                damage.take_damage(
                    early, 1, DamageType.SLASHING, critical=False
                ).effects,
            ),
        ),
    )
    stopped, _ = _run(
        early_hit, _step("interrupt", "rest-1.1", HOUR - 1, **_about(early_hit))
    )
    assert _spent(stopped) == {"Spores": 1}


def test_another_creature_and_the_character_are_not_touched() -> None:
    resting, other = _start(_vrock("Spores"), "short"), _vrock("Spores")
    record = _resolve(resting, _short(resting))
    assert {e.subject_id for e in record.sheet_effects} == {resting.subject_id}
    # The other Vrock has no running rest for damage or Initiative to stop.
    hit = damage.take_damage(other, 1, DamageType.SLASHING, critical=False)
    assert all(e.target != "rest_anchors" for e in hit.effects)
    barbarian = _barb()
    assert (
        _initiative_stops(
            (SubjectRef(kind="creature", subject_id=other.subject_id),),
            barbarian,
            {("creature", str(other.subject_id)): other},
        )
        == ()
    )


def test_a_creature_rests_outside_combat_and_any_turn() -> None:
    vrock, barbarian = _vrock("Spores"), _barb()
    subjects: dict[tuple[str, str], Any] = {("creature", str(vrock.subject_id)): vrock}
    proposal = _step("start", rest="short", **_about(vrock))
    assert economy.costs(proposal, barbarian, subjects, TurnCoordination()) == []
    turn = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="creature", subject_id=vrock.subject_id),
            instance=2,
        ),
        next_instance=3,
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        economy.costs(proposal, barbarian, subjects, turn)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


# ---------------------------------------------------------------------------
# A creature that never recorded its uses
# ---------------------------------------------------------------------------


def test_unrecorded_uses_stay_unknown_until_a_rest_gives_every_one_back() -> None:
    vrock = _start(_vrock(counters=False), "short")
    rested, record = _run(vrock, _short(vrock))
    # Spores would come back but the screech would not: still unknown.
    assert rested.stored.state.usage_counters is None
    assert json.loads(record.modifiers_json)["uses_recorded"] is False
    with pytest.raises(AdjudicationRefusal) as caught:
        creature_effects.usable(rested, "Stunning Screech")
    assert caught.value.kind is RefusalKind.MISSING_STATE
    # A Long Rest gives every counted use back: recorded, none spent.
    slept, record = _run(_start(rested, "long"), _long(rested, "rest-2.1"))
    assert slept.stored.state.usage_counters == ()
    assert json.loads(record.modifiers_json)["uses_recorded"] is True
    creature_effects.usable(slept, "Stunning Screech")
    creature_effects.usable(slept, "Spores")


def test_a_recharge_only_creature_is_known_after_a_short_rest() -> None:
    dragon = _with(_creature(WYRMLING, hp=33), 33, None)
    rested, _ = _run(_start(dragon, "short"), _short(dragon))
    assert rested.stored.state.usage_counters == ()


def test_legendary_uses_keep_an_unrecorded_creature_unknown() -> None:
    adult = _with(_creature(ADULT, hp=195), 195, None)
    slept, record = _run(_start(adult, "long"), _long(adult))
    assert slept.stored.state.usage_counters is None
    assert json.loads(record.modifiers_json)["uses_recorded"] is False


def test_uses_are_recorded_whole_only_for_an_unrecorded_creature() -> None:
    from afterworlds.models.rpg import SheetEffect

    vrock = _vrock("Spores")
    whole = SheetEffect(
        target="usage_counters",
        operation="set",
        value_json="[]",
        subject_kind="creature",
        subject_id=vrock.subject_id,
    )
    with pytest.raises(ValueError, match="already records spent uses"):
        apply_effects(vrock.stored.state, (whole,))
    with pytest.raises(ValueError, match="only a creature"):
        apply_effects(_barb().stored.state, (whole,))
    fresh = _vrock(counters=False)
    assert apply_effects(fresh.stored.state, (whole,)).usage_counters == ()


def test_a_creature_document_without_rests_still_loads() -> None:
    stored = _vrock().stored.state.model_dump(mode="json")
    stored.pop("rest_anchors")
    assert CreatureState.model_validate(stored).rest_anchors is None
