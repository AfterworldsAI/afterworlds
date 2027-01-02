"""#231 M2 (ADR-015b 15b-56; Owner decision A of 1 January 2027): the
Paralyzed flier's deadlock, end to end through the real orchestrator, the
real adjudication pass, its store and C31.

Kept going past the Scimitar, the flier is Paralyzed by the Lich's touch at
E10 and falls onto a creature the story placed there, hidden from the party
and in no initiative order (``story:<token>``, no instance). Before the fix
its own end refused on every attempt, so its end-of-turn save never came.
Now the GameMaster is asked its size once, privately; the end resolves and
the size is remembered on the story's coordination (a ``size`` event), read
back on later Turns and never asked again. Nothing the party reads names the
creature, its size or the basis; no instance, binding or initiative place
comes of it. A failed answer keeps nothing: the retry asks again.

The flight lane's fixture is reused as is; only its hidden token's ref is
the narration's ``story:`` ref here (its ``creature:unseen`` is no valid
instance ref).
"""

from __future__ import annotations

import logging
from typing import Any

import pytest
import sqlalchemy as sa

from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import HitPoints
from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.orchestrator import test_flight_live_turn as flight
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_flight_live_turn import (  # noqa: F401 (fixture)
    PAST_LOW,
    _conditions,
    _delivered,
    _start_flight,
    live,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _edge,
    faces,
)
from tests.pipeline.rpg.test_m2_bystander_sizes import _GM

TOKEN = "unseen"
BASIS = "the cloaked figure the story hid there, a grown man"


class _GameMaster:
    """Every provider the pass builds answers a size question from here."""

    def __init__(self) -> None:
        self.sizes: Any = []
        self.asked: list[str] = []

    def provider(self, rolls: list[dict[str, Any]]) -> _GM:
        gm = _GM(rolls, self.sizes)
        gm.asked = self.asked
        return gm


def _story_token(**fields: Any) -> Token:
    if fields.get("ref") == f"creature:{TOKEN}":
        fields["ref"] = f"story:{TOKEN}"
    return Token(**fields)


@pytest.fixture()
def gm(monkeypatch: pytest.MonkeyPatch) -> _GameMaster:
    told = _GameMaster()
    monkeypatch.setattr(reroll, "_FakeProvider", told.provider)
    monkeypatch.setattr(flight, "Token", _story_token)
    return told


def _fallen(live: Any, faces: list[int]) -> Any:  # noqa: F811
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("monsters.lich.lich", "Paralyzing Touch", "D10"),
        unseen_at="E10",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]
    _delivered(world.turn("I dash past them.", drawn=PAST_LOW))
    ready = world.answer("keep_going")
    _delivered(world.resume(ready.sequence_id))
    assert world.where() == ("E10", 0) and world.flight() is None
    assert _conditions(world) == ["paralyzed"]
    stood = world.map().token(TOKEN)
    assert stood is not None and stood.hidden and stood.ref == f"story:{TOKEN}"
    return world


def _answer(size: str, token: str = TOKEN) -> list[dict[str, str]]:
    return [{"token": token, "size": size, "basis": BASIS}]


def _stored(world: Any) -> tuple[Any, list[str]]:
    with world.rig.session_factory() as s:
        document = coordination.read(s, world.rig.story_id).document
        kinds = s.execute(
            sa.select(RpgTurnEdgeORM.kind)
            .where(RpgTurnEdgeORM.story_id == str(world.rig.story_id))
            .order_by(RpgTurnEdgeORM.sequence)
        ).scalars()
        return document, list(kinds)


def _ended(world: Any) -> Any:
    return _judged(world)[-1]


def _judged(world: Any) -> list[Any]:
    """Each shared-space judgement, from the audit rows (a row whose
    modifiers are not an object judges nothing)."""
    import json

    from afterworlds.pipeline.rpg import shared_space

    rows = [json.loads(r.modifiers_json) for r in flight._audits(world)]  # noqa: SLF001
    judged = [
        r[shared_space.COMPONENT]
        for r in rows
        if isinstance(r, dict) and shared_space.COMPONENT in r
    ]
    assert judged, "no end was judged"
    return judged


