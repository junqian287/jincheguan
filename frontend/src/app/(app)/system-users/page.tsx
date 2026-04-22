"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { KeyRound, Loader2, Plus, Search, Shield, X } from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import { useCreateUser, useResetUserPassword, useUpdateUser, useUsers } from "@/lib/hooks/useUsers";
import { hasPermission, ROLE_DESCRIPTIONS, ROLE_OPTIONS } from "@/lib/permissions";
import type { User, UserRole, UserStatus } from "@/types/user";

const USER_STATUSES: UserStatus[] = ["启用", "停用"];

type UserDialogState =
  | { open: false; mode: "create" | "edit" | "reset"; user: null }
  | { open: true; mode: "create" | "edit" | "reset"; user: User | null };

export default function SystemUsersPage() {
  const { user } = useAuth();
  const canManageSystemUsers = hasPermission(user, "users.manage");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<UserDialogState>({ open: false, mode: "create", user: null });

  const { data: usersData, isLoading } = useUsers(search, canManageSystemUsers);
  const createUserMutation = useCreateUser();
  const updateUserMutation = useUpdateUser();
  const resetPasswordMutation = useResetUserPassword();

  const users = useMemo(() => usersData?.items ?? [], [usersData]);
  const stats = useMemo(
    () => ({
      total: users.length,
      active: users.filter((item) => item.status === "启用").length,
      admin: users.filter((item) => item.role === "超级管理员").length,
    }),
    [users]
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

  if (!canManageSystemUsers) {
    return (
      <div className="flex h-full items-center justify-center bg-gray-50 px-8">
        <div className="rounded-2xl border border-amber-200 bg-white px-8 py-10 text-center">
          <div className="text-base font-semibold text-gray-900">无权限访问公司账号</div>
          <div className="mt-2 text-sm text-gray-500">当前角色没有员工账号管理权限。</div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">公司账号</h1>
        <button
          onClick={() => setDialog({ open: true, mode: "create", user: null })}
          className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700"
        >
          <Plus size={16} />
          新建员工
        </button>
      </header>

      <div className="flex-1 overflow-auto px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
        <div className="grid gap-4 md:grid-cols-3">
          <StatCard icon={Shield} label="员工总数" value={String(stats.total)} />
          <StatCard icon={KeyRound} label="启用账号" value={String(stats.active)} />
          <StatCard icon={Shield} label="管理员账号" value={String(stats.admin)} />
        </div>

        <div className="mt-5 rounded-2xl border border-blue-100 bg-blue-50/60 p-5">
          <div className="text-sm font-semibold text-gray-900">
            {user?.company_name || "未设置公司名称"}
          </div>
          <div className="mt-1 text-xs text-gray-500">
            公司标识：{user?.company_id || "—"}
          </div>
          <div className="mt-2 text-xs text-gray-500">
            这里管理的是同一家公司下共享业务数据的员工账号。
          </div>
        </div>

        <div className="mt-5 rounded-2xl border border-gray-100 bg-white p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-gray-500">搜索</label>
              <div className="relative">
                <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && setSearch(searchInput.trim())}
                  placeholder="用户名 / 姓名 / 手机号"
                  className="h-10 w-full rounded-xl border border-gray-200 pl-9 pr-3 text-sm sm:w-64"
                />
              </div>
            </div>
            <button onClick={() => setSearch(searchInput.trim())} className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-black">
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
                ) : users.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-16 text-center text-sm text-gray-400">暂无账号数据</td>
                  </tr>
                ) : (
                  users.map((row) => (
                    <tr key={row.id} className="border-t border-gray-100">
                      <td className="px-4 py-4 font-medium text-gray-900">{row.real_name}</td>
                      <td className="px-4 py-4 text-gray-600">{row.username}</td>
                      <td className="px-4 py-4 text-gray-600">{row.phone || "—"}</td>
                      <td className="px-4 py-4 text-gray-600">{row.role}</td>
                      <td className="px-4 py-4">
                        <span className={`rounded-full border px-2.5 py-1 text-xs font-medium ${row.status === "启用" ? "border-green-200 bg-green-50 text-green-700" : "border-red-200 bg-red-50 text-red-600"}`}>
                          {row.status}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-gray-500">
                        {row.last_login_at ? new Date(row.last_login_at).toLocaleString("zh-CN") : "—"}
                      </td>
                      <td className="px-4 py-4">
                        <div className="flex justify-end gap-2">
                          <button onClick={() => setDialog({ open: true, mode: "edit", user: row })} className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-50">
                            编辑
                          </button>
                          <button onClick={() => setDialog({ open: true, mode: "reset", user: row })} className="rounded-lg border border-amber-200 px-3 py-1.5 text-xs text-amber-700 transition hover:bg-amber-50">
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

      <UserDialog
        open={dialog.open}
        mode={dialog.mode}
        user={dialog.user}
        busy={createUserMutation.isPending || updateUserMutation.isPending || resetPasswordMutation.isPending}
        onClose={() => setDialog({ open: false, mode: "create", user: null })}
        onSubmit={handleSubmit}
      />
    </div>
  );
}

function UserDialog({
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
  const [role, setRole] = useState<UserRole>(user?.role ?? "店长");
  const [status, setStatus] = useState<UserStatus>(user?.status ?? "启用");
  const [password, setPassword] = useState("123456");

  useEffect(() => {
    setUsername(user?.username ?? "");
    setRealName(user?.real_name ?? "");
    setPhone(user?.phone ?? "");
    setRole(user?.role ?? "店长");
    setStatus(user?.status ?? "启用");
    setPassword("123456");
  }, [user, mode, open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
      <div className="flex min-h-full items-center justify-center">
        <div className="w-full max-w-3xl overflow-hidden rounded-3xl bg-white shadow-2xl">
          <div className="flex items-start justify-between border-b border-gray-100 px-6 py-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl bg-blue-50 p-3 text-blue-600">
                {mode === "reset" ? <KeyRound size={20} /> : <Shield size={20} />}
              </div>
              <div>
                <div className="text-xl font-semibold text-gray-900">
                  {mode === "create" ? "新建员工账号" : mode === "edit" ? "编辑员工账号" : "重置密码"}
                </div>
                <div className="mt-1 text-sm text-gray-500">
                  用于管理同一家公司下的员工登录账号，不影响资金账户余额。
                </div>
              </div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭员工账号弹窗"
              className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
            >
              <X size={18} />
            </button>
          </div>

          <div className="px-6 py-5">
            <div className="rounded-2xl border border-blue-100 bg-blue-50/60 px-4 py-3 text-sm text-gray-600">
              创建后该账号会共享当前公司的业务数据；岗位决定可访问的模块和操作范围。
            </div>

            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <Field label="用户名" className={mode === "reset" ? "md:col-span-2" : ""}>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  disabled={mode !== "create"}
                  autoComplete="username"
                  spellCheck={false}
                  className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm disabled:bg-gray-50"
                />
              </Field>
              {mode !== "reset" ? (
                <>
                  <Field label="姓名">
                    <input
                      value={realName}
                      onChange={(e) => setRealName(e.target.value)}
                      autoComplete="name"
                      className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                    />
                  </Field>
                  <Field label="手机号">
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      type="tel"
                      autoComplete="tel"
                      className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                    />
                  </Field>
                  <Field label="角色">
                    <PortalDropdown
                      value={role}
                      onChange={(value) => setRole(value as UserRole)}
                      options={ROLE_OPTIONS.map((item) => ({
                        value: item,
                        label: `${item} · ${ROLE_DESCRIPTIONS[item]}`,
                      }))}
                      className="w-full"
                    />
                  </Field>
                  <Field label="状态">
                    <PortalDropdown
                      value={status}
                      onChange={(value) => setStatus(value as UserStatus)}
                      options={USER_STATUSES.map((item) => ({ value: item, label: item }))}
                      className="w-full"
                    />
                  </Field>
                </>
              ) : null}
              {mode === "create" || mode === "reset" ? (
                <Field label="密码" className={mode === "reset" ? "md:col-span-2" : ""}>
                  <input
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    type="password"
                    autoComplete={mode === "create" ? "new-password" : "current-password"}
                    className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  />
                </Field>
              ) : null}
            </div>

            <div className="mt-6 flex justify-end gap-3 border-t border-gray-100 pt-4">
              <button onClick={onClose} className="rounded-xl border border-gray-200 px-4 py-2 text-sm text-gray-700">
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
      </div>
    </div>
  );
}

function Field({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Shield;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="flex items-center justify-between">
        <div className="text-xs text-gray-500">{label}</div>
        <div className="rounded-xl bg-gray-100 p-2 text-gray-600">
          <Icon size={16} />
        </div>
      </div>
      <div className="mt-3 text-2xl font-semibold text-gray-900">{value}</div>
    </div>
  );
}
