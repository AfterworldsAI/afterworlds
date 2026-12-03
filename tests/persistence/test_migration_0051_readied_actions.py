"""Migration 0051 (issue #211 M2c, ADR-015b 15b-43): readied actions in the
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


def _row(sequence: int, kind: str, payload: str | None = None) -> str:
    body = "NULL" if payload is None else f"'{payload}'"
    return (
        f"INSERT INTO rpg_turn_edges ({_COLUMNS}) VALUES ('e{sequence}', 's1',"
        f" {sequence}, 't1', '{kind}', 'creature', 'g1', 1, 0, 'now', {body})"
    )


def _columns(db: Path, table: str) -> list[str]:
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    names = sorted(c["name"] for c in sa.inspect(engine).get_columns(table))
    engine.dispose()
    return names


_READY = (
    '{"reactor": {"kind": "character", "subject_id": "c1"}, "trigger": '
    '{"kind": "enters", "squares": ["C4"], "by": null}, "response": '
    '{"kind": "close_door", "weapon_item_id": null, "door_id": "d1"}}'
)


def test_0051_admits_a_ready_and_matches_the_orm(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0050")
    _execute(db, _STORY, _row(1, "reaction"))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _row(2, "ready", _READY))  # 0050 knows no Ready
    command.upgrade(_cfg(db), "0051")
    assert _columns(db, "rpg_turn_edges") == sorted(
        c.name for c in Base.metadata.tables["rpg_turn_edges"].columns
    )
    _execute(db, _row(2, "ready", _READY))
    for bad in (
        _row(3, "ready"),  # a Ready carries its trigger and response
        _row(3, "reaction", "{}"),  # a Reaction still carries no payload
        _row(3, "readied", _READY),  # no such kind
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    _execute(db, _row(3, "move", '{"feet": 10}'))
    assert _execute(db, "SELECT kind FROM rpg_turn_edges ORDER BY sequence") == [
        ("reaction",),
        ("ready",),
        ("move",),
    ]
    # The older schema can't hold a Ready: the downgrade refuses.
    with pytest.raises(RuntimeError, match="Readied actions"):
        command.downgrade(_cfg(db), "0050")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind = 'ready'")
    command.downgrade(_cfg(db), "0050")
    assert _execute(db, "SELECT kind FROM rpg_turn_edges ORDER BY sequence") == [
        ("reaction",),
        ("move",),
    ]
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _row(4, "ready", _READY))
