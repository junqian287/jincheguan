"use client";

import { useEffect, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { ArrowLeft, Camera, Loader2, LogOut, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { updateProfile } from "@/shared/auth/api/auth";
import { UserAvatar, useAuth } from "@/shared/auth";
import { uploadAvatar } from "@/shared/storage/api/upload";
import { useUpdateOwnPassword } from "@/features/identity";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";

const ACCEPTED_AVATAR_TYPES = "image/jpeg,image/png,image/webp";

export default function UserInfoSettingsPage() {
  const { user, logout, setUser } = useAuth();
  const updatePasswordMutation = useUpdateOwnPassword();
  const avatarInputRef = useRef<HTMLInputElement | null>(null);
  const [isUploadingAvatar, setIsUploadingAvatar] = useState(false);
  const [isClearingAvatar, setIsClearingAvatar] = useState(false);
  const [view, setView] = useState<"details" | "password">("details");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  async function saveAvatar(avatarUrl: string | null) {
    const updatedUser = await updateProfile({ avatar_url: avatarUrl });
    setUser(updatedUser);
  }

  async function handleAvatarChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setIsUploadingAvatar(true);
    try {
      const result = await uploadAvatar(file);
      await saveAvatar(result.object_key);
      toast.success("头像已更新");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "头像更新失败");
    } finally {
      setIsUploadingAvatar(false);
    }
  }

  async function handleClearAvatar() {
    setIsClearingAvatar(true);
    try {
      await saveAvatar(null);
      toast.success("头像已恢复默认");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "头像更新失败");
    } finally {
      setIsClearingAvatar(false);
    }
  }

  async function handlePasswordSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await updatePasswordMutation.mutateAsync({
      current_password: currentPassword,
      new_password: newPassword,
    });
    setCurrentPassword("");
    setNewPassword("");
    setView("details");
  }

  const displayName = user?.real_name || user?.username || "未登录";
  const isAvatarBusy = isUploadingAvatar || isClearingAvatar;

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

  if (view === "password") {
    return (
      <div className="h-full overflow-auto bg-[var(--color-canvas)] px-6 py-10 sm:px-10 lg:px-14">
        <div className="mx-auto max-w-3xl">
          <button
            type="button"
            onClick={() => setView("details")}
            className="mb-10 inline-flex items-center gap-2 text-[13px] font-medium text-[var(--color-ink-muted)] transition-colors hover:text-[var(--color-ink)]"
          >
            <ArrowLeft size={15} />
            返回用户信息
          </button>

          <h2 className="text-[32px] font-semibold tracking-tight text-[var(--color-ink)]">
            修改密码
          </h2>
          <p className="mt-2 text-[13px] leading-6 text-[var(--color-ink-muted)]">
            密码更新后，下次登录需要使用新密码。
          </p>

          <form className="mt-10 max-w-xl space-y-7" onSubmit={handlePasswordSubmit}>
            <PasswordField
              label="当前密码"
              value={currentPassword}
              onChange={setCurrentPassword}
              autoComplete="current-password"
            />
            <PasswordField
              label="新密码"
              value={newPassword}
              onChange={setNewPassword}
              autoComplete="new-password"
              hint="建议至少 8 位，包含字母与数字。"
            />

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="submit"
                disabled={updatePasswordMutation.isPending}
                className="btn-ink disabled:opacity-60"
              >
                {updatePasswordMutation.isPending ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : null}
                保存密码
              </button>
              <button
                type="button"
                onClick={() => setView("details")}
                className="btn-outline"
              >
                取消
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="h-full overflow-auto bg-[var(--color-canvas)] px-6 py-10 sm:px-10 lg:px-14">
      <div className="mx-auto max-w-3xl">
        <h2 className="sr-only">用户信息</h2>

        <section className="pt-4">
          <div className="flex flex-col items-center text-center">
            <UserAvatar user={user} size="xl" className="h-28 w-28 text-[38px]" />
            <h3 className="mt-8 max-w-full truncate text-[34px] font-semibold tracking-tight text-[var(--color-ink)]">
              {displayName}
            </h3>
            <p className="mt-2 max-w-full truncate font-mono text-[14px] text-[var(--color-ink-muted)]">
              {user?.username ?? "—"}
            </p>

            <div className="mt-5 flex flex-wrap justify-center gap-4">
              <button
                type="button"
                onClick={() => avatarInputRef.current?.click()}
                disabled={isAvatarBusy}
                className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--color-ink)] transition-colors hover:text-[var(--color-accent)] disabled:opacity-50"
              >
                {isUploadingAvatar ? <Loader2 size={14} className="animate-spin" /> : <Camera size={14} />}
                更换头像
              </button>
              <button
                type="button"
                onClick={() => void handleClearAvatar()}
                disabled={isAvatarBusy || !user?.avatar_url}
                className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--color-ink-muted)] transition-colors hover:text-[var(--color-ink)] disabled:opacity-40"
              >
                {isClearingAvatar ? <Loader2 size={14} className="animate-spin" /> : <RotateCcw size={14} />}
                恢复默认
              </button>
              <input
                ref={avatarInputRef}
                type="file"
                accept={ACCEPTED_AVATAR_TYPES}
                className="hidden"
                onChange={(event) => void handleAvatarChange(event)}
              />
            </div>
          </div>
        </section>

        <Section title="个人详情">
          <DetailRow label="姓名" value={user?.real_name || "—"} />
          <DetailRow label="登录账号" value={user?.username || "—"} mono />
          <DetailRow label="手机号" value={user?.phone || "—"} mono />
          <DetailRow label="角色" value={user?.role || "—"} />
          <DetailRow label="所属公司" value={user?.company_name || "—"} />
          <DetailRow label="公司标识" value={user?.company_id || "—"} mono />
        </Section>

        <Section title="安全">
          <DetailRow
            label="密码"
            value="已设置"
            action={
              <button
                type="button"
                onClick={() => setView("password")}
                className="text-[13px] font-semibold text-[var(--color-ink)] transition-colors hover:text-[var(--color-accent)]"
              >
                修改密码
              </button>
            }
          />
        </Section>

        <Section title="账号管理">
          <DetailRow
            label="账号信息变更"
            value="姓名、账号、角色由公司管理员维护。"
          />
          <DetailRow
            label="退出登录"
            value="退出当前设备上的登录状态。"
            action={
              <button
                type="button"
                onClick={() => void logout()}
                className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[var(--color-danger)] transition-opacity hover:opacity-75"
              >
                <LogOut size={14} />
                退出
              </button>
            }
          />
        </Section>
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-16">
      <h3 className="text-[24px] font-semibold tracking-tight text-[var(--color-ink)]">
        {title}
      </h3>
      <div className="mt-6 divide-y divide-[var(--color-hairline)] border-b border-[var(--color-hairline)]">
        {children}
      </div>
    </section>
  );
}

function DetailRow({
  label,
  value,
  action,
  mono = false,
}: {
  label: string;
  value: ReactNode;
  action?: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="grid gap-3 py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
      <div className="min-w-0">
        <div className="text-[14px] font-semibold text-[var(--color-ink)]">{label}</div>
        <div
          className={
            mono
              ? "mt-1 truncate font-mono text-[13px] text-[var(--color-ink-muted)]"
              : "mt-1 truncate text-[13px] leading-5 text-[var(--color-ink-muted)]"
          }
        >
          {value}
        </div>
      </div>
      {action ? <div className="sm:pt-1">{action}</div> : null}
    </div>
  );
}

function PasswordField({
  label,
  value,
  onChange,
  autoComplete,
  hint,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  hint?: string;
}) {
  return (
    <label className="block">
      <span className="block text-[14px] font-semibold text-[var(--color-ink)]">{label}</span>
      <input
        type="password"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete={autoComplete}
        className="input-ink mt-2 max-w-md font-mono"
        placeholder="••••••••"
      />
      {hint ? (
        <span className="mt-2 block text-[12px] text-[var(--color-ink-subtle)]">{hint}</span>
      ) : null}
    </label>
  );
}
