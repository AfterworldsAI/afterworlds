"""CRD Issue 15d (#231 M2, OD-M2-1): the GameMaster's completion of a classed
companion's stored sheet.

Creates ``rpg_companion_completions``, append-only and sequenced per story:
each completion the GameMaster made in a delivered Turn (a base Armor Class,
a missing fixed grant, an open choice), with the Turn, story, sheet and the
revision it was made on, the picks, and each changed field's value before
and after, so the sheet's change is reconstructable (CLAUDE.md invariant
11). Distinct from registrations (``rpg_companion_events``) and levels
(``rpg_sheet_advancements``). Create-only: no existing row is read or
changed.

The downgrade refuses while a completion exists: dropping it would lose the
audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0065"
down_revision: str | None = "0064"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "rpg_companion_completions",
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
        sa.Column("sheet_revision", sa.Integer, nullable=False),
        sa.Column("turn_id", sa.String(36), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("recorded_at", sa.String(64), nullable=False),
        sa.UniqueConstraint(
            "story_id", "sequence", name="uq_rpg_companion_completions_sequence"
        ),
        sa.UniqueConstraint(
            "turn_id", "sheet_id", name="uq_rpg_companion_completions_turn_sheet"
        ),
        sa.UniqueConstraint(
            "sheet_id",
            "sheet_revision",
            name="uq_rpg_companion_completions_revision",
        ),
    )


def downgrade() -> None:
    recorded = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_companion_completions"))
        .scalar()
    )
    if recorded:
        raise RuntimeError(
            "Companion sheet completions are recorded; the 0064 schema cannot "
            "hold them, so this downgrade would lose the audit"
        )
    op.drop_table("rpg_companion_completions")
