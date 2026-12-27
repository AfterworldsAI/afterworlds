"""CRD Issue 15d (#231 M1), C24: Slow Fall in a tracked encounter, through
the delivered Turn, and the fall's pre-die guard on both move paths.

The encounter is stored (the coordination the Turn commits against), not a
fixed reader document. Slow Fall's Reaction is read from it before the
question; used, it is spent by the delivering Turn's edge commit
(``reaction`` event, until the start of the mover's next turn), atomically
with the fall's damage and audit. The die is the move's, drawn once.

Path 1 is the plain move (the mill's hidden pit at E5, 1d6). Path 2 is a
move that triggers an Opportunity Attack first: a goblin at C4 whose reach
the mover leaves at D5, one step before the pit; its move resolves after
adjudication, guarded on the mover as the Turn's records leave it.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.mapper import fixture
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.rpg import DiceResult, ReactionRef, SubjectRef
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.orchestrator import service as orchestrator
from afterworlds.pipeline.rpg import falls
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import ActionResolutionError
from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED, DrawnRoute
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_falls_c24_turn as falls_turn
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_encounter_movement import _reader
from tests.pipeline.orchestrator.test_falls_c24_turn import (
    _answer,
    _ask,
    _hp,
    _prone,
    _resume,
    _rig,
    _stored,
    _warded,
)
from tests.pipeline.orchestrator.test_opportunity_attack_turn import _Reacting
from tests.pipeline.orchestrator.test_relentless_fall_turn import _Prepares
from tests.pipeline.rpg.test_falls_c24 import c24_index, monk
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import _creature

#: The backend-dice fixture: every 1d6 shows 6, every die recorded.
rolled = falls_turn.rolled

GOBLIN = SubjectReference(kind="creature", subject_id=uuid4())
#: Past the goblin at C4 (leaving its reach at D5) into the hidden pit.
PAST_INTO_PIT = ("B5", "C5", "D5", "E5")


def _me(rig: spatial._Rig) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)


def _seed(
    rig: spatial._Rig, other: SubjectReference = GOBLIN, *, spent: bool = False
) -> None:
    """A stored encounter, the mover first and its turn begun; *spent*: its
    Reaction already taken this round."""
    me = _me(rig)
    order = (
        InitiativeEntry(subject=me, total=15),
        InitiativeEntry(subject=other, total=9),
    )
    with rig.session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        doc, begin = coordination.apply_edge(doc, "begin", me, begun_this_turn=False)
        events = [start, begin]
        if spent:
            doc, taken = coordination.take_reaction(doc, me)
            events.append(taken)
        coordination.commit(s, read, doc, tuple(events), turn_id=uuid4(), now="t")
        s.commit()


def _document(rig: spatial._Rig) -> TurnCoordination:
    with rig.session_factory() as s:
        return coordination.read(s, rig.story_id).document


def _reactions(rig: spatial._Rig) -> list[str]:
    """The turn ids of the logged ``reaction`` events."""
    with rig.session_factory() as s:
        return [
            str(t)
            for t, e in coordination.logged(s, rig.story_id)
            if e.kind == "reaction"
        ]


def _fall_facts(rig: spatial._Rig) -> dict[str, Any]:
    [row] = [r for r in spatial._audit_rows(rig) if r.check_label == "Falling 10 ft"]
    return dict(json.loads(row.modifiers_json))


def _handed(rig: spatial._Rig) -> str:
    """What the last Writer was handed of the Turn's rolls."""
    return [c for n, c in rig.seen.writer if n == "rpg_adjudication"][-1]


def _encounter(session_factory: Any, monkeypatch: pytest.MonkeyPatch, hero: Any) -> Any:
    return _rig(session_factory, monkeypatch, hero, reader=_reader(session_factory))


# -- path 1: the plain move into the pit, in a tracked encounter -------------


def test_used_slow_fall_spends_the_reaction_with_the_delivering_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, sequences in _encounter(session_factory, monkeypatch, monk(4)):
        _seed(rig)
        asked = _ask(rig, sequences)
        # Asked, not yet spent: the move committed, the Reaction did not.
        assert not coordination.reaction_spent(_document(rig), _me(rig))
        assert _reactions(rig) == [] and spatial._audit_rows(rig) == []
        assert "Slow Fall" in asked.pending_decision.prompt
        ready = _answer(sequences, asked, falls.USE_SLOW_FALL)
        with pytest.raises(ActionResolutionError):  # a stale resubmission
            _answer(sequences, asked, falls.USE_SLOW_FALL)
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        after = _stored(rig)
        assert _hp(after) == 30 and not _prone(after)
        # Spent once, with the delivering Turn, until the mover's next turn.
        assert _reactions(rig) == [str(delivered.turn_id)]
        document = _document(rig)
        assert coordination.reaction_spent(document, _me(rig))
        assert document.encounter is not None
        [spent] = document.encounter.reactions_spent
        assert spent.ends.boundary == "start" and spent.ends.of == _me(rig)
        assert "used Slow Fall" in _handed(rig)
        assert rolled == ["1d6"]  # the move's die, never drawn again
        # A second resume changes nothing.
        again = _resume(rig, ready.sequence_id)
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert _reactions(rig) == [str(delivered.turn_id)]
        assert _stored(rig).stored.revision == after.stored.revision


