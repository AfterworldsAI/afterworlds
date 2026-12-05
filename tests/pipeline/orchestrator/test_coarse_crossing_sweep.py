"""A sweep of the step through a way into a sketched area (issue #211)
against pauses and resumes: the combinations, not single cases.

The hero walks F5 → G5 → H5 and on through the open mill door into the
mill, which is still a sketch that won't draw. Each case pauses the move at
one trigger and then, for every later trigger, checks that the paths agree:

* keeping going crosses exactly when the step through fits the movement
  left, and charges it;
* the triggers judged unreachable at the pause are exactly those the
  keep-going walk doesn't reach;
* every reachable later trigger can pause the move again, or stop it, and
  each of those agrees in turn on what is still reachable.

Interrupts come before, at and after the last square (one, two or three,
Opportunity Attacks and Readies); movement left ranges from plenty to an
exact fit to none for the step through. A hit that changes the mover
(Prone) is swept on each square by walking the legs directly.
"""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg import spatial_turn
from afterworlds.pipeline.rpg.reactions import READY_PREFIX
from afterworlds.pipeline.rpg.spatial_turn import hop_data
from afterworlds.pipeline.rpg.steps import MoveContinuation
from tests.pipeline.orchestrator.test_route_choice_turn import _beside_the_door

ROUTE = ("F5", "G5", "H5")
LAST = len(ROUTE) - 1
SPEED_FT = 30
SQUARE_FT = 5


def _oa(i: int, n: int = 0) -> tuple[str, int]:
    return (f"opportunity_attack:goblin:{i}:{n}", i)


def _ready(i: int, n: int = 0) -> tuple[str, int]:
    return (f"{READY_PREFIX}goblin:{i}:{n}", i)


#: Trigger layouts on the route, by the index of the square each comes on;
#: the first trigger pauses the move.
_LAYOUTS: dict[int, list[tuple[tuple[str, int], ...]]] = {
    0: [
        (_oa(0),),
        (_oa(0), _oa(2)),
        (_oa(0), _oa(1), _oa(2)),
        (_oa(0), _oa(2), _oa(2, 1)),
        (_oa(0), _ready(2)),
        (_oa(0), _ready(1), _oa(2)),
        (_ready(0), _oa(0), _oa(2)),
    ],
    1: [
        (_oa(1), _oa(2)),
        (_ready(1), _oa(2), _ready(2)),
        (_oa(1), _oa(1, 1), _oa(2)),
    ],
    2: [
        (_oa(2),),
        (_oa(2), _oa(2, 1)),
        (_oa(2), _oa(2, 1), _oa(2, 2)),
        (_ready(2), _oa(2)),
        (_oa(2), _ready(2)),
    ],
}

#: Movement already spent this turn: plenty, an exact fit for the rest and
#: the step through, and one square short of the step through.
_SPENT = ("plenty", "exact", "short")


def _spent_for(paused_at: int, kind: str) -> int:
    rest_ft = (LAST - paused_at) * SQUARE_FT
    fit = SPEED_FT - rest_ft - SQUARE_FT
    return {"plenty": 0, "exact": fit, "short": fit + SQUARE_FT}[kind]


def _crosses(paused_at: int, spent: int) -> bool:
    return spent + (LAST - paused_at) * SQUARE_FT + SQUARE_FT <= SPEED_FT


def _reached(trigger: tuple[str, int], crosses: bool) -> bool:
    """Whether walking on from the pause comes to *trigger*: a Ready as the
    mover enters its square, an Opportunity Attack as it leaves it (the last
    square only by the step through the way)."""
    name, at = trigger
    if name.startswith(READY_PREFIX):
        return True
    return at < LAST or crosses


def _delivery(
    rest: MoveContinuation,
    r: Any,
    due: str | None,
    stop: str | None,
    records: tuple[Any, ...] = (),
) -> Any:
    return SimpleNamespace(
        continuation=rest,
        due=due,
        stopped_by=stop,
        prepared=SimpleNamespace(sheet=r.sheet),
        records=records,
        delivered=0,
    )


