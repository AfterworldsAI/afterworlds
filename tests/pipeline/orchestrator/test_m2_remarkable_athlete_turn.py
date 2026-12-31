"""CRD Issue 15d (#231 M2 AC3): Remarkable Athlete's move after a Critical
Hit on delivered Turns, live (``classes.md``:4799). A Champion 3's 19 (Improved
Critical) with a weapon or an Unarmed Strike scores a Critical Hit; the
attacker may then move up to half its Speed without provoking Opportunity
Attacks.

On the scene's map the move is stated as squares and goes through
Cunning Strike's Withdraw path (:mod:`.withdraw`): the hero's shown Critical
Hit asks the Sojourner, the Turn pauses, and the resume that delivers it
stages the move, planned again on the map as it then stands (a changed map
fails that resume whole; a replay moves nothing again). A companion's choice
is the GameMaster's, staged in its own Turn. Off the map the move is
recorded, its distance half the sheet's Speed, where to narrated. An 18,
a declined move and a stated route the map can't take move nothing.

Through the orchestrator, the real adjudication pass and the real
action-resolution sequence (``test_m2_withdraw_turn``'s yard). Authority:
the selected release (C29), recorded and certified as it is: nothing
injected. Nothing here is acceptance.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.rpg import CreatureMoveSelection, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import athlete, recovery, withdraw
from afterworlds.pipeline.rpg.spatial_turn import jumper_typed
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import _Choices
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _records,
    opened,
)
from tests.pipeline.orchestrator.test_m2_withdraw_turn import (
    BACK,
    START,
    TOO_FAR,
    _at,
    _combat,
    _hound_moves,
    _ref,
    _spent,
    _with_companion_token,
    _yard,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _delivered,
    faces,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

#: Improved Critical's 19 with the Club: its 1d4 doubled.
CLUB_CRIT = [19, 2, 3]


@pytest.fixture(scope="module")
def candidate() -> Any:  # overrides the recovery module's overlay
    """The selected release itself (``opened``'s remap is the identity)."""
    index = selected_index()
    assert jumper_typed(index)
    return index


def _champion(index: Any) -> Any:
    """A Champion 3 (Improved Critical, Remarkable Athlete)."""
    state = legal_character(
        index,
        "classes.fighter",
        3,
        subclass="classes.fighter.champion",
        hit_die=DieSize.D10,
    )
    return recovery.created_pool(index, state)


def _stated(roll: dict[str, Any], *route: str, **facts: Any) -> dict[str, Any]:
    """*roll* with Remarkable Athlete's move stated: its squares on a map,
    or ``athlete_move`` off it."""
    move = {"athlete_route": list(route)} if route else {"athlete_move": True}
    return {**roll, "weapon_attack": {**roll["weapon_attack"], **move, **facts}}


def _unarmed(roll: dict[str, Any]) -> dict[str, Any]:
    """*roll* as an Unarmed Strike's Damage option, the Club still in hand."""
    attack = {
        **roll["weapon_attack"],
        "weapon_item_id": None,
        "unarmed_strike": "damage_option",
    }
    return {**roll, "check_label": "Unarmed Strike", "weapon_attack": attack}


def _taken(world: Any, sequence_id: Any = None) -> Any:
    if sequence_id is None:
        [struck] = _records(world, "weapon_attack")
    else:
        [struck] = rr._attacks(world, sequence_id)  # noqa: SLF001
    assert struck["critical"] is (athlete.KEY in struck)
    return struck.get(athlete.KEY)


def _half(world: Any) -> int:
    [walk] = [
        s.feet
        for s in world.adjudication.character().stored.state.speeds
        if getattr(s.mode, "value", s.mode) == "walk"
    ]
    return int(walk) // 2


# -- the hero on the map: asked, then the resume moves -----------------------


@pytest.mark.parametrize("made_with", ["club", "unarmed_strike"])
def test_a_shown_critical_hit_moves_the_hero_when_the_sojourner_chooses(
    opened: Any, faces: list[int], made_with: str  # noqa: F811
) -> None:
    """Leaving the wolf's reach provokes nothing (an ordinary move would,
    :func:`test_the_move_is_planned_unprovoked_and_named`); none of the
    turn's movement is spent; a replay of the resume moves nothing again."""
    world = opened(_champion)
    _yard(world)
    club = rr._club(world)  # noqa: SLF001
    roll = club if made_with == "club" else _unarmed(club)
    faces[:] = CLUB_CRIT if made_with == "club" else [19]
    world.adjudication.rolls = [_stated(roll, BACK)]
    before = world.rig.revisions()
    _delivered(world.rig.turn("I strike the wolf and spring back."))
    assert _at(world) == START and world.rig.revisions() == before  # asked first
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        athlete.MOVE,
        athlete.STAY,
    ]
    ready = world.answer(athlete.MOVE)
    _delivered(world.resume(ready.sequence_id))
    assert _taken(world, ready.sequence_id) == {
        "offered": True,
        "result": "moved",
        "by": "asked",
        "to": BACK,
    }
    assert _at(world) == BACK and _spent(world, world.me) == 0
    assert world.sequences.current(world.rig.story_id) is None  # no Reaction
    drawn = list(world.drawn)
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _at(world) == BACK and world.drawn == drawn


