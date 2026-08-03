import {
  BarChart3,
  Boxes,
  Camera,
  ClipboardCheck,
  FileText,
  HandCoins,
  Home,
  ListChecks,
  Package,
  PackageMinus,
  PackagePlus,
  Search,
  Settings,
  Shield,
  Sparkles,
  UserRound,
  Users,
  Wallet,
  Warehouse,
  type LucideIcon,
} from "lucide-react";
import { canAccessPath, hasAnyPermission, hasPermission } from "@/shared/auth/permissions";
import type { PermissionCode, User } from "@/shared/auth/types/user";

type MobileUser = Pick<User, "permissions" | "is_platform_admin"> | null | undefined;

export interface MobileNavItem {
  key: string;
  label: string;
  href: string;
  icon: LucideIcon;
  permission?: PermissionCode | PermissionCode[];
}

export interface MobileModuleGroup {
  key: string;
  label: string;
  items: MobileNavItem[];
}

export const MOBILE_TABS: MobileNavItem[] = [
  { key: "home", label: "首页", href: "/mobile-app", icon: Home },
  { key: "business", label: "业务", href: "/mobile-app?tab=business", icon: ClipboardCheck },
  { key: "stock", label: "库存", href: "/mobile-app/inventory/stock", icon: Warehouse },
  { key: "reports", label: "报表", href: "/mobile-app?tab=reports", icon: BarChart3 },
  { key: "mine", label: "我的", href: "/mobile-app?tab=mine", icon: UserRound },
];

export const MOBILE_HOME_SHORTCUTS: MobileNavItem[] = [
  {
    key: "photo-stock-in",
    label: "拍照入库",
    href: "/mobile-app/purchase/stock-in",
    icon: Camera,
    permission: ["purchase.submit", "purchase.manage"],
  },
  {
    key: "stock-out",
    label: "销售出库",
    href: "/mobile-app/sales/stock-out",
    icon: PackageMinus,
    permission: "sales.manage",
  },
  {
    key: "frame-search",
    label: "查车架号",
    href: "/mobile-app/search?scope=frame",
    icon: Search,
    permission: ["inventory.manage", "sales.manage", "purchase.submit", "purchase.manage"],
  },
  {
    key: "stock-search",
    label: "查库存",
    href: "/mobile-app/inventory/stock",
    icon: Boxes,
    permission: "inventory.manage",
  },
  {
    key: "payment",
    label: "收付款",
    href: "/mobile-app/finance/records",
    icon: HandCoins,
    permission: "finance.manage",
  },
];

