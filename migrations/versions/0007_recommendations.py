"""Store newly displayed recommendation cards and their candidates.

Revision ID: 0007
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recommendations",
        sa.Column(
            "conversation_id",
            sa.String(),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("tool_call_id", sa.String(), primary_key=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("context", JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('train', 'flight', 'hotel', 'product')",
            name="ck_recommendations_kind",
        ),
        sa.UniqueConstraint("conversation_id", "tool_call_id", "kind"),
    )
    op.create_table(
        "recommendation_items",
        sa.Column("conversation_id", sa.String(), primary_key=True),
        sa.Column("tool_call_id", sa.String(), primary_key=True),
        sa.Column("result_id", sa.String(), primary_key=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column(
            "adopted", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id", "tool_call_id", "kind"],
            [
                "recommendations.conversation_id",
                "recommendations.tool_call_id",
                "recommendations.kind",
            ],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id", "result_id"],
            ["flyai_results.conversation_id", "flyai_results.id"],
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.UniqueConstraint("conversation_id", "tool_call_id", "position"),
    )
    op.create_index(
        "ix_recommendation_items_result",
        "recommendation_items",
        ["conversation_id", "result_id"],
    )
    op.create_index(
        "ix_recommendation_items_adopted",
        "recommendation_items",
        ["conversation_id", "tool_call_id"],
        unique=True,
        postgresql_where=sa.text("adopted AND kind IN ('train', 'flight', 'hotel')"),
    )


def downgrade() -> None:
    op.drop_table("recommendation_items")
    op.drop_table("recommendations")
