"""CRD Issue 15d (#231 policy B): encounter Experience Point settlements.

Creates three append-only tables: ``rpg_xp_settlements`` (one per encounter
and per delivered Turn: the pooled printed XP, the helpers it was divided
among and the share), ``rpg_xp_settlement_creatures`` (keyed by creature, so
a defeat pays once) and ``rpg_xp_shares`` (each recipient's share by its
identity: the story's character or a stat-block companion), so every payment
is reconstructable from events (CLAUDE.md invariant 11). Create-only: no
existing row is read or changed.

The downgrade refuses while a settlement exists: dropping it would lose the
audit and let the encounter be paid again.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | None = None
depends_on: str | None = None


def _story() -> sa.Column[str]:
    return sa.Column(
        "story_id",
        sa.String(36),
        sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def upgrade() -> None:
    op.create_table(
        "rpg_xp_settlements",
        sa.Column("settlement_id", sa.String(36), primary_key=True),
        _story(),
        sa.Column("encounter_id", sa.String(36), nullable=False),
        sa.Column("turn_id", sa.String(36), nullable=False, unique=True),
        sa.Column("pool", sa.Integer, nullable=False),
        sa.Column("helpers", sa.Integer, nullable=False),
        sa.Column("share", sa.Integer, nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("recorded_at", sa.String(64), nullable=False),
        sa.UniqueConstraint(
            "story_id", "encounter_id", name="uq_rpg_xp_settlements_encounter"
        ),
    )
    op.create_table(
        "rpg_xp_settlement_creatures",
        sa.Column(
            "creature_id",
            sa.String(36),
            sa.ForeignKey("dnd5e_creatures.creature_id"),
            primary_key=True,
        ),
        sa.Column(
            "settlement_id",
            sa.String(36),
            sa.ForeignKey("rpg_xp_settlements.settlement_id"),
            nullable=False,
            index=True,
        ),
        _story(),
        sa.Column("experience_points", sa.Integer, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
    )
    op.create_table(
        "rpg_xp_shares",
        sa.Column("share_id", sa.String(36), primary_key=True),
        sa.Column(
            "settlement_id",
            sa.String(36),
            sa.ForeignKey("rpg_xp_settlements.settlement_id"),
            nullable=False,
            index=True,
        ),
        _story(),
        sa.Column(
            "sheet_id",
            sa.String(36),
            sa.ForeignKey("rpg_character_sheet_bases.sheet_id"),
            nullable=True,
        ),
        sa.Column(
            "creature_id",
            sa.String(36),
            sa.ForeignKey("dnd5e_creatures.creature_id"),
            nullable=True,
        ),
        sa.Column("experience_points", sa.Integer, nullable=False),
        sa.Column(
            "event_id",
            sa.String(36),
            sa.ForeignKey("rpg_sheet_advancements.event_id"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "(sheet_id IS NULL) != (creature_id IS NULL)",
            name="ck_rpg_xp_shares_one_recipient",
        ),
        sa.CheckConstraint("experience_points >= 0", name="ck_rpg_xp_shares_amount"),
        sa.UniqueConstraint("settlement_id", "sheet_id", name="uq_rpg_xp_shares_sheet"),
        sa.UniqueConstraint(
            "settlement_id", "creature_id", name="uq_rpg_xp_shares_creature"
        ),
    )


def downgrade() -> None:
    recorded = (
        op.get_bind()
        .execute(sa.text("SELECT COUNT(*) FROM rpg_xp_settlements"))
        .scalar()
    )
    if recorded:
        raise RuntimeError(
            "Encounter XP settlements are recorded; the 0058 schema cannot hold "
            "them, so this downgrade would lose the audit"
        )
    op.drop_table("rpg_xp_shares")
    op.drop_table("rpg_xp_settlement_creatures")
    op.drop_table("rpg_xp_settlements")
