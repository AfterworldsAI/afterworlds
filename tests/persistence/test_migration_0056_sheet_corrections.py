"""Migration 0056 (CRD Issue 15d): the sheet-correction event log. On
temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
from afterworlds.persistence.orm.base import Base
from tests.persistence.test_migration_0049_reactions_spent import (
    _STORY,
    _cfg,
    _columns,
    _execute,
)

_TABLE = "rpg_sheet_corrections"


def _event(sequence: int, kind: str, turn: str = "NULL") -> str:
    return (
        f"INSERT INTO {_TABLE} (event_id, story_id, sheet_id, sequence, kind,"
        " sheet_revision, turn_id, payload, recorded_at) VALUES"
        f" ('e{sequence}', 's1', 'c1', {sequence}, '{kind}', 1, {turn}, '{{}}', 'now')"
    )


def test_0056_creates_the_log_as_the_orm_states_it(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0056")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0056",)]
    assert _columns(db, _TABLE) == sorted(
        c.name for c in Base.metadata.tables[_TABLE].columns
    )
    _execute(
        db,
        _STORY,
        _event(1, "held"),
        _event(2, "settled", "'t1'"),
        _event(3, "deferred", "'t2'"),
    )
    for bad in (
        _event(4, "died"),  # not an event of a correction
        _event(4, "settled"),  # a settlement is a delivered Turn's
        _event(4, "deferred"),  # and so is a deferral
        _event(4, "held", "'t1'"),  # a hold is not
        _event(2, "held"),  # one event per place in the story's order
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    # The older schema can't hold it: the downgrade refuses.
    with pytest.raises(RuntimeError, match="Sheet corrections are recorded"):
        command.downgrade(_cfg(db), "0055")
    _execute(db, f"DELETE FROM {_TABLE}")
    command.downgrade(_cfg(db), "0055")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0055",)]
