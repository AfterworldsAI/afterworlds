"""Migration 0057 (CRD Issue 15d): the award, die request and level-gain
event log, and its terminal disposal. On temporary stores; never a shared
store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy.orm import Session

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
from afterworlds.persistence.orm.base import Base
from tests.persistence.test_migration_0049_reactions_spent import (
    _STORY,
    _cfg,
    _columns,
    _execute,
)

_TABLE = "rpg_sheet_advancements"


def _event(sequence: int, kind: str, turn: str = "NULL") -> str:
    return (
        f"INSERT INTO {_TABLE} (event_id, story_id, sheet_id, sequence, kind,"
        " sheet_revision, turn_id, payload, recorded_at) VALUES"
        f" ('e{sequence}', 's1', 'c1', {sequence}, '{kind}', 1, {turn}, '{{}}', 'now')"
    )


def test_0057_creates_the_log_as_the_orm_states_it(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "head")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0057",)]
    assert _columns(db, _TABLE) == sorted(
        c.name for c in Base.metadata.tables[_TABLE].columns
    )
    _execute(
        db,
        _STORY,
        _event(1, "awarded", "'t1'"),
        _event(2, "pending"),
        _event(3, "advanced"),
        _event(4, "held", "'t4'"),
    )
    for bad in (
        _event(5, "levelled"),  # not an event of advancement
        _event(5, "held"),  # a held creature reward is a delivered Turn's
        _event(5, "held", "'t1'"),  # and shares the Turn's one award
        _event(5, "awarded"),  # an award is a delivered Turn's
        _event(5, "advanced", "'t2'"),  # a level gained is not
        _event(5, "pending", "'t3'"),  # nor a requested Hit Point Die
        _event(5, "awarded", "'t1'"),  # a Turn awards at most once
        _event(3, "advanced"),  # one event per place in the story's order
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    with pytest.raises(RuntimeError, match="Sheet advancements are recorded"):
        command.downgrade(_cfg(db), "0056")
    _execute(db, f"DELETE FROM {_TABLE}")
    command.downgrade(_cfg(db), "0056")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0056",)]


def test_terminal_disposal_removes_the_advancement_log(tmp_path: Path) -> None:
    """A Story's terminal deletion (CRD Issue 22) removes its award, die
    request and level events through the disposal registry, and the
    verification sweep over every story and Turn column finds none left."""
    from afterworlds.operations.disposal import (
        dispose_story_content,
        remaining_story_content,
    )

    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "head")
    _execute(
        db,
        _STORY,
        _event(1, "awarded", "'t1'"),
        _event(2, "pending"),
        _event(3, "advanced"),
    )
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as s, s.begin():
        dispose_story_content(s, ["s1"], ["t1"])
        assert remaining_story_content(s, ["s1"], ["t1"]) == {}
    engine.dispose()
    assert _execute(db, f"SELECT COUNT(*) FROM {_TABLE}") == [(0,)]  # noqa: S608
