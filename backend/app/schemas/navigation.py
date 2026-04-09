from pydantic import BaseModel, Field


NAVIGATION_ITEM_OPTIONS = (
    ("inventory", "车型管理"),
    ("counterparties", "往来对象管理"),
    ("stock", "库存管理"),
    ("stock-in", "采购"),
    ("stock-out", "销售"),
    ("finance", "经营收支"),
    ("accounts", "账号管理"),
    ("settings", "设置"),
)


class NavigationItemOrderItem(BaseModel):
    key: str
    label: str
    sort_order: int = Field(..., ge=0)


class NavigationItemOrderUpdateItem(BaseModel):
    key: str
    sort_order: int = Field(..., ge=0)
