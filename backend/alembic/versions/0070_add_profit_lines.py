"""add profit lines

Revision ID: 0070
Revises: 0069
Create Date: 2026-06-04 00:00:00.000000
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0070"
down_revision: Union[str, None] = "0069"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CENT = Decimal("0.01")


def money(value: object) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def allocate_amount(total: object, weights: list[Decimal]) -> list[Decimal]:
    if not weights:
        return []
    total_amount = money(total)
    normalized = [Decimal(str(weight or 0)) for weight in weights]
    weight_total = sum(normalized, start=Decimal("0"))
    if weight_total <= 0:
        normalized = [Decimal("1") for _ in weights]
        weight_total = Decimal(len(weights))
    shares: list[Decimal] = []
    used = Decimal("0.00")
    for weight in normalized[:-1]:
        share = money(total_amount * weight / weight_total)
        shares.append(share)
        used += share
    shares.append(money(total_amount - used))
    return shares


def _rows(connection, sql: str) -> list[dict[str, Any]]:
    return [dict(row._mapping) for row in connection.execute(sa.text(sql))]


def _as_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        if isinstance(parsed, list):
            return [str(item) for item in parsed if item]
    return []


def _key(value: object) -> str:
    return str(value)


def upgrade() -> None:
    op.create_table(
        "profit_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("business_type", sa.String(length=20), nullable=True),
        sa.Column("source_order_type", sa.String(length=30), nullable=False),
        sa.Column("source_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_order_no", sa.String(length=30), nullable=False),
        sa.Column("source_order_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("related_stock_out_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("related_stock_out_order_no", sa.String(length=30), nullable=True),
        sa.Column("frame_number", sa.String(length=30), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_name", sa.String(length=100), nullable=False),
        sa.Column("brand", sa.String(length=50), nullable=False),
        sa.Column("vehicle_category", sa.String(length=20), nullable=True),
        sa.Column("vehicle_type", sa.String(length=20), nullable=True),
        sa.Column("battery_spec", sa.String(length=50), nullable=True),
        sa.Column("sku_color", sa.String(length=50), nullable=True),
        sa.Column("customer_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("quantity_change", sa.Integer(), nullable=False),
        sa.Column("sale_amount", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("cost_amount", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("gross_profit", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("cost_status", sa.String(length=20), server_default="resolved", nullable=False),
        sa.Column("stock_in_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("stock_in_order_no", sa.String(length=30), nullable=True),
        sa.Column("inbound_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('sale', 'return', 'exchange_return', 'exchange_sale')",
            name="ck_profit_lines_event_type",
        ),
        sa.CheckConstraint(
            "cost_status IN ('resolved', 'missing')",
            name="ck_profit_lines_cost_status",
        ),
        sa.UniqueConstraint(
            "owner_user_id",
            "source_order_type",
            "source_order_id",
            "event_type",
            "frame_number",
            name="uq_profit_lines_source_event_frame",
        ),
    )
    op.create_index("ix_profit_lines_owner_event_at", "profit_lines", ["owner_user_id", "event_at"])
    op.create_index("ix_profit_lines_owner_frame", "profit_lines", ["owner_user_id", "frame_number"])
    op.create_index("ix_profit_lines_owner_source", "profit_lines", ["owner_user_id", "source_order_type", "source_order_id"])
    op.create_index("ix_profit_lines_owner_business_type", "profit_lines", ["owner_user_id", "business_type"])
    op.create_index("ix_profit_lines_owner_event_type", "profit_lines", ["owner_user_id", "event_type"])

    backfill_profit_lines(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_profit_lines_owner_event_type", table_name="profit_lines")
    op.drop_index("ix_profit_lines_owner_business_type", table_name="profit_lines")
    op.drop_index("ix_profit_lines_owner_source", table_name="profit_lines")
    op.drop_index("ix_profit_lines_owner_frame", table_name="profit_lines")
    op.drop_index("ix_profit_lines_owner_event_at", table_name="profit_lines")
    op.drop_table("profit_lines")


def backfill_profit_lines(connection) -> None:
    context = _load_context(connection)
    source_sale_amounts_by_order = _backfill_stock_out_orders(connection, context)
    _backfill_sales_return_orders(connection, context)
    _backfill_sales_exchange_orders(connection, context, source_sale_amounts_by_order)


def _load_context(connection) -> dict[str, Any]:
    stock_in_orders = {_key(row["id"]): row for row in _rows(connection, "SELECT * FROM stock_in_orders")}
    stock_in_items_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _rows(connection, "SELECT * FROM stock_in_order_items"):
        stock_in_items_by_order[_key(row["order_id"])].append(row)
    vehicle_units = {_key(row["frame_number"]): row for row in _rows(connection, "SELECT * FROM vehicle_units")}
    vehicles = {_key(row["id"]): row for row in _rows(connection, "SELECT * FROM vehicles")}
    return {
        "stock_in_orders": stock_in_orders,
        "stock_in_items_by_order": stock_in_items_by_order,
        "vehicle_units": vehicle_units,
        "vehicles": vehicles,
    }


def _resolve_cost(context: dict[str, Any], *, owner_user_id: object, frame_number: str) -> dict[str, Any]:
    unit = context["vehicle_units"].get(frame_number)
    if unit is None:
        return {"cost_amount": Decimal("0.00"), "cost_status": "missing"}
    order = context["stock_in_orders"].get(_key(unit["order_id"]))
    if order is None or _key(order["owner_user_id"]) != _key(owner_user_id):
        return {"cost_amount": Decimal("0.00"), "cost_status": "missing"}
    for item in context["stock_in_items_by_order"].get(_key(order["id"]), []):
        if _key(item["sku_id"]) == _key(unit["sku_id"]) and frame_number in _as_list(item.get("frame_numbers")):
            return {
                "cost_amount": money(item["unit_cost"]),
                "cost_status": "resolved",
                "stock_in_order_id": order["id"],
                "stock_in_order_no": order["order_no"],
                "inbound_at": order["inbound_at"],
            }
    return {"cost_amount": Decimal("0.00"), "cost_status": "missing"}


def _sale_amount_by_frame(order: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Decimal]:
    tracked_items = [item for item in items if _as_list(item.get("frame_numbers"))]
    item_shares = allocate_amount(order["total_amount"], [money(item["line_total"]) for item in tracked_items])
    amounts: dict[str, Decimal] = {}
    for item, item_share in zip(tracked_items, item_shares):
        frames = _as_list(item.get("frame_numbers"))
        frame_shares = allocate_amount(item_share, [Decimal("1") for _ in frames])
        amounts.update(dict(zip(frames, frame_shares)))
    return amounts


def _backfill_stock_out_orders(connection, context: dict[str, Any]) -> dict[str, dict[str, Decimal]]:
    items_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _rows(connection, "SELECT * FROM stock_out_order_items"):
        items_by_order[_key(row["order_id"])].append(row)
    sale_amounts_by_order: dict[str, dict[str, Decimal]] = {}
    orders = _rows(connection, "SELECT * FROM stock_out_orders WHERE status = '已出库'")
    for order in orders:
        items = items_by_order.get(_key(order["id"]), [])
        sale_amounts = _sale_amount_by_frame(order, items)
        sale_amounts_by_order[_key(order["id"])] = sale_amounts
        for item in items:
            for frame_number in _as_list(item.get("frame_numbers")):
                cost = _resolve_cost(context, owner_user_id=order["owner_user_id"], frame_number=frame_number)
                _insert_line(
                    connection,
                    owner_user_id=order["owner_user_id"],
                    event_type="sale",
                    event_at=order["outbound_at"],
                    business_type=order["outbound_type"],
                    source_order_type="stock_out",
                    source_order_id=order["id"],
                    source_order_no=order["order_no"],
                    source_order_item_id=item["id"],
                    related_stock_out_order_id=order["id"],
                    related_stock_out_order_no=order["order_no"],
                    frame_number=frame_number,
                    item=item,
                    customer_name=order.get("customer_name"),
                    handler_name=order.get("handler_name"),
                    quantity_change=1,
                    sale_amount=sale_amounts.get(frame_number, Decimal("0.00")),
                    cost=cost,
                )
    return sale_amounts_by_order


def _backfill_sales_return_orders(connection, context: dict[str, Any]) -> None:
    items_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _rows(connection, "SELECT * FROM sales_return_order_items"):
        items_by_order[_key(row["order_id"])].append(row)
    orders = _rows(connection, "SELECT * FROM sales_return_orders WHERE status = '已退货'")
    for order in orders:
        for item in items_by_order.get(_key(order["id"]), []):
            frames = _as_list(item.get("frame_numbers"))
            refunds = allocate_amount(item["line_total"], [Decimal("1") for _ in frames])
            for frame_number, refund_amount in zip(frames, refunds):
                cost = _resolve_cost(context, owner_user_id=order["owner_user_id"], frame_number=frame_number)
                cost["cost_amount"] = -money(cost["cost_amount"])
                _insert_line(
                    connection,
                    owner_user_id=order["owner_user_id"],
                    event_type="return",
                    event_at=order["return_at"],
                    business_type=order["business_type"],
                    source_order_type="sales_return",
                    source_order_id=order["id"],
                    source_order_no=order["order_no"],
                    source_order_item_id=item["id"],
                    related_stock_out_order_id=order.get("source_stock_out_order_id"),
                    related_stock_out_order_no=order.get("source_stock_out_order_no"),
                    frame_number=frame_number,
                    item=item,
                    customer_name=order.get("customer_name"),
                    handler_name=order.get("handler_name"),
                    quantity_change=-1,
                    sale_amount=-refund_amount,
                    cost=cost,
                )


def _backfill_sales_exchange_orders(
    connection,
    context: dict[str, Any],
    source_sale_amounts_by_order: dict[str, dict[str, Decimal]],
) -> None:
    items_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _rows(connection, "SELECT * FROM sales_exchange_order_items"):
        items_by_order[_key(row["order_id"])].append(row)
    orders = _rows(connection, "SELECT * FROM sales_exchange_orders WHERE status = '已完成'")
    for order in orders:
        source_sale_amounts = source_sale_amounts_by_order.get(_key(order.get("source_stock_out_order_id")), {})
        for item in items_by_order.get(_key(order["id"]), []):
            source_frames = _as_list(item.get("frame_numbers"))
            target_frames = _as_list(item.get("to_frame_numbers"))
            pair_count = min(len(source_frames), len(target_frames))
            differences = allocate_amount(item["difference_amount"], [Decimal("1") for _ in range(pair_count)])
            for index in range(pair_count):
                source_frame = source_frames[index]
                target_frame = target_frames[index]
                original_sale = source_sale_amounts.get(source_frame, Decimal("0.00"))
                source_cost = _resolve_cost(context, owner_user_id=order["owner_user_id"], frame_number=source_frame)
                source_cost["cost_amount"] = -money(source_cost["cost_amount"])
                _insert_line(
                    connection,
                    owner_user_id=order["owner_user_id"],
                    event_type="exchange_return",
                    event_at=order["exchange_at"],
                    business_type=order["business_type"],
                    source_order_type="sales_exchange",
                    source_order_id=order["id"],
                    source_order_no=order["order_no"],
                    source_order_item_id=item["id"],
                    related_stock_out_order_id=order.get("source_stock_out_order_id"),
                    related_stock_out_order_no=order.get("source_stock_out_order_no"),
                    frame_number=source_frame,
                    item=_exchange_item_snapshot(context, item, "from"),
                    customer_name=order.get("customer_name"),
                    handler_name=order.get("handler_name"),
                    quantity_change=-1,
                    sale_amount=-original_sale,
                    cost=source_cost,
                )
                target_cost = _resolve_cost(context, owner_user_id=order["owner_user_id"], frame_number=target_frame)
                _insert_line(
                    connection,
                    owner_user_id=order["owner_user_id"],
                    event_type="exchange_sale",
                    event_at=order["exchange_at"],
                    business_type=order["business_type"],
                    source_order_type="sales_exchange",
                    source_order_id=order["id"],
                    source_order_no=order["order_no"],
                    source_order_item_id=item["id"],
                    related_stock_out_order_id=order.get("source_stock_out_order_id"),
                    related_stock_out_order_no=order.get("source_stock_out_order_no"),
                    frame_number=target_frame,
                    item=_exchange_item_snapshot(context, item, "to"),
                    customer_name=order.get("customer_name"),
                    handler_name=order.get("handler_name"),
                    quantity_change=1,
                    sale_amount=original_sale + differences[index],
                    cost=target_cost,
                )


def _exchange_item_snapshot(context: dict[str, Any], item: dict[str, Any], prefix: str) -> dict[str, Any]:
    vehicle = context["vehicles"].get(_key(item[f"{prefix}_vehicle_id"]), {})
    return {
        "vehicle_id": item[f"{prefix}_vehicle_id"],
        "sku_id": item[f"{prefix}_sku_id"],
        "vehicle_name": item[f"{prefix}_vehicle_name"],
        "brand": vehicle.get("brand") or "",
        "vehicle_category": vehicle.get("vehicle_category"),
        "vehicle_type": vehicle.get("vehicle_type"),
        "battery_spec": vehicle.get("battery_spec"),
        "sku_color": item.get(f"{prefix}_sku_color"),
    }


def _insert_line(connection, *, sale_amount: Decimal, cost: dict[str, Any], item: dict[str, Any], **values: Any) -> None:
    cost_amount = money(cost.get("cost_amount"))
    sale = money(sale_amount)
    connection.execute(
        sa.text(
            """
            INSERT INTO profit_lines (
              id, owner_user_id, event_type, event_at, business_type,
              source_order_type, source_order_id, source_order_no, source_order_item_id,
              related_stock_out_order_id, related_stock_out_order_no,
              frame_number, vehicle_id, sku_id, vehicle_name, brand, vehicle_category,
              vehicle_type, battery_spec, sku_color, customer_name, handler_name,
              quantity_change, sale_amount, cost_amount, gross_profit, cost_status,
              stock_in_order_id, stock_in_order_no, inbound_at
            )
            VALUES (
              :id, :owner_user_id, :event_type, :event_at, :business_type,
              :source_order_type, :source_order_id, :source_order_no, :source_order_item_id,
              :related_stock_out_order_id, :related_stock_out_order_no,
              :frame_number, :vehicle_id, :sku_id, :vehicle_name, :brand, :vehicle_category,
              :vehicle_type, :battery_spec, :sku_color, :customer_name, :handler_name,
              :quantity_change, :sale_amount, :cost_amount, :gross_profit, :cost_status,
              :stock_in_order_id, :stock_in_order_no, :inbound_at
            )
            """
        ),
        {
            "id": str(uuid.uuid4()),
            "owner_user_id": values["owner_user_id"],
            "event_type": values["event_type"],
            "event_at": values["event_at"],
            "business_type": values.get("business_type"),
            "source_order_type": values["source_order_type"],
            "source_order_id": values["source_order_id"],
            "source_order_no": values["source_order_no"],
            "source_order_item_id": values.get("source_order_item_id"),
            "related_stock_out_order_id": values.get("related_stock_out_order_id"),
            "related_stock_out_order_no": values.get("related_stock_out_order_no"),
            "frame_number": values["frame_number"],
            "vehicle_id": item["vehicle_id"],
            "sku_id": item["sku_id"],
            "vehicle_name": item["vehicle_name"],
            "brand": item.get("brand") or "",
            "vehicle_category": item.get("vehicle_category"),
            "vehicle_type": item.get("vehicle_type"),
            "battery_spec": item.get("battery_spec"),
            "sku_color": item.get("sku_color"),
            "customer_name": values.get("customer_name"),
            "handler_name": values.get("handler_name"),
            "quantity_change": values["quantity_change"],
            "sale_amount": sale,
            "cost_amount": cost_amount,
            "gross_profit": money(sale - cost_amount),
            "cost_status": cost.get("cost_status") or "missing",
            "stock_in_order_id": cost.get("stock_in_order_id"),
            "stock_in_order_no": cost.get("stock_in_order_no"),
            "inbound_at": cost.get("inbound_at"),
        },
    )
