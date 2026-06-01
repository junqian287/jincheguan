"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Loader2, LogOut, ShieldCheck, User, Lock } from "lucide-react";
import { useAuth } from "@/shared/auth";
import { useUpdateOwnPassword, useUpdateProfile } from "@/features/identity";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";

export default function ProfilePage() {
  const { user, logout, refreshMe } = useAuth();
  const updateProfileMutation = useUpdateProfile();
  const updatePasswordMutation = useUpdateOwnPassword();
  const [realName, setRealName] = useState("");
  const [phone, setPhone] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  useEffect(() => {
    setRealName(user?.real_name ?? "");
    setPhone(user?.phone ?? "");
    setCompanyName(user?.company_name ?? "");
  }, [user]);

  useEffect(() => {
    return setAssistantPageContextOverride({
      resource_type: "profile",
      resource_id: user?.id ?? null,
      filters: {
        username: user?.username ?? null,
        real_name: user?.real_name ?? null,
        phone: user?.phone ?? null,
        role: user?.role ?? null,
        company_name: user?.company_name ?? null,
        company_id: user?.company_id ?? null,
        is_company_admin: user?.is_company_admin ?? false,
      },
    });
  }, [user]);

  async function handleProfileSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    await updateProfileMutation.mutateAsync({
      real_name: realName,
      phone,
      company_name: user?.is_company_admin ? companyName : undefined,
    });
    await refreshMe();
  }

  async function handlePasswordSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    await updatePasswordMutation.mutateAsync({
      current_password: currentPassword,
      new_password: newPassword,
    });
    setCurrentPassword("");
    setNewPassword("");
  }

  const initial = (user?.real_name || user?.username || "U").slice(0, 1).toUpperCase();

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header ---------------------------------------------- */}
      <header
        className="relative px-6 pt-10 pb-8 sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div className="mx-auto flex max-w-5xl items-end justify-between gap-6">
          <div>
            <h1 className="text-4xl sm:text-5xl tracking-tight" style={{ color: "var(--color-ink)" }}>
              个人资料
            </h1>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            className="btn-outline whitespace-nowrap"
          >
            <LogOut size={14} />
            退出登录
          </button>
        </div>
      </header>

      {/* Identity strip ------------------------------------------------- */}
      <section
        className="px-6 py-6 sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)", backgroundColor: "var(--color-surface-muted)" }}
      >
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-5">
          <div
            className="flex h-14 w-14 items-center justify-center rounded-full font-display text-2xl"
            style={{
              background: "var(--color-ink)",
              color: "hsl(0 0% 100%)",
              letterSpacing: "-0.02em",
            }}
            aria-hidden
          >
            {initial}
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-[15px] font-medium truncate" style={{ color: "var(--color-ink)" }}>
                {user?.real_name || user?.username || "—"}
              </p>
              {user?.is_company_admin ? (
                <span className="pill pill-accent">
                  <ShieldCheck size={10} />
                  公司管理员
                </span>
              ) : user?.role ? (
                <span className="pill">{user.role}</span>
              ) : null}
            </div>
            <p className="mt-0.5 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              <span className="font-mono">{user?.username ?? "—"}</span>
              {user?.company_name ? (
                <>
                  <span className="mx-2" style={{ color: "var(--color-ink-faint)" }}>·</span>
                  {user.company_name}
                </>
              ) : null}
            </p>
          </div>
          <div className="ml-auto hidden items-center gap-2 text-[11px] md:flex" style={{ color: "var(--color-ink-subtle)" }}>
            <span className="kbd">⌘</span>
            <span className="kbd">K</span>
            <span>搜索命令</span>
          </div>
        </div>
      </section>

      {/* Body ----------------------------------------------------------- */}
      <div className="flex-1 overflow-auto px-6 py-10 sm:px-10 lg:px-14">
        <div className="mx-auto grid max-w-5xl gap-8 xl:grid-cols-[minmax(0,2fr)_minmax(0,1.15fr)]">
          {/* Basic info ---------------------------------------------- */}
          <Panel
            title="基础信息"
            description="姓名、手机号、公司信息。"
            icon={<User size={14} />}
          >
            <form className="space-y-5" onSubmit={handleProfileSubmit}>
              <div className="grid gap-5 sm:grid-cols-2">
                <Field label="用户名" hint="登录凭据 · 不可修改">
                  <input
                    value={user?.username ?? ""}
                    disabled
                    className="input-ink font-mono"
                    style={{ backgroundColor: "var(--color-surface-muted)", color: "var(--color-ink-muted)" }}
                  />
                </Field>
                <Field label="角色" hint="由管理员分配">
                  <input
                    value={user?.role ?? ""}
                    disabled
                    className="input-ink"
                    style={{ backgroundColor: "var(--color-surface-muted)", color: "var(--color-ink-muted)" }}
                  />
                </Field>
                <Field label="姓名">
                  <input
                    value={realName}
                    onChange={(e) => setRealName(e.target.value)}
                    placeholder="请输入姓名"
                    className="input-ink"
                  />
                </Field>
                <Field label="手机号">
                  <input
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="例如 13800138000"
                    className="input-ink font-mono"
                  />
                </Field>
                <Field label="公司名称" hint={user?.is_company_admin ? "作为公司管理员，你可以修改" : "仅公司管理员可修改"}>
                  <input
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    disabled={!user?.is_company_admin}
                    placeholder={user?.is_company_admin ? "请输入公司名称" : ""}
                    className="input-ink"
                    style={!user?.is_company_admin ? { backgroundColor: "var(--color-surface-muted)", color: "var(--color-ink-muted)" } : undefined}
                  />
                </Field>
                <Field label="公司标识" hint="系统生成的唯一编号">
                  <input
                    value={user?.company_id ?? ""}
                    disabled
                    className="input-ink font-mono"
                    style={{ backgroundColor: "var(--color-surface-muted)", color: "var(--color-ink-muted)" }}
                  />
                </Field>
              </div>

              <div className="divider-hair" />

              <div className="flex items-center justify-between">
                <p className="text-[12px]" style={{ color: "var(--color-ink-subtle)" }}>
                  修改后将立即同步到整个系统。
                </p>
                <button
                  type="submit"
                  disabled={updateProfileMutation.isPending}
                  className="btn-ink disabled:opacity-60"
                >
                  {updateProfileMutation.isPending ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : null}
                  保存资料
                </button>
              </div>
            </form>
          </Panel>

          {/* Password ------------------------------------------------ */}
          <Panel
            title="修改密码"
            description="下次登录使用新密码。"
            icon={<Lock size={14} />}
          >
            <form className="space-y-5" onSubmit={handlePasswordSubmit}>
              <Field label="当前密码">
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="••••••••"
                  className="input-ink font-mono"
                />
              </Field>
              <Field label="新密码" hint="建议至少 8 位，包含字母与数字">
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="••••••••"
                  className="input-ink font-mono"
                />
              </Field>

              <div className="divider-hair" />

              <button
                type="submit"
                disabled={updatePasswordMutation.isPending}
                className="btn-outline w-full disabled:opacity-60"
              >
                {updatePasswordMutation.isPending ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : null}
                更新密码
              </button>

              <p className="text-[11px] leading-relaxed" style={{ color: "var(--color-ink-subtle)" }}>
                如需启用两步验证或管理登录会话，请联系公司管理员。
              </p>
            </form>
          </Panel>
        </div>
      </div>
    </div>
  );
}

function Panel({
  title,
  description,
  icon,
  children,
}: {
  title: string;
  description: string;
  icon?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card-flat p-7 sm:p-8">
      <header className="mb-7">
        <div className="flex items-center gap-2 mb-3">
          {icon ? (
            <span
              className="flex h-5 w-5 items-center justify-center rounded-sm"
              style={{
                backgroundColor: "var(--color-ink)",
                color: "hsl(0 0% 100%)",
              }}
            >
              {icon}
            </span>
          ) : null}
        </div>
        <h2 className="text-[17px] font-medium tracking-tight" style={{ color: "var(--color-ink)" }}>
          {title}
        </h2>
        <p className="mt-1 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
          {description}
        </p>
      </header>
      {children}
    </section>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
      {hint ? (
        <span className="text-[11px]" style={{ color: "var(--color-ink-subtle)" }}>
          {hint}
        </span>
      ) : null}
    </label>
  );
}