@pytest.mark.parametrize("kind", _SPENT)
@pytest.mark.parametrize("paused_at", sorted(_LAYOUTS))
def test_pauses_and_resumes_agree_at_the_step_through(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    paused_at: int,
    kind: str,
) -> None:
    spent = _spent_for(paused_at, kind)
    crosses = _crosses(paused_at, spent)
    monkeypatch.setattr(spatial_turn, "spent_ft", lambda *_: spent)
    r, _ = _beside_the_door(session_factory, hero_to=ROUTE[paused_at])
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.mover is not None and scene.intent.coarse_hop is not None
        assert scene.mover.profile.walk_ft == SPEED_FT
        assert scene.mover.profile.spent_ft == spent
        assert [coords.label(q) for q in scene.intent.route] == list(ROUTE[paused_at:])
        hop = hop_data(scene.intent.coarse_hop)
        for layout in _LAYOUTS[paused_at]:
            case = f"{kind} spent {spent}, pause at {paused_at}, {layout}"
            first, *later = layout
            rest = MoveContinuation(
                mover_token=fixture.HERO,
                travelled=ROUTE,
                paused_at=paused_at,
                triggers=layout,
                paused_by=first[0],
                hop=hop,
            )

            # Keeping going crosses exactly when the step through fits.
            out = r.orch._remainder(r.story_id, _delivery(rest, r, None, None))
            assert out is not None and out.legs, case
            moved = out.legs[-1][1]
            assert (moved.entered is not None) is crosses, case
            walked_ft = sum(o.movement_spent_ft for _, o in out.legs)
            rest_ft = (LAST - paused_at) * SQUARE_FT
            assert walked_ft == rest_ft + (SQUARE_FT if crosses else 0), case

            # What lapses at the pause is what keeping going doesn't reach.
            lapsed = set(r.spatial.unreached(scene, rest, scene.mover))
            expected = {name for name, at in later if not _reached((name, at), crosses)}
            assert lapsed == expected, case

            for name, at in later:
                if name in lapsed:
                    continue
                sub = f"{case}, then {name}"
                # Stopping at a later trigger ends there, short of the way.
                stopped = r.orch._remainder(r.story_id, _delivery(rest, r, None, name))
                assert stopped is not None, sub
                if stopped.legs:
                    end = stopped.legs[-1][1]
                    assert coords.label(end.final_square) == ROUTE[at], sub
                    assert end.entered is None, sub
                else:
                    assert at == paused_at, sub
                # A later pause there is taken, and agrees on what lapses.
                again = r.orch._remainder(r.story_id, _delivery(rest, r, name, name))
                assert again is not None and again.paused is not None, sub
                paused, still = again.paused
                assert paused.paused_by == name and paused.hop == hop, sub
                # Every other trigger from that square on is judged again;
                # one already resolved keeps its record, so naming it is
                # harmless (a resumed turn reuses resolved records).
                after = [(n, a) for n, a in layout if n != name and a >= at]
                assert set(still) == {
                    n for n, a in after if not _reached((n, a), crosses)
                }, sub
    finally:
        r.orch.close()


@pytest.mark.parametrize("spent", [0, 5, 10, 15, 20])
@pytest.mark.parametrize("hit_at", [None, 0, 1, 2])
def test_a_hit_anywhere_prices_the_rest_and_the_step_through(
    session_factory: Any, hit_at: int | None, spent: int
) -> None:
    """A hit leaving the mover Prone on any square, or none: each step after
    it, and the step through the way, is crawled at double cost, and the
    mover goes through only if all of it fits."""
    r, _ = _beside_the_door(session_factory, hero_to="F5")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.mover is not None
        mover = replace(
            scene.mover, profile=replace(scene.mover.profile, spent_ft=spent)
        )
        prone = replace(mover, profile=replace(mover.profile, crawling=True))
        legs = (
            ((mover, None, ""),)
            if hit_at is None
            else ((mover, hit_at, "hit"), (prone, None, ""))
        )
        walked, _, _, _ = r.spatial.walk_on(scene, legs)
        steps = [
            SQUARE_FT * (2 if hit_at is not None and i >= hit_at else 1)
            for i in range(LAST)
        ]
        crossing = SQUARE_FT * (2 if hit_at is not None else 1)
        total = sum(steps) + crossing
        fits = spent + total <= SPEED_FT
        end = walked[-1][1]
        assert (end.entered is not None) is fits
        if fits:
            assert sum(o.movement_spent_ft for _, o in walked) == total
    finally:
        r.orch.close()


