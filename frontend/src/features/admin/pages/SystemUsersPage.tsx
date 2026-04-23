"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { KeyRound, Loader2, Plus, Search, Shield, X } from "lucide-react";
import {
  hasPermission,
  ROLE_DESCRIPTIONS,
  ROLE_OPTIONS,
  type User,
  type UserRole,
  type UserStatus,
  useCreateUser,
  useResetUserPassword,
  useUpdateUser,
  useUsers,
} from "@/features/admin";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";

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
      <div
        className="flex h-full items-center justify-center px-8"
        style={{ backgroundColor: "var(--color-canvas)" }}
      >
        <div
          className="card-editorial px-10 py-12 text-center max-w-md"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="mx-auto flex h-10 w-10 items-center justify-center mb-4"
            style={{
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-warning-wash)",
              color: "var(--color-warning)",
            }}
          >
            <Shield size={18} />
          </div>
          <p className="label-caps mb-2">Access · 权限</p>
          <h2 className="font-display text-[22px] tracking-tight" style={{ color: "var(--color-ink)" }}>
            无权限访问公司账号
          </h2>
          <p className="mt-2 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            当前角色没有员工账号管理权限，请联系管理员。
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header */}
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <p className="label-caps mb-2.5">Admin · 组织成员</p>
          <h1 className="text-4xl tracking-tight">公司账号</h1>
          <p className="mt-2 max-w-xl text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
            管理同一家公司下共享业务数据的员工登录账号与岗位权限。
          </p>
        </div>
        <button
          onClick={() => setDialog({ open: true, mode: "create", user: null })}
          className="btn-ink"
        >
          <Plus size={14} />
          新建员工
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          {/* Stat strip */}
          <section className="grid gap-3 sm:grid-cols-3">
            <StatCard icon={Shield} label="员工总数" value={String(stats.total)} tone="ink" />
            <StatCard icon={KeyRound} label="启用账号" value={String(stats.active)} tone="success" />
            <StatCard icon={Shield} label="管理员账号" value={String(stats.admin)} tone="accent" />
          </section>

          {/* Company identity strip */}
          <section
            className="card-flat px-6 py-5"
            style={{
              background:
                "linear-gradient(135deg, var(--color-accent-wash) 0%, var(--color-surface) 60%)",
            }}
          >
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="label-caps mb-1.5">Company · 主体</p>
                <div
                  className="font-display text-[22px] tracking-tight"
                  style={{ color: "var(--color-ink)" }}
                >
                  {user?.company_name || "未设置公司名称"}
                </div>
                <p className="mt-1.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                  这里管理的是同一家公司下共享业务数据的员工账号。
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="label-caps">公司标识</span>
                <span
                  className="font-mono text-[13px] px-2.5 py-1"
                  style={{
                    borderRadius: "var(--radius-sm)",
                    backgroundColor: "var(--color-surface-muted)",
                    color: "var(--color-ink)",
                    border: "1px solid var(--color-hairline)",
                  }}
                >
                  {user?.company_id || "—"}
                </span>
              </div>
            </div>
          </section>

          {/* Search bar */}
          <section className="card-flat p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex flex-col gap-1.5">
                <label className="label-caps">搜索</label>
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-subtle)" }}
                  />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && setSearch(searchInput.trim())}
                    placeholder="用户名 / 姓名 / 手机号"
                    className="input-ink w-full pl-8 sm:w-64"
                  />
                </div>
              </div>
              <div className="sm:ml-auto flex items-center gap-2 self-end">
                <button
                  onClick={() => {
                    setSearchInput("");
                    setSearch("");
                  }}
                  className="btn-outline"
                >
                  重置
                </button>
                <button onClick={() => setSearch(searchInput.trim())} className="btn-ink">
                  <Search size={13} />
                  搜索
                </button>
              </div>
            </div>
          </section>

          {/* Table */}
          <section className="card-flat overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>姓名</TH>
                    <TH>用户名</TH>
                    <TH>手机号</TH>
                    <TH>角色</TH>
                    <TH>状态</TH>
                    <TH>最后登录</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-20 text-center">
                        <Loader2
                          size={18}
                          className="mx-auto animate-spin"
                          style={{ color: "var(--color-ink-subtle)" }}
                        />
                      </td>
                    </tr>
                  ) : users.length === 0 ? (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-4 py-20 text-center text-[13px]"
                        style={{ color: "var(--color-ink-subtle)" }}
                      >
                        暂无账号数据
                      </td>
                    </tr>
                  ) : (
                    users.map((row) => (
                      <tr
                        key={row.id}
                        className="transition-colors"
                        style={{ borderTop: "1px solid var(--color-hairline)" }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.backgroundColor = "";
                        }}
                      >
                        <TD>
                          <span style={{ fontWeight: 500 }}>{row.real_name}</span>
                        </TD>
                        <TD muted mono>
                          {row.username}
                        </TD>
                        <TD muted mono>
                          {row.phone || "—"}
                        </TD>
                        <TD>
                          <span className="pill">
                            <Shield size={10} />
                            {row.role}
                          </span>
                        </TD>
                        <TD>
                          <span
                            className={
                              row.status === "启用" ? "pill pill-success" : "pill pill-danger"
                            }
                          >
                            <span className="dot" />
                            {row.status}
                          </span>
                        </TD>
                        <TD muted mono>
                          {row.last_login_at ? new Date(row.last_login_at).toLocaleString("zh-CN") : "—"}
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-2">
                            <button
                              onClick={() => setDialog({ open: true, mode: "edit", user: row })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                            >
                              编辑
                            </button>
                            <button
                              onClick={() => setDialog({ open: true, mode: "reset", user: row })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                              style={{ color: "var(--color-warning)" }}
                            >
                              重置密码
                            </button>
                          </div>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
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

  const titleMap = {
    create: { eyebrow: "Create · 新建", title: "新建员工账号" },
    edit: { eyebrow: "Edit · 编辑", title: "编辑员工账号" },
    reset: { eyebrow: "Reset · 重置", title: "重置密码" },
  } as const;
  const { eyebrow, title } = titleMap[mode];

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div className="flex min-h-full items-center justify-center">
        <div
          className="w-full max-w-3xl overflow-hidden card-editorial animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-7 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div className="flex items-start gap-3">
              <div
                className="flex h-10 w-10 items-center justify-center"
                style={{
                  borderRadius: "var(--radius-md)",
                  backgroundColor:
                    mode === "reset" ? "var(--color-warning-wash)" : "var(--color-accent-wash)",
                  color:
                    mode === "reset" ? "var(--color-warning)" : "var(--color-accent-pressed)",
                }}
              >
                {mode === "reset" ? <KeyRound size={18} /> : <Shield size={18} />}
              </div>
              <div>
                <p className="label-caps mb-1">{eyebrow}</p>
                <h3 className="text-[19px] font-medium tracking-tight">{title}</h3>
                <p className="mt-1.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                  用于管理同一家公司下的员工登录账号，不影响资金账户余额。
                </p>
              </div>
            </div>
            <button
              onClick={onClose}
              aria-label="关闭员工账号弹窗"
              className="btn-ghost h-8 w-8 p-0 rounded-full"
            >
              <X size={16} />
            </button>
          </div>

          <div className="px-7 py-6">
            <div
              className="px-4 py-3 text-[12px]"
              style={{
                borderRadius: "var(--radius-lg)",
                backgroundColor: "var(--color-accent-wash)",
                color: "var(--color-accent-pressed)",
                border: "1px solid var(--color-accent-wash-strong)",
              }}
            >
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
                  className="input-ink w-full font-mono disabled:cursor-not-allowed"
                  style={
                    mode !== "create"
                      ? { backgroundColor: "var(--color-surface-muted)", opacity: 0.9 }
                      : undefined
                  }
                />
              </Field>
              {mode !== "reset" ? (
                <>
                  <Field label="姓名">
                    <input
                      value={realName}
                      onChange={(e) => setRealName(e.target.value)}
                      autoComplete="name"
                      className="input-ink w-full"
                    />
                  </Field>
                  <Field label="手机号">
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      type="tel"
                      autoComplete="tel"
                      className="input-ink w-full font-mono"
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
                    className="input-ink w-full font-mono"
                  />
                </Field>
              ) : null}
            </div>

            <div
              className="mt-6 flex justify-end gap-2 pt-4"
              style={{ borderTop: "1px solid var(--color-hairline)" }}
            >
              <button onClick={onClose} className="btn-outline">
                取消
              </button>
              <button
                onClick={() => void onSubmit({ username, real_name: realName, phone, role, status, password })}
                disabled={busy}
                className="btn-ink disabled:opacity-60"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : null}
                保存
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function Field({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}

function TH({
  children,
  align = "left",
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
}) {
  return (
    <th
      className="px-4 py-3 text-[10px] font-medium uppercase tracking-[0.08em]"
      style={{
        textAlign: align,
        color: "var(--color-ink-subtle)",
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      {children}
    </th>
  );
}

function TD({
  children,
  align = "left",
  muted = false,
  mono = false,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  muted?: boolean;
  mono?: boolean;
}) {
  return (
    <td
      className={`px-4 py-3.5 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
      }}
    >
      {children}
    </td>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
  tone = "ink",
}: {
  icon: typeof Shield;
  label: string;
  value: string;
  tone?: "ink" | "success" | "accent" | "warning";
}) {
  const style: Record<string, { bg: string; fg: string }> = {
    ink: { bg: "var(--color-ink)", fg: "hsl(0 0% 100%)" },
    success: { bg: "var(--color-success-wash)", fg: "var(--color-success)" },
    accent: { bg: "var(--color-accent-wash)", fg: "var(--color-accent-pressed)" },
    warning: { bg: "var(--color-warning-wash)", fg: "var(--color-warning)" },
  };
  const s = style[tone];
  return (
    <div className="card-flat p-5">
      <div className="flex items-center justify-between">
        <span className="label-caps">{label}</span>
        <span
          className="flex h-5 w-5 items-center justify-center rounded-sm"
          style={{ backgroundColor: s.bg, color: s.fg }}
        >
          <Icon size={12} />
        </span>
      </div>
      <div
        className="mt-3 font-display text-[28px] tracking-tight tabular-nums"
        style={{ color: "var(--color-ink)" }}
      >
        {value}
      </div>
    </div>
  );
}
