"use client";

import { Loader2, X } from "lucide-react";
import { useMemo, useState } from "react";
import { fetchCounterparties } from "@/features/partners/api/counterparties";
import { useCreateInspectionTask } from "@/features/inspection/hooks/useInspection";
import { PortalDropdown } from "@/shared/ui";
import { useQuery } from "@tanstack/react-query";

export function InspectionTaskDialog({
  open,
  frameNumbers,
  onClose,
}: {
  open: boolean;
  frameNumbers: string[];
  onClose: () => void;
}) {
  const createMutation = useCreateInspectionTask();
  const [siteId, setSiteId] = useState("");
  const [inspectorId, setInspectorId] = useState("");
  const [scheduledLocal, setScheduledLocal] = useState("");
  const [remark, setRemark] = useState("");
  const [error, setError] = useState<string | null>(null);

  const sitesQuery = useQuery({
    queryKey: ["counterparties", "检测场"],
    queryFn: () => fetchCounterparties({ role: "检测场", limit: 200 }),
    enabled: open,
  });
  const inspectorsQuery = useQuery({
    queryKey: ["counterparties", "检测人"],
    queryFn: () => fetchCounterparties({ role: "检测人", limit: 200 }),
    enabled: open,
  });

  const siteOptions = useMemo(
    () => (sitesQuery.data?.items ?? []).map((c) => ({ value: c.id, label: c.name })),
    [sitesQuery.data?.items]
  );
  const inspectorOptions = useMemo(
    () => (inspectorsQuery.data?.items ?? []).map((c) => ({ value: c.id, label: c.name })),
    [inspectorsQuery.data?.items]
  );

  async function handleSubmit() {
    setError(null);
    if (!siteId || !inspectorId) {
      setError("请选择检测场与检测人（代办人）");
      return;
    }
    try {
      let scheduled_at: string | undefined;
      if (scheduledLocal.trim()) {
        const d = new Date(scheduledLocal);
        if (!Number.isNaN(d.getTime())) scheduled_at = d.toISOString();
      }
      await createMutation.mutateAsync({
        frame_numbers: frameNumbers,
        inspection_site_id: siteId,
        inspector_id: inspectorId,
        scheduled_at: scheduled_at ?? null,
        remark: remark.trim() || null,
      });
      onClose();
      setSiteId("");
      setInspectorId("");
      setScheduledLocal("");
      setRemark("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "创建失败");
    }
  }

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex w-full max-w-md flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-center justify-between px-5 py-4"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <h3 className="text-[16px] font-medium">新建验车任务</h3>
          <button type="button" onClick={onClose} className="btn-ghost h-8 w-8 rounded-full p-0" aria-label="关闭">
            <X size={16} />
          </button>
        </div>
        <div className="space-y-3 px-5 py-4 text-[13px]">
          <p style={{ color: "var(--color-ink-muted)" }}>
            已选 <span className="font-mono">{frameNumbers.length}</span> 辆车
          </p>
          <label className="flex flex-col gap-1">
            <span className="label-caps">检测场</span>
            <PortalDropdown
              value={siteId}
              onChange={setSiteId}
              options={siteOptions}
              placeholder="选择检测场往来对象"
              className="h-9 rounded-md"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="label-caps">检测人（代办人）</span>
            <PortalDropdown
              value={inspectorId}
              onChange={setInspectorId}
              options={inspectorOptions}
              placeholder="选择代办人"
              className="h-9 rounded-md"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="label-caps">约定时间</span>
            <input
              type="datetime-local"
              className="input-ink"
              value={scheduledLocal}
              onChange={(e) => setScheduledLocal(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="label-caps">备注</span>
            <textarea
              className="input-ink min-h-20 py-2"
              value={remark}
              onChange={(e) => setRemark(e.target.value)}
            />
          </label>
          {error ? (
            <p className="text-[12px]" style={{ color: "var(--color-danger)" }}>
              {error}
            </p>
          ) : null}
        </div>
        <div className="flex justify-end gap-2 px-5 py-4" style={{ borderTop: "1px solid var(--color-hairline)" }}>
          <button type="button" className="btn-outline" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="btn-ink"
            disabled={createMutation.isPending || frameNumbers.length === 0}
            onClick={() => void handleSubmit()}
          >
            {createMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            创建
          </button>
        </div>
      </div>
    </div>
  );
}
