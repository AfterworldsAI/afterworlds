"""Migration 0064 (CRD Issue 15d, #231 M2): a remembered bystander size in
the actor-turn log. On temporary stores; never a shared store."""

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


def _size(sequence: int, subject: str = "NULL, NULL", payload: str = "'{}'") -> str:
    return (
        f"INSERT INTO rpg_turn_edges ({_COLUMNS}) VALUES ('e{sequence}', 's1',"
        f" {sequence}, 't1', 'size', {subject}, 1, 0, 'now', {payload})"
    )


def test_0064_admits_a_remembered_size_and_matches_the_orm(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0063")
    _execute(db, _STORY, _row(1, "move", '{"feet": 10}'))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _size(2))  # 0063 knows no size
    command.upgrade(_cfg(db), "0064")
    assert _columns(db, "rpg_turn_edges") == sorted(
        c.name for c in Base.metadata.tables["rpg_turn_edges"].columns
    )
    _execute(db, _size(2))
    for bad in (
        _size(3, payload="NULL"),  # it carries the sizes
        _size(3, subject="'creature', 'g1'"),  # and names no single subject
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    # Every kind the ORM admits is still admitted (placed_after included).
    _execute(db, _row(4, "placed_after", '{"creator": {}}'))
    with pytest.raises(RuntimeError, match="Remembered bystander sizes"):
        command.downgrade(_cfg(db), "0063")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind = 'size'")
    command.downgrade(_cfg(db), "0063")
    kinds = "SELECT kind FROM rpg_turn_edges ORDER BY sequence"
    assert _execute(db, kinds) == [("move",), ("placed_after",)]
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _size(5))
