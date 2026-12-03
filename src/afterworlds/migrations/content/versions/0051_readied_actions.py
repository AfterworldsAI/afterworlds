"""Issue #211 M2c: readied actions (ADR-015b 15b-43, 15b-48).

``rpg_turn_edges.kind`` admits ``ready``: a combatant readies an action on
its own turn, with its trigger and response as the payload, so the
coordination document's ``readied`` is reconstructable by replay (CLAUDE.md
invariant 11). A ``ready`` event always carries its payload.

The downgrade refuses while a ``ready`` event exists: the older schema
cannot hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | None = None
depends_on: str | None = None

_OLD_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction')"
)
_NEW_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready')"
)
_OLD_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move')) = (payload IS NOT NULL)"
)
_NEW_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move', 'ready'))"
    " = (payload IS NOT NULL)"
)


def upgrade() -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.drop_constraint("ck_rpg_turn_edges_payload", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _NEW_KIND)
        batch.create_check_constraint("ck_rpg_turn_edges_payload", _NEW_PAYLOAD)


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'ready'")
    ).scalar()
    if held:
        raise RuntimeError(
            "Readied actions are recorded; the 0050 schema cannot hold them, "
            "so this downgrade would lose the audit"
        )
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.drop_constraint("ck_rpg_turn_edges_payload", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _OLD_KIND)
        batch.create_check_constraint("ck_rpg_turn_edges_payload", _OLD_PAYLOAD)
