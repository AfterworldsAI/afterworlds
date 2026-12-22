"""Migration 0061 (CRD Issue 15d, #231 M1): a creature placed in the order
after its creator. On temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

from tests.persistence.test_migration_0049_reactions_spent import (
    _COLUMNS,
    _STORY,
    _cfg,
    _execute,
    _row,
)


def _placed(
    sequence: int, subject: str = "'creature', 'l1'", payload: str = "'{}'"
) -> str:
    return (
        f"INSERT INTO rpg_turn_edges ({_COLUMNS}) VALUES ('e{sequence}', 's1',"
        f" {sequence}, 't1', 'placed_after', {subject}, 1, 0, 'now', {payload})"
    )


def test_0061_admits_a_placement_and_refuses_to_lose_it(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0060")
    _execute(db, _STORY, _row(1, "move", '{"feet": 10}'))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _placed(2))  # 0060 knows no placement
    command.upgrade(_cfg(db), "0061")
    _execute(db, _placed(2))
    for bad in (
        _placed(3, payload="NULL"),  # it names the creator
        _placed(3, subject="NULL, NULL"),  # and the creature placed
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    with pytest.raises(RuntimeError, match="placed after their creators"):
        command.downgrade(_cfg(db), "0060")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind = 'placed_after'")
    command.downgrade(_cfg(db), "0060")
    assert _execute(db, "SELECT kind FROM rpg_turn_edges") == [("move",)]
