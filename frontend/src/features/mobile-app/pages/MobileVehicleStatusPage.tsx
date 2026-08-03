"use client";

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
import {
  MaterialSymbol,
  MobileButton,
  MobilePageIntro,
  MobileSectionHeading,
  MobileState,
  MobileStatusPill,
  MobileSurface,
} from "@/features/mobile-app/components/MobileUi";

const STEP_OPTIONS: Array<{ value: "全部" | VehicleStatusStepKey; label: string }> = [
  { value: "全部", label: "全部流程" },
  { value: "payment", label: "付款" },
  { value: "profile", label: "资料" },
  { value: "inspection_dispatch", label: "送检" },
  { value: "inspection_return", label: "验车" },
  { value: "plate_selection", label: "上牌" },
  { value: "completion", label: "完成" },
];

export function MobileVehicleStatusPage() {
  const { user } = useAuth();
  const canManageVehicleStatus = hasPermission(user, "sales.manage");
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [stepFilter, setStepFilter] = useState<"全部" | VehicleStatusStepKey>("全部");
  const [selectedRow, setSelectedRow] = useState<VehicleStatusRow | null>(null);
  const vehicleStatusFilters = useMemo<VehicleStatusFilters>(() => ({ search }), [search]);
  const statusQuery = useVehicleStatus(vehicleStatusFilters, canManageVehicleStatus);
  const rows = useMemo(() => statusQuery.data?.items ?? [], [statusQuery.data?.items]);
  const filteredRows = useMemo(
    () => stepFilter === "全部" ? rows : rows.filter((row) => row.current_step_key === stepFilter),
    [rows, stepFilter]
  );

  if (!canManageVehicleStatus) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <MobileState
          icon="lock"
          title="暂无车辆状态权限"
          text="请联系管理员开通销售出库权限后再查看车辆状态和上牌进度。"
          tone="warning"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <MobilePageIntro
        eyebrow="交付进度"
        title="车辆状态"
        description="跟进付款、车主资料、验车与上牌。"
        action={<MobileStatusPill tone="blue">{filteredRows.length} 台</MobileStatusPill>}
      />

      <MobileSurface className="space-y-3 p-3.5">
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setSearch(searchDraft.trim());
          }}
        >
          <label className="flex h-11 min-w-0 flex-1 items-center gap-2 rounded-[11px] border border-[#dfe4eb] bg-[#f9fafb] px-3">
            <MaterialSymbol name="search" size={19} className="text-[#8a93a3]" />
            <input
              value={searchDraft}
              onChange={(event) => setSearchDraft(event.target.value)}
              placeholder="车架号、车型或客户"
              className="min-w-0 flex-1 bg-transparent text-[14px] outline-none"
            />
          </label>
          <MobileButton type="submit" className="px-4">搜索</MobileButton>
        </form>
        <label className="relative block">
          <select
            value={stepFilter}
            onChange={(event) => setStepFilter(event.target.value as "全部" | VehicleStatusStepKey)}
            className="h-10 w-full appearance-none rounded-[10px] border border-[#dfe4eb] bg-white px-3 pr-8 text-[12px] text-[#596579] outline-none"
          >
            {STEP_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <MaterialSymbol name="expand_more" size={18} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#8a93a3]" />
        </label>
      </MobileSurface>

      <section className="space-y-3">
        <MobileSectionHeading
          title="交付车辆"
          meta={statusQuery.isFetching ? "同步中" : "点击查看完整进度"}
        />
        {statusQuery.isError ? (
          <MobileState icon="cloud_off" title="车辆状态加载失败" text="请检查网络或稍后刷新。" tone="danger" />
        ) : statusQuery.isLoading ? (
          <MobileState icon="progress_activity" title="正在同步状态" text="请稍候，正在读取最新交付进度。" />
        ) : filteredRows.length === 0 ? (
          <MobileState icon="fact_check" title="暂无匹配车辆" text="请调整搜索或流程筛选条件。" />
        ) : (
          filteredRows.map((row) => (
            <VehicleProgressCard key={row.frame_number} row={row} onOpen={() => setSelectedRow(row)} />
          ))
        )}
      </section>

      <VehicleStatusDetailSheet row={selectedRow} onClose={() => setSelectedRow(null)} />
    </div>
  );
}

