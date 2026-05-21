"use client";

import Link from "next/link";
import { Suspense, useState, useEffect, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  ArrowLeft,
  Loader2,
  User,
  Lock,
  Eye,
  EyeOff,
  CheckCircle2,
  AlertCircle,
  TrendingUp,
} from "lucide-react";
import { toast } from "sonner";
import {
  useAuth,
  DEFAULT_AUTHENTICATED_PATH,
  REGISTER_PATH,
} from "@/shared/auth";

const BRAND = "#00C896";

function buildRegisterHref(search: { toString(): string }) {
  const params = new URLSearchParams(search.toString());
  return `${REGISTER_PATH}${params.toString() ? `?${params.toString()}` : ""}`;
}

/* ───────────────────────────────────────────────────────────────────────────
   Login Page — 安静、沉浸、品牌氛围
   ─────────────────────────────────────────────────────────────────────────── */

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
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const redirectTo = searchParams.get("next") || DEFAULT_AUTHENTICATED_PATH;
  const registerHref = buildRegisterHref(searchParams);

  /* ── Mouse parallax for left tagline ── */
  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      setMousePos({
        x: e.clientX / window.innerWidth - 0.5,
        y: e.clientY / window.innerHeight - 0.5,
      });
    };
    window.addEventListener("mousemove", handleMouseMove);
    return () => window.removeEventListener("mousemove", handleMouseMove);
  }, []);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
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
    <div
      className="relative h-screen w-full overflow-hidden"
      style={{ background: "linear-gradient(180deg, #f8f8f7 0%, #f3f3f1 100%)" }}
    >
      {/* ── Subtle noise texture ── */}
      <div
        className="pointer-events-none fixed inset-0 opacity-[0.3]"
        style={{
          backgroundImage: `url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.06 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E")`,
        }}
        aria-hidden
      />

      {/* ── Ultra-faint dot grid ── */}
      <div
        className="pointer-events-none fixed inset-0 opacity-[0.2]"
        style={{
          backgroundImage: `radial-gradient(circle, rgba(0,0,0,0.04) 1px, transparent 1px)`,
          backgroundSize: "40px 40px",
        }}
        aria-hidden
      />

      {/* ── Soft radial glow — top-left to bottom-right — with slow drift ── */}
      <div
        className="pointer-events-none fixed left-0 top-0 h-[700px] w-[700px] rounded-full blur-[120px]"
        style={{
          background: "radial-gradient(circle, rgba(0,200,150,0.035) 0%, transparent 65%)",
          animation: "glow-drift 20s ease-in-out infinite",
        }}
        aria-hidden
      />
      <div
        className="pointer-events-none fixed bottom-0 right-0 h-[500px] w-[500px] translate-x-1/4 translate-y-1/4 rounded-full blur-[100px]"
        style={{ background: "radial-gradient(circle, rgba(0,0,0,0.02) 0%, transparent 65%)" }}
        aria-hidden
      />

      {/* Back to home */}
      <Link
        href="/"
        className="fixed left-5 top-5 z-50 inline-flex items-center gap-1.5 rounded-full border border-white/70 bg-white/60 px-3 py-1.5 text-[13px] font-medium text-neutral-500 shadow-sm backdrop-blur-md transition-all duration-300 hover:bg-white/90 hover:text-neutral-900 hover:shadow-md"
      >
        <ArrowLeft size={14} strokeWidth={2} />
        首页
      </Link>

      {/* ── Layout ── */}
      <div className="mx-auto grid h-screen max-w-[1440px] grid-cols-1 items-stretch px-6 lg:grid-cols-[1fr_600px] lg:gap-20 lg:px-16">
        {/* LEFT — Brand Atmosphere */}
        <div className="relative hidden flex-col justify-center lg:flex">
          {/* Large editorial tagline — shifted down & right */}
          <div
            className="relative z-10 px-12 pt-20"
            style={{
              transform: `translate(${mousePos.x * 12}px, ${mousePos.y * 8}px)`,
              transition: "transform 0.3s ease-out",
            }}
          >
            <h2
              className="font-display leading-[1.05] tracking-[-0.03em]"
              style={{ fontSize: 56, color: "rgba(0,0,0,0.92)" }}
            >
              门店经营，
            </h2>
            <h2
              className="font-display leading-[1.05] tracking-[-0.03em]"
              style={{
                fontSize: 56,
                color: "rgba(0,0,0,0.35)",
                transform: `translate(${mousePos.x * 6}px, ${mousePos.y * 4}px)`,
                transition: "transform 0.3s ease-out",
              }}
            >
              应该更轻松。
            </h2>
          </div>

          {/* Floating glass cards — diagonal visual flow */}
          <div className="relative z-10 mt-20 px-12">
            <div className="relative h-[320px] w-full max-w-[480px]">
              {/* Card 1 — 营业正常：左上偏中 */}
              <div
                className="absolute left-[20px] top-[20px] rounded-2xl border border-white/50 bg-white/40 px-5 py-4 shadow-[0_8px_32px_rgba(0,0,0,0.04)] backdrop-blur-xl"
                style={{ animation: "floating 5s ease-in-out infinite" }}
              >
                <div className="flex items-center gap-2.5">
                  <CheckCircle2 size={16} strokeWidth={2} style={{ color: BRAND }} />
                  <span className="text-[13px] font-semibold" style={{ color: "rgba(0,0,0,0.82)" }}>
                    今日营业正常
                  </span>
                </div>
                <p className="mt-1 text-[12px]" style={{ color: "rgba(0,0,0,0.42)" }}>
                  订单同步成功
                </p>
              </div>

              {/* Card 2 — 库存稳定：左下 */}
              <div
                className="absolute left-[10px] top-[170px] rounded-2xl border border-white/50 bg-white/40 px-5 py-4 shadow-[0_8px_32px_rgba(0,0,0,0.04)] backdrop-blur-xl"
                style={{ animation: "floating 6s ease-in-out infinite 0.8s" }}
              >
                <div className="flex items-center gap-2.5">
                  <AlertCircle size={16} strokeWidth={2} className="text-amber-500" />
                  <span className="text-[13px] font-semibold" style={{ color: "rgba(0,0,0,0.82)" }}>
                    库存状态稳定
                  </span>
                </div>
                <p className="mt-1 text-[12px]" style={{ color: "rgba(0,0,0,0.42)" }}>
                  低库存商品 2 件
                </p>
              </div>

              {/* Card 3 — 今日营收：中间偏右 */}
              <div
                className="absolute right-[20px] top-[90px] rounded-2xl border border-white/50 bg-white/40 px-5 py-4 shadow-[0_8px_32px_rgba(0,0,0,0.04)] backdrop-blur-xl"
                style={{ animation: "floating 5.5s ease-in-out infinite 1.5s" }}
              >
                <div className="flex items-center gap-2">
                  <TrendingUp size={14} strokeWidth={2} style={{ color: BRAND }} />
                  <span className="text-[11px] font-medium" style={{ color: "rgba(0,0,0,0.38)" }}>
                    今日营收
                  </span>
                </div>
                <p className="mt-1 text-[20px] font-bold tracking-tight" style={{ color: "rgba(0,0,0,0.88)" }}>
                  ¥12,800
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT — Form */}
        <div className="flex flex-col justify-center overflow-y-auto py-14">
          {/* Logo + Badge */}
          <div className="mb-10 flex items-center gap-5">
            <Link
              href="/"
              className="inline-flex items-center gap-2.5 transition-opacity hover:opacity-60"
            >
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#111111]">
                <span className="text-[10px] font-bold text-white">CB</span>
              </div>
              <span className="text-[13px] font-semibold tracking-tight text-[#111111]">
                ComeBike
              </span>
            </Link>
            <div
              className="inline-flex items-center gap-2 rounded-full border border-white/50 bg-white/[0.72] px-3.5 py-1.5 text-[13px] font-semibold tracking-[-0.02em] text-black/[0.68] backdrop-blur-[18px] shadow-[0_8px_24px_rgba(0,0,0,0.06)] transition-all duration-300 hover:-translate-y-0.5 hover:border-black/[0.08] hover:shadow-[0_12px_30px_rgba(0,0,0,0.06)]"
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{
                  background: "linear-gradient(135deg, #00C896, #34D399)",
                  boxShadow: "0 0 12px rgba(0, 200, 150, 0.22)",
                }}
              />
              <span>实时库存 · 销售 · 财务同步</span>
            </div>
          </div>

          {/* Headline */}
          <h1
            className="font-bold leading-[0.95] tracking-[-0.05em]"
            style={{ fontSize: 48, color: "rgba(0,0,0,0.92)" }}
          >
            欢迎回来
          </h1>
          <p
            className="mt-6 max-w-[420px] font-normal"
            style={{ fontSize: 16, lineHeight: 1.6, color: "rgba(0,0,0,0.48)" }}
          >
            继续查看你的门店经营数据。
          </p>

          {/* Form */}
          <form className="mt-10 w-full max-w-[480px]" onSubmit={handleSubmit}>
            <div className="space-y-5">
              {/* Account */}
              <label className="group block">
                <span
                  className="mb-2.5 block"
                  style={{
                    fontSize: 13,
                    fontWeight: 600,
                    letterSpacing: "-0.01em",
                    color: "rgba(0,0,0,0.72)",
                  }}
                >
                  账号
                </span>
                <div className="relative">
                  <User
                    className="pointer-events-none absolute left-[18px] top-1/2 h-[16px] w-[16px] -translate-y-1/2 text-neutral-400 transition-colors duration-200 group-focus-within:text-neutral-600"
                    strokeWidth={1.5}
                  />
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="h-[60px] w-full rounded-2xl border border-[#e5e5e5] bg-white/80 px-5 pl-12 text-[15px] text-[#111] outline-none transition-all duration-300 placeholder:text-neutral-400 placeholder:transition-opacity placeholder:duration-300 focus:border-[#111] focus:bg-white focus:shadow-[0_0_0_4px_rgba(0,0,0,0.03)] focus:placeholder:opacity-40"
                    placeholder="邮箱或手机号"
                    autoComplete="username"
                    required
                  />
                </div>
              </label>

              {/* Password */}
              <label className="group block">
                <span
                  className="mb-2.5 block"
                  style={{
                    fontSize: 13,
                    fontWeight: 600,
                    letterSpacing: "-0.01em",
                    color: "rgba(0,0,0,0.72)",
                  }}
                >
                  密码
                </span>
                <div className="relative">
                  <Lock
                    className="pointer-events-none absolute left-[18px] top-1/2 h-[16px] w-[16px] -translate-y-1/2 text-neutral-400 transition-colors duration-200 group-focus-within:text-neutral-600"
                    strokeWidth={1.5}
                  />
                  <input
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="h-[60px] w-full rounded-2xl border border-[#e5e5e5] bg-white/80 px-5 pl-12 pr-12 text-[15px] text-[#111] outline-none transition-all duration-300 placeholder:text-neutral-400 placeholder:transition-opacity placeholder:duration-300 focus:border-[#111] focus:bg-white focus:shadow-[0_0_0_4px_rgba(0,0,0,0.03)] focus:placeholder:opacity-40"
                    placeholder="你的密码"
                    autoComplete="current-password"
                    required
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? "隐藏密码" : "显示密码"}
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-neutral-400 transition-colors hover:text-neutral-600"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </label>
            </div>

            {/* Remember me + Forgot password */}
            <div className="mt-5 flex items-center justify-between">
              <label className="inline-flex cursor-pointer items-center gap-2.5 text-[13px] text-neutral-500 select-none">
                <input
                  type="checkbox"
                  name="rememberMe"
                  className="peer sr-only"
                />
                <span
                  aria-hidden
                  className="relative flex h-[15px] w-[15px] items-center justify-center rounded-[3px] bg-white shadow-[inset_0_0_0_1px_rgba(0,0,0,0.12)] transition peer-checked:bg-[#111111] peer-checked:shadow-[inset_0_0_0_1px_#111111]"
                >
                  <svg
                    className="h-[9px] w-[9px] scale-0 text-white transition-transform duration-150 peer-checked:scale-100"
                    viewBox="0 0 10 10"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <polyline points="1.5,5 4,7.5 8.5,2.5" />
                  </svg>
                </span>
                <span>保持登录状态</span>
              </label>
              <button
                type="button"
                onClick={() => {
                  toast("暂未开放自助重置密码，请联系管理员处理。");
                }}
                className="text-[13px] font-medium text-neutral-500 transition-colors hover:text-[#111111]"
              >
                忘记密码？
              </button>
            </div>

            {error ? (
              <div
                role="alert"
                className="mt-5 flex items-start gap-2.5 rounded-xl bg-red-50 px-3.5 py-2.5 text-[14px] text-red-600"
              >
                <span className="mt-[5px] h-1.5 w-1.5 shrink-0 rounded-full bg-red-500" />
                <span>{error}</span>
              </div>
            ) : null}

            {/* Submit button — subtle gradient + hover float + shine flow */}
            <button
              type="submit"
              disabled={busy}
              className="group relative mt-6 flex h-14 w-full items-center justify-center gap-2.5 overflow-hidden rounded-full text-[16px] font-semibold text-white transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_20px_40px_rgba(0,0,0,0.15)] active:translate-y-0 disabled:cursor-not-allowed disabled:opacity-60"
              style={{
                letterSpacing: "-0.02em",
                background: "linear-gradient(135deg, #111111 0%, #050505 40%, #151515 100%)",
                backgroundSize: "200% 200%",
                backgroundPosition: "0% 0%",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.backgroundPosition = "100% 100%";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.backgroundPosition = "0% 0%";
              }}
            >
              {busy ? (
                <Loader2 className="h-5 w-5 animate-spin" />
              ) : (
                <>
                  <span className="relative z-10">进入 ComeBike</span>
                  <ArrowRight className="relative z-10 h-5 w-5 transition-transform duration-300 group-hover:translate-x-1" />
                </>
              )}
            </button>
          </form>

          <div className="mt-6">
            <p className="text-[14px]" style={{ color: "rgba(0,0,0,0.42)" }}>
              还没有账号？{" "}
              <Link
                href={registerHref}
                className="font-medium text-[#111111] underline underline-offset-4 decoration-neutral-300 transition hover:decoration-[#111111]"
              >
                去获取账号
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
