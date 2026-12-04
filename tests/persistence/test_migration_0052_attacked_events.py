"""Migration 0052 (issue #211 M2c3, ADR-015b 15b-46): an attack ends the
route its attacker travelled, in the actor-turn log. On temporary stores;
never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
from afterworlds.persistence.orm.base import Base
from tests.persistence.test_migration_0051_readied_actions import (
    _STORY,
    _cfg,
    _columns,
    _execute,
    _row,
)


def test_0052_admits_an_attack_ending_a_route(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0051")
    _execute(db, _STORY, _row(1, "move", '{"feet": 20, "squares": ["A1", "E1"]}'))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _row(2, "attacked"))  # 0051 knows no such event
    command.upgrade(_cfg(db), "0052")
    assert _columns(db, "rpg_turn_edges") == sorted(
        c.name for c in Base.metadata.tables["rpg_turn_edges"].columns
    )
    _execute(db, _row(2, "attacked"))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _row(3, "attacked", "{}"))  # it carries no payload
    assert _execute(db, "SELECT kind FROM rpg_turn_edges ORDER BY sequence") == [
        ("move",),
        ("attacked",),
    ]
    with pytest.raises(RuntimeError, match="route"):
        command.downgrade(_cfg(db), "0051")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind = 'attacked'")
    command.downgrade(_cfg(db), "0051")
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _row(4, "attacked"))
