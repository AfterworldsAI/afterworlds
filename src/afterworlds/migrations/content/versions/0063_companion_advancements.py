"""CRD Issue 15d (#231 M2, OD-M2-1; party contract A-26, A-27): one Turn can
credit the hero and each classed companion, and a companion's level gained
in a delivered Turn names that Turn.

``rpg_sheet_advancements``:

* ``uq_rpg_sheet_advancements_turn`` becomes unique on (``turn_id``,
  ``sheet_id``, ``kind``): one ``awarded`` per sheet per Turn, and a Turn may
  both award and advance a companion.
* ``ck_rpg_sheet_advancements_turn``: ``awarded`` still requires its Turn and
  ``pending`` (the player's open Hit Point Die request) still has none; an
  ``advanced`` may now name the Turn (the GameMaster's companion advance) or
  not (the player's confirmed advance, unchanged).

SQLite cannot alter a table constraint, so the table is rebuilt. Rebuilding
it would drop the rows that reference it: ``rpg_creature_rewards``
(``ON DELETE CASCADE``) and ``rpg_xp_shares`` (a foreign key that refuses).
Both are copied aside first and restored after, and every count is compared;
any difference raises, so the transaction keeps the store as it was. No row
is changed. Downgrade restores the 0062 constraints and refuses while a row
the 0062 schema cannot hold exists.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | None = None
depends_on: str | None = None

_TABLE = "rpg_sheet_advancements"
_CHILDREN = ("rpg_creature_rewards", "rpg_xp_shares")
_NEW_CHECK = (
    "(kind = 'awarded' AND turn_id IS NOT NULL)"
    " OR (kind = 'pending' AND turn_id IS NULL)"
    " OR kind = 'advanced'"
)
_OLD_CHECK = "(kind = 'awarded') = (turn_id IS NOT NULL)"
_NEW_UNIQUE = ("turn_id", "sheet_id", "kind")
_OLD_UNIQUE = ("turn_id",)


def _count(table: str) -> int:
    found = op.get_bind().execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar()
    return int(found or 0)


def _rebuild(unique: tuple[str, ...], check: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        op.drop_constraint("uq_rpg_sheet_advancements_turn", _TABLE, type_="unique")
        op.create_unique_constraint("uq_rpg_sheet_advancements_turn", _TABLE, unique)
        op.drop_constraint("ck_rpg_sheet_advancements_turn", _TABLE, type_="check")
        op.create_check_constraint("ck_rpg_sheet_advancements_turn", _TABLE, check)
        return
    before = {t: _count(t) for t in (_TABLE, *_CHILDREN)}
    for child in _CHILDREN:
        bind.execute(
            sa.text(f"CREATE TEMP TABLE _m0063_{child} AS SELECT * FROM {child}")
        )
        bind.execute(sa.text(f"DELETE FROM {child}"))
    op.create_table(
        "_m0063_advancements",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column(
            "story_id",
            sa.String(36),
            sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
            nullable=False,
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
        sa.UniqueConstraint(*unique, name="uq_rpg_sheet_advancements_turn"),
        sa.CheckConstraint(
            "kind IN ('awarded', 'pending', 'advanced')",
            name="ck_rpg_sheet_advancements_kind",
        ),
        sa.CheckConstraint(check, name="ck_rpg_sheet_advancements_turn"),
    )
    columns = (
        "event_id, story_id, sheet_id, sequence, kind, sheet_revision, turn_id,"
        " payload, recorded_at"
    )
    bind.execute(
        sa.text(
            f"INSERT INTO _m0063_advancements ({columns}) "
            f"SELECT {columns} FROM {_TABLE}"
        )
    )
    op.drop_index("ix_rpg_sheet_advancements_story_id", table_name=_TABLE)
    op.drop_table(_TABLE)
    op.rename_table("_m0063_advancements", _TABLE)
    op.create_index("ix_rpg_sheet_advancements_story_id", _TABLE, ["story_id"])
    for child in _CHILDREN:
        bind.execute(sa.text(f"INSERT INTO {child} SELECT * FROM _m0063_{child}"))
        bind.execute(sa.text(f"DROP TABLE _m0063_{child}"))
    after = {t: _count(t) for t in (_TABLE, *_CHILDREN)}
    if after != before:
        raise RuntimeError(
            f"the advancement rebuild changed row counts ({before} -> {after}); "
            "nothing is kept"
        )


def upgrade() -> None:
    _rebuild(_NEW_UNIQUE, _NEW_CHECK)


def downgrade() -> None:
    bind = op.get_bind()
    crowded = bind.execute(
        sa.text(
            f"SELECT COUNT(*) FROM (SELECT turn_id FROM {_TABLE}"
            " WHERE turn_id IS NOT NULL GROUP BY turn_id HAVING COUNT(*) > 1)"
        )
    ).scalar()
    advanced = bind.execute(
        sa.text(
            f"SELECT COUNT(*) FROM {_TABLE}"
            " WHERE kind = 'advanced' AND turn_id IS NOT NULL"
        )
    ).scalar()
    if crowded or advanced:
        raise RuntimeError(
            "A Turn credited or advanced more than one sheet; the 0062 schema "
            "cannot hold it, so this downgrade would lose the audit"
        )
    _rebuild(_OLD_UNIQUE, _OLD_CHECK)
