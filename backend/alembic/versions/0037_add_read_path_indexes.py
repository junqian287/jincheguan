"""add read path indexes

Revision ID: 0037
Revises: 0036
Create Date: 2026-04-15
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0037"
down_revision: Union[str, None] = "0036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_stock_in_orders_owner_inbound_created",
        "stock_in_orders",
        ["owner_user_id", "inbound_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_stock_out_orders_owner_outbound_created",
        "stock_out_orders",
        ["owner_user_id", "outbound_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_orders_owner_ordered_created",
        "purchase_orders",
        ["owner_user_id", "ordered_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_return_orders_owner_return_created",
        "purchase_return_orders",
        ["owner_user_id", "return_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_purchase_exchange_orders_owner_exchange_created",
        "purchase_exchange_orders",
        ["owner_user_id", "exchange_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_sales_return_orders_owner_return_created",
        "sales_return_orders",
        ["owner_user_id", "return_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_sales_exchange_orders_owner_exchange_created",
        "sales_exchange_orders",
        ["owner_user_id", "exchange_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_financial_records_owner_occurred_created",
        "financial_records",
        ["owner_user_id", "occurred_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_accounts_owner_status_created",
        "accounts",
        ["owner_user_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_account_transactions_account_owner_occurred_created_id",
        "account_transactions",
        ["account_id", "owner_user_id", "occurred_at", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_counterparties_owner_status_created",
        "counterparties",
        ["owner_user_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_vehicles_owner_created_id",
        "vehicles",
        ["owner_user_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_vehicle_units_vehicle_status_inbound_frame",
        "vehicle_units",
        ["vehicle_id", "status", "inbound_at", "frame_number"],
        unique=False,
    )
    op.create_index(
        "ix_vehicle_units_status_sku_inbound_frame",
        "vehicle_units",
        ["status", "sku_id", "inbound_at", "frame_number"],
        unique=False,
    )
    op.create_index(
        "ix_vehicle_units_status_customer_outbound_frame",
        "vehicle_units",
        ["status", "customer_name", "outbound_at", "frame_number"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_vehicle_units_status_customer_outbound_frame", table_name="vehicle_units")
    op.drop_index("ix_vehicle_units_status_sku_inbound_frame", table_name="vehicle_units")
    op.drop_index("ix_vehicle_units_vehicle_status_inbound_frame", table_name="vehicle_units")
    op.drop_index("ix_vehicles_owner_created_id", table_name="vehicles")
    op.drop_index("ix_counterparties_owner_status_created", table_name="counterparties")
    op.drop_index(
        "ix_account_transactions_account_owner_occurred_created_id",
        table_name="account_transactions",
    )
    op.drop_index("ix_accounts_owner_status_created", table_name="accounts")
    op.drop_index("ix_financial_records_owner_occurred_created", table_name="financial_records")
    op.drop_index("ix_sales_exchange_orders_owner_exchange_created", table_name="sales_exchange_orders")
    op.drop_index("ix_sales_return_orders_owner_return_created", table_name="sales_return_orders")
    op.drop_index("ix_purchase_exchange_orders_owner_exchange_created", table_name="purchase_exchange_orders")
    op.drop_index("ix_purchase_return_orders_owner_return_created", table_name="purchase_return_orders")
    op.drop_index("ix_purchase_orders_owner_ordered_created", table_name="purchase_orders")
    op.drop_index("ix_stock_out_orders_owner_outbound_created", table_name="stock_out_orders")
    op.drop_index("ix_stock_in_orders_owner_inbound_created", table_name="stock_in_orders")
