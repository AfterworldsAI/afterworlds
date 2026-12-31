"""#231 M2 P1-04: a grappler's voluntary drag (``rules-glossary.md``:832,
Movable: *"The grappler can drag or carry you when it moves, but every foot
of movement costs it 1 extra foot unless you are Tiny or two or more sizes
smaller than it."*), on the mill-yard fixture, through the real creature
planner and adjudication pass.

The controller chooses: the GameMaster names ``creature_move.drag``, the
Sojourner the drawn route's ``drag``. The dragged creature follows in the
grappler's steps (one ``MoveToken`` each, staged together) and provokes
nothing; the surcharge and its size exemption are the typed
``glossary.grappled › movable`` facts. A move out of range without a drag
refuses before any die.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import CreatureSize
from afterworlds.mapper import coords
from afterworlds.mapper.views import player_snapshot
from afterworlds.pipeline.rpg import grapple, grapple_moves, movement
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.spatial_turn import (
    DRAG_WHOM,
    Mover,
    NoDice,
    RouteRefused,
    SpatialTurnService,
    price_character,
)
from tests.pipeline.rpg import test_companion_moves as yard_t
from tests.pipeline.rpg.test_grapple import c28
from tests.pipeline.rpg.test_grapple_moves import _held, _yard
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401

pytestmark = pytest.mark.usefixtures("recertified")


def _wren_holds_the_goblin() -> Any:
    yard = _yard("B5")
    yard.wren = dataclasses.replace(yard.wren, index=c28())
    yard.goblin = _held(yard.goblin, yard.ref(yard.wren), "by-wren")
    return yard


def _squares(plan: Any) -> dict[str, list[str]]:
    return {
        u.token_id: [coords.label(s) for s in u.route]
        for u in plan.outcome.updates
        if hasattr(u, "route")
    }


def test_a_companion_drags_the_creature_it_grapples_at_double_cost() -> None:
    """Wren (H8) drags the goblin (G8, Small: one size smaller, so no
    exemption) to H10: the goblin follows onto H8 and H9, and each square
    costs Wren 10 feet."""
    yard = _wren_holds_the_goblin()
    doc = yard_t._combat(yard, yard.wren, yard.goblin, yard.hero)  # noqa: SLF001
    move = yard_t._move(  # noqa: SLF001
        yard.wren,
        "H9",
        "H10",
        disengage=True,
        drag=yard_t._sref(yard.goblin),  # noqa: SLF001
    )
    result = yard_t._adjudicate(yard, doc, [move])  # noqa: SLF001
    [plan] = result.creature_moves
    goblin = plan.after.truth.token_by_ref(f"creature:{yard.goblin.subject_id}")
    assert coords.label(plan.outcome.final_square) == "H10"
    assert coords.label(goblin.square) == "H9"
    assert _squares(plan)[goblin.token_id] == ["G8", "H8", "H9"]
    assert plan.outcome.movement_spent_ft == 20


def test_moving_away_without_the_drag_refuses_and_names_the_choice() -> None:
    yard = _wren_holds_the_goblin()
    doc = yard_t._combat(yard, yard.wren, yard.goblin, yard.hero)  # noqa: SLF001
    move = yard_t._move(yard.wren, "H9", "H10", disengage=True)  # noqa: SLF001
    detail = yard_t._refused(yard, doc, [move])  # noqa: SLF001
    assert "drags it with the move (drag), or releases it first" in detail


def test_only_a_creature_the_mover_grapples_is_dragged() -> None:
    yard = _yard("B5")
    doc = yard_t._combat(yard, yard.wren, yard.goblin, yard.hero)  # noqa: SLF001
    move = yard_t._move(  # noqa: SLF001
        yard.wren, "H9", disengage=True, drag=yard_t._sref(yard.goblin)  # noqa: SLF001
    )
    detail = yard_t._refused(yard, doc, [move])  # noqa: SLF001
    assert "drags only a creature it grapples" in detail


@pytest.mark.parametrize(
    ("held", "mover", "extra"),
    [
        (CreatureSize.SMALL, CreatureSize.MEDIUM, 1),
        (CreatureSize.MEDIUM, CreatureSize.MEDIUM, 1),
        (CreatureSize.TINY, CreatureSize.MEDIUM, 0),
        (CreatureSize.SMALL, CreatureSize.LARGE, 0),
    ],
)
def test_the_surcharge_and_its_size_exemption_are_the_typed_facts(
    monkeypatch: pytest.MonkeyPatch, held: Any, mover: Any, extra: int
) -> None:
    yard = _wren_holds_the_goblin()
    sizes = {id(yard.goblin): held, id(yard.wren): mover}
    monkeypatch.setattr(grapple, "_size", lambda s, _who: sizes[id(s)])
    assert grapple_moves.drag_surcharge(yard.wren, yard.goblin) == extra


def test_the_sojourners_drawn_drag_moves_both_tokens_and_hides_the_unseen() -> None:
    """The hero (G7) grapples the goblin (G8) and draws G6 G5 with the
    goblin's token to drag: priced 10 feet a square, the goblin onto G7 and
    G6. A token the party doesn't see is refused without telling it apart."""
    yard = _yard("G7")
    yard.goblin = _held(yard.goblin, yard.ref(yard.hero), "by-hero")
    base = yard_t._planner(yard).base  # noqa: SLF001
    truth = base.truth
    priced = price_character(yard.hero)
    assert priced is not None
    profile, rules = priced
    hero = truth.token_by_ref(f"character:{yard.hero.subject_id}")
    goblin = truth.token_by_ref(f"creature:{yard.goblin.subject_id}")
    mover = Mover(
        dataclasses.replace(profile, token_id=hero.token_id),
        rules,
        ("character", str(yard.hero.subject_id)),
    )
    spatial = SpatialTurnService(
        None,  # type: ignore[arg-type]
        lambda *_: None,  # type: ignore[arg-type,return-value]
        subject_loader=yard.load,
    )
    story = yard_t._STORY_ID  # noqa: SLF001
    dragging = spatial._hero_drags(story, truth, mover, goblin.token_id)  # noqa: SLF001
    outcome = movement.resolve(
        truth,
        player_snapshot(truth),
        dragging.profile,
        rules,
        movement.MoveIntent(
            route=tuple(coords.parse(s) for s in ("G7", "G6", "G5")),
            dash=False,
            disengage=True,
            source="drawn",
        ),
        dice=NoDice(),
        roller=mover.roller,
        revision=base.revision.revision,
    )
    assert outcome.status == "completed" and outcome.movement_spent_ft == 20
    moved = {u.token_id: u.route for u in outcome.updates if hasattr(u, "route")}
    assert [coords.label(s) for s in moved[goblin.token_id]] == ["G8", "G7", "G6"]
    with pytest.raises(RouteRefused) as caught:
        spatial._hero_drags(story, truth, mover, "no-such-token")  # noqa: SLF001
    assert caught.value.reason == DRAG_WHOM


