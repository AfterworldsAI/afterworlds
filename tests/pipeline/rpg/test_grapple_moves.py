"""#231 M2 P1-04: a Shove's push on the map (:mod:`.grapple_moves`), through
the real adjudication pass and the real creature planner on the mill-yard
fixture, on the native C28 preview under the stand-in recertification.

The push is planned before any die, straight away from the shover; it moves
the token only when the save fails, spends none of the target's movement and
provokes nothing. A blocked square, a later creature move, or a second push
refuses before any die."""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.mapper import coords
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import grapple_moves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg import test_companion_moves as yard_t
from tests.pipeline.rpg.test_grapple import c28
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401
from tests.pipeline.rpg.test_weapon_attacks import CLUB, hands_for

pytestmark = pytest.mark.usefixtures("recertified")


def _yard(hero_at: str, **kw: Any) -> Any:
    yard = yard_t._yard(hero_at=hero_at, **kw)  # noqa: SLF001
    index = c28()
    yard.hero = dataclasses.replace(yard.hero, index=index)
    yard.goblin = dataclasses.replace(yard.goblin, index=index)
    return yard


def _shove(yard: Any, **kw: Any) -> dict[str, Any]:
    return {
        "check_label": "Shove",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": {
            "weapon_item_id": None,
            "unarmed_strike": "shove_option",
            "shove_outcome": "push",
            "push_ft": 5,
            "save_ability": "strength",
            "target": yard_t._sref(yard.goblin),  # noqa: SLF001
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": hands_for(CLUB).model_dump(mode="json"),
            **kw,
        },
    }


def _goblin_square(plan: Any) -> str:
    return coords.label(plan.outcome.final_square)


def test_a_failed_save_pushes_the_token_straight_away_for_no_movement() -> None:
    yard = _yard("G7")  # the goblin at G8: straight away is G9
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    result = yard_t._adjudicate(yard, doc, [_shove(yard)], 1)  # noqa: SLF001
    [plan] = result.creature_moves
    assert plan.mover == yard.ref(yard.goblin)
    assert coords.label(plan.outcome.route[0]) == "G8"
    assert _goblin_square(plan) == "G9"
    assert plan.outcome.movement_spent_ft == 0 and plan.outcome.source == "forced"
    assert plan.after.truth.token_by_ref(
        f"creature:{yard.goblin.subject_id}"
    ).square == (plan.outcome.final_square)


def test_a_resisted_push_moves_nothing() -> None:
    yard = _yard("G7")
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    result = yard_t._adjudicate(yard, doc, [_shove(yard)], 20)  # noqa: SLF001
    assert result.creature_moves == ()


def test_a_push_into_an_occupied_square_refuses_before_any_die() -> None:
    yard = _yard("F8")  # straight away from F8 is H8, Wren's square
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    faces = yard_t._Faces(1)  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        _push_through(yard, doc, faces, [_shove(yard)])
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "can't be pushed to H8" in caught.value.detail
    assert faces.rolled == []


