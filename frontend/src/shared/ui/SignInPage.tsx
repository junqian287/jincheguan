"use client";

import {
  useState,
  type FormEvent,
  type HTMLInputTypeAttribute,
  type ReactNode,
} from "react";
import { Eye, EyeOff, Loader2, ArrowUpRight } from "lucide-react";
import { cn } from "@/shared/lib/utils";

/* --------------------------------------------------------------------------
 *  SignInPage — Editorial split (dark rail · light canvas)
 *  See frontend/DESIGN.md for the design tokens.
 * ------------------------------------------------------------------------ */

const GoogleIcon = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    className="h-4 w-4"
    viewBox="0 0 48 48"
    aria-hidden
  >
    <path
      fill="#FFC107"
      d="M43.611 20.083H42V20H24v8h11.303c-1.649 4.657-6.08 8-11.303 8-6.627 0-12-5.373-12-12s5.373-12 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-2.641-.21-5.236-.611-7.743z"
    />
    <path
      fill="#FF3D00"
      d="M6.306 14.691l6.571 4.819C14.655 15.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 16.318 4 9.656 8.337 6.306 14.691z"
    />
    <path
      fill="#4CAF50"
      d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.202 0-9.619-3.317-11.283-7.946l-6.522 5.025C9.505 39.556 16.227 44 24 44z"
    />
    <path
      fill="#1976D2"
      d="M43.611 20.083H42V20H24v8h11.303c-.792 2.237-2.231 4.166-4.087 5.571l6.19 5.238C42.022 35.026 44 30.038 44 24c0-2.641-.21-5.236-.611-7.743z"
    />
  </svg>
);

export interface Testimonial {
  avatarSrc: string;
  name: string;
  handle: string;
  text: string;
}

export interface SignInPageProps {
  title?: ReactNode;
  description?: ReactNode;
  heroImageSrc?: string;
  testimonials?: Testimonial[];
  onSignIn?: (event: FormEvent<HTMLFormElement>) => void | Promise<void>;
  onGoogleSignIn?: () => void;
  onResetPassword?: () => void;
  onCreateAccount?: () => void;
  errorMessage?: ReactNode;
  isSubmitting?: boolean;
  submitLabel?: ReactNode;
  googleLabel?: ReactNode;
  accountLabel?: ReactNode;
  accountPlaceholder?: string;
  accountInputType?: HTMLInputTypeAttribute;
  accountName?: string;
  passwordLabel?: ReactNode;
  passwordPlaceholder?: string;
  rememberMeLabel?: ReactNode;
  resetPasswordLabel?: ReactNode;
  dividerLabel?: ReactNode;
  createAccountPrompt?: ReactNode;
  createAccountLabel?: ReactNode;
  className?: string;
}

