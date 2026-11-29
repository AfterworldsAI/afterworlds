"""Migration 0048 (issue #211 M2, ADR-015b 15b-48): encounter events in the
actor-turn log. On temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
from afterworlds.persistence.orm.base import Base

_REPO = Path(__file__).resolve().parents[2]
_STORY = (
    "INSERT INTO stories (story_id, title, mode, created_at, updated_at) "
    "VALUES ('s1', 't', 'rpg', 'now', 'now')"
)
_COLUMNS = (
    "edge_id, story_id, sequence, turn_id, kind, subject_kind, subject_id,"
    " turn_instance, coordination_revision, recorded_at, payload"
)


def _cfg(db: Path) -> Config:
    cfg = Config(str(_REPO / "alembic.ini"))
    cfg.set_main_option(
        "script_location", str(_REPO / "src" / "afterworlds" / "migrations" / "content")
    )
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db.as_posix()}")
    return cfg


def _execute(db: Path, *sql: str) -> list[tuple[object, ...]]:
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    rows: list[tuple[object, ...]] = []
    with engine.begin() as conn:
        for statement in sql:
            result = conn.execute(sa.text(statement))
            if result.returns_rows:
                rows.extend(tuple(r) for r in result)
    engine.dispose()
    return rows


def _row(sequence: int, kind: str, subject: str | None, payload: str | None) -> str:
    who = "NULL, NULL" if subject is None else f"'character', '{subject}'"
    body = "NULL" if payload is None else f"'{payload}'"
    return (
        f"INSERT INTO rpg_turn_edges ({_COLUMNS}) VALUES ('e{sequence}', 's1',"
        f" {sequence}, 't1', '{kind}', {who}, 1, 0, 'now', {body})"
    )


def test_0048_matches_the_orm_and_keeps_existing_rows(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0047")
    _execute(
        db,
        _STORY,
        "INSERT INTO rpg_turn_edges (edge_id, story_id, sequence, turn_id, kind,"
        " subject_kind, subject_id, turn_instance, coordination_revision,"
        " recorded_at) VALUES ('e0', 's1', 1, 't1', 'begin', 'character', 'c1',"
        " 1, 0, 'now')",
    )
    command.upgrade(_cfg(db), "0048")
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    columns = sorted(
        c["name"] for c in sa.inspect(engine).get_columns("rpg_turn_edges")
    )
    engine.dispose()
    assert columns == sorted(
        c.name for c in Base.metadata.tables["rpg_turn_edges"].columns
    )
    assert _execute(db, "SELECT kind, payload FROM rpg_turn_edges") == [("begin", None)]
    # An encounter's start has no subject and carries its order.
    _execute(db, _row(2, "start_encounter", None, '{"order": []}'))
    _execute(db, _row(3, "move", "c1", '{"feet": 10}'))
    _execute(db, _row(4, "leave", "c1", None))
    for bad in (
        _row(5, "start_encounter", "c1", "{}"),  # a start names no subject
        _row(5, "move", "c1", None),  # a move carries its distance
        _row(5, "leave", None, None),  # a leave names its combatant
        _row(5, "begin", "c1", "{}"),  # an edge carries no payload
        _row(5, "round", "c1", None),  # no such kind
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    # The older schema can't hold encounter events: the downgrade refuses.
    with pytest.raises(RuntimeError, match="encounter events"):
        command.downgrade(_cfg(db), "0047")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind <> 'begin'")
    command.downgrade(_cfg(db), "0047")
    assert _execute(db, "SELECT kind FROM rpg_turn_edges") == [("begin",)]
    with pytest.raises(sa.exc.IntegrityError):
        _execute(
            db,
            "INSERT INTO rpg_turn_edges (edge_id, story_id, sequence, turn_id,"
            " kind, subject_kind, subject_id, turn_instance,"
            " coordination_revision, recorded_at) VALUES ('e9', 's1', 9, 't1',"
            " 'move', 'character', 'c1', 1, 0, 'now')",
        )
