"""Tactical Mind on a delivered Turn — CRD Issue 15d (#231) M2, R-TM-1…3.

A Fighter 2's shown Athletics check fails: the Turn pauses after the d20 with
the use / keep question; the answer draws the 1d10 once; the resume delivers
it, writing the Second Wind use only on a success. The reroll Turn's rig,
with the hero a Fighter 2 and C28's Tactical Mind facts pending in memory.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import checks, tactical
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_reroll_turn import (
    _delivered,
    _records,
    faces,  # noqa: F401 - fixture
    opened,  # noqa: F401 - fixture
)
from tests.pipeline.rpg.test_m2_tactical_mind import typed_index
from tests.services.dnd5e_state.builders import legal_character, real_index

SECOND_WIND = "classes.fighter:second_wind"
ATHLETICS = {
    "check_label": "Athletics check",
    "subsystem_tag": "climb",
    "visibility": "shown",
    "operation": "difficulty_check",
    "ability": "strength",
    "skill": "athletics",
    "difficulty": "medium",
}


@pytest.fixture()
def fighter(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rig's hero is a Fighter 2 (its counters as built at gain)."""
    monkeypatch.setattr(
        reroll,
        "legal_character",
        lambda _index, _class, _level: legal_character(
            real_index(), "classes.fighter", 2, hit_die=DieSize.D10
        ),
    )


def _expended(world: Any) -> int:
    (c,) = [
        c for c in world.state().usage_counters or () if c.counter_id == SECOND_WIND
    ]
    return int(c.expended)


def _short_by(world: Any, by: int) -> int:
    prepared = checks.prepare(RollProposal(**ATHLETICS), world.adjudication.character())
    assert prepared.dc is not None
    return prepared.dc - by - prepared.modifier


def _spent(world: Any, sequence_id: Any) -> list[dict[str, Any]]:
    return [
        e
        for r in _records(world, sequence_id)
        for e in r["sheet_effects"]
        if e["target"] == "usage_counter"
    ]


@pytest.mark.parametrize(
    ("d10", "outcome", "expended"),
    [
        pytest.param(4, "success", 1, id="turned-to-success"),
        pytest.param(2, "failure", 0, id="still-failed-kept"),
    ],
)
def test_a_shown_failed_check_pauses_asks_and_delivers_the_d10_once(
    fighter: None,
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    d10: int,
    outcome: str,
    expended: int,
) -> None:
    world = opened(index=typed_index(), species=None)
    faces[:] = [_short_by(world, 3)]
    world.others[:] = [d10]
    world.adjudication.rolls = [ATHLETICS]
    _delivered(world.rig.turn("I climb the wall."))
    # The d20 is drawn and the question asked; nothing is spent yet.
    assert world.drawn == ["1d20"]
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        tactical.USE,
        tactical.KEEP,
    ]
    assert "Second Wind" in view.pending_decision.prompt
    assert _expended(world) == 0
    ready = world.answer(tactical.USE)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    assert world.drawn == ["1d20", "1d10"]
    _delivered(world.resume(ready.sequence_id))
    # The dice replay: nothing is drawn again; the use lands once, if at all.
    assert world.drawn == ["1d20", "1d10"]
    [record] = [
        r
        for r in _records(world, ready.sequence_id)
        if "tactical_mind" in r["modifiers_json"]
    ]
    assert record["outcome"] == outcome
    assert len(_spent(world, ready.sequence_id)) == expended
    assert _expended(world) == expended
    # A replayed resume is refused, not applied twice.
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == ["1d20", "1d10"] and _expended(world) == expended


