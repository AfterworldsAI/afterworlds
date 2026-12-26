"""CRD Issue 15d (#231 M1): a contest answered by Burst of Ingenuity, through
real persistence (PR #263 review P1).

A contest's combined resolution rides on the step that completed it: after
the second participant's die and its rerolls, the last Reaction answer on
that die (``steps.SequenceDice.roll_described``). The ledger must recognise
that carrier (``sequence._carriers``) and reproduce both totals with each
participant's post-reroll Reaction bonuses (``sequence._check_contests``).

The contest runs through the real adjudication pass (the S1 contest
authority applied in memory, ``s1_index``, as ``test_burst_contests``; the
orchestrator's bound C27 release states no contest component), and is
persisted by ``ActionResolutionService.record_completed`` into a real
SQLite store, inside the transaction that writes its audit rows. The ledger
is then reloaded from the store and checked as the ready bundle checks it
(``_check_contests(events, _ledger_records(...))``); forged, moved or
duplicated resolutions and takes are refused.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import (
    ActionResolutionEvent,
    MechanicalDecisionEventPayload,
    ReactionCoverage,
    RollEventPayload,
    SubjectRef,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.models import ActionSequenceIntegrityError
from afterworlds.pipeline.rpg.sequence import (
    ActionResolutionService,
    _check_contests,
    _event_from,
    _ledger_records,
)
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from tests.pipeline.orchestrator import test_reaction_choice_turns as turns
from tests.pipeline.rpg.test_burst_of_ingenuity import _sphinx
from tests.pipeline.rpg.test_contests import APE, _contest, _creature, _Dice, _wizard


def _ref(subject: Any) -> SubjectRef:
    kind = "character" if subject.__class__.__name__ == "TurnCharacter" else "creature"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _adjudicated(
    cover: tuple[tuple[Any, Any], ...],
    holders: tuple[Any, ...],
    answers: tuple[str, ...],
) -> tuple[Any, Any, Any, list[str]]:
    """The wizard contests the ape (each die a 10); GameMaster sphinxes
    stated near the rollers *cover* names answer with *answers*. Returns the
    adjudication result, the wizard, the ape and the questions asked."""
    from afterworlds.pipeline.provider._models import ProviderToolCallPart
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )

    wizard, ape = _wizard(), _creature(APE)
    rollers = {"wizard": wizard, "ape": ape}
    proposal = _contest(wizard, ape).model_copy(
        update={
            "auras_in_range": (),
            "reaction_coverage": tuple(
                ReactionCoverage(holder=_ref(h), rollers=(_ref(rollers[r]),))
                for h, r in cover
            )
            or None,
        }
    )
    left, asked = list(answers), []

    class _Deciding(_FakeProvider):  # type: ignore[misc]
        def call(self, request: Any) -> Any:
            result = super().call(request)
            if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
                return result
            asked.append(request.rendered_blocks[-1].text)
            decision = {"question": 0, "decision": left.pop(0), "weapon": None}
            part = ProviderToolCallPart(
                tool_name=DECIDE_REACTION_TOOL_NAME,
                tool_input={"decisions": [{**decision, "basis": "ledger probe"}]},
            )
            return result.model_copy(update={"content_parts": [part]})

    me = SubjectReference(kind="character", subject_id=wizard.subject_id)
    document = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1), next_instance=2
    )
    by_id = {str(s.subject_id): s for s in (wizard, ape, *holders)}
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        template_loader=lambda _story, keys: [
            s for s in holders if s.stored.state.template_record_key in keys
        ],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        _Dice(10, 10),
        provider=_Deciding([proposal.model_dump(mode="json", exclude_none=True)]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    assert not left, left
    return result, wizard, ape, asked


@dataclass(frozen=True)
class _Store:
    """A real story's rows (story, node, sheet, a delivered Turn) that a
    recorded sequence and its audit rows reference."""

    factory: Any
    story_id: UUID
    node_id: UUID
    sheet_id: UUID
    turn_id: UUID


@pytest.fixture()
def store(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    rig, adjudication, _, _ = turns._rig(  # noqa: SLF001
        session_factory, monkeypatch, []
    )
    adjudication.rolls = [{**turns.bursts.CLIMB, "auras_in_range": []}]
    delivered = rig.turn("I climb the crumbling wall.")
    assert (
        delivered.disposition is PipelineDisposition.DELIVERED
    ), delivered.pipeline_error_summary
    assert delivered.turn_id is not None
    yield _Store(
        session_factory,
        rig.story_id,
        rig.node_id,
        rig.sheet.sheet_id,
        delivered.turn_id,
    )
    rig.orch.close()


def _persisted(store: _Store, done: Any) -> Any:
    """*done* recorded by ``record_completed`` in one committed
    transaction; its sequence id."""
    service = ActionResolutionService(
        None, None, None, store.factory, None  # type: ignore[arg-type]
    )
    with store.factory() as s:
        service.record_completed(
            s,
            done,
            story_id=store.story_id,
            session_id=uuid4(),
            node_id=store.node_id,
            character_id=store.sheet_id,
            turn_id=store.turn_id,
        )
        s.commit()
    return done.sequence_id


def _reloaded(store: _Store, sequence_id: Any) -> tuple[Any, ...]:
    from afterworlds.persistence.orm.rpg import ActionResolutionEventORM

    with store.factory() as s:
        return tuple(
            _event_from(e)
            for e in s.execute(
                sa.select(ActionResolutionEventORM)
                .where(ActionResolutionEventORM.sequence_id == str(sequence_id))
                .order_by(ActionResolutionEventORM.event_order)
            ).scalars()
        )


def _audits(store: _Store, sequence_id: Any) -> list[Any]:
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM

    with store.factory() as s:
        return list(s.query(RpgRollAuditORM).filter_by(sequence_id=str(sequence_id)))


def _ready_check(events: tuple[ActionResolutionEvent, ...]) -> None:
    """The ready bundle's check (``ActionResolutionService.ready``)."""
    _check_contests(events, _ledger_records(events, 1))