function VehicleProgressCard({ row, onOpen }: { row: VehicleStatusRow; onOpen: () => void }) {
  const doneSteps = row.steps.filter((step) => step.tone === "success").length;
  const progress = row.steps.length > 0 ? Math.round((doneSteps / row.steps.length) * 100) : 0;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="w-full rounded-[16px] border border-[#e4e8ef] bg-white p-4 text-left transition hover:border-[#ccd5e2]"
    >
      <div className="flex items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-[12px] bg-[#eef3fb] text-[#315b9a]">
          <MaterialSymbol name="two_wheeler" size={23} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <div className="truncate text-[15px] font-semibold text-[#253147]">{row.vehicle_name || "未记录车型"}</div>
            <TonePill tone={row.overall_tone} />
          </div>
          <div className="mt-1 truncate font-mono text-[10px] text-[#7a8394]">{row.frame_number}</div>
          <div className="mt-1 truncate text-[11px] text-[#667085]">
            {[row.sku_color, row.customer_name].filter(Boolean).join(" · ") || "未记录客户"}
          </div>
        </div>
        <MaterialSymbol name="chevron_right" size={21} className="mt-2 text-[#9aa3b1]" />
      </div>
      <div className="mt-3 flex items-center gap-3 border-t border-[#edf0f4] pt-3">
        <span className="text-[11px] font-medium text-[#50617b]">{currentStepLabel(row)}</span>
        <div className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-[#e9edf3]">
          <div className="h-full rounded-full bg-[#5479ae]" style={{ width: `${progress}%` }} />
        </div>
        <span className="text-[10px] tabular-nums text-[#7a8394]">{doneSteps}/{row.steps.length}</span>
      </div>
    </button>
  );
}

