import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.database import Base


class Counterparty(Base):
    __tablename__ = "counterparties"
    __table_args__ = (
        CheckConstraint(
            "subject_type IN ('个人', '企业')",
            name="ck_counterparties_subject_type",
        ),
        CheckConstraint(
            "status IN ('启用', '停用')",
            name="ck_counterparties_status",
        ),
        UniqueConstraint("owner_user_id", "name", name="uq_counterparties_owner_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="企业", server_default="企业", index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    roles: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    contact_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    id_card_number: Mapped[str | None] = mapped_column(String(500), nullable=True)
    id_card_front_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    id_card_front_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    id_card_back_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    id_card_back_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="启用", server_default="启用", index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    role_assignments: Mapped[list["CounterpartyRoleAssignment"]] = relationship(
        "CounterpartyRoleAssignment",
        back_populates="counterparty",
        cascade="all, delete-orphan",
    )


class CounterpartyRoleAssignment(Base):
    __tablename__ = "counterparty_role_assignments"
    __table_args__ = (
        Index("ix_counterparty_role_assignments_owner_role", "owner_user_id", "role"),
    )

    counterparty_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("counterparties.id", ondelete="CASCADE"),
        primary_key=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    counterparty: Mapped["Counterparty"] = relationship("Counterparty", back_populates="role_assignments")
