"use client";

import { useState } from "react";
import { Apple, Chrome, Loader2 } from "lucide-react";
import { useAuth } from "@/components/layout/AuthProvider";

function BrandMark() {
  return (
    <div className="flex items-center justify-center gap-3">
      <div className="relative h-7 w-7">
        <span className="absolute left-0 top-0 h-4.5 w-4.5 rounded-md border-[3px] border-sky-500" />
        <span className="absolute bottom-0 right-0 h-4.5 w-4.5 rounded-md bg-sky-500" />
      </div>
      <span className="text-[20px] font-semibold tracking-[-0.03em] text-neutral-900">
        Bikeflow
      </span>
    </div>
  );
}

function SocialButton({
  icon,
  children,
}: {
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      disabled
      className="inline-flex h-11 w-full items-center justify-center gap-3 rounded-[13px] border border-neutral-700 bg-neutral-900 px-4 text-[14px] font-medium text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
      title="暂未开放第三方登录"
    >
      {icon}
      <span>{children}</span>
    </button>
  );
}

export default function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login({ username, password });
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#fafaf8] px-6 py-4 text-neutral-950">
      <div className="mx-auto flex min-h-[calc(100vh-32px)] max-w-2xl items-center justify-center">
        <div className="w-full max-w-[500px]">
          <BrandMark />

          <div className="mt-7 text-center">
            <h1 className="text-[32px] font-semibold tracking-[-0.05em] text-neutral-900">
              登录您的账户
            </h1>
            <p className="mt-4 text-[14px] text-neutral-500">
              欢迎回来！请输入您的详细信息。
            </p>
          </div>

          <form className="mt-8" onSubmit={handleSubmit}>
            <div>
              <label className="mb-2 flex items-center gap-2.5 text-[15px] font-medium text-neutral-800">
                <span>邮箱</span>
              </label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="h-[50px] w-full rounded-[15px] border border-neutral-200 bg-white px-4 text-[15px] text-neutral-900 shadow-[0_2px_8px_rgba(15,23,42,0.04)] outline-none transition placeholder:text-neutral-400 focus:border-neutral-400"
                placeholder="you@example.com"
                autoComplete="username"
              />
            </div>

            <div className="mt-4.5">
              <div className="mb-2 flex items-center justify-between gap-4 text-[15px] font-medium text-neutral-800">
                <div className="flex items-center gap-3">
                  <span>密码</span>
                </div>
                <button
                  type="button"
                  className="text-[14px] font-normal text-neutral-500 transition hover:text-neutral-700"
                >
                  忘记密码？
                </button>
              </div>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-[50px] w-full rounded-[15px] border border-neutral-200 bg-white px-4 text-[15px] text-neutral-900 shadow-[0_2px_8px_rgba(15,23,42,0.04)] outline-none transition placeholder:text-neutral-400 focus:border-neutral-400"
                placeholder="••••••••"
                autoComplete="current-password"
              />
            </div>

            {error ? (
              <div className="mt-6 rounded-[18px] border border-red-200 bg-red-50 px-5 py-4 text-base text-red-700">
                {error}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={busy}
              className="mt-4.5 inline-flex h-[48px] w-full items-center justify-center gap-2 rounded-[15px] bg-neutral-900 text-[15px] font-medium text-white transition hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? <Loader2 size={20} className="animate-spin" /> : null}
              登录
            </button>
          </form>

          <div className="mt-6 flex items-center gap-4 text-[13px] text-neutral-500">
            <div className="h-px flex-1 border-t border-dashed border-neutral-300" />
            <span>或</span>
            <div className="h-px flex-1 border-t border-dashed border-neutral-300" />
          </div>

          <div className="mt-5 space-y-2.5">
            <SocialButton icon={<Chrome size={22} />}>
              使用 Google 继续
            </SocialButton>
            <SocialButton icon={<Apple size={22} />}>
              使用 Apple 继续
            </SocialButton>
          </div>

          <div className="mt-5 text-center text-[14px] text-neutral-500">
            没有账户？{" "}
            <button type="button" className="font-semibold text-neutral-900">
              注册
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