def test_staying_put_moves_nothing(opened: Any, faces: list[int]) -> None:  # noqa: F811
    world = opened(_champion)
    _yard(world)
    faces[:] = CLUB_CRIT
    world.adjudication.rolls = [_stated(rr._club(world), BACK)]  # noqa: SLF001
    _delivered(world.rig.turn("I strike the wolf."))
    ready = world.answer(athlete.STAY)
    _delivered(world.resume(ready.sequence_id))
    assert _taken(world, ready.sequence_id)["result"] == "stayed"
    assert _at(world) == START


def test_an_ordinary_hit_asks_nothing_and_moves_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    _yard(world)
    faces[:] = [18, 2]
    world.adjudication.rolls = [_stated(rr._club(world), BACK)]  # noqa: SLF001
    _delivered(world.rig.turn("I strike the wolf."))
    assert world.sequences.current(world.rig.story_id) is None
    assert _taken(world) is None and _at(world) == START


def test_a_route_beyond_half_speed_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    _yard(world)
    before = world.rig.revisions()
    world.adjudication.rolls = [_stated(rr._club(world), TOO_FAR)]  # noqa: SLF001
    refused = world.rig.turn("I strike the wolf and run far back.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "route" in str(refused.pipeline_error_summary)
    assert world.drawn == [] and world.rig.revisions() == before


def test_the_off_map_statement_is_refused_on_a_map_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    _yard(world)
    world.adjudication.rolls = [_stated(rr._club(world))]  # noqa: SLF001
    refused = world.rig.turn("I strike the wolf.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "athlete_route" in str(refused.pipeline_error_summary)
    assert world.drawn == []


def test_a_map_changed_while_the_turn_waited_fails_the_resume_whole(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The hound takes D8 before the answer: the resume applies nothing;
    once it has gone back, the resume delivers once, its dice drawn once."""
    world = opened(_champion)
    _yard(world)
    faces[:] = CLUB_CRIT
    world.adjudication.rolls = [_stated(rr._club(world), BACK)]  # noqa: SLF001
    _delivered(world.rig.turn("I strike the wolf and spring back."))
    _hound_moves(world, "H8", "G7", "F7", "E7", BACK)
    hero_before = world.state()
    ready = world.answer(athlete.MOVE)
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = str(failed.pipeline_error_summary)
    assert "Remarkable Athlete's move can't be made now" in summary
    assert "Withdraw" not in summary
    assert _at(world) == START and world.state() == hero_before
    drawn = list(world.drawn)
    _hound_moves(world, BACK, "E7", "F7", "G7", "H8")
    _delivered(world.resume(ready.sequence_id))
    assert _at(world) == BACK and world.drawn == drawn


def test_the_move_is_planned_unprovoked_and_named(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The control: as an ordinary move, leaving the wolf's reach is an
    Opportunity Attack; as Remarkable Athlete's it is none, at half Speed,
    and the Writer's movement fact names the feature (not Withdraw)."""
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    world = opened(_champion)
    _yard(world)
    story = world.rig.story_id
    base = world.rig.spatial.prepare(story, "")
    assert base is not None
    planner = world.rig.spatial.creature_planner(base)
    hero = world.adjudication.character()
    document = world.adjudication._coordination(story).document  # noqa: SLF001
    selection = CreatureMoveSelection(
        mover=SubjectRef(kind="character", subject_id=hero.subject_id),
        route=(BACK,),
    )
    with pytest.raises(AdjudicationRefusal, match="could make an Opportunity Attack"):
        planner(selection, hero, 0, document, ())
    moved = withdraw.plan(planner, hero, (BACK,), document, feature=athlete.ATHLETE)
    assert not (moved.exits or moved.triggers or moved.pause)
    assert moved.outcome.source == withdraw.ATHLETE_SOURCE
    assert moved.outcome.distance_ft == 10 <= _half(world)
    text = world.rig.spatial.creature_moves_text((moved,))
    assert text is not None and "remarkable_athlete" in text
    assert "cunning_strike_withdraw" not in text


# -- a companion: the GameMaster's choice, staged in its own Turn ------------


def _companion_champion(world: Any) -> tuple[UUID, dict[str, Any]]:
    """A Champion 3 companion with its own Club, and its Club attack."""
    sheet = party._companion(world, _champion(world.adjudication.index))  # noqa: SLF001
    world.rig.spatial._subject_loader = world.companion_read  # noqa: SLF001
    return sheet, party._club_of(world, sheet, sheet)  # noqa: SLF001


@pytest.mark.parametrize("choice", [athlete.MOVE, athlete.STAY])
def test_a_companions_move_is_the_gamemasters_and_lands_in_its_turn(
    opened: Any, faces: list[int], choice: str  # noqa: F811
) -> None:
    world = opened(_champion)
    world.rig.spatial._coordination_reader = lambda story: (  # noqa: SLF001
        world.adjudication._coordination(story).document  # noqa: SLF001
    )
    sheet, club = _companion_champion(world)
    _with_companion_token(world, sheet)
    _combat(world, _ref(sheet))
    hero_before = world.state()
    faces[:] = CLUB_CRIT
    gm = _Choices([party._as(_stated(club, "G5"), sheet)], choice)  # noqa: SLF001
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin strikes the wolf and springs away."))
    moved = choice == athlete.MOVE
    assert _taken(world)["result"] == ("moved" if moved else "stayed")
    assert _at(world, "tamsin") == ("G5" if moved else "G7")
    assert _spent(world, _ref(sheet)) == 0
    assert world.state() == hero_before  # the hero's sheet is untouched


# -- off the map: recorded and narrated ---------------------------------------


def _unmapped(world: Any) -> Any:
    world.rig.orch._spatial = None  # noqa: SLF001 - a story told without a map
    return world


def test_off_the_map_the_heros_move_is_recorded_at_half_speed(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_champion))
    _combat(world, world.me)
    faces[:] = CLUB_CRIT
    world.adjudication.rolls = [_stated(rr._club(world))]  # noqa: SLF001
    _delivered(world.rig.turn("I strike the wolf and spring clear."))
    ready = world.answer(athlete.MOVE)
    _delivered(world.resume(ready.sequence_id))
    assert _taken(world, ready.sequence_id) == {
        "offered": True,
        "result": "moved",
        "by": "asked",
        "off_map": True,
        "up_to_ft": _half(world),
    }
    # The Writer is told the move: off the map no movement ledger carries it.
    [views] = [c for n, c in world.rig.seen.writer if n == "rpg_adjudication"]
    told = [v["player_facing_summary"] for v in json.loads(views)["views"]]
    assert any(
        f"Remarkable Athlete: they move up to {_half(world)} feet without "
        "provoking Opportunity Attacks" in s
        for s in told
    ), told


def test_off_the_map_a_route_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_champion))
    _combat(world, world.me)
    world.adjudication.rolls = [_stated(rr._club(world), BACK)]  # noqa: SLF001
    refused = world.rig.turn("I strike the wolf and spring back.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "no map" in str(refused.pipeline_error_summary)
    assert world.drawn == []


def test_off_the_map_a_companions_move_is_the_gamemasters(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_champion))
    sheet, club = _companion_champion(world)
    _combat(world, _ref(sheet))
    faces[:] = CLUB_CRIT
    gm = _Choices([party._as(_stated(club), sheet)], athlete.MOVE)  # noqa: SLF001
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin strikes the wolf and springs clear."))
    taken = _taken(world)
    assert (taken["result"], taken["off_map"]) == ("moved", True)
    assert taken["up_to_ft"] == _half(world)  # the same build's Speed


