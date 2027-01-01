"""CRD Issue 15d (#231 M2): Step of the Wind for a Focus Point on delivered
Turns, live: the Sojourner's drawn move over the map, priced against the
encounter turn, paid before any die, committed with the Turn, the Focus
Point read back from the store.

Through the orchestrator and the real adjudication pass
(``test_reroll_turn._world``), with the spatial service reading the same
coordination and the same stored character. Authority: the selected release
(C28), recorded and certified as it is: nothing injected, no stand-in.
Nothing here is acceptance.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import InitiativeEntry
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import economy, recovery
from afterworlds.pipeline.rpg.economy import (
    ACTION,
    BONUS_ACTION,
    DASHED,
    DISENGAGED,
    STEPPED,
)
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _counter,
    _records,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _delivered,
    faces,
)
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

FOCUS = "classes.monk:focus_points"
PAID = "I use Step of the Wind, spending a focus point, and run past."
FIRST = spatial.BY_E3[:4]  # B5 to E3: 15 ft
REST = spatial.BY_E3[3:]  # E3 on to H5: 15 ft


@pytest.fixture(scope="module")
def candidate() -> Any:  # overrides the recovery module's overlay
    """The selected release itself: ``opened``'s certification remap is then
    the identity."""
    return selected_index()


def _monk(focus_left: int | None = None) -> Any:
    def build(index: Any) -> Any:
        state = legal_character(index, "classes.monk", 2, hit_die=DieSize.D8)
        state = recovery.created_pool(index, state)
        if focus_left is None:
            return state
        counters = tuple(
            (
                c.model_copy(update={"expended": (c.maximum or 0) - focus_left})
                if c.counter_id == FOCUS
                else c
            )
            for c in state.usage_counters or ()
        )
        return state.model_copy(update={"usage_counters": counters})

    return build


def _reading(world: Any) -> Any:
    """The spatial service reads the stored coordination and character."""
    service = world.rig.spatial
    service._coordination_reader = lambda story: (  # noqa: SLF001
        world.adjudication._coordination(story).document  # noqa: SLF001
    )
    service._subject_loader = world.adjudication._subject  # noqa: SLF001
    return world


def _in_combat(world: Any) -> Any:
    """:func:`_reading`, and the Monk's encounter turn has begun."""
    _reading(world)
    order = (
        InitiativeEntry(subject=world.me, total=15),
        InitiativeEntry(subject=world.foe, total=9),
    )
    with world.rig.session_factory() as s:
        read = coordination.read(s, world.rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(
            doc, "begin", world.me, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()
    return world


def _used(world: Any) -> list[str]:
    document = world.adjudication._coordination(  # noqa: SLF001
        world.rig.story_id
    ).document
    return economy._used(document, world.me)


def test_a_paid_step_spends_one_focus_point_and_one_bonus_action_for_both(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _in_combat(opened(_monk()))
    assert _counter(world, FOCUS).expended == 0
    story = world.rig.story_id
    scene = world.rig.spatial.prepare(story, PAID, DrawnRoute(squares=FIRST))
    assert scene is not None and scene.intent is not None and not scene.stepped
    intent = scene.intent
    # Disengage is what the Opportunity Attack check reads (no trigger:
    # test_opportunity_attack_turn.test_disengaging_triggers_nothing).
    assert (intent.dash, intent.disengage, intent.bonus_action) == (True,) * 3
    assert intent.focus_step and scene.mover is not None
    assert scene.mover.profile.jump_doubled
    _delivered(world.rig.turn(PAID, DrawnRoute(squares=FIRST)))
    facts = spatial._facts(world.rig.seen.writer)  # noqa: SLF001
    assert facts["status"] == "completed" and facts["distance_travelled_ft"] == 15
    assert facts["dash"] is True
    assert _counter(world, FOCUS).expended == 1  # reloaded from the store
    assert sorted(_used(world)) == sorted([BONUS_ACTION, DASHED, DISENGAGED, STEPPED])
    assert ACTION not in _used(world)  # the action is left for an attack
    assert len(_records(world, "step_of_the_wind")) == 1
    # A later leg of the same turn, the words naming it again: nothing more,
    # and the jump still doubled (priced from the stored STEPPED).
    later = world.rig.spatial.prepare(story, "I keep running.", DrawnRoute(REST))
    assert later is not None and later.stepped and later.mover is not None
    assert later.mover.profile.jump_doubled
    _delivered(world.rig.turn(PAID, DrawnRoute(squares=REST)))
    again = spatial._facts(world.rig.seen.writer)  # noqa: SLF001
    assert again["status"] == "completed"
    assert _counter(world, FOCUS).expended == 1
    assert _used(world).count(BONUS_ACTION) == 1
    assert len(_records(world, "step_of_the_wind")) == 1


def test_the_free_half_is_a_bonus_dash_with_no_focus(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _in_combat(opened(_monk()))
    _delivered(
        world.rig.turn(
            "I use Step of the Wind to dash.", DrawnRoute(squares=FIRST, dash=True)
        )
    )
    assert _counter(world, FOCUS).expended == 0
    assert sorted(_used(world)) == sorted([BONUS_ACTION, DASHED])
    assert _records(world, "step_of_the_wind") == []


@pytest.mark.parametrize("on", ["no_focus_left", "untyped"])
def test_a_paid_step_the_turn_cannot_pay_is_refused_before_anything_moves(
    opened: Any, faces: list[int], on: str  # noqa: F811
) -> None:
    # Explicit mutation: the selected release with Step of the Wind untyped.
    untyped = c28_martial.untyped(
        selected_index(), ("classes.monk.monks_focus", "step_of_the_wind")
    )
    world = _in_combat(
        opened(_monk(0)) if on == "no_focus_left" else opened(_monk(), untyped)
    )
    before = world.rig.revisions()
    _delivered(world.rig.turn(PAID, DrawnRoute(squares=FIRST)))
    facts = spatial._facts(world.rig.seen.writer)  # noqa: SLF001
    assert facts["status"] == "refused" and facts["distance_travelled_ft"] == 0
    assert world.rig.revisions() == before
    assert _used(world) == []
    assert world.drawn == []


# -- Codex 17:06 / 17:24: only an explicit paid instruction pays -------------

UNCLEAR = (
    "I use Step of the Wind without spending Focus to Dash",
    "I use Step of the Wind to Dash. Save my Focus points.",
    "I spend a Focus Point on Stunning Strike. Then I use Step of the Wind to dash.",
    "I use Step of the Wind to dash. Can I spend a Focus Point next turn?",
)
DOOR = " and walk over to the mill door."


@pytest.mark.parametrize("text", UNCLEAR)
@pytest.mark.parametrize("way", ["drawn", "words"])
def test_unclear_focus_is_asked_before_anything_moves_or_is_spent(
    opened: Any, faces: list[int], text: str, way: str  # noqa: F811
) -> None:
    """Nothing moves, no Focus Point or action is spent and no Disengage
    suppresses an Opportunity Attack until the Sojourner says."""
    from afterworlds.pipeline.rpg.spatial_turn import STEP_ASK

    world = _in_combat(opened(_monk()))
    before = world.rig.revisions()
    if way == "drawn":
        refused = world.rig.turn(text, DrawnRoute(squares=FIRST, dash=True))
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        assert STEP_ASK in str(refused.pipeline_error_summary)
    else:
        words = text.rstrip(".?") + DOOR
        scene = world.rig.spatial.prepare(world.rig.story_id, words)
        assert scene is not None and scene.intent is None
        assert scene.warnings == (STEP_ASK,)
        _delivered(world.rig.turn(words))
        assert any(STEP_ASK in c for _, c in world.rig.seen.planner)
    assert world.rig.revisions() == before
    assert _counter(world, FOCUS).expended == 0 and _used(world) == []
    assert _records(world, "step_of_the_wind") == []


def test_outside_an_encounter_the_doubled_jump_is_paid_for(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """No turn to mark it: each paid Step spends its Focus Point; the free
    half's words never double the jump."""
    world = _reading(opened(_monk()))
    story = world.rig.story_id
    free = world.rig.spatial.prepare(story, "I use Step of the Wind" + DOOR)
    assert free is not None and free.mover is not None
    assert not free.mover.profile.jump_doubled
    _delivered(world.rig.turn(PAID, DrawnRoute(squares=FIRST)))
    assert (
        spatial._facts(world.rig.seen.writer)["status"] == "completed"
    )  # noqa: SLF001
    assert _counter(world, FOCUS).expended == 1
    assert _used(world) == []  # no encounter turn to spend


def test_outside_an_encounter_no_focus_left_moves_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _reading(opened(_monk(0)))
    before = world.rig.revisions()
    _delivered(world.rig.turn(PAID, DrawnRoute(squares=FIRST)))
    facts = spatial._facts(world.rig.seen.writer)  # noqa: SLF001
    assert facts["status"] == "refused" and facts["distance_travelled_ft"] == 0
    assert world.rig.revisions() == before


# -- the Turn's other Focus spends compose with the Step's ---------------------


def _open_hand(focus_left: int | None = None) -> Any:
    from tests.pipeline.orchestrator.test_m2_martial_turns import _open_hand_monk

    def build(index: Any) -> Any:
        state = _open_hand_monk(index)
        if focus_left is None:
            return state
        counters = tuple(
            (
                c.model_copy(update={"expended": (c.maximum or 0) - focus_left})
                if c.counter_id == FOCUS
                else c
            )
            for c in state.usage_counters or ()
        )
        return state.model_copy(update={"usage_counters": counters})

    return build


def test_a_stunning_strike_after_a_paid_step_spends_its_own_point(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Both written: the Step's Point first, the stun's from the pool after
    it (no update lost)."""
    from tests.pipeline.orchestrator.test_m2_martial_turns import _punch

    world = _in_combat(opened(_open_hand()))
    faces[:] = [15, 2]  # the punch hits; the wolf's save fails
    world.adjudication.rolls = [_punch(world, stunning_strike=True)]
    _delivered(world.rig.turn(PAID, DrawnRoute(squares=FIRST)))
    assert _counter(world, FOCUS).expended == 2
    assert len(_records(world, "step_of_the_wind")) == 1
    assert STEPPED in _used(world)


def _tamsin_monk(world: Any, focus_left: int | None = None) -> Any:
    """Tamsin, a Monk 2 companion on H8 beside the wolf on G8, in an
    encounter on her turn; the map reads her as the adjudication does."""
    from tests.pipeline.orchestrator import test_companion_turn as party
    from tests.pipeline.orchestrator.test_m2_withdraw_turn import (
        _combat,
        _with_companion_token,
    )

    state = _monk(focus_left)(world.adjudication.index)
    sheet = party._companion(world, state)  # noqa: SLF001
    _reading(world)
    world.rig.spatial._subject_loader = world.companion_read  # noqa: SLF001
    _with_companion_token(world, sheet, (7, 7))
    _combat(world, _who(sheet))
    return sheet


def _who(sheet: Any) -> Any:
    from afterworlds.models.dnd5e_state import SubjectReference

    return SubjectReference(kind="character", subject_id=sheet)


def _tamsin_steps(world: Any, sheet: Any, *route: str) -> Any:
    from tests.pipeline.orchestrator import test_companion_turn as party
    from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import _Choices

    named = {"kind": "character", "subject_id": str(sheet)}
    move = {
        "check_label": "Tamsin runs",
        "subsystem_tag": "movement",
        "visibility": "shown",
        "operation": "creature_move",
        "actor": named,
        "creature_move": {
            "mover": named,
            "route": list(route),
            "dash": True,
            "disengage": True,
            "bonus_action": True,
            "focus_step": True,
        },
    }
    party._provide(world, _Choices([move]))  # noqa: SLF001
    return world.rig.turn("Tamsin spends a Focus Point on Step of the Wind and runs.")


def _tamsins_focus(world: Any, sheet: Any) -> int:
    from tests.pipeline.orchestrator import test_companion_turn as party

    state = party._sheet(world, sheet).state  # noqa: SLF001
    return int(
        next(c for c in state.usage_counters or () if c.counter_id == FOCUS).expended
    )


def _tamsins_uses(world: Any, sheet: Any) -> list[str]:
    document = world.adjudication._coordination(  # noqa: SLF001
        world.rig.story_id
    ).document
    return economy._used(document, _who(sheet))


def test_a_companions_paid_step_lands_on_its_own_sheet_and_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Live: the GameMaster's paid Step for Tamsin spends her Focus Point
    (read back from the store), one Bonus Action for Dash and Disengage, and
    she leaves the wolf's reach with no Opportunity Attack. A second paid
    leg in her turn spends nothing more; the hero's sheet is untouched."""
    from tests.pipeline.orchestrator.test_m2_withdraw_turn import _at

    world = opened(_monk())
    sheet = _tamsin_monk(world)
    hero_before = world.state()
    _delivered(_tamsin_steps(world, sheet, "H9", "H10"))
    assert _at(world, "tamsin") == "H10"
    assert _tamsins_focus(world, sheet) == 1
    assert sorted(_tamsins_uses(world, sheet)) == sorted(
        [BONUS_ACTION, DASHED, DISENGAGED, STEPPED]
    )
    _delivered(_tamsin_steps(world, sheet, "H9"))
    assert _at(world, "tamsin") == "H9"
    assert _tamsins_focus(world, sheet) == 1
    assert _tamsins_uses(world, sheet).count(BONUS_ACTION) == 1
    assert world.state() == hero_before


def test_a_companions_paid_step_with_no_focus_left_changes_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from tests.pipeline.orchestrator.test_m2_withdraw_turn import _at

    world = opened(_monk())
    sheet = _tamsin_monk(world, focus_left=0)
    before, spent = world.rig.revisions(), _tamsins_focus(world, sheet)
    refused = _tamsin_steps(world, sheet, "H9", "H10")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.rig.revisions() == before and _at(world, "tamsin") == "H8"
    assert _tamsins_focus(world, sheet) == spent and _tamsins_uses(world, sheet) == []


def test_with_one_point_left_the_stun_after_a_paid_step_is_refused(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The Step took the last Point as it moved: the stun reads none left,
    so the Turn is refused and nothing of it is kept."""
    from tests.pipeline.orchestrator.test_m2_martial_turns import _punch

    world = _in_combat(opened(_open_hand(1)))
    spent = _counter(world, FOCUS).expended
    before = world.rig.revisions()
    faces[:] = [15, 2]
    world.adjudication.rolls = [_punch(world, stunning_strike=True)]
    refused = world.rig.turn(PAID, DrawnRoute(squares=FIRST))
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _counter(world, FOCUS).expended == spent
    assert STEPPED not in _used(world) and _used(world) == []
    assert world.rig.revisions() == before
