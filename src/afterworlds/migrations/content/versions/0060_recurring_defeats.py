"""CRD Issue 15d (#231): a creature's defeats paid once each, not once ever.

``rpg_xp_settlement_creatures`` was keyed by the creature alone, so a creature
defeated without being killed could never be paid again, even as a threat the
GameMaster renewed in a later encounter. It is now keyed by the creature and
its ``occurrence`` (0 for its first paid defeat, one more for each renewal),
and holds one row per settlement and creature. Existing rows become
occurrence 0, unchanged otherwise.

The table is rebuilt (renamed, created, copied, dropped) because SQLite cannot
alter a primary key in place. The downgrade refuses while a renewal is
recorded: the 0059 key cannot hold two defeats of one creature.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | None = None
depends_on: str | None = None

_TABLE = "rpg_xp_settlement_creatures"
_OLD = f"{_TABLE}_old"
_COLUMNS = "creature_id, settlement_id, story_id, experience_points, evidence"


def _rebuild(occurrence: bool) -> None:
    op.rename_table(_TABLE, _OLD)
    # Index names are not renamed with their table; free them for the new one.
    op.drop_index(f"ix_{_TABLE}_settlement_id", table_name=_OLD)
    op.drop_index(f"ix_{_TABLE}_story_id", table_name=_OLD)
    keyed: list[sa.Column[int]] = (
        [sa.Column("occurrence", sa.Integer, primary_key=True)] if occurrence else []
    )
    op.create_table(
        _TABLE,
        sa.Column(
            "creature_id",
            sa.String(36),
            sa.ForeignKey("dnd5e_creatures.creature_id"),
            primary_key=True,
        ),
        *keyed,
        sa.Column(
            "settlement_id",
            sa.String(36),
            sa.ForeignKey("rpg_xp_settlements.settlement_id"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "story_id",
            sa.String(36),
            sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("experience_points", sa.Integer, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
        *(
            [
                sa.UniqueConstraint(
                    "settlement_id",
                    "creature_id",
                    name="uq_rpg_xp_settlement_creatures_one",
                )
            ]
            if occurrence
            else []
        ),
    )
    op.execute(
        f"INSERT INTO {_TABLE} ({_COLUMNS}{', occurrence' if occurrence else ''})"  # noqa: S608
        f" SELECT {_COLUMNS}{', 0' if occurrence else ''} FROM {_OLD}"
    )
    op.drop_table(_OLD)


def upgrade() -> None:
    _rebuild(occurrence=True)


def downgrade() -> None:
    query = f"SELECT COUNT(*) FROM {_TABLE} WHERE occurrence > 0"  # noqa: S608
    renewed = op.get_bind().execute(sa.text(query)).scalar()
    if renewed:
        raise RuntimeError(
            "Renewed defeats are recorded; the 0059 schema cannot hold them, "
            "so this downgrade would lose the audit"
        )
    _rebuild(occurrence=False)
