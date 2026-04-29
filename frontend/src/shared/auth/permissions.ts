"use client";

import type { PermissionCode, User, UserRole } from "@/shared/auth/types/user";

export const ROLE_OPTIONS: UserRole[] = ["超级管理员", "店长", "销售", "财务", "仓管"];

export const ROLE_DESCRIPTIONS: Record<UserRole, string> = {
  超级管理员: "可管理公司账号、经营参数、审计和全部业务模块。",
  店长: "可处理门店日常经营、财务和仓库，但不能维护系统账号与经营参数。",
  销售: "可处理销售单据和往来客户，不显示采购、财务和仓库设置。",
  财务: "可处理经营收支和资金账户，不显示销售、采购和库存模块。",
  仓管: "可处理车型、库存、入库、盘点和调拨，不显示销售和财务模块。",
};

const PATH_PERMISSION_RULES: Array<{ prefix: string; permission: PermissionCode }> = [
  { prefix: "/system-users", permission: "users.manage" },
  { prefix: "/settings/business", permission: "business_settings.manage" },
  { prefix: "/settings/warehouses", permission: "warehouses.manage" },
  { prefix: "/stock/warehouses", permission: "warehouses.manage" },
  { prefix: "/audit-logs", permission: "audit.view" },
  { prefix: "/reference", permission: "inventory.manage" },
  { prefix: "/inventory", permission: "inventory.manage" },
  { prefix: "/stock", permission: "inventory.manage" },
  { prefix: "/purchase-order", permission: "purchase.manage" },
  { prefix: "/purchase-exchange", permission: "purchase.manage" },
  { prefix: "/purchase-return", permission: "purchase.manage" },
  { prefix: "/purchase-documents", permission: "purchase.manage" },
  { prefix: "/stock-in", permission: "purchase.manage" },
  { prefix: "/stock-out", permission: "sales.manage" },
  { prefix: "/wholesale-out", permission: "sales.manage" },
  { prefix: "/sales-return", permission: "sales.manage" },
  { prefix: "/wholesale-return", permission: "sales.manage" },
  { prefix: "/sales-exchange", permission: "sales.manage" },
  { prefix: "/wholesale-exchange", permission: "sales.manage" },
  { prefix: "/sales-documents", permission: "sales.manage" },
  { prefix: "/wholesale-documents", permission: "sales.manage" },
  { prefix: "/counterparties", permission: "counterparties.manage" },
  { prefix: "/finance", permission: "finance.manage" },
  { prefix: "/accounts", permission: "accounts.manage" },
];

const NAV_KEY_PERMISSION_MAP: Partial<Record<string, PermissionCode>> = {
  inventory: "inventory.manage",
  reference: "inventory.manage",
  stock: "inventory.manage",
  "stock-in": "purchase.manage",
  "stock-out": "sales.manage",
  wholesale: "sales.manage",
  counterparties: "counterparties.manage",
  finance: "finance.manage",
  accounts: "accounts.manage",
  "system-users": "users.manage",
};

export function hasPermission(
  user: Pick<User, "permissions"> | null | undefined,
  permission: PermissionCode
): boolean {
  return Boolean(user?.permissions.includes(permission));
}

export function hasAnyPermission(
  user: Pick<User, "permissions"> | null | undefined,
  permissions: PermissionCode[]
): boolean {
  if (!user) return false;
  return permissions.some((permission) => user.permissions.includes(permission));
}

export function getRequiredPermissionForPath(pathname: string): PermissionCode | null {
  for (const rule of PATH_PERMISSION_RULES) {
    if (pathname === rule.prefix || pathname.startsWith(`${rule.prefix}/`)) {
      return rule.permission;
    }
  }
  return null;
}

export function canAccessPath(user: Pick<User, "permissions"> | null | undefined, pathname: string): boolean {
  const requiredPermission = getRequiredPermissionForPath(pathname);
  if (!requiredPermission) return true;
  return hasPermission(user, requiredPermission);
}

export function canAccessNavKey(user: Pick<User, "permissions"> | null | undefined, key: string): boolean {
  const requiredPermission = NAV_KEY_PERMISSION_MAP[key];
  if (!requiredPermission) return true;
  return hasPermission(user, requiredPermission);
}
