"use client";

import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";
import { ArrowLeft, ArrowUpRight, Check, Loader2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import {
  useAuth,
  DEFAULT_AUTHENTICATED_PATH,
  LOGIN_PATH,
  PRICING_PATH,
} from "@/shared/auth";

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

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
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

  const benefits = [
    "注册成功后直接进入 Dashboard",
    "试用期间完整体验库存、采购、销售与财务模块",
    "后续付费开通时，可继续沿用现在录入的数据",
  ];

  return (
    <div className="relative flex min-h-[100dvh] w-full bg-[var(--color-canvas)]">
      {/* Back link */}
      <div className="pointer-events-none absolute left-6 top-6 z-20 md:left-10 md:top-10">
        <Link
          href={PRICING_PATH}
          className="pointer-events-auto inline-flex h-8 items-center gap-1.5 rounded-full bg-[var(--color-surface)]/90 px-3 text-[12px] font-medium text-[var(--color-ink-muted)] shadow-[inset_0_0_0_1px_var(--color-hairline)] backdrop-blur transition hover:text-[var(--color-ink)] hover:shadow-[inset_0_0_0_1px_var(--color-hairline-strong)]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          返回订阅方案
        </Link>
      </div>

      {/* LEFT — form */}
      <section className="relative flex flex-1 flex-col">
        <div className="flex flex-1 items-center justify-center px-6 py-16 md:px-10 lg:px-14">
          <div className="w-full max-w-[520px]">
            <div className="space-y-4">
              <div className="flex items-center gap-3 text-[10.5px] font-medium uppercase tracking-[0.22em] text-[var(--color-ink-subtle)]">
                <span className="h-px w-6 bg-[var(--color-hairline-strong)]" />
                Create account
                {isTrialMode ? (
                  <span className="pill pill-accent ml-1 !tracking-normal !text-[10px]">
                    免费试用 7 天
                  </span>
                ) : null}
              </div>
              <h1 className="text-[44px] leading-[1.05] tracking-[-0.02em] text-[var(--color-ink)]">
                创建你的 ComeBike 账户
              </h1>
              <p className="text-[13.5px] leading-[1.65] text-[var(--color-ink-muted)] text-pretty">
                注册完成后将直接进入系统。当前选择：
                <span className="font-medium text-[var(--color-ink)]">
                  {planLabel}
                </span>
                。
              </p>
            </div>

            <form className="mt-10 space-y-6" onSubmit={handleSubmit}>
              <div className="grid gap-5 md:grid-cols-2">
                <Field label="公司名称">
                  <input
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    className="input-ink"
                    placeholder="例如：闪行电动车"
                    autoComplete="organization"
                    required
                  />
                </Field>
                <Field label="联系人">
                  <input
                    value={realName}
                    onChange={(e) => setRealName(e.target.value)}
                    className="input-ink"
                    placeholder="请输入姓名"
                    autoComplete="name"
                    required
                  />
                </Field>
              </div>

              <div className="grid gap-5 md:grid-cols-2">
                <Field label="登录邮箱">
                  <input
                    type="email"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="input-ink"
                    placeholder="you@example.com"
                    autoComplete="username"
                    required
                  />
                </Field>
                <Field label="手机号 · 选填">
                  <input
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="input-ink"
                    placeholder="用于紧急联系"
                    autoComplete="tel"
                  />
                </Field>
              </div>

              <div className="grid gap-5 md:grid-cols-2">
                <Field label="密码">
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="input-ink"
                    placeholder="至少 6 位"
                    autoComplete="new-password"
                    required
                  />
                </Field>
                <Field label="确认密码">
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="input-ink"
                    placeholder="再次输入密码"
                    autoComplete="new-password"
                    required
                  />
                </Field>
              </div>

              {error ? (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-[6px] bg-[var(--color-danger-wash)] px-3 py-2.5 text-[12.5px] leading-relaxed text-[var(--color-danger)] shadow-[inset_0_0_0_1px_hsl(2_70%_90%)]"
                >
                  <span className="mt-[5px] h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--color-danger)]" />
                  <span>{error}</span>
                </div>
              ) : null}

              <button
                type="submit"
                disabled={busy}
                className="btn-ink w-full !h-11 !text-[14px] disabled:cursor-not-allowed disabled:opacity-70"
              >
                {busy ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    注册中…
                  </>
                ) : (
                  <>
                    注册并进入系统
                    <ArrowUpRight className="h-4 w-4 opacity-70" />
                  </>
                )}
              </button>
            </form>

            <p className="mt-8 text-center text-[12.5px] text-[var(--color-ink-muted)]">
              已有账号？{" "}
              <Link
                href={buildLoginHref(searchParams)}
                className="font-medium text-[var(--color-ink)] underline underline-offset-[5px] decoration-[var(--color-hairline-strong)] transition hover:decoration-[var(--color-accent)] hover:text-[var(--color-accent)]"
              >
                去登录
              </Link>
            </p>
          </div>
        </div>
      </section>

      {/* RIGHT — editorial dark aside */}
      <aside className="relative hidden overflow-hidden bg-[var(--color-rail)] text-[var(--color-rail-ink)] lg:flex lg:w-[42%] lg:flex-col lg:justify-between">
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.5]"
          style={{
            backgroundImage:
              "radial-gradient(640px 360px at 10% -10%, hsl(14 65% 52% / 0.20), transparent 60%), radial-gradient(520px 300px at 95% 110%, hsl(14 65% 52% / 0.10), transparent 60%)",
          }}
          aria-hidden
        />
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.35] mix-blend-overlay"
          style={{
            backgroundImage:
              "url(\"data:image/svg+xml;utf8,<svg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.08 0'/></filter><rect width='100%25' height='100%25' filter='url(%23n)'/></svg>\")",
          }}
          aria-hidden
        />

        <div className="relative z-10 flex items-center gap-3 px-12 pt-12">
          <div className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--color-accent)] text-[var(--color-accent-ink)] font-mono text-[13px] font-medium shadow-[inset_0_1px_0_rgb(255_255_255_/_0.18)]">
            C
          </div>
          <span className="font-display text-[22px] leading-none tracking-[-0.01em]">
            ComeBike
          </span>
        </div>

        <div className="relative z-10 max-w-[440px] px-12">
          <div className="flex items-center gap-3 text-[10.5px] font-medium uppercase tracking-[0.22em] text-[var(--color-rail-ink-subtle)]">
            <span className="h-px w-8 bg-[var(--color-rail-ink-subtle)]/60" />
            注册完成即可开用
          </div>
          <h2 className="mt-5 font-display text-[44px] leading-[1.08] tracking-[-0.02em]">
            先跑经营，
            <br />
            再决定
            <span className="font-display-italic text-[var(--color-accent)]">
              {" "}
              是否付费
            </span>
            。
          </h2>
          <p className="mt-6 max-w-[400px] text-[13px] leading-[1.7] text-[var(--color-rail-ink-muted)]">
            你创建的是首个公司管理员账号。进入系统后，会自动开启 7
            天试用，并保留当前选择的开通意向。
          </p>

          <ul className="mt-8 space-y-3">
            {benefits.map((item, i) => (
              <li
                key={item}
                className="flex items-start gap-3 text-[13px] leading-[1.6] text-[var(--color-rail-ink)]"
              >
                <span className="mt-[3px] flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[var(--color-accent)] text-[var(--color-accent-ink)]">
                  <Check className="h-2.5 w-2.5" strokeWidth={3} />
                </span>
                <div>
                  <span className="font-mono text-[10px] tracking-wide text-[var(--color-rail-ink-subtle)]">
                    0{i + 1}
                  </span>
                  <span className="ml-3">{item}</span>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative z-10 flex items-end justify-between px-12 pb-12">
          <div className="space-y-3">
            <div className="h-px w-12 bg-[var(--color-rail-ink-subtle)]/40" />
            <div className="font-mono text-[11px] leading-tight tracking-wide text-[var(--color-rail-ink-subtle)]">
              © {new Date().getFullYear()} ComeBike.
              <br />A quiet engine for merchants.
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block space-y-2">
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}