def _bonuses(row: Any) -> int:
    stated = json.loads(row.modifiers_json)
    return sum(m["value"] for m in stated if m.get("source_kind") == "reaction")


def _verified(
    store: _Store, result: Any, wizard: Any, ape: Any, added: dict[str, int]
) -> tuple[Any, ...]:
    """Persist, reload and check: one carried resolution on the second
    participant's audit row; each side's total its row's, its Reaction
    bonus (*added*: ``"wizard"``/``"ape"``) stated there; the reloaded
    ledger passes the ready bundle's check. Returns the reloaded events."""
    done = result.completed_sequence
    assert done is not None and result.sequence is None
    [record] = [r for r in result.proposals if r.contest_resolution is not None]
    sequence_id = _persisted(store, done)
    rows = _audits(store, sequence_id)
    assert len(rows) == 2
    carried = [r for r in rows if r.contest_resolution_json]
    assert len(carried) == 1
    resolution = json.loads(carried[0].contest_resolution_json)
    assert resolution == record.contest_resolution.model_dump(mode="json")
    first, second = resolution["participants"]
    assert carried[0].step_id == second["step_id"]
    by_step = {r.step_id: r for r in rows}
    for side, (name, who) in ((first, ("wizard", wizard)), (second, ("ape", ape))):
        row = by_step[side["step_id"]]
        assert side["subject"]["subject_id"] == str(who.subject_id)
        assert row.total == side["total"], (row.total, side)
        assert _bonuses(row) == added.get(name, 0), row.modifiers_json
        assert side["total"] == 10 + _modifier(row) + added.get(name, 0)
    events = _reloaded(store, sequence_id)
    _ready_check(events)
    return events


def _modifier(row: Any) -> int:
    stated = json.loads(row.modifiers_json)
    return sum(m["value"] for m in stated if m.get("source_kind") != "reaction")


# ---------------------------------------------------------------------------
# Delivered: record_completed, then the reloaded ledger
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("answer", ["take", "decline"])
def test_a_resister_burst_answer_persists_and_reloads(
    store: _Store, answer: str
) -> None:
    """A sphinx near the ape answers the ape's die, the step completing the
    contest: the resolution rides on that answer, the ape's total includes a
    take's +2, persisted and reloaded."""
    sphinx = _sphinx(spent=0)
    result, wizard, ape, asked = _adjudicated(((sphinx, "ape"),), (sphinx,), (answer,))
    assert len(asked) == 1
    events = _verified(
        store, result, wizard, ape, {"ape": 2 if answer == "take" else 0}
    )
    last = events[-1].payload
    assert isinstance(last, MechanicalDecisionEventPayload)
    assert last.contest_resolution is not None


def test_an_initiator_take_is_reproduced_from_the_reloaded_ledger(
    store: _Store,
) -> None:
    """A sphinx near the wizard takes on the first participant's die; the
    ape's die then completes the contest (no answer on it)."""
    sphinx = _sphinx(spent=0)
    result, wizard, ape, asked = _adjudicated(
        ((sphinx, "wizard"),), (sphinx,), ("take",)
    )
    assert len(asked) == 1
    events = _verified(store, result, wizard, ape, {"wizard": 2})
    assert isinstance(events[-1].payload, RollEventPayload)


