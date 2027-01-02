"""#231 M2 (C31 proposal A): ending a turn in another creature's space,
through the real adjudication pass, the real ``creature_move`` planner and
the real ``end_turn`` edge on the mill-yard fixture.

* Judged at the subject's own ``end_turn``, after its expiry and repeat saves,
  on the map the Turn's operations before it leave, read from their records:
  a leg a companion's hit stopped lands nothing.
* The historical C30 file types no trigger: a shared end refuses (never
  skips), and one alone records ``alone``. The selected C31 applies Prone,
  or records the exception (deferred until C31 is certified).
* A creature the party can't see in the space: the refusal is player-safe.
* A resumed delivery's turn end is judged on the map the rest of its move
  leaves (the orchestrator's ``_shared_ends``).
"""

from __future__ import annotations

import dataclasses
import functools
import json
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import InitiativeEntry, SubjectReference
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ResolvedAdjudicationRecord, SheetEffect, TurnEdge
from afterworlds.pipeline.rpg import shared_space, spatial_turn
from afterworlds.pipeline.rpg.capability import (
    CERTIFIED_RELEASE,
    AdjudicationRefusal,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_companion_moves import (
    _adjudicate,
    _combat,
    _companion,
    _move,
    _sref,
    _Yard,
)
from tests.pipeline.rpg.test_companion_moves import _answer as _hit_answer
from tests.pipeline.rpg.test_m2_shared_space import c30_index, c31_index
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _creature

LURKER = "lurker"


@functools.lru_cache(maxsize=1)
def _c30() -> AuthorityIndex:
    return c30_index()


def _on(subject: Any, index: AuthorityIndex) -> Any:
    """*subject* read under *index*, its stored binding with it."""
    stored = dataclasses.replace(subject.stored, binding=index.binding)
    return dataclasses.replace(subject, stored=stored, index=index)


def _yard(
    *,
    wren_at: str = "G8",
    ash_at: str | None = None,
    lurker: bool = False,
    c30: bool = False,
) -> _Yard:
    """The mill yard: the goblin at G8, the hero at B5, the companion Wren
    at *wren_at* (G8: in the goblin's space), a second companion Ash at
    *ash_at*, and with *lurker* a hidden creature in the goblin's space that
    this Turn doesn't read. Every subject on the selected, certified C31,
    or with *c30* on the historical C30 file (negative control)."""
    index = _c30() if c30 else c31_index()
    hero, wren, ash = (
        _on(s, index) for s in (_attacker(CLUB), _companion(), _companion())
    )
    goblin = _on(_creature(GOBLIN_TEMPLATE), index)
    if ash_at is not None:
        tokens_ash = [
            Token(
                token_id="ash",
                glyph="A",
                ref=f"character:{ash.subject_id}",
                side="party",
                label="Ash",
                square=coords.parse(ash_at),
            )
        ]
    else:
        tokens_ash = []
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{hero.subject_id}",
            goblin_ref=f"creature:{goblin.subject_id}",
        ),
        with_hidden=False,
    )
    tokens = [
        (
            t.model_copy(update={"square": coords.parse("B5")})
            if t.token_id == fixture.HERO
            else t
        )
        for t in snap.tokens
    ]
    tokens.append(
        Token(
            token_id="wren",
            glyph="W",
            ref=f"character:{wren.subject_id}",
            side="party",
            label="Wren",
            square=coords.parse(wren_at),
        )
    )
    if lurker:
        tokens.append(
            Token(
                token_id=LURKER,
                glyph="l",
                ref=f"creature:{uuid4()}",
                side="hostile",
                label="Lurker",
                square=coords.parse("G8"),
                hidden=True,
            )
        )
    tokens.extend(tokens_ash)
    return _Yard(
        hero, goblin, wren, ash, snap.model_copy(update={"tokens": tuple(tokens)})
    )


def _end(who: Any) -> dict[str, Any]:
    return {
        "check_label": "The turn ends",
        "subsystem_tag": "turn",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "end_turn",
        "subject": _sref(who),
        **({"actor": _sref(who)} if isinstance(who, TurnCharacter) else {}),
    }


