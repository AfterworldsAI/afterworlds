"""CRD Issue 15d (#231 M1), C24, on ordinary delivered Turns: a Champion
enters an encounter (Remarkable Athlete's Initiative Advantage) and its turn
begins with Heroic Warrior's question (taken or declined) or Heroic Rally's
regain; a Thaumaturge's Religion check carries its bonus.

Through the orchestrator, the real adjudication pass and the real
action-resolution sequence (``test_reroll_turn._world``), on the recorded,
selected C24 (``test_champion_c24.c24_index`` asserts the recorded facts).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import GrantSource, SpellAccess
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import checks, rerolls
from afterworlds.pipeline.rpg.grants import ability_score
from afterworlds.pipeline.rpg.models import ActionResolutionError
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_rage_turn import _start_encounter
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _audit,
    _delivered,
    _edge,
    _World,
    faces,
)
from tests.pipeline.rpg.test_champion_c24 import (
    CHAMPION,
    TACTICAL_MIND,
    THAUM,
    c24_index,
)
from tests.services.dnd5e_state.builders import complete_character, legal_character

StateOf = Callable[[AuthorityIndex], Any]


def _champion(level: int, *, hp: int | None = None, inspired: bool = False) -> StateOf:
    def build(index: AuthorityIndex) -> Any:
        state = legal_character(index, "classes.fighter", level, subclass=CHAMPION)
        points = state.hit_points
        assert points is not None
        if hp is not None:
            points = points.model_copy(update={"current": hp, "maximum": 100})
        return state.model_copy(
            update={"hit_points": points, "heroic_inspiration": inspired}
        )

    return build


def _thaumaturge(index: AuthorityIndex) -> Any:
    state = complete_character(index, "classes.cleric", 1)
    access = SpellAccess(
        pool_id="thaumaturge-cantrip",
        spell_record_key="spells.guidance",
        mode="cantrip_known",
        source=GrantSource(record_key=THAUM[0], component_key=THAUM[1]),
    )
    return state.model_copy(
        update={"spell_access": (*(state.spell_access or ()), access)}
    )


@pytest.fixture()
def opened(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    worlds: list[_World] = []

    def open_(state_of: StateOf) -> _World:
        monkeypatch.setattr(
            reroll, "legal_character", lambda index, *_a, **_k: state_of(index)
        )
        worlds.append(
            reroll._world(session_factory, monkeypatch, index=c24_index(), species=None)
        )
        return worlds[-1]

    yield open_
    for w in worlds:
        w.rig.orch.close()


def _records(world: _World, operation: str) -> list[dict[str, Any]]:
    return [
        json.loads(r.modifiers_json)
        for r in _audit(world)
        if json.loads(r.modifiers_json).get("operation") == operation
    ]


def _edges(world: _World, sequence_id: Any) -> list[dict[str, Any]]:
    """The sequence's begin_turn records (an edge rolls nothing, so it has
    no roll audit row)."""
    return [
        json.loads(r["modifiers_json"])
        for r in reroll._records(world, sequence_id)
        if json.loads(r["modifiers_json"]).get("operation") == "begin_turn"
    ]


def _into_my_turn(world: _World) -> None:
    """Start the fight (each d20 a 20, ties to the Champion) and, if the wolf
    still goes first, play its turn."""
    world.adjudication.rolls = [_start_encounter(world.me, world.foe)]
    _delivered(world.rig.turn("I draw my sword."))
    view = world.sequences.current(world.rig.story_id)
    if view is not None and view.pending_decision is not None:
        # A held Heroic Inspiration's reroll is offered on the Initiative.
        _delivered(world.resume(world.answer(rerolls.KEEP).sequence_id))
    encounter = world.adjudication._coordination(world.rig.story_id).document.encounter
    assert encounter is not None
    if encounter.order[encounter.upcoming].subject != world.me:
        world.adjudication.rolls = [
            _edge("begin_turn", world.foe),
            _edge("end_turn", world.foe),
        ]
        _delivered(world.rig.turn("I wait."))


def test_a_champion_rolls_initiative_with_advantage_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion(3))
    faces[:] = [20, 20, 20]
    world.adjudication.rolls = [_start_encounter(world.me, world.foe)]
    _delivered(world.rig.turn("I draw my sword."))
    assert "2d20kh1" in world.drawn, world.drawn
    encounter = world.adjudication._coordination(world.rig.story_id).document.encounter
    assert encounter is not None and world.me in {e.subject for e in encounter.order}


@pytest.mark.parametrize(
    ("option", "held"),
    [("heroic_warrior", True), ("decline", False)],
    ids=["taken", "declined"],
)
def test_heroic_warrior_asks_as_the_turn_begins_and_the_answer_persists(
    opened: Any, faces: list[int], option: str, held: bool  # noqa: F811
) -> None:
    world = opened(_champion(10))
    faces[:] = [20, 20, 20]
    _into_my_turn(world)
    world.adjudication.rolls = [_edge("begin_turn", world.me)]
    _delivered(world.rig.turn("I steel myself."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        "heroic_warrior",
        "decline",
    ]
    # Nothing lands before the answer.
    assert world.state().heroic_inspiration is False
    assert _records(world, "begin_turn") == []
    pending = view.pending_decision
    ready = world.answer(option)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    # The answered question has expired: resubmitting it is refused.
    with pytest.raises(ActionResolutionError):
        world.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=pending.decision_request_id,
                expected_decision_revision=pending.decision_revision,
                option_id=option,
            )
        )
    _delivered(world.resume(ready.sequence_id))
    # Reloaded from the store.
    assert world.state().heroic_inspiration is held
    [begun] = _edges(world, ready.sequence_id)
    assert begun["heroic_warrior"]["result"] == ("gained" if held else "declined")
    # A replayed resume is refused and changes nothing.
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.state().heroic_inspiration is held
    assert len(_edges(world, ready.sequence_id)) == 1


def test_heroic_inspiration_gained_as_the_turn_begins_rerolls_a_later_roll_of_it(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """The gain lands in the state the Turn's later operations resolve
    against, so its reroll is offered on them. Beneath Tactical Mind's check
    hold (M2): today every later roll of a Champion 10's Turn is refused."""
    monkeypatch.setattr(
        checks,
        "CHECK_CONTRIBUTING_FEATURES",
        checks.CHECK_CONTRIBUTING_FEATURES - {TACTICAL_MIND},
    )
    world = opened(_champion(10))
    faces[:] = [20, 20, 20]
    _into_my_turn(world)
    faces[:] = [3, 3, 18]
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        {
            "check_label": "Athletics check",
            "subsystem_tag": "check",
            "visibility": "shown",
            "operation": "difficulty_check",
            "ability": "strength",
            "skill": "athletics",
            "difficulty": "easy",
        },
    ]
    _delivered(world.rig.turn("I steel myself and climb."))
    # The answer runs the check, which pauses again on the new reroll.
    world.answer("heroic_warrior")
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert reroll.HEROIC_AT_0 in [o.option_id for o in view.pending_decision.options]
    ready = world.answer(reroll.HEROIC_AT_0)
    _delivered(world.resume(ready.sequence_id))
    assert world.state().heroic_inspiration is False  # gained, then spent


