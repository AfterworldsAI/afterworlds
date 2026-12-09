"""Migration 0060 (CRD Issue 15d, #231): a creature's paid defeats keyed by
the creature and its occurrence. On temporary stores; never a shared store."""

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
from tests.persistence.test_migration_0059_xp_settlements import (
    _creature,
    _settlement,
)

_TABLE = "rpg_xp_settlement_creatures"


def test_0060_keeps_a_paid_defeat_and_admits_one_renewal_each(
    tmp_path: Path,
) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0059")
    _execute(db, _STORY, _settlement("x1", "enc-a", "t1"), _creature("wolf", "x1"))
    command.upgrade(_cfg(db), "0060")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0060",)]
    assert _columns(db, _TABLE) == sorted(
        c.name for c in Base.metadata.tables[_TABLE].columns
    )
    # The 0059 row is the creature's first paid defeat, otherwise unchanged.
    assert _execute(
        db, f"SELECT creature_id, settlement_id, occurrence FROM {_TABLE}"  # noqa: S608
    ) == [("wolf", "x1", 0)]
    _execute(db, _settlement("x2", "enc-b", "t2"), _settlement("x3", "enc-c", "t3"))
    for bad in (
        _creature("wolf", "x2", 0),  # the same defeat in another encounter
        _creature("wolf", "x1", 1),  # one creature row per settlement
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    _execute(db, _creature("wolf", "x2", 1))  # a renewed threat, paid once
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _creature("wolf", "x3", 1))
    with pytest.raises(RuntimeError, match="Renewed defeats are recorded"):
        command.downgrade(_cfg(db), "0059")
    _execute(db, f"DELETE FROM {_TABLE} WHERE occurrence = 1")  # noqa: S608
    command.downgrade(_cfg(db), "0059")
    kept = f"SELECT creature_id, settlement_id FROM {_TABLE}"  # noqa: S608
    assert _execute(db, kept) == [("wolf", "x1")]
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _creature("wolf", "x2"))  # 0059's key again
