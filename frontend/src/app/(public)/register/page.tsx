"use client";

import Link from "next/link";
import { useState, useEffect } from "react";
import {
  ArrowRight,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  Phone,
  Clock,
} from "lucide-react";
import { toast } from "sonner";
import { LOGIN_PATH } from "@/shared/auth";

const BRAND = "#00C896";

export default function ApplyPage() {
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });
  const [contact, setContact] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);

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

  async function handleApply() {
    if (!contact.trim()) {
      toast("请留下手机号或邮箱，方便顾问联系您。");
      return;
    }
    setBusy(true);
    await new Promise((r) => setTimeout(r, 800));
    setBusy(false);
    setSubmitted(true);
    toast("申请已提交，销售顾问将在 10 分钟内联系您。");
  }

  const steps = [
    {
      num: 1,
      title: "联系销售顾问",
      desc: "提交联系方式后，顾问会协助你完成账号开通。",
      action: "primary" as const,
      status: submitted ? "completed" : ("active" as const),
    },
    {
      num: 2,
      title: "等待顾问响应",
      desc: "提交联系方式后，专属顾问将在 10 分钟内添加您的微信，协助配置初始信息。",
      action: "badge" as const,
      actionLabel: "预计 10 分钟内响应",
      status: submitted ? "active" : ("pending" as const),
    },
    {
      num: 3,
      title: "登录系统开始使用",
      desc: "账号开通后，即可进入 ComeBike ERP。",
      action: "ghost" as const,
      actionLabel: "前往登录",
      status: "pending" as const,
    },
  ];

  return (
    <div
      className="relative h-screen w-full overflow-hidden"
      style={{ background: "linear-gradient(180deg, #f8f8f7 0%, #f3f3f1 100%)" }}
    >
      {/* Noise */}
      <div
        className="pointer-events-none fixed inset-0 opacity-[0.3]"
        style={{
          backgroundImage: `url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.06 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E")`,
        }}
        aria-hidden
      />

      {/* Dot grid */}
      <div
        className="pointer-events-none fixed inset-0 opacity-[0.2]"
        style={{
          backgroundImage: `radial-gradient(circle, rgba(0,0,0,0.04) 1px, transparent 1px)`,
          backgroundSize: "40px 40px",
        }}
        aria-hidden
      />

      {/* Glows */}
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

      {/* Layout */}
      <div className="mx-auto grid min-h-screen max-w-7xl grid-cols-1 items-stretch px-8 lg:grid-cols-12 lg:gap-24 lg:px-16">
        {/* LEFT — Onboarding Timeline */}
        <div className="flex flex-col justify-center h-full py-6 lg:col-span-5">
          <h1
            className="font-bold leading-[0.95] tracking-[-0.05em]"
            style={{ fontSize: 48, color: "rgba(0,0,0,0.92)" }}
          >
            开始试用 ComeBike
          </h1>
          <p
            className="mt-4 max-w-[420px] font-normal"
            style={{ fontSize: 16, lineHeight: 1.6, color: "rgba(0,0,0,0.48)" }}
          >
            联系销售顾问后，系统会为你快速开通门店账号。
          </p>

          {/* Timeline */}
          <div className="mt-12 w-full max-w-[480px]">
            {steps.map((step, i) => {
              const isLast = i === steps.length - 1;
              const isActive = step.status === "active";
              const isCompleted = step.status === "completed";

              return (
                <div key={step.num} className="relative flex gap-5">
                  {/* Dot + line */}
                  <div className="flex flex-col items-center">
                    <div
                      className="relative flex h-8 w-8 items-center justify-center rounded-full transition-all duration-500"
                      style={{
                        backgroundColor: isCompleted || isActive ? "#111111" : "#f0f0f0",
                        boxShadow: isActive ? "0 0 0 4px rgba(0,0,0,0.04)" : "none",
                      }}
                    >
                      {isCompleted ? (
                        <CheckCircle2 size={14} strokeWidth={2.5} className="text-white" />
                      ) : (
                        <span
                          className="text-[11px] font-semibold"
                          style={{ color: isActive ? "#ffffff" : "rgba(0,0,0,0.35)" }}
                        >
                          {step.num}
                        </span>
                      )}
                      {isActive && !isCompleted && (
                        <span className="absolute inset-0 rounded-full animate-ping opacity-20" style={{ backgroundColor: "#111111" }} />
                      )}
                    </div>
                    {!isLast && (
                      <div
                        className="mt-2 w-px flex-1 min-h-[28px]"
                        style={{
                          background: isCompleted
                            ? "linear-gradient(to bottom, #111111, #e5e5e5)"
                            : "#e5e5e5",
                        }}
                      />
                    )}
                  </div>

                  {/* Content */}
                  <div className="pb-5">
                    <h3
                      className="text-[16px] font-semibold tracking-tight"
                      style={{ color: isActive || isCompleted ? "rgba(0,0,0,0.92)" : "rgba(0,0,0,0.45)" }}
                    >
                      {step.title}
                    </h3>
                    <p
                      className="mt-1 text-[13px] leading-relaxed"
                      style={{ color: isActive || isCompleted ? "rgba(0,0,0,0.52)" : "rgba(0,0,0,0.35)" }}
                    >
                      {step.desc}
                    </p>

                    <div className="mt-2">
                      {step.action === "primary" && (
                        <div className="flex flex-col gap-2">
                          {!submitted ? (
                            <>
                              <div className="relative">
                                <Phone
                                  className="pointer-events-none absolute left-[16px] top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400"
                                  strokeWidth={1.5}
                                />
                                <input
                                  type="text"
                                  value={contact}
                                  onChange={(e) => setContact(e.target.value)}
                                  className="h-11 w-full rounded-2xl border border-[#e5e5e5] bg-white/80 px-4 pl-10 text-[14px] text-[#111] outline-none transition-all duration-300 placeholder:text-neutral-400 focus:border-[#111] focus:bg-white focus:shadow-[0_0_0_4px_rgba(0,0,0,0.03)]"
                                  placeholder="手机号或邮箱"
                                />
                              </div>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={handleApply}
                                className="group relative flex h-12 w-full items-center justify-center gap-2.5 overflow-hidden rounded-full text-[15px] font-semibold text-white transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_20px_40px_rgba(0,0,0,0.15)] active:translate-y-0 disabled:cursor-not-allowed disabled:opacity-60"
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
                                  <Loader2 className="h-4 w-4 animate-spin" />
                                ) : (
                                  <>
                                    <span>预约顾问</span>
                                    <ArrowRight className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-1" />
                                  </>
                                )}
                              </button>
                            </>
                          ) : (
                            <div className="flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-[13px] text-emerald-700">
                              <CheckCircle2 size={14} strokeWidth={2.5} />
                              <span>申请已提交，顾问将尽快联系您</span>
                            </div>
                          )}
                        </div>
                      )}

                      {step.action === "badge" && (
                        <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-100 bg-amber-50/50 px-3 py-1 text-[11px] font-medium text-amber-600">
                          <Clock size={10} strokeWidth={2} />
                          {step.actionLabel}
                        </span>
                      )}

                      {step.action === "ghost" && (
                        <Link
                          href={LOGIN_PATH}
                          className="inline-flex items-center gap-1.5 text-[13px] font-medium text-neutral-500 transition-colors hover:text-[#111111]"
                        >
                          {step.actionLabel}
                          <ArrowRight size={14} strokeWidth={2} />
                        </Link>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-3">
            <p className="text-[14px]" style={{ color: "rgba(0,0,0,0.42)" }}>
              已有账号？{" "}
              <Link
                href={LOGIN_PATH}
                className="font-medium text-[#111111] underline underline-offset-4 decoration-neutral-300 transition hover:decoration-[#111111]"
              >
                直接登录
              </Link>
            </p>
          </div>
        </div>

        {/* RIGHT — Brand Atmosphere */}
        <div className="relative hidden flex-col justify-center h-full lg:col-span-7 lg:flex">
          <div className="flex flex-col justify-center h-full">
            <div
              className="relative z-10"
              style={{
                transform: `translate(${mousePos.x * 12}px, ${mousePos.y * 8}px)`,
                transition: "transform 0.3s ease-out",
              }}
            >
              <h2
                className="font-display leading-[1.05] tracking-[-0.03em]"
                style={{ fontSize: 56, color: "rgba(0,0,0,0.92)" }}
              >
                获取你的门店账号，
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
                开始更规范的门店经营。
              </h2>
            </div>

            <div className="relative z-10 mt-16 w-full">
              {/* Decorative backdrop ellipse */}
              <div
                className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-[40%_60%_60%_40%/60%_40%_60%_40%]"
                style={{
                  width: 520,
                  height: 320,
                  background: "radial-gradient(ellipse at center, rgba(0,200,150,0.03) 0%, transparent 70%)",
                }}
              />
              <div className="relative mx-auto h-[380px] w-[520px]">
                {/* Card 1 — top-left, slightly tilted */}
                <div
                  className="absolute left-[20px] top-[10px] rounded-[20px] border border-white/60 bg-white/60 px-6 py-5 shadow-lg shadow-slate-200/40 backdrop-blur-xl"
                  style={{
                    animation: "floating 5.5s ease-in-out infinite",
                    transform: "rotate(-2deg)",
                  }}
                >
                  <div className="flex items-center gap-2.5">
                    <span
                      className="flex h-2.5 w-2.5 rounded-full"
                      style={{
                        background: "linear-gradient(135deg, #00C896, #34D399)",
                        boxShadow: "0 0 12px rgba(0, 200, 150, 0.3)",
                      }}
                    />
                    <span className="text-[14px] font-semibold" style={{ color: "rgba(0,0,0,0.85)" }}>
                      试用申请已提交
                    </span>
                  </div>
                  <p className="mt-2 text-[13px]" style={{ color: "rgba(0,0,0,0.42)" }}>
                    顾问将在 10 分钟内联系你
                  </p>
                </div>

                {/* Card 2 — center-right, opposite tilt */}
                <div
                  className="absolute left-[150px] top-[140px] rounded-[20px] border border-white/60 bg-white/60 px-6 py-5 shadow-lg shadow-slate-200/40 backdrop-blur-xl"
                  style={{
                    animation: "floating 6.5s ease-in-out infinite 1s",
                    transform: "rotate(1.5deg)",
                  }}
                >
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-2.5 w-2.5 rounded-full bg-amber-400" style={{ boxShadow: "0 0 12px rgba(251,191,36,0.3)" }} />
                    <span className="text-[14px] font-semibold" style={{ color: "rgba(0,0,0,0.85)" }}>
                      正在配置门店
                    </span>
                  </div>
                  <p className="mt-2 text-[13px]" style={{ color: "rgba(0,0,0,0.42)" }}>
                    库存 / 员工权限初始化中
                  </p>
                </div>

                {/* Card 3 — bottom-right, slight tilt */}
                <div
                  className="absolute left-[280px] top-[270px] rounded-[20px] border border-white/60 bg-white/60 px-6 py-5 shadow-lg shadow-slate-200/40 backdrop-blur-xl"
                  style={{
                    animation: "floating 5s ease-in-out infinite 2s",
                    transform: "rotate(-1deg)",
                  }}
                >
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-2.5 w-2.5 rounded-full bg-[#111111]" />
                    <span className="text-[14px] font-semibold" style={{ color: "rgba(0,0,0,0.85)" }}>
                      账号开通成功
                    </span>
                  </div>
                  <p className="mt-2 text-[13px]" style={{ color: "rgba(0,0,0,0.42)" }}>
                    即可登录 ComeBike ERP
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