def _shared(record: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(record.modifiers_json)[shared_space.COMPONENT]
    return data


def _prone_on(record: Any, subject: Any) -> list[Any]:
    return [
        e
        for e in record.sheet_effects
        if e.operation == "apply_condition"
        and json.loads(e.value_json)["condition"] == "prone"
        and e.subject_id == subject.subject_id
    ]


def _goblin_turn(yard: _Yard) -> Any:
    return _combat(yard, yard.goblin, yard.hero, yard.wren, yard.ash)


# -- the historical C30 file: refused on its projection -------------------------


def test_c30_refuses_a_turn_ended_in_a_shared_space() -> None:
    yard = _yard(c30=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, _goblin_turn(yard), [_end(yard.goblin)])
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert "47a65e5a" in caught.value.detail


def test_a_c30_shared_end_refuses_before_any_die() -> None:
    """Wren ends in the goblin's space after her attack: refused before the
    attack rolls (no face is given; a die would fail the test)."""
    from tests.pipeline.rpg.test_companion_moves import _club

    yard = _yard(c30=True)
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, document, [_club(yard.wren, yard.goblin), _end(yard.wren)])
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_a_subject_bound_to_c30_is_refused_by_its_own_binding() -> None:
    """The rule is read on the subject's own index: the goblin and hero on
    C31, Wren still on C30, and Wren's end refuses on hers."""
    yard = _yard()
    yard = dataclasses.replace(yard, wren=_on(yard.wren, _c30()))
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, document, [_end(yard.wren)])
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


# -- the selected, certified C31 -----------------------------------------------


def test_a_turn_ended_alone_records_alone_and_adds_nothing() -> None:
    yard = _yard(wren_at="H8")
    [ended] = _adjudicate(yard, _goblin_turn(yard), [_end(yard.goblin)]).proposals
    assert _shared(ended) == {
        "source_refs": ["play.combat › ending_in_occupied_space"],
        "status": "alone",
    }
    assert _prone_on(ended, yard.goblin) == []


def _leaving_ash(yard: _Yard, after_hit: str) -> list[dict[str, Any]]:
    """The goblin, in Ash's space, steps out of Wren's reach (H8) at once:
    Wren answers first, then the leg."""
    return [
        _hit_answer(yard, yard.wren),
        _move(yard.goblin, "F8", after_hit=after_hit),
        _end(yard.goblin),
    ]


def test_the_same_leg_landed_leaves_the_goblin_alone() -> None:
    yard = _yard(wren_at="H8", ash_at="G8")
    result = _adjudicate(yard, _goblin_turn(yard), _leaving_ash(yard, "stop"), 1)
    *_, moved, ended = result.proposals
    assert moved.creature_move is not None
    assert _shared(ended)["status"] == "alone"


def test_an_unseen_creature_in_the_space_keeps_the_refusal_player_safe() -> None:
    yard = _yard(wren_at="H8", lurker=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, _goblin_turn(yard), [_end(yard.goblin)])
    assert caught.value.detail == spatial_turn.MOVE_REFUSED
    assert LURKER not in str(caught.value)


def test_c31_a_small_goblin_in_a_medium_companion_s_space_is_prone() -> None:
    yard = _yard()
    [ended] = _adjudicate(yard, _goblin_turn(yard), [_end(yard.goblin)]).proposals
    [prone] = _prone_on(ended, yard.goblin)
    assert prone.subject_kind == "creature"
    record = _shared(ended)
    assert record["status"] == "owed" and record["prone"] == "applied"
    assert record["certificate"] == shared_space.read(yard.goblin.index)
    assert record["certificate"]["projection_uuid"] == str(CERTIFIED_RELEASE[2])
    # Names no creature: one there may be unseen.
    assert "wren" not in json.dumps(record).lower()


def test_c31_a_medium_companion_in_a_small_goblin_s_space_is_exempt() -> None:
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    [ended] = _adjudicate(yard, document, [_end(yard.wren)]).proposals
    assert _prone_on(ended, yard.wren) == []
    assert _shared(ended)["status"] == "exempt"


