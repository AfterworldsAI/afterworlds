"""CRD Issue 15d (#231 M2, OD-M2-1): classed-companion registration.

Creates ``rpg_companion_events``, append-only and sequenced per story: the
GameMaster's ``bound`` of a classed companion (a character with its own sheet
that the GameMaster runs) and its later ``released``, each written with the
delivered Turn that made it, so a story's companions are reconstructable from
events (CLAUDE.md invariant 11). The open set is the sheets whose latest
event is ``bound``. Create-only: no existing row is read or changed.

The downgrade refuses while an event exists: dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "rpg_companion_events",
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
        sa.Column("turn_id", sa.String(36), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("recorded_at", sa.String(64), nullable=False),
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_companion_events_sequence"
        ),
        sa.UniqueConstraint(
            "turn_id", "sheet_id", name="uq_rpg_companion_events_turn_sheet"
        ),
        sa.CheckConstraint(
            "kind IN ('bound', 'released')", name="ck_rpg_companion_events_kind"
        ),
    )


def downgrade() -> None:
    recorded = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_companion_events"))
        .scalar()
    )
    if recorded:
        raise RuntimeError(
            "Companion registrations are recorded; the 0061 schema cannot hold "
            "them, so this downgrade would lose the audit"
        )
    op.drop_table("rpg_companion_events")
