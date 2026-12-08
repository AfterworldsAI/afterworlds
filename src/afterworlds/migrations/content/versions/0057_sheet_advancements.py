"""CRD Issue 15d: Experience Points awarded and levels gained.

Creates ``rpg_sheet_advancements``, append-only and sequenced per story: the
GameMaster's award of Experience Points, written with the delivered Turn that
made it (``awarded``, one per Turn at most), a creature reward the
GameMaster claimed in a Turn and the engine holds unwritten (``held``, the
creatures named, one per Turn and none claimed twice), the player's committed request
to roll their own Hit Point Die for the next level (``pending``, under
``player_rolls``), and the player's confirmed gain of a level (``advanced``),
each with the sheet revision it was made against and what it changed, so a
character's advancement is reconstructable from events (CLAUDE.md invariant
11). Create-only: no existing row is read or changed.

The downgrade refuses while an event exists: dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "rpg_sheet_advancements",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column(
            "story_id",
            sa.String(36),
            sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("sheet_id", sa.String(36), nullable=False),
        sa.Column("sequence", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("sheet_revision", sa.Integer, nullable=False),
        sa.Column("turn_id", sa.String(36), nullable=True),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("recorded_at", sa.String(64), nullable=False),
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_sheet_advancements_sequence"
        ),
        sa.UniqueConstraint("turn_id", name="uq_rpg_sheet_advancements_turn"),
        sa.CheckConstraint(
            "kind IN ('awarded', 'held', 'pending', 'advanced')",
            name="ck_rpg_sheet_advancements_kind",
        ),
        sa.CheckConstraint(
            "(kind IN ('awarded', 'held')) = (turn_id IS NOT NULL)",
            name="ck_rpg_sheet_advancements_turn",
        ),
    )


def downgrade() -> None:
    recorded = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_sheet_advancements"))
        .scalar()
    )
    if recorded:
        raise RuntimeError(
            "Sheet advancements are recorded; the 0056 schema cannot hold "
            "them, so this downgrade would lose the audit"
        )
    op.drop_table("rpg_sheet_advancements")
