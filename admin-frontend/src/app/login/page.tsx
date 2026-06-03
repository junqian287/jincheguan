"use client";

import { Suspense, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { Eye, EyeOff, Loader2, Lock, User } from "lucide-react";
import { DEFAULT_AUTHENTICATED_PATH, useAuth } from "@/shared/auth";
import { ProductLogo } from "@/shared/ui";

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginPageContent />
    </Suspense>
  );
}

function LoginPageContent() {
  const { login } = useAuth();
  const searchParams = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const redirectTo = searchParams.get("next") || DEFAULT_AUTHENTICATED_PATH;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("请输入账号和密码");
      return;
    }

    setBusy(true);
    setError(null);
    try {
      await login({ username: username.trim(), password }, redirectTo);
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative flex h-screen min-h-[640px] w-full items-center justify-center overflow-hidden bg-[var(--color-canvas)] px-6">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_25%_15%,rgba(42,157,143,0.08),transparent_32%),radial-gradient(circle_at_78%_82%,rgba(28,32,38,0.05),transparent_36%)]" />
      <section className="card-editorial relative z-10 w-full max-w-[440px] overflow-hidden p-8 shadow-[0_24px_80px_rgb(15_23_42_/_0.10)]">
        <div className="mb-8 flex items-center gap-3">
          <ProductLogo mark alt="金车管" priority className="h-9 w-9 rounded-lg" />
          <div>
            <h1 className="text-[20px] font-semibold tracking-tight text-[var(--color-ink)]">
              金车管平台后台
            </h1>
            <p className="mt-1 text-[12px] text-[var(--color-ink-muted)]">
              仅限平台管理员登录
            </p>
          </div>
        </div>

        <form className="space-y-5" onSubmit={handleSubmit}>
          <label className="block">
            <span className="label-caps">账号</span>
            <div className="relative mt-2">
              <User
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-subtle)]"
              />
              <input
                type="text"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                className="input-ink h-11 w-full pl-9"
                autoComplete="username"
                placeholder="平台管理员账号"
                required
              />
            </div>
          </label>

          <label className="block">
            <span className="label-caps">密码</span>
            <div className="relative mt-2">
              <Lock
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-subtle)]"
              />
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="input-ink h-11 w-full px-9"
                autoComplete="current-password"
                placeholder="请输入密码"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((value) => !value)}
                className="absolute right-2 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-[var(--color-ink-subtle)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                aria-label={showPassword ? "隐藏密码" : "显示密码"}
              >
                {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </label>

          {error ? (
            <div className="rounded-md border border-[var(--color-danger-border)] bg-[var(--color-danger-wash)] px-3 py-2 text-[13px] text-[var(--color-danger)]">
              {error}
            </div>
          ) : null}

          <button type="submit" disabled={busy} className="btn-ink h-11 w-full disabled:opacity-60">
            {busy ? <Loader2 size={15} className="animate-spin" /> : null}
            登录
          </button>
        </form>
      </section>
    </div>
  );
}
