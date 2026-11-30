"""Issue #211 M2b: Reactions spent and delivery checkpoints (ADR-015b
15b-42, 15b-48, 15b-50).

* ``rpg_turn_edges.kind`` admits ``reaction``: a combatant's Reaction spent
  until the start of its next turn, with its subject and no payload, so the
  coordination document's ``reactions_spent`` is reconstructable by replay
  (CLAUDE.md invariant 11);
* ``action_resolution_sequences.delivered_through`` is how many of the
  sequence's resolved operations a delivered Turn has already applied: a
  checkpoint applies the effects and audit of the operations past it and
  advances it by compare-and-set with the sequence's revision. Existing rows
  had no checkpoint, so they start at 0 and complete exactly as before.

The downgrade refuses while a ``reaction`` event or a checkpoint exists: the
older schema cannot hold either, and dropping them would lose the audit.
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
    with op.batch_alter_table("action_resolution_sequences") as batch:
        batch.add_column(
            sa.Column(
                "delivered_through",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch.create_check_constraint(
            "ck_action_resolution_sequences_delivered_through",
            "delivered_through >= 0",
        )


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'reaction'")
    ).scalar()
    checkpointed = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM action_resolution_sequences"
            " WHERE delivered_through > 0"
        )
    ).scalar()
    if held or checkpointed:
        raise RuntimeError(
            "Reactions spent or delivery checkpoints are recorded; the 0048 "
            "schema cannot hold them, so this downgrade would lose the audit"
        )
    with op.batch_alter_table("action_resolution_sequences") as batch:
        batch.drop_constraint(
            "ck_action_resolution_sequences_delivered_through", type_="check"
        )
        batch.drop_column("delivered_through")
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _OLD_KIND)
