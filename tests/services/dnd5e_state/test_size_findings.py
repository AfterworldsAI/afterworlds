"""#231 M2 (ADR-015b 15b-56, Owner decision A of 1 January 2027): a map
token's size the GameMaster determined, remembered on the story's
coordination as a ``size`` event, fixed once remembered, in or out of a
fight, and reconstructable by replay."""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import CreatureSize
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SizeFinding,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.persistence.orm.dnd5e_state import RpgTurnEdgeORM
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import (
    EdgeRefused,
    end_encounter,
    remember_sizes,
    start_encounter,
)
from tests.services.dnd5e_state.conftest import NOW, Table, new_story

MAP = uuid4()
GOBLIN = SubjectReference(kind="creature", subject_id=uuid4())


def _found(size: CreatureSize = CreatureSize.MEDIUM, **over: object) -> SizeFinding:
    fields: dict[str, object] = {
        "map_id": MAP,
        "token": "bystander",
        "ref": "story:bystander",
        "size": size,
        "basis": "a burly miller, as the scene described him",
        **over,
    }
    return SizeFinding.model_validate(fields)


def test_a_size_is_remembered_once_and_never_changes() -> None:
    doc, event = remember_sizes(TurnCoordination(), (_found(),))
    assert doc.sizes == (_found(),)
    assert event is not None and event.kind == "size" and event.subject is None
    # The same size again: nothing new, no event.
    again, none = remember_sizes(doc, (_found(),))
    assert again == doc and none is None
    with pytest.raises(EdgeRefused) as refused:
        remember_sizes(doc, (_found(CreatureSize.TINY),))
    # Names no token: it may be one the party can't see.
    assert "bystander" not in str(refused.value)
    # Another map, or the token bound to another ref since, is another finding.
    other, _ = remember_sizes(doc, (_found(map_id=uuid4()), _found(ref="story:x")))
    assert len(other.sizes) == 3


def test_an_empty_document_dumps_as_before_the_field() -> None:
    assert "sizes" not in TurnCoordination().model_dump(mode="json")
    doc, _ = remember_sizes(TurnCoordination(), (_found(),))
    assert doc.model_dump(mode="json")["sizes"][0]["size"] == "medium"
    assert TurnCoordination.model_validate(doc.model_dump(mode="json")) == doc


def test_sizes_outlast_the_fight_and_commit_log_and_replay(table: Table) -> None:
    with table.factory() as session:
        story = new_story(session)
        session.commit()
    with table.factory() as session:
        read = coordination.read(session, story)
    order = (InitiativeEntry(subject=GOBLIN, total=12),)
    doc, started = start_encounter(read.document, order, encounter_id=uuid4())
    doc, remembered = remember_sizes(doc, (_found(),))
    assert remembered is not None
    doc, ended = end_encounter(doc)
    events = (started, remembered, ended)
    with table.factory() as session:
        coordination.commit(session, read, doc, events, turn_id=uuid4(), now=NOW)
        session.commit()
    with table.factory() as session:
        stored = coordination.read(session, story).document
        log = coordination.logged(session, story)
        kinds = session.execute(
            sa.select(RpgTurnEdgeORM.kind, RpgTurnEdgeORM.subject_id)
            .where(RpgTurnEdgeORM.story_id == str(story))
            .order_by(RpgTurnEdgeORM.sequence)
        ).all()
    assert stored.encounter is None and stored.sizes == (_found(),)
    assert kinds == [("start_encounter", None), ("size", None), ("end_encounter", None)]
    assert coordination.replay(log) == stored
