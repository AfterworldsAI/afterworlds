"""CRD Issue 15d (#231 M1, AC6): a Sojourner move's refusals name no reactor
the party doesn't see, through the delivered Turn.

A move's Opportunity Attack or a creature's readied attack refuses before
any die where its interruption square is dark (sight turns on untyped
senses), its distance can't be measured, or the reactor's creature can't be
read. Each refusal named the reactor's token (and an unread creature's error
could name its id) from the true map. Now a reactor hidden from the party
gets the generic "can't be resolved here yet" (the precise refusal stays the
cause); a seen reactor's refusal is unchanged. Nothing is committed either
way.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.mapper import fixture
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import reactions
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute
from tests.pipeline.orchestrator import test_creature_ready_turn as ready_yard
from tests.pipeline.orchestrator import test_opportunity_attack_turn as yard
from tests.pipeline.orchestrator.test_encounter_movement import _kinds
from tests.pipeline.orchestrator.test_spatial_turn import _Rig

GENERIC = "can't be resolved here yet"


@pytest.fixture()
def closing() -> Any:
    rigs: list[_Rig] = []
    yield rigs
    for rig in rigs:
        rig.orch.close()


def _hide_goblin(monkeypatch: pytest.MonkeyPatch) -> None:
    build = fixture.build

    def hidden_build(*args: Any, **kwargs: Any) -> Any:
        snap = build(*args, **kwargs)
        return snap.model_copy(
            update={
                "tokens": tuple(
                    (
                        t.model_copy(update={"hidden": True})
                        if t.token_id == fixture.GOBLIN
                        else t
                    )
                    for t in snap.tokens
                )
            }
        )

    monkeypatch.setattr(fixture, "build", hidden_build)


def _unread(rig: _Rig, goblin: Any) -> None:
    """The reactor's creature can't be read: the loader's error names it."""
    spatial = rig.orch._spatial  # noqa: SLF001
    real = spatial._subject_loader  # noqa: SLF001

    def load(story: UUID, ref: SubjectRef) -> Any:
        if ref.kind == "creature":
            raise LookupError(f"creature {goblin.subject_id} not found")
        return real(story, ref)

    spatial._subject_loader = load  # noqa: SLF001


def _refused(rig: _Rig, route: tuple[str, ...]) -> str:
    kinds, before = _kinds(rig), rig.revisions()
    result = rig.turn("I make my way across the yard.", DrawnRoute(squares=route))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert rig.revisions() == before and _kinds(rig) == kinds
    return result.pipeline_error_summary or ""


#: (cause, patched name in :mod:`.reactions`, the precise text a seen
#: reactor's refusal keeps).
_OPPORTUNITY = [
    ("dark", "_sees", "which is dark"),
    ("unread", None, "could not be read"),
]


@pytest.mark.parametrize("hidden", [True, False], ids=["unseen", "seen"])
@pytest.mark.parametrize(("cause", "patched", "precise"), _OPPORTUNITY)
def test_an_opportunity_attack_refusal_names_only_a_seen_reactor(
    session_factory: Any,
    closing: list[_Rig],
    monkeypatch: pytest.MonkeyPatch,
    cause: str,
    patched: str | None,
    precise: str,
    hidden: bool,
) -> None:
    if hidden:
        _hide_goblin(monkeypatch)
    if patched is not None:
        monkeypatch.setattr(reactions, patched, lambda *a, **k: None)
    rig, reacting, goblin = yard._setup(session_factory)
    closing.append(rig)
    if cause == "unread":
        _unread(rig, goblin)
    summary = _refused(rig, yard.PAST_GOBLIN)
    assert reacting.triggers is None  # never offered: refused before any die
    if hidden:
        # #231 M1 (AC6): exactly a hidden pit's fall summary.
        from tests.pipeline.orchestrator.test_m1_refusal_disclosure_turn import HELD

        assert summary == HELD, summary
        for leak in (fixture.GOBLIN, str(goblin.subject_id), precise):
            assert leak not in summary, (leak, summary)
    else:
        assert precise in summary and fixture.GOBLIN in summary, summary
        assert str(goblin.subject_id) not in summary, summary


_READY = [
    ("dark", "sees_at", "which is dark"),
    ("unmeasurable", "heights.distance_between_ft", "can't be measured"),
    ("unread", None, "could not be read"),
]


@pytest.mark.parametrize("hidden", [True, False], ids=["unseen", "seen"])
@pytest.mark.parametrize(("cause", "patched", "precise"), _READY)
def test_a_readied_attack_refusal_names_only_a_seen_reactor(
    session_factory: Any,
    closing: list[_Rig],
    monkeypatch: pytest.MonkeyPatch,
    cause: str,
    patched: str | None,
    precise: str,
    hidden: bool,
) -> None:
    """The goblin's Ready at D7 (the walk never enters its reach, so no
    Opportunity Attack comes first)."""
    if hidden:
        _hide_goblin(monkeypatch)
    if patched is not None:
        monkeypatch.setattr(f"{reactions.__name__}.{patched}", lambda *a, **k: None)
    rig, reacting, goblin = ready_yard._setup(session_factory, ("D7",))
    closing.append(rig)
    if cause == "unread":
        _unread(rig, goblin)
    summary = _refused(rig, ready_yard.WALK)
    assert reacting.triggers is None
    if hidden:
        assert GENERIC in summary, summary
        for leak in (fixture.GOBLIN, str(goblin.subject_id), precise):
            assert leak not in summary, (leak, summary)
    else:
        assert precise in summary and fixture.GOBLIN in summary, summary
        assert str(goblin.subject_id) not in summary, summary


def test_the_generic_refusal_keeps_the_precise_one_as_its_cause(
    session_factory: Any, closing: list[_Rig], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The player-facing refusal the move raised chains the precise one,
    token included, for internal evidence."""
    from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService

    _hide_goblin(monkeypatch)
    monkeypatch.setattr(reactions, "sees_at", lambda *a, **k: None)
    raised: list[AdjudicationRefusal] = []
    real = SpatialTurnService.opportunities

    def spy(self: Any, scene: Any) -> Any:
        try:
            return real(self, scene)
        except AdjudicationRefusal as exc:
            raised.append(exc)
            raise

    monkeypatch.setattr(SpatialTurnService, "opportunities", spy)
    rig, _, _ = ready_yard._setup(session_factory, ("D7",))
    closing.append(rig)
    _refused(rig, ready_yard.WALK)
    [refusal] = raised
    assert GENERIC in refusal.detail
    cause = refusal.__cause__
    assert isinstance(cause, reactions.ReactorRefusal)
    assert cause.token_id == fixture.GOBLIN and "which is dark" in cause.detail
