"""Issue #211 M2c3: the route a combatant travelled (ADR-015b 15b-46).

``rpg_turn_edges.kind`` admits ``attacked``: the active combatant attacked,
so the route it travelled before no longer leads up to a later hit. With the
squares a ``move`` event now carries in its payload, the coordination
document's ``travelled`` is reconstructable by replay (CLAUDE.md invariant
11). An ``attacked`` event carries no payload.

The downgrade refuses while an ``attacked`` event exists: the older schema
cannot hold it, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | None = None
depends_on: str | None = None

_OLD_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready')"
)
_NEW_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move', 'reaction', 'ready', 'attacked')"
)


def upgrade() -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _NEW_KIND)


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text("SELECT COUNT(*) FROM rpg_turn_edges WHERE kind = 'attacked'")
    ).scalar()
    if held:
        raise RuntimeError(
            "Attacks ending a travelled route are recorded; the 0051 schema "
            "cannot hold them, so this downgrade would lose the audit"
        )
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _OLD_KIND)
