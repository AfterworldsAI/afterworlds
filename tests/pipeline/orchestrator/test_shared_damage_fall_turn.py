"""#231 M1 follow-up: Bound (``monsters-A-Z.md``:15129) on a damaging fall,
refused before the fall's die (``orchestrator._fall_guarded`` →
``RpgAdjudicationPassService.fall_shared`` → ``prose_holds.fall_shared``).

No GameMaster states a wearer for a fall, so the map decides, as
``bystanders.fall_auras`` does: a living story guardian whose token stands
within 60 ft of the move's route refuses; one with no token on the map, or
farther away, a dead one, a nightmare (Fire only), or a fall that cannot
damage the mover, rolls. The Turn's summary names nothing.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import fixture
from afterworlds.mapper.models import Token
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.orchestrator import service as orchestrator
from afterworlds.pipeline.rpg import falls, prose_holds
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.movement import fall_request
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED
from tests.pipeline.orchestrator.test_falls_c24_turn import _hp, _rig, _stored
from tests.pipeline.orchestrator.test_relentless_fall_turn import _Prepares
from tests.pipeline.rpg.test_falls_c24 import ring, wizard
from tests.pipeline.rpg.test_prose_holds import _dead, _mob

GUARDIAN = "monsters.shield_guardian.shield_guardian"
NIGHTMARE = "monsters.nightmare.nightmare"
ROUTE = ((1, 4), (2, 4), (3, 4), (4, 4))


@pytest.fixture()
def rolled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Backend dice: every die shows 6 and is recorded (as the C24 fall
    tests' fixture)."""
    seen: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        return DiceResult(expression=expression, raw_rolls=(6,), chosen=6)

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    return seen


def _guardian() -> Any:
    return _mob(GUARDIAN, hp=142)


def _token(holder: Any, square: tuple[int, int] | None) -> Token:
    return Token(
        token_id=f"t-{holder.subject_id}",
        glyph="S",
        ref=f"creature:{holder.subject_id}",
        side="neutral",
        square=square,
    )


def _refusal(holder: Any, route: Any, tokens: Any) -> AdjudicationRefusal | None:
    try:
        prose_holds.fall_shared([holder], route, tokens)
    except AdjudicationRefusal as exc:
        return exc
    return None


# -- the map decides ------------------------------------------------------------


def test_a_guardian_within_60_feet_of_the_route_refuses_unnamed() -> None:
    guardian = _guardian()
    refusal = _refusal(guardian, ROUTE, [_token(guardian, (6, 7))])
    assert refusal is not None and refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert str(guardian.subject_id) not in refusal.detail
    assert "guardian" not in refusal.detail.lower()


@pytest.mark.parametrize(
    ("square", "route"),
    [(None, ROUTE), ((6, 7), None)],
    ids=["coarsely-placed", "no-detailed-route"],
)
def test_an_unmeasurable_range_is_asked(square: Any, route: Any) -> None:
    guardian = _guardian()
    refusal = _refusal(guardian, route, [_token(guardian, square)])
    assert refusal is not None and refusal.kind is RefusalKind.MISSING_STATE


def test_inapplicable_holders_let_the_fall_roll() -> None:
    guardian = _guardian()
    # No token on the mover's map, or every route square beyond 60 ft.
    assert _refusal(guardian, ROUTE, []) is None
    assert _refusal(guardian, ROUTE, [_token(guardian, (30, 30))]) is None
    assert _refusal(_dead(guardian), ROUTE, [_token(guardian, (6, 7))]) is None
    steed = _mob(NIGHTMARE, hp=68)  # Fire only: a fall is Bludgeoning
    assert _refusal(steed, ROUTE, [_token(steed, (6, 7))]) is None


def test_only_a_fall_that_can_damage_the_mover_is_asked() -> None:
    hero = wizard()
    assert falls.fall_damages(hero, "1d6")
    assert not falls.fall_damages(hero, "")
    assert not falls.fall_damages(dataclasses.replace(hero, items=(ring(hero),)), "1d6")


# -- the orchestrator's pre-die hook ----------------------------------------------


def _scene(tokens: tuple[Token, ...], route: Any = ROUTE) -> Any:
    return SimpleNamespace(
        mover=SimpleNamespace(
            rules=SimpleNamespace(fall_leaves_prone=True),
            profile=SimpleNamespace(encounter=False),
        ),
        intent=SimpleNamespace(route=route, coarse_hop=False),
        truth=SimpleNamespace(tokens=tokens),
    )


def _service(*holders: Any) -> RpgAdjudicationPassService:
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        template_loader=lambda _story, _keys: list(holders),
    )


def test_the_guard_refuses_before_the_die_and_passes_its_controls(
    rolled: list[str],
) -> None:
    guardian, hero = _guardian(), wizard()
    me = ("character", str(hero.sheet_id))
    near = _scene((_token(guardian, (6, 7)),))
    story = uuid4()
    shared = _service(guardian).fall_shared

    def guarded(scene: Any, mover: Any = hero) -> Any:
        return orchestrator._fall_guarded(  # noqa: SLF001
            SystemRandomDiceService(),
            scene,
            lambda: mover,
            None,
            lambda route, tokens: shared(story, route, tokens),
        )

    with pytest.raises(falls.FallRefused) as caught:
        guarded(near).roll_described("1d6", fall_request(10, me))
    assert "nothing was rolled" in caught.value.detail and rolled == []
    # Controls: no token, a ringed mover (no damage), a coarse hop's route.
    assert guarded(_scene(())).roll_described("1d6", fall_request(10, me)).chosen
    ringed = dataclasses.replace(hero, items=(ring(hero),))
    assert guarded(near, ringed).roll_described("1d6", fall_request(10, me)).chosen
    assert rolled == ["1d6", "1d6"]
    # A service with no story reader reads no holder (its ``shortcut:``).
    unwired = RpgAdjudicationPassService(adapter=D20RulesSystemAdapter())
    unwired.fall_shared(story, ROUTE, (_token(guardian, (6, 7)),))


