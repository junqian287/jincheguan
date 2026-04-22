"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/layout/AuthProvider";
import SignInPageDemo from "@/components/ui/sign-in-demo";
import { DEFAULT_AUTHENTICATED_PATH, REGISTER_PATH } from "@/lib/auth/constants";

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
      <div
        className="pointer-events-none animate-element absolute left-4 top-4 z-20 md:left-6 md:top-6"
        style={{ animationDelay: "120ms" }}
      >
        <Link
          href="/"
          className="pointer-events-auto inline-flex items-center gap-2 rounded-full border border-border/70 bg-background/85 px-4 py-2 text-sm font-medium text-foreground shadow-sm backdrop-blur-md transition hover:border-border hover:bg-background"
        >
          <ArrowLeft className="size-4" />
          返回首页
        </Link>
      </div>

      <SignInPageDemo
        title={
          <span className="font-light tracking-tighter text-foreground">
            欢迎回来
          </span>
        }
        description={
          <span>
            输入你的账号信息，继续进入 ComeBike 门店经营系统。
            {isTrialMode ? (
              <span className="ml-1 text-amber-600">
                登录后可继续你的 7 天免费试用。
              </span>
            ) : null}
          </span>
        }
        accountLabel="登录账号"
        accountPlaceholder="请输入用户名或手机号"
        accountInputType="text"
        accountName="username"
        passwordLabel="登录密码"
        passwordPlaceholder="请输入你的密码"
        rememberMeLabel="保持登录状态"
        resetPasswordLabel="重置密码"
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
