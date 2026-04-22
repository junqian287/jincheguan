"""add accounts and financial account link

Revision ID: 0033
Revises: 0032
Create Date: 2026-04-13 18:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("account_no", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("account_type", sa.String(length=20), nullable=False),
        sa.Column("institution_name", sa.String(length=100), nullable=True),
        sa.Column("account_holder", sa.String(length=50), nullable=True),
        sa.Column("balance", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="启用"),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_no"),
        sa.UniqueConstraint("owner_user_id", "name", name="uq_accounts_owner_name"),
    )
    op.create_index(op.f("ix_accounts_owner_user_id"), "accounts", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_accounts_account_no"), "accounts", ["account_no"], unique=False)
    op.create_index(op.f("ix_accounts_account_type"), "accounts", ["account_type"], unique=False)
    op.create_index(op.f("ix_accounts_status"), "accounts", ["status"], unique=False)

    op.create_table(
        "account_transactions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("account_id", sa.UUID(), nullable=False),
        sa.Column("transaction_no", sa.String(length=30), nullable=False),
        sa.Column("entry_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("balance_before", sa.Numeric(12, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(12, 2), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("source_id", sa.UUID(), nullable=True),
        sa.Column("source_no", sa.String(length=30), nullable=True),
        sa.Column("counterparty_name", sa.String(length=100), nullable=True),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transaction_no"),
    )
    op.create_index(op.f("ix_account_transactions_owner_user_id"), "account_transactions", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_account_transactions_account_id"), "account_transactions", ["account_id"], unique=False)
    op.create_index(op.f("ix_account_transactions_transaction_no"), "account_transactions", ["transaction_no"], unique=False)
    op.create_index(op.f("ix_account_transactions_entry_type"), "account_transactions", ["entry_type"], unique=False)
    op.create_index(op.f("ix_account_transactions_occurred_at"), "account_transactions", ["occurred_at"], unique=False)
    op.create_index(op.f("ix_account_transactions_source_type"), "account_transactions", ["source_type"], unique=False)
    op.create_index(op.f("ix_account_transactions_source_id"), "account_transactions", ["source_id"], unique=False)
    op.create_index(op.f("ix_account_transactions_source_no"), "account_transactions", ["source_no"], unique=False)

    op.add_column("financial_records", sa.Column("account_id", sa.UUID(), nullable=True))
    op.add_column("financial_records", sa.Column("account_name", sa.String(length=50), nullable=True))
    op.create_index(op.f("ix_financial_records_account_id"), "financial_records", ["account_id"], unique=False)
    op.create_index(op.f("ix_financial_records_account_name"), "financial_records", ["account_name"], unique=False)
    op.create_foreign_key(
        "fk_financial_records_account_id_accounts",
        "financial_records",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_financial_records_account_id_accounts", "financial_records", type_="foreignkey")
    op.drop_index(op.f("ix_financial_records_account_name"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_account_id"), table_name="financial_records")
    op.drop_column("financial_records", "account_name")
    op.drop_column("financial_records", "account_id")

    op.drop_index(op.f("ix_account_transactions_source_no"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_source_id"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_source_type"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_occurred_at"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_entry_type"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_transaction_no"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_account_id"), table_name="account_transactions")
    op.drop_index(op.f("ix_account_transactions_owner_user_id"), table_name="account_transactions")
    op.drop_table("account_transactions")

    op.drop_index(op.f("ix_accounts_status"), table_name="accounts")
    op.drop_index(op.f("ix_accounts_account_type"), table_name="accounts")
    op.drop_index(op.f("ix_accounts_account_no"), table_name="accounts")
    op.drop_index(op.f("ix_accounts_owner_user_id"), table_name="accounts")
    op.drop_table("accounts")