def test_an_unreadable_story_creature_refuses_the_fall_unnamed() -> None:
    def broken(_story: Any, _keys: Any) -> list[Any]:
        raise ValueError("bound under a non-current binding")

    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(), template_loader=broken
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        service.fall_shared(uuid4(), ROUTE, ())
    assert caught.value.kind is RefusalKind.MISSING_STATE


# -- the delivered Turn (the mill's hidden pit) -------------------------------------


class _Sharing(_Prepares):
    """The fall surface plus the real service's Bound check."""

    def __init__(self, *holders: Any) -> None:
        super().__init__()
        self._real = _service(*holders)

    def fall_shared(self, story_id: Any, route: Any, tokens: Any) -> None:
        self._real.fall_shared(story_id, route, tokens)


def _mill(holder: Any) -> Any:
    """The mill with *holder* standing where the goblin does (G8)."""
    refs = fixture.FixtureRefs(goblin_ref=f"creature:{holder.subject_id}")
    return fixture.build(refs)


@pytest.mark.parametrize("ringed", [False, True], ids=["falls", "ring"])
def test_the_turn_refuses_a_fall_beside_a_story_guardian(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    caplog: pytest.LogCaptureFixture,
    ringed: bool,
) -> None:
    guardian = _guardian()
    args = {"adjudication": _Sharing(guardian), "snapshot": _mill(guardian)}
    for rig, sequences in _rig(
        session_factory, monkeypatch, wizard(), wears_ring=ringed, rig_args=args
    ):
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        if ringed:  # the fall cannot damage the mover: nothing to share
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert rolled == ["1d6"]
            continue
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = result.pipeline_error_summary or ""
        assert MOVE_REFUSED in summary, summary
        assert str(guardian.subject_id) not in summary
        assert "guardian" not in summary.lower() and "fall" not in summary.lower()
        assert "another creature's trait" in caplog.text
        assert rolled == [] and sequences.current(rig.story_id) is None
        assert rig.revisions() == before


@pytest.mark.parametrize("placed", [True, False], ids=["beside", "off-map"])
def test_an_opportunity_triggered_move_refuses_the_fall_before_its_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    placed: bool,
) -> None:
    """Path 2 (``orchestrator`` opportunity-triggered move): the goblin's
    Opportunity Attack is decided, then the move's fall is guarded by the
    same Bound check. Off the map, the fall lands."""
    from afterworlds.models.dnd5e_state import SubjectReference
    from afterworlds.models.rpg import SubjectRef
    from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
    from tests.pipeline.orchestrator.test_encounter_movement import _reader
    from tests.pipeline.orchestrator.test_falls_encounter_turn import (
        PAST_INTO_PIT,
        _Declining,
        _seed,
    )
    from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    guardian, goblin = _guardian(), _creature(GOBLIN_TEMPLATE, hp=10)
    snap = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}")
    )
    tokens = tuple(
        t.model_copy(update={"square": (2, 3)}) if t.token_id == fixture.GOBLIN else t
        for t in snap.tokens
    )
    if placed:
        tokens = (*tokens, _token(guardian, (6, 7)))
    snap = snap.model_copy(update={"tokens": tokens})
    reacting = _Declining(session_factory, goblin, taken=False, hits=False)
    real = _service(guardian)
    reacting.fall_shared = real.fall_shared  # type: ignore[attr-defined]
    holder: dict[str, Any] = {}

    def load(_story: Any, ref: SubjectRef) -> Any:
        return goblin if ref.kind == "creature" else holder["rig"].sheet

    for rig, sequences in _rig(
        session_factory,
        monkeypatch,
        wizard(),
        reader=_reader(session_factory),
        rig_args={"snapshot": snap, "adjudication": reacting, "subject_loader": load},
    ):
        holder["rig"] = rig
        reacting.story_id = rig.story_id
        _seed(rig, SubjectReference(kind="creature", subject_id=goblin.subject_id))
        before = rig.revisions()
        result = rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_INTO_PIT))
        assert reacting.triggers, "the move must trigger the Opportunity Attack"
        if not placed:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert rolled == ["1d6"]
            continue
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert MOVE_REFUSED in (result.pipeline_error_summary or "")
        assert rolled == [] and rig.revisions() == before
        assert sequences.current(rig.story_id) is None


def test_the_turn_lands_a_fall_with_the_guardian_off_the_map(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Control: the story's guardian has no token on the mover's map."""
    args = {"adjudication": _Sharing(_guardian())}
    for rig, _ in _rig(session_factory, monkeypatch, wizard(), rig_args=args):
        before = _hp(_stored(rig))
        result = rig.turn("I walk over to the mill door.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert rolled == ["1d6"] and _hp(_stored(rig)) == max(0, before - 6)
