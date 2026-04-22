"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowRight, Loader2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useAuth } from "@/components/layout/AuthProvider";
import { DEFAULT_AUTHENTICATED_PATH, LOGIN_PATH, PRICING_PATH } from "@/lib/auth/constants";

const planLabels: Record<string, string> = {
  basic: "基础版",
  pro: "专业版",
  chain: "连锁版",
  trial: "7 天免费试用",
};

function buildLoginHref(search: { toString(): string }) {
  const params = new URLSearchParams(search.toString());
  return `${LOGIN_PATH}${params.toString() ? `?${params.toString()}` : ""}`;
}

export default function RegisterPage() {
  const { register } = useAuth();
  const searchParams = useSearchParams();
  const [companyName, setCompanyName] = useState("");
  const [realName, setRealName] = useState("");
  const [username, setUsername] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const redirectTo = searchParams.get("next") || DEFAULT_AUTHENTICATED_PATH;
  const planLabel = useMemo(() => {
    const plan = searchParams.get("plan") || "";
    return planLabels[plan] ?? "ComeBike 试用账号";
  }, [searchParams]);
  const isTrialMode = searchParams.get("mode") === "trial";

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (password !== confirmPassword) {
      setError("两次输入的密码不一致");
      return;
    }

    setBusy(true);
    setError(null);
    try {
      await register(
        {
          company_name: companyName,
          real_name: realName,
          username,
          phone: phone || undefined,
          password,
        },
        redirectTo
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "注册失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#fafaf8] px-6 py-6 text-neutral-950">
      <div className="mx-auto grid min-h-[calc(100vh-48px)] max-w-6xl gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <section className="rounded-[28px] border border-neutral-200 bg-white px-6 py-7 shadow-[0_24px_70px_rgba(15,23,42,0.06)] md:px-8 md:py-8">
          <div className="flex items-center justify-between gap-4">
            <Link href={PRICING_PATH} className="text-sm font-medium text-neutral-500 transition hover:text-neutral-800">
              返回订阅方案
            </Link>
            {isTrialMode ? (
              <div className="rounded-full bg-amber-50 px-3 py-1 text-sm font-medium text-amber-800">
                免费试用 7 天
              </div>
            ) : null}
          </div>

          <div className="mt-8 max-w-xl">
            <h1 className="text-[34px] font-semibold tracking-[-0.05em] text-neutral-950">
              创建你的 ComeBike 账户
            </h1>
            <p className="mt-4 text-[15px] leading-7 text-neutral-500">
              注册完成后将直接进入系统。当前选择：{planLabel}。
            </p>
          </div>

          <form className="mt-8 space-y-4" onSubmit={handleSubmit}>
            <div className="grid gap-4 md:grid-cols-2">
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-neutral-800">公司名称</span>
                <input
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  className="h-12 w-full rounded-2xl border border-neutral-200 bg-white px-4 text-[15px] outline-none transition focus:border-neutral-400"
                  placeholder="例如：闪行电动车"
                  autoComplete="organization"
                  required
                />
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-neutral-800">联系人</span>
                <input
                  value={realName}
                  onChange={(e) => setRealName(e.target.value)}
                  className="h-12 w-full rounded-2xl border border-neutral-200 bg-white px-4 text-[15px] outline-none transition focus:border-neutral-400"
                  placeholder="请输入姓名"
                  autoComplete="name"
                  required
                />
              </label>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-neutral-800">登录邮箱</span>
                <input
                  type="email"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="h-12 w-full rounded-2xl border border-neutral-200 bg-white px-4 text-[15px] outline-none transition focus:border-neutral-400"
                  placeholder="you@example.com"
                  autoComplete="username"
                  required
                />
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-neutral-800">手机号</span>
                <input
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="h-12 w-full rounded-2xl border border-neutral-200 bg-white px-4 text-[15px] outline-none transition focus:border-neutral-400"
                  placeholder="选填，用于联系"
                  autoComplete="tel"
                />
              </label>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-neutral-800">密码</span>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="h-12 w-full rounded-2xl border border-neutral-200 bg-white px-4 text-[15px] outline-none transition focus:border-neutral-400"
                  placeholder="至少 6 位"
                  autoComplete="new-password"
                  required
                />
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-neutral-800">确认密码</span>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="h-12 w-full rounded-2xl border border-neutral-200 bg-white px-4 text-[15px] outline-none transition focus:border-neutral-400"
                  placeholder="再次输入密码"
                  autoComplete="new-password"
                  required
                />
              </label>
            </div>

            {error ? (
              <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                {error}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={busy}
              className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-2xl bg-neutral-950 text-[15px] font-medium text-white transition hover:bg-black disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? <Loader2 size={18} className="animate-spin" /> : null}
              注册并进入系统
            </button>
          </form>

          <div className="mt-6 text-sm text-neutral-500">
            已有账号？{" "}
            <Link href={buildLoginHref(searchParams)} className="font-semibold text-neutral-900">
              去登录
            </Link>
          </div>
        </section>

        <aside className="flex flex-col justify-between rounded-[28px] bg-neutral-950 p-7 text-white shadow-[0_24px_70px_rgba(15,23,42,0.14)]">
          <div>
            <div className="inline-flex items-center rounded-full bg-white/10 px-3 py-1 text-sm font-medium text-white/90">
              注册完成即可开用
            </div>
            <h2 className="mt-6 text-3xl font-semibold tracking-tight">
              先跑经营，再决定是否付费。
            </h2>
            <p className="mt-4 max-w-md text-sm leading-7 text-white/70">
              你创建的是首个公司管理员账号。进入系统后，会自动开启 7 天试用，并保留当前选择的开通意向。
            </p>
          </div>

          <div className="mt-8 space-y-3 rounded-[24px] border border-white/10 bg-white/5 p-5">
            {[
              "注册成功后直接进入 Dashboard",
              "试用期间可完整体验库存、采购、销售与财务模块",
              "后续付费开通时，可继续沿用现在录入的数据",
            ].map((item) => (
              <div key={item} className="flex items-start gap-3 text-sm text-white/80">
                <span className="mt-1 inline-flex h-5 w-5 items-center justify-center rounded-full bg-white text-neutral-950">
                  <ArrowRight size={12} />
                </span>
                <span>{item}</span>
              </div>
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}
