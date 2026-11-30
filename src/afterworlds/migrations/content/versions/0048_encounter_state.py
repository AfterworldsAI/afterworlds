"""Issue #211 M2: encounter events in the actor-turn log (ADR-015b 15b-48).

``rpg_turn_edges`` now also records an encounter's start and end, a
combatant leaving the Initiative order, and the movement a combatant spends
in its turn, so the coordination document's encounter state is
reconstructable by replay (CLAUDE.md invariant 11):

* ``kind`` widens to 16 characters and admits ``start_encounter``,
  ``end_encounter``, ``leave`` and ``move``;
* ``subject_kind`` and ``subject_id`` are null exactly for an encounter's
  start and end;
* a new ``payload`` JSON column holds the recorded Initiative order (start),
  the encounter's id (start, end) or the feet moved (move), and is null for
  every other kind.

Existing rows are ``begin``/``end``/``use`` rows with a subject and no
payload, so they satisfy every new constraint unchanged. The coordination
document's new ``encounter`` field defaults to absent, so stored documents
validate unchanged. The downgrade refuses while any encounter event exists:
the older schema cannot hold one, and dropping it would lose the audit.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | None = None
depends_on: str | None = None

_OLD_KIND = "kind IN ('begin', 'end', 'use')"
_NEW_KIND = (
    "kind IN ('begin', 'end', 'use', 'start_encounter', 'end_encounter',"
    " 'leave', 'move')"
)
_SUBJECT = (
    "(kind IN ('start_encounter', 'end_encounter'))"
    " = (subject_kind IS NULL AND subject_id IS NULL)"
)
_PAYLOAD = (
    "(kind IN ('start_encounter', 'end_encounter', 'move')) = (payload IS NOT NULL)"
)


def upgrade() -> None:
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.alter_column(
            "kind", existing_type=sa.String(8), type_=sa.String(16), nullable=False
        )
        batch.alter_column("subject_kind", existing_type=sa.String(16), nullable=True)
        batch.alter_column("subject_id", existing_type=sa.String(36), nullable=True)
        batch.add_column(
            sa.Column("payload", sa.JSON(none_as_null=True), nullable=True)
        )
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _NEW_KIND)
        batch.create_check_constraint("ck_rpg_turn_edges_subject", _SUBJECT)
        batch.create_check_constraint("ck_rpg_turn_edges_payload", _PAYLOAD)


def downgrade() -> None:
    bind = op.get_bind()
    held = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM rpg_turn_edges WHERE kind IN ('start_encounter',"
            " 'end_encounter', 'leave', 'move')"
        )
    ).scalar()
    if held:
        raise RuntimeError(
            "rpg_turn_edges holds encounter events; the 0047 schema cannot hold "
            "them, so this downgrade would lose the audit"
        )
    with op.batch_alter_table("rpg_turn_edges") as batch:
        batch.drop_constraint("ck_rpg_turn_edges_payload", type_="check")
        batch.drop_constraint("ck_rpg_turn_edges_subject", type_="check")
        batch.drop_constraint("ck_rpg_turn_edges_kind", type_="check")
        batch.drop_column("payload")
        batch.alter_column("subject_id", existing_type=sa.String(36), nullable=False)
        batch.alter_column("subject_kind", existing_type=sa.String(16), nullable=False)
        batch.alter_column(
            "kind", existing_type=sa.String(16), type_=sa.String(8), nullable=False
        )
        batch.create_check_constraint("ck_rpg_turn_edges_kind", _OLD_KIND)
