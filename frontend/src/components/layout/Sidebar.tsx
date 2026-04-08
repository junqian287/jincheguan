"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Package,
  Warehouse,
  PackagePlus,
  Factory,
  ShoppingCart,
  Truck,
  Settings,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "仪表盘", icon: LayoutDashboard },
  { href: "/inventory", label: "商品管理", icon: Package },
  { href: "/stock", label: "库存管理", icon: Warehouse },
  { href: "/stock-in", label: "入库管理", icon: PackagePlus },
  { href: "/production", label: "生产管理", icon: Factory },
  { href: "/orders", label: "订单管理", icon: ShoppingCart },
  { href: "/logistics", label: "物流管理", icon: Truck },
  { href: "/settings", label: "设置", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-[200px] bg-white border-r border-gray-100 flex flex-col">
      {/* Logo */}
      <div className="h-16 flex items-center px-5 border-b border-gray-100">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
            <span className="text-white text-xs font-bold">EV</span>
          </div>
          <div>
            <div className="text-sm font-semibold text-gray-900">EV Precision</div>
            <div className="text-[10px] text-gray-500">企业级 ERP 系统</div>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 py-4 px-3 space-y-0.5">
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors",
                active
                  ? "bg-blue-50 text-blue-600 font-medium"
                  : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
              )}
            >
              <Icon size={18} />
              {label}
            </Link>
          );
        })}
      </nav>

      {/* User */}
      <div className="px-4 py-4 border-t border-gray-100">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center text-xs text-gray-600 font-medium">
            陈
          </div>
          <div>
            <div className="text-xs font-medium text-gray-900">陈学文</div>
            <div className="text-[10px] text-gray-500">库存经理</div>
          </div>
        </div>
      </div>
    </aside>
  );
}
