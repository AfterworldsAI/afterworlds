"""Issue #211 M2b3: delivery checkpoints (ADR-015b 15b-50).

``action_resolution_sequences.delivered_through`` holds the ledger position
(``event_order``) of the last event a delivery checkpoint applied and
audited, so a later checkpoint or the final delivery applies only the events
after it, exactly once. ``0`` when a checkpoint applied operations that drew
no event; null for every sequence before its first checkpoint, which is
every existing row.

The downgrade refuses while any sequence has passed a checkpoint: the older
schema cannot say which of its events were already applied, so its final
delivery would apply and audit them a second time.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    with op.batch_alter_table("action_resolution_sequences") as batch:
        batch.add_column(sa.Column("delivered_through", sa.Integer, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM action_resolution_sequences"
            " WHERE delivered_through IS NOT NULL"
        )
    ).scalar()
    if held:
        raise RuntimeError(
            "a sequence has passed a delivery checkpoint; the 0049 schema cannot "
            "say which of its events were applied, so this downgrade would let "
            "them apply twice"
        )
    with op.batch_alter_table("action_resolution_sequences") as batch:
        batch.drop_column("delivered_through")
