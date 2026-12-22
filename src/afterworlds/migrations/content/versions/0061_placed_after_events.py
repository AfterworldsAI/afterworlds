"""CRD Issue 15d (#231 M1): a creature placed in the order after its creator.

``rpg_turn_edges.kind`` admits ``placed_after``: a creature another made
mid-round (a severed Troll Limb, which "acts immediately after the troll's
turn") placed directly after it, naming the placed creature as its subject
and its creator in its payload, so the order is reconstructable by replay
(CLAUDE.md invariant 11).

The downgrade refuses while a ``placed_after`` event exists: the older schema
cannot hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0061"
down_revision: str | None = "0060"
branch_labels: str | None = None
depends_on: str | None = None

_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready', 'attacked', 'join',"
    " 'sunlight'{})"
)
_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move', 'ready', 'join',"
    " 'sunlight'{})) = (payload IS NOT NULL)"
)
_CHECKS = {
    "ck_rpg_turn_edges_kind": _KIND,
    "ck_rpg_turn_edges_payload": _PAYLOAD,
}


def _recreate(placed: str) -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        for name in _CHECKS:
            batch.drop_constraint(name, type_="check")
        for name, check in _CHECKS.items():
            batch.create_check_constraint(name, check.format(placed))


def upgrade() -> None:
    _recreate(", 'placed_after'")


def downgrade() -> None:
    held = (
        op.get_bind()
        .execute(
            sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'placed_after'")
        )
        .scalar()
    )
    if held:
        raise RuntimeError(
            "Creatures placed after their creators are recorded; the 0060 "
            "schema cannot hold them, so this downgrade would lose the audit"
        )
    _recreate("")
