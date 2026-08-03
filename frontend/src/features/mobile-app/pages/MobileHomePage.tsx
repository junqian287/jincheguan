"use client";

import Link from "next/link";
import { useMemo } from "react";
import { useAuth } from "@/shared/auth";
import {
  getMobileHomeShortcuts,
  getMobilePermissionLabels,
} from "@/features/mobile-app/lib/navigation";
import {
  MaterialSymbol,
  MobilePageIntro,
  MobileSectionHeading,
  MobileStatusPill,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

const SHORTCUT_SYMBOLS: Record<string, string> = {
  "photo-stock-in": "add_a_photo",
  "stock-out": "local_shipping",
  "frame-search": "qr_code_scanner",
  "stock-search": "inventory_2",
  payment: "account_balance_wallet",
};

export function MobileHomePage() {
  const { user } = useAuth();
  const shortcuts = useMemo(() => getMobileHomeShortcuts(user).slice(0, 5), [user]);
  const permissionLabels = useMemo(() => getMobilePermissionLabels(user), [user]);
  const displayName = user?.real_name || user?.username || "伙伴";

  return (
    <div className="space-y-5">
      <MobilePageIntro
        eyebrow={user?.company_name || "门店经营"}
        title={`早上好，${displayName}`}
        description="今天也一起把每一台车管清楚。"
        action={
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-[#e9f0fb] text-[#244f8f]">
            <MaterialSymbol name="person" size={22} filled />
          </span>
        }
      />

      <MobileSurface className="overflow-hidden p-4">
        <MobileSectionHeading title="快捷操作" meta="按当前权限显示" />
        <div className="mt-4 grid grid-cols-5 gap-1">
          {shortcuts.map((item) => (
            <Link
              key={item.key}
              href={item.href}
              className="group flex min-h-[74px] flex-col items-center justify-start gap-2 rounded-[12px] px-1 py-2.5 text-center text-[11px] font-medium text-[#465166] transition hover:bg-[#f5f7fa]"
            >
              <span className="grid h-9 w-9 place-items-center rounded-[11px] bg-[#eef3fb] text-[#315b9a] transition group-hover:bg-[#e4ecf8]">
                <MaterialSymbol name={SHORTCUT_SYMBOLS[item.key] || "apps"} size={20} />
              </span>
              <span className="leading-4">{item.label}</span>
            </Link>
          ))}
        </div>
      </MobileSurface>

      <section className="space-y-3">
        <MobileSectionHeading title="今天要处理" meta="进入业务后查看实时数量" />
        <div className="grid gap-2">
          <ActionRow
            icon="input"
            title="采购入库"
            text="拍照识别车辆并提交入库审核"
            href="/mobile-app/purchase/stock-in"
          />
          <ActionRow
            icon="local_shipping"
            title="销售与交付"
            text="完成出库，跟进验车和上牌状态"
            href="/mobile-app/vehicle-status"
          />
          <ActionRow
            icon="payments"
            title="收支核对"
            text="查看门店经营收支和资金账户"
            href="/mobile-app/finance/records"
          />
        </div>
      </section>

      <MobileSurface className="p-4">
        <MobileSectionHeading title="当前权限" meta={`${user?.permissions.length ?? 0} 项授权`} />
        <div className="mt-3 flex flex-wrap gap-2">
          {(permissionLabels.length > 0 ? permissionLabels : ["基础访问"]).map((label) => (
            <MobileStatusPill key={label} tone="blue">
              {label}
            </MobileStatusPill>
          ))}
        </div>
      </MobileSurface>
    </div>
  );
}

function ActionRow({
  icon,
  title,
  text,
  href,
}: {
  icon: string;
  title: string;
  text: string;
  href: string;
}) {
  return (
    <Link
      href={href}
      className="flex items-center gap-3 rounded-[16px] border border-[#e4e8ef] bg-white p-3.5 transition hover:border-[#ccd6e5]"
    >
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-[12px] bg-[#f1f4f8] text-[#465a78]">
        <MaterialSymbol name={icon} size={21} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[14px] font-semibold text-[#263147]">{title}</span>
        <span className="mt-0.5 block truncate text-[11px] text-[#7a8394]">{text}</span>
      </span>
      <MaterialSymbol name="chevron_right" size={21} className="text-[#9aa3b1]" />
    </Link>
  );
}
