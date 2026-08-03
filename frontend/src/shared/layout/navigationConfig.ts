import {
  LayoutDashboard,
  Battery,
  Boxes,
  ClipboardCheck,
  Package,
  Warehouse,
  PackagePlus,
  ShoppingBag,
  PackageMinus,
  FileText,
  ListChecks,
  RefreshCcw,
  Wallet,
  ShoppingCart,
  Shield,
  Undo2,
  Users,
  Settings,
  Wrench,
  Database,
  Palette,
  Tags,
  TrendingUp,
} from "lucide-react";

export const NAV_ITEM_MAP = {
  dashboard: { href: "/dashboard", label: "经营总览", icon: LayoutDashboard },
  inventory: { href: "/inventory", label: "商品", icon: Package },
  counterparties: { href: "/counterparties", label: "往来对象", icon: Users },
  inspection: { href: "/inspection", label: "验车", icon: ClipboardCheck },
  stock: { href: "/stock", label: "库存", icon: Warehouse },
  "stock-in": { href: "/stock-in", label: "采购", icon: PackagePlus },
  "vehicle-status": { href: "/vehicle-status", label: "车辆状态", icon: ListChecks },
  profit: { href: "/profit", label: "利润", icon: TrendingUp },
  finance: { href: "/finance", label: "经营收支", icon: Wallet },
  accounts: { href: "/accounts", label: "资金账户", icon: Wallet },
  "system-users": { href: "/system-users", label: "系统账号", icon: Shield },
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
    { href: "/sales-documents", label: "单据", icon: FileText },
  ],
} as const;

export const WHOLESALE_GROUP = {
  key: "wholesale",
  label: "批发",
  icon: ShoppingBag,
  children: [
    { href: "/wholesale-out", label: "出库", icon: PackageMinus },
    { href: "/wholesale-return", label: "退货", icon: Undo2 },
    { href: "/wholesale-exchange", label: "换货", icon: RefreshCcw },
    { href: "/wholesale-documents", label: "单据", icon: FileText },
  ],
} as const;

export const INVENTORY_GROUP = {
  key: "inventory",
  label: "商品",
  icon: Package,
  children: [
    { href: "/inventory/vehicles", label: "车型", icon: Package },
    { href: "/inventory/accessories", label: "配件", icon: Wrench },
    { href: "/inventory/batteries", label: "电瓶", icon: Battery },
  ],
} as const;

export const REFERENCE_GROUP = {
  key: "reference",
  label: "资料",
  icon: Database,
  children: [
    { href: "/reference/brands", label: "品牌管理", icon: Tags },
    { href: "/reference/color-groups", label: "颜色管理", icon: Palette },
    { href: "/counterparties", label: "往来对象", icon: Users },
  ],
} as const;

export const STOCK_GROUP = {
  key: "stock",
  label: "库存",
  icon: Warehouse,
  children: [
    { href: "/stock", label: "库存查看", icon: Boxes },
    { href: "/stock/warehouses", label: "存货仓库", icon: Warehouse },
  ],
} as const;

export const FINANCE_GROUP = {
  key: "finance",
  label: "财务",
  icon: Wallet,
  children: [
    { href: "/finance", label: "经营收支", icon: FileText },
    { href: "/accounts", label: "资金账户", icon: Wallet },
    { href: "/profit", label: "利润", icon: TrendingUp },
  ],
} as const;

export const PURCHASE_GROUP = {
  key: "purchase",
  label: "采购",
  icon: PackagePlus,
  children: [
    { href: "/purchase-order", label: "下单", icon: ShoppingBag },
    { href: "/stock-in", label: "入库", icon: PackagePlus },
    { href: "/purchase-return", label: "退货", icon: Undo2 },
    { href: "/purchase-exchange", label: "换货", icon: RefreshCcw },
    { href: "/purchase-documents", label: "单据", icon: FileText },
  ],
} as const;

export const SETTINGS_GROUP = {
  key: "settings",
  label: "设置",
  icon: Settings,
  children: [
    { href: "/settings", label: "设置中心", icon: Settings },
    { href: "/system-users", label: "系统账号", icon: Shield },
  ],
} as const;

export const NAV_GROUP_BY_KEY = {
  inventory: INVENTORY_GROUP,
  reference: REFERENCE_GROUP,
  stock: STOCK_GROUP,
  "stock-in": PURCHASE_GROUP,
  "stock-out": SALES_GROUP,
  finance: FINANCE_GROUP,
} as const;

export const DEFAULT_NAV_KEYS = [
  "dashboard",
  "inventory",
  "reference",
  "stock",
  "stock-in",
  "stock-out",
  "vehicle-status",
  "inspection",
  "finance",
] as const;
