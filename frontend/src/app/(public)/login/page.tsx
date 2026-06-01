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
  X,
} from "lucide-react";
import {
  useAuth,
  DEFAULT_AUTHENTICATED_PATH,
  REGISTER_PATH,
} from "@/shared/auth";
import { ProductLogo } from "@/shared/ui/ProductLogo";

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
  const [passwordHelpOpen, setPasswordHelpOpen] = useState(false);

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
        </div>

        {/* RIGHT — Form */}
        <div className="flex flex-col justify-center overflow-y-auto py-14">
          {/* Logo */}
          <div className="mb-10 flex items-center gap-5">
            <Link
              href="/"
              className="inline-flex items-center gap-2.5 transition-opacity hover:opacity-60"
            >
              <ProductLogo mark alt="金车管" priority className="h-7 w-7 shrink-0 rounded-lg" />
              <span className="text-[13px] font-semibold tracking-tight text-[#111111]">
                金车管
              </span>
            </Link>
          </div>

          {/* Headline */}
          <h1
            className="font-bold leading-[0.95] tracking-[-0.05em]"
            style={{ fontSize: 48, color: "rgba(0,0,0,0.92)" }}
          >
            欢迎回来
          </h1>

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

            {/* Forgot password */}
            <div className="mt-5 flex items-center justify-end">
              <button
                type="button"
                onClick={() => setPasswordHelpOpen(true)}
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
                  <span className="relative z-10">进入金车管</span>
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

      {passwordHelpOpen ? (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/20 px-4 backdrop-blur-sm">
          <div className="w-full max-w-[430px] rounded-[24px] border border-white/70 bg-white/90 p-6 shadow-[0_24px_80px_rgba(0,0,0,0.16)]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-[20px] font-semibold tracking-[-0.03em] text-[#111111]">
                  找回密码
                </h2>
                <p className="mt-2 text-[13px] leading-6 text-neutral-500">
                  为了保护门店数据，金车管不支持仅凭账号在登录页直接改密码。
                </p>
              </div>
              <button
                type="button"
                aria-label="关闭"
                onClick={() => setPasswordHelpOpen(false)}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-neutral-400 transition hover:bg-neutral-100 hover:text-neutral-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-5 space-y-3 text-[14px] leading-6 text-neutral-700">
              <div className="rounded-2xl bg-neutral-50 px-4 py-3">
                员工账号：联系本公司超级管理员，在「后台管理 → 系统用户」里重置密码。
              </div>
              <div className="rounded-2xl bg-neutral-50 px-4 py-3">
                公司唯一超级管理员：联系平台管理员，为客户公司管理员重置密码。
              </div>
            </div>

            <button
              type="button"
              onClick={() => setPasswordHelpOpen(false)}
              className="mt-6 flex h-11 w-full items-center justify-center rounded-full bg-[#111111] text-[14px] font-semibold text-white transition hover:bg-black"
            >
              我知道了
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