def test_heroic_rally_heals_a_bloodied_champion_18_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion(18, hp=10, inspired=True))
    faces[:] = [20, 20, 20]
    _into_my_turn(world)
    world.adjudication.rolls = [_edge("begin_turn", world.me)]
    _delivered(world.rig.turn("I grit my teeth."))
    assert world.sequences.current(world.rig.story_id) is None  # nothing asked
    # Reloaded from the store: 5 plus the Constitution modifier, once.
    state = world.state()
    score, _ = ability_score(c24_index(), state, AbilityScore.CONSTITUTION)
    assert state.hit_points is not None
    assert state.hit_points.current == 10 + 5 + (score - 10) // 2


def test_a_thaumaturges_religion_check_carries_its_bonus_on_a_delivered_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_thaumaturge)
    faces[:] = [10]
    world.adjudication.rolls = [
        {
            "check_label": "Religion check",
            "subsystem_tag": "check",
            "visibility": "shown",
            "operation": "difficulty_check",
            "ability": "intelligence",
            "skill": "religion",
            "difficulty": "easy",
        }
    ]
    _delivered(world.rig.turn("I recall the rite."))
    [check] = _records(world, "difficulty_check")
    assert check["breakdown"]["thaumaturge"] >= 1
    assert check["visible_total"] == sum(check["breakdown"].values())
