import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.database import Base


class FinancialRecord(Base):
    __tablename__ = "financial_records"
    __table_args__ = (
        CheckConstraint("entry_type IN ('收入', '支出')", name="ck_financial_records_entry_type"),
        CheckConstraint("status IN ('已结清', '未结清')", name="ck_financial_records_status"),
        CheckConstraint(
            "related_order_type IN ('无', '入库单', '出库单', '采购下单', '采购退货', '采购换货', '销售退货', '销售换货')",
            name="ck_financial_records_related_order_type",
        ),
        CheckConstraint(
            "reversal_status IN ('正常', '已冲销', '冲销记录')",
            name="ck_financial_records_reversal_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    record_no: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    reference_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

    counterparty_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("counterparties.id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_name: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    counterparty_name: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    handler_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="已结清", server_default="已结清", index=True
    )

    related_order_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="无", server_default="无", index=True
    )
    related_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    related_order_no: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    reversal_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="正常", server_default="正常", index=True
    )
    reversal_of_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("financial_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reversed_by_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("financial_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attachments: Mapped[list[dict[str, str | int | None]]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
