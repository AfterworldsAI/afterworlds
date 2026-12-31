"""Migration 0063 (CRD Issue 15d, #231 M2; contract A-26, A-27): a Turn
credits the hero and each companion once, and a companion's advance names its
Turn. The rebuild keeps every row that references the table, with foreign
keys enforced or not. On temporary stores; never a shared store."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.persistence.test_migration_0049_reactions_spent import (
    _STORY,
    _cfg,
    _execute,
)

_MIGRATION = importlib.import_module(
    "afterworlds.migrations.content.versions.0063_companion_advancements"
)


def _adv(event: str, sheet: str, kind: str, turn: str | None, sequence: int) -> str:
    t = "NULL" if turn is None else f"'{turn}'"
    return (
        "INSERT INTO rpg_sheet_advancements (event_id, story_id, sheet_id,"
        " sequence, kind, sheet_revision, turn_id, payload, recorded_at) VALUES"
        f" ('{event}', 's1', '{sheet}', {sequence}, '{kind}', 1, {t}, '{{}}', 'now')"
    )


_CHILDREN = (
    "INSERT INTO rpg_character_sheet_bases (sheet_id, story_id, character_name,"
    " created_at, updated_at) VALUES ('hero', 's1', 'Ilse', 'now', 'now')",
    "INSERT INTO rpg_creature_rewards (creature_id, story_id, event_id, turn_id,"
    " experience_points, evidence, recorded_at) VALUES ('c1', 's1', 'e1', 't1',"
    " 50, '{}', 'now')",
    "INSERT INTO rpg_xp_settlements (settlement_id, story_id, encounter_id,"
    " turn_id, pool, helpers, share, payload, recorded_at) VALUES ('x1', 's1',"
    " 'enc', 't9', 50, 1, 50, '{}', 'now')",
    "INSERT INTO rpg_xp_shares (share_id, settlement_id, story_id, sheet_id,"
    " creature_id, experience_points, event_id) VALUES ('sh1', 'x1', 's1',"
    " 'hero', NULL, 50, 'e1')",
)


def _counts(db: Path) -> list[tuple[object, ...]]:
    return _execute(
        db,
        "SELECT (SELECT COUNT(*) FROM rpg_sheet_advancements),"
        " (SELECT COUNT(*) FROM rpg_creature_rewards),"
        " (SELECT COUNT(*) FROM rpg_xp_shares)",
    )


def _seeded(db: Path) -> None:
    command.upgrade(_cfg(db), "0062")
    _execute(db, _STORY, _adv("e1", "hero", "awarded", "t1", 1), *_CHILDREN)


def test_0063_keeps_referencing_rows_and_widens_the_turn_rule(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    _seeded(db)
    command.upgrade(_cfg(db), "0063")
    assert _counts(db) == [(1, 1, 1)]
    # The hero and a companion are each credited once in Turn t2, and the
    # companion advanced in it; the player's advance stays turn-free.
    _execute(
        db,
        _adv("e2", "hero", "awarded", "t2", 2),
        _adv("e3", "comp", "awarded", "t2", 3),
        _adv("e4", "comp", "advanced", "t2", 4),
        _adv("e5", "hero", "advanced", None, 5),
    )
    for bad in (
        _adv("e6", "comp", "awarded", "t2", 6),  # twice for one sheet
        _adv("e7", "comp", "awarded", None, 7),  # an award names its Turn
        _adv("e8", "comp", "pending", "t3", 8),  # a request names none
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    with pytest.raises(RuntimeError, match="0062 schema cannot hold"):
        command.downgrade(_cfg(db), "0062")
    _execute(db, "DELETE FROM rpg_sheet_advancements WHERE event_id IN ('e3', 'e4')")
    command.downgrade(_cfg(db), "0062")
    assert _counts(db) == [(3, 1, 1)]
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _adv("e9", "comp", "awarded", "t2", 9))


def test_0063_keeps_cascading_rows_with_foreign_keys_enforced(tmp_path: Path) -> None:
    """The rebuild drops and recreates the referenced table: with foreign
    keys on, a plain rebuild would cascade-delete the creature reward."""
    db = tmp_path / "store.db"
    _seeded(db)
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        conn.commit()
        with conn.begin(), Operations.context(MigrationContext.configure(conn)):
            _MIGRATION.upgrade()
    engine.dispose()
    assert _counts(db) == [(1, 1, 1)]
    [(share_event,)] = _execute(db, "SELECT event_id FROM rpg_xp_shares")
    assert share_event == "e1"
