"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo } from "react";
import { useAuth } from "@/shared/auth";
import { PERMISSION_OPTIONS } from "@/shared/auth/permissions";
import { getVisibleMobileModules } from "@/features/mobile-app/lib/navigation";
import { MobileHomePage } from "@/features/mobile-app/pages/MobileHomePage";
import { MobileReportsPage } from "@/features/mobile-app/pages/MobileReportsPage";
import {
  MaterialSymbol,
  MobileButton,
  MobilePageIntro,
  MobileSectionHeading,
  MobileStatusPill,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

const MODULE_SYMBOLS: Record<string, string> = {
  catalog: "two_wheeler",
  stock: "inventory_2",
  warehouses: "warehouse",
  "purchase-order": "description",
  "stock-in": "input",
  "purchase-after-sales": "assignment_return",
  "sales-stock-out": "local_shipping",
  "sales-after-sales": "keyboard_return",
  wholesale: "conveyor_belt",
  "vehicle-status": "fact_check",
  counterparties: "group",
  finance: "payments",
  accounts: "account_balance_wallet",
  reports: "analytics",
  inspection: "verified",
  users: "manage_accounts",
  audit: "history",
  settings: "settings",
  assistant: "auto_awesome",
};

export function MobileRootPage() {
  const searchParams = useSearchParams();
  const tab = searchParams.get("tab") || "home";

  if (tab === "business") return <MobileBusinessCenterPage />;
  if (tab === "reports") return <MobileReportsPage />;
  if (tab === "mine") return <MobileMinePage />;
  return <MobileHomePage />;
}

function MobileBusinessCenterPage() {
  const { user } = useAuth();
  const modules = useMemo(() => getVisibleMobileModules(user), [user]);

  return (
    <div className="space-y-5">
      <MobilePageIntro
        eyebrow="全部功能"
        title="业务中心"
        description="这里只显示当前账号已授权的业务入口。"
      />
      {modules.map((group) => (
        <section key={group.key} className="space-y-3">
          <MobileSectionHeading title={group.label} meta={`${group.items.length} 项`} />
          <MobileSurface className="grid grid-cols-2 overflow-hidden">
            {group.items.map((item, index) => (
              <Link
                key={item.key}
                href={item.href}
                className={[
                  "flex min-h-[82px] items-center gap-3 p-4 transition hover:bg-[#f7f9fc]",
                  index % 2 === 0 ? "border-r border-[#edf0f4]" : "",
                  index >= 2 ? "border-t border-[#edf0f4]" : "",
                ].join(" ")}
              >
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-[12px] bg-[#eef3fb] text-[#315b9a]">
                  <MaterialSymbol name={MODULE_SYMBOLS[item.key] || "apps"} size={21} />
                </span>
                <span className="text-[13px] font-semibold text-[#344054]">{item.label}</span>
              </Link>
            ))}
          </MobileSurface>
        </section>
      ))}
    </div>
  );
}

function MobileMinePage() {
  const { user, logout } = useAuth();
  const visiblePermissions = PERMISSION_OPTIONS.filter((item) =>
    user?.permissions.includes(item.code)
  );

  return (
    <div className="space-y-5">
      <MobileSurface className="p-5">
        <div className="flex items-center gap-4">
          <span className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-[#e9f0fb] text-[#244f8f]">
            <MaterialSymbol name="person" size={29} filled />
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-[20px] font-semibold tracking-[-0.02em] text-[#172033]">
              {user?.real_name || user?.username}
            </h1>
            <p className="mt-1 truncate text-[12px] text-[#7a8394]">
              {user?.company_name || "未设置公司名称"} · {user?.role}
            </p>
          </div>
          <MobileStatusPill tone={user?.status === "启用" ? "green" : "neutral"}>
            {user?.status || "未知"}
          </MobileStatusPill>
        </div>
      </MobileSurface>

      <section className="space-y-3">
        <MobileSectionHeading title="账号与管理" />
        <MobileSurface className="overflow-hidden">
          <InfoRow icon="badge" label="登录账号" value={user?.username || "—"} />
          <InfoRow icon="phone" label="手机号" value={user?.phone || "未填写"} />
          {user?.permissions.includes("users.manage") ? (
            <Link
              href="/mobile-app/settings/users"
              className="flex min-h-14 items-center gap-3 border-t border-[#edf0f4] px-4"
            >
              <MaterialSymbol name="manage_accounts" size={21} className="text-[#50617b]" />
              <span className="flex-1 text-[13px] font-medium text-[#344054]">员工与权限</span>
              <MaterialSymbol name="chevron_right" size={20} className="text-[#9aa3b1]" />
            </Link>
          ) : null}
        </MobileSurface>
      </section>

      <section className="space-y-3">
        <MobileSectionHeading
          title="我的权限"
          meta={`${visiblePermissions.length}/${PERMISSION_OPTIONS.length}`}
        />
        <MobileSurface className="p-4">
          <div className="flex flex-wrap gap-2">
            {visiblePermissions.length > 0 ? (
              visiblePermissions.map((item) => (
                <MobileStatusPill key={item.code}>{item.label}</MobileStatusPill>
              ))
            ) : (
              <span className="text-[12px] text-[#7a8394]">当前账号仅有基础访问权限</span>
            )}
          </div>
        </MobileSurface>
      </section>

      <MobileSurface className="p-4">
        <div className="flex items-center gap-3 text-[12px] text-[#667085]">
          <MaterialSymbol name="android" size={21} className="text-[#315b9a]" />
          <span className="flex-1">云车管 Android 客户端</span>
          <span>第一版</span>
        </div>
      </MobileSurface>

      <MobileButton
        type="button"
        variant="secondary"
        className="w-full"
        onClick={() => void logout()}
      >
        <MaterialSymbol name="logout" size={19} />
        退出登录
      </MobileButton>
    </div>
  );
}

function InfoRow({ icon, label, value }: { icon: string; label: string; value: string }) {
  return (
    <div className="flex min-h-14 items-center gap-3 px-4">
      <MaterialSymbol name={icon} size={21} className="text-[#50617b]" />
      <span className="flex-1 text-[13px] font-medium text-[#344054]">{label}</span>
      <span className="max-w-[180px] truncate text-[12px] text-[#7a8394]">{value}</span>
    </div>
  );
}
