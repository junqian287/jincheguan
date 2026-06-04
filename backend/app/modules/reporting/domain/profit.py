import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.database import Base


class ProfitLine(Base):
    __tablename__ = "profit_lines"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('sale', 'return', 'exchange_return', 'exchange_sale')",
            name="ck_profit_lines_event_type",
        ),
        CheckConstraint(
            "cost_status IN ('resolved', 'missing')",
            name="ck_profit_lines_cost_status",
        ),
        UniqueConstraint(
            "owner_user_id",
            "source_order_type",
            "source_order_id",
            "event_type",
            "frame_number",
            name="uq_profit_lines_source_event_frame",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    business_type: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)

    source_order_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    source_order_no: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_order_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    related_stock_out_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    related_stock_out_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)

    frame_number: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    sku_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    vehicle_name: Mapped[str] = mapped_column(String(100), nullable=False)
    brand: Mapped[str] = mapped_column(String(50), nullable=False)
    vehicle_category: Mapped[str | None] = mapped_column(String(20), nullable=True)
    vehicle_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    battery_spec: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sku_color: Mapped[str | None] = mapped_column(String(50), nullable=True)

    customer_name: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity_change: Mapped[int] = mapped_column(Integer, nullable=False)
    sale_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default="0")
    cost_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default="0")
    gross_profit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default="0")
    cost_status: Mapped[str] = mapped_column(String(20), nullable=False, default="resolved", server_default="resolved")

    stock_in_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    stock_in_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
