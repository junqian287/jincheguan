"use client";

import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";
import {
  ArrowUpRight,
  Check,
  Loader2,
  Bike,
  Package,
  ShoppingCart,
  Receipt,
  Warehouse,
  ArrowLeftRight,
  BarChart3,
  ShieldCheck,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import {
  useAuth,
  DEFAULT_AUTHENTICATED_PATH,
  LOGIN_PATH,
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

  const trialFeatures = [
    { icon: Bike, title: "整车库存管理", desc: "车型、SKU、颜色、车架号全追踪" },
    { icon: Package, title: "采购与入库", desc: "采购单、入库单、供应商管理" },
    { icon: ShoppingCart, title: "销售与出库", desc: "零售、批发、出库单打印" },
    { icon: Receipt, title: "财务联动", desc: "收支记录、账户余额、订单关联" },
    { icon: Warehouse, title: "多仓库管理", desc: "库存调拨、库存预警设置" },
    { icon: ArrowLeftRight, title: "退换货", desc: "采购退货、销售退货、换货单" },
    { icon: BarChart3, title: "数据报表", desc: "经营数据可视化分析" },
    { icon: ShieldCheck, title: "权限管理", desc: "员工账号、角色与数据隔离" },
  ];

  return (
    <div className="flex min-h-[100dvh] w-full">
      {/* LEFT — Form */}
      <section className="relative flex w-full flex-col items-center justify-center bg-[#fafafa] px-6 py-16 lg:w-[58%]">
        <div className="absolute left-6 top-6 lg:left-10 lg:top-10">
          <Link
            href="/"
            className="inline-flex items-center gap-2.5 transition-opacity hover:opacity-60"
          >
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#111111]">
              <span className="text-[10px] font-bold text-white">CB</span>
            </div>
            <span className="text-sm font-semibold tracking-tight text-[#111111]">
              ComeBike
            </span>
          </Link>
        </div>

        <div className="w-full max-w-[400px]">
          <div className="space-y-2">
            <div className="flex items-center gap-2.5">
              {isTrialMode && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#111111] px-3 py-1 text-[10px] font-semibold text-white">
                  <span className="relative flex h-1.5 w-1.5">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  </span>
                  7 天免费试用
                </span>
              )}
              <span className="text-[11px] font-medium uppercase tracking-widest text-neutral-400">
                {planLabel}
              </span>
            </div>
            <h1 className="text-[26px] font-semibold tracking-tight text-[#111111]">
              创建账户
            </h1>
            <p className="text-[13px] leading-relaxed text-neutral-500">
              {isTrialMode
                ? "无需绑定信用卡，注册后即刻进入系统。"
                : `注册 ${planLabel}，即刻启用完整功能。`}
            </p>
          </div>

          <form className="mt-8 space-y-4" onSubmit={handleSubmit}>
            <Field label="公司名称">
              <input
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                className="form-input"
                placeholder="例如：闪行电动车"
                autoComplete="organization"
                required
              />
            </Field>

            <Field label="联系人">
              <input
                value={realName}
                onChange={(e) => setRealName(e.target.value)}
                className="form-input"
                placeholder="请输入姓名"
                autoComplete="name"
                required
              />
            </Field>

            <Field label="登录邮箱">
              <input
                type="email"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="form-input"
                placeholder="you@example.com"
                autoComplete="username"
                required
              />
            </Field>

            <Field label="手机号">
              <input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="form-input"
                placeholder="用于紧急联系（选填）"
                autoComplete="tel"
              />
            </Field>

            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="密码">
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="form-input"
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
                  className="form-input"
                  placeholder="再次输入"
                  autoComplete="new-password"
                  required
                />
              </Field>
            </div>

            {error ? (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-lg bg-red-50 px-3.5 py-2.5 text-[13px] leading-relaxed text-red-600"
              >
                <span className="mt-[5px] h-1.5 w-1.5 shrink-0 rounded-full bg-red-500" />
                <span>{error}</span>
              </div>
            ) : null}

            <button
              type="submit"
              disabled={busy}
              className="group mt-2 flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-[#111111] text-[13px] font-medium text-white transition-all duration-300 hover:shadow-lg hover:shadow-black/15 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  注册中…
                </>
              ) : (
                <>
                  注册并进入系统
                  <ArrowUpRight className="h-3.5 w-3.5 opacity-60 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                </>
              )}
            </button>
          </form>

          <p className="mt-6 text-center text-[13px] text-neutral-400">
            已有账号？{" "}
            <Link
              href={buildLoginHref(searchParams)}
              className="font-medium text-[#111111] underline underline-offset-4 decoration-neutral-300 transition hover:decoration-[#111111]"
            >
              去登录
            </Link>
          </p>
        </div>
      </section>

      {/* RIGHT — Trial Benefits (compact, no scroll) */}
      <aside
        className="relative hidden lg:flex lg:w-[42%]"
        style={{ backgroundColor: "#0A0A0B" }}
      >
        {/* Subtle background glow */}
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(ellipse 600px 500px at 50% 40%, rgba(99,102,241,0.08), transparent 70%)",
          }}
          aria-hidden
        />

        {/* Dot pattern */}
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.25]"
          style={{
            backgroundImage: `radial-gradient(circle, rgba(255,255,255,0.1) 1px, transparent 1px)`,
            backgroundSize: "32px 32px",
          }}
          aria-hidden
        />

        {/* Content — vertically centered, no scroll */}
        <div className="relative z-10 flex w-full flex-col items-center justify-center px-10 py-12">
          <div className="w-full max-w-[360px]">
            {/* Badge */}
            <div className="mb-5 flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400/60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
              </span>
              <span className="text-[12px] font-medium text-emerald-400/90">
                7 天免费试用
              </span>
            </div>

            {/* Headline */}
            <h2
              className="text-[32px] font-bold leading-[1.1] tracking-tight"
              style={{
                background: "linear-gradient(180deg, #fff 30%, rgba(255,255,255,0.55) 100%)",
                WebkitBackgroundClip: "text",
                WebkitTextFillColor: "transparent",
              }}
            >
              7 天可以免费用什么
            </h2>
            <p className="mt-2 text-[13px] leading-relaxed text-white/40">
              注册后自动开启试用，以下功能全部开放，无需绑定信用卡。
            </p>

            {/* Feature list */}
            <div className="mt-6 space-y-2.5">
              {trialFeatures.map((f) => (
                <div
                  key={f.title}
                  className="group flex items-start gap-3 rounded-xl border border-white/[0.06] bg-white/[0.03] px-4 py-3 transition-all duration-200 hover:border-white/[0.1] hover:bg-white/[0.05]"
                >
                  <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white/[0.06] transition-colors group-hover:bg-white/[0.1]">
                    <f.icon className="h-3.5 w-3.5 text-white/50" />
                  </div>
                  <div>
                    <div className="text-[13px] font-medium text-white/80">
                      {f.title}
                    </div>
                    <div className="text-[11px] leading-relaxed text-white/35">
                      {f.desc}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Glass trust bar */}
            <div className="mt-6 rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur-md">
              <div className="flex items-center justify-between text-[11px]">
                <span className="flex items-center gap-1.5 text-white/60">
                  <Check className="h-3 w-3 text-emerald-400" strokeWidth={2.5} />
                  注册即开用
                </span>
                <span className="flex items-center gap-1.5 text-white/60">
                  <Check className="h-3 w-3 text-emerald-400" strokeWidth={2.5} />
                  数据可继承
                </span>
                <span className="flex items-center gap-1.5 text-white/60">
                  <Check className="h-3 w-3 text-emerald-400" strokeWidth={2.5} />
                  随时升级
                </span>
              </div>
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
    <label className="group block space-y-1">
      <span className="text-sm font-semibold text-slate-700 transition-colors group-hover:text-slate-800">
        {label}
      </span>
      {children}
    </label>
  );
}
