from __future__ import annotations

from typing import Literal

PermissionCode = Literal[
    "users.manage",
    "warehouses.manage",
    "business_settings.manage",
    "audit.view",
    "inventory.manage",
    "counterparties.manage",
    "purchase.manage",
    "sales.manage",
    "finance.manage",
    "accounts.manage",
]

UserRole = Literal["超级管理员", "店长", "销售", "财务", "仓管"]
LegacyUserRole = Literal["用户"]
AnyUserRole = UserRole | LegacyUserRole

ROLE_PERMISSION_MAP: dict[AnyUserRole, tuple[PermissionCode, ...]] = {
    "超级管理员": (
        "users.manage",
        "warehouses.manage",
        "business_settings.manage",
        "audit.view",
        "inventory.manage",
        "counterparties.manage",
        "purchase.manage",
        "sales.manage",
        "finance.manage",
        "accounts.manage",
    ),
    "店长": (
        "warehouses.manage",
        "audit.view",
        "inventory.manage",
        "counterparties.manage",
        "purchase.manage",
        "sales.manage",
        "finance.manage",
        "accounts.manage",
    ),
    "销售": (
        "sales.manage",
        "counterparties.manage",
    ),
    "财务": (
        "finance.manage",
        "accounts.manage",
    ),
    "仓管": (
        "inventory.manage",
        "purchase.manage",
    ),
    # 兼容历史数据，默认映射为店长权限。
    "用户": (
        "warehouses.manage",
        "audit.view",
        "inventory.manage",
        "counterparties.manage",
        "purchase.manage",
        "sales.manage",
        "finance.manage",
        "accounts.manage",
    ),
}

ROLE_LABELS: tuple[UserRole, ...] = ("超级管理员", "店长", "销售", "财务", "仓管")


def normalize_role(role: str) -> UserRole:
    if role == "用户":
        return "店长"
    if role not in ROLE_PERMISSION_MAP:
        return "店长"
    return role  # type: ignore[return-value]


def get_permissions_for_role(role: str) -> list[PermissionCode]:
    normalized_role = normalize_role(role)
    return list(ROLE_PERMISSION_MAP.get(normalized_role, ()))


def has_permission(role: str, permission: PermissionCode) -> bool:
    return permission in get_permissions_for_role(role)


def has_any_permission(role: str, permissions: tuple[PermissionCode, ...] | list[PermissionCode]) -> bool:
    owned = set(get_permissions_for_role(role))
    return any(permission in owned for permission in permissions)
