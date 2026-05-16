import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.database import Base


class StockOutOrder(Base):
    __tablename__ = "stock_out_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('草稿', '已出库', '已作废')",
            name="ck_stock_out_orders_status",
        ),
        CheckConstraint(
            "outbound_type IN ('批发', '零售', '其他')",
            name="ck_stock_out_orders_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_no: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="草稿", server_default="草稿", index=True
    )
    outbound_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="批发", server_default="批发", index=True
    )
    outbound_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    customer_name: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_name: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    warehouse_name: Mapped[str] = mapped_column(
        String(50), nullable=False, default="主仓库", server_default="主仓库"
    )
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)

    total_vehicle_types: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_amount: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )
    manual_total_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    received_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)

    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["StockOutOrderItem"]] = relationship(
        "StockOutOrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StockOutOrderItem.sort_order",
    )
    movements: Mapped[list["StockOutMovement"]] = relationship(
        "StockOutMovement",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class StockOutOrderItem(Base):
    __tablename__ = "stock_out_order_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_out_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)

    vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    brand: Mapped[str] = mapped_column(String(50), nullable=False)
    vehicle_category: Mapped[str] = mapped_column(String(10), nullable=False)
    vehicle_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    battery_spec: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)

    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, server_default="0")
    line_total: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, server_default="0"
    )
    frame_numbers: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    vehicle_unit_inputs: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    remark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    order: Mapped["StockOutOrder"] = relationship("StockOutOrder", back_populates="items")


class StockOutMovement(Base):
    __tablename__ = "stock_out_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('出库确认', '出库作废')",
            name="ck_stock_out_movements_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_out_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_no: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)

    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)

    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_change: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, server_default="0")
    customer_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    outbound_type: Mapped[str] = mapped_column(String(20), nullable=False)
    remark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

    order: Mapped["StockOutOrder"] = relationship("StockOutOrder", back_populates="movements")
