"""CRD Issue 15d: a combatant joining a fight already under way.

``rpg_turn_edges.kind`` admits ``join``: the encounter's Initiative order
with newcomers added, carried in its payload and naming no single subject
(like ``start_encounter``), so the coordination document's order is
reconstructable by replay (CLAUDE.md invariant 11).

The downgrade refuses while a ``join`` event exists: the older schema cannot
hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | None = None
depends_on: str | None = None

_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready', 'attacked'{})"
)
_SUBJECT = (
    "(kind IN ('start_encounter', 'end_encounter'{}))"
    " = (subject_kind IS NULL AND subject_id IS NULL)"
)
_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move', 'ready'{}))"
    " = (payload IS NOT NULL)"
)
_CHECKS = {
    "ck_rpg_turn_edges_kind": _KIND,
    "ck_rpg_turn_edges_subject": _SUBJECT,
    "ck_rpg_turn_edges_payload": _PAYLOAD,
}


def _recreate(join: str) -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        for name in _CHECKS:
            batch.drop_constraint(name, type_="check")
        for name, check in _CHECKS.items():
            batch.create_check_constraint(name, check.format(join))


def upgrade() -> None:
    _recreate(", 'join'")


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'join'")
    ).scalar()
    if held:
        raise RuntimeError(
            "Combatants joining an encounter are recorded; the 0052 schema "
            "cannot hold them, so this downgrade would lose the audit"
        )
    _recreate("")
