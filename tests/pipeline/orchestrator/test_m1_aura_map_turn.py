"""CRD Issue 15d (#231 M1): the scene's map against a stated range on
delivered Turns (:mod:`afterworlds.pipeline.rpg.aura_reach`).

The orchestrator passes the landed map to the pass. A story's Sphinx of
Wonder (no proposal names it) stands on it; the Fighter's Athletics check
states ``auras_in_range``:

* ``[]`` with the sphinx 20 feet away contradicts the map: refused before
  any die, nothing written, the summary naming no creature or trait;
* ``[]`` with it 50 feet away is delivered with its one d20;
* naming it 50 feet away, in the mill and so out of the party's
  projection, contradicts the map too, refused without its place;
* a hidden sphinx refuses with no hint of where it stands;
* a paused Turn's resume reads no map: it rests on the announce Turn's
  reads, which the map never joins.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from afterworlds.mapper import fixture, store
from afterworlds.mapper.models import Snapshot, Token
from afterworlds.mapper.views import player_snapshot
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import aura_reach, burst
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_burst_of_ingenuity_turn import CLIMB, _d20s, _rig
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 - fixtures
    faces,
    opened,
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

_PRECISE = "auras_in_range does not match"
_GENERIC = "this action can't be resolved here yet"


def _scene(rig: Any, sphinx_id: UUID, square: tuple[int, int], hidden: bool) -> None:
    """Make the mill yard, with the hero and the sphinx placed, the story's
    active scene (the hero stands on (1, 4))."""
    with rig.session_factory() as s:
        store.begin_scene(
            s,
            story_id=rig.story_id,
            place_key="aura-yard",
            label="The aura yard",
            snapshot=_yard(rig, sphinx_id, square, hidden),
            seed=fixture.SEED,
            now=spatial.NOW,
        )
        s.commit()


def _yard(rig: Any, sphinx_id: UUID, square: tuple[int, int], hidden: bool) -> Snapshot:
    """The mill yard's truth, the sphinx on *square*."""
    snap = fixture.build(
        fixture.FixtureRefs(hero_ref=f"character:{rig.sheet.sheet_id}")
    )
    placed = Token(
        token_id="sphinx",
        glyph="S",
        ref=f"creature:{sphinx_id}",
        side="hostile" if hidden else "neutral",
        square=square,
        hidden=hidden,
    )
    return snap.model_copy(update={"tokens": (*snap.tokens, placed)})


def _turn(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    square: tuple[int, int],
    *,
    named: bool = False,
    hidden: bool = False,
) -> tuple[Any, Any, Any]:
    rig, adjudication, sphinx = _rig(session_factory, monkeypatch, spent=0)
    _scene(rig, sphinx.subject_id, square, hidden)
    before = rig.revisions()
    stated = (
        [{"kind": "creature", "subject_id": str(sphinx.subject_id)}] if named else []
    )
    adjudication.rolls = [{**CLIMB, "auras_in_range": stated}]
    result = rig.turn("I climb the crumbling wall.")
    return rig, (adjudication, sphinx, before), result


def _refused(rig: Any, held: Any, result: Any) -> str:
    adjudication, sphinx, before = held
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = result.pipeline_error_summary or ""
    assert str(sphinx.subject_id) not in summary
    for word in ("sphinx", "burst", "ingenuity", "wonder"):
        assert word not in summary.lower(), summary
    # Rolled back: no die, no revision, no audit row.
    assert _d20s(adjudication) == [] and rig.revisions() == before
    assert spatial._audit_rows(rig) == []
    return summary


