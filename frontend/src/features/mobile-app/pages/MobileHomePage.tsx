"use client";

import Link from "next/link";
import { AlertCircle, ArrowRight } from "lucide-react";
import { useMemo } from "react";
import { useAuth } from "@/shared/auth";
import {
  getMobileHomeShortcuts,
  getMobilePermissionLabels,
  getVisibleMobileModules,
} from "@/features/mobile-app/lib/navigation";

export function MobileHomePage() {
  const { user } = useAuth();
  const shortcuts = useMemo(() => getMobileHomeShortcuts(user), [user]);
  const modules = useMemo(() => getVisibleMobileModules(user), [user]);
  const permissionLabels = useMemo(() => getMobilePermissionLabels(user), [user]);

  return (
    <div className="space-y-5">
      <section className="space-y-3">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[16px] font-semibold">快捷操作</h2>
          <span className="text-[12px] text-[#64748b]">按权限显示</span>
        </div>
        <div className="grid grid-cols-5 gap-2">
          {shortcuts.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.key}
                href={item.href}
                className="flex min-h-[68px] flex-col items-center justify-center gap-1 rounded-lg border border-[#e5e7eb] bg-white text-center text-[11px] font-medium text-[#1f2937]"
              >
                <Icon size={19} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </section>

      <section className="rounded-xl border border-[#dbeafe] bg-[#eff6ff] p-4">
        <div className="mb-3 flex items-center gap-2">
          <AlertCircle size={17} />
          <h2 className="text-[16px] font-semibold">待办</h2>
        </div>
        <div className="space-y-2">
          <TodoRow label="待审核入库" href="/mobile-app/purchase/stock-in?status=pending" />
          <TodoRow label="待收款 / 待付款" href="/mobile-app/finance/records?status=open" />
          <TodoRow label="待处理验车上牌" href="/mobile-app/inspection?status=pending" />
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="px-1 text-[16px] font-semibold">我的业务权限</h2>
        <div className="flex flex-wrap gap-2">
          {(permissionLabels.length > 0 ? permissionLabels : ["基础访问"]).map((label) => (
            <span key={label} className="rounded-full border border-[#e5e7eb] bg-white px-3 py-1 text-[12px]">
              {label}
            </span>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="px-1 text-[16px] font-semibold">全部模块</h2>
        {modules.map((group) => (
          <div key={group.key} className="space-y-2">
            <div className="px-1 text-[13px] font-medium text-[#64748b]">{group.label}</div>
            <div className="grid grid-cols-2 gap-2">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="flex items-center gap-2 rounded-lg border border-[#e5e7eb] bg-white px-3 py-3 text-[13px] font-medium text-[#1f2937]"
                  >
                    <Icon size={17} />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}

function TodoRow({ label, href }: { label: string; href: string }) {
  return (
    <Link
      href={href}
      className="flex items-center justify-between rounded-lg bg-white px-3 py-3 text-[13px]"
    >
      <span>{label}</span>
      <ArrowRight size={16} />
    </Link>
  );
}