# -- a provider omission is never a lost move ---------------------------------


def test_on_a_map_an_attack_naming_no_move_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    _yard(world)
    before = world.rig.revisions()
    world.adjudication.rolls = [rr._club(world)]  # noqa: SLF001
    refused = world.rig.turn("I strike the wolf.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = str(refused.pipeline_error_summary)
    assert "athlete_route" in summary and "athlete_move false" in summary
    assert world.drawn == [] and world.rig.revisions() == before


def test_on_a_map_a_move_declined_in_advance_is_not_asked(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_champion)
    _yard(world)
    faces[:] = CLUB_CRIT
    club = rr._club(world)  # noqa: SLF001
    world.adjudication.rolls = [
        {**club, "weapon_attack": {**club["weapon_attack"], "athlete_move": False}}
    ]
    _delivered(world.rig.turn("I strike the wolf and hold my ground."))
    assert world.sequences.current(world.rig.story_id) is None
    assert _taken(world) == {"offered": False, "reason": "declined"}
    assert _at(world) == START


def test_off_the_map_an_unstated_move_is_offered_at_the_critical_hit(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_champion))
    _combat(world, world.me)
    faces[:] = CLUB_CRIT
    world.adjudication.rolls = [rr._club(world)]  # noqa: SLF001
    _delivered(world.rig.turn("I strike the wolf."))
    ready = world.answer(athlete.STAY)
    _delivered(world.resume(ready.sequence_id))
    taken = _taken(world, ready.sequence_id)
    assert (taken["result"], taken["stated"]) == ("stayed", False)


