"""add financial records

Revision ID: 0017
Revises: 0016
Create Date: 2026-04-08 16:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "financial_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("record_no", sa.String(length=30), nullable=False),
        sa.Column("entry_type", sa.String(length=20), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("counterparty_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("counterparty_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("payment_method", sa.String(length=30), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="已结清", nullable=False),
        sa.Column("related_order_type", sa.String(length=20), server_default="无", nullable=False),
        sa.Column("related_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("related_order_no", sa.String(length=30), nullable=True),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("entry_type IN ('收入', '支出')", name="ck_financial_records_entry_type"),
        sa.CheckConstraint("status IN ('已结清', '未结清')", name="ck_financial_records_status"),
        sa.CheckConstraint(
            "related_order_type IN ('无', '入库单', '出库单')",
            name="ck_financial_records_related_order_type",
        ),
        sa.ForeignKeyConstraint(["counterparty_id"], ["counterparties.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_financial_records_record_no"), "financial_records", ["record_no"], unique=True)
    op.create_index(op.f("ix_financial_records_entry_type"), "financial_records", ["entry_type"], unique=False)
    op.create_index(op.f("ix_financial_records_category"), "financial_records", ["category"], unique=False)
    op.create_index(op.f("ix_financial_records_occurred_at"), "financial_records", ["occurred_at"], unique=False)
    op.create_index(op.f("ix_financial_records_counterparty_id"), "financial_records", ["counterparty_id"], unique=False)
    op.create_index(op.f("ix_financial_records_counterparty_name"), "financial_records", ["counterparty_name"], unique=False)
    op.create_index(op.f("ix_financial_records_status"), "financial_records", ["status"], unique=False)
    op.create_index(op.f("ix_financial_records_related_order_type"), "financial_records", ["related_order_type"], unique=False)
    op.create_index(op.f("ix_financial_records_related_order_id"), "financial_records", ["related_order_id"], unique=False)
    op.create_index(op.f("ix_financial_records_related_order_no"), "financial_records", ["related_order_no"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_financial_records_related_order_no"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_related_order_id"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_related_order_type"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_status"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_counterparty_name"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_counterparty_id"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_occurred_at"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_category"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_entry_type"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_record_no"), table_name="financial_records")
    op.drop_table("financial_records")
