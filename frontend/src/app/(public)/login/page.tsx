"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { useAuth, DEFAULT_AUTHENTICATED_PATH, REGISTER_PATH } from "@/shared/auth";
import { SignInPage } from "@/shared/ui/SignInPage";

function buildRegisterHref(search: { toString(): string }) {
  const params = new URLSearchParams(search.toString());
  return `${REGISTER_PATH}${params.toString() ? `?${params.toString()}` : ""}`;
}

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const redirectTo = searchParams.get("next") || DEFAULT_AUTHENTICATED_PATH;
  const registerHref = buildRegisterHref(searchParams);
  const isTrialMode = searchParams.get("mode") === "trial";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const formData = new FormData(event.currentTarget);
    const username = String(formData.get("username") ?? "").trim();
    const password = String(formData.get("password") ?? "");

    setBusy(true);
    setError(null);

    try {
      await login({ username, password }, redirectTo);
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative">
      {/* back-to-home pill — editorial style */}
      <div className="pointer-events-none absolute left-6 top-6 z-20 md:left-10 md:top-10">
        <Link
          href="/"
          className="pointer-events-auto inline-flex h-8 items-center gap-1.5 rounded-full bg-[var(--color-surface)]/90 px-3 text-[12px] font-medium text-[var(--color-ink-muted)] shadow-[inset_0_0_0_1px_var(--color-hairline)] backdrop-blur transition hover:text-[var(--color-ink)] hover:shadow-[inset_0_0_0_1px_var(--color-hairline-strong)]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          返回首页
        </Link>
      </div>

      <SignInPage
        title="欢迎回来"
        description={
          <>
            输入账号信息，继续进入 ComeBike 门店经营系统。
            {isTrialMode ? (
              <span className="ml-1 text-[var(--color-accent)]">
                登录后可继续你的 7 天免费试用。
              </span>
            ) : null}
          </>
        }
        accountLabel="登录账号"
        accountPlaceholder="用户名或手机号"
        accountInputType="text"
        accountName="username"
        passwordLabel="登录密码"
        passwordPlaceholder="你的密码"
        rememberMeLabel="保持登录状态"
        resetPasswordLabel="忘记密码?"
        submitLabel="登录"
        dividerLabel="或使用以下方式继续"
        googleLabel="使用 Google 继续"
        createAccountPrompt="还没有账号？"
        createAccountLabel="创建账号"
        onSignIn={handleSubmit}
        onGoogleSignIn={() => {
          toast("Google 登录暂未开放");
        }}
        onResetPassword={() => {
          toast("暂未开放自助重置密码，请联系管理员处理。");
        }}
        onCreateAccount={() => {
          router.push(registerHref);
        }}
        errorMessage={error}
        isSubmitting={busy}
      />
    </div>
  );
}
