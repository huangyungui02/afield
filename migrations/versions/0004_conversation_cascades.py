"""Cascade travel conversation deletion to results, itineraries, and messages.

Revision ID: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversation_entries", sa.Column("conversation_id", sa.String()))
    op.execute("""
        WITH RECURSIVE tips AS (
            SELECT conversation_id, record_data->>'head_id' AS id
            FROM agent_conversations
            UNION
            SELECT conversation_id, record_data->>'forked_at'
            FROM agent_conversations
            UNION
            SELECT conversation_id, jsonb_array_elements_text(record_data->'branches')
            FROM agent_conversations
        ), history AS (
            SELECT conversation_id, id FROM tips WHERE id IS NOT NULL
            UNION
            SELECT history.conversation_id, entry.parent_id
            FROM history JOIN conversation_entries AS entry ON entry.id = history.id
            WHERE entry.parent_id IS NOT NULL
        )
        UPDATE conversation_entries AS entry
        SET conversation_id = history.conversation_id
        FROM history
        WHERE entry.id = history.id
    """)
    # Entries unreachable from all saved records have no recoverable owner.
    op.execute("DELETE FROM conversation_entries WHERE conversation_id IS NULL")
    op.alter_column("conversation_entries", "conversation_id", nullable=False)
    op.create_unique_constraint(
        "uq_conversation_entries_conversation_id_id",
        "conversation_entries",
        ["conversation_id", "id"],
    )
    op.create_foreign_key(
        "fk_conversation_entries_parent",
        "conversation_entries",
        "conversation_entries",
        ["conversation_id", "parent_id"],
        ["conversation_id", "id"],
        deferrable=True,
        initially="DEFERRED",
    )

    for table in ("flyai_results", "itineraries"):
        op.execute(f"""
            DELETE FROM {table} AS child
            WHERE NOT EXISTS (
                SELECT 1 FROM conversations WHERE id = child.conversation_id
            )
        """)
    for table in ("conversation_entries", "flyai_results", "itineraries"):
        op.create_foreign_key(
            f"fk_{table}_conversation",
            table,
            "conversations",
            ["conversation_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    for table in ("conversation_entries", "flyai_results", "itineraries"):
        op.drop_constraint(f"fk_{table}_conversation", table, type_="foreignkey")
    op.drop_constraint(
        "fk_conversation_entries_parent", "conversation_entries", type_="foreignkey"
    )
    op.drop_constraint(
        "uq_conversation_entries_conversation_id_id",
        "conversation_entries",
        type_="unique",
    )
    op.drop_column("conversation_entries", "conversation_id")