def test_c31_the_lapsed_leg_leaves_the_goblin_prone_in_ash_s_space() -> None:
    yard = _yard(wren_at="H8", ash_at="G8")
    result = _adjudicate(yard, _goblin_turn(yard), _leaving_ash(yard, "stop"), 18, 3)
    ended = result.proposals[-1]
    assert len(_prone_on(ended, yard.goblin)) == 1
    assert _shared(ended)["status"] == "owed"


def test_a_drag_s_delta_lands_the_dragged_token_too() -> None:
    """``moved`` lands every token a plan moved (its mover and a creature it
    drags), not only the mover's."""
    yard = _yard(wren_at="H8")

    def at(snap: Any, **where: str) -> Any:
        return snap.model_copy(
            update={
                "tokens": tuple(
                    (
                        t.model_copy(update={"square": coords.parse(where[t.token_id])})
                        if t.token_id in where
                        else t
                    )
                    for t in snap.tokens
                )
            }
        )

    plan = SimpleNamespace(
        token_id=fixture.GOBLIN,
        scene=SimpleNamespace(truth=yard.snap),
        after=SimpleNamespace(
            truth=at(yard.snap, **{fixture.GOBLIN: "E8", "wren": "D8"})
        ),
    )
    truth = shared_space.moved(yard.snap, [(0, plan)])  # type: ignore[list-item]
    wren = truth.token("wren")
    assert wren is not None and wren.square == coords.parse("D8")


def test_c31_moving_clear_is_judged_on_the_later_map() -> None:
    """The goblin moves clear, so its end is alone even under C31."""
    yard = _yard()
    result = _adjudicate(
        yard,
        _goblin_turn(yard),
        [_move(yard.goblin, "F8"), _end(yard.goblin)],
    )
    ended = result.proposals[-1]
    assert _shared(ended)["status"] == "alone"
    assert _prone_on(ended, yard.goblin) == []


# -- the encounter's roster is the Turn's reads ----------------------------------


def test_the_roster_s_combatants_are_read_with_the_turn() -> None:
    """Ash, in the order but named by no proposal, is read and in the
    Turn's reads (what a resume's ``sequence._read`` compares, and the
    commit rechecks), so a resume judges her as the first run did."""
    from afterworlds.models.rpg import RollProposal
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID

    yard = _yard(wren_at="H8", ash_at="G8")
    document = _goblin_turn(yard)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=yard.load,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 2, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    )
    ended = [RollProposal.model_validate(_end(yard.goblin))]
    reads = service.prepare_turn(_STORY_ID, yard.hero, ended).reads()["subjects"]
    assert f"character:{yard.ash.subject_id}" in reads


def test_an_unreadable_combatant_refuses_before_any_die() -> None:
    yard = _yard(wren_at="H8")
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    stranger = SubjectReference(kind="character", subject_id=uuid4())
    document = document.model_copy(
        update={
            "encounter": document.encounter.model_copy(  # type: ignore[union-attr]
                update={
                    "order": (
                        *document.encounter.order,  # type: ignore[union-attr]
                        InitiativeEntry(subject=stranger, total=1),
                    )
                }
            )
        }
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, document, [_end(yard.goblin)])
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert str(stranger.subject_id) not in str(caught.value)


# -- preflight: what a resume couldn't get past refuses before the pause ---------


def _scene(yard: _Yard) -> shared_space.Scene:
    return shared_space.Scene(yard.snap, {}, {}, {})


def _op(operation: str, who: Any) -> Any:
    kind = "creature" if isinstance(who, TurnCreature) else "character"
    return SimpleNamespace(
        operation=operation,
        subject=SimpleNamespace(kind=kind, subject_id=who.subject_id),
    )


def _preflight(yard: _Yard, proposals: list[Any], **kw: Any) -> None:
    shared_space.preflight(_scene(yard), proposals, yard.hero, _subjects(yard), **kw)


def test_a_resumed_end_owing_prone_before_a_later_operation_is_the_replays() -> None:
    """Nothing moves before the end (``fixed_map``): the replay judges it in
    operation order on the map it reads, so the Turn may pause. A move
    planned before it still refuses now (LATER): the delivery plans that."""
    yard = _yard()
    proposals = [_op("end_turn", yard.goblin), _op("attack", yard.wren)]
    _preflight(yard, proposals, pause_at=0)
    still = SimpleNamespace(
        scene=SimpleNamespace(truth=yard.snap),
        after=SimpleNamespace(truth=yard.snap),
        pause=None,
    )
    scene = shared_space.Scene(yard.snap, {0: still}, {}, {})  # type: ignore[dict-item]
    with pytest.raises(AdjudicationRefusal) as caught:
        shared_space.preflight(
            scene,
            [_op("creature_move", yard.wren), *proposals],
            yard.hero,
            _subjects(yard),
            pause_at=0,
        )
    assert caught.value.detail == shared_space.LATER


