"""CRD Issue 15d: a sheet correction held for the GameMaster, and settled.

Creates ``rpg_sheet_corrections``, append-only and sequenced per story: the
player's confirmed repair that a recorded Hit Point maximum reduction would
leave with no maximum (``held``), and the delivered Turn's settlement of it
with the GameMaster's determination and the Hit Point fields before and after
(``settled``) or, when the story's established facts verify nothing, its
release with the sheet unchanged (``deferred``), so what a correction did is
reconstructable (CLAUDE.md invariant 11). Create-only: no existing row is
read or changed.

The downgrade refuses while an event exists: dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "rpg_sheet_corrections",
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
            "story_id", "sequence", name="uq_rpg_sheet_corrections_sequence"
        ),
        sa.CheckConstraint(
            "kind IN ('held', 'settled', 'deferred')",
            name="ck_rpg_sheet_corrections_kind",
        ),
        sa.CheckConstraint(
            "(kind = 'held') = (turn_id IS NULL)",
            name="ck_rpg_sheet_corrections_turn",
        ),
    )


def downgrade() -> None:
    held = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_sheet_corrections"))
        .scalar()
    )
    if held:
        raise RuntimeError(
            "Sheet corrections are recorded; the 0055 schema cannot hold "
            "them, so this downgrade would lose the audit"
        )
    op.drop_table("rpg_sheet_corrections")
