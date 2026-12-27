"""#231 M1 (CRD Issue 15d): a figurine's Giant Fly on delivered Turns.

The fly is stored with its recorded origin (the Figurine of Wondrous Power's
own entry, the Sojourner's character as its creator) and passes the 2b state
validation; the real adjudication pass reads it from the store on every
Turn. Unridden, it enters with no die immediately after its creator
(``magic-items.md``:2094) and each of its turns begins only with riding
stated false again; ridden or unstated, the Turn fails closed. Using the
figurine is not executed anywhere: the stored origin stands in for it.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.dnd5e_state import GrantSource, SubjectReference, SummonOrigin
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import service as state_service
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCreature
from afterworlds.services.dnd5e_state.validation import (
    creature_readiness,
    validate_creature,
)
from tests.pipeline.orchestrator.test_created_creature_turn import (
    GOBLIN,
    _ref,
    _riding,
    _start,
    _Stored,
)
from tests.pipeline.orchestrator.test_rage_turn import _edge
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_weapon_attacks import _creature

FIGURINE = "magic_items.figurine_of_wondrous_power"
FLY = f"{FIGURINE}.giant_fly"


def _seed(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rig: Any,
    shape: TurnCreature,
    item: bool,
) -> SubjectReference:
    """*shape* stored in the rig's story, with the figurine's own entry as
    its recorded origin when *item*, legal under the story's binding."""
    update: dict[str, Any] = {"hazards": ()}
    if item:
        update["summon"] = SummonOrigin(
            source=GrantSource(
                record_key=FIGURINE, component_key="figurine_of_wondrous_power"
            ),
            summoner_subject=rig.sheet.sheet_id,
        )
    state = shape.stored.state.model_copy(update=update)
    assert shape.index is not None
    assert validate_creature(shape.index, state) == ()
    assert creature_readiness(state) == ()
    with monkeypatch.context() as m, session_factory() as s:
        state_service.check_references(s, rig.story_id, state)
        m.setattr(state_store, "uuid4", lambda: shape.subject_id)
        state_store.create_creature(
            s, rig.story_id, "Fly", state, rig.sheet.stored.binding, now="t"
        )
        s.commit()
    return SubjectReference(kind="creature", subject_id=shape.subject_id)


def _document(rig: Any) -> Any:
    with rig.session_factory() as s:
        document = coordination.read(s, rig.story_id).document
        # Reconstructable from the event log alone.
        assert coordination.replay(coordination.logged(s, rig.story_id)) == document
    return document


def _delivered(step: Any) -> None:
    assert (
        step.disposition is PipelineDisposition.DELIVERED
    ), step.pipeline_error_summary


def _round(rig: Any, adjudication: _Stored, fly: SubjectReference) -> list[Any]:
    """Every remaining turn of the round, the fly's stated unridden."""
    encounter = _document(rig).encounter
    assert encounter is not None
    took = []
    for entry in encounter.order[encounter.upcoming :]:
        who = entry.subject
        begin = _edge("begin_turn", who)
        adjudication.rolls = [
            _riding(begin, fly, False) if who == fly else begin,
            _edge("end_turn", who),
        ]
        _delivered(rig.turn("The turn passes."))
        took.append(who)
    return took


def test_an_unridden_fly_enters_after_its_creator_and_its_turns_restate_riding(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    shape = _creature(FLY)
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        fly = _seed(session_factory, monkeypatch, rig, shape, item=True)
        # The tie order puts the fly first.
        adjudication.rolls = [_riding(_start([fly, me]), fly, False)]
        _delivered(rig.turn("Battle is joined."))
        assert adjudication.dice is not None
        # One d20: the character's. The fly draws nothing.
        assert [c.args[0] for c in adjudication.dice.roll.call_args_list] == ["1d20"]
        document = _document(rig)
        assert document.encounter is not None
        order = [(e.subject, e.total) for e in document.encounter.order]
        assert [s for s, _ in order] == [me, fly] and order[0][1] == order[1][1]

        # The character's turn, then the fly's: unstated or ridden, it fails
        # closed and the order stays; stated unridden, it runs.
        adjudication.rolls = [_edge("begin_turn", me), _edge("end_turn", me)]
        _delivered(rig.turn("I hold."))
        document = _document(rig)
        for refused in (
            _edge("begin_turn", fly),
            _riding(_edge("begin_turn", fly), fly, True),
        ):
            adjudication.rolls = [refused]
            step = rig.turn("The fly hovers.")
            assert step.disposition is not PipelineDisposition.DELIVERED
            assert _document(rig) == document
        assert _round(rig, adjudication, fly) == [fly]

        # Read back from the store: the next round runs the same order.
        with session_factory() as s:
            stored = state_store.get_creature(s, fly.subject_id)
        assert stored is not None and stored.state.summon is not None
        assert stored.state.summon.source.record_key == FIGURINE
        assert _round(rig, adjudication, fly) == [me, fly]
    finally:
        rig.orch.close()


@pytest.mark.parametrize("ridden", [None, True])
def test_a_fly_ridden_or_unstated_fails_the_turn_closed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, ridden: bool | None
) -> None:
    shape = _creature(FLY)
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        fly = _seed(session_factory, monkeypatch, rig, shape, item=True)
        start = _start([fly, me])
        adjudication.rolls = [start if ridden is None else _riding(start, fly, True)]
        result = rig.turn("Battle is joined.")
        assert result.disposition is not PipelineDisposition.DELIVERED
        expected = "is not stated" if ridden is None else "is not typed"
        assert expected in (result.pipeline_error_summary or "")
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list == []
        assert _document(rig).encounter is None
    finally:
        rig.orch.close()


def test_an_unridden_fly_joins_behind_its_creator_with_no_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    shape = _creature(FLY)
    adjudication = _Stored(session_factory, shape)
    rig = _make_rig(session_factory, adjudication=adjudication)
    try:
        me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        foe = _seed(session_factory, monkeypatch, rig, _creature(GOBLIN), item=False)
        adjudication.rolls = [_start([me, foe])]
        _delivered(rig.turn("Battle is joined."))
        encounter = _document(rig).encounter
        assert encounter is not None
        for entry in encounter.order:
            adjudication.rolls = [
                _edge("begin_turn", entry.subject),
                _edge("end_turn", entry.subject),
            ]
            _delivered(rig.turn("The turn passes."))
        fly = _seed(session_factory, monkeypatch, rig, shape, item=True)
        before = _document(rig).encounter
        assert before is not None
        standing = [e.subject for e in before.order]
        join = _riding(_start([fly, *standing]), fly, False)
        join["operation"] = "join_encounter"
        join["encounter"]["combatants"] = [_ref(fly)]
        adjudication.rolls = [join]
        _delivered(rig.turn("The fly buzzes in."))
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list == []
        after = _document(rig).encounter
        assert after is not None
        totals = {e.subject: e.total for e in before.order}
        at = standing.index(me) + 1
        assert [(e.subject, e.total) for e in after.order] == [
            *((s, totals[s]) for s in standing[:at]),
            (fly, totals[me]),
            *((s, totals[s]) for s in standing[at:]),
        ]
    finally:
        rig.orch.close()