def test_a_hidden_failed_check_never_pauses_and_keeps_the_use(
    fighter: None, opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(index=typed_index(), species=None)
    faces[:] = [_short_by(world, 3)]
    world.adjudication.rolls = [{**ATHLETICS, "visibility": "hidden"}]
    _delivered(world.rig.turn("I climb the wall."))
    assert world.drawn == ["1d20"]
    assert world.sequences.current(world.rig.story_id) is None
    assert _expended(world) == 0


def test_a_hidden_failed_check_spends_under_the_stored_preference(
    fighter: None, opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The preference read back from the store (R-TM-2): never asked, the
    d10 drawn hidden, the use written once."""
    world = opened(index=typed_index(), species=None, tactical_mind_hidden_fail="spend")
    assert world.state().tactical_mind_hidden_fail == "spend"  # stored, reloaded
    faces[:] = [_short_by(world, 3)]
    world.others[:] = [9]
    world.adjudication.rolls = [{**ATHLETICS, "visibility": "hidden"}]
    _delivered(world.rig.turn("I climb the wall."))
    assert world.drawn == ["1d20", "1d10"]
    assert world.sequences.current(world.rig.story_id) is None
    assert _expended(world) == 1


def test_a_reloaded_service_replays_the_question_and_spends_once(
    fighter: None,
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    session_factory: Any,
) -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
    from afterworlds.pipeline.rpg.sequence import ActionResolutionService

    world = opened(index=typed_index(), species=None)
    faces[:] = [_short_by(world, 3)]
    world.others[:] = [6]
    world.adjudication.rolls = [ATHLETICS]
    _delivered(world.rig.turn("I climb the wall."))
    before = world.sequences.current(world.rig.story_id)

    def reload() -> None:
        fresh = ActionResolutionService(
            world.adjudication,  # type: ignore[arg-type]
            D20RulesSystemAdapter(),
            SystemRandomDiceService(),
            session_factory,
            world.rig.orch._rpg_session_sheet_resolver,  # noqa: SLF001
        )
        world.sequences = fresh
        world.rig.orch._rpg_sequence_service = fresh  # noqa: SLF001

    reload()
    assert world.sequences.current(world.rig.story_id) == before
    ready = world.answer(tactical.USE)
    assert world.drawn == ["1d20", "1d10"]
    reload()
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20", "1d10"]  # nothing drawn again
    assert _expended(world) == 1 and len(_spent(world, ready.sequence_id)) == 1


def test_two_failed_checks_in_one_turn_spend_both_uses(
    fighter: None, opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The counter write is absolute: the second check reads the first's
    spend, so two successes spend two uses, not one twice."""
    world = opened(index=typed_index(), species=None)
    short = _short_by(world, 3)
    faces[:] = [short, short]
    world.others[:] = [9, 9]
    world.adjudication.rolls = [ATHLETICS, {**ATHLETICS, "check_label": "Again"}]
    _delivered(world.rig.turn("I climb the wall, twice."))
    world.answer(tactical.USE)
    ready = world.answer(tactical.USE)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.drawn == ["1d20", "1d10", "1d20", "1d10"]
    assert _expended(world) == 2


@pytest.mark.parametrize("hidden", [False, True], ids=["shown", "hidden"])
def test_a_companions_choice_is_the_gamemasters_in_the_adjudication(
    fighter: None,
    opened: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    hidden: bool,
) -> None:
    """R-TM-3: a classed companion Fighter 2's failed check is answered by
    the GameMaster in the same adjudication, shown or hidden; the Sojourner
    is never asked, and the companion's own Second Wind is spent."""
    from afterworlds.services.dnd5e_state import store as state_store
    from tests.pipeline.orchestrator.test_companion_turn import (
        _as,
        _companion,
        _GameMaster,
        _provide,
    )

    world = opened(index=typed_index(), species=None)
    sheet = _companion(world)
    faces[:] = [_short_by(world, 3)]
    world.others[:] = [9]
    check = {**ATHLETICS, "visibility": "hidden" if hidden else "shown"}
    gm = _GameMaster([_as(check, sheet)], choice=tactical.USE)
    _provide(world, gm)
    _delivered(world.rig.turn("Tamsin climbs the wall."))
    assert world.sequences.current(world.rig.story_id) is None  # never paused
    assert world.drawn == ["1d20", "1d10"]
    assert len(gm.requests) == 2  # the proposals, then the GameMaster's choice
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, sheet)
    assert stored is not None
    (spent,) = [
        c for c in stored.state.usage_counters or () if c.counter_id == SECOND_WIND
    ]
    assert spent.expended == 1
    assert _expended(world) == 0  # the hero's own uses untouched