def test_a_push_that_cant_be_kept_atomically_refuses() -> None:
    """A creature move after a push, or a pause at or before it, refuses. A
    second push is planned on both maps the first may leave, and the
    records pick the branch (:func:`grapple_moves.kept`)."""
    yard = _yard("G7")
    planner = yard_t._planner(yard)  # noqa: SLF001
    shove = RollProposal.model_validate(_shove(yard))
    hero = {0: yard.ref(yard.hero), 1: yard.ref(yard.hero)}

    def plan(moves: Any, pause: int | None, n: int = 1) -> Any:
        return grapple_moves.plan_pushes(
            [shove] * n, 0, hero, planner, moves, pause, everyone=_everyone(yard)
        )

    assert list(plan({}, None)) == [(0, ())]
    assert list(plan({}, 1)) == [(0, ())]  # a pause after it: delivered first
    both = plan({}, None, 2)
    assert set(both) == {(0, ()), (1, (True,)), (1, (False,))}
    assert _goblin_square(both[(1, (True,))][0]) == "G10"
    assert _goblin_square(both[(1, (False,))][0]) == "G9"
    pushed, resisted = _record(True), _record(False)
    for records, squares in (
        ([pushed, pushed], ["G9", "G10"]),
        ([resisted, pushed], ["G9"]),
        ([pushed, resisted], ["G9"]),
    ):
        kept = grapple_moves.kept(both, records)
        assert [_goblin_square(p) for p in kept] == squares
    for args, said in (
        (({1: object()}, None), "creature's move later"),
        (({}, 0), "can pause"),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            plan(*args)
        assert said in caught.value.detail


@pytest.mark.parametrize(
    ("path", "refused"),
    [("H7 G7", False), ("C7 B6 B5", True), ("G7 G6 G5 G6 G7", True)],
)
def test_a_move_that_takes_a_grapple_out_of_range_refuses_by_name(
    path: str, refused: bool
) -> None:
    """The grapple would end where the grappler passes beyond its reach
    (:842), or the creature be dragged (:832): the grappler's choice, so an
    undragged move out of range refuses before any die, even one that comes
    back (here the Sojourner's own move, judged square by square)."""
    squares = tuple(coords.parse(s) for s in path.split())
    yard = _yard(path.split()[-1])
    goblin = _held(yard.goblin, yard.ref(yard.hero))
    base = yard_t._planner(yard).base  # noqa: SLF001
    subjects = {("creature", str(goblin.subject_id)): goblin}
    legs = [(base, {_token_of(base, yard.hero): squares})]
    if not refused:
        grapple_moves.check_ranges(legs, yard.hero, subjects)
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.check_ranges(legs, yard.hero, subjects)
    assert "drags it with the move (drag), or releases it" in caught.value.detail
    # Released in the same Turn: nothing is dragged, the grappler walks away.
    pair = (
        grapple_moves._key(yard.ref(goblin)),  # noqa: SLF001
        grapple_moves._key(yard.ref(yard.hero)),  # noqa: SLF001
    )
    grapple_moves.check_ranges(legs, yard.hero, subjects, released=frozenset({pair}))
    # A pair neither of whose tokens moved is not this Turn's to judge.
    grapple_moves.check_ranges([(base, {})], yard.hero, subjects)


def test_without_a_map_the_push_stays_recorded_feet() -> None:
    yard = _yard("G7")
    shove = RollProposal.model_validate(_shove(yard))
    hero = {0: yard.ref(yard.hero)}
    everyone = _everyone(yard)
    assert (
        grapple_moves.plan_pushes([shove], 0, hero, None, {}, None, everyone=everyone)
        == {}
    )
    # ...unless it touches another's grapple, whose range needs the map.
    wren = _held(yard.wren, yard.ref(yard.goblin))
    everyone[grapple_moves._key(yard.ref(wren))] = wren  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.plan_pushes([shove], 0, hero, None, {}, None, everyone=everyone)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "without the map" in caught.value.detail


@pytest.mark.parametrize("hidden", [True, False])
def test_a_pit_on_the_push_refuses_and_a_hidden_one_is_not_told(
    hidden: bool,
) -> None:
    from afterworlds.mapper.models import Pit

    yard = _yard("G7")
    pit = Pit(pit_id="p", squares=(coords.parse("G9"),), depth_ft=10, hidden=hidden)
    yard.snap = yard.snap.model_copy(update={"pits": (*yard.snap.pits, pit)})
    base = yard_t._planner(yard).base  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.forced_plan(
            base, yard.ref(yard.goblin), 5, away_from=yard.ref(yard.hero)
        )
    precise = "over a pit at G9"
    if hidden:
        assert "pit" not in caught.value.detail and "G9" not in caught.value.detail
        assert precise in caught.value.__cause__.detail  # type: ignore[union-attr]
    else:
        assert precise in caught.value.detail


def test_a_forced_push_ends_a_grapple_it_carries_out_of_reach() -> None:
    """Wren (H8) grapples the goblin; the hero (H7) pushes it to F9, 10 feet
    from Wren: no choice to drag, so the grapple ends with the push
    (rules-glossary.md:842); an unread held creature refuses."""
    yard = _yard("H7")
    goblin = _held(yard.goblin, yard.ref(yard.wren))
    yard.goblin = goblin
    planner = yard_t._planner(yard)  # noqa: SLF001
    shove = RollProposal.model_validate(_shove(yard))
    hero = {0: yard.ref(yard.hero)}
    [(plan, ends)] = grapple_moves.plan_pushes(
        [shove],
        0,
        hero,
        planner,
        {},
        None,
        everyone=_everyone(yard),
        read=grapple_moves.reader(yard.load, yard_t._STORY_ID),  # noqa: SLF001
    ).values()
    assert _goblin_square(plan) == "F9"
    [ended] = ends
    assert ended.subject_id == goblin.subject_id
    unread = {grapple_moves._key(yard.ref(yard.hero)): yard.hero}  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.plan_pushes(
            [shove],
            0,
            hero,
            planner,
            {},
            None,
            everyone=unread,
            read=grapple_moves.reader(yard.load, yard_t._STORY_ID),  # noqa: SLF001
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE


def _everyone(yard: Any) -> dict[Any, Any]:
    return {
        grapple_moves._key(yard.ref(s)): s  # noqa: SLF001
        for s in (yard.hero, yard.goblin)
    }


def _record(landed: bool) -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(
        modifiers_json=json.dumps({"result": "pushed"} if landed else {})
    )


def _held(subject: Any, by: Any, instance_id: str = "hold") -> Any:
    from afterworlds.models.dnd5e_state import ConditionInstance, ConditionKind
    from afterworlds.models.enums import ConditionVisibility

    hold = ConditionInstance(
        instance_id=instance_id,
        condition=ConditionKind.GRAPPLED,
        visibility=ConditionVisibility.VISIBLE,
        referent=by,
        escape_dc=10,
    )
    held = (*(subject.stored.state.conditions or ()), hold)
    state = subject.stored.state.model_copy(update={"conditions": held})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _token_of(scene: Any, subject: Any) -> str:
    kind = (
        "creature" if grapple_moves._is_creature(subject) else "character"
    )  # noqa: SLF001
    return str(scene.truth.token_by_ref(f"{kind}:{subject.subject_id}").token_id)


def test_two_grapplers_and_one_push_ends_only_the_one_left_out_of_reach() -> None:
    """Wren (H8) and Ash (F8) each grapple the goblin (G8); the hero (H7)
    pushes it to F9. Wren is 10 feet off and its grapple ends, in the
    Shove's own record; Ash is still beside it and its grapple stands."""
    yard = _yard("H7", ash_at="F8")
    yard.wren = dataclasses.replace(yard.wren, index=c28())
    yard.ash = dataclasses.replace(yard.ash, index=c28())
    held = _held(yard.goblin, yard.ref(yard.wren), "by-wren")
    yard.goblin = _held(held, yard.ref(yard.ash), "by-ash")
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    result = _push_through(yard, doc, yard_t._Faces(1), [_shove(yard)])  # noqa: SLF001
    [plan] = result.creature_moves
    assert _goblin_square(plan) == "F9"
    [record] = result.proposals
    cleared = [
        json.loads(e.value_json)["instance_id"]
        for e in record.sheet_effects
        if e.operation == "clear_condition"
    ]
    assert cleared == ["by-wren"]
    ended = json.loads(record.modifiers_json)["ended_by_push_on_map"]
    assert [e["instance_id"] for e in ended] == ["by-wren"]


def _yard_monk(at: str) -> Any:
    """The yard with an Open Hand Monk (level 3, the recorded C28 martial
    facts) standing in for the hero, under the hero's own token."""
    from tests.pipeline.rpg.test_m2_monk import _monk
    from tests.pipeline.rpg.test_rage import selected_index

    yard = _yard(at)
    monk = _monk(3, selected_index())
    was = f"character:{yard.hero.subject_id}"
    tokens = tuple(
        (
            t.model_copy(update={"ref": f"character:{monk.subject_id}"})
            if t.ref == was
            else t
        )
        for t in yard.snap.tokens
    )
    yard.snap = yard.snap.model_copy(update={"tokens": tokens})
    yard.hero = monk
    return yard


def _flurry_push(yard: Any, feet: int) -> dict[str, Any]:
    from tests.pipeline.rpg.test_m2_martial import _tool_input
    from tests.pipeline.rpg.test_m2_martial_arts import _punch

    return _tool_input(
        _punch(
            yard.hero,
            yard.goblin,
            extra="flurry_of_blows",
            open_hand_technique="push",
            open_hand_push_ft=feet,
        )
    )


class _Hits:
    """Each attack's d20 hits (20); each save's d20 is the next of *saves*;
    every other die rolls 1."""

    def __init__(self, *saves: int) -> None:
        self.saves = list(saves)
        self.attacking = True
        self.rolled: list[str] = []

    def roll(self, expression: str) -> Any:
        from afterworlds.pipeline.rpg.dice import DiceResult

        self.rolled.append(expression)
        if "d20" in expression:
            face = 20 if self.attacking else self.saves.pop(0)
            self.attacking = not self.attacking
        else:
            face = 1
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def decide(self, request: Any) -> str | None:
        return None


def _wren_to(yard: Any, at: str) -> None:
    tokens = tuple(
        t.model_copy(update={"square": coords.parse(at)}) if t.token_id == "wren" else t
        for t in yard.snap.tokens
    )
    yard.snap = yard.snap.model_copy(update={"tokens": tokens})


@pytest.mark.parametrize(
    ("at", "feet", "lands"),
    [("G7", 10, "G10"), ("H7", 10, "E10"), ("H8", 15, "D8"), ("G7", 5, "G9")],
)
def test_open_hands_push_moves_the_token_on_the_map(
    at: str, feet: int, lands: str
) -> None:
    """A Flurry hit with Open Hand's Push and a failed Strength save moves
    the goblin its stated feet straight away (diagonally from H7)."""
    yard = _yard_monk(at)
    _wren_to(yard, "B2")  # out of every path here
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    result = _push_through(yard, doc, _Hits(1), [_flurry_push(yard, feet)])
    [plan] = result.creature_moves
    assert _goblin_square(plan) == lands
    assert plan.outcome.movement_spent_ft == 0


@pytest.mark.parametrize(("saves", "pushed"), [((1, 1), 2), ((20, 1), 1)])
def test_both_flurry_pushes_are_staged_each_as_its_save_falls(
    saves: tuple[int, int], pushed: int
) -> None:
    """Two Flurry strikes with Open Hand's Push, on the goblin (G8) and on
    Wren (F8): each is planned before any die on the maps the other may
    leave, and staged only where its own save failed. (A second push on the
    same target needs a move between, since the first leaves it out of the
    Unarmed Strike's reach: prepare refuses its stale range, a later Turn.)"""
    yard = _yard_monk("G7")
    _wren_to(yard, "F8")
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    first = _flurry_push(yard, 5)
    second = {
        **first,
        "weapon_attack": {
            **first["weapon_attack"],
            "target": yard_t._sref(yard.wren),  # noqa: SLF001
        },
    }
    result = _push_through(yard, doc, _Hits(*saves), [first, second])
    landed = {p.token_id: _goblin_square(p) for p in result.creature_moves}
    assert len(landed) == pushed
    assert landed.get("wren") == "E9"


def test_a_flurry_push_the_sojourner_rolls_for_refuses_before_any_die() -> None:
    """While the Sojourner rolls, the Monk's attack die pauses the Turn at
    the push, and a push resumed after a pause is not staged."""
    yard = _yard_monk("G7")
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    faces = yard_t._Faces(1)  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        _push_through(
            yard,
            doc,
            faces,
            [_flurry_push(yard, 5)],
            handling=yard_t.DiceHandling.PLAYER_ROLLS,
        )
    assert "can pause" in caught.value.detail
    assert faces.rolled == []


def _push_through(
    yard: Any,
    doc: Any,
    faces: Any,
    rolls: list[Any],
    handling: Any = None,
) -> Any:
    service = yard_t.RpgAdjudicationPassService(
        adapter=yard_t.D20RulesSystemAdapter(),
        subject_loader=yard.load,
        coordination_loader=lambda _s: yard_t.StoredCoordination(
            yard_t._STORY_ID, 2, doc  # noqa: SLF001
        ),
        bounded_loader=lambda _s, _r: [],
        aura_loader=lambda _s: [],
    )
    return service.adjudicate(
        yard_t._make_assembled(),  # noqa: SLF001
        yard_t._make_session(handling or yard_t.DiceHandling.AI_ROLLS),  # noqa: SLF001
        yard.hero,
        faces,
        provider=yard_t._FakeProvider(rolls),  # noqa: SLF001
        story_id=yard_t._STORY_ID,  # noqa: SLF001
        originating_turn_id=yard_t._TURN_ID,  # noqa: SLF001
        sequences=True,
        creature_moves=yard_t._planner(yard),  # noqa: SLF001
        gamemaster_map="[GameMaster map]",
    )
