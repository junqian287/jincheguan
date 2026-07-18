"use client";

import { AlertTriangle, Loader2, Search, ShieldCheck, UserRound } from "lucide-react";
import { useMemo, useState } from "react";
import { useUsers } from "@/shared/auth/hooks/useUsers";
import type { PermissionCode, User } from "@/shared/auth/types/user";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";

const PERMISSION_LABELS: Record<PermissionCode, string> = {
  "users.manage": "员工",
  "warehouses.manage": "仓库",
  "business_settings.manage": "设置",
  "audit.view": "审计",
  "inventory.manage": "库存",
  "counterparties.manage": "往来",
  "purchase.manage": "采购",
  "purchase.submit": "入库提交",
  "purchase.approve": "入库审核",
  "sales.manage": "销售",
  "finance.manage": "财务",
  "accounts.manage": "账户",
  "inspection.manage": "验车",
  "cost.view": "成本",
  "profit.view": "利润",
};

function formatDateTime(value: string | null | undefined) {
  if (!value) return "未登录";
  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function MobileUsersPage() {
  const { user } = useAuth();
  const canManageUsers = hasPermission(user, "users.manage");
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");

  const usersQuery = useUsers(search, canManageUsers);
  const users = useMemo(() => usersQuery.data?.items ?? [], [usersQuery.data?.items]);
  function applySearch() {
    setSearch(searchDraft.trim());
  }

  if (!canManageUsers) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice title="暂无员工权限" text="请联系管理员开通员工管理权限后再查看账号和权限。" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">员工权限</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">查看员工账号、角色和权限范围</div>
        </div>
        <div className="rounded-full bg-[#eef2ff] p-2 text-[#3730a3]">
          <ShieldCheck size={18} />
        </div>
      </header>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索账号、姓名、手机号"
          />
        </div>
        <button type="button" onClick={applySearch} className="h-10 w-full rounded-xl bg-[#111827] text-[13px] font-medium text-white">
          搜索员工
        </button>
      </section>

      <section className="space-y-3 pb-2">
        {usersQuery.isLoading ? (
          <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white py-8 text-[13px] text-[#64748b]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            同步员工中
          </div>
        ) : usersQuery.isError ? (
          <Notice title="员工加载失败" text="请稍后重试，或检查当前账号的员工管理权限。" />
        ) : users.length === 0 ? (
          <Notice title="暂无员工" text="当前筛选条件下没有员工账号。" />
        ) : (
          users.map((item) => <UserCard key={item.id} item={item} />)
        )}
      </section>
    </div>
  );
}

function UserCard({ item }: { item: User }) {
  const permissionLabels = item.permissions.map((permission) => PERMISSION_LABELS[permission] ?? permission);
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#eef2ff] text-[#3730a3]">
          <UserRound size={18} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[15px] font-semibold text-[#111827]">{item.real_name || item.username}</span>
            <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", item.status === "启用" ? "bg-[#ecfdf3] text-[#067647]" : "bg-[#f1f5f9] text-[#64748b]")}>
              {item.status}
            </span>
            {(item.is_company_admin || item.is_platform_admin) ? (
              <span className="rounded-full bg-[#eef2ff] px-2 py-0.5 text-[11px] font-medium text-[#3730a3]">
                管理员
              </span>
            ) : null}
          </div>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {item.username} · {item.role} · {item.phone || "未填手机"}
          </div>
          <div className="mt-1 text-[12px] text-[#64748b]">最近登录：{formatDateTime(item.last_login_at)}</div>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {permissionLabels.length > 0 ? (
          permissionLabels.slice(0, 12).map((label) => (
            <span key={label} className="rounded-full bg-[#f8fafc] px-2 py-1 text-[11px] text-[#475569]">
              {label}
            </span>
          ))
        ) : (
          <span className="rounded-full bg-[#f8fafc] px-2 py-1 text-[11px] text-[#94a3b8]">暂无权限</span>
        )}
        {permissionLabels.length > 12 ? (
          <span className="rounded-full bg-[#f8fafc] px-2 py-1 text-[11px] text-[#475569]">
            +{permissionLabels.length - 12}
          </span>
        ) : null}
      </div>
    </article>
  );
}

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-5 py-8 text-center">
      <AlertTriangle className="mx-auto h-5 w-5 text-[#94a3b8]" />
      <div className="mt-2 text-[13px] font-semibold text-[#111827]">{title}</div>
      <div className="mt-1 text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}
