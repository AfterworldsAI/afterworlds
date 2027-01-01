"""Migration 0062 (CRD Issue 15d, #231 M2, OD-M2-1): classed-companion
registration events. On temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy.orm import Session

from tests.persistence.test_migration_0049_reactions_spent import (
    _STORY,
    _cfg,
    _execute,
)


def _event(
    sequence: int, kind: str = "bound", turn: str = "t1", story: str = "s1"
) -> str:
    return (
        "INSERT INTO rpg_companion_events (event_id, story_id, sheet_id,"
        " sequence, kind, turn_id, payload, recorded_at) VALUES"
        f" ('{story}e{sequence}', '{story}', 'c1', {sequence}, '{kind}', '{turn}',"
        " '{}', 'now')"
    )


def test_0062_records_registrations_and_refuses_to_lose_them(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0062")
    _execute(db, _STORY, _event(1))
    for bad in (
        _event(2, kind="joined"),  # only bound and released
        _event(1, kind="released", turn="t2"),  # one sequence number per event
        _event(2, kind="released"),  # one event per sheet per Turn
    ):
        with pytest.raises(sa.exc.IntegrityError):
            _execute(db, bad)
    _execute(db, _event(2, kind="released", turn="t2"))
    with pytest.raises(RuntimeError, match="Companion registrations are recorded"):
        command.downgrade(_cfg(db), "0061")
    _execute(db, "DELETE FROM rpg_companion_events")
    command.downgrade(_cfg(db), "0061")
    assert (
        "rpg_companion_events"
        not in sa.inspect(
            sa.create_engine(f"sqlite:///{db.as_posix()}")
        ).get_table_names()
    )


def test_terminal_disposal_removes_one_storys_events_only(tmp_path: Path) -> None:
    """A disposed story's bind and release go, the release on a Turn outside
    the inventory included; another story's events stay."""
    from afterworlds.operations.disposal import (
        dispose_story_content,
        remaining_story_content,
    )

    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "head")
    _execute(
        db,
        _STORY,
        _STORY.replace("'s1'", "'s2'"),
        _event(1),
        _event(2, kind="released", turn="t2"),
        _event(1, turn="u1", story="s2"),
    )
    engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as s, s.begin():
        counts = dispose_story_content(s, ["s1"], ["t1"])
        assert remaining_story_content(s, ["s1"], ["t1"]) == {}
    engine.dispose()
    assert counts["character_sheets"] == 2
    assert _execute(db, "SELECT event_id, story_id FROM rpg_companion_events") == [
        ("s2e1", "s2")
    ]
