"""Issue #211 M2b: Reactions spent (ADR-015b 15b-42, 15b-48).

``rpg_turn_edges.kind`` admits ``reaction``: a combatant's Reaction spent
until the start of its next turn, with its subject and no payload, so the
coordination document's ``reactions_spent`` is reconstructable by replay
(CLAUDE.md invariant 11).

The downgrade refuses while a ``reaction`` event exists: the older schema
cannot hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | None = None
depends_on: str | None = None

_OLD_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move')"
)
_NEW_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction')"
)


def upgrade() -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _NEW_KIND)


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'reaction'")
    ).scalar()
    if held:
        raise RuntimeError(
            "Reactions spent are recorded; the 0048 schema cannot hold them, "
            "so this downgrade would lose the audit"
        )
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _OLD_KIND)