# -- Tactical Shift: Second Wind's move (classes.md:4757) --------------------


def _shifter(index: Any) -> Any:
    """A Fighter 5 (Tactical Shift), hurt so Second Wind heals."""
    state = _champion_at(index, 5)
    points = state.hit_points
    assert points is not None
    return state.model_copy(
        update={"hit_points": points.model_copy(update={"current": 5})}
    )


def _champion_at(index: Any, level: int) -> Any:
    state = legal_character(
        index,
        "classes.fighter",
        level,
        subclass="classes.fighter.champion",
        hit_die=DieSize.D10,
    )
    return recovery.created_pool(index, state)


def _wind(**fields: Any) -> dict[str, Any]:
    return {
        "check_label": "Second Wind",
        "subsystem_tag": "healing",
        "visibility": "shown",
        "operation": "second_wind",
        **fields,
    }


def _shifted(world: Any) -> Any:
    [wind] = _records(world, "second_wind")
    return wind.get(athlete.TACTICAL_SHIFT.key)


@pytest.mark.parametrize("choice", ["tactical_move", "tactical_stay"])
def test_second_wind_on_the_map_asks_then_the_resume_shifts_the_hero(
    opened: Any, faces: list[int], choice: str  # noqa: F811
) -> None:
    world = opened(_shifter)
    _yard(world)
    faces[:] = [6]
    world.adjudication.rolls = [_wind(tactical_route=[BACK])]
    _delivered(world.rig.turn("I catch my breath and step back."))
    assert _at(world) == START  # asked first
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert [o.option_id for o in view.pending_decision.options] == [
        "tactical_move",
        "tactical_stay",
    ]
    ready = world.answer(choice)
    _delivered(world.resume(ready.sequence_id))
    moved = choice == "tactical_move"
    assert _at(world) == (BACK if moved else START)
    assert _spent(world, world.me) == 0
    assert world.sequences.current(world.rig.story_id) is None  # no Reaction