function VehicleStatusDetailSheet({
  row,
  onClose,
}: {
  row: VehicleStatusRow | null;
  onClose: () => void;
}) {
  if (!row) return null;
  return (
    <div className="fixed inset-0 z-50 bg-[#101828]/45 backdrop-blur-[2px]" role="presentation" onClick={onClose}>
      <div
        className="absolute inset-x-0 bottom-0 mx-auto max-h-[92dvh] w-full max-w-[480px] overflow-y-auto rounded-t-[24px] bg-[#f7f8fb] pb-[calc(env(safe-area-inset-bottom)+24px)]"
        role="dialog"
        aria-modal="true"
        aria-label="车辆状态详情"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="sticky top-0 z-10 flex items-center gap-3 border-b border-[#e4e8ef] bg-white/95 px-4 py-3 backdrop-blur">
          <button type="button" onClick={onClose} className="grid h-10 w-10 place-items-center rounded-full bg-[#f1f4f8]" aria-label="关闭详情">
            <MaterialSymbol name="close" size={21} />
          </button>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[16px] font-semibold text-[#253147]">{row.vehicle_name || "车辆状态"}</div>
            <div className="mt-0.5 truncate font-mono text-[10px] text-[#7a8394]">{row.frame_number}</div>
          </div>
          <TonePill tone={row.overall_tone} />
        </header>

        <div className="space-y-4 p-4">
          <MobileSurface className="overflow-hidden">
            <DetailLine label="客户" value={row.customer_name || "未记录"} />
            <DetailLine label="销售单" value={row.outbound_order_no || "未关联"} mono />
            <DetailLine label="出库时间" value={formatDate(row.outbound_at)} />
            <DetailLine label="当前流程" value={currentStepLabel(row)} />
          </MobileSurface>

          <div className="grid grid-cols-2 gap-2">
            <StatusBox icon="payments" label="付款" value={row.payment.status} detail={`未结 ¥${formatPrice(row.payment.unsettled_amount)}`} />
            <StatusBox icon="person" label="车主资料" value={row.profile.owner_name || "未绑定"} detail={row.profile.missing_fields.length ? `缺 ${row.profile.missing_fields.join("、")}` : "资料可用"} />
            <StatusBox icon="verified" label="验车" value={row.inspection.inspection_status} detail={row.inspection.latest_task_no || formatDate(row.inspection.scheduled_at)} />
            <StatusBox icon="license" label="上牌" value={row.plate.plate_status} detail={row.plate.plate_number || "未填写牌号"} />
          </div>

          <section className="space-y-3">
            <MobileSectionHeading title="交付流程" meta={`${row.steps.length} 步`} />
            <MobileSurface className="overflow-hidden">
              {row.steps.map((step) => <StepRow key={step.key} step={step} />)}
            </MobileSurface>
          </section>

          {row.completion.blocking_reasons.length > 0 ? (
            <div className="flex gap-2 rounded-[12px] border border-[#f1c9c5] bg-[#fff5f4] p-3 text-[11px] leading-5 text-[#a83d37]">
              <MaterialSymbol name="error" size={19} />
              <span>当前阻塞：{row.completion.blocking_reasons.join("、")}</span>
            </div>
          ) : (
            <div className="flex gap-2 rounded-[12px] border border-[#cfe7d9] bg-[#eef8f2] p-3 text-[11px] text-[#277354]">
              <MaterialSymbol name="check_circle" size={19} />
              当前没有阻塞项
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function StatusBox({ icon, label, value, detail }: { icon: string; label: string; value: string; detail: string }) {
  return (
    <MobileSurface className="p-3">
      <div className="flex items-center gap-1.5 text-[10px] text-[#7a8394]">
        <MaterialSymbol name={icon} size={17} />
        {label}
      </div>
      <div className="mt-1.5 truncate text-[12px] font-semibold text-[#344054]">{value}</div>
      <div className="mt-0.5 truncate text-[10px] text-[#8a93a3]">{detail}</div>
    </MobileSurface>
  );
}

function StepRow({ step }: { step: VehicleStatusStep }) {
  const complete = step.tone === "success";
  return (
    <div className="flex gap-3 border-t border-[#edf0f4] p-4 first:border-t-0">
      <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-full", complete ? "bg-[#eaf7f0] text-[#277354]" : step.tone === "danger" ? "bg-[#fff0ef] text-[#b54747]" : "bg-[#f2f4f7] text-[#667085]")}>
        <MaterialSymbol name={complete ? "check" : step.tone === "danger" ? "error" : "more_horiz"} size={17} />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-3">
          <span className="text-[12px] font-semibold text-[#344054]">{step.label}</span>
          <span className="text-[10px] text-[#667085]">{step.summary}</span>
        </div>
        {step.detail ? <div className="mt-1 text-[10px] leading-5 text-[#7a8394]">{step.detail}</div> : null}
      </div>
    </div>
  );
}

function DetailLine({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex min-h-12 items-center justify-between gap-3 border-t border-[#edf0f4] px-4 first:border-t-0">
      <span className="text-[11px] text-[#7a8394]">{label}</span>
      <span className={cn("text-right text-[12px] font-semibold text-[#344054]", mono && "font-mono")}>{value}</span>
    </div>
  );
}

function TonePill({ tone }: { tone: VehicleStatusTone }) {
  const label = tone === "success" ? "正常" : tone === "warning" ? "待处理" : tone === "danger" ? "异常" : "未开始";
  const mappedTone = tone === "success" ? "green" : tone === "warning" ? "amber" : tone === "danger" ? "red" : "neutral";
  return <MobileStatusPill tone={mappedTone}>{label}</MobileStatusPill>;
}

function currentStepLabel(row: VehicleStatusRow) {
  const current = row.steps.find((step) => step.key === row.current_step_key)
    ?? row.steps.find((step) => step.state === "current" || step.state === "issue");
  return current?.label ?? (row.overall_tone === "success" ? "已完成" : "待推进");
}

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
