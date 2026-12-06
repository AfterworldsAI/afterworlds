"""Issue #211: per-branch history of which place is the active scene.

``spatial_scene_entries`` records, append-only, each Turn that made a place
the story's active scene, with the Turn's node. A branch reads its latest
entry on its own path, so a story that later goes back to a fork (after v1)
finds the party where it stood on that branch. Map revisions already carry
their node and parent revision.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "spatial_scene_entries",
        sa.Column("seq", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "story_id",
            sa.String(36),
            sa.ForeignKey("stories.story_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "map_id",
            sa.String(36),
            sa.ForeignKey("spatial_maps.map_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("node_id", sa.String(36), nullable=True),
        sa.Column(
            "turn_id",
            sa.String(36),
            sa.ForeignKey("turns.turn_id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("created_at", sa.String(64), nullable=False),
    )
    op.create_index(
        "ix_spatial_scene_entries_story", "spatial_scene_entries", ["story_id", "seq"]
    )


def downgrade() -> None:
    op.drop_index("ix_spatial_scene_entries_story", table_name="spatial_scene_entries")
    op.drop_table("spatial_scene_entries")
