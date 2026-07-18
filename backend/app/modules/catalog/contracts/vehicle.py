import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProductType = Literal["整车", "电池", "配件"]
VehicleCategory = Literal["两轮车", "三轮车"]
VehicleType = Literal["休闲", "三开", "半棚", "全棚"]
VehicleStatus = Literal["在售", "停售"]
StockStatus = Literal["全部", "库存正常", "低库存", "缺货"]
VEHICLE_TYPE_OPTIONS = ("三开", "休闲", "半棚", "全棚")

LOW_STOCK_THRESHOLD = 10


# ─── SKU（颜色 + 库存 + 可选图片）────────────────────────────────────────────────

class SKUBase(BaseModel):
    color: str | None = Field(None, max_length=50, description="颜色")
    image_url: str | None = Field(None, description="SKU 图片（覆盖车型主图）")


class SKUCreate(SKUBase):
    pass


class SKUOut(SKUBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vehicle_id: uuid.UUID
    stock: int = Field(0, ge=0, description="库存数量")
    created_at: datetime
    updated_at: datetime


# ─── Vehicle ─────────────────────────────────────────────────────────────────

class VehicleBase(BaseModel):
    color_group_id: uuid.UUID | None = None
    product_type: ProductType = Field("整车")
    brand: str = Field(..., max_length=50)
    model_name: str | None = Field(None, max_length=100)
    compatible_model: str | None = Field(None, max_length=100)
    vehicle_category: VehicleCategory | None = None
    vehicle_type: VehicleType | None = Field(None, description="仅三轮车需要填写")
    motor_power: int | None = Field(None, ge=0)
    battery_spec: str | None = Field(None, max_length=50)
    stock_warning: int = Field(10, ge=0, description="库存预警值")
    cost_price: Decimal | None = Field(None, ge=0)
    sale_price: Decimal | None = Field(None, ge=0)
    wholesale_price: Decimal | None = Field(None, ge=0)
    image_url: str | None = None
    status: VehicleStatus = Field("在售")


class VehicleCreate(VehicleBase):
    skus: list[SKUCreate] = Field(default_factory=list)


class VehicleUpdate(BaseModel):
    color_group_id: uuid.UUID | None = None
    product_type: ProductType | None = None
    brand: str | None = Field(None, max_length=50)
    model_name: str | None = Field(None, max_length=100)
    compatible_model: str | None = Field(None, max_length=100)
    vehicle_category: VehicleCategory | None = None
    vehicle_type: VehicleType | None = None
    motor_power: int | None = Field(None, ge=0)
    battery_spec: str | None = Field(None, max_length=50)
    stock_warning: int | None = Field(None, ge=0)
    cost_price: Decimal | None = Field(None, ge=0)
    sale_price: Decimal | None = Field(None, ge=0)
    wholesale_price: Decimal | None = Field(None, ge=0)
    image_url: str | None = None
    status: VehicleStatus | None = None
    skus: list[SKUCreate] | None = None  # 传入则全量替换


class VehicleOut(VehicleBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_name: str
    skus: list[SKUOut] = []
    created_at: datetime
    updated_at: datetime

    @property
    def total_stock(self) -> int:
        return sum(s.stock for s in self.skus)

    @property
    def stock_status(self) -> StockStatus:
        total = self.total_stock
        if total == 0:
            return "缺货"
        if total <= self.stock_warning:
            return "低库存"
        return "库存正常"


class VehicleListResponse(BaseModel):
    total: int
    items: list[VehicleOut]


class PresignedUrlResponse(BaseModel):
    object_key: str
    access_url: str


class VehicleTypeOrderItem(BaseModel):
    key: VehicleType
    label: str
    sort_order: int = Field(..., ge=0)


class VehicleTypeOrderUpdateItem(BaseModel):
    key: VehicleType
    sort_order: int = Field(..., ge=0)


class StockStatsOut(BaseModel):
    total_models: int
    total_stock: int
    low_stock_models: int
    out_of_stock_models: int


class VehicleUnitRecordOut(BaseModel):
    frame_number: str
    sku_id: uuid.UUID
    sku_color: str | None = None
    order_id: uuid.UUID | None = None
    order_no: str
    source_order_type: str = "stock_in"
    source_order_id: uuid.UUID | None = None
    source_order_no: str | None = None
    inbound_at: datetime
    supplier_name: str | None = None
    handler_name: str | None = None
    warehouse_name: str | None = None
    status: str = "in_stock"
    outbound_order_id: uuid.UUID | None = None
    outbound_order_no: str | None = None
    outbound_type: str | None = None
    customer_name: str | None = None
    outbound_at: datetime | None = None


class VehicleUnitLookupOut(VehicleUnitRecordOut):
    vehicle_id: uuid.UUID
    vehicle_name: str
    brand: str
    product_type: ProductType
    vehicle_category: VehicleCategory | None = None
    vehicle_type: VehicleType | None = None
    battery_spec: str | None = None
    needs_plate: bool = False
    needs_inspection: bool = False
    inspection_status: str = "na"
    plate_status: str = "na"
    plate_number: str | None = None


class VehicleUnitsOut(BaseModel):
    vehicle_id: uuid.UUID
    vehicle_name: str
    tracked_count: int
    untracked_count: int
    current_stock: int
    stock_consistency_status: str = "ok"
    stock_consistency_note: str | None = None
    items: list[VehicleUnitRecordOut]


class VehicleUnitTransferInput(BaseModel):
    frame_numbers: list[str] = Field(default_factory=list, min_length=1)
    target_warehouse_name: str = Field(..., min_length=1, max_length=50)
    remark: str | None = Field(None, max_length=200)


class VehicleSkuStocktakeInput(BaseModel):
    sku_id: uuid.UUID
    actual_quantity: int = Field(..., ge=0)
    warehouse_name: str | None = Field(None, min_length=1, max_length=50)
    frame_numbers: list[str] = Field(default_factory=list)
    remark: str | None = Field(None, max_length=200)
