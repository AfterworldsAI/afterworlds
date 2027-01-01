"""#231 M2 (grapple lane): a stat block printing several sizes, and pushes
and drags over ground that isn't level.

* ``grapple.by_size``: one answer across every printed size adjudicates
  directly; where the printed sizes answer differently the creature's
  actual size decides, which no record holds, so it refuses before any die
  (``MISSING_STATE``) and never assumes one. Shove/Grapple
  (``prepare_option``) and the drag's surcharge read it alike.
* A push or a drag gives the mapper no heights (#267), so a square with
  more than one surface would put the creature on top: refused, the
  party's wording where only the truth shows the level.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import CreatureSize
from afterworlds.mapper import fixture
from afterworlds.mapper.models import AddLevel, Level
from afterworlds.mapper.updates import apply_all
from afterworlds.pipeline.rpg import grapple, grapple_moves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

S, M, L, H = (
    CreatureSize.SMALL,
    CreatureSize.MEDIUM,
    CreatureSize.LARGE,
    CreatureSize.HUGE,
)
_ORDER = tuple(CreatureSize)


def _within_one(theirs: CreatureSize, mine: CreatureSize) -> bool:
    return _ORDER.index(theirs) - _ORDER.index(mine) <= 1


@pytest.fixture()
def sized(monkeypatch: pytest.MonkeyPatch) -> dict[str, tuple[CreatureSize, ...]]:
    sizes: dict[str, tuple[CreatureSize, ...]] = {}
    monkeypatch.setattr(grapple, "sizes_of", lambda s: sizes[s])
    return sizes


@pytest.mark.parametrize(
    ("target", "actor", "expected"),
    [
        pytest.param((M, S), (M,), True, id="medium-or-small-is-legal-either-way"),
        pytest.param((M, S), (S,), True, id="against-a-small-hero-too"),
        pytest.param((H,), (M,), False, id="one-printed-size-too-large"),
    ],
)
def test_one_answer_across_the_printed_sizes_is_the_rules(
    sized: dict[str, Any], target: Any, actor: Any, expected: bool
) -> None:
    sized.update(target=target, actor=actor)
    verdict = grapple.by_size(
        "whether the Shove is possible",
        _within_one,
        ("target", "target"),  # type: ignore[arg-type]
        ("actor", "character"),  # type: ignore[arg-type]
    )
    assert verdict is expected


def test_printed_sizes_that_disagree_refuse_naming_them(
    sized: dict[str, Any],
) -> None:
    sized.update(target=(S, M, L, H), actor=(M,))  # the one five-size block
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple.by_size(
            "whether the Shove is possible",
            _within_one,
            ("target", "target"),  # type: ignore[arg-type]
            ("actor", "character"),  # type: ignore[arg-type]
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "Small or Medium or Large or Huge" in str(caught.value)


def test_no_size_at_all_refuses(sized: dict[str, Any]) -> None:
    sized.update(target=(), actor=(M,))
    with pytest.raises(AdjudicationRefusal, match="the target's size is not known"):
        grapple.by_size("x", _within_one, ("target", "target"), ("actor", "character"))  # type: ignore[arg-type]


# -- level ground --------------------------------------------------------------

#: A balcony over C5 and D5, its underside 10 feet up: two surfaces there.
_BALCONY = Level(
    level_id="balcony",
    squares=((2, 4), (3, 4)),
    height_ft=15,
    kind="balcony",
    underside_ft=10,
)


def _snap(*, balcony: bool) -> Any:
    snap = fixture.build()
    if not balcony:
        return snap
    return apply_all(
        snap,
        [AddLevel(base_revision=0, level=_BALCONY)],
        current_revision=0,
        seed=fixture.SEED,
    )


def _leg(truth: Any, player: Any) -> Any:
    return SimpleNamespace(truth=truth, player=player), {
        "hero": ((1, 4), (2, 4), (3, 4)),
        "ash": ((0, 4), (1, 4), (2, 4)),
    }


def test_a_drag_over_level_ground_is_judged_as_before() -> None:
    flat = _snap(balcony=False)
    grapple_moves.check_drag_levels([_leg(flat, flat)])


def test_a_drag_under_a_level_is_refused_never_put_on_top() -> None:
    raised = _snap(balcony=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.check_drag_levels([_leg(raised, raised)])
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "changes level" in str(caught.value)


def test_a_level_only_the_truth_holds_is_not_told() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        grapple_moves.check_drag_levels(
            [_leg(_snap(balcony=True), _snap(balcony=False))]
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "balcony" not in str(caught.value) and "level" not in str(caught.value)


def test_a_lone_mover_is_not_a_drag() -> None:
    raised = _snap(balcony=True)
    after, paths = _leg(raised, raised)
    grapple_moves.check_drag_levels([(after, {"hero": paths["hero"]})])


@pytest.mark.parametrize("balcony", [False, True])
def test_a_push_lands_only_on_level_ground(balcony: bool) -> None:
    snap = _snap(balcony=balcony)
    scene = SimpleNamespace(truth=snap, player=snap)
    hero = snap.token(fixture.HERO)
    found = grapple_moves._off_level(  # noqa: SLF001
        scene, hero, ((1, 4), (2, 4)), "push"  # type: ignore[arg-type]
    )
    if not balcony:
        assert found is None
    else:
        assert found is not None and "C5 is not level ground" in str(found)