def test_an_empty_list_beside_a_sphinx_within_30_feet_is_refused(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, held, result = _turn(session_factory, monkeypatch, (5, 4))
    try:
        # Seen by the party: the precise feedback stands.
        truth = _yard(rig, held[1].subject_id, (5, 4), False)
        assert player_snapshot(truth).token("sphinx") is not None
        assert _PRECISE in _refused(rig, held, result)
    finally:
        rig.orch.close()


def test_an_empty_list_with_the_sphinx_50_feet_away_is_delivered(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, (adjudication, _, _), result = _turn(session_factory, monkeypatch, (11, 4))
    try:
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert _d20s(adjudication) == ["1d20"]
    finally:
        rig.orch.close()


def test_naming_the_sphinx_50_feet_away_is_refused(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At (11, 4) the sphinx stands in the mill, out of the party's
    projection though unflagged: refused, its place undisclosed."""
    rig, held, result = _turn(session_factory, monkeypatch, (11, 4), named=True)
    try:
        truth = _yard(rig, held[1].subject_id, (11, 4), False)
        assert truth.token("sphinx") is not None
        assert player_snapshot(truth).token("sphinx") is None
        summary = _refused(rig, held, result)
        assert _GENERIC in summary and _PRECISE not in summary
    finally:
        rig.orch.close()


def test_a_hidden_sphinx_within_30_feet_refuses_without_a_hint(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, held, result = _turn(session_factory, monkeypatch, (5, 4), hidden=True)
    try:
        summary = _refused(rig, held, result)
        assert _GENERIC in summary and _PRECISE not in summary, summary
    finally:
        rig.orch.close()


def test_the_landed_square_is_what_the_stated_range_is_checked_on(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sphinx on H2 is 30 feet from the hero's B5 and 35 from A5. In
    place, ``[]`` contradicts the map; after the Turn's step west to A5 the
    same ``[]`` is right and the check is delivered."""
    from afterworlds.pipeline.rpg.spatial_turn import DrawnRoute

    rig, held, result = _turn(session_factory, monkeypatch, (7, 1))
    try:
        assert _PRECISE in _refused(rig, held, result)
        adjudication = held[0]
        adjudication.rolls = [{**CLIMB, "auras_in_range": []}]
        moved = rig.turn("I step west and climb.", DrawnRoute(squares=("B5", "A5")))
        assert (
            moved.disposition is PipelineDisposition.DELIVERED
        ), moved.pipeline_error_summary
        assert _d20s(adjudication) == ["1d20"]
        hero = rig.revisions()[-1].snapshot.token(fixture.HERO)
        assert hero is not None and hero.square == (0, 4)
    finally:
        rig.orch.close()


def test_a_paused_check_resumes_without_reading_the_map(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """A player-rolled check pauses for the Sojourner's die. The announce
    Turn checked the stated range on the map once; the resume prepares the
    Turn again from its stored reads with no map, and is delivered."""
    world = opened(_player=True)
    sphinx = _creature(
        {
            "creature": burst.SPHINX_OF_WONDER,
            "hp": 24,
            "spent": {f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}": [0, 2]},
        }
    )
    index = world.adjudication.index
    with world.rig.session_factory() as s:
        stored = state_store.create_creature(
            s, world.rig.story_id, "Quill", sphinx.stored.state, index.binding, now="t"
        )
        s.commit()

    def templates(_story: Any, keys: frozenset[str]) -> list[Any]:
        if burst.SPHINX_OF_WONDER not in keys:
            return []
        with world.rig.session_factory() as s:
            found = state_store.get_creature(s, stored.creature_id)
        assert found is not None
        return [TurnCreature(found, (), (), index)]

    world.adjudication.service._template_loader = templates  # noqa: SLF001
    _scene(world.rig, stored.creature_id, (11, 4), hidden=False)
    calls: list[Any] = []
    real = aura_reach.check_burst

    def counted(*args: Any, **kw: Any) -> None:
        calls.append(args[5])
        real(*args, **kw)

    monkeypatch.setattr(aura_reach, "check_burst", counted)
    world.adjudication.rolls = [{**CLIMB, "auras_in_range": []}]
    rr._delivered(world.rig.turn("I climb the crumbling wall."))
    assert len(calls) == 1 and isinstance(calls[0], aura_reach.Placement)
    ready = world.report(12)
    rr._delivered(world.resume(ready.sequence_id))
    assert len(calls) == 1, calls  # the resume read no map
