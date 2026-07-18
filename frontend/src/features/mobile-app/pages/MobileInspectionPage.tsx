"use client";

import { AlertTriangle, Loader2, Search } from "lucide-react";
import { useMemo, useState } from "react";
import {
  useInspectionTasks,
  usePendingInspectionVehicles,
  usePlateVehicles,
} from "@/features/inspection/hooks/useInspection";
import type {
  InspectionPendingVehicle,
  PlateVehicleRow,
  VehicleInspectionTaskSummary,
} from "@/features/inspection/types/inspection";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";

type TabKey = "pending" | "tasks" | "plate";

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: "pending", label: "待检" },
  { key: "tasks", label: "任务" },
  { key: "plate", label: "上牌" },
];

function statusTone(status: string) {
  if (["completed", "passed", "plated", "shipped", "done", "已完成"].includes(status)) return "success";
  if (["failed", "canceled", "异常"].includes(status)) return "danger";
  return "neutral";
}

export function MobileInspectionPage() {
  const { user } = useAuth();
  const canManageInspection = hasPermission(user, "inspection.manage");
  const [tab, setTab] = useState<TabKey>("pending");
  const [pendingSearchDraft, setPendingSearchDraft] = useState("");
  const [pendingSearch, setPendingSearch] = useState("");
  const [plateSearchDraft, setPlateSearchDraft] = useState("");
  const [plateSearch, setPlateSearch] = useState("");

  const pendingQuery = usePendingInspectionVehicles(pendingSearch, canManageInspection);
  const tasksQuery = useInspectionTasks(canManageInspection);
  const plateQuery = usePlateVehicles(plateSearch, canManageInspection);
  const pendingRows = useMemo(
    () => pendingQuery.data?.items ?? [],
    [pendingQuery.data?.items]
  );
  const taskRows = useMemo(
    () => tasksQuery.data?.items ?? [],
    [tasksQuery.data?.items]
  );
  const plateRows = useMemo(
    () => plateQuery.data?.items ?? [],
    [plateQuery.data?.items]
  );

  if (!canManageInspection) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          title="暂无验车权限"
          text="请联系管理员开通验车上牌权限后再使用手机端验车模块。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="px-1">
        <h1 className="text-[20px] font-semibold text-[#111827]">验车上牌</h1>
        <div className="mt-1 text-[12px] text-[#64748b]">查看待检车辆、验车任务和选号上牌进度</div>
      </header>

      <div className="grid grid-cols-3 rounded-xl border border-[#e5e7eb] bg-white p-1">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={cn(
              "h-9 rounded-lg text-[13px] font-medium",
              tab === item.key ? "bg-[#111827] text-white" : "text-[#475569]"
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "pending" ? (
        <PendingPanel
          searchDraft={pendingSearchDraft}
          setSearchDraft={setPendingSearchDraft}
          applySearch={() => setPendingSearch(pendingSearchDraft.trim())}
          rows={pendingRows}
          loading={pendingQuery.isLoading}
          error={pendingQuery.isError}
        />
      ) : null}

      {tab === "tasks" ? (
        <TasksPanel
          rows={taskRows}
          loading={tasksQuery.isLoading}
          error={tasksQuery.isError}
        />
      ) : null}

      {tab === "plate" ? (
        <PlatePanel
          searchDraft={plateSearchDraft}
          setSearchDraft={setPlateSearchDraft}
          applySearch={() => setPlateSearch(plateSearchDraft.trim())}
          rows={plateRows}
          loading={plateQuery.isLoading}
          error={plateQuery.isError}
        />
      ) : null}
    </div>
  );
}

function PendingPanel({
  searchDraft,
  setSearchDraft,
  applySearch,
  rows,
  loading,
  error,
}: {
  searchDraft: string;
  setSearchDraft: (value: string) => void;
  applySearch: () => void;
  rows: InspectionPendingVehicle[];
  loading: boolean;
  error: boolean;
}) {
  return (
    <section className="space-y-3">
      <SearchBox
        value={searchDraft}
        onChange={setSearchDraft}
        onSubmit={applySearch}
        placeholder="搜索车架号、客户、出库单"
      />
      <CardList
        loading={loading}
        error={error}
        empty="暂无待安排车辆"
        items={rows}
        renderItem={(row) => <PendingVehicleCard key={row.frame_number} row={row} />}
      />
    </section>
  );
}

function TasksPanel({
  rows,
  loading,
  error,
}: {
  rows: VehicleInspectionTaskSummary[];
  loading: boolean;
  error: boolean;
}) {
  return (
    <section className="space-y-3">
      <CardList
        loading={loading}
        error={error}
        empty="暂无验车任务"
        items={rows}
        renderItem={(row) => <TaskCard key={row.id} row={row} />}
      />
    </section>
  );
}

function PlatePanel({
  searchDraft,
  setSearchDraft,
  applySearch,
  rows,
  loading,
  error,
}: {
  searchDraft: string;
  setSearchDraft: (value: string) => void;
  applySearch: () => void;
  rows: PlateVehicleRow[];
  loading: boolean;
  error: boolean;
}) {
  return (
    <section className="space-y-3">
      <SearchBox
        value={searchDraft}
        onChange={setSearchDraft}
        onSubmit={applySearch}
        placeholder="搜索车架号、客户、号牌"
      />
      <CardList
        loading={loading}
        error={error}
        empty="暂无上牌车辆"
        items={rows}
        renderItem={(row) => <PlateVehicleCard key={row.frame_number} row={row} />}
      />
    </section>
  );
}