@pytest.mark.parametrize(
    ("near", "answers", "expect"),
    [
        ("ape", ("take", "take"), {"ape": 4}),
        ("ape", ("decline", "take"), {"ape": 2}),
        ("split", ("take", "take"), {"wizard": 2, "ape": 2}),
    ],
)
def test_several_holders_on_one_or_both_participants(
    store: _Store, near: str, answers: tuple[str, ...], expect: dict[str, int]
) -> None:
    """Two GameMaster sphinxes: both near the ape (each asked on its die, by
    id), or one near each participant. Every take is reproduced on its own
    side."""
    a, b = sorted((_sphinx(spent=0), _sphinx(spent=0)), key=lambda h: str(h.subject_id))
    cover = ((a, "ape"), (b, "ape")) if near == "ape" else ((a, "wizard"), (b, "ape"))
    result, wizard, ape, asked = _adjudicated(cover, (a, b), answers)
    assert len(asked) == len(answers)
    _verified(store, result, wizard, ape, expect)


# ---------------------------------------------------------------------------
# Reloaded, then forged: still refused
# ---------------------------------------------------------------------------


def _with_payload(event: ActionResolutionEvent, **update: Any) -> ActionResolutionEvent:
    return event.model_copy(update={"payload": event.payload.model_copy(update=update)})


def test_a_reloaded_ledger_refuses_forged_takes_and_carriers(
    store: _Store,
) -> None:
    sphinx = _sphinx(spent=0)
    result, wizard, ape, _ = _adjudicated(((sphinx, "ape"),), (sphinx,), ("take",))
    events = _verified(store, result, wizard, ape, {"ape": 2})
    *head, die, answer = events
    assert isinstance(answer.payload, MechanicalDecisionEventPayload)
    resolution = answer.payload.contest_resolution
    assert resolution is not None

    def recorded(added: int | None) -> ActionResolutionEvent:
        """*answer* whose carried record states the take with *added*, or
        states none (``None``)."""
        provenance = json.loads(answer.mechanical_provenance)
        for entry in provenance["records"]:
            stated = json.loads(entry["record"]["modifiers_json"])
            if added is None:
                stated.pop("reactions")
            else:
                stated["reactions"][0]["added"] = added
            entry["record"]["modifiers_json"] = json.dumps(stated, sort_keys=True)
        return answer.model_copy(
            update={"mechanical_provenance": json.dumps(provenance)}
        )

    forged = {
        "the take flipped to a decline": (
            *head,
            die,
            _with_payload(answer, accepted_decision_option_id="decline"),
        ),
        "the resolution moved onto the die": (
            *head,
            _with_payload(die, contest_resolution=resolution),
            _with_payload(answer, contest_resolution=None),
        ),
        "the resolution duplicated on the die": (
            *head,
            _with_payload(die, contest_resolution=resolution),
            answer,
        ),
        "the answer duplicated": (*head, die, answer, answer),
        "the record's bonus inflated": (*head, die, recorded(5)),
        "the record's take dropped": (*head, die, recorded(None)),
    }
    for name, ledger in forged.items():
        with pytest.raises(ActionSequenceIntegrityError):
            _ready_check(tuple(ledger))
            pytest.fail(f"accepted: {name}")


def test_a_forged_completed_sequence_writes_nothing(store: _Store) -> None:
    """``record_completed`` refuses a run whose answer lost its carried
    resolution before anything is committed: no event, no audit row."""
    from dataclasses import replace

    from afterworlds.persistence.orm.rpg import (
        ActionResolutionEventORM,
        RpgRollAuditORM,
    )

    sphinx = _sphinx(spent=0)
    result, _, _, _ = _adjudicated(((sphinx, "ape"),), (sphinx,), ("take",))
    done = result.completed_sequence
    *steps, last = done.steps
    assert last.decision is not None and last.decision.contest_resolution is not None
    moved = replace(last, decision=replace(last.decision, contest_resolution=None))
    with store.factory() as s:
        before = s.query(RpgRollAuditORM).count()
    with pytest.raises(ActionSequenceIntegrityError):
        _persisted(store, replace(done, steps=(*steps, moved)))
    with store.factory() as s:
        assert s.query(ActionResolutionEventORM).count() == 0
        assert s.query(RpgRollAuditORM).count() == before