def test_declined_slow_fall_keeps_the_reaction(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, sequences in _encounter(session_factory, monkeypatch, monk(4)):
        _seed(rig)
        ready = _answer(sequences, _ask(rig, sequences), falls.FULL_DAMAGE)
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        after = _stored(rig)
        assert _hp(after) == 24 and _prone(after)
        assert _reactions(rig) == []
        assert not coordination.reaction_spent(_document(rig), _me(rig))
        assert "Slow Fall" not in _handed(rig) and "landed Prone" in _handed(rig)
        assert rolled == ["1d6"]


def test_a_spent_reaction_offers_nothing_and_the_fall_lands(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Unavailable: no question, no pause; the full 6 and Prone are
    delivered with the move's Turn, and no second Reaction is spent."""
    for rig, sequences in _encounter(session_factory, monkeypatch, monk(4)):
        _seed(rig, spent=True)
        result = rig.turn("I walk over to the mill door.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert sequences.current(rig.story_id) is None
        after = _stored(rig)
        assert _hp(after) == 24 and _prone(after)
        assert len(_reactions(rig)) == 1  # the seeded one
        slow = _fall_facts(rig)["damage"]["slow_fall"]
        assert slow == {**slow, "result": "not_offered", "reason": "reaction_spent"}
        assert rolled == ["1d6"]


def test_another_paused_fall_in_an_encounter_rests_on_its_coordination(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """Every paused fall in an encounter now rests on the coordination: an
    Orc's Relentless Endurance question, answered and delivered, spends no
    Reaction; the coordination changing under it refuses the answer."""
    from afterworlds.pipeline.rpg import orc
    from tests.pipeline.rpg.test_relentless_endurance_c24 import _orc, _used, c24

    for rig, sequences in _rig(
        session_factory,
        monkeypatch,
        _orc(4),
        reader=_reader(session_factory),
        index=c24(),
    ):
        _seed(rig)
        ready = _answer(sequences, _ask(rig, sequences), orc.USE)
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        after = _stored(rig)
        assert _hp(after) == 1 and _used(after) == 1
        assert _reactions(rig) == [] and rolled == ["1d6"]
    for rig, sequences in _rig(
        session_factory,
        monkeypatch,
        _orc(4),
        reader=_reader(session_factory),
        index=c24(),
    ):
        _seed(rig)
        asked = _ask(rig, sequences)
        with rig.session_factory() as s:  # the goblin's Reaction, elsewhere
            read = coordination.read(s, rig.story_id)
            doc, taken = coordination.take_reaction(read.document, GOBLIN)
            coordination.commit(s, read, doc, (taken,), turn_id=uuid4(), now="t")
            s.commit()
        with pytest.raises(ActionResolutionError):
            _answer(sequences, asked, orc.USE)


class _Failing:
    def build(self, *_: Any) -> Any:
        raise RuntimeError("visible state is down")


def _deep_pit() -> Any:
    """The mill yard with its hidden pit 50 ft deep (5d6)."""
    snap = fixture.build()
    return snap.model_copy(
        update={
            "pits": tuple(
                p.model_copy(update={"depth_ft": 50}) if p.hidden else p
                for p in snap.pits
            )
        }
    )


def test_a_failed_delivery_spends_nothing_and_the_retry_spends_once(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rollback: a 50-ft fall (5d6 showing 30) less Slow Fall's 20 leaves
    10 damage and Prone beside the spent Reaction. The delivery fails after
    its edge commit, and the Reaction, the damage, Prone and the audit all
    roll back together. The retry delivers them once, with no redraw."""
    seen: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        return DiceResult(expression=expression, raw_rolls=(6,) * 5, chosen=30)

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    deep = {"snapshot": _deep_pit(), "adjudication": _Prepares()}
    for rig, sequences in _rig(
        session_factory,
        monkeypatch,
        monk(4),
        reader=_reader(session_factory),
        rig_args=deep,
    ):
        _seed(rig)
        ready = _answer(sequences, _ask(rig, sequences), falls.USE_SLOW_FALL)
        before = _stored(rig).stored.revision
        rig.orch._rpg_visible_state_service = _Failing()  # noqa: SLF001
        failed = _resume(rig, ready.sequence_id)
        assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
        assert "visible state" in (failed.pipeline_error_summary or "")
        after_failure = _stored(rig)
        assert after_failure.stored.revision == before
        assert _hp(after_failure) == 30 and not _prone(after_failure)
        assert _reactions(rig) == []
        assert not coordination.reaction_spent(_document(rig), _me(rig))
        assert spatial._audit_rows(rig) == []
        rig.orch._rpg_visible_state_service = None  # noqa: SLF001
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        after = _stored(rig)
        assert _hp(after) == 20 and _prone(after)
        assert _reactions(rig) == [str(delivered.turn_id)]
        assert len(spatial._audit_rows(rig)) == 1
        assert seen == ["5d6"]


def test_a_reaction_taken_after_the_question_refuses_the_answer(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """The sequence rests on the coordination its Turn left: a Reaction
    spent elsewhere after the question refuses the answer before any
    effect, so it is never spent twice."""
    for rig, sequences in _encounter(session_factory, monkeypatch, monk(4)):
        _seed(rig)
        asked = _ask(rig, sequences)
        with rig.session_factory() as s:
            read = coordination.read(s, rig.story_id)
            doc, taken = coordination.take_reaction(read.document, _me(rig))
            coordination.commit(s, read, doc, (taken,), turn_id=uuid4(), now="t")
            s.commit()
        with pytest.raises(ActionResolutionError):
            _answer(sequences, asked, falls.USE_SLOW_FALL)
        assert len(_reactions(rig)) == 1 and _hp(_stored(rig)) == 30
        assert spatial._audit_rows(rig) == [] and rolled == ["1d6"]


def test_outside_the_initiative_order_slow_fall_refuses_before_its_die(
    rolled: list[str],
) -> None:
    hero = monk(4)
    me = SubjectReference(kind="character", subject_id=hero.sheet_id)
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=GOBLIN, total=9),),
        encounter_id=uuid4(),
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        falls.slow_fall_ready(hero, "1d6", True, lambda: (document, ()))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    # The control: in the order, it passes; spent, it passes (nothing asked).
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=me, total=9),),
        encounter_id=uuid4(),
    )
    falls.slow_fall_ready(hero, "1d6", True, lambda: (document, ()))
    spent, _ = coordination.take_reaction(document, me)
    falls.slow_fall_ready(hero, "1d6", True, lambda: (spent, ()))
    assert rolled == []


# -- authority: an override or another release refuses before the die -------


def _overridden() -> Any:
    index = c24_index()
    return dataclasses.replace(
        index, overridden=index.overridden | frozenset({falls.FALLING})
    )


def _stale() -> Any:
    """The index on a projection this runtime is not certified for."""
    index = c24_index()
    binding = index.binding.model_copy(update={"mechanical_projection_uuid": uuid4()})
    return dataclasses.replace(index, binding=binding)


UNCERTIFIED = pytest.mark.parametrize(
    "uncertified", [_overridden, _stale], ids=["override", "other-release"]
)


@UNCERTIFIED
def test_an_uncertified_fall_refuses_before_the_die_on_the_plain_move(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    uncertified: Any,
) -> None:
    hero = monk(1)  # no Slow Fall: only the fall's own rule is read
    for rig, sequences in _rig(session_factory, monkeypatch, hero, index=uncertified()):
        before = rig.revisions()
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        # #231 M1 (AC6): exactly an unseen reactor's summary.
        from tests.pipeline.orchestrator.test_m1_refusal_disclosure_turn import HELD

        assert result.pipeline_error_summary == HELD
        assert MOVE_REFUSED in HELD
        assert rolled == [] and rig.revisions() == before
        assert sequences.current(rig.story_id) is None
    # The control: the same mover on the accepted rule lands.
    for rig, _ in _rig(session_factory, monkeypatch, monk(1)):
        result = rig.turn("I walk over to the mill door.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary


@UNCERTIFIED
def test_the_fall_record_backstop_refuses_it_too(uncertified: Any) -> None:
    from afterworlds.pipeline.rpg.movement import FallRoll

    hero = dataclasses.replace(monk(1), index=uncertified())
    fall = FallRoll(depth_ft=10, expression="1d6", raw_rolls=(3,), total=3, prone=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        falls.fall_record(fall, hero, gm_cheating=False)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


# -- path 2: a move that triggers an Opportunity Attack, then falls ---------


class _Declining(_Reacting):
    """The goblin's Opportunity Attack, declined; *mover_reacts*: the
    Turn's record also takes the mover's own Reaction (a Retaliation)."""

    mover_reacts = False

    def adjudicate(self, ctx: Any, _state: Any, sheet: Any, *_: Any, **kw: Any) -> Any:
        decided = super().adjudicate(ctx, _state, sheet, **kw)
        if not self.mover_reacts:
            return decided
        [record] = decided.proposals
        mine = ReactionRef(
            trigger_id="retaliation:test",
            reactor=SubjectRef(kind="character", subject_id=sheet.sheet_id),
            taken=True,
        )
        return decided.model_copy(
            update={"proposals": (record.model_copy(update={"reaction": mine}),)}
        )


def _oa_rig(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    hero: TurnCharacter,
    *,
    mover_reacts: bool = False,
    index: Any = None,
) -> Any:
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    snap = fixture.build(
        fixture.FixtureRefs(goblin_ref=f"creature:{goblin.subject_id}")
    )
    snap = snap.model_copy(
        update={
            "tokens": tuple(
                (
                    t.model_copy(update={"square": (2, 3)})
                    if t.token_id == fixture.GOBLIN
                    else t
                )
                for t in snap.tokens
            )
        }
    )
    reacting = _Declining(session_factory, goblin, taken=False, hits=False)
    reacting.mover_reacts = mover_reacts
    holder: dict[str, Any] = {}

    def load(_story: Any, ref: SubjectRef) -> Any:
        return goblin if ref.kind == "creature" else holder["rig"].sheet

    for rig, sequences in _rig(
        session_factory,
        monkeypatch,
        hero,
        reader=_reader(session_factory),
        index=index,
        rig_args={"snapshot": snap, "adjudication": reacting, "subject_loader": load},
    ):
        holder["rig"] = rig
        reacting.story_id = rig.story_id
        _seed(rig, SubjectReference(kind="creature", subject_id=goblin.subject_id))
        yield rig, sequences, reacting


def _past(rig: spatial._Rig) -> Any:
    return rig.turn("I slip past the goblin.", DrawnRoute(squares=PAST_INTO_PIT))


@pytest.mark.parametrize("guarded", [True, False], ids=["guarded", "bypassed"])
def test_a_triggered_move_refuses_a_droppable_gift_holders_fall_before_its_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    guarded: bool,
) -> None:
    """Path 2's witness through the delivered Turn: the trigger is checked
    and decided, then the move's fall is guarded before its die. Bypassed,
    the die is drawn and the fall record's backstop refuses. Either way
    the Turn fails closed: no move, no Reaction, no audit."""
    if not guarded:
        monkeypatch.setattr(orchestrator, "_fall_guarded", lambda d, *_a: d)
    for rig, sequences, reacting in _oa_rig(session_factory, monkeypatch, _warded(3)):
        before = rig.revisions()
        result = _past(rig)
        assert reacting.triggers, "the move must trigger the Opportunity Attack"
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        if guarded:
            assert MOVE_REFUSED in (result.pipeline_error_summary or "")
        assert rolled == ([] if guarded else ["1d6"])
        assert rig.revisions() == before and _hp(_stored(rig)) == 3
        assert sequences.current(rig.story_id) is None
        assert spatial._audit_rows(rig) == []


def test_a_triggered_move_lands_a_fall_that_cannot_drop_the_holder(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, _, reacting in _oa_rig(session_factory, monkeypatch, _warded(30)):
        result = _past(rig)
        assert reacting.triggers
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert rolled == ["1d6"] and _hp(_stored(rig)) == 24


def test_a_triggered_move_asks_slow_fall_and_spends_the_reaction_once(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    for rig, sequences, reacting in _oa_rig(session_factory, monkeypatch, monk(4)):
        result = _past(rig)
        assert reacting.triggers
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        asked = sequences.current(rig.story_id)
        assert asked is not None and asked.pending_decision is not None
        ready = _answer(sequences, asked, falls.USE_SLOW_FALL)
        delivered = _resume(rig, ready.sequence_id)
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert _hp(_stored(rig)) == 30
        assert _reactions(rig) == [str(delivered.turn_id)]
        assert rolled == ["1d6"]


def test_a_triggered_move_whose_record_takes_the_movers_reaction_refuses_first(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """The Turn's record takes the mover's Reaction, whose order against the
    fall is not established: refused before the die, nothing written."""
    for rig, sequences, _ in _oa_rig(
        session_factory, monkeypatch, monk(4), mover_reacts=True
    ):
        before = rig.revisions()
        result = _past(rig)
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert MOVE_REFUSED in (result.pipeline_error_summary or "")
        assert rolled == [] and rig.revisions() == before
        assert _reactions(rig) == [] and sequences.current(rig.story_id) is None


@UNCERTIFIED
def test_a_triggered_move_refuses_an_uncertified_fall_before_its_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],
    uncertified: Any,
) -> None:
    for rig, sequences, reacting in _oa_rig(
        session_factory, monkeypatch, monk(1), index=uncertified()
    ):
        before = rig.revisions()
        result = _past(rig)
        assert reacting.triggers
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        assert MOVE_REFUSED in (result.pipeline_error_summary or "")
        assert rolled == [] and rig.revisions() == before
        assert sequences.current(rig.story_id) is None
