import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.database import Base


class VehicleSKU(Base):
    __tablename__ = "vehicle_skus"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    color: Mapped[str | None] = mapped_column(String(50), nullable=True)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    vehicle: Mapped["Vehicle"] = relationship("Vehicle", back_populates="skus")


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint(
            "product_type IN ('整车', '电池', '配件')",
            name="ck_vehicles_product_type",
        ),
        CheckConstraint(
            "vehicle_category IN ('两轮车', '三轮车') OR vehicle_category IS NULL",
            name="ck_vehicles_vehicle_category",
        ),
        CheckConstraint(
            "vehicle_type IN ('休闲', '三开', '半棚', '全棚') OR vehicle_type IS NULL",
            name="ck_vehicles_vehicle_type",
        ),
        CheckConstraint(
            "status IN ('在售', '停售')",
            name="ck_vehicles_status",
        ),
        Index(
            "uq_vehicles_owner_model_name_normalized",
            "owner_user_id",
            "model_name_normalized",
            unique=True,
            postgresql_where=text("product_type = '整车'"),
            sqlite_where=text("product_type = '整车'"),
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
    color_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("color_groups.id"),
        nullable=True,
        index=True,
    )
    product_type: Mapped[str] = mapped_column(
        String(10), nullable=False, default="整车", server_default="整车", index=True
    )
    brand: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_name_normalized: Mapped[str] = mapped_column(
        String(100), nullable=False, default="", server_default=""
    )
    compatible_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    vehicle_category: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )
    vehicle_type: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # 技术规格
    motor_power: Mapped[int | None] = mapped_column(Integer, nullable=True)
    battery_spec: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # 价格（车型级别，所有颜色共享）
    cost_price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    sale_price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    wholesale_price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)

    # 库存预警值（低于此值视为低库存）
    stock_warning: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default="10"
    )

    # 主封面图
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="在售", server_default="在售"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    skus: Mapped[list[VehicleSKU]] = relationship(
        "VehicleSKU",
        back_populates="vehicle",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    color_group: Mapped["ColorGroup | None"] = relationship("ColorGroup")


class VehicleTypeOrder(Base):
    __tablename__ = "vehicle_type_orders"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    label: Mapped[str] = mapped_column(String(20), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
