"""Migration 0050 (issue #211 M2b3, ADR-015b 15b-50): a sequence's delivery
checkpoint mark. On temporary stores; never a shared store."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command

import afterworlds.persistence.orm.rpg  # noqa: F401
from afterworlds.persistence.orm.base import Base
from tests.persistence.test_migration_0049_reactions_spent import (
    _cfg,
    _columns,
    _execute,
)

_SEQUENCE = (
    "INSERT INTO action_resolution_sequences (sequence_id, story_id, session_id,"
    " node_id, character_id, originating_turn_id, status,"
    " current_interaction_kind, plan_json, reads_json, records_json,"
    " unattached_json, resolved_steps_json, projected_state_json,"
    " provisional_effects_json, revision, created_at, updated_at) VALUES"
    " ('q1', 's1', 'ss1', 'n1', 'c1', 't1', 'active', 'decision', '{}', '{}',"
    " '[]', '[]', '[]', '{}', '[]', 1, 'now', 'now')"
)


def test_0050_adds_the_mark_and_matches_the_orm(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0049")
    _execute(db, _SEQUENCE)
    command.upgrade(_cfg(db), "0050")
    assert _columns(db, "action_resolution_sequences") == sorted(
        c.name for c in Base.metadata.tables["action_resolution_sequences"].columns
    )
    # An existing sequence has passed no checkpoint.
    assert _execute(
        db, "SELECT delivered_through FROM action_resolution_sequences"
    ) == [(None,)]


def test_0050_downgrades_while_no_checkpoint_was_passed(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0050")
    _execute(db, _SEQUENCE)
    command.downgrade(_cfg(db), "0049")
    assert "delivered_through" not in _columns(db, "action_resolution_sequences")
    assert _execute(db, "SELECT sequence_id FROM action_resolution_sequences") == [
        ("q1",)
    ]


def test_0050_refuses_to_downgrade_past_a_checkpoint(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    command.upgrade(_cfg(db), "0050")
    _execute(db, _SEQUENCE)
    _execute(db, "UPDATE action_resolution_sequences SET delivered_through = 2")
    with pytest.raises(RuntimeError, match="checkpoint"):
        command.downgrade(_cfg(db), "0049")
    assert "delivered_through" in _columns(db, "action_resolution_sequences")