def test_second_wind_on_the_map_naming_no_move_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_shifter)
    _yard(world)
    world.adjudication.rolls = [_wind()]
    refused = world.rig.turn("I catch my breath.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "tactical_route" in str(refused.pipeline_error_summary)
    assert world.drawn == []


def test_second_wind_off_the_map_offers_tactical_shift_and_tells_the_writer(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_shifter))
    _combat(world, world.me)
    faces[:] = [6]
    world.adjudication.rolls = [_wind()]
    _delivered(world.rig.turn("I catch my breath and slip aside."))
    ready = world.answer("tactical_move")
    _delivered(world.resume(ready.sequence_id))
    [views] = [c for n, c in world.rig.seen.writer if n == "rpg_adjudication"]
    told = [v["player_facing_summary"] for v in json.loads(views)["views"]]
    assert any(
        f"Tactical Shift: they move up to {_half(world)} feet" in s for s in told
    ), told


def test_the_heros_hidden_second_wind_is_refused_before_any_use_or_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_shifter))
    _combat(world, world.me)
    before = world.state()
    world.adjudication.rolls = [_wind(visibility="hidden")]
    refused = world.rig.turn("I catch my breath.")
    _withheld(refused)
    assert world.drawn == [] and world.state() == before  # no use spent


def _withheld(refused: Any) -> None:
    """Refused before any die; as every hidden Turn's failure, the summary
    says neither what nor that anything was hidden (#231 AC6). The precise
    refusal ("propose it shown") is proven at the operation
    (``test_m2_remarkable_athlete``)."""
    from afterworlds.pipeline.rpg.service import _WITHHELD

    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert str(refused.pipeline_error_summary).endswith(_WITHHELD)


def test_the_heros_hidden_melee_attack_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_champion))
    _combat(world, world.me)
    world.adjudication.rolls = [rr._club(world, "hidden")]  # noqa: SLF001
    _withheld(world.rig.turn("I strike the wolf."))
    assert world.drawn == []


def test_a_companions_hidden_second_wind_is_the_gamemasters_and_offers_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """A companion's visibility is the GameMaster's own decision: accepted,
    its move withheld by name, and nobody asked."""
    world = _unmapped(opened(_champion))
    sheet = party._companion(world, _shifter(world.adjudication.index))  # noqa: SLF001
    _combat(world, _ref(sheet))
    faces[:] = [6]
    gm = _Choices(
        [party._as(_wind(visibility="hidden"), sheet)], "tactical_move"  # noqa: SLF001
    )
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin catches a breath."))
    assert _shifted(world) == {"offered": False, "reason": "hidden"}


def test_off_the_map_a_companions_tactical_shift_is_the_gamemasters(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _unmapped(opened(_champion))
    sheet = party._companion(world, _shifter(world.adjudication.index))  # noqa: SLF001
    _combat(world, _ref(sheet))
    faces[:] = [6]
    gm = _Choices([party._as(_wind(), sheet)], "tactical_move")  # noqa: SLF001
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin catches a breath and slips aside."))
    shifted = _shifted(world)
    assert (shifted["result"], shifted["off_map"]) == ("moved", True)
