import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.database import Base


class SalesExchangeOrder(Base):
    __tablename__ = "sales_exchange_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('草稿', '已完成', '已作废')",
            name="ck_sales_exchange_orders_status",
        ),
        CheckConstraint(
            "business_type IN ('零售', '批发')",
            name="ck_sales_exchange_orders_business_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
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
    exchange_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    business_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="零售", server_default="零售", index=True
    )
    source_stock_out_order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stock_out_orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_stock_out_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    customer_name: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    warehouse_name: Mapped[str] = mapped_column(
        String(50), nullable=False, default="主仓库", server_default="主仓库"
    )
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_difference_amount: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["SalesExchangeOrderItem"]] = relationship(
        "SalesExchangeOrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="SalesExchangeOrderItem.sort_order",
    )


class SalesExchangeOrderItem(Base):
    __tablename__ = "sales_exchange_order_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sales_exchange_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    from_sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    from_vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    from_sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)
    to_vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    to_sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    to_vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    to_sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    difference_amount: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0"
    )
    frame_numbers: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    to_frame_numbers: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    remark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    order: Mapped["SalesExchangeOrder"] = relationship("SalesExchangeOrder", back_populates="items")
