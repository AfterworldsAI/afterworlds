"""Migration 0065 (CRD Issue 15d, #231 M2): the GameMaster's companion sheet
completions, append-only beside registrations and levels. On temporary
stores; never a shared store."""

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

_TABLE = "rpg_companion_completions"


def _completion(event: str, sequence: int, turn: str, revision: int) -> str:
    return (
        f"INSERT INTO {_TABLE} (event_id, story_id, sheet_id, sequence,"
        f" sheet_revision, turn_id, payload, recorded_at) VALUES ('{event}', 's1',"
        f" 'c1', {sequence}, {revision}, '{turn}', '{{}}', 'now')"
    )


def _tables(db: Path) -> set[str]:
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    names = set(sa.inspect(engine).get_table_names())
    engine.dispose()
    return names


def test_0065_creates_the_completion_log_and_matches_the_orm(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0064")
    _execute(
        db,
        _STORY,
        "INSERT INTO rpg_companion_events (event_id, story_id, sheet_id, sequence,"
        " kind, turn_id, payload, recorded_at) VALUES ('b1', 's1', 'c1', 1,"
        " 'bound', 't0', '{}', 'now')",
    )
    assert _TABLE not in _tables(db)
    command.upgrade(_cfg(db), "0065")
    assert _columns(db, _TABLE) == sorted(
        c.name for c in Base.metadata.tables[_TABLE].columns
    )
    _execute(db, _completion("e1", 1, "t1", 0))
    for duplicate in (
        _completion("e2", 1, "t2", 1),  # the story's sequence
        _completion("e2", 2, "t1", 1),  # the same sheet twice in one Turn
        _completion("e2", 2, "t2", 0),  # the same revision again
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, duplicate)
    _execute(db, _completion("e2", 2, "t2", 1))
    # Registrations are untouched: still exactly the one bound event.
    assert _execute(db, "SELECT kind FROM rpg_companion_events") == [("bound",)]
    with pytest.raises(RuntimeError, match="completions are recorded"):
        command.downgrade(_cfg(db), "0064")
    _execute(db, f"DELETE FROM {_TABLE}")
    command.downgrade(_cfg(db), "0064")
    assert _TABLE not in _tables(db)
    assert _execute(db, "SELECT kind FROM rpg_companion_events") == [("bound",)]
