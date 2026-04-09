"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { KeyRound, Loader2, Plus, Search, Shield } from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import { useCreateUser, useResetUserPassword, useUpdateUser, useUsers } from "@/lib/hooks/useUsers";
import type { User, UserRole, UserStatus } from "@/types/user";

const ROLES: UserRole[] = ["超级管理员", "用户"];
const STATUSES: UserStatus[] = ["启用", "停用"];

type DialogState =
  | { open: false; mode: "create" | "edit" | "reset"; user: null }
  | { open: true; mode: "create" | "edit" | "reset"; user: User | null };

export default function AccountsPage() {
  const { user } = useAuth();
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<DialogState>({ open: false, mode: "create", user: null });
  const canManageAccounts = user?.role === "超级管理员";
  const { data, isLoading } = useUsers(search, canManageAccounts);
  const createUserMutation = useCreateUser();
  const updateUserMutation = useUpdateUser();
  const resetPasswordMutation = useResetUserPassword();

  const rows = data?.items ?? [];
  const stats = useMemo(
    () => ({
      total: rows.length,
      active: rows.filter((item) => item.status === "启用").length,
      admin: rows.filter((item) => item.role === "超级管理员").length,
    }),
    [rows]
  );

  async function handleSubmit(form: {
    username: string;
    real_name: string;
    phone: string;
    role: UserRole;
    status: UserStatus;
    password: string;
  }) {
    if (dialog.mode === "create") {
      await createUserMutation.mutateAsync({
        username: form.username,
        real_name: form.real_name,
        phone: form.phone || undefined,
        role: form.role,
        status: form.status,
        password: form.password,
      });
    } else if (dialog.mode === "edit" && dialog.user) {
      await updateUserMutation.mutateAsync({
        id: dialog.user.id,
        payload: {
          real_name: form.real_name,
          phone: form.phone || undefined,
          role: form.role,
          status: form.status,
        },
      });
    } else if (dialog.mode === "reset" && dialog.user) {
      await resetPasswordMutation.mutateAsync({
        id: dialog.user.id,
        payload: { password: form.password },
      });
    }
    setDialog({ open: false, mode: "create", user: null });
  }

  const busy =
    createUserMutation.isPending || updateUserMutation.isPending || resetPasswordMutation.isPending;

  if (!canManageAccounts) {
    return (
      <div className="flex h-full items-center justify-center bg-gray-50 px-8">
        <div className="rounded-2xl border border-amber-200 bg-white px-8 py-10 text-center">
          <div className="text-base font-semibold text-gray-900">无权限访问账号管理</div>
          <div className="mt-2 text-sm text-gray-500">只有超级管理员可以管理系统登录账号。</div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex h-14 flex-shrink-0 items-center justify-between border-b border-gray-100 bg-white px-8">
        <h1 className="text-sm font-semibold text-gray-900">账号管理</h1>
        <button
          onClick={() => setDialog({ open: true, mode: "create", user: null })}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
        >
          <Plus size={16} />
          新建账号
        </button>
      </header>

      <div className="flex-1 overflow-auto px-8 py-6">
        <div className="grid gap-4 md:grid-cols-3">
          <StatCard label="账号总数" value={String(stats.total)} />
          <StatCard label="启用账号" value={String(stats.active)} />
          <StatCard label="管理员账号" value={String(stats.admin)} />
        </div>

        <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
          <div className="flex items-end gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">搜索</label>
              <div className="relative">
                <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && setSearch(searchInput)}
                  placeholder="用户名 / 姓名 / 手机号"
                  className="h-10 w-64 rounded-xl border border-gray-200 pl-9 pr-3 text-sm"
                />
              </div>
            </div>
            <button
              onClick={() => setSearch(searchInput)}
              className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black"
            >
              搜索
            </button>
          </div>
        </div>

        <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100 bg-white">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[960px] text-sm">
              <thead className="bg-gray-50 text-xs text-gray-500">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">姓名</th>
                  <th className="px-4 py-3 text-left font-medium">用户名</th>
                  <th className="px-4 py-3 text-left font-medium">手机号</th>
                  <th className="px-4 py-3 text-left font-medium">角色</th>
                  <th className="px-4 py-3 text-left font-medium">状态</th>
                  <th className="px-4 py-3 text-left font-medium">最后登录</th>
                  <th className="px-4 py-3 text-right font-medium">操作</th>
                </tr>
              </thead>
              <tbody>
                {isLoading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-16 text-center text-gray-400">
                      <Loader2 size={20} className="mx-auto animate-spin" />
                    </td>
                  </tr>
                ) : rows.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-16 text-center text-sm text-gray-400">
                      暂无账号数据
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr key={row.id} className="border-t border-gray-100">
                      <td className="px-4 py-4 font-medium text-gray-900">{row.real_name}</td>
                      <td className="px-4 py-4 text-gray-600">{row.username}</td>
                      <td className="px-4 py-4 text-gray-600">{row.phone || "—"}</td>
                      <td className="px-4 py-4 text-gray-600">{row.role}</td>
                      <td className="px-4 py-4">
                        <span
                          className={`rounded-full border px-2.5 py-1 text-xs font-medium ${
                            row.status === "启用"
                              ? "border-green-200 bg-green-50 text-green-700"
                              : "border-red-200 bg-red-50 text-red-600"
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-gray-500">
                        {row.last_login_at ? new Date(row.last_login_at).toLocaleString("zh-CN") : "—"}
                      </td>
                      <td className="px-4 py-4">
                        <div className="flex justify-end gap-2">
                          <button
                            onClick={() => setDialog({ open: true, mode: "edit", user: row })}
                            className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50"
                          >
                            编辑
                          </button>
                          <button
                            onClick={() => setDialog({ open: true, mode: "reset", user: row })}
                            className="rounded-lg border border-amber-200 px-3 py-1.5 text-xs text-amber-700 transition hover:bg-amber-50"
                          >
                            重置密码
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <AccountDialog
        open={dialog.open}
        mode={dialog.mode}
        user={dialog.user}
        busy={busy}
        onClose={() => setDialog({ open: false, mode: "create", user: null })}
        onSubmit={handleSubmit}
      />
    </div>
  );
}

function AccountDialog({
  open,
  mode,
  user,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  mode: "create" | "edit" | "reset";
  user: User | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (form: {
    username: string;
    real_name: string;
    phone: string;
    role: UserRole;
    status: UserStatus;
    password: string;
  }) => Promise<void>;
}) {
  const [username, setUsername] = useState(user?.username ?? "");
  const [realName, setRealName] = useState(user?.real_name ?? "");
  const [phone, setPhone] = useState(user?.phone ?? "");
  const [role, setRole] = useState<UserRole>(user?.role ?? "用户");
  const [status, setStatus] = useState<UserStatus>(user?.status ?? "启用");
  const [password, setPassword] = useState("123456");

  useEffect(() => {
    setUsername(user?.username ?? "");
    setRealName(user?.real_name ?? "");
    setPhone(user?.phone ?? "");
    setRole(user?.role ?? "用户");
    setStatus(user?.status ?? "启用");
    setPassword("123456");
  }, [user, mode, open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4">
      <div className="w-full max-w-lg rounded-3xl bg-white p-6 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
            {mode === "reset" ? <KeyRound size={18} /> : <Shield size={18} />}
          </div>
          <div>
            <h3 className="text-lg font-semibold text-gray-900">
              {mode === "create" ? "新建账号" : mode === "edit" ? "编辑账号" : "重置密码"}
            </h3>
            <p className="mt-1 text-sm text-gray-500">
              {mode === "reset" ? `为 ${user?.real_name} 设置新密码。` : "维护登录账号与角色权限。"}
            </p>
          </div>
        </div>

        <div className="mt-6 grid gap-4">
          {mode !== "reset" ? (
            <>
              <Field label="用户名">
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  disabled={mode !== "create"}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm disabled:bg-gray-50"
                />
              </Field>
              <Field label="姓名">
                <input
                  value={realName}
                  onChange={(e) => setRealName(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="手机号">
                <input
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                />
              </Field>
              <Field label="角色">
                <PortalDropdown
                  value={role}
                  onChange={(value) => setRole(value as UserRole)}
                  options={ROLES.map((item) => ({ value: item, label: item }))}
                />
              </Field>
              <Field label="状态">
                <PortalDropdown
                  value={status}
                  onChange={(value) => setStatus(value as UserStatus)}
                  options={STATUSES.map((item) => ({ value: item, label: item }))}
                />
              </Field>
            </>
          ) : null}

          {mode === "create" || mode === "reset" ? (
            <Field label={mode === "create" ? "初始密码" : "新密码"}>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
              />
            </Field>
          ) : null}
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={onClose}
            className="rounded-xl border border-gray-200 px-4 py-2 text-sm text-gray-700"
          >
            取消
          </button>
          <button
            onClick={() => void onSubmit({ username, real_name: realName, phone, role, status, password })}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            {busy ? <Loader2 size={16} className="animate-spin" /> : null}
            保存
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </label>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-gray-900">{value}</div>
    </div>
  );
}
