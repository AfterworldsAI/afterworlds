"""CRD Issue 15d (C16): creature rewards paid.

Creates ``rpg_creature_rewards``, append-only and keyed by the creature: the
printed Experience Points paid for a creature's proven defeat, written with
the ``awarded`` event of the delivered Turn that paid it (one per creature,
so a defeat pays once), with the delivered record that proved it, so every
payment is reconstructable from events (CLAUDE.md invariant 11).
Create-only: no existing row is read or changed.

The downgrade refuses while a reward exists: dropping it would lose the audit
and let the defeat be paid again.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "rpg_creature_rewards",
        sa.Column("creature_id", sa.String(36), primary_key=True),
        sa.Column(
            "story_id",
            sa.String(36),
            sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "event_id",
            sa.String(36),
            sa.ForeignKey("rpg_sheet_advancements.event_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("turn_id", sa.String(36), nullable=False),
        sa.Column("experience_points", sa.Integer, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
        sa.Column("recorded_at", sa.String(64), nullable=False),
    )


def downgrade() -> None:
    recorded = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_creature_rewards"))
        .scalar()
    )
    if recorded:
        raise RuntimeError(
            "Creature rewards are recorded; the 0057 schema cannot hold them, "
            "so this downgrade would lose the audit"
        )
    op.drop_table("rpg_creature_rewards")