_PRONE = SheetEffect(
    target="conditions",
    operation="apply_condition",
    value_json=json.dumps({"condition": "prone", "visibility": "visible"}),
)

#: Every trigger on the walk from F5: the pause as the hero leaves F5, then
#: a Ready and an Opportunity Attack on each later square, the last one's
#: as the hero steps through the way.
_ALL = (_oa(0), _ready(1), _oa(1), _ready(2), _oa(2))


def _walked(spent: int, hit: str | None) -> tuple[int, set[str], bool]:
    """What keeping going from the pause at F5 does, worked by hand: the
    movement walked, the later triggers that never come, and whether the
    hero goes through the way. A hit leaves the hero Prone from the square
    it comes on. A Ready comes as the hero enters its square; an
    Opportunity Attack only if the hero, as it stands before it, can take
    the step it is made against (on the last square, the step through)."""
    budget, used = SPEED_FT - spent, 0
    prone = hit == _ALL[0][0]
    came: set[str] = set()
    crossed = False
    for i in range(LAST + 1):
        if i:
            ready = _ready(i)[0]
            came.add(ready)
            prone = prone or hit == ready
            if SQUARE_FT * (2 if prone else 1) > budget - used:
                break
            oa = _oa(i)[0]
            came.add(oa)
            prone = prone or hit == oa
        cost = SQUARE_FT * (2 if prone else 1)
        if cost > budget - used:
            break
        used += cost
        crossed = i == LAST
    return used, {n for n, _ in _ALL[1:] if n not in came}, crossed


@pytest.mark.parametrize("spent", [0, 5, 10, 15, 20, 25, 30])
@pytest.mark.parametrize("hit", [None, *(name for name, _ in _ALL)])
def test_a_hit_anywhere_on_the_resumed_walk(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    hit: str | None,
    spent: int,
) -> None:
    """Keeping going from a pause at F5 with every trigger on the way, one
    of them a hit that knocks the hero Prone (or none), from plenty of
    movement left to none: where the hero ends, what it spends, and which
    later attacks never come all agree with the walk worked by hand."""
    monkeypatch.setattr(spatial_turn, "spent_ft", lambda *_: spent)
    r, _ = _beside_the_door(session_factory, hero_to="F5")
    try:
        scene = r.spatial.prepare(r.story_id, "I head into the mill.")
        assert scene is not None and scene.intent is not None
        assert scene.intent.coarse_hop is not None
        rest = MoveContinuation(
            mover_token=fixture.HERO,
            travelled=ROUTE,
            paused_at=0,
            triggers=_ALL,
            paused_by=_ALL[0][0],
            hop=hop_data(scene.intent.coarse_hop),
        )
        records = tuple(
            SimpleNamespace(
                reaction=SimpleNamespace(trigger_id=name),
                sheet_effects=(_PRONE,) if name == hit else (),
            )
            for name, _ in _ALL
        )
        delivery = _delivery(rest, r, None, None, records)
        out = r.orch._remainder(r.story_id, delivery)
        used, lapsed, crossed = _walked(spent, hit)
        case = f"spent {spent}, hit {hit}"
        assert out is not None, case
        walked_ft = sum(o.movement_spent_ft for _, o in out.legs)
        assert walked_ft == used, case
        end = out.legs[-1][1] if out.legs else None
        assert (end is not None and end.entered is not None) is crossed, case
        assert set(out.lapsed) == lapsed, case
        if hit is None or hit == _ALL[0][0] or hit in lapsed:
            return
        # Paused again at the hit instead: the move walks to it, and what
        # the hero, Prone from there, can't reach agrees with the walk.
        at = dict(_ALL)[hit]
        upto = tuple(
            rec for rec in records if dict(_ALL)[rec.reaction.trigger_id] <= at
        )
        again = r.orch._remainder(r.story_id, _delivery(rest, r, hit, hit, upto))
        assert again is not None and again.paused is not None, case
        paused, still = again.paused
        assert paused.paused_by == hit, case
        assert set(still) == {
            n for n, a in _ALL if n != hit and a >= at and n in lapsed
        }, case
    finally:
        r.orch.close()