def _end(world: Any) -> Any:
    return world.turn("I end my turn.", _edge("end_turn", world.me))


def test_the_paralyzed_flier_on_a_hidden_story_token_ends_its_turn(
    live: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    gm: _GameMaster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    world = _fallen(live, faces)
    assert gm.asked == []  # nothing was asked before it was needed
    before, _ = _stored(world)
    seen = len(world.rig.seen.writer)
    gm.sizes = _answer("medium")
    _delivered(_end(world))
    assert len(gm.asked) == 1
    assert "prone" in _conditions(world)  # Medium beside Medium
    assert _ended(world)["status"] == "owed"
    document, kinds = _stored(world)
    [found] = document.sizes
    assert (found.token, found.ref, found.size.value) == (
        TOKEN,
        f"story:{TOKEN}",
        "medium",
    )
    assert found.map_id == world.rig.revisions()[-1].map_id
    assert kinds.count("size") == 1
    # No instance, binding or initiative place came of it.
    assert document.encounter is not None and before.encounter is not None
    assert document.encounter.order == before.encounter.order
    stood = world.map().token(TOKEN)
    assert stood is not None and stood.hidden and stood.ref == f"story:{TOKEN}"
    # Nothing the party reads names it, its size's basis, or the rule's sharer.
    for _name, content in world.rig.seen.writer[seen:]:
        assert TOKEN not in content and BASIS not in content
    assert BASIS not in caplog.text and f"story:{TOKEN}" not in caplog.text
    assert TOKEN not in str(_ended(world))


def test_a_failed_answer_keeps_nothing_and_a_remembered_size_is_never_asked_again(
    live: Any,  # noqa: F811
    faces: list[int],  # noqa: F811
    gm: _GameMaster,
) -> None:
    world = _fallen(live, faces)
    revisions = len(world.rig.revisions())
    gm.sizes = _answer("tiny", token="somebody")  # not the token asked about
    failed = _end(world)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert TOKEN not in str(failed.pipeline_error_summary)
    document, kinds = _stored(world)
    assert document.sizes == () and "size" not in kinds
    assert _conditions(world) == ["paralyzed"]
    assert len(world.rig.revisions()) == revisions
    # The retry asks again (nothing was remembered) and resolves: Tiny, so
    # the Medium flier isn't Prone.
    gm.sizes = _answer("tiny")
    _delivered(_end(world))
    assert len(gm.asked) == 2
    assert _conditions(world) == ["paralyzed"]
    assert _ended(world)["status"] == "exempt"
    # The round comes round to the flier, still Paralyzed on the same token:
    # its size is read back from the store, not asked.
    gm.sizes = []
    judged = len(_judged(world))
    _delivered(
        world.turn(
            "The round goes on.",
            _edge("begin_turn", world.foe),
            _edge("end_turn", world.foe),
        )
    )
    _delivered(
        world.turn(
            "The lich waits.",
            _edge("begin_turn", _second(world)),
            _edge("end_turn", _second(world)),
        )
    )
    _delivered(
        world.turn(
            "My turn again.",
            _edge("begin_turn", world.me),
            _edge("end_turn", world.me),
        )
    )
    assert len(gm.asked) == 2
    # The goblin's, the lich's and the flier's ends, each judged; the flier's
    # exempt again on the remembered size.
    assert len(_judged(world)) == judged + 3
    assert _ended(world)["status"] == "exempt"
    assert "prone" not in _conditions(world)
    document, kinds = _stored(world)
    assert len(document.sizes) == 1 and kinds.count("size") == 1


def _second(world: Any) -> Any:
    document, _ = _stored(world)
    return document.encounter.order[2].subject
