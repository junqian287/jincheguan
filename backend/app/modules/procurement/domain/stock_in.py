import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.database import Base


class StockInOrder(Base):
    __tablename__ = "stock_in_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('草稿', '待审核', '已驳回', '已入库', '已作废')",
            name="ck_stock_in_orders_status",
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
    inbound_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    supplier_name: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    warehouse_name: Mapped[str] = mapped_column(
        String(50), nullable=False, default="主仓库", server_default="主仓库"
    )

    total_vehicle_types: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    total_amount: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )

    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewer_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["StockInOrderItem"]] = relationship(
        "StockInOrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StockInOrderItem.sort_order",
    )
    movements: Mapped[list["StockMovement"]] = relationship(
        "StockMovement",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class StockInOrderItem(Base):
    __tablename__ = "stock_in_order_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_in_orders.id", ondelete="CASCADE"),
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
    unit_cost: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, server_default="0")
    line_total: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, server_default="0"
    )
    frame_numbers: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    order: Mapped["StockInOrder"] = relationship("StockInOrder", back_populates="items")

    @property
    def product_type(self) -> str:
        return "整车" if self.vehicle_category in {"两轮车", "三轮车"} else self.vehicle_category

    @property
    def requires_frame_tracking(self) -> bool:
        return self.vehicle_category in {"两轮车", "三轮车"}


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('入库确认', '入库作废')",
            name="ck_stock_movements_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_in_orders.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    order_no: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_order_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="stock_in", server_default="stock_in", index=True
    )
    source_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    source_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)

    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)

    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_change: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, server_default="0")
    supplier_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    remark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

    order: Mapped["StockInOrder"] = relationship("StockInOrder", back_populates="movements")


class VehicleUnit(Base):
    __tablename__ = "vehicle_units"
    __table_args__ = (
        CheckConstraint(
            "status IN ('in_stock', 'out_stock', 'voided')",
            name="ck_vehicle_units_status",
        ),
        CheckConstraint(
            "inspection_status IN ('na', 'pending', 'scheduled', 'passed', 'failed')",
            name="ck_vehicle_units_inspection_status",
        ),
        CheckConstraint(
            "plate_status IN ('na', 'pending', 'numbered', 'plated', 'shipped')",
            name="ck_vehicle_units_plate_status",
        ),
    )

    frame_number: Mapped[str] = mapped_column(String(30), primary_key=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_in_orders.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    order_no: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_order_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="stock_in", server_default="stock_in", index=True
    )
    source_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    source_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)
    supplier_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    warehouse_name: Mapped[str] = mapped_column(String(50), nullable=False)
    inbound_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="in_stock", server_default="in_stock", index=True
    )
    outbound_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    outbound_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True)
    outbound_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    outbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    owner_counterparty_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("counterparties.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    needs_plate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    needs_inspection: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    inspection_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="na", server_default="na", index=True
    )
    plate_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="na", server_default="na", index=True
    )
    plate_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    plate_selection_scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    plate_selection_site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("counterparties.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    current_inspection_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicle_inspection_tasks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
