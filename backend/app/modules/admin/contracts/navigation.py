from pydantic import BaseModel, Field


NAVIGATION_ITEM_OPTIONS = (
    ("inventory", "商品信息"),
    ("reference", "资料"),
    ("counterparties", "往来对象管理"),
    ("stock", "库存"),
    ("stock-in", "采购"),
    ("stock-out", "销售"),
    ("wholesale", "批发"),
    ("finance", "经营收支"),
    ("accounts", "资金账户"),
    ("system-users", "系统账号"),
    ("settings", "设置"),
)


class NavigationItemOrderItem(BaseModel):
    key: str
    label: str
    sort_order: int = Field(..., ge=0)


class NavigationItemOrderUpdateItem(BaseModel):
    key: str
    sort_order: int = Field(..., ge=0)
