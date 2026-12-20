"""The Writer's damage lines report the acting character only, as rolled and
as taken (#231 M1; PR #256 review, both P2s).

Every case runs the real adjudication pass with scripted dice. Expected
text comes from the printed source and the script, never from the record's
own provenance:

* Black Dragon Wyrmling, Acid Breath: DC 11 Dexterity, 5d8 Acid, half on a
  success (``monsters-A-Z.md``:1576).
* Green Dragon Wyrmling, Poison Breath: DC 11 Constitution, 6d6 Poison,
  half on a success (:8090). A Dwarf resists Poison (Dwarven Resilience).
* Brown Bear: one Bite (+5, 1d8 + 3) and one Claw (+5, 1d4 + 3)
  (``animals.md``:782-786).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    DeathState,
    HitPoints,
    OriginSelection,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
    DiceResult,
    RollProposal,
    RollVisibility,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, own_damage
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_auras import WIZARD, _pc
from tests.pipeline.rpg.test_creature_attacks import _bite, _ref
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_weapon_attacks import _creature

GREEN = "monsters.green_dragons.green_dragon_wyrmling"


def _pc_at(
    hp: int,
    *,
    maximum: int | None = None,
    temporary: int = 0,
    species: str | None = None,
    dying: bool = False,
) -> Any:
    pc = _pc(WIZARD, 3, conditions=(ConditionKind.UNCONSCIOUS,) if dying else ())
    update: dict[str, Any] = {
        "hit_points": HitPoints(current=hp, maximum=maximum or hp, temporary=temporary)
    }
    if species is not None:
        update["species"] = OriginSelection(record_key=f"character_origins.{species}")
    if dying:
        update["death_state"] = DeathState(
            successes=0, failures=0, stable=False, dead=False
        )
    state = pc.stored.state.model_copy(update=update)
    return dataclasses.replace(pc, stored=dataclasses.replace(pc.stored, state=state))


def _dice(d20s: list[int], others: int) -> MagicMock:
    """Each d20 the next queued face; every other die's total *others*."""
    dice = MagicMock()

    def roll(expression: str) -> DiceResult:
        if "d20" in expression:
            face = d20s.pop(0)
            return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)
        return DiceResult(expression=expression, raw_rolls=(others,), chosen=others)

    dice.roll.side_effect = roll
    return dice


def _turn(
    creature: Any,
    actor: Any,
    proposals: list[RollProposal],
    dice: MagicMock,
    *others: Any,
) -> Any:
    """The real pass on *creature*'s turn; *actor* is the acting character."""
    by_id = {str(s.subject_id): s for s in (creature, actor, *others)}
    document = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="creature", subject_id=creature.subject_id),
            instance=1,
        ),
        next_instance=2,
    )
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _s, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _s: StoredCoordination(_STORY_ID, 0, document),
        aura_loader=lambda _s: [],
    )
    return service.adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        actor,
        dice,
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )


def _summaries(result: Any) -> list[str]:
    return [v.player_facing_summary for v in result.writer_views]


def _hp_set(result: Any, subject: Any) -> list[int]:
    return [
        json.loads(e.value_json)
        for r in result.proposals
        for e in r.sheet_effects
        if e.target == "current_hp" and e.subject_id == subject.subject_id
    ]


# -- Identity: only the acting character is "you" (P2 #1) --------------------


@pytest.mark.parametrize(
    "actor_first", [True, False], ids=["actor-first", "ally-first"]
)
def test_an_area_hit_tells_only_the_actors_damage_and_hit_points(
    actor_first: bool,
) -> None:
    """Actor 20 HP saves (19: half of 10 is 5), ally 40 HP fails (2: 10)."""
    actor, ally, dragon = _pc_at(20), _pc_at(40), _wyrmling()
    order, faces = ((actor, ally), [19, 2]) if actor_first else ((ally, actor), [2, 19])
    result = _turn(dragon, actor, [_breath(dragon, *order)], _dice(faces, 10), ally)
    # The arithmetic itself: 20 → 15 and 40 → 30.
    assert (_hp_set(result, actor), _hp_set(result, ally)) == ([15], [30])
    assert _summaries(result) == [
        "Acid Breath. You took 5 damage (rolled 10; halved to 5). "
        "Your Hit Points: 20 → 15."
    ]
    told = " ".join(_summaries(result))
    for ally_value in ("took 10", "40", "30"):
        assert ally_value not in told, (ally_value, told)


def test_an_ally_only_hit_tells_the_writer_no_damage() -> None:
    actor, ally, dragon = _pc_at(20), _pc_at(40), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, ally)], _dice([2], 10), ally)
    assert _hp_set(result, ally) == [30]
    assert _summaries(result) == ["Acid Breath"]


def test_a_hidden_hit_tells_the_writer_nothing() -> None:
    actor, ally, dragon = _pc_at(20), _pc_at(40), _wyrmling()
    breath = _breath(dragon, actor, ally).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    result = _turn(dragon, actor, [breath], _dice([19, 2], 10), ally)
    assert (_hp_set(result, actor), _hp_set(result, ally)) == ([15], [30])
    assert _summaries(result) == ["The scene continues."]


