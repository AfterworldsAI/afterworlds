"""CRD Issue 15d (#231 M2, party lane): Cunning Strike's Withdraw on delivered
Turns, live: a Rogue 5's hit pays a Sneak Attack die and the Rogue moves up
to half its Speed on the scene's map without provoking an Opportunity
Attack; the move spends none of the turn's movement.

The hero's shown hit asks the Sojourner whether to deal Sneak Attack (their
choice, kept): the Turn pauses, and the resume that delivers the hit stages
the move, planned again on the map as it then stands. A companion's choice
is the GameMaster's, taken in the same adjudication, so its Turn stages the
move at once. A declined Sneak Attack or a miss moves nothing; a route
beyond half Speed is refused before any die; a map that changed while the
Turn waited fails the resume whole.

Through the orchestrator, the real adjudication pass and the real
action-resolution sequence (``test_reroll_turn._world``). Authority: the
selected release (C28), recorded and certified as it is (Jumper typed among
it): nothing injected, no stand-in. Nothing here is acceptance.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.mapper import fixture
from afterworlds.mapper import store as map_store
from afterworlds.mapper.coords import parse
from afterworlds.mapper.models import MoveToken
from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.models.rpg import CreatureMoveSelection, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import recovery
from afterworlds.pipeline.rpg.spatial_turn import jumper_typed
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import _Choices
from tests.pipeline.orchestrator.test_m2_martial_turns import (
    _creature,
    _mapped,
    _stab,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _records,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _delivered,
    faces,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

START, BACK = "F8", "D8"  # beside the wolf on G8; 10 feet back, out of reach
TOO_FAR = "B7"  # 20 feet: beyond half of a 30-foot Speed


@pytest.fixture(scope="module")
def candidate() -> Any:  # overrides the recovery module's overlay
    """The selected release itself: ``opened``'s certification remap is then
    the identity. A Thief moves on the map only with Jumper typed."""
    index = selected_index()
    assert jumper_typed(index)
    return index


def _rogue(index: Any) -> Any:
    """A Thief 5 (Cunning Strike)."""
    state = legal_character(
        index, "classes.rogue", 5, subclass="classes.rogue.thief", hit_die=DieSize.D8
    )
    return recovery.created_pool(index, state)


def _withdrawing(roll: dict[str, Any], *route: str, **extra: Any) -> dict[str, Any]:
    attack = {
        **roll["weapon_attack"],
        "cunning_strike": "withdraw",
        "withdraw_route": list(route),
    }
    return {**roll, **extra, "weapon_attack": attack}


def _yard(world: Any) -> UUID:
    """The mill yard: the hero on F8 beside the wolf, a hound beside it."""
    world.rig.spatial._coordination_reader = lambda story: (  # noqa: SLF001
        world.adjudication._coordination(story).document  # noqa: SLF001
    )
    world.rig.spatial._subject_loader = world.adjudication._subject  # noqa: SLF001
    hound = _creature(world, "animals.wolf", "Hound", hp=11)
    _mapped(world, hound, (7, 7))
    _combat(world, world.me)
    return hound


def _combat(world: Any, first: SubjectReference) -> None:
    """An encounter in initiative, *first*'s turn begun; the wolf after."""
    order = [InitiativeEntry(subject=first, total=15)]
    if first != world.me:
        order.append(InitiativeEntry(subject=world.me, total=12))
    order.append(InitiativeEntry(subject=world.foe, total=9))
    with world.rig.session_factory() as s:
        read = coordination.read(s, world.rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, tuple(order), encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(doc, "begin", first, begun_this_turn=False)
        coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
        s.commit()


def _at(world: Any, token: str = fixture.HERO) -> str:
    from afterworlds.mapper.coords import label

    scene = world.rig.spatial.prepare(world.rig.story_id, "")
    assert scene is not None
    found = scene.truth.token(token)
    assert found is not None and found.square is not None
    return label(found.square)


def _spent(world: Any, who: SubjectReference) -> int | None:
    document = world.adjudication._coordination(  # noqa: SLF001
        world.rig.story_id
    ).document
    return coordination.spent_ft(document, who)


def _cunning(attack: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = attack["riders"]["cunning_strike"]
    return result


# -- the hero: a shown hit asks, and the resume moves -------------------------


def test_a_shown_hit_withdraws_the_hero_when_the_sojourner_deals_sneak_attack(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4]
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), BACK),
    ]
    before = world.rig.revisions()
    _delivered(world.rig.turn("I stab the wolf and slip back."))
    assert _at(world) == START and world.rig.revisions() == before  # asked first
    ready = world.answer("sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    [struck] = rr._attacks(world, ready.sequence_id)  # noqa: SLF001
    assert struck["hit"] is True and struck["sneak_attack"]["applied"] is True
    assert _cunning(struck) == {"option": "withdraw", "cost": 1, "result": "withdrew"}
    assert "2d6" in world.drawn  # 3d6 less Withdraw's die
    assert _at(world) == BACK
    assert _spent(world, world.me) == 0  # none of the turn's movement


def test_a_declined_sneak_attack_withdraws_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The choice stays the Sojourner's: declined, no die is paid, the use
    is kept and the Rogue stays where it stood."""
    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4]
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), BACK),
    ]
    _delivered(world.rig.turn("I stab the wolf and slip back."))
    ready = world.answer("no_sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    [struck] = rr._attacks(world, ready.sequence_id)  # noqa: SLF001
    assert struck["sneak_attack"]["applied"] is False
    assert _cunning(struck)["result"] == "not_used"
    assert "2d6" not in world.drawn
    assert _at(world) == START


def test_a_miss_withdraws_nothing(opened: Any, faces: list[int]) -> None:  # noqa: F811
    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [2]
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), BACK),
    ]
    _delivered(world.rig.turn("I stab the wolf and slip back."))
    [struck] = _records(world, "weapon_attack")
    assert struck["hit"] is False
    assert _at(world) == START


def test_a_route_beyond_half_speed_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_rogue)
    hound = _yard(world)
    before = world.rig.revisions()
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), TOO_FAR),
    ]
    refused = world.rig.turn("I stab the wolf and run far back.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "route" in str(refused.pipeline_error_summary)
    assert world.drawn == []
    assert world.rig.revisions() == before and _at(world) == START


def test_steady_aim_leaves_no_speed_to_withdraw(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_rogue)
    hound = _yard(world)
    stab = _withdrawing(_stab(world, hound), BACK)
    stab["weapon_attack"]["steady_aim"] = True
    world.adjudication.rolls = [stab]
    refused = world.rig.turn("I aim, stab and slip back.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Speed 0" in str(refused.pipeline_error_summary)
    assert world.drawn == []


def test_a_map_changed_while_the_turn_waited_fails_the_resume_whole(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The hound takes D8 before the answer: the Withdraw can't end there,
    so the resume applies nothing, and the Rogue is where it stood. The
    answer stays committed; once the hound has gone back, the resume
    delivers once, its dice drawn once."""
    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4]
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), BACK),
    ]
    _delivered(world.rig.turn("I stab the wolf and slip back."))
    _hound_moves(world, "H8", "G7", "F7", "E7", BACK)
    hero_before = world.state()
    ready = world.answer("sneak_attack")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Withdraw can't be made now" in str(failed.pipeline_error_summary)
    assert _at(world) == START and _at(world, "hound") == BACK
    assert world.state() == hero_before  # no damage, no Sneak Attack use kept
    drawn = list(world.drawn)
    _hound_moves(world, BACK, "E7", "F7", "G7", "H8")
    _delivered(world.resume(ready.sequence_id))
    assert _at(world) == BACK
    [struck] = rr._attacks(world, ready.sequence_id)  # noqa: SLF001
    assert _cunning(struck)["result"] == "withdrew"
    assert world.drawn == drawn  # the resume rolled nothing again


