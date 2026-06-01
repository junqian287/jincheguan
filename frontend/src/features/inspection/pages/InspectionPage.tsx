"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, ClipboardCheck, Loader2, Search } from "lucide-react";
import { InspectionTaskDialog } from "@/features/inspection/components/InspectionTaskDialog";
import { fetchCounterparties } from "@/features/partners/api/counterparties";
import {
  useInspectionTask,
  useInspectionTasks,
  useMarkNumberPicked,
  useMarkPlateShipped,
  usePendingInspectionVehicles,
  usePlateVehicles,
  useRecordPlateNumber,
  useSubmitInspectionResults,
  useUpdatePlateSelectionSchedule,
} from "@/features/inspection/hooks/useInspection";
import type {
  InspectionPendingVehicle,
  VehicleInspectionTaskDetail,
} from "@/features/inspection/types/inspection";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";
import { PortalDropdown } from "@/shared/ui";

type TabKey = "pending" | "tasks" | "plate";

function pad2(value: number) {
  return String(value).padStart(2, "0");
}

function toDateTimeLocalInput(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}T${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
}

function formatDateTime(value: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
}

function resultLabel(value: string) {
  if (value === "passed") return "通过";
  if (value === "failed") return "未通过";
  return "待录入";
}

export default function InspectionPage() {
  const [tab, setTab] = usePersistentPageState<TabKey>("inspection.tab", "pending");
  const [searchPending, setSearchPending] = usePersistentPageState("inspection.searchPending", "");
  const [searchPlate, setSearchPlate] = usePersistentPageState("inspection.searchPlate", "");
  const [selectedFrames, setSelectedFrames] = useState<Set<string>>(new Set());
  const [taskDialogOpen, setTaskDialogOpen] = useState(false);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [selectedPlateFrame, setSelectedPlateFrame] = useState<string | null>(null);
  const [plateInputs, setPlateInputs] = useState<Record<string, string>>({});
  const [plateScheduleInputs, setPlateScheduleInputs] = useState<Record<string, string>>({});
  const [plateScheduleSiteInputs, setPlateScheduleSiteInputs] = useState<Record<string, string>>({});

  const pendingQuery = usePendingInspectionVehicles(searchPending);
  const tasksQuery = useInspectionTasks();
  const plateQuery = usePlateVehicles(searchPlate);
  const taskDetailQuery = useInspectionTask(selectedTaskId);
  const plateSitesQuery = useQuery({
    queryKey: ["counterparties", "检测场", "plate-selection"],
    queryFn: () => fetchCounterparties({ role: "检测场", status: "启用", limit: 200 }),
    enabled: tab === "plate",
  });

  const submitResults = useSubmitInspectionResults();
  const pickNumber = useMarkNumberPicked();
  const updatePlateSchedule = useUpdatePlateSelectionSchedule();
  const recordPlate = useRecordPlateNumber();
  const shipPlate = useMarkPlateShipped();

  const pendingRows = useMemo(() => pendingQuery.data?.items ?? [], [pendingQuery.data?.items]);
  const taskRows = useMemo(() => tasksQuery.data?.items ?? [], [tasksQuery.data?.items]);
  const plateRows = useMemo(() => plateQuery.data?.items ?? [], [plateQuery.data?.items]);
  const plateSiteOptions = useMemo(
    () => (plateSitesQuery.data?.items ?? []).map((item) => ({ value: item.id, label: item.name })),
    [plateSitesQuery.data?.items]
  );
  const plateSiteNameById = useMemo(
    () => new Map(plateSiteOptions.map((item) => [item.value, item.label])),
    [plateSiteOptions]
  );

  function toggleFrame(fn: string) {
    setSelectedFrames((prev) => {
      const next = new Set(prev);
      if (next.has(fn)) next.delete(fn);
      else next.add(fn);
      return next;
    });
  }

  const selectedList = useMemo(() => Array.from(selectedFrames), [selectedFrames]);
  const selectedPendingRows = useMemo(
    () => selectedList.map((frame) => pendingRows.find((row) => row.frame_number === frame)).filter(Boolean) as InspectionPendingVehicle[],
    [pendingRows, selectedList]
  );
  const selectedTask = useMemo(
    () => taskRows.find((item) => item.id === selectedTaskId) ?? null,
    [selectedTaskId, taskRows]
  );
  const selectedPlateRow = useMemo(
    () => plateRows.find((row) => row.frame_number === selectedPlateFrame) ?? null,
    [plateRows, selectedPlateFrame]
  );

  useEffect(() => {
    if (tab === "pending" && selectedPendingRows.length > 0) {
      return setAssistantPageContextOverride({
        resource_type: "vehicle_unit",
        resource_id: selectedPendingRows.length === 1 ? selectedPendingRows[0].frame_number : null,
        filters: {
          frame_numbers: selectedPendingRows.map((row) => row.frame_number),
          frame_number: selectedPendingRows.length === 1 ? selectedPendingRows[0].frame_number : undefined,
          vehicle_name: selectedPendingRows.length === 1 ? selectedPendingRows[0].vehicle_name : undefined,
          customer_name: selectedPendingRows.length === 1 ? selectedPendingRows[0].customer_name : undefined,
          outbound_order_no: selectedPendingRows.length === 1 ? selectedPendingRows[0].outbound_order_no : undefined,
          inspection_status: selectedPendingRows.length === 1 ? selectedPendingRows[0].inspection_status : undefined,
          plate_status: selectedPendingRows.length === 1 ? selectedPendingRows[0].plate_status : undefined,
          workflow: "inspection_pending",
        },
      });
    }

    if (tab === "tasks" && selectedTaskId) {
      const task = taskDetailQuery.data as VehicleInspectionTaskDetail | undefined;
      const frameNumbers = task?.items.map((item) => item.frame_number) ?? [];
      return setAssistantPageContextOverride({
        resource_type: "inspection_task",
        resource_id: selectedTaskId,
        filters: {
          task_id: selectedTaskId,
          task_no: selectedTask?.task_no,
          status: task?.status ?? selectedTask?.status,
          frame_numbers: frameNumbers,
          frame_number: frameNumbers.length === 1 ? frameNumbers[0] : undefined,
          inspection_site_id: selectedTask?.inspection_site_id,
          inspector_id: selectedTask?.inspector_id,
          workflow: "inspection_task",
        },
      });
    }

    if (tab === "plate" && selectedPlateRow) {
      return setAssistantPageContextOverride({
        resource_type: "vehicle_unit",
        resource_id: selectedPlateRow.frame_number,
        filters: {
          frame_number: selectedPlateRow.frame_number,
          vehicle_name: selectedPlateRow.vehicle_name,
          customer_name: selectedPlateRow.customer_name,
          outbound_order_no: selectedPlateRow.outbound_order_no,
          inspection_status: selectedPlateRow.inspection_status,
          plate_status: selectedPlateRow.plate_status,
          plate_number: selectedPlateRow.plate_number ?? undefined,
          plate_selection_scheduled_at: selectedPlateRow.plate_selection_scheduled_at ?? undefined,
          plate_selection_site_id: selectedPlateRow.plate_selection_site_id ?? undefined,
          workflow: "plate",
        },
      });
    }

    return undefined;
  }, [selectedPendingRows, selectedPlateRow, selectedTask, selectedTaskId, tab, taskDetailQuery.data]);

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div className="flex items-start gap-3">
          <ClipboardCheck className="mt-1 h-8 w-8" style={{ color: "var(--color-ink-muted)" }} />
          <div>
            <h1 className="text-4xl tracking-tight">验车与上牌</h1>
            <p className="mt-1 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
              待安排车辆来自销售出库且勾选了代办验车；上牌流程在验车通过后可继续。
            </p>
          </div>
        </div>
      </header>

      <div className="border-b px-6 sm:px-10 lg:px-14" style={{ borderColor: "var(--color-hairline)" }}>
        <nav className="flex gap-1">
          {(
            [
              ["pending", "待安排车辆"],
              ["tasks", "验车任务"],
              ["plate", "选号 / 上牌"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className="relative px-4 py-3 text-[13px] font-medium"
              style={{
                color: tab === key ? "var(--color-ink)" : "var(--color-ink-muted)",
                boxShadow:
                  tab === key ? "inset 0 -2px 0 0 var(--color-ink)" : "inset 0 -1px 0 0 transparent",
              }}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        {tab === "pending" ? (
          <section className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="relative">
                <Search
                  size={14}
                  className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                  style={{ color: "var(--color-ink-subtle)" }}
                />
                <input
                  value={searchPending}
                  onChange={(e) => setSearchPending(e.target.value)}
                  placeholder="车架号 / 客户 / 出库单号"
                  className="input-ink w-72 pr-9"
                />
              </div>
              <button
                type="button"
                className="btn-ink"
                disabled={selectedList.length === 0}
                onClick={() => setTaskDialogOpen(true)}
              >
                新建验车任务
              </button>
            </div>
            <div className="card-flat overflow-hidden">
              <table className="w-full min-w-[960px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <th className="px-3 py-2 text-left font-medium">选择</th>
                    <th className="px-3 py-2 text-left font-medium">车架号</th>
                    <th className="px-3 py-2 text-left font-medium">车型</th>
                    <th className="px-3 py-2 text-left font-medium">客户</th>
                    <th className="px-3 py-2 text-left font-medium">出库单</th>
                    <th className="px-3 py-2 text-left font-medium">状态</th>
                  </tr>
                </thead>
                <tbody>
                  {pendingQuery.isLoading ? (
                    <tr>
                      <td colSpan={6} className="py-16 text-center">
                        <Loader2 className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : pendingRows.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-16 text-center" style={{ color: "var(--color-ink-muted)" }}>
                        暂无待安排车辆
                      </td>
                    </tr>
                  ) : (
                    pendingRows.map((row) => (
                      <tr key={row.frame_number} style={{ borderTop: "1px solid var(--color-hairline)" }}>
                        <td className="px-3 py-2">
                          <input
                            type="checkbox"
                            checked={selectedFrames.has(row.frame_number)}
                            onChange={() => toggleFrame(row.frame_number)}
                          />
                        </td>
                        <td className="px-3 py-2 font-mono">{row.frame_number}</td>
                        <td className="px-3 py-2">
                          {row.vehicle_name}
                          {row.sku_color ? ` · ${row.sku_color}` : ""}
                        </td>
                        <td className="px-3 py-2">{row.customer_name ?? "—"}</td>
                        <td className="px-3 py-2 font-mono">{row.outbound_order_no ?? "—"}</td>
                        <td className="px-3 py-2">{row.inspection_status}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}

        {tab === "tasks" ? (
          <section className="grid gap-6 lg:grid-cols-2">
            <div className="card-flat overflow-hidden">
              <h2 className="border-b px-4 py-3 text-[14px] font-medium" style={{ borderColor: "var(--color-hairline)" }}>
                任务列表
              </h2>
              <table className="w-full text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <th className="px-3 py-2 text-left">任务号</th>
                    <th className="px-3 py-2 text-left">状态</th>
                    <th className="px-3 py-2 text-left">创建时间</th>
                  </tr>
                </thead>
                <tbody>
                  {tasksQuery.isLoading ? (
                    <tr>
                      <td colSpan={3} className="py-12 text-center">
                        <Loader2 className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : taskRows.length === 0 ? (
                    <tr>
                      <td colSpan={3} className="py-12 text-center" style={{ color: "var(--color-ink-muted)" }}>
                        暂无任务
                      </td>
                    </tr>
                  ) : (
                    taskRows.map((t) => (
                      <tr
                        key={t.id}
                        className="cursor-pointer"
                        style={{
                          borderTop: "1px solid var(--color-hairline)",
                          backgroundColor: selectedTaskId === t.id ? "var(--color-surface-muted)" : undefined,
                        }}
                        onClick={() => setSelectedTaskId(t.id)}
                      >
                        <td className="px-3 py-2 font-mono">{t.task_no}</td>
                        <td className="px-3 py-2">{t.status}</td>
                        <td className="px-3 py-2 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                          {t.created_at?.slice(0, 19).replace("T", " ")}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            <div className="card-flat p-4">
              <h2 className="mb-3 text-[14px] font-medium">录入验车结果</h2>
              {!selectedTaskId ? (
                <p className="text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  请从左侧选择一个任务
                </p>
              ) : taskDetailQuery.isLoading ? (
                <Loader2 className="animate-spin" />
              ) : taskDetailQuery.data ? (
                <TaskResultForm
                  key={taskDetailQuery.data.id}
                  task={taskDetailQuery.data}
                  submitting={submitResults.isPending}
                  onSubmit={(items) =>
                    submitResults.mutate({
                      taskId: taskDetailQuery.data!.id,
                      items,
                    })
                  }
                />
              ) : (
                <p className="text-[13px]" style={{ color: "var(--color-danger)" }}>
                  加载失败
                </p>
              )}
            </div>
          </section>
        ) : null}

        {tab === "plate" ? (
          <section className="space-y-4">
            <div className="relative max-w-sm">
              <Search
                size={14}
                className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                style={{ color: "var(--color-ink-subtle)" }}
              />
              <input
                value={searchPlate}
                onChange={(e) => setSearchPlate(e.target.value)}
                placeholder="车架号 / 客户 / 号牌"
                className="input-ink w-full pr-9"
              />
            </div>
            <div className="card-flat overflow-hidden">
              <table className="w-full min-w-[1080px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <th className="px-3 py-2 text-left">车架号</th>
                    <th className="px-3 py-2 text-left">车型</th>
                    <th className="px-3 py-2 text-left">客户</th>
                    <th className="px-3 py-2 text-left">号牌进度</th>
                    <th className="px-3 py-2 text-left">选号预约</th>
                    <th className="px-3 py-2 text-left">号牌</th>
                    <th className="px-3 py-2 text-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {plateQuery.isLoading ? (
                    <tr>
                      <td colSpan={7} className="py-16 text-center">
                        <Loader2 className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : plateRows.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-16 text-center" style={{ color: "var(--color-ink-muted)" }}>
                        暂无待办上牌车辆
                      </td>
                    </tr>
                  ) : (
                    plateRows.map((row) => (
                      <tr
                        key={row.frame_number}
                        onClick={() => setSelectedPlateFrame(row.frame_number)}
                        style={{
                          borderTop: "1px solid var(--color-hairline)",
                          backgroundColor:
                            selectedPlateFrame === row.frame_number ? "var(--color-surface-muted)" : undefined,
                        }}
                      >
                        <td className="px-3 py-2 font-mono">{row.frame_number}</td>
                        <td className="px-3 py-2">
                          {row.vehicle_name}
                          {row.sku_color ? ` · ${row.sku_color}` : ""}
                        </td>
                        <td className="px-3 py-2">{row.customer_name ?? "—"}</td>
                        <td className="px-3 py-2">{row.plate_status}</td>
                        <td className="px-3 py-2">
                          {row.plate_status === "pending" ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <div className="relative">
                                <CalendarClock
                                  size={13}
                                  className="pointer-events-none absolute left-2 top-1/2 -translate-y-1/2"
                                  style={{ color: "var(--color-ink-subtle)" }}
                                />
                                <input
                                  type="datetime-local"
                                  className="input-ink h-8 w-44 pl-7 pr-2 text-[12px]"
                                  value={
                                    plateScheduleInputs[row.frame_number] ??
                                    toDateTimeLocalInput(row.plate_selection_scheduled_at)
                                  }
                                  onChange={(e) =>
                                    setPlateScheduleInputs((prev) => ({
                                      ...prev,
                                      [row.frame_number]: e.target.value,
                                    }))
                                  }
                                  onFocus={() => setSelectedPlateFrame(row.frame_number)}
                                />
                              </div>
                              <PortalDropdown
                                value={
                                  plateScheduleSiteInputs[row.frame_number] ??
                                  row.plate_selection_site_id ??
                                  ""
                                }
                                onChange={(value) =>
                                  setPlateScheduleSiteInputs((prev) => ({
                                    ...prev,
                                    [row.frame_number]: value,
                                  }))
                                }
                                options={plateSiteOptions}
                                placeholder="选择检测场"
                                className="h-8 w-40 rounded-md text-[12px]"
                              />
                              <button
                                type="button"
                                className="btn-outline px-2 py-1 text-[12px]"
                                disabled={updatePlateSchedule.isPending}
                                onClick={() => {
                                  setSelectedPlateFrame(row.frame_number);
                                  const value =
                                    plateScheduleInputs[row.frame_number] ??
                                    toDateTimeLocalInput(row.plate_selection_scheduled_at);
                                  const siteId =
                                    plateScheduleSiteInputs[row.frame_number] ??
                                    row.plate_selection_site_id ??
                                    "";
                                  updatePlateSchedule.mutate({
                                    frame: row.frame_number,
                                    scheduled_at: value ? new Date(value).toISOString() : null,
                                    inspection_site_id: value ? siteId || null : null,
                                  });
                                }}
                              >
                                保存
                              </button>
                              {row.plate_selection_scheduled_at ? (
                                <button
                                  type="button"
                                  className="btn-outline px-2 py-1 text-[12px]"
                                  disabled={updatePlateSchedule.isPending}
                                  onClick={() => {
                                    setSelectedPlateFrame(row.frame_number);
                                    setPlateScheduleInputs((prev) => ({
                                      ...prev,
                                      [row.frame_number]: "",
                                    }));
                                    setPlateScheduleSiteInputs((prev) => ({
                                      ...prev,
                                      [row.frame_number]: "",
                                    }));
                                    updatePlateSchedule.mutate({
                                      frame: row.frame_number,
                                      scheduled_at: null,
                                      inspection_site_id: null,
                                    });
                                  }}
                                >
                                  清除
                                </button>
                              ) : null}
                            </div>
                          ) : (
                            <span className="font-mono text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                              {formatDateTime(row.plate_selection_scheduled_at)}
                              {row.plate_selection_site_id
                                ? ` · ${plateSiteNameById.get(row.plate_selection_site_id) ?? "检测场"}`
                                : ""}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 font-mono">{row.plate_number ?? "—"}</td>
                        <td className="px-3 py-2 text-right">
                          <div className="flex flex-wrap justify-end gap-2">
                            {row.plate_status === "pending" ? (
                              <button
                                type="button"
                                className="btn-outline px-2 py-1 text-[12px]"
                                disabled={pickNumber.isPending}
                                onClick={() => {
                                  setSelectedPlateFrame(row.frame_number);
                                  pickNumber.mutate(row.frame_number);
                                }}
                              >
                                已选号
                              </button>
                            ) : null}
                            {row.plate_status === "pending" || row.plate_status === "numbered" ? (
                              <span className="inline-flex items-center gap-1">
                                <input
                                  className="input-ink w-28 px-2 py-1 text-[12px]"
                                  placeholder="号牌"
                                  value={plateInputs[row.frame_number] ?? ""}
                                  onChange={(e) =>
                                    setPlateInputs((prev) => ({
                                      ...prev,
                                      [row.frame_number]: e.target.value,
                                    }))
                                  }
                                  onFocus={() => setSelectedPlateFrame(row.frame_number)}
                                />
                                <button
                                  type="button"
                                  className="btn-outline px-2 py-1 text-[12px]"
                                  disabled={recordPlate.isPending}
                                  onClick={() => {
                                    setSelectedPlateFrame(row.frame_number);
                                    recordPlate.mutate({
                                      frame: row.frame_number,
                                      plate_number: plateInputs[row.frame_number] ?? "",
                                    });
                                  }}
                                >
                                  确认上牌
                                </button>
                              </span>
                            ) : null}
                            {row.plate_status === "plated" ? (
                              <button
                                type="button"
                                className="btn-ink px-2 py-1 text-[12px]"
                                disabled={shipPlate.isPending}
                                onClick={() => {
                                  setSelectedPlateFrame(row.frame_number);
                                  shipPlate.mutate(row.frame_number);
                                }}
                              >
                                号牌已邮寄
                              </button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}
      </div>

      <InspectionTaskDialog
        open={taskDialogOpen}
        frameNumbers={selectedList}
        onClose={() => {
          setTaskDialogOpen(false);
          setSelectedFrames(new Set());
          void pendingQuery.refetch();
        }}
      />
    </div>
  );
}

function TaskResultForm({
  task,
  submitting,
  onSubmit,
}: {
  task: {
    id: string;
    status: string;
    items: {
      frame_number: string;
      result: string;
      result_remark: string | null;
      result_reverted_at: string | null;
      id: string;
    }[];
  };
  submitting: boolean;
  onSubmit: (
    items: { frame_number: string; result: "passed" | "failed"; result_remark?: string | null }[]
  ) => void;
}) {
  const [local, setLocal] = useState<Record<string, { result: "passed" | "failed"; remark: string }>>(() => {
    const init: Record<string, { result: "passed" | "failed"; remark: string }> = {};
    for (const it of task.items) {
      init[it.frame_number] = {
        result: it.result === "failed" ? "failed" : "passed",
        remark: it.result_remark ?? "",
      };
    }
    return init;
  });
  const taskClosed = task.status === "completed" || task.status === "canceled";

  return (
    <div className="space-y-3">
      {task.items.map((it) => (
        <div
          key={it.id}
          className="flex flex-wrap items-center gap-3 rounded-md px-3 py-2"
          style={{ backgroundColor: "var(--color-surface-muted)" }}
        >
          <span className="font-mono text-[12px]">{it.frame_number}</span>
          {it.result_reverted_at ? (
            <span className="pill text-[11px]" title={`退回时间：${formatDateTime(it.result_reverted_at)}`}>
              {resultLabel(it.result)}已退回
            </span>
          ) : null}
          <PortalDropdown
            value={local[it.frame_number]?.result ?? "passed"}
            onChange={(value) =>
              setLocal((prev) => ({
                ...prev,
                [it.frame_number]: {
                  ...prev[it.frame_number]!,
                  result: value as "passed" | "failed",
                },
              }))
            }
            disabled={taskClosed}
            options={[
              { value: "passed", label: "通过" },
              { value: "failed", label: "未通过" },
            ]}
            className="h-8 w-24 py-0 text-[12px]"
          />
          <input
            className="input-ink min-w-[8rem] flex-1 text-[12px]"
            placeholder="备注"
            value={local[it.frame_number]?.remark ?? ""}
            disabled={taskClosed}
            onChange={(e) =>
              setLocal((prev) => ({
                ...prev,
                [it.frame_number]: {
                  ...prev[it.frame_number]!,
                  remark: e.target.value,
                },
              }))
            }
          />
        </div>
      ))}
      {taskClosed ? (
        <p className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
          该任务已结束，结果仅作历史记录查看。
        </p>
      ) : (
        <button
          type="button"
          className="btn-ink mt-2"
          disabled={submitting}
          onClick={() =>
            onSubmit(
              task.items.map((it) => ({
                frame_number: it.frame_number,
                result: local[it.frame_number]?.result ?? "passed",
                result_remark: local[it.frame_number]?.remark?.trim() || null,
              }))
            )
          }
        >
          {submitting ? <Loader2 className="inline h-4 w-4 animate-spin" /> : null}
          提交验车结果
        </button>
      )}
    </div>
  );
}
