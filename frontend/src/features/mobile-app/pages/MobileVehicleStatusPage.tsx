"use client";

import { AlertTriangle, CheckCircle2, ClipboardCheck, Loader2, Search, UserRound, Wallet } from "lucide-react";
import { useMemo, useState } from "react";
import {
  type VehicleStatusFilters,
  type VehicleStatusRow,
  type VehicleStatusStep,
  type VehicleStatusStepKey,
  type VehicleStatusTone,
  useVehicleStatus,
} from "@/features/vehicle-status";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn, formatPrice } from "@/shared/lib/utils";

const STEP_OPTIONS: Array<{ value: "全部" | VehicleStatusStepKey; label: string }> = [
  { value: "全部", label: "全部流程" },
  { value: "payment", label: "付款" },
  { value: "profile", label: "资料" },
  { value: "inspection_dispatch", label: "送检" },
  { value: "inspection_return", label: "验车" },
  { value: "plate_selection", label: "上牌" },
  { value: "completion", label: "完成" },
];

function toneLabel(tone: VehicleStatusTone) {
  if (tone === "success") return "正常";
  if (tone === "warning") return "待处理";
  if (tone === "danger") return "异常";
  return "未开始";
}

function currentStepLabel(row: VehicleStatusRow) {
  const current = row.steps.find((step) => step.key === row.current_step_key)
    ?? row.steps.find((step) => step.state === "current" || step.state === "issue");
  return current?.label ?? (row.overall_tone === "success" ? "已完成" : "待推进");
}

