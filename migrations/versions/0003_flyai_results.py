"""Replace the old query and cart tables with flyai_results.

Revision ID: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "flyai_results",
        sa.Column("conversation_id", sa.String(), nullable=False),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("raw_data", postgresql.JSONB(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("purchase_url", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("conversation_id", "id"),
        sa.CheckConstraint(
            "type IN ('poi', 'train', 'flight', 'hotel', 'other')",
            name="ck_flyai_results_type",
        ),
    )
    for table in ("products", "pois", "hotels", "transports"):
        op.drop_table(table)


def downgrade() -> None:
    """Restore the old schema with empty lookup and cart tables."""
    for table in ("pois", "hotels", "transports"):
        transport_columns = (
            [
                sa.Column("search_id", sa.String(), nullable=False),
                sa.Column("type", sa.String(), nullable=False),
            ]
            if table == "transports"
            else []
        )
        op.create_table(
            table,
            sa.Column("conversation_id", sa.String(), nullable=False),
            sa.Column("id", sa.String(), nullable=False),
            *transport_columns,
            sa.Column("raw_data", postgresql.JSONB(), nullable=False),
            sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("conversation_id", "id"),
        )
    op.create_table(
        "products",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("conversation_id", sa.String(), nullable=False),
        sa.Column("purchase_url", sa.String(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_id", "purchase_url"),
    )
    op.create_index(
        "ix_products_recent",
        "products",
        ["conversation_id", sa.literal_column("updated_at DESC"), "id"],
    )
    op.drop_table("flyai_results")
