"""CRD Issue 15d: a sunlight finding reassessed during a fight.

``rpg_turn_edges.kind`` admits ``sunlight``: the findings a later roll's own
determination settled, carried in its payload and naming no single subject
(like ``join``), so the encounter's findings are reconstructable by replay
(CLAUDE.md invariant 11).

The downgrade refuses while a ``sunlight`` event exists: the older schema
cannot hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | None = None
depends_on: str | None = None

_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready', 'attacked', 'join'{})"
)
_SUBJECT = (
    "(kind IN ('start_encounter', 'end_encounter', 'join'{}))"
    " = (subject_kind IS NULL AND subject_id IS NULL)"
)
_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move', 'ready', 'join'{}))"
    " = (payload IS NOT NULL)"
)
_CHECKS = {
    "ck_rpg_turn_edges_kind": _KIND,
    "ck_rpg_turn_edges_subject": _SUBJECT,
    "ck_rpg_turn_edges_payload": _PAYLOAD,
}


def _recreate(sunlight: str) -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        for name in _CHECKS:
            batch.drop_constraint(name, type_="check")
        for name, check in _CHECKS.items():
            batch.create_check_constraint(name, check.format(sunlight))


def upgrade() -> None:
    _recreate(", 'sunlight'")


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'sunlight'")
    ).scalar()
    if held:
        raise RuntimeError(
            "Reassessed sunlight findings are recorded; the 0054 schema "
            "cannot hold them, so this downgrade would lose the audit"
        )
    _recreate("")
