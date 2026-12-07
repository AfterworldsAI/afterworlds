"""Migration 0054 (CRD Issue 15d): a reassessed sunlight finding in the
actor-turn log. On temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
from afterworlds.persistence.orm.base import Base
from tests.persistence.test_migration_0049_reactions_spent import (
    _COLUMNS,
    _STORY,
    _cfg,
    _columns,
    _execute,
    _row,
)


def _reassessed(
    sequence: int, subject: str = "NULL, NULL", payload: str = "'{}'"
) -> str:
    return (
        f"INSERT INTO rpg_turn_edges ({_COLUMNS}) VALUES ('e{sequence}', 's1',"
        f" {sequence}, 't1', 'sunlight', {subject}, 1, 0, 'now', {payload})"
    )


def test_0054_admits_a_reassessment_and_matches_the_orm(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0053")
    _execute(db, _STORY, _row(1, "move", '{"feet": 10}'))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _reassessed(2))  # 0053 knows no reassessment
    command.upgrade(_cfg(db), "0054")
    assert _columns(db, "rpg_turn_edges") == sorted(
        c.name for c in Base.metadata.tables["rpg_turn_edges"].columns
    )
    _execute(db, _reassessed(2))
    for bad in (
        _reassessed(3, payload="NULL"),  # it carries the findings
        _reassessed(3, subject="'creature', 'g1'"),  # and names no single subject
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    # The older schema can't hold it: the downgrade refuses.
    with pytest.raises(RuntimeError, match="Reassessed sunlight"):
        command.downgrade(_cfg(db), "0053")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind = 'sunlight'")
    command.downgrade(_cfg(db), "0053")
    assert _execute(db, "SELECT kind FROM rpg_turn_edges") == [("move",)]
