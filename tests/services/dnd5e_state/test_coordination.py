"""CRD Issue 15c — actor-turn coordination (contract G1): legal transitions,
once-only edges by compare-and-swap, and an edge log the document can be
rebuilt from."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import EdgeRefused, apply_edge
from afterworlds.services.dnd5e_state.errors import StaleRevisionError
from tests.services.dnd5e_state.conftest import NOW, Table, new_story

A = SubjectReference(kind="character", subject_id=uuid4())
B = SubjectReference(kind="creature", subject_id=uuid4())


def test_begin_opens_the_next_instance_and_end_closes_it() -> None:
    doc, begun = apply_edge(TurnCoordination(), "begin", A, begun_this_turn=False)
    assert doc.active == ActiveTurn(subject=A, instance=1)
    assert (begun.instance, doc.next_instance) == (1, 2)
    doc, ended = apply_edge(doc, "end", A, begun_this_turn=True)
    assert doc.active is None and ended.instance == 1


@pytest.mark.parametrize(
    ("document", "kind", "subject", "begun"),
    [
        # A turn is still active.
        (TurnCoordination(active=ActiveTurn(subject=A, instance=1)), "begin", B, False),
        # The named subject's turn is not the active one.
        (TurnCoordination(active=ActiveTurn(subject=A, instance=1)), "end", B, False),
        (TurnCoordination(), "end", A, False),
        # One delivered Turn begins at most one actor turn.
        (TurnCoordination(), "begin", B, True),
        # A cast member takes no turns; no other edge kind exists.
        (
            TurnCoordination(),
            "begin",
            SubjectReference(kind="cast_member", subject_id=uuid4()),
            False,
        ),
        (TurnCoordination(), "round", A, False),
    ],
)
def test_an_illegal_transition_refuses(
    document: TurnCoordination, kind: str, subject: SubjectReference, begun: bool
) -> None:
    with pytest.raises(EdgeRefused):
        apply_edge(document, kind, subject, begun_this_turn=begun)


def _commit(table: Table, story, read, after, *edges) -> int:  # type: ignore[no-untyped-def]
    with table.factory() as session:
        revision = coordination.commit(
            session, read, after, edges, turn_id=uuid4(), now=NOW
        )
        session.commit()
        return revision


def test_edges_commit_once_and_the_log_rebuilds_the_document(table: Table) -> None:
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    assert read.revision == 0
    doc, begin_a = apply_edge(read.document, "begin", A, begun_this_turn=False)
    doc, end_a = apply_edge(doc, "end", A, begun_this_turn=True)
    assert _commit(table, story, read, doc, begin_a, end_a) == 1

    # A turn that read revision 0 cannot commit over revision 1.
    stale_doc, stale_edge = apply_edge(read.document, "begin", B, begun_this_turn=False)
    with pytest.raises(StaleRevisionError):
        _commit(table, story, read, stale_doc, stale_edge)

    with table.factory() as session:
        current = coordination.read(session, story)
    doc, begin_b = apply_edge(current.document, "begin", B, begun_this_turn=False)
    assert _commit(table, story, current, doc, begin_b) == 2
    with pytest.raises(StaleRevisionError):
        _commit(table, story, current, doc, begin_b)

    with table.factory() as session:
        rows = session.execute(
            sa.select(RpgTurnEdgeORM)
            .where(RpgTurnEdgeORM.story_id == str(story))
            .order_by(RpgTurnEdgeORM.sequence)
        ).scalars()
        log = [(r.sequence, r.kind, r.subject_id, r.turn_instance) for r in rows]
        stored = coordination.read(session, story).document
    assert log == [
        (1, "begin", str(A.subject_id), 1),
        (2, "end", str(A.subject_id), 1),
        (3, "begin", str(B.subject_id), 2),
    ]
    rebuilt = TurnCoordination()
    for _, kind, subject_id, _ in log:
        subject = A if subject_id == str(A.subject_id) else B
        rebuilt, _edge = apply_edge(rebuilt, kind, subject, begun_this_turn=False)
    assert rebuilt == stored


def test_a_once_per_turn_use_needs_the_subjects_turn_and_a_new_turn_clears_it(
    table: Table,
) -> None:
    from afterworlds.services.dnd5e_state.coordination import take_use

    key = "equipment.weapons.cleave/cleave"
    with pytest.raises(EdgeRefused):
        take_use(TurnCoordination(), A, key)
    doc, _ = apply_edge(TurnCoordination(), "begin", A, begun_this_turn=False)
    used = take_use(doc, A, key)
    with pytest.raises(EdgeRefused):
        take_use(used, A, key)
    with pytest.raises(EdgeRefused):
        take_use(doc, B, key)
    ended, _ = apply_edge(used, "end", A, begun_this_turn=False)
    renewed, _ = apply_edge(ended, "begin", A, begun_this_turn=False)
    assert renewed.uses == () and take_use(renewed, A, key).uses

    # A use alone changes the document, so it commits.
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    doc, begin = apply_edge(read.document, "begin", A, begun_this_turn=False)
    assert _commit(table, story, read, doc, begin) == 1
    with table.factory() as session:
        current = coordination.read(session, story)
    assert _commit(table, story, current, take_use(current.document, A, key)) == 2


# ---------------------------------------------------------------------------
# Delivery read set: uses are logged events, read-only coordination reads and
# holdings are rechecked at commit (codex-c7-delivery-review)
# ---------------------------------------------------------------------------


def _log(table: Table, story: Any) -> list[tuple[str, coordination.AppliedEdge]]:
    with table.factory() as session:
        return coordination.logged(session, story)


def test_a_use_only_delivery_is_logged_and_the_log_replays_it(table: Table) -> None:
    key = "equipment.weapons.cleave/cleave"
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    doc, begin = apply_edge(read.document, "begin", A, begun_this_turn=False)
    _commit(table, story, read, doc, begin)
    with table.factory() as session:
        current = coordination.read(session, story)
    used, event = coordination.use_event(current.document, A, key)
    assert event == coordination.AppliedEdge("use", A, 1, key)
    _commit(table, story, current, used, event)
    with table.factory() as session:
        stored = coordination.read(session, story).document
    assert stored.uses and coordination.replay(_log(table, story)) == stored


def test_a_read_only_coordination_snapshot_is_rechecked_at_commit(
    table: Table,
) -> None:
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        stale = coordination.read(session, story)  # absent: revision 0
    doc, begin = apply_edge(stale.document, "begin", A, begun_this_turn=False)
    _commit(table, story, stale, doc, begin)  # a concurrent delivery
    # A turn that only read the (then absent) coordination writes nothing,
    # yet cannot commit timing computed from it.
    with pytest.raises(StaleRevisionError):
        _commit(table, story, stale, stale.document)
    with table.factory() as session:
        current = coordination.read(session, story)
    assert _commit(table, story, current, current.document) == current.revision


def test_a_holdings_change_after_the_read_refuses_the_commit(
    table: Table, srd_content: Any
) -> None:
    from afterworlds.services.dnd5e_state import holdings
    from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind
    from afterworlds.services.dnd5e_state.turn import require_holdings_unchanged
    from tests.services.dnd5e_state.test_holdings import _bound, _setup

    _, sheet = _setup(table)
    index = _bound(table, sheet, srd_content)
    holder = Holder(HolderKind.CHARACTER, sheet)
    with table.factory() as s, s.begin():
        club = holdings.create_item(
            s, index, holder, "equipment.weapons.club", equipped=True, now=NOW
        )
    with table.factory() as s:
        snapshot = holdings.items_held_by(s, holder)
        require_holdings_unchanged(s, holder, snapshot)  # unchanged: passes
    with table.factory() as s, s.begin():  # unequipped: its revision moves
        holdings.update_item_use(
            s,
            club.item_id,
            expected_revision=club.revision,
            equipped=False,
            attuned=False,
            charges_remaining=None,
            now=NOW,
        )
    with table.factory() as s, pytest.raises(StaleRevisionError):
        require_holdings_unchanged(s, holder, snapshot)
    with table.factory() as s:
        current = holdings.items_held_by(s, holder)
    with table.factory() as s, s.begin():  # an item gained
        holdings.create_item(s, index, holder, "equipment.weapons.dagger", now=NOW)
    with table.factory() as s, pytest.raises(StaleRevisionError):
        require_holdings_unchanged(s, holder, current)


# -- #231 M1: a per-turn Reaction (the Marilith's Reactive) delivered --------

M = SubjectReference(kind="creature", subject_id=uuid4())


def _reacting_story(table: Table, *, earlier: bool) -> UUID:
    """M (20) readies on its turn; in B's (15) it takes a different Reaction
    when *earlier*; then A's (10) turn begins. One delivered Turn per actor
    turn, committed and logged."""
    from afterworlds.models.dnd5e_state import (
        InitiativeEntry,
        ReadiedAction,
        ReadyResponse,
        ReadyTrigger,
    )

    with table.factory() as session:
        story = new_story(session)
        session.commit()
    order = tuple(
        InitiativeEntry(subject=s, total=t) for s, t in ((M, 20), (B, 15), (A, 10))
    )
    held = ReadiedAction(
        reactor=M,
        trigger=ReadyTrigger(squares=("F8",)),
        response=ReadyResponse(kind="attack", entry="Pact Blade"),
    )
    doc, start = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, begin_m = apply_edge(doc, "begin", M, begun_this_turn=False)
    doc, readied = coordination.ready(doc, held)
    doc, end_m = apply_edge(doc, "end", M, begun_this_turn=True)
    turns: list[tuple[TurnCoordination, tuple[Any, ...]]] = [
        (doc, (start, begin_m, readied, end_m))
    ]
    doc, begin_b = apply_edge(doc, "begin", B, begun_this_turn=False)
    edges: tuple[Any, ...] = (begin_b,)
    if earlier:
        doc, spent = coordination.react(doc, M, every_turn=True)
        edges += spent
    doc, end_b = apply_edge(doc, "end", B, begun_this_turn=True)
    turns.append((doc, (*edges, end_b)))
    doc, begin_a = apply_edge(doc, "begin", A, begun_this_turn=False)
    turns.append((doc, (begin_a,)))
    for after, logged in turns:
        with table.factory() as session:
            read = coordination.read(session, story)
        _commit(table, story, read, after, *logged)
    return story


def _deliver(table: Table, story: UUID, record: Any) -> TurnCoordination:
    from types import SimpleNamespace

    from afterworlds.pipeline.orchestrator.service import OrchestratorService

    with table.factory() as session:
        narrated = SimpleNamespace(
            coordination=coordination.read(session, story), proposals=[record]
        )
        OrchestratorService._commit_turn_edges(  # noqa: SLF001
            session, narrated, uuid4(), A.subject_id  # type: ignore[arg-type]
        )
        session.commit()
    with table.factory() as session:
        stored = coordination.read(session, story).document
        assert coordination.replay(coordination.logged(session, story)) == stored
    return stored


def _record(trigger_id: str, *, every_turn: bool) -> Any:
    from afterworlds.models.enums import RollVisibility
    from afterworlds.models.rpg import (
        ReactionRef,
        ResolvedAdjudicationRecord,
        SubjectRef,
    )

    reactor = SubjectRef(kind="creature", subject_id=M.subject_id)
    return ResolvedAdjudicationRecord(
        check_label="Pact Blade",
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json="{}",
        total=0,
        outcome="undetermined",
        sheet_effects=(),
        source="ai",
        gm_cheating_at_roll=False,
        reaction=ReactionRef(trigger_id=trigger_id, reactor=reactor, taken=True),
        reactions_every_turn=(reactor,) if every_turn else (),
    )


READY_FIRES = "ready:goblin:2:F8"
OPPORTUNITY = "opportunity_attack:goblin:2:F8"


def test_a_delivered_renewal_fires_a_kept_ready_once_and_replays(
    table: Table,
) -> None:
    story = _reacting_story(table, earlier=True)
    with table.factory() as session:
        before = coordination.read(session, story).document
    assert before.encounter is not None and before.encounter.readied  # kept
    stored = _deliver(table, story, _record(READY_FIRES, every_turn=True))
    assert stored.encounter is not None and not stored.encounter.readied
    [spent] = stored.encounter.reactions_spent
    # Renewed in turn 3; no Ready kept past it, so no marker.
    assert spent.subject == M and spent.taken_in_turn == 3 and not spent.every_turn
    with table.factory() as session:
        [*_, last] = coordination.logged(session, story)
    assert (last[1].kind, last[1].payload) == ("reaction", None)  # stored form
    # The same take delivered again in the same turn spends nothing twice.
    with pytest.raises(EdgeRefused):
        _deliver(table, story, _record(OPPORTUNITY, every_turn=True))


def test_a_delivered_per_turn_reaction_keeps_the_ready(table: Table) -> None:
    story = _reacting_story(table, earlier=False)
    stored = _deliver(table, story, _record(OPPORTUNITY, every_turn=True))
    assert stored.encounter is not None and stored.encounter.readied
    with table.factory() as session:
        *_, (_, taken), (_, kept) = coordination.logged(session, story)
    assert (taken.kind, kept.kind, kept.subject) == ("reaction", "ready", M)


def test_a_record_without_the_allowance_delivers_as_it_always_did(
    table: Table,
) -> None:
    """A record from before the field (or an untyped holder, all of C26): an
    ordinary take, which ends the Ready and logs no payload; and a renewal
    it can't make refuses."""
    story = _reacting_story(table, earlier=False)
    stored = _deliver(table, story, _record(OPPORTUNITY, every_turn=False))
    assert stored.encounter is not None and not stored.encounter.readied
    with table.factory() as session:
        [*_, last] = coordination.logged(session, story)
    assert last[1].payload is None
    renewing = _reacting_story(table, earlier=True)
    with pytest.raises(EdgeRefused):
        _deliver(table, renewing, _record(OPPORTUNITY, every_turn=False))