function PendingVehicleCard({ row }: { row: InspectionPendingVehicle }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <CardHeader
        title={row.vehicle_name || "未记录车型"}
        subtitle={row.frame_number}
        pill={row.inspection_status}
        tone={statusTone(row.inspection_status)}
      />
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Info label="客户" value={row.customer_name || "未记录"} />
        <Info label="出库单" value={row.outbound_order_no || "未关联"} />
        <Info label="颜色" value={row.sku_color || "未填写"} />
        <Info label="出库时间" value={formatDate(row.outbound_at)} />
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <Pill label={row.needs_inspection ? "需要验车" : "无需验车"} tone={row.needs_inspection ? "warning" : "neutral"} />
        <Pill label={row.needs_plate ? "需要上牌" : "无需上牌"} tone={row.needs_plate ? "warning" : "neutral"} />
        <Pill label={`上牌 ${row.plate_status}`} tone={statusTone(row.plate_status)} />
      </div>
    </article>
  );
}

function TaskCard({ row }: { row: VehicleInspectionTaskSummary }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <CardHeader
        title={row.task_no}
        subtitle={`创建 ${formatDate(row.created_at)}`}
        pill={row.status}
        tone={statusTone(row.status)}
      />
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Info label="预约时间" value={formatDateTime(row.scheduled_at)} />
        <Info label="检测场" value={row.inspection_site_id || "未记录"} />
        <Info label="检测人" value={row.inspector_id || "未记录"} />
        <Info label="更新时间" value={formatDate(row.updated_at)} />
      </div>
      {row.remark ? <div className="mt-3 text-[12px] text-[#64748b]">备注：{row.remark}</div> : null}
    </article>
  );
}

function PlateVehicleCard({ row }: { row: PlateVehicleRow }) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <CardHeader
        title={row.vehicle_name || "未记录车型"}
        subtitle={row.frame_number}
        pill={row.plate_status}
        tone={statusTone(row.plate_status)}
      />
      <div className="mt-3 grid grid-cols-2 gap-2">
        <Info label="客户" value={row.customer_name || "未记录"} />
        <Info label="出库单" value={row.outbound_order_no || "未关联"} />
        <Info label="车牌号" value={row.plate_number || "未填写"} />
        <Info label="选号预约" value={formatDateTime(row.plate_selection_scheduled_at)} />
        <Info label="检测状态" value={row.inspection_status} />
        <Info label="车型颜色" value={[row.vehicle_name, row.sku_color].filter(Boolean).join(" · ") || "未填写"} />
      </div>
    </article>
  );
}

function CardHeader({
  title,
  subtitle,
  pill,
  tone,
}: {
  title: string;
  subtitle: string;
  pill: string;
  tone: "neutral" | "success" | "warning" | "danger";
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="truncate text-[15px] font-semibold text-[#111827]">{title}</div>
        <div className="mt-1 truncate font-mono text-[12px] text-[#64748b]">{subtitle}</div>
      </div>
      <Pill label={pill} tone={tone} />
    </div>
  );
}

function SearchBox({
  value,
  onChange,
  onSubmit,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  placeholder: string;
}) {
  return (
    <section className="space-y-2 rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#94a3b8]" />
        <input
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") onSubmit();
          }}
          className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] pl-9 pr-3 text-[13px] outline-none focus:border-[#111827]"
          placeholder={placeholder}
        />
      </div>
      <button
        type="button"
        onClick={onSubmit}
        className="h-10 w-full rounded-xl bg-[#111827] text-[13px] font-medium text-white"
      >
        搜索
      </button>
    </section>
  );
}

function CardList<T>({
  loading,
  error,
  empty,
  items,
  renderItem,
}: {
  loading: boolean;
  error: boolean;
  empty: string;
  items: T[];
  renderItem: (item: T) => React.ReactNode;
}) {
  if (error) return <Notice title="数据加载失败" text="请检查网络或稍后刷新。当前页面没有使用本地假数据。" danger />;
  if (loading) return <LoadingState />;
  if (items.length === 0) return <EmptyState text={empty} />;
  return <div className="space-y-2">{items.map(renderItem)}</div>;
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-[#f8fafc] px-2 py-2">
      <div className="text-[11px] text-[#64748b]">{label}</div>
      <div className="mt-1 break-words text-[12px] font-medium text-[#111827]">{value}</div>
    </div>
  );
}

function Pill({ label, tone }: { label: string; tone: "neutral" | "success" | "warning" | "danger" }) {
  return (
    <span
      className={cn(
        "shrink-0 rounded-full px-2 py-1 text-[11px] font-medium",
        tone === "neutral" && "bg-[#f1f5f9] text-[#475569]",
        tone === "success" && "bg-[#dcfce7] text-[#166534]",
        tone === "warning" && "bg-[#fef3c7] text-[#92400e]",
        tone === "danger" && "bg-[#fee2e2] text-[#991b1b]"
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
      正在同步验车数据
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

function formatDateTime(value: string | null | undefined) {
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
