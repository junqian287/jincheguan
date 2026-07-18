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
    "purchase.submit",
    "purchase.approve",
    "sales.manage",
    "finance.manage",
    "accounts.manage",
    "inspection.manage",
    "cost.view",
    "profit.view",
]

UserRole = Literal["超级管理员", "店长", "销售", "财务", "仓管"]

ALL_PERMISSION_CODES: tuple[PermissionCode, ...] = (
    "users.manage",
    "warehouses.manage",
    "business_settings.manage",
    "audit.view",
    "inventory.manage",
    "counterparties.manage",
    "purchase.manage",
    "purchase.submit",
    "purchase.approve",
    "sales.manage",
    "finance.manage",
    "accounts.manage",
    "inspection.manage",
    "cost.view",
    "profit.view",
)

_PERMISSION_CODE_SET = set(ALL_PERMISSION_CODES)

ROLE_PERMISSION_MAP: dict[UserRole, tuple[PermissionCode, ...]] = {
    "超级管理员": ALL_PERMISSION_CODES,
    "店长": (
        "warehouses.manage",
        "audit.view",
        "inventory.manage",
        "counterparties.manage",
        "purchase.manage",
        "purchase.submit",
        "purchase.approve",
        "sales.manage",
        "finance.manage",
        "accounts.manage",
        "inspection.manage",
        "cost.view",
        "profit.view",
    ),
    "销售": (
        "counterparties.manage",
        "sales.manage",
        "inspection.manage",
    ),
    "财务": (
        "finance.manage",
        "accounts.manage",
        "cost.view",
        "profit.view",
    ),
    "仓管": (
        "inventory.manage",
        "purchase.submit",
    ),
}

# 历史 0015 migration 残留的 "用户" 角色统一收敛到 "店长"。
_LEGACY_ROLE_ALIASES: dict[str, UserRole] = {"用户": "店长"}

ROLE_LABELS: tuple[UserRole, ...] = ("超级管理员", "店长", "销售", "财务", "仓管")


def normalize_role(role: str) -> UserRole:
    if role in ROLE_PERMISSION_MAP:
        return role  # type: ignore[return-value]
    if role in _LEGACY_ROLE_ALIASES:
        return _LEGACY_ROLE_ALIASES[role]
    return "店长"


def get_permissions_for_role(role: str) -> list[PermissionCode]:
    normalized_role = normalize_role(role)
    return list(ROLE_PERMISSION_MAP.get(normalized_role, ()))


def normalize_permission_codes(
    role: str,
    permission_codes: list[str] | tuple[str, ...] | None = None,
) -> list[PermissionCode]:
    normalized_role = normalize_role(role)
    if normalized_role == "超级管理员":
        return list(ALL_PERMISSION_CODES)
    if permission_codes is None:
        return get_permissions_for_role(normalized_role)

    unknown_codes = sorted({code for code in permission_codes if code not in _PERMISSION_CODE_SET})
    if unknown_codes:
        raise ValueError(f"不支持的权限：{', '.join(unknown_codes)}")

    selected = set(permission_codes)
    return [code for code in ALL_PERMISSION_CODES if code in selected]


def get_effective_permissions(
    role: str,
    permission_codes: list[str] | tuple[str, ...] | None,
) -> list[PermissionCode]:
    try:
        return normalize_permission_codes(role, permission_codes)
    except ValueError:
        return get_permissions_for_role(role)


def has_permission(permission_codes: list[str] | tuple[str, ...], permission: PermissionCode) -> bool:
    return permission in set(permission_codes)


def has_any_permission(
    permission_codes: list[str] | tuple[str, ...],
    permissions: tuple[PermissionCode, ...] | list[PermissionCode],
) -> bool:
    owned = set(permission_codes)
    return any(permission in owned for permission in permissions)
