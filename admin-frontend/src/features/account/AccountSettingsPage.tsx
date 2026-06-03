"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Loader2, Lock, UserRound } from "lucide-react";
import { toast } from "sonner";
import { updatePassword, updateProfile } from "@/shared/auth/api/auth";
import { useAuth } from "@/shared/auth";

export function AccountSettingsPage() {
  const { user, refreshMe } = useAuth();
  const [realName, setRealName] = useState("");
  const [phone, setPhone] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);

  useEffect(() => {
    setRealName(user?.real_name ?? "");
    setPhone(user?.phone ?? "");
  }, [user]);

  async function handleProfileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedName = realName.trim();
    if (!normalizedName) {
      toast.error("请输入平台管理员姓名");
      return;
    }

    setSavingProfile(true);
    try {
      await updateProfile({
        real_name: normalizedName,
        phone: phone.trim() || undefined,
      });
      await refreshMe();
      toast.success("账号资料已更新");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "账号资料更新失败");
    } finally {
      setSavingProfile(false);
    }
  }

  async function handlePasswordSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!currentPassword || !newPassword) {
      toast.error("请输入当前密码和新密码");
      return;
    }

    setSavingPassword(true);
    try {
      await updatePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      toast.success("密码已更新，请使用新密码登录");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "密码更新失败");
    } finally {
      setSavingPassword(false);
    }
  }

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header className="border-b border-[var(--color-hairline)] px-6 py-6 sm:px-8">
        <div className="mx-auto flex max-w-5xl flex-col gap-1">
          <p className="label-caps">Account</p>
          <h2 className="text-[22px] font-semibold tracking-tight text-[var(--color-ink)]">
            账号设置
          </h2>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-6 sm:px-8">
        <div className="mx-auto grid max-w-5xl gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(320px,0.9fr)]">
          <section className="card-flat p-5 sm:p-6">
            <PanelHeader
              icon={<UserRound size={15} />}
              title="平台账号资料"
              description="仅维护平台管理员自身信息，不涉及客户公司的业务资料。"
            />

            <form className="mt-6 space-y-5" onSubmit={handleProfileSubmit}>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="登录账号" hint="登录凭据不可修改">
                  <input
                    value={user?.username ?? ""}
                    disabled
                    className="input-ink font-mono"
                    style={{
                      backgroundColor: "var(--color-surface-muted)",
                      color: "var(--color-ink-muted)",
                    }}
                  />
                </Field>

                <Field label="身份" hint="由平台配置控制">
                  <input
                    value="平台管理员"
                    disabled
                    className="input-ink"
                    style={{
                      backgroundColor: "var(--color-surface-muted)",
                      color: "var(--color-ink-muted)",
                    }}
                  />
                </Field>

                <Field label="姓名">
                  <input
                    value={realName}
                    onChange={(event) => setRealName(event.target.value)}
                    placeholder="请输入姓名"
                    className="input-ink"
                    maxLength={50}
                    required
                  />
                </Field>

                <Field label="手机号">
                  <input
                    value={phone}
                    onChange={(event) => setPhone(event.target.value)}
                    placeholder="例如 13800138000"
                    className="input-ink font-mono"
                    maxLength={30}
                  />
                </Field>
              </div>

              <div className="divider-hair" />

              <div className="flex justify-end">
                <button type="submit" disabled={savingProfile} className="btn-ink disabled:opacity-60">
                  {savingProfile ? <Loader2 size={14} className="animate-spin" /> : null}
                  保存资料
                </button>
              </div>
            </form>
          </section>

          <section className="card-flat p-5 sm:p-6">
            <PanelHeader
              icon={<Lock size={15} />}
              title="修改密码"
              description="更新后旧登录态会失效，下次登录使用新密码。"
            />

            <form className="mt-6 space-y-5" onSubmit={handlePasswordSubmit}>
              <Field label="当前密码">
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(event) => setCurrentPassword(event.target.value)}
                  placeholder="请输入当前密码"
                  className="input-ink font-mono"
                  autoComplete="current-password"
                  maxLength={64}
                  required
                />
              </Field>

              <Field label="新密码" hint="6-64 位，避免使用账号、手机号等弱密码">
                <input
                  type="password"
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  placeholder="请输入新密码"
                  className="input-ink font-mono"
                  autoComplete="new-password"
                  minLength={6}
                  maxLength={64}
                  required
                />
              </Field>

              <div className="divider-hair" />

              <button type="submit" disabled={savingPassword} className="btn-outline w-full disabled:opacity-60">
                {savingPassword ? <Loader2 size={14} className="animate-spin" /> : null}
                更新密码
              </button>
            </form>
          </section>
        </div>
      </div>
    </div>
  );
}

function PanelHeader({
  icon,
  title,
  description,
}: {
  icon: ReactNode;
  title: string;
  description: string;
}) {
  return (
    <div>
      <div className="mb-3 flex h-7 w-7 items-center justify-center rounded-md bg-[var(--color-ink)] text-white">
        {icon}
      </div>
      <h3 className="text-[16px] font-semibold tracking-tight text-[var(--color-ink)]">
        {title}
      </h3>
      <p className="mt-1 text-[13px] leading-5 text-[var(--color-ink-muted)]">
        {description}
      </p>
    </div>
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
    <label className="flex min-w-0 flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
      {hint ? <span className="text-[11px] text-[var(--color-ink-subtle)]">{hint}</span> : null}
    </label>
  );
}
