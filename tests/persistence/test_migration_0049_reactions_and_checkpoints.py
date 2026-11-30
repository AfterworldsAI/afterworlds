"""Migration 0049 (issue #211 M2b, ADR-015b 15b-48 and 15b-50): Reactions
spent in the actor-turn log and the sequence's delivery checkpoint. On
temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
import afterworlds.persistence.orm.rpg  # noqa: F401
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


def test_0049_admits_a_reaction_and_matches_the_orm(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0048")
    _execute(db, _STORY, _row(1, "move", '{"feet": 10}'))
    with pytest.raises(sa.exc.IntegrityError):
        _execute(db, _row(2, "reaction"))  # 0048 knows no Reaction
    command.upgrade(_cfg(db), "0049")
    assert _columns(db, "action_resolution_sequences") == sorted(
        c.name for c in Base.metadata.tables["action_resolution_sequences"].columns
    )
    _execute(db, _row(2, "reaction"))
    for bad in (
        _row(3, "reaction", "{}"),  # a Reaction carries no payload
        _row(3, "react"),  # no such kind
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    assert _execute(db, "SELECT kind FROM rpg_turn_edges ORDER BY sequence") == [
        ("move",),
        ("reaction",),
    ]
    # The older schema can't hold a Reaction: the downgrade refuses.
    with pytest.raises(RuntimeError, match="Reactions spent"):
        command.downgrade(_cfg(db), "0048")
    _execute(db, "DELETE FROM rpg_turn_edges WHERE kind = 'reaction'")
    command.downgrade(_cfg(db), "0048")
    assert "delivered_through" not in _columns(db, "action_resolution_sequences")
    assert _execute(db, "SELECT kind FROM rpg_turn_edges") == [("move",)]
