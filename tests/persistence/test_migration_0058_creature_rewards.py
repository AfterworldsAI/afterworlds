"""Migration 0058 (CRD Issue 15d C16): the creature reward log, one row per
creature, and its terminal disposal. On temporary stores; never a shared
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
from tests.persistence.test_migration_0057_sheet_advancements import _event

_TABLE = "rpg_creature_rewards"


def _reward(creature: str, event: str) -> str:
    return (
        f"INSERT INTO {_TABLE} (creature_id, story_id, event_id, turn_id,"
        " experience_points, evidence, recorded_at) VALUES"
        f" ('{creature}', 's1', '{event}', 't1', 50, '{{}}', 'now')"
    )


def test_0058_creates_the_log_as_the_orm_states_it(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "head")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0058",)]
    assert _columns(db, _TABLE) == sorted(
        c.name for c in Base.metadata.tables[_TABLE].columns
    )
    _execute(
        db,
        _STORY,
        _event(1, "awarded", "'t1'"),
        _event(2, "awarded", "'t2'"),
        _reward("wolf-a", "e1"),
    )
    for bad in (
        _reward("wolf-a", "e2"),  # a creature's defeat pays once
        _reward("wolf-b", "e1"),  # one award pays one creature
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    _execute(db, _reward("wolf-b", "e2"))  # another wolf is its own defeat
    with pytest.raises(RuntimeError, match="Creature rewards are recorded"):
        command.downgrade(_cfg(db), "0057")
    _execute(db, f"DELETE FROM {_TABLE}")
    command.downgrade(_cfg(db), "0057")
    assert _execute(db, "SELECT version_num FROM alembic_version") == [("0057",)]


def test_terminal_disposal_removes_the_creature_rewards(tmp_path: Path) -> None:
    from afterworlds.operations.disposal import (
        dispose_story_content,
        remaining_story_content,
    )

    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "head")
    _execute(db, _STORY, _event(1, "awarded", "'t1'"), _reward("wolf-a", "e1"))
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as s, s.begin():
        dispose_story_content(s, ["s1"], ["t1"])
        assert remaining_story_content(s, ["s1"], ["t1"]) == {}
    engine.dispose()
    assert _execute(db, f"SELECT COUNT(*) FROM {_TABLE}") == [(0,)]  # noqa: S608
