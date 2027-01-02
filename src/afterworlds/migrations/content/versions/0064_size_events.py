"""CRD Issue 15d (#231 M2, ADR-015b 15b-56): a remembered bystander size.

``rpg_turn_edges.kind`` admits ``size``: the map tokens' sizes the GameMaster
privately determined for a turn's end in a shared space (Owner decision A,
1 January 2027), carried in its payload and naming no single subject (like
``sunlight``), so the coordination's remembered sizes are reconstructable by
replay (CLAUDE.md invariant 11).

The downgrade refuses while a ``size`` event exists: the older schema cannot
hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0064"
down_revision: str | None = "0063"
branch_labels: str | None = None
depends_on: str | None = None

_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready', 'attacked', 'join',"
    " 'sunlight', 'placed_after'{})"
)
_SUBJECT = (
    "(kind IN ('start_encounter', 'end_encounter', 'join', 'sunlight'{}))"
    " = (subject_kind IS NULL AND subject_id IS NULL)"
)
_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move', 'ready', 'join',"
    " 'sunlight', 'placed_after'{})) = (payload IS NOT NULL)"
)
_CHECKS = {
    "ck_rpg_turn_edges_kind": _KIND,
    "ck_rpg_turn_edges_subject": _SUBJECT,
    "ck_rpg_turn_edges_payload": _PAYLOAD,
}


def _recreate(size: str) -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        for name in _CHECKS:
            batch.drop_constraint(name, type_="check")
        for name, check in _CHECKS.items():
            batch.create_check_constraint(name, check.format(size))


def upgrade() -> None:
    _recreate(", 'size'")


def downgrade() -> None:
    held = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'size'"))
        .scalar()
    )
    if held:
        raise RuntimeError(
            "Remembered bystander sizes are recorded; the 0063 schema cannot "
            "hold them, so this downgrade would lose the audit"
        )
    _recreate("")
