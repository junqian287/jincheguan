import {
  Package,
  Warehouse,
  PackagePlus,
  PackageMinus,
  FileText,
  RefreshCcw,
  Wallet,
  ShoppingCart,
  Shield,
  Undo2,
  Users,
  Settings,
} from "lucide-react";

export const NAV_ITEM_MAP = {
  inventory: { href: "/inventory", label: "车型管理", icon: Package },
  counterparties: { href: "/counterparties", label: "往来对象管理", icon: Users },
  stock: { href: "/stock", label: "库存管理", icon: Warehouse },
  "stock-in": { href: "/stock-in", label: "采购", icon: PackagePlus },
  finance: { href: "/finance", label: "经营收支", icon: Wallet },
  accounts: { href: "/accounts", label: "账号管理", icon: Shield },
  settings: { href: "/settings", label: "设置", icon: Settings },
} as const;

export const SALES_GROUP = {
  key: "sales",
  label: "销售",
  icon: ShoppingCart,
  children: [
    { href: "/stock-out", label: "出库", icon: PackageMinus },
    { href: "/sales-return", label: "退货", icon: Undo2 },
    { href: "/sales-exchange", label: "换货", icon: RefreshCcw },
  ],
} as const;

export const PURCHASE_GROUP = {
  key: "purchase",
  label: "采购",
  icon: PackagePlus,
  children: [
    { href: "/stock-in", label: "入库", icon: PackagePlus },
    { href: "/purchase-return", label: "退货", icon: Undo2 },
    { href: "/purchase-exchange", label: "换货", icon: RefreshCcw },
    { href: "/purchase-documents", label: "单据", icon: FileText },
  ],
} as const;

export const NAV_GROUP_BY_KEY = {
  "stock-in": PURCHASE_GROUP,
  "stock-out": SALES_GROUP,
} as const;

export const DEFAULT_NAV_KEYS = [
  "inventory",
  "counterparties",
  "stock",
  "stock-in",
  "stock-out",
  "finance",
  "accounts",
  "settings",
] as const;