export const MOBILE_MODULE_GROUPS: MobileModuleGroup[] = [
  {
    key: "catalog-stock",
    label: "商品与库存",
    items: [
      {
        key: "catalog",
        label: "商品档案",
        href: "/mobile-app/catalog",
        icon: Package,
        permission: "inventory.manage",
      },
      {
        key: "stock",
        label: "库存查看",
        href: "/mobile-app/inventory/stock",
        icon: Boxes,
        permission: "inventory.manage",
      },
      {
        key: "warehouses",
        label: "仓库管理",
        href: "/mobile-app/settings/warehouses",
        icon: Warehouse,
        permission: "warehouses.manage",
      },
    ],
  },
  {
    key: "purchase",
    label: "采购",
    items: [
      {
        key: "purchase-order",
        label: "采购下单",
        href: "/mobile-app/purchase/orders",
        icon: FileText,
        permission: "purchase.manage",
      },
      {
        key: "stock-in",
        label: "采购入库",
        href: "/mobile-app/purchase/stock-in",
        icon: PackagePlus,
        permission: ["purchase.submit", "purchase.approve", "purchase.manage"],
      },
      {
        key: "purchase-after-sales",
        label: "采购退换",
        href: "/mobile-app/purchase/after-sales",
        icon: ListChecks,
        permission: "purchase.manage",
      },
    ],
  },
  {
    key: "sales",
    label: "销售",
    items: [
      {
        key: "sales-stock-out",
        label: "销售出库",
        href: "/mobile-app/sales/stock-out",
        icon: PackageMinus,
        permission: "sales.manage",
      },
      {
        key: "sales-after-sales",
        label: "销售退换",
        href: "/mobile-app/sales/after-sales",
        icon: ListChecks,
        permission: "sales.manage",
      },
      {
        key: "wholesale",
        label: "批发业务",
        href: "/mobile-app/sales/wholesale",
        icon: PackageMinus,
        permission: "sales.manage",
      },
      {
        key: "vehicle-status",
        label: "车辆状态",
        href: "/mobile-app/vehicle-status",
        icon: ClipboardCheck,
        permission: "sales.manage",
      },
    ],
  },
  {
    key: "finance-reporting",
    label: "财务与报表",
    items: [
      {
        key: "counterparties",
        label: "往来对象",
        href: "/mobile-app/counterparties",
        icon: Users,
        permission: "counterparties.manage",
      },
      {
        key: "finance",
        label: "财务收支",
        href: "/mobile-app/finance/records",
        icon: Wallet,
        permission: "finance.manage",
      },
      {
        key: "accounts",
        label: "资金账户",
        href: "/mobile-app/finance/accounts",
        icon: Wallet,
        permission: "accounts.manage",
      },
      {
        key: "reports",
        label: "经营报表",
        href: "/mobile-app/reports",
        icon: BarChart3,
        permission: ["finance.manage", "profit.view"],
      },
    ],
  },
  {
    key: "operations-settings",
    label: "运营与设置",
    items: [
      {
        key: "inspection",
        label: "验车上牌",
        href: "/mobile-app/inspection",
        icon: ClipboardCheck,
        permission: "inspection.manage",
      },
      {
        key: "users",
        label: "员工权限",
        href: "/mobile-app/settings/users",
        icon: Shield,
        permission: "users.manage",
      },
      {
        key: "audit",
        label: "操作审计",
        href: "/mobile-app/settings/audit",
        icon: ListChecks,
        permission: "audit.view",
      },
      {
        key: "settings",
        label: "经营设置",
        href: "/mobile-app/settings",
        icon: Settings,
        permission: "business_settings.manage",
      },
      {
        key: "assistant",
        label: "AI 助手",
        href: "/mobile-app/assistant",
        icon: Sparkles,
      },
    ],
  },
];

function canAccessMobileItem(user: MobileUser, item: MobileNavItem) {
  if (!item.permission) {
    return canAccessPath(user, item.href.replace("/mobile-app", "") || "/dashboard");
  }

  const permissions = Array.isArray(item.permission) ? item.permission : [item.permission];
  return hasAnyPermission(user, permissions);
}

export function getVisibleMobileModules(user: MobileUser): MobileModuleGroup[] {
  return MOBILE_MODULE_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => canAccessMobileItem(user, item)),
  })).filter((group) => group.items.length > 0);
}

export function getMobileHomeShortcuts(user: MobileUser): MobileNavItem[] {
  return MOBILE_HOME_SHORTCUTS.filter((item) => canAccessMobileItem(user, item));
}

export function getVisibleMobileTabs(user: MobileUser): MobileNavItem[] {
  const hasBusinessModules = getVisibleMobileModules(user).length > 0;

  return MOBILE_TABS.filter((item) => {
    if (item.key === "home" || item.key === "mine") return true;
    if (item.key === "business") return hasBusinessModules;
    if (item.key === "stock") return hasPermission(user, "inventory.manage");
    if (item.key === "reports") {
      return hasAnyPermission(user, ["finance.manage", "profit.view"]);
    }
    return false;
  });
}

export function getMobilePermissionLabels(user: MobileUser): string[] {
  if (!user) return [];

  const labels: string[] = [];
  if (hasPermission(user, "inventory.manage")) labels.push("商品库存");
  if (hasAnyPermission(user, ["purchase.submit", "purchase.approve", "purchase.manage"])) {
    labels.push("采购入库");
  }
  if (hasPermission(user, "sales.manage")) labels.push("销售出库");
  if (hasAnyPermission(user, ["finance.manage", "accounts.manage"])) labels.push("财务");
  if (hasPermission(user, "users.manage")) labels.push("员工管理");
  return labels;
}