def test_a_replay_judges_an_end_only_where_no_record_before_it_moved() -> None:
    """A replay's map is the stored one with nothing planned on it: an end
    after a creature's move is left to the delivery, which plans the rest."""
    yard = _yard()
    still = _record(yard.wren, edge="begin")
    moved = _record(yard.goblin, edge="begin").model_copy(
        update={
            "turn_edge": None,
            "creature_move": SimpleNamespace(),  # a move landed before the end
        }
    )
    replay = shared_space.Scene(yard.snap, {}, {}, {}, resumed=True)
    assert replay.judges([still])
    assert not replay.judges([still, moved])
    assert _scene(yard).judges([still, moved])  # a first run plans its moves


def test_the_same_order_resolved_in_the_first_run_is_left_to_it() -> None:
    """No pause before the end: the first run judges it in operation order,
    the Prone in the state the later operation reads."""
    yard = _yard()
    proposals = [_op("end_turn", yard.goblin), _op("attack", yard.wren)]
    _preflight(yard, proposals, pause_at=None)
    _preflight(yard, proposals, pause_at=2)


def test_a_common_interrupted_turn_ending_last_is_unaffected() -> None:
    """The end last (edges after it only): the resume settles it."""
    yard = _yard()
    proposals = [
        _op("creature_move", yard.goblin),
        _op("end_turn", yard.goblin),
        _op("begin_turn", yard.hero),
    ]
    _preflight(yard, proposals, pause_at=0)


def test_a_resumed_end_that_owes_nothing_may_precede_operations() -> None:
    """Medium Wren in the Small goblin's space: exempt, whatever follows."""
    yard = _yard()
    proposals = [_op("end_turn", yard.wren), _op("attack", yard.goblin)]
    _preflight(yard, proposals, pause_at=0)