def _hound_moves(world: Any, *squares: str) -> None:
    scene = world.rig.spatial.prepare(world.rig.story_id, "")
    assert scene is not None
    with world.rig.session_factory() as s:
        map_store.stage_revision(
            s,
            map_id=scene.record.map_id,
            updates=[
                MoveToken(
                    base_revision=scene.revision.revision,
                    token_id="hound",
                    route=tuple(parse(q) for q in squares),
                )
            ],
            base_revision=scene.revision.revision,
            now=datetime(2026, 12, 30, tzinfo=UTC),
        )
        s.commit()


def test_a_move_then_the_stab_withdraws_on_the_map_the_move_left(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """F8 to F9, still in the wolf's reach, then the stab: the Withdraw goes
    from F9, and the turn has spent only the drawn move's 5 feet."""
    from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute

    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4]
    world.adjudication.rolls = [_withdrawing(_stab(world, hound), BACK)]
    _delivered(
        world.rig.turn(
            "I step to F9, stab the wolf and slip back.",
            DrawnRoute(squares=(START, "F9")),
        )
    )
    assert _at(world) == "F9"
    ready = world.answer("sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    assert _at(world) == BACK
    assert _spent(world, world.me) == 5


def test_a_dash_taken_this_turn_adds_nothing_to_withdraw(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.economy import ACTION, DASHED

    world = opened(_rogue)
    _yard(world)
    story = world.rig.story_id
    base = world.rig.spatial.prepare(story, "")
    assert base is not None
    hero = world.adjudication.character()
    document = world.adjudication._coordination(story).document  # noqa: SLF001
    for key in (ACTION, DASHED):
        document = coordination.take_use(document, world.me, key)
    far = CreatureMoveSelection(
        mover=SubjectRef(kind="character", subject_id=hero.subject_id),
        route=(TOO_FAR,),
    )
    planner = world.rig.spatial.creature_planner(base)
    with pytest.raises(AdjudicationRefusal, match="route along"):
        planner(far, hero, 0, document, (), withdraw=True)


def test_a_hidden_attacks_withdraw_is_refused_before_any_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The token's move would reveal that the hidden hit landed."""
    from afterworlds.models.rpg import RollProposal
    from afterworlds.pipeline.rpg import withdraw
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    world = opened(_rogue)
    hound = _yard(world)
    story = world.rig.story_id
    base = world.rig.spatial.prepare(story, "")
    assert base is not None
    hero = world.adjudication.character()
    document = world.adjudication._coordination(story).document  # noqa: SLF001
    hidden = RollProposal.model_validate(
        _withdrawing(_stab(world, hound), BACK, visibility="hidden")
    )
    planner = world.rig.spatial.creature_planner(base)
    with pytest.raises(AdjudicationRefusal, match="reveal"):
        withdraw.plan_turn(
            [hidden],
            0,
            {0: hero},
            planner,
            {},
            document,
            hero_paused=False,
            pushes=False,
        )
    from afterworlds.models.enums import RollVisibility

    shown = hidden.model_copy(update={"visibility": RollVisibility.SHOWN})
    assert withdraw.plan_turn(
        [shown], 0, {0: hero}, planner, {}, document, hero_paused=False, pushes=False
    )
    # An earlier move that waits on a Reaction (it may stop or lapse there).
    from types import SimpleNamespace

    edge = RollProposal.model_validate(rr._edge("begin_turn", world.me))  # noqa: SLF001
    waiting = SimpleNamespace(pause=None, exits=("goblin",), triggers=())
    with pytest.raises(AdjudicationRefusal, match="waits on a Reaction"):
        withdraw.plan_turn(
            [edge, shown],
            0,
            {0: hero, 1: hero},
            planner,
            {0: waiting},
            document,
            hero_paused=False,
            pushes=False,
        )


# -- the destination, confirmed; "you move", recorded -------------------------


def _uses(world: Any, who: SubjectReference) -> set[str]:
    document = world.adjudication._coordination(  # noqa: SLF001
        world.rig.story_id
    ).document
    return {u.key for u in document.uses if u.subject == who}


def test_the_question_names_the_destination_and_offers_staying_put(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The Sojourner confirms the Withdraw to D8 or keeps all three dice and
    stays: the Cunning Strike is then declined, nothing moves, nothing paid,
    and no move is recorded."""
    from afterworlds.pipeline.rpg.withdraw import MOVED

    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4, 5]
    world.adjudication.rolls = [_withdrawing(_stab(world, hound), BACK)]
    _delivered(world.rig.turn("I stab the wolf and slip back."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    options = {
        o.option_id: o.player_visible_label for o in view.pending_decision.options
    }
    assert list(options) == [
        "sneak_attack",
        "sneak_attack_no_withdraw",
        "no_sneak_attack",
    ]
    assert options["sneak_attack"].endswith(f"and Withdraw to {BACK}")
    assert "2d6" in options["sneak_attack"]
    assert "3d6" in options["sneak_attack_no_withdraw"]
    ready = world.answer("sneak_attack_no_withdraw")
    _delivered(world.resume(ready.sequence_id))
    [struck] = rr._attacks(world, ready.sequence_id)  # noqa: SLF001
    assert struck["sneak_attack"]["applied"] is True
    assert "cunning_strike_paid" not in struck["sneak_attack"]
    assert _cunning(struck)["result"] == "declined"
    assert "3d6" in world.drawn
    assert _at(world) == START and _spent(world, world.me) == 0
    assert MOVED not in _uses(world, world.me)


def test_a_withdraw_is_recorded_as_a_move_though_no_feet_are_spent(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Withdraw says "you move"; Steady Aim needs "haven't moved during this
    turn". The resume that moves the Rogue records the move's use on its
    own turn, though no movement is spent; Steady Aim reads that use
    (``test_m2_riders``). A Rogue with no Extra Attack has no second attack
    to aim this turn, so a later delivery is refused by the Attack action
    first, before any die."""
    from afterworlds.pipeline.rpg.withdraw import MOVED

    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4]
    stab = _stab(world, hound)  # read while the club is the only item
    aim = copy.deepcopy(stab)
    aim["weapon_attack"]["steady_aim"] = True
    world.adjudication.rolls = [_withdrawing(stab, BACK)]
    _delivered(world.rig.turn("I stab the wolf and slip back."))
    ready = world.answer("sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    assert _at(world) == BACK and _spent(world, world.me) == 0
    assert MOVED in _uses(world, world.me)
    drawn, before = list(world.drawn), world.rig.revisions()
    world.adjudication.rolls = [aim]
    refused = world.rig.turn("I steady my aim.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == drawn and world.rig.revisions() == before


def test_the_withdraw_may_be_followed_by_the_rogues_own_end_turn(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The legitimate follow-up across the pause: the end of the Rogue's
    turn reads no map, so it resolves on the resume with the Withdraw."""
    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 2, 3, 4]
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), BACK),
        rr._edge("end_turn", world.me),  # noqa: SLF001
    ]
    _delivered(world.rig.turn("I stab the wolf, slip back and end my turn."))
    ready = world.answer("sneak_attack")
    _delivered(world.resume(ready.sequence_id))
    assert _at(world) == BACK
    document = world.adjudication._coordination(  # noqa: SLF001
        world.rig.story_id
    ).document
    assert document.active is None  # the Rogue's turn ended after the move


def test_a_map_reading_operation_after_the_withdraw_is_still_refused(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_rogue)
    hound = _yard(world)
    before = world.rig.revisions()
    world.adjudication.rolls = [
        _withdrawing(_stab(world, hound), BACK),
        rr._edge("end_turn", world.me),  # noqa: SLF001
        # The wolf's turn, whose moves read the map before the Withdraw.
        rr._edge("begin_turn", world.foe),  # noqa: SLF001
    ]
    refused = world.rig.turn("I stab and slip back; the wolf's turn begins.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "last operation" in str(refused.pipeline_error_summary)
    assert world.drawn == [] and world.rig.revisions() == before


def test_a_steady_aim_already_taken_leaves_withdraw_no_speed(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Aim delivered first (Speed 0 to the end of the turn): a Withdraw
    planned on that state is refused by name, not as an unreachable route."""
    from afterworlds.pipeline.rpg import withdraw
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    world = opened(_rogue)
    hound = _yard(world)
    faces[:] = [15, 16, 2, 3, 4, 5]
    aim = _stab(world, hound)
    aim["weapon_attack"]["steady_aim"] = True
    world.adjudication.rolls = [aim]
    _delivered(world.rig.turn("I steady my aim and stab the wolf."))
    if world.sequences.current(world.rig.story_id) is not None:
        ready = world.answer("no_sneak_attack")
        _delivered(world.resume(ready.sequence_id))
    story = world.rig.story_id
    base = world.rig.spatial.prepare(story, "")
    assert base is not None
    hero = world.adjudication.character()
    document = world.adjudication._coordination(story).document  # noqa: SLF001
    planner = world.rig.spatial.creature_planner(base)
    with pytest.raises(AdjudicationRefusal, match="Speed 0"):
        withdraw.plan(planner, hero, (BACK,), document)


# -- the planner's Withdraw budget --------------------------------------------


def test_the_same_route_without_withdraw_meets_the_wolfs_reach(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The control: planned as an ordinary move, leaving the wolf's reach is
    an Opportunity Attack; as Withdraw it is none, at half Speed."""
    world = opened(_rogue)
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
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    with pytest.raises(AdjudicationRefusal, match="could make an Opportunity Attack"):
        planner(selection, hero, 0, document, ())  # leaving the wolf's reach
    withdrawn = planner(selection, hero, 0, document, (), withdraw=True)
    assert not (withdrawn.exits or withdrawn.triggers or withdrawn.pause)
    assert withdrawn.outcome.distance_ft == 10
    assert withdrawn.outcome.dash is False and withdrawn.outcome.source == "withdraw"
    far = selection.model_copy(update={"route": (TOO_FAR,)})
    with pytest.raises(AdjudicationRefusal, match="route along"):
        planner(far, hero, 0, document, (), withdraw=True)  # 20 ft > half of 30


# -- a companion: the GameMaster's choice, staged in its own Turn ------------


def _companion_rogue(world: Any) -> tuple[UUID, dict[str, Any]]:
    """A Thief 5 companion with a dagger, on G7 beside the wolf (the hero on
    F8 is the ally beside it), and its dagger attack."""
    state = _rogue(world.adjudication.index)
    sheet = party._companion(world, state)  # noqa: SLF001
    club = party._club_of(world, sheet, sheet)  # noqa: SLF001 — its only item yet
    # The map's reader reads the companion as the adjudication does.
    world.rig.spatial._subject_loader = world.companion_read  # noqa: SLF001
    with world.rig.session_factory() as s:
        create_item(
            s,
            world.adjudication.index,
            Holder(HolderKind.CHARACTER, sheet),
            "equipment.weapons.dagger",
            equipped=True,
            now="t",
        )
        s.commit()
        [dagger] = [
            i
            for i in items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
            if i.record_key == "equipment.weapons.dagger"
        ]
    attack = {
        **club["weapon_attack"],
        "weapon_item_id": str(dagger.item_id),
        "ability": "dexterity",
        "hands": {
            "held": [{"item_id": str(dagger.item_id), "hands": 1}],
            "free_hands": 1,
        },
        "allies_within_5_feet_of_target": [
            {"kind": "character", "subject_id": str(world.me.subject_id)}
        ],
    }
    return sheet, {**club, "check_label": "Dagger attack", "weapon_attack": attack}


def _with_companion_token(
    world: Any, sheet: UUID, square: tuple[int, int] = (6, 6)
) -> None:
    """The mill yard: the hero on F8, the wolf on G8, Tamsin on *square*."""
    from afterworlds.mapper.models import Token

    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{world.rig.sheet.sheet_id}",
            goblin_ref=f"creature:{world.wolf}",
        ),
        with_hidden=False,
    )
    tokens = tuple(
        t.model_copy(update={"square": (5, 7)}) if t.token_id == fixture.HERO else t
        for t in snap.tokens
    )
    tamsin = Token(
        token_id="tamsin",
        glyph="T",
        ref=f"character:{sheet}",
        side="party",
        square=square,
    )
    with world.rig.session_factory() as s:
        map_store.begin_scene(
            s,
            story_id=world.rig.story_id,
            place_key="withdraw-yard",
            label="The withdraw yard",
            snapshot=snap.model_copy(update={"tokens": (*tokens, tamsin)}),
            seed=fixture.SEED,
            now=datetime(2026, 12, 30, tzinfo=UTC),
        )
        s.commit()


@pytest.mark.parametrize("choice", ["sneak_attack", "no_sneak_attack"])
def test_a_companions_withdraw_is_the_gamemasters_and_lands_in_its_turn(
    opened: Any, faces: list[int], choice: str  # noqa: F811
) -> None:
    world = opened(_rogue)
    world.rig.spatial._coordination_reader = lambda story: (  # noqa: SLF001
        world.adjudication._coordination(story).document  # noqa: SLF001
    )
    sheet, stab = _companion_rogue(world)
    _with_companion_token(world, sheet)
    _combat(world, _ref(sheet))
    hero_before = world.state()
    faces[:] = [15, 2, 3, 4]
    gm = _Choices(
        [
            party._as(_withdrawing(stab, "G5"), sheet),  # noqa: SLF001
        ],
        choice,
    )
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin stabs the wolf and slips away."))
    [struck] = _records(world, "weapon_attack")
    assert struck["sneak_attack"]["applied"] is (choice == "sneak_attack")
    assert _at(world, "tamsin") == ("G5" if choice == "sneak_attack" else "G7")
    assert _spent(world, _ref(sheet)) == 0
    from afterworlds.pipeline.rpg.withdraw import MOVED

    # "You move": recorded on its own turn only when it moved.
    assert (MOVED in _uses(world, _ref(sheet))) is (choice == "sneak_attack")
    assert world.state() == hero_before  # the hero's sheet is untouched


def _ref(sheet: UUID) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=sheet)
