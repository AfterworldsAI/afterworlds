"""CRD Issue 15d (#231 M1, PR #264 review): a map contradiction discloses a
creature's place only where the party's projection shows it.

``mapper.views.player_snapshot`` alone decides which tokens the party sees.
A sphinx 20 feet from the hero, unflagged (``hidden=False``) but behind a
wall, is absent from that projection: the GameMaster's ``[]`` omitting it
is still refused before any die, with the generic detail only. The same
sphinx in plain sight keeps the precise feedback (the control).
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.mapper import fixture, store
from afterworlds.mapper.models import Token
from afterworlds.mapper.views import player_snapshot
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_burst_of_ingenuity_turn import CLIMB, _rig
from tests.pipeline.orchestrator.test_m1_aura_map_turn import (
    _GENERIC,
    _PRECISE,
    _refused,
)

#: The sphinx's square: 20 feet east of the hero's (1, 4).
SPHINX_AT = (5, 4)


def _turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, *, walled: bool
) -> tuple[Any, Any, Any]:
    """The Fighter's check stating ``[]`` beside an unflagged sphinx; with
    *walled*, a wall along column 3's west edge stands between them."""
    rig, adjudication, sphinx = _rig(session_factory, monkeypatch, spent=0)
    snap = fixture.build(
        fixture.FixtureRefs(hero_ref=f"character:{rig.sheet.sheet_id}")
    )
    if walled:
        snap = snap.model_copy(
            update={"vwalls": tuple(row[:3] + "|" + row[4:] for row in snap.vwalls)}
        )
    placed = Token(
        token_id="sphinx",
        glyph="S",
        ref=f"creature:{sphinx.subject_id}",
        side="neutral",
        square=SPHINX_AT,
    )
    snap = snap.model_copy(update={"tokens": (*snap.tokens, placed)})
    shown = {t.ref for t in player_snapshot(snap).tokens}
    assert (placed.ref in shown) is not walled  # the projection, not the flag
    with rig.session_factory() as s:
        store.begin_scene(
            s,
            story_id=rig.story_id,
            place_key="aura-wall",
            label="The walled yard",
            snapshot=snap,
            seed=fixture.SEED,
            now=spatial.NOW,
        )
        s.commit()
    before = rig.revisions()
    adjudication.rolls = [{**CLIMB, "auras_in_range": []}]
    result = rig.turn("I climb the crumbling wall.")
    return rig, (adjudication, sphinx, before), result


def test_an_omitted_sphinx_behind_a_wall_refuses_without_its_place(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, held, result = _turn(session_factory, monkeypatch, walled=True)
    try:
        summary = _refused(rig, held, result)
        assert _GENERIC in summary and _PRECISE not in summary, summary
    finally:
        rig.orch.close()


def test_an_omitted_sphinx_in_sight_keeps_the_precise_feedback(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, held, result = _turn(session_factory, monkeypatch, walled=False)
    try:
        summary = _refused(rig, held, result)
        assert _PRECISE in summary, summary
    finally:
        rig.orch.close()
