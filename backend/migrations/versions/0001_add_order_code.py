"""Add nullable order_code column to conversations and tickets.

Revision ID: 0001_add_order_code
Revises:
Create Date: 2027-01-02
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_add_order_code"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if "conversations" in tables:
        cols = {c["name"] for c in inspector.get_columns("conversations")}
        if "order_code" not in cols:
            op.add_column(
                "conversations",
                sa.Column("order_code", sa.String(length=40), nullable=True),
            )
            op.create_index("ix_conversations_order_code", "conversations", ["order_code"])

    if "tickets" in tables:
        cols = {c["name"] for c in inspector.get_columns("tickets")}
        if "order_code" not in cols:
            op.add_column(
                "tickets",
                sa.Column("order_code", sa.String(length=40), nullable=True),
            )
            op.create_index("ix_tickets_order_code", "tickets", ["order_code"])


def downgrade() -> None:
    op.drop_index("ix_tickets_order_code", table_name="tickets")
    op.drop_column("tickets", "order_code")
    op.drop_index("ix_conversations_order_code", table_name="conversations")
    op.drop_column("conversations", "order_code")
