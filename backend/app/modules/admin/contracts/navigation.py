from pydantic import BaseModel, Field


NAVIGATION_ITEM_OPTIONS = (
    ("assistant", "AI 助理"),
    ("inventory", "商品信息"),
    ("reference", "资料"),
    ("stock", "库存"),
    ("stock-in", "采购"),
    ("stock-out", "销售"),
    ("vehicle-status", "车辆状态"),
    ("profit", "利润"),
    ("inspection", "验车"),
    ("finance", "财务"),
)


class NavigationItemOrderItem(BaseModel):
    key: str
    label: str
    sort_order: int = Field(..., ge=0)


class NavigationItemOrderUpdateItem(BaseModel):
    key: str
    sort_order: int = Field(..., ge=0)
