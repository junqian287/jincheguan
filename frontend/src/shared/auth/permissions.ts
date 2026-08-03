"use client";

import type { PermissionCode, User, UserRole } from "@/shared/auth/types/user";
import { isPlatformRoute } from "@/shared/platform/routing";

export const ALL_PERMISSION_CODES: PermissionCode[] = [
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
];

export const ROLE_OPTIONS: UserRole[] = ["超级管理员", "店长", "销售", "财务", "仓管"];

export const ROLE_PERMISSION_PRESETS: Record<UserRole, PermissionCode[]> = {
  超级管理员: ALL_PERMISSION_CODES,
  店长: [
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
  ],
  销售: ["counterparties.manage", "sales.manage", "inspection.manage"],
  财务: ["finance.manage", "accounts.manage", "cost.view", "profit.view"],
  仓管: ["inventory.manage", "purchase.submit"],
};

export const PERMISSION_OPTIONS: Array<{
  code: PermissionCode;
  label: string;
  description: string;
}> = [
  { code: "users.manage", label: "公司账号", description: "员工账号与授权" },
  { code: "warehouses.manage", label: "仓库设置", description: "存货仓库维护" },
  { code: "business_settings.manage", label: "经营参数", description: "分类和付款方式" },
  { code: "audit.view", label: "操作审计", description: "审计记录查看" },
  { code: "inventory.manage", label: "商品库存", description: "商品资料和库存" },
  { code: "counterparties.manage", label: "往来对象", description: "客户供应商资料" },
  { code: "purchase.manage", label: "采购管理", description: "采购和入库完整权限" },
  { code: "purchase.submit", label: "入库提交", description: "录入车辆并提交审核" },
  { code: "purchase.approve", label: "入库审核", description: "审核入库单并确认入库" },
  { code: "sales.manage", label: "销售出库", description: "销售和出库单据" },
  { code: "finance.manage", label: "经营收支", description: "收支记录" },
  { code: "accounts.manage", label: "资金账户", description: "账户和流水" },
  { code: "inspection.manage", label: "验车", description: "验车任务" },
  { code: "cost.view", label: "成本查看", description: "进价、成本和采购金额" },
  { code: "profit.view", label: "利润查看", description: "利润报表和毛利" },
];

export const ROLE_DESCRIPTIONS: Record<UserRole, string> = {
  超级管理员: "可管理公司账号、经营参数、审计和全部业务模块。",
  店长: "可处理门店日常经营、财务和仓库，但不能维护系统账号与经营参数。",
  销售: "可处理销售单据和往来客户，不显示采购、财务和仓库设置。",
  财务: "可处理经营收支和资金账户，不显示销售、采购和库存模块。",
  仓管: "可处理车型、库存和入库提交，不显示进价、销售和财务模块。",
};

type PermissionRule = PermissionCode | PermissionCode[];

const PATH_PERMISSION_RULES: Array<{ prefix: string; permission: PermissionRule }> = [
  { prefix: "/dashboard", permission: "finance.manage" },
  { prefix: "/assistant/runs", permission: "audit.view" },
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
  { prefix: "/purchase-documents", permission: ["purchase.manage", "purchase.submit", "purchase.approve"] },
  { prefix: "/stock-in", permission: ["purchase.manage", "purchase.submit", "purchase.approve"] },
  { prefix: "/stock-out", permission: "sales.manage" },
  { prefix: "/vehicle-status", permission: "sales.manage" },
  { prefix: "/profit", permission: "profit.view" },
  { prefix: "/wholesale-out", permission: "sales.manage" },
  { prefix: "/sales-return", permission: "sales.manage" },
  { prefix: "/wholesale-return", permission: "sales.manage" },
  { prefix: "/sales-exchange", permission: "sales.manage" },
  { prefix: "/wholesale-exchange", permission: "sales.manage" },
  { prefix: "/sales-documents", permission: "sales.manage" },
  { prefix: "/wholesale-documents", permission: "sales.manage" },
  { prefix: "/inspection", permission: "inspection.manage" },
  { prefix: "/counterparties", permission: "counterparties.manage" },
  { prefix: "/finance", permission: "finance.manage" },
  { prefix: "/accounts", permission: "accounts.manage" },
];

const NAV_KEY_PERMISSION_MAP: Partial<Record<string, PermissionRule>> = {
  inventory: "inventory.manage",
  reference: "inventory.manage",
  stock: "inventory.manage",
  "stock-in": ["purchase.manage", "purchase.submit", "purchase.approve"],
  "stock-out": "sales.manage",
  "vehicle-status": "sales.manage",
  profit: "profit.view",
  wholesale: "sales.manage",
  inspection: "inspection.manage",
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
      return Array.isArray(rule.permission) ? rule.permission[0] : rule.permission;
    }
  }
  return null;
}

export function canAccessPath(
  user: Pick<User, "permissions" | "is_platform_admin"> | null | undefined,
  pathname: string
): boolean {
  if (isPlatformRoute(pathname)) {
    return Boolean(user?.is_platform_admin);
  }
  const matchedRule = PATH_PERMISSION_RULES.find(
    (rule) => pathname === rule.prefix || pathname.startsWith(`${rule.prefix}/`)
  );
  if (!matchedRule) return true;
  const requiredPermissions = Array.isArray(matchedRule.permission)
    ? matchedRule.permission
    : [matchedRule.permission];
  return hasAnyPermission(user, requiredPermissions);
}

export function canAccessNavKey(
  user: Pick<User, "permissions" | "is_platform_admin"> | null | undefined,
  key: string
): boolean {
  if (key === "reference") {
    return hasAnyPermission(user, ["inventory.manage", "counterparties.manage"]);
  }

  if (key === "finance") {
    return hasAnyPermission(user, ["finance.manage", "accounts.manage", "profit.view"]);
  }

  const requiredPermission = NAV_KEY_PERMISSION_MAP[key];
  if (!requiredPermission) return true;
  return Array.isArray(requiredPermission)
    ? hasAnyPermission(user, requiredPermission)
    : hasPermission(user, requiredPermission);
}