def test_no_actor_tells_no_damage() -> None:
    """A view built without the acting character (or a record stored before
    hits named their character) says no "you" at all."""
    actor, dragon = _pc_at(20), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    [record] = result.proposals
    assert own_damage(record, None) == []
    facts = json.loads(record.modifiers_json)
    del facts["targets"][0]["damage"]["character_id"]
    older = record.model_copy(update={"modifiers_json": json.dumps(facts)})
    assert own_damage(older, actor.subject_id) == []


# -- The roll before the save (P2 #2) ----------------------------------------


def test_a_failed_save_takes_the_roll_in_full() -> None:
    actor, dragon = _pc_at(20), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    assert _summaries(result) == [
        "Acid Breath. You took 10 damage (rolled 10). Your Hit Points: 20 → 10."
    ]


@pytest.mark.parametrize(
    ("face", "line", "after"),
    [
        # Failure: 10 Poison, resisted to 5.
        (2, "You took 5 damage (rolled 10; Resistance applied).", 15),
        # Success: halved to 5, then resisted to 2.
        (19, "You took 2 damage (rolled 10; halved to 5; Resistance applied).", 18),
    ],
    ids=["failed-save", "successful-save"],
)
def test_a_resisted_breath_names_the_roll_the_save_and_the_resistance(
    face: int, line: str, after: int
) -> None:
    actor = _pc_at(20, species="dwarf")
    dragon = _creature(GREEN, hp=33)
    unspent = dragon.stored.state.model_copy(update={"usage_counters": ()})
    dragon = dataclasses.replace(
        dragon, stored=dataclasses.replace(dragon.stored, state=unspent)
    )
    breath = RollProposal(
        check_label="Poison Breath",
        subsystem_tag="breath",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(dragon), entry="Poison Breath", targets=(_ref(actor),)
        ),
    )
    result = _turn(dragon, actor, [breath], _dice([face], 10))
    assert _hp_set(result, actor) == [after]
    assert _summaries(result) == [
        f"Poison Breath. {line} Your Hit Points: 20 → {after}."
    ]


# -- Sibling paths: repeated hits, temporary HP, zero Hit Points ------------


def test_repeated_hits_each_tell_their_own_before_and_after() -> None:
    """Brown Bear Bite then Claw, both hitting (18 + 5): each die 2, so
    2 + 3 = 5 a hit: 20 → 15 → 10."""
    actor, bear = _pc_at(20), _creature("animals.brown_bear", hp=34)
    proposals = [
        _bite(bear, actor, entry=e, multiattack=True) for e in ("Bite", "Claw")
    ]
    result = _turn(bear, actor, proposals, _dice([18, 18], 2))
    assert _summaries(result) == [
        "Bite: rolled 23, — success. You took 5 damage (rolled 5). "
        "Your Hit Points: 20 → 15.",
        "Claw: rolled 23, — success. You took 5 damage (rolled 5). "
        "Your Hit Points: 15 → 10.",
    ]


def test_temporary_hit_points_that_absorb_a_hit_are_told() -> None:
    actor, dragon = _pc_at(20, temporary=12), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    assert _summaries(result) == [
        "Acid Breath. You took 10 damage (rolled 10). Your Hit Points: 20 → 20. "
        "Your temporary Hit Points: 12 → 2."
    ]


def test_temporary_hit_points_spent_before_hit_points_are_told() -> None:
    actor, dragon = _pc_at(20, temporary=4), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    assert _summaries(result) == [
        "Acid Breath. You took 10 damage (rolled 10). Your Hit Points: 20 → 14. "
        "Your temporary Hit Points: 4 → 0."
    ]


def test_a_drop_to_zero_says_unconscious() -> None:
    actor, dragon = _pc_at(8, maximum=20), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    assert _summaries(result) == [
        "Acid Breath. You took 10 damage (rolled 10). You drop to 0 Hit Points "
        "and fall Unconscious. Your Hit Points: 8 → 0."
    ]


def test_massive_damage_says_the_character_dies() -> None:
    """5 of 5 HP, 10 damage: the 5 left over reaches the maximum."""
    actor, dragon = _pc_at(5), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    assert _summaries(result) == [
        "Acid Breath. You took 10 damage (rolled 10). You die. "
        "Your Hit Points: 5 → 0."
    ]


def test_damage_at_zero_tells_the_failed_death_save() -> None:
    """Unconscious at 0 of 20: 10 damage is one death-save failure."""
    actor, dragon = _pc_at(0, maximum=20, dying=True), _wyrmling()
    result = _turn(dragon, actor, [_breath(dragon, actor)], _dice([2], 10))
    assert _summaries(result) == [
        "Acid Breath. You took 10 damage (rolled 10). Your Hit Points: 0 → 0. "
        "Death Saving Throw failures: 1."
    ]