def test_the_sojourners_drag_past_an_opportunity_attack_refuses_before_any_die() -> (
    None
):
    """The hero (F9) holds Ash (E9) and drags it to E10, leaving the
    goblin's reach (G8): the move triggers an Opportunity Attack, which a
    drag isn't carried past yet, so it refuses at the trigger check, before
    adjudication or any die. The same move without the drag is offered."""
    from afterworlds.pipeline.rpg.spatial_turn import SceneTurn

    yard = _yard("F9", ash_at="E9")
    yard.ash = _held(yard.ash, yard.ref(yard.hero), "by-hero")
    base: SceneTurn = yard_t._planner(yard).base  # noqa: SLF001
    doc = yard_t._combat(yard, yard.hero, yard.goblin)  # noqa: SLF001
    priced = price_character(yard.hero)
    assert priced is not None
    profile, rules = priced
    hero = base.truth.token_by_ref(f"character:{yard.hero.subject_id}")
    mover = Mover(
        dataclasses.replace(profile, token_id=hero.token_id),
        rules,
        ("character", str(yard.hero.subject_id)),
    )
    spatial = SpatialTurnService(
        None,  # type: ignore[arg-type]
        lambda *_: None,  # type: ignore[arg-type,return-value]
        subject_loader=yard.load,
        coordination_reader=lambda _story: doc,
    )
    intent = movement.MoveIntent(
        route=tuple(coords.parse(s) for s in ("F9", "E10")),
        dash=False,
        disengage=False,
        source="drawn",
    )
    plain = dataclasses.replace(base, mover=mover, intent=intent, spent_ft=0)
    [trigger] = spatial.opportunities(plain)
    assert trigger.token_id == fixture_goblin(base)
    story = yard_t._STORY_ID  # noqa: SLF001
    dragging = spatial._hero_drags(story, base.truth, mover, "ash")  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        spatial.opportunities(dataclasses.replace(plain, mover=dragging))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert caught.value.detail == grapple_moves.DRAG_INTERRUPTED


def fixture_goblin(scene: Any) -> str:
    from afterworlds.mapper import fixture

    token = scene.truth.token(fixture.GOBLIN)
    assert token is not None
    return str(token.token_id)


def test_a_drag_too_far_for_the_movement_left_is_refused() -> None:
    """Thirty feet of Speed drags the goblin three squares, not four."""
    yard = _wren_holds_the_goblin()
    doc = yard_t._combat(yard, yard.wren, yard.goblin, yard.hero)  # noqa: SLF001
    move = yard_t._move(  # noqa: SLF001
        yard.wren,
        "H9",
        "H10",
        "H11",
        "H12",
        disengage=True,
        drag=yard_t._sref(yard.goblin),  # noqa: SLF001
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        yard_t._adjudicate(yard, doc, [move])  # noqa: SLF001
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "is refused" in caught.value.detail
