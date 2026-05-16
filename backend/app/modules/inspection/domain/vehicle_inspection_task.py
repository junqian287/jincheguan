import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.database import Base


class VehicleInspectionTask(Base):
    __tablename__ = "vehicle_inspection_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'scheduled', 'in_progress', 'completed', 'canceled')",
            name="ck_vehicle_inspection_tasks_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_no: Mapped[str] = mapped_column(String(30), nullable=False, unique=True, index=True)
    inspection_site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("counterparties.id", ondelete="RESTRICT"),
        nullable=False,
    )
    inspector_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("counterparties.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["VehicleInspectionTaskItem"]] = relationship(
        "VehicleInspectionTaskItem",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="VehicleInspectionTaskItem.frame_number",
    )


class VehicleInspectionTaskItem(Base):
    __tablename__ = "vehicle_inspection_task_items"
    __table_args__ = (
        CheckConstraint(
            "result IN ('pending', 'passed', 'failed')",
            name="ck_vehicle_inspection_task_items_result",
        ),
        UniqueConstraint("task_id", "frame_number", name="uq_inspection_task_frame"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicle_inspection_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    frame_number: Mapped[str] = mapped_column(
        String(30),
        ForeignKey("vehicle_units.frame_number", ondelete="RESTRICT"),
        nullable=False,
    )
    result: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    result_remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    result_reverted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    task: Mapped["VehicleInspectionTask"] = relationship("VehicleInspectionTask", back_populates="items")
