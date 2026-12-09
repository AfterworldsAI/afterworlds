"""Migration 0059 (CRD Issue 15d, #231 policy B): encounter XP settlements,
their creatures and shares, and their terminal disposal. On temporary
stores; never a shared store."""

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

_TABLES = ("rpg_xp_settlements", "rpg_xp_settlement_creatures", "rpg_xp_shares")


def _settlement(sid: str, encounter: str, turn: str) -> str:
    return (
        "INSERT INTO rpg_xp_settlements (settlement_id, story_id, encounter_id,"
        " turn_id, pool, helpers, share, payload, recorded_at) VALUES"
        f" ('{sid}', 's1', '{encounter}', '{turn}', 100, 3, 33, '{{}}', 'now')"
    )


def _creature(creature: str, sid: str, occurrence: int | None = None) -> str:
    """At 0059 (*occurrence* ``None``) or at 0060 and later."""
    column, value = (
        ("", "") if occurrence is None else (", occurrence", f", {occurrence}")
    )
    return (
        "INSERT INTO rpg_xp_settlement_creatures (creature_id, settlement_id,"
        f" story_id, experience_points, evidence{column}) VALUES ('{creature}',"
        f" '{sid}', 's1', 50, '{{}}'{value})"
    )


def _share(share: str, sheet: str, creature: str, xp: int = 33) -> str:
    return (
        "INSERT INTO rpg_xp_shares (share_id, settlement_id, story_id, sheet_id,"
        f" creature_id, experience_points, event_id) VALUES ('{share}', 'x1',"
        f" 's1', {sheet}, {creature}, {xp}, NULL)"
    )


def test_0059_creates_the_tables_as_the_orm_states_them(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0059")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0059",)]
    for table in _TABLES:
        assert _columns(db, table) == sorted(
            c.name
            for c in Base.metadata.tables[table].columns
            if c.name != "occurrence"  # added by 0060
        )
    _execute(
        db,
        _STORY,
        _settlement("x1", "enc-a", "t1"),
        _creature("wolf-a", "x1"),
        _share("h1", "'sheet'", "NULL"),
        _share("h2", "NULL", "'guard'"),
    )
    for bad in (
        _settlement("x2", "enc-a", "t2"),  # an encounter settles once
        _settlement("x2", "enc-b", "t1"),  # a Turn settles once
        _creature("wolf-a", "x1"),  # a defeat pays once
        _share("h3", "'sheet'", "NULL"),  # one share per recipient
        _share("h3", "NULL", "'guard'"),
        _share("h3", "NULL", "NULL"),  # exactly one recipient
        _share("h3", "'sheet2'", "'mastiff'"),
        _share("h3", "NULL", "'mastiff'", -1),  # never negative
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    _execute(db, _share("h3", "NULL", "'mastiff'", 0))  # a share may round to 0
    with pytest.raises(RuntimeError, match="settlements are recorded"):
        command.downgrade(_cfg(db), "0058")
    for table in _TABLES:
        _execute(db, f"DELETE FROM {table}")  # noqa: S608
    command.downgrade(_cfg(db), "0058")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0058",)]


def test_terminal_disposal_removes_the_settlements(tmp_path: Path) -> None:
    from afterworlds.operations.disposal import (
        dispose_story_content,
        remaining_story_content,
    )

    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "head")
    _execute(
        db,
        _STORY,
        _settlement("x1", "enc-a", "t1"),
        _creature("wolf-a", "x1", 0),
        _share("h1", "NULL", "'guard'"),
    )
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as s, s.begin():
        dispose_story_content(s, ["s1"], ["t1"])
        assert remaining_story_content(s, ["s1"], ["t1"]) == {}
    engine.dispose()
    for table in _TABLES:
        assert _execute(db, f"SELECT COUNT(*) FROM {table}") == [(0,)]  # noqa: S608
