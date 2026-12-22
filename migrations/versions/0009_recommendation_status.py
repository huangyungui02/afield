"""Track synced recommendation adoption state for conversation context injection.

Revision ID: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "recommendation_items",
        sa.Column(
            "synced_adopted",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE recommendation_items
        SET adopted = false
        WHERE adopted AND kind = 'product'
        """
    )
    op.execute(
        """
        UPDATE recommendation_items
        SET synced_adopted = true
        WHERE adopted AND kind != 'product'
        """
    )


def downgrade() -> None:
    op.drop_column("recommendation_items", "synced_adopted")
