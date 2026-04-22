"""add search indexes and counterparty roles

Revision ID: 0038
Revises: 0037
Create Date: 2026-04-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0038"
down_revision: Union[str, None] = "0037"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TRIGRAM_INDEXES: list[tuple[str, str, str]] = [
    ("ix_vehicles_model_name_trgm", "vehicles", "model_name"),
    ("ix_counterparties_name_trgm", "counterparties", "name"),
    ("ix_counterparties_contact_name_trgm", "counterparties", "contact_name"),
    ("ix_counterparties_phone_trgm", "counterparties", "phone"),
    ("ix_stock_in_orders_order_no_trgm", "stock_in_orders", "order_no"),
    ("ix_stock_in_orders_supplier_name_trgm", "stock_in_orders", "supplier_name"),
    ("ix_stock_out_orders_order_no_trgm", "stock_out_orders", "order_no"),
    ("ix_stock_out_orders_customer_name_trgm", "stock_out_orders", "customer_name"),
    ("ix_purchase_orders_order_no_trgm", "purchase_orders", "order_no"),
    ("ix_purchase_orders_supplier_name_trgm", "purchase_orders", "supplier_name"),
    ("ix_purchase_return_orders_order_no_trgm", "purchase_return_orders", "order_no"),
    ("ix_purchase_return_orders_supplier_name_trgm", "purchase_return_orders", "supplier_name"),
    ("ix_purchase_exchange_orders_order_no_trgm", "purchase_exchange_orders", "order_no"),
    ("ix_purchase_exchange_orders_supplier_name_trgm", "purchase_exchange_orders", "supplier_name"),
    ("ix_sales_return_orders_order_no_trgm", "sales_return_orders", "order_no"),
    ("ix_sales_return_orders_customer_name_trgm", "sales_return_orders", "customer_name"),
    ("ix_sales_exchange_orders_order_no_trgm", "sales_exchange_orders", "order_no"),
    ("ix_sales_exchange_orders_customer_name_trgm", "sales_exchange_orders", "customer_name"),
    ("ix_fin_records_record_no_trgm", "financial_records", "record_no"),
    ("ix_fin_records_counterparty_name_trgm", "financial_records", "counterparty_name"),
    ("ix_fin_records_related_order_no_trgm", "financial_records", "related_order_no"),
    ("ix_fin_records_account_name_trgm", "financial_records", "account_name"),
    ("ix_fin_records_remark_trgm", "financial_records", "remark"),
    ("ix_accounts_name_trgm", "accounts", "name"),
    ("ix_accounts_institution_name_trgm", "accounts", "institution_name"),
    ("ix_accounts_account_holder_trgm", "accounts", "account_holder"),
    ("ix_users_username_trgm", "users", "username"),
    ("ix_users_real_name_trgm", "users", "real_name"),
    ("ix_users_phone_trgm", "users", "phone"),
]


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    op.create_table(
        "counterparty_role_assignments",
        sa.Column(
            "counterparty_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("counterparties.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("counterparty_id", "role"),
    )
    op.create_index(
        "ix_counterparty_role_assignments_owner_user_id",
        "counterparty_role_assignments",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_counterparty_role_assignments_owner_role",
        "counterparty_role_assignments",
        ["owner_user_id", "role"],
        unique=False,
    )

    if dialect == "postgresql":
        op.execute(
            """
            insert into counterparty_role_assignments (counterparty_id, owner_user_id, role)
            select c.id, c.owner_user_id, trim(role_value)
            from counterparties as c
            cross join lateral json_array_elements_text(c.roles) as role_value
            where c.roles is not null
              and trim(role_value) <> ''
            on conflict do nothing
            """
        )
        op.execute("create extension if not exists pg_trgm")
        for index_name, table_name, column_name in TRIGRAM_INDEXES:
            op.execute(
                f"create index if not exists {index_name} on {table_name} using gin ({column_name} gin_trgm_ops)"
            )
    elif dialect == "sqlite":
        op.execute(
            """
            insert into counterparty_role_assignments (counterparty_id, owner_user_id, role)
            select c.id, c.owner_user_id, trim(json_each.value)
            from counterparties as c, json_each(c.roles)
            where c.roles is not null
              and trim(json_each.value) <> ''
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for index_name, _, _ in TRIGRAM_INDEXES:
            op.execute(f"drop index if exists {index_name}")

    op.drop_index(
        "ix_counterparty_role_assignments_owner_role",
        table_name="counterparty_role_assignments",
    )
    op.drop_index(
        "ix_counterparty_role_assignments_owner_user_id",
        table_name="counterparty_role_assignments",
    )
    op.drop_table("counterparty_role_assignments")