def test_a_resumed_end_an_unread_creature_could_decide_refuses_now() -> None:
    yard = _yard(wren_at="H8", lurker=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        _preflight(yard, [_op("end_turn", yard.goblin)], pause_at=0)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail == spatial_turn.MOVE_REFUSED  # player-safe


def test_a_place_the_interrupted_move_may_stop_counts() -> None:
    """The hero, alone at B5, may stop at G8 in the goblin's and Wren's
    space: Medium beside Medium Wren owes Prone, so a later operation
    refuses now; with no stop there, nothing does."""
    yard = _yard()
    proposals = [_op("end_turn", yard.hero), _op("attack", yard.wren)]
    _preflight(yard, proposals, pause_at=0)
    with pytest.raises(AdjudicationRefusal) as caught:
        _preflight(
            yard, proposals, pause_at=0, stops=((fixture.HERO, coords.parse("G8")),)
        )
    assert caught.value.detail == shared_space.LATER


def _with_story_bystander(yard: _Yard, at: str = "G8") -> _Yard:
    """*yard* with a hidden creature the narration placed at *at* (``story:``,
    no instance): only the GameMaster can settle its size."""
    bystander = Token(
        token_id="bystander",
        glyph="b",
        ref="story:bystander",
        side="hostile",
        label="Bystander",
        square=coords.parse(at),
        hidden=True,
    )
    snap = yard.snap.model_copy(update={"tokens": (*yard.snap.tokens, bystander)})
    return dataclasses.replace(yard, snap=snap)


def _asks(yard: _Yard) -> dict[int, dict[str, Any]]:
    return shared_space.to_determine(
        _scene(yard), [_op("end_turn", yard.goblin)], yard.hero, _subjects(yard)
    )


def test_no_size_is_asked_where_another_creature_already_owes_the_prone() -> None:
    """Owner decision A, "when needed": the Small goblin ending in Medium
    Wren's space owes Prone whatever the story bystander's size, so the
    GameMaster is not asked for it. The end is then judged owed on its own."""
    yard = _with_story_bystander(_yard(wren_at="G8"))
    assert _asks(yard) == {}
    result = shared_space.at_turn_end(
        yard.goblin, fixture.GOBLIN, yard.snap, {"wren": yard.wren}
    )
    assert result.status == "owed"


def test_the_same_bystander_alone_is_asked_for() -> None:
    """Control: with Wren away (H8) only the bystander shares the space,
    and its size decides, so it is asked for."""
    yard = _with_story_bystander(_yard(wren_at="H8"))
    assert _asks(yard) == {0: {"bystander": ("story:bystander", shared_space._ORDER)}}


def test_a_resumed_end_another_creature_decides_is_not_held_by_an_unknown() -> None:
    """PR #269 P2: resumed, the Small goblin ending in Medium Wren's space
    owes Prone whatever the story bystander's size, so the preflight agrees
    with :func:`to_determine` (nothing asked) and :func:`at_turn_end` (owed):
    no refusal for the unknown. A later operation is the replay's to order
    with nothing moving; after a paused move it still refuses (LATER)."""
    yard = _with_story_bystander(_yard(wren_at="G8"))
    end = [_op("end_turn", yard.goblin)]
    _preflight(yard, end, pause_at=0)
    assert (
        shared_space.to_determine(
            _scene(yard), end, yard.hero, _subjects(yard), pause_at=0
        )
        == {}
    )
    later = [*end, _op("attack", yard.wren)]
    _preflight(yard, later, pause_at=0)
    with pytest.raises(AdjudicationRefusal) as caught:
        _preflight(yard, later, pause_at=0, stops=((fixture.HERO, coords.parse("B5")),))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert caught.value.detail == spatial_turn.MOVE_REFUSED  # hidden: player-safe


def test_a_resumed_end_the_unknown_alone_decides_still_refuses() -> None:
    """Control: Wren away (H8), the story bystander alone decides, so the
    resumed end refuses unknown, naming nothing (it is hidden)."""
    yard = _with_story_bystander(_yard(wren_at="H8"))
    with pytest.raises(AdjudicationRefusal) as caught:
        _preflight(yard, [_op("end_turn", yard.goblin)], pause_at=0)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail == spatial_turn.MOVE_REFUSED


def test_a_decided_map_does_not_mask_an_unknown_on_another() -> None:
    """Each candidate map on its own: on the base map Wren at G8 decides the
    goblin's Prone, but where the goblin may stop (H8) only the story
    bystander shares, and its size decides there. The resume still refuses,
    and the GameMaster is asked for that size."""
    yard = _with_story_bystander(_yard(wren_at="G8"), at="H8")
    end = [_op("end_turn", yard.goblin)]
    stops = ((fixture.GOBLIN, coords.parse("H8")),)
    with pytest.raises(AdjudicationRefusal) as caught:
        _preflight(yard, end, pause_at=0, stops=stops)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert caught.value.detail == spatial_turn.MOVE_REFUSED
    asks = shared_space.to_determine(
        _scene(yard), end, yard.hero, _subjects(yard), pause_at=0, stops=stops
    )
    assert asks == {0: {"bystander": ("story:bystander", shared_space._ORDER)}}
    _preflight(yard, end, pause_at=0)  # without that stop, nothing refuses


def test_a_c30_bound_resumed_end_refuses_now() -> None:
    yard = _yard(c30=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        _preflight(yard, [_op("end_turn", yard.goblin)], pause_at=0)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


# -- a flight-loss fall's landing (orchestrator ``_shared_landing_held``) ---------


def _held(hero: Any, *records: Any, judged: bool = False) -> bool:
    from afterworlds.pipeline.orchestrator.service import _shared_landing_held
    from afterworlds.pipeline.rpg.models import AdjudicationPassResult

    result = AdjudicationPassResult(proposals=records, writer_views=())
    # No scene or outcome: a lifted hold reads neither.
    return _shared_landing_held(None, None, hero, result, judged=judged)  # type: ignore[arg-type]


def test_c31_leaves_a_landing_to_the_hero_s_own_turn_end() -> None:
    """The rule reads at the hero's own end, on the map it then stands on
    (moved clear or not): a landing in this Turn isn't held for it."""
    yard = _yard()
    assert _held(yard.hero) is False
    assert _held(yard.hero, _record(yard.goblin)) is False  # another's end


def test_c31_a_fall_first_is_judged_by_the_end_after_it() -> None:
    """The fall before the Turn's operations lands on the map they resolve
    on, so the hero's end in the records judged the landing."""
    yard = _yard()
    assert _held(yard.hero, _record(yard.hero), judged=True) is False


def _paralyzed(hero: Any) -> Any:
    """A record that Paralyzes *hero* (what brings a flier down)."""
    effect = SheetEffect(
        target="paralyzed",
        operation="apply_condition",
        value_json=json.dumps(
            {
                "instance_id": "p",
                "condition": "paralyzed",
                "visibility": "visible",
                "source": {"record_key": "monsters.lich.lich", "component_key": "x"},
            }
        ),
        subject_kind="character",
        subject_id=hero.subject_id,
    )
    return _record(hero, effect).model_copy(update={"turn_edge": None})


def test_c31_a_knock_down_after_the_hero_s_end_is_left_to_its_next_end() -> None:
    """The hero's end, then another's turn Paralyzes it: the landing comes
    after that end, so the next one judges it."""
    yard = _yard()
    assert _held(yard.hero, _record(yard.hero), _paralyzed(yard.hero)) is False


def test_c31_a_knock_down_before_the_hero_s_own_end_is_held() -> None:
    """Paralyzed, then its own end in the same records: the fall landed
    before that end, which resolved without the landing (unsupported order),
    so the landing in Wren's space is held as before."""
    yard = _yard(wren_at="B5")
    scene = SimpleNamespace(
        mover=SimpleNamespace(
            profile=SimpleNamespace(token_id=fixture.HERO, dead=(), size="medium")
        ),
        truth=yard.snap,
    )
    landing = SimpleNamespace(
        updates=(SimpleNamespace(token_id=fixture.HERO, sharing=("wren",)),)
    )
    from afterworlds.pipeline.orchestrator.service import _shared_landing_held
    from afterworlds.pipeline.rpg.models import AdjudicationPassResult

    records = (_paralyzed(yard.hero), _record(yard.hero))
    result = AdjudicationPassResult(proposals=records, writer_views=())
    assert _shared_landing_held(scene, landing, yard.hero, result) is True  # type: ignore[arg-type]
    swapped = result.model_copy(update={"proposals": records[::-1]})
    assert _shared_landing_held(scene, landing, yard.hero, swapped) is False  # type: ignore[arg-type]


# -- interrupted and resumed ---------------------------------------------------


def _record(subject: Any, *effects: SheetEffect, edge: str = "end") -> Any:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return ResolvedAdjudicationRecord(
        check_label="edge",
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json=json.dumps({"operation": f"{edge}_turn"}),
        total=0,
        outcome="undetermined",
        sheet_effects=effects,
        source="ai",
        gm_cheating_at_roll=False,
        turn_edge=TurnEdge(
            kind=edge,  # type: ignore[arg-type]
            subject={"kind": kind, "subject_id": subject.subject_id},  # type: ignore[arg-type]
        ),
    )


def _subjects(yard: _Yard) -> dict[tuple[str, str], Any]:
    return {
        ("creature", str(yard.goblin.subject_id)): yard.goblin,
        ("character", str(yard.wren.subject_id)): yard.wren,
    }


def test_resumed_end_last_in_its_delivery_takes_its_prone() -> None:
    yard = _yard()
    records = (_record(yard.wren, edge="begin"), _record(yard.goblin))
    out = shared_space.settle_resumed(
        records, lambda _at: yard.snap, yard.hero, _subjects(yard)
    )
    assert out[0] == records[0]
    assert len(_prone_on(out[1], yard.goblin)) == 1


def test_a_resumed_end_then_the_next_begin_takes_its_prone() -> None:
    """Edges after an end resolve without reading its Prone."""
    yard = _yard()
    records = (_record(yard.goblin), _record(yard.wren, edge="begin"))
    out = shared_space.settle_resumed(
        records, lambda _at: yard.snap, yard.hero, _subjects(yard)
    )
    assert len(_prone_on(out[0], yard.goblin)) == 1
    assert out[1] == records[1]


def test_resumed_end_owing_prone_before_a_later_operation_refuses() -> None:
    """A non-edge record after the end resolved without the Prone it owes
    (preflight refuses that shape before any pause; this is the backstop)."""
    yard = _yard()
    later = _record(yard.wren, edge="begin").model_copy(update={"turn_edge": None})
    with pytest.raises(AdjudicationRefusal) as caught:
        shared_space.settle_resumed(
            (_record(yard.goblin), later),
            lambda _at: yard.snap,
            yard.hero,
            _subjects(yard),
        )
    assert caught.value.detail == shared_space.LATER


def test_a_resumed_end_already_judged_on_the_first_run_is_left() -> None:
    yard = _yard()
    judged = _record(yard.goblin).model_copy(
        update={"modifiers_json": json.dumps({shared_space.COMPONENT: {}})}
    )
    out = shared_space.settle_resumed(
        (judged,), lambda _at: yard.snap, yard.hero, _subjects(yard)
    )
    assert out == (judged,)


def _orchestrator(yard: _Yard, stored: Any) -> Any:
    spatial = SimpleNamespace(
        prepare=lambda _story, _text: (
            None
            if stored is None
            else SimpleNamespace(truth=stored, record=SimpleNamespace(map_id=uuid4()))
        ),
        scene_after=lambda _scene, _move: SimpleNamespace(truth=stored),
    )
    return SimpleNamespace(_spatial=spatial)


def _resume(yard: _Yard, records: tuple[Any, ...], stored: Any, **rests: Any) -> Any:
    from afterworlds.pipeline.orchestrator.service import OrchestratorService
    from afterworlds.pipeline.rpg.models import AdjudicationPassResult

    delivery = SimpleNamespace(
        delivered=0,
        prepared=SimpleNamespace(
            sheet=yard.hero, subjects=_subjects(yard), coordination=None, proposals=[]
        ),
    )
    return OrchestratorService._shared_ends(  # type: ignore[arg-type]
        _orchestrator(yard, stored),
        uuid4(),
        delivery,
        AdjudicationPassResult(proposals=records, writer_views=()),
        SimpleNamespace(legs=(), movement=None),
        rests.get("creature_rest"),
        rests.get("withdrawn"),
        rests.get("pushed"),
    )


def test_resume_judges_the_stored_map_with_the_creature_s_rest_landed() -> None:
    """The goblin's paused move's rest takes it out of Wren's space before
    its end: judged there, alone."""
    yard = _yard()
    away = yard.snap.model_copy(
        update={
            "tokens": tuple(
                (
                    t.model_copy(update={"square": coords.parse("E8")})
                    if t.token_id == fixture.GOBLIN
                    else t
                )
                for t in yard.snap.tokens
            )
        }
    )
    rest = SimpleNamespace(
        plan=SimpleNamespace(
            token_id=fixture.GOBLIN,
            scene=SimpleNamespace(truth=yard.snap),
            after=SimpleNamespace(truth=away),
        )
    )
    result = _resume(yard, (_record(yard.goblin),), yard.snap, creature_rest=rest)
    assert _shared(result.proposals[0])["status"] == "alone"


def test_resume_without_the_rest_judges_the_shared_space() -> None:
    yard = _yard()
    result = _resume(yard, (_record(yard.goblin),), yard.snap)
    assert _shared(result.proposals[0])["status"] == "owed"
    assert len(_prone_on(result.proposals[0], yard.goblin)) == 1


def test_resume_of_a_c30_bound_end_refuses() -> None:
    yard = _yard(c30=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resume(yard, (_record(yard.goblin),), yard.snap)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_resume_of_a_story_with_no_map_judges_nothing() -> None:
    yard = _yard()
    records = (_record(yard.goblin),)
    assert _resume(yard, records, None).proposals == records


def test_no_story_subject_is_needed_for_a_resumed_begin() -> None:
    yard = _yard()
    records = (_record(yard.goblin, edge="begin"),)
    assert _resume(yard, records, yard.snap).proposals == records
