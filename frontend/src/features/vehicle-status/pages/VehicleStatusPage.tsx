"use client";

import { useDeferredValue, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Route,
  Search,
} from "lucide-react";
import { VehicleStatusActionDrawer } from "@/features/vehicle-status/components/VehicleStatusActionDrawer";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { useVehicleStatus } from "@/features/vehicle-status/hooks/useVehicleStatus";
import type {
  VehicleStatusFilters,
  VehicleStatusRow,
  VehicleStatusStep,
  VehicleStatusStepKey,
  VehicleStatusTone,
} from "@/features/vehicle-status/types/vehicle-status";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

function toneColor(tone: VehicleStatusTone) {
  switch (tone) {
    case "success":
      return "var(--color-success)";
    case "warning":
      return "var(--color-warning)";
    case "danger":
      return "var(--color-danger)";
    default:
      return "var(--color-ink-subtle)";
  }
}

function toneWash(tone: VehicleStatusTone) {
  switch (tone) {
    case "success":
      return "var(--color-success-wash)";
    case "warning":
      return "var(--color-warning-wash)";
    case "danger":
      return "var(--color-danger-wash)";
    default:
      return "var(--color-surface-muted)";
  }
}

function tonePillClass(tone: VehicleStatusTone) {
  if (tone === "success") return "pill pill-success";
  if (tone === "warning") return "pill pill-warning";
  if (tone === "danger") return "pill pill-danger";
  return "pill";
}

function getCurrentStepLabel(row: VehicleStatusRow) {
  if (!row.current_step_key) return "已完成";
  return row.steps.find((step) => step.key === row.current_step_key)?.label ?? "处理中";
}

export default function VehicleStatusPage() {
  const [search, setSearch] = usePersistentPageState("vehicle-status.search", "");
  const [selected, setSelected] = useState<{
    frameNumber: string;
    stepKey: VehicleStatusStepKey;
  } | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const deferredSearch = useDeferredValue(search);
  const filters: VehicleStatusFilters = useMemo(
    () => ({ search: deferredSearch }),
    [deferredSearch]
  );
  const statusQuery = useVehicleStatus(filters);
  const rows = statusQuery.data?.items ?? [];
  const dangerCount = rows.filter((row) => row.overall_tone === "danger").length;
  const doneCount = rows.filter((row) => row.overall_tone === "success").length;
  const selectedRow = selected
    ? rows.find((row) => row.frame_number === selected.frameNumber) ?? null
    : null;
  const selectedStep =
    selectedRow && selected
      ? selectedRow.steps.find((item) => item.key === selected.stepKey) ?? null
      : null;

  useEffect(() => {
    if (!drawerOpen || !selectedRow) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "vehicle_unit",
      resource_id: selectedRow.frame_number,
      filters: {
        frame_number: selectedRow.frame_number,
        vehicle_name: selectedRow.vehicle_name,
        customer_name: selectedRow.customer_name,
        step: selected?.stepKey,
      },
    });
  }, [drawerOpen, selected?.stepKey, selectedRow]);

  function handleOpenDrawer(row: VehicleStatusRow, clickedStep: VehicleStatusStep) {
    setSelected({
      frameNumber: row.frame_number,
      stepKey: clickedStep.key,
    });
    if (drawerOpen) return;
    window.requestAnimationFrame(() => setDrawerOpen(true));
  }

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div className="flex items-start gap-3">
          <Route className="mt-1 h-8 w-8" style={{ color: "var(--color-ink-muted)" }} />
          <div>
            <h1 className="text-4xl tracking-tight">车辆状态</h1>
            <p className="mt-1 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
              按车架号查看付款、资料、送验、验回、选号和完成进度。
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 text-[12px]">
          <StatusMetric label="当前列表" value={`${statusQuery.data?.total ?? 0}`} tone="muted" />
          <StatusMetric label="已完成" value={`${doneCount}`} tone="success" />
          <StatusMetric label="异常" value={`${dangerCount}`} tone="danger" />
        </div>
      </header>

      <main className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <section className="mb-5 flex flex-wrap items-end gap-3">
          <div className="relative">
            <Search
              size={14}
              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--color-ink-subtle)" }}
            />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="车架号 / 车型 / 客户"
              className="input-ink w-80 pr-9"
            />
          </div>
        </section>

        <section className="card-flat overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1080px] text-[13px]">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                  <th className="label-caps px-5 py-3 text-left">车型</th>
                  <th className="label-caps px-4 py-3 text-left">车架号</th>
                  <th className="label-caps px-4 py-3 text-left">客户</th>
                  <th className="label-caps px-4 py-3 text-left">流程状态</th>
                  <th className="label-caps px-4 py-3 text-left">当前</th>
                </tr>
              </thead>
              <tbody>
                {statusQuery.isLoading ? (
                  <tr>
                    <td colSpan={5} className="py-16 text-center">
                      <Loader2 className="mx-auto animate-spin" />
                    </td>
                  </tr>
                ) : rows.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-16 text-center" style={{ color: "var(--color-ink-muted)" }}>
                      暂无匹配车辆
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <VehicleStatusTableRow
                      key={row.frame_number}
                      row={row}
                      onStepClick={(clickedStep) => handleOpenDrawer(row, clickedStep)}
                    />
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
      <VehicleStatusActionDrawer
        open={drawerOpen}
        row={selectedRow}
        step={selectedStep}
        onClose={() => setDrawerOpen(false)}
        onExited={() => setSelected(null)}
      />
    </div>
  );
}

function StatusMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: VehicleStatusTone;
}) {
  return (
    <div
      className="inline-flex h-9 items-center gap-2 rounded-md px-3"
      style={{
        backgroundColor: toneWash(tone),
        color: tone === "muted" ? "var(--color-ink-muted)" : toneColor(tone),
        boxShadow: "inset 0 0 0 1px var(--color-hairline)",
      }}
    >
      <span className="label-caps">{label}</span>
      <span className="font-mono tabular-nums">{value}</span>
    </div>
  );
}

function VehicleStatusTableRow({
  row,
  onStepClick,
}: {
  row: VehicleStatusRow;
  onStepClick: (step: VehicleStatusStep) => void;
}) {
  return (
    <tr style={{ borderTop: "1px solid var(--color-hairline)" }}>
      <td className="px-5 py-4 align-middle">
        <div className="max-w-[220px]">
          <p className="truncate font-medium" title={row.vehicle_name ?? ""}>
            {row.vehicle_name ?? "—"}
          </p>
          <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
            {row.sku_color ?? "未记录颜色"}
          </p>
        </div>
      </td>
      <td className="px-4 py-4 align-middle font-mono text-[12px]">{row.frame_number}</td>
      <td className="px-4 py-4 align-middle">
        <span className="block max-w-[140px] truncate" title={row.customer_name ?? ""}>
          {row.customer_name ?? "—"}
        </span>
      </td>
      <td className="px-4 py-4 align-middle">
        <StatusTimeline steps={row.steps} onStepClick={onStepClick} />
      </td>
      <td className="px-4 py-4 align-middle">
        <div className="flex items-center gap-2">
          {row.overall_tone === "danger" ? (
            <AlertTriangle size={15} style={{ color: "var(--color-danger)" }} />
          ) : row.overall_tone === "success" ? (
            <CheckCircle2 size={15} style={{ color: "var(--color-success)" }} />
          ) : null}
          <span className={tonePillClass(row.overall_tone)}>{getCurrentStepLabel(row)}</span>
        </div>
      </td>
    </tr>
  );
}

function StatusTimeline({
  steps,
  onStepClick,
}: {
  steps: VehicleStatusStep[];
  onStepClick: (step: VehicleStatusStep) => void;
}) {
  const stepWidth = 92;
  const timelineWidth = `${steps.length * stepWidth}px`;

  return (
    <div
      className="inline-grid align-top"
      style={{
        gridTemplateColumns: `repeat(${steps.length}, minmax(78px, 1fr))`,
        width: timelineWidth,
        minWidth: timelineWidth,
      }}
    >
      {steps.map((step, index) => {
        const color = toneColor(step.tone);
        const isDone = step.state === "done";
        return (
          <div key={step.key} className="relative flex min-w-0 flex-col items-center px-1 text-center">
            {index < steps.length - 1 ? (
              <span
                className="absolute top-[9px] left-1/2 h-px w-full"
                style={{
                  backgroundColor: isDone ? color : "var(--color-hairline-strong)",
                }}
              />
            ) : null}
            <button
              type="button"
              className="relative z-10 flex h-[18px] w-[18px] items-center justify-center rounded-full transition-transform focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 hover:scale-110"
              style={{
                backgroundColor: toneWash(step.tone),
                boxShadow: `inset 0 0 0 2px ${color}`,
                outlineColor: color,
              }}
              title={step.detail ?? step.summary}
              aria-label={`${step.label}：${step.summary}`}
              onClick={() => onStepClick(step)}
            >
              <span className="h-[6px] w-[6px] rounded-full" style={{ backgroundColor: color }} />
            </button>
            <span className="mt-2 text-[12px] font-medium leading-tight">{step.label}</span>
            <span
              className="mt-1 block max-w-[76px] truncate text-[11px] leading-tight"
              title={step.detail ?? step.summary}
              style={{ color: step.tone === "muted" ? "var(--color-ink-subtle)" : color }}
            >
              {step.summary}
            </span>
          </div>
        );
      })}
    </div>
  );
}
