import type { ComponentType } from "react";
import type { LucideProps } from "lucide-react";
import {
  BriefcaseBusiness,
  ClipboardList,
  FileSearch,
  User,
} from "lucide-react";
import {
  INVENTORY_GROUP,
  NAV_ITEM_MAP,
  PURCHASE_GROUP,
  REFERENCE_GROUP,
  SALES_GROUP,
  STOCK_GROUP,
  WHOLESALE_GROUP,
} from "@/shared/layout/navigationConfig";

export type WorkspaceTabIcon = ComponentType<LucideProps>;

export interface WorkspaceTabInfo {
  href: string;
  label: string;
  icon: WorkspaceTabIcon;
  pinned?: boolean;
}

const groupedRoutes: WorkspaceTabInfo[] = [
  ...INVENTORY_GROUP.children.map((item) => ({
    href: item.href,
    label: `${INVENTORY_GROUP.label}${item.label}`,
    icon: item.icon,
  })),
  ...REFERENCE_GROUP.children.map((item) => ({
    href: item.href,
    label: item.label,
    icon: item.icon,
  })),
  ...PURCHASE_GROUP.children.map((item) => ({
    href: item.href,
    label: `${PURCHASE_GROUP.label}${item.label}`,
    icon: item.icon,
  })),
  ...SALES_GROUP.children.map((item) => ({
    href: item.href,
    label: `${SALES_GROUP.label}${item.label}`,
    icon: item.icon,
  })),
  ...WHOLESALE_GROUP.children.map((item) => ({
    href: item.href,
    label: `${WHOLESALE_GROUP.label}${item.label}`,
    icon: item.icon,
  })),
  ...STOCK_GROUP.children.map((item) => ({
    href: item.href,
    label: item.label,
    icon: item.icon,
  })),
];

const directRoutes: WorkspaceTabInfo[] = [
  {
    href: NAV_ITEM_MAP.dashboard.href,
    label: NAV_ITEM_MAP.dashboard.label,
    icon: NAV_ITEM_MAP.dashboard.icon,
    pinned: true,
  },
  {
    href: NAV_ITEM_MAP.counterparties.href,
    label: NAV_ITEM_MAP.counterparties.label,
    icon: NAV_ITEM_MAP.counterparties.icon,
  },
  {
    href: NAV_ITEM_MAP.inspection.href,
    label: NAV_ITEM_MAP.inspection.label,
    icon: NAV_ITEM_MAP.inspection.icon,
  },
  {
    href: NAV_ITEM_MAP["vehicle-status"].href,
    label: NAV_ITEM_MAP["vehicle-status"].label,
    icon: NAV_ITEM_MAP["vehicle-status"].icon,
  },
  {
    href: NAV_ITEM_MAP.finance.href,
    label: NAV_ITEM_MAP.finance.label,
    icon: NAV_ITEM_MAP.finance.icon,
  },
  {
    href: NAV_ITEM_MAP.accounts.href,
    label: NAV_ITEM_MAP.accounts.label,
    icon: NAV_ITEM_MAP.accounts.icon,
  },
  {
    href: NAV_ITEM_MAP["system-users"].href,
    label: NAV_ITEM_MAP["system-users"].label,
    icon: NAV_ITEM_MAP["system-users"].icon,
  },
  {
    href: NAV_ITEM_MAP.settings.href,
    label: NAV_ITEM_MAP.settings.label,
    icon: NAV_ITEM_MAP.settings.icon,
  },
  {
    href: "/settings/business",
    label: "经营参数",
    icon: BriefcaseBusiness,
  },
  {
    href: "/settings/warehouses",
    label: "仓库设置",
    icon: STOCK_GROUP.icon,
  },
  {
    href: "/audit-logs",
    label: "审计日志",
    icon: FileSearch,
  },
  {
    href: "/profile",
    label: "个人资料",
    icon: User,
  },
  {
    href: "/inventory",
    label: "商品信息",
    icon: NAV_ITEM_MAP.inventory.icon,
  },
  {
    href: "/purchase-documents",
    label: "采购单据",
    icon: ClipboardList,
  },
  {
    href: "/sales-documents",
    label: "销售单据",
    icon: ClipboardList,
  },
];

export const WORKSPACE_TAB_REGISTRY = [...directRoutes, ...groupedRoutes] as const;

export function normalizeTabHref(href: string) {
  return href.split("#")[0] || "/dashboard";
}

export function getPathFromTabHref(href: string) {
  return normalizeTabHref(href).split("?")[0] || "/dashboard";
}

export function getWorkspaceTabInfo(pathname: string): WorkspaceTabInfo | null {
  const exact = WORKSPACE_TAB_REGISTRY.find((item) => item.href === pathname);
  if (exact) return exact;

  const prefix = [...WORKSPACE_TAB_REGISTRY]
    .filter((item) => pathname.startsWith(`${item.href}/`))
    .sort((a, b) => b.href.length - a.href.length)[0];

  if (!prefix) return null;
  return prefix;
}