export function MobileVehicleStatusPage() {
  const { user } = useAuth();
  const canManageVehicleStatus = hasPermission(user, "sales.manage");
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [stepFilter, setStepFilter] = useState<"全部" | VehicleStatusStepKey>("全部");

  const vehicleStatusFilters = useMemo<VehicleStatusFilters>(
    () => ({ search }),
    [search]
  );
  const statusQuery = useVehicleStatus(vehicleStatusFilters, canManageVehicleStatus);
  const rows = useMemo(
    () => statusQuery.data?.items ?? [],
    [statusQuery.data?.items]
  );
  const filteredRows = useMemo(
    () =>
      stepFilter === "全部"
        ? rows
        : rows.filter((row) => row.current_step_key === stepFilter),
    [rows, stepFilter]
  );
  function applySearch() {
    setSearch(searchDraft.trim());
  }

  if (!canManageVehicleStatus) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          title="暂无车辆状态权限"
          text="请联系管理员开通销售出库权限后再查看车辆状态和上牌进度。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="px-1">
        <h1 className="text-[20px] font-semibold text-[#111827]">车辆状态</h1>
        <div className="mt-1 text-[12px] text-[#64748b]">跟进付款、车主资料、验车和上牌进度</div>
      </header>

      <section className="space-y-3 rounded-xl border border-[#e5e7eb] bg-white p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
          <input
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") applySearch();
            }}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
            placeholder="搜索车架号、车型、客户"
          />
        </div>
        <div className="grid grid-cols-[1fr_auto] gap-2">
          <button
            type="button"
            onClick={applySearch}
            className="h-10 rounded-xl bg-[#111827] text-[13px] font-medium text-white"
          >
            搜索
          </button>
          <button
            type="button"
            onClick={() => {
              setSearchDraft("");
              setSearch("");
              setStepFilter("全部");
            }}
            className="h-10 rounded-xl border border-[#e5e7eb] px-3 text-[13px] font-medium text-[#475569]"
          >
            重置
          </button>
        </div>
        <label className="block space-y-1">
          <span className="text-[12px] font-medium text-[#475569]">当前流程</span>
          <select
            value={stepFilter}
            onChange={(event) => setStepFilter(event.target.value as "全部" | VehicleStatusStepKey)}
            className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
          >
            {STEP_OPTIONS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
      </section>

      <section className="space-y-2">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[16px] font-semibold text-[#111827]">进度列表</h2>
          <span className="text-[12px] text-[#64748b]">{statusQuery.isFetching ? "同步中" : `${filteredRows.length} 台`}</span>
        </div>
        {statusQuery.isError ? (
          <Notice title="车辆状态加载失败" text="请检查网络或稍后刷新。当前页面没有使用本地假数据。" danger />
        ) : statusQuery.isLoading ? (
          <LoadingState />
        ) : filteredRows.length === 0 ? (
          <EmptyState text="暂无匹配车辆" />
        ) : (
          <div className="space-y-2">
            {filteredRows.map((row) => (
              <VehicleProgressCard key={row.frame_number} row={row} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function VehicleProgressCard({ row }: { row: VehicleStatusRow }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate text-[15px] font-semibold text-[#111827]">{row.vehicle_name || "未记录车型"}</div>
          <div className="mt-1 truncate font-mono text-[12px] text-[#64748b]">{row.frame_number}</div>
          <div className="mt-1 text-[12px] text-[#64748b]">
            {[row.sku_color, row.customer_name].filter(Boolean).join(" · ") || "未记录客户"}
          </div>
        </div>
        <Pill label={toneLabel(row.overall_tone)} tone={row.overall_tone} />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <Info label="当前" value={currentStepLabel(row)} />
        <Info label="销售单" value={row.outbound_order_no || "未关联"} />
        <Info label="出库时间" value={formatDate(row.outbound_at)} />
        <Info label="上牌号" value={row.plate.plate_number || "未填写"} />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <StatusBox
          icon={<Wallet size={14} />}
          label="付款"
          value={row.payment.status}
          detail={`未结 ¥${formatPrice(row.payment.unsettled_amount)}`}
        />
        <StatusBox
          icon={<UserRound size={14} />}
          label="资料"
          value={row.profile.owner_name || "未绑定车主"}
          detail={row.profile.missing_fields.length > 0 ? `缺 ${row.profile.missing_fields.join("、")}` : "资料可用"}
        />
        <StatusBox
          icon={<ClipboardCheck size={14} />}
          label="验车"
          value={row.inspection.inspection_status}
          detail={row.inspection.latest_task_no || formatDate(row.inspection.scheduled_at)}
        />
        <StatusBox
          icon={<CheckCircle2 size={14} />}
          label="上牌"
          value={row.plate.plate_status}
          detail={row.plate.plate_selection_scheduled_at ? formatDate(row.plate.plate_selection_scheduled_at) : "未预约"}
        />
      </div>

      <div className="mt-3 space-y-2">
        {row.steps.map((step) => (
          <StepRow key={step.key} step={step} />
        ))}
      </div>

      {row.completion.blocking_reasons.length > 0 ? (
        <div className="mt-3 rounded-xl bg-[#fef2f2] px-3 py-2 text-[12px] leading-5 text-[#b91c1c]">
          阻塞：{row.completion.blocking_reasons.join("、")}
        </div>
      ) : null}
    </article>
  );
}

function StepRow({ step }: { step: VehicleStatusStep }) {
  return (
    <div className="rounded-xl bg-[#f8fafc] px-3 py-2">
      <div className="flex items-center justify-between gap-3">
        <span className="text-[12px] font-medium text-[#111827]">{step.label}</span>
        <Pill label={step.summary} tone={step.tone} />
      </div>
      {step.detail ? <div className="mt-1 text-[11px] leading-5 text-[#64748b]">{step.detail}</div> : null}
    </div>
  );
}

function StatusBox({
  icon,
  label,
  value,
  detail,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <div className="rounded-xl bg-[#f8fafc] px-3 py-2">
      <div className="flex items-center gap-1.5 text-[11px] text-[#64748b]">
        {icon}
        {label}
      </div>
      <div className="mt-1 truncate text-[12px] font-semibold text-[#111827]">{value}</div>
      <div className="mt-0.5 truncate text-[11px] text-[#64748b]">{detail}</div>
    </div>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2 py-2">
      <div className="text-[11px] text-[#64748b]">{label}</div>
      <div className="mt-1 break-words text-[12px] font-medium text-[#111827]">{value}</div>
    </div>
  );
}

function Pill({ label, tone }: { label: string; tone: VehicleStatusTone }) {
  return (
    <span
      className={cn(
        "shrink-0 rounded-full px-2 py-1 text-[11px] font-medium",
        tone === "success" && "bg-[#dcfce7] text-[#166534]",
        tone === "warning" && "bg-[#fef3c7] text-[#92400e]",
        tone === "danger" && "bg-[#fee2e2] text-[#991b1b]",
        tone === "muted" && "bg-[#f1f5f9] text-[#475569]"
      )}
    >
      {label}
    </span>
  );
}

function LoadingState() {
  return (
    <div className="flex items-center justify-center rounded-xl border border-[#e5e7eb] bg-white px-4 py-8 text-[13px] text-[#64748b]">
      <Loader2 size={16} className="mr-2 animate-spin" />
      正在同步车辆状态
    </div>
  );
}

function EmptyState({ text }: { text: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[#cbd5e1] bg-white px-4 py-8 text-center text-[13px] text-[#64748b]">
      {text}
    </div>
  );
}

function Notice({ title, text, danger = false }: { title: string; text: string; danger?: boolean }) {
  return (
    <div className={cn("rounded-xl border bg-white p-4 text-center", danger ? "border-[#fecaca]" : "border-[#e5e7eb]")}>
      <AlertTriangle size={22} className={cn("mx-auto", danger ? "text-[#dc2626]" : "text-[#64748b]")} />
      <div className="mt-2 text-[14px] font-semibold text-[#111827]">{title}</div>
      <div className="mx-auto mt-1 max-w-[280px] text-[12px] leading-5 text-[#64748b]">{text}</div>
    </div>
  );
}

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  });
}