export function SignInPage({
  title = "欢迎回来",
  description = "输入账号信息，继续进入 ComeBike 门店经营系统。",
  onSignIn,
  onGoogleSignIn,
  onResetPassword,
  onCreateAccount,
  errorMessage,
  isSubmitting = false,
  submitLabel = "登录",
  googleLabel = "使用 Google 继续",
  accountLabel = "登录账号",
  accountPlaceholder = "用户名或手机号",
  accountInputType = "text",
  accountName = "username",
  passwordLabel = "登录密码",
  passwordPlaceholder = "你的密码",
  rememberMeLabel = "保持登录状态",
  resetPasswordLabel = "重置密码",
  dividerLabel = "或使用以下方式继续",
  createAccountPrompt = "还没有账号？",
  createAccountLabel = "创建账号",
  className,
}: SignInPageProps) {
  const [showPassword, setShowPassword] = useState(false);

  return (
    <div
      className={cn(
        "relative flex min-h-[100dvh] w-full bg-[var(--color-canvas)]",
        className
      )}
    >
      {/* -------------------------------- LEFT — editorial dark rail */}
      <aside
        className="relative hidden overflow-hidden bg-[var(--color-rail)] text-[var(--color-rail-ink)] lg:flex lg:w-[46%] lg:flex-col lg:justify-between"
        aria-hidden
      >
        {/* soft terracotta wash */}
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.55]"
          style={{
            backgroundImage:
              "radial-gradient(720px 360px at 85% -10%, hsl(14 65% 52% / 0.22), transparent 60%), radial-gradient(520px 300px at 5% 115%, hsl(14 65% 52% / 0.10), transparent 60%)",
          }}
        />
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.35] mix-blend-overlay"
          style={{
            backgroundImage:
              "url(\"data:image/svg+xml;utf8,<svg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.08 0'/></filter><rect width='100%25' height='100%25' filter='url(%23n)'/></svg>\")",
          }}
        />

        {/* top — brand lockup */}
        <div className="relative z-10 flex items-center gap-3 px-12 pt-12">
          <div className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--color-accent)] text-[var(--color-accent-ink)] font-mono text-[13px] font-medium shadow-[inset_0_1px_0_rgb(255_255_255_/_0.18)]">
            C
          </div>
          <span className="font-display text-[22px] leading-none tracking-[-0.01em]">
            ComeBike
          </span>
          <span className="ml-1 text-[10px] font-medium uppercase tracking-[0.22em] text-[var(--color-rail-ink-subtle)]">
            Operations
          </span>
        </div>

        {/* middle — editorial tagline */}
        <div className="relative z-10 max-w-[460px] px-12">
          <div className="flex items-center gap-3 text-[10.5px] font-medium uppercase tracking-[0.22em] text-[var(--color-rail-ink-subtle)]">
            <span className="h-px w-8 bg-[var(--color-rail-ink-subtle)]/60" />
            Merchant Console · v2
          </div>
          <h2 className="mt-5 font-display text-[52px] leading-[1.05] tracking-[-0.02em] text-[var(--color-rail-ink)]">
            把门店经营，
            <br />
            交给一个
            <span className="font-display-italic text-[var(--color-accent)]">
              {" "}
              安静
            </span>
            的系统。
          </h2>
          <p className="mt-6 max-w-[420px] text-[13.5px] leading-[1.7] text-[var(--color-rail-ink-muted)]">
            采购、销售、库存、收支——
            一个后台，统一处理。没有多余的按钮，没有花哨的图表。
            只做一件事：让老板看得见真实经营数据。
          </p>
        </div>

        {/* bottom — dotted rule + signature line */}
        <div className="relative z-10 flex items-end justify-between px-12 pb-12">
          <div className="space-y-3">
            <div className="h-px w-12 bg-[var(--color-rail-ink-subtle)]/40" />
            <div className="font-mono text-[11px] leading-tight tracking-wide text-[var(--color-rail-ink-subtle)]">
              © {new Date().getFullYear()} ComeBike.
              <br />
              All numbers tell a story.
            </div>
          </div>
          <div className="flex items-center gap-2 text-[10.5px] font-medium uppercase tracking-[0.18em] text-[var(--color-rail-ink-subtle)]">
            <span className="dot-pulse text-[var(--color-accent)]" />
            System Operational
          </div>
        </div>
      </aside>

      {/* -------------------------------- RIGHT — the form */}
      <section className="relative flex flex-1 flex-col">
        {/* top bar (mobile brand + desktop locale/help) */}
        <div className="flex items-center justify-between px-6 pt-6 md:px-10 md:pt-8 lg:px-14 lg:pt-10">
          <div className="flex items-center gap-2.5 lg:hidden">
            <div className="flex h-7 w-7 items-center justify-center rounded-[6px] bg-[var(--color-accent)] text-[var(--color-accent-ink)] font-mono text-[12px] font-medium">
              C
            </div>
            <span className="font-display text-[17px] leading-none tracking-[-0.01em] text-[var(--color-ink)]">
              ComeBike
            </span>
          </div>
          <div className="ml-auto flex items-center gap-1.5 text-[11px] text-[var(--color-ink-subtle)]">
            <span className="hidden sm:inline">Press</span>
            <span className="kbd">⏎</span>
            <span className="hidden sm:inline">to sign in</span>
          </div>
        </div>

        <div className="flex flex-1 items-center justify-center px-6 py-10 md:px-10 lg:px-14">
          <div className="w-full max-w-[400px]">
            {/* eyebrow + title + subtitle */}
            <div className="space-y-4">
              <div className="flex items-center gap-3 text-[10.5px] font-medium uppercase tracking-[0.22em] text-[var(--color-ink-subtle)]">
                <span className="h-px w-6 bg-[var(--color-hairline-strong)]" />
                Sign in
              </div>
              <h1 className="text-[44px] leading-[1.05] tracking-[-0.02em] text-[var(--color-ink)]">
                {title}
              </h1>
              <p className="text-[13.5px] leading-[1.65] text-[var(--color-ink-muted)] text-pretty">
                {description}
              </p>
            </div>

            <form className="mt-10 space-y-6" onSubmit={onSignIn}>
              {/* username */}
              <div className="space-y-2">
                <label
                  htmlFor="signin-account"
                  className="label-caps flex items-center justify-between text-[var(--color-ink-muted)]"
                >
                  <span>{accountLabel}</span>
                </label>
                <input
                  id="signin-account"
                  name={accountName}
                  type={accountInputType}
                  placeholder={accountPlaceholder}
                  autoComplete="username"
                  required
                  autoCapitalize="none"
                  spellCheck={false}
                  className="input-ink"
                />
              </div>

              {/* password */}
              <div className="space-y-2">
                <label
                  htmlFor="signin-password"
                  className="label-caps flex items-center justify-between text-[var(--color-ink-muted)]"
                >
                  <span>{passwordLabel}</span>
                  <button
                    type="button"
                    onClick={(event) => {
                      event.preventDefault();
                      onResetPassword?.();
                    }}
                    className="text-[10.5px] font-medium normal-case tracking-normal text-[var(--color-ink-muted)] transition hover:text-[var(--color-accent)]"
                  >
                    {resetPasswordLabel}
                  </button>
                </label>
                <div className="relative">
                  <input
                    id="signin-password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    placeholder={passwordPlaceholder}
                    autoComplete="current-password"
                    required
                    className="input-ink pr-11"
                  />
                  <button
                    type="button"
                    aria-label={showPassword ? "隐藏密码" : "显示密码"}
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-[var(--color-ink-subtle)] transition-colors hover:text-[var(--color-ink)]"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              {errorMessage ? (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-[6px] bg-[var(--color-danger-wash)] px-3 py-2.5 text-[12.5px] leading-relaxed text-[var(--color-danger)] shadow-[inset_0_0_0_1px_hsl(2_70%_90%)]"
                >
                  <span className="mt-[5px] h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--color-danger)]" />
                  <span>{errorMessage}</span>
                </div>
              ) : null}

              <div className="flex items-center justify-between pt-1">
                <label className="inline-flex cursor-pointer items-center gap-2 text-[12.5px] text-[var(--color-ink-muted)] select-none">
                  <input
                    type="checkbox"
                    name="rememberMe"
                    className="peer sr-only"
                  />
                  <span
                    aria-hidden
                    className="relative flex h-[15px] w-[15px] items-center justify-center rounded-[3px] bg-[var(--color-surface)] shadow-[inset_0_0_0_1px_var(--color-hairline-strong)] transition peer-checked:bg-[var(--color-ink)] peer-checked:shadow-[inset_0_0_0_1px_var(--color-ink)]"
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
                  <span>{rememberMeLabel}</span>
                </label>
              </div>

              <button
                type="submit"
                disabled={isSubmitting}
                className={cn(
                  "btn-ink relative w-full !h-11 !text-[14px]",
                  "disabled:cursor-not-allowed disabled:opacity-70"
                )}
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>登录中…</span>
                  </>
                ) : (
                  <>
                    <span>{submitLabel}</span>
                    <ArrowUpRight className="h-4 w-4 opacity-70 transition-transform duration-200 group-hover:translate-x-0.5" />
                  </>
                )}
              </button>
            </form>

            {/* divider */}
            <div className="relative my-8 flex items-center justify-center">
              <span className="divider-hair w-full" />
              <span className="absolute bg-[var(--color-canvas)] px-3 text-[10px] font-medium uppercase tracking-[0.2em] text-[var(--color-ink-subtle)]">
                {dividerLabel}
              </span>
            </div>

            {/* google */}
            <button
              type="button"
              onClick={onGoogleSignIn}
              className="btn-outline w-full !h-11 !text-[13.5px]"
            >
              <GoogleIcon />
              <span>{googleLabel}</span>
            </button>

            {/* footer — create account */}
            <p className="mt-8 text-center text-[12.5px] text-[var(--color-ink-muted)]">
              {createAccountPrompt}{" "}
              <button
                type="button"
                onClick={(event) => {
                  event.preventDefault();
                  onCreateAccount?.();
                }}
                className="font-medium text-[var(--color-ink)] underline underline-offset-[5px] decoration-[var(--color-hairline-strong)] transition hover:decoration-[var(--color-accent)] hover:text-[var(--color-accent)]"
              >
                {createAccountLabel}
              </button>
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
