"use client";

import { useEffect, useMemo, useState, type ChangeEvent, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarClock,
  ClipboardCheck,
  CreditCard,
  FileCheck2,
  FileImage,
  Loader2,
  RotateCcw,
  Send,
  Truck,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { fetchCounterparties } from "@/features/partners/api/counterparties";
import {
  useCreateCounterparty,
  useUpdateCounterparty,
} from "@/features/partners/hooks/useCounterparties";
import type { CounterpartyPayload } from "@/features/partners/types/counterparty";
import {
  useCancelCurrentInspection,
  useCreateInspectionTask,
  useMarkNumberPicked,
  useMarkPlateShipped,
  useRecordPlateNumber,
  useRevertInspectionResult,
  useRevertNumberPicked,
  useRevertPlate,
  useRevertPlateShipment,
  useSubmitInspectionResults,
  useUpdatePlateSelectionSchedule,
} from "@/features/inspection/hooks/useInspection";
import { useBindVehicleOwnerCounterparty } from "@/features/vehicle-status/hooks/useVehicleStatus";
import type {
  VehicleStatusRow,
  VehicleStatusStep,
} from "@/features/vehicle-status/types/vehicle-status";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { safeExternalHref } from "@/shared/lib/safe-url";
import { cn } from "@/shared/lib/utils";
import { uploadAttachment } from "@/shared/storage/api/upload";
import { PortalDropdown } from "@/shared/ui";

interface VehicleStatusActionDrawerProps {
  open: boolean;
  row: VehicleStatusRow | null;
  step: VehicleStatusStep | null;
  onClose: () => void;
  onExited?: () => void;
}

interface ProfileForm {
  name: string;
  phone: string;
  idCardFrontKey: string;
  idCardFrontUrl: string;
  idCardBackKey: string;
  idCardBackUrl: string;
}

interface DispatchForm {
  siteId: string;
  inspectorId: string;
  scheduledLocal: string;
  remark: string;
}

interface ResultForm {
  result: "passed" | "failed";
  remark: string;
}

interface PlateForm {
  scheduledLocal: string;
  siteId: string;
  plateNumber: string;
}

const EMPTY_PROFILE_FORM: ProfileForm = {
  name: "",
  phone: "",
  idCardFrontKey: "",
  idCardFrontUrl: "",
  idCardBackKey: "",
  idCardBackUrl: "",
};

const EMPTY_DISPATCH_FORM: DispatchForm = {
  siteId: "",
  inspectorId: "",
  scheduledLocal: "",
  remark: "",
};

const EMPTY_RESULT_FORM: ResultForm = {
  result: "passed",
  remark: "",
};

const EMPTY_PLATE_FORM: PlateForm = {
  scheduledLocal: "",
  siteId: "",
  plateNumber: "",
};

function toDatetimeLocal(value: string | null | undefined) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offsetMs = date.getTimezoneOffset() * 60 * 1000;
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 16);
}

function toIsoOrNull(value: string) {
  if (!value.trim()) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "未记录";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatMoney(value: string | number | null | undefined) {
  const amount = Number(value ?? 0);
  return new Intl.NumberFormat("zh-CN", {
    style: "currency",
    currency: "CNY",
  }).format(Number.isFinite(amount) ? amount : 0);
}

function statusText(value: string | null | undefined) {
  const map: Record<string, string> = {
    pending: "待处理",
    scheduled: "已安排",
    in_progress: "处理中",
    completed: "已完成",
    canceled: "已取消",
    passed: "已通过",
    failed: "未通过",
    na: "不涉及",
    numbered: "已选号",
    plated: "已上牌",
    shipped: "号牌已邮寄",
  };
  return value ? map[value] ?? value : "未记录";
}

export function VehicleStatusActionDrawer({
  open,
  row,
  step,
  onClose,
  onExited,
}: VehicleStatusActionDrawerProps) {
  const { user } = useAuth();
  const canManageProfile = hasPermission(user, "counterparties.manage");
  const canManageInspection = hasPermission(user, "inspection.manage");
  const [hasOpened, setHasOpened] = useState(false);
  const [profileForm, setProfileForm] = useState<ProfileForm>(EMPTY_PROFILE_FORM);
  const [dispatchForm, setDispatchForm] = useState<DispatchForm>(EMPTY_DISPATCH_FORM);
  const [resultForm, setResultForm] = useState<ResultForm>(EMPTY_RESULT_FORM);
  const [plateForm, setPlateForm] = useState<PlateForm>(EMPTY_PLATE_FORM);
  const [error, setError] = useState<string | null>(null);
  const [uploadingSide, setUploadingSide] = useState<"front" | "back" | null>(null);

  const createCounterpartyMutation = useCreateCounterparty();
  const updateCounterpartyMutation = useUpdateCounterparty();
  const bindOwnerMutation = useBindVehicleOwnerCounterparty();
  const createInspectionTaskMutation = useCreateInspectionTask();
  const cancelInspectionMutation = useCancelCurrentInspection();
  const submitResultsMutation = useSubmitInspectionResults();
  const revertInspectionMutation = useRevertInspectionResult();
  const updateScheduleMutation = useUpdatePlateSelectionSchedule();
  const markNumberPickedMutation = useMarkNumberPicked();
  const revertNumberPickedMutation = useRevertNumberPicked();
  const recordPlateMutation = useRecordPlateNumber();
  const revertPlateMutation = useRevertPlate();
  const markPlateShippedMutation = useMarkPlateShipped();
  const revertPlateShipmentMutation = useRevertPlateShipment();

  const sitesQuery = useQuery({
    queryKey: ["counterparties", "检测场", "vehicle-status-drawer"],
    queryFn: () => fetchCounterparties({ role: "检测场", status: "启用", limit: 200 }),
    enabled: open && (step?.key === "inspection_dispatch" || step?.key === "plate_selection"),
  });
  const inspectorsQuery = useQuery({
    queryKey: ["counterparties", "检测人", "vehicle-status-drawer"],
    queryFn: () => fetchCounterparties({ role: "检测人", status: "启用", limit: 200 }),
    enabled: open && step?.key === "inspection_dispatch",
  });

  const siteOptions = useMemo(
    () => (sitesQuery.data?.items ?? []).map((item) => ({ value: item.id, label: item.name })),
    [sitesQuery.data?.items]
  );
  const inspectorOptions = useMemo(
    () => (inspectorsQuery.data?.items ?? []).map((item) => ({ value: item.id, label: item.name })),
    [inspectorsQuery.data?.items]
  );

  useEffect(() => {
    if (open) setHasOpened(true);
  }, [open]);

  useEffect(() => {
    if (!row) return;
    setProfileForm({
      name: row.profile.owner_name ?? row.customer_name ?? "",
      phone: row.profile.phone ?? "",
      idCardFrontKey: row.profile.id_card_front_key ?? "",
      idCardFrontUrl: row.profile.id_card_front_url ?? "",
      idCardBackKey: row.profile.id_card_back_key ?? "",
      idCardBackUrl: row.profile.id_card_back_url ?? "",
    });
    setDispatchForm({
      siteId: row.inspection.inspection_site_id ?? "",
      inspectorId: row.inspection.inspector_id ?? "",
      scheduledLocal: toDatetimeLocal(row.inspection.scheduled_at),
      remark: "",
    });
    setResultForm({
      result: row.inspection.latest_result === "failed" ? "failed" : "passed",
      remark: row.inspection.latest_result_remark ?? "",
    });
    setPlateForm({
      scheduledLocal: toDatetimeLocal(row.plate.plate_selection_scheduled_at),
      siteId: row.plate.plate_selection_site_id ?? "",
      plateNumber: row.plate.plate_number ?? "",
    });
    setError(null);
  }, [row, step?.key]);

  async function handleUpload(side: "front" | "back", event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploadingSide(side);
    setError(null);
    try {
      const result = await uploadAttachment(file, "counterparty_attachment");
      setProfileForm((prev) =>
        side === "front"
          ? {
              ...prev,
              idCardFrontKey: result.object_key,
              idCardFrontUrl: result.access_url,
            }
          : {
              ...prev,
              idCardBackKey: result.object_key,
              idCardBackUrl: result.access_url,
            }
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "上传失败");
    } finally {
      setUploadingSide(null);
      event.target.value = "";
    }
  }

  async function runAction(action: () => Promise<unknown>, successMessage?: string) {
    setError(null);
    try {
      await action();
      if (successMessage) toast.success(successMessage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
    }
  }

  async function handleSaveProfile() {
    if (!row) return;
    if (!canManageProfile) {
      setError("当前账号没有往来对象维护权限");
      return;
    }
    const name = profileForm.name.trim();
    if (!name) {
      setError("请填写车主姓名");
      return;
    }
    await runAction(async () => {
      if (row.profile.owner_counterparty_id) {
        const updated = await updateCounterpartyMutation.mutateAsync({
          id: row.profile.owner_counterparty_id,
          payload: {
            subject_type: "个人",
            name,
            phone: profileForm.phone.trim() || undefined,
            id_card_front_key: profileForm.idCardFrontKey || undefined,
            id_card_front_url: profileForm.idCardFrontUrl || undefined,
            id_card_back_key: profileForm.idCardBackKey || undefined,
            id_card_back_url: profileForm.idCardBackUrl || undefined,
            status: "启用",
          },
        });
        await bindOwnerMutation.mutateAsync({
          frameNumber: row.frame_number,
          ownerCounterpartyId: updated.id,
        });
        return;
      }
      const payload: CounterpartyPayload = {
        subject_type: "个人",
        name,
        roles: ["客户"],
        status: "启用",
        phone: profileForm.phone.trim() || undefined,
        id_card_front_key: profileForm.idCardFrontKey || undefined,
        id_card_front_url: profileForm.idCardFrontUrl || undefined,
        id_card_back_key: profileForm.idCardBackKey || undefined,
        id_card_back_url: profileForm.idCardBackUrl || undefined,
      };
      const created = await createCounterpartyMutation.mutateAsync(payload);
      await bindOwnerMutation.mutateAsync({
        frameNumber: row.frame_number,
        ownerCounterpartyId: created.id,
      });
    });
  }

  async function handleCreateInspectionTask() {
    if (!row) return;
    if (!canManageInspection) {
      setError("当前账号没有验车维护权限");
      return;
    }
    if (!dispatchForm.siteId || !dispatchForm.inspectorId) {
      setError("请选择检测场和检测人");
      return;
    }
    await runAction(
      () =>
        createInspectionTaskMutation.mutateAsync({
          frame_numbers: [row.frame_number],
          inspection_site_id: dispatchForm.siteId,
          inspector_id: dispatchForm.inspectorId,
          scheduled_at: toIsoOrNull(dispatchForm.scheduledLocal),
          remark: dispatchForm.remark.trim() || null,
        }),
      "验车任务已创建"
    );
  }

  async function handleSubmitResult() {
    if (!row || !row.inspection.current_task_id) return;
    if (!canManageInspection) {
      setError("当前账号没有验车维护权限");
      return;
    }
    if (plateForm.scheduledLocal && !plateForm.siteId) {
      setError("请选择选号预约检测场");
      return;
    }
    await runAction(
      () =>
        submitResultsMutation.mutateAsync({
          taskId: row.inspection.current_task_id!,
          items: [
            {
              frame_number: row.frame_number,
              result: resultForm.result,
              result_remark: resultForm.remark.trim() || null,
            },
          ],
        }),
      "验车结果已保存"
    );
  }

  async function handleSaveSchedule() {
    if (!row) return;
    if (!canManageInspection) {
      setError("当前账号没有验车维护权限");
      return;
    }
    await runAction(
      () =>
        updateScheduleMutation.mutateAsync({
          frame: row.frame_number,
          scheduled_at: toIsoOrNull(plateForm.scheduledLocal),
          inspection_site_id: plateForm.scheduledLocal ? plateForm.siteId || null : null,
        }),
      plateForm.scheduledLocal ? "选号预约已保存" : "选号预约已清除"
    );
  }

  async function handleRecordPlate() {
    if (!row) return;
    if (!canManageInspection) {
      setError("当前账号没有验车维护权限");
      return;
    }
    const plateNumber = plateForm.plateNumber.trim();
    if (!plateNumber) {
      setError("请填写号牌");
      return;
    }
    await runAction(
      () => recordPlateMutation.mutateAsync({ frame: row.frame_number, plate_number: plateNumber }),
      "号牌已录入"
    );
  }

  if (!row || !step) return null;

  const profilePending =
    createCounterpartyMutation.isPending ||
    updateCounterpartyMutation.isPending ||
    bindOwnerMutation.isPending;
  const inspectionPending =
    createInspectionTaskMutation.isPending ||
    cancelInspectionMutation.isPending ||
    submitResultsMutation.isPending ||
    revertInspectionMutation.isPending;
  const platePending =
    updateScheduleMutation.isPending ||
    markNumberPickedMutation.isPending ||
    revertNumberPickedMutation.isPending ||
    recordPlateMutation.isPending ||
    revertPlateMutation.isPending ||
    markPlateShippedMutation.isPending ||
    revertPlateShipmentMutation.isPending;

  return (
    <div
      className="pointer-events-none fixed inset-0 z-50 flex justify-end"
      aria-modal={open ? "true" : undefined}
      aria-hidden={!open}
      role="dialog"
    >
      <button
        type="button"
        className={cn(
          "absolute inset-0 cursor-default transition-opacity duration-300",
          open ? "pointer-events-auto opacity-100" : "pointer-events-none opacity-0"
        )}
        style={{ backgroundColor: "hsl(222 22% 6% / 0.42)" }}
        onClick={onClose}
        aria-label="关闭抽屉"
      />
      <aside
        className={cn(
          "pointer-events-auto relative flex h-full w-full max-w-xl flex-col overflow-hidden shadow-2xl",
          "transition-transform duration-300 ease-out",
          open ? "translate-x-0" : "translate-x-full"
        )}
        style={{
          backgroundColor: "var(--color-surface)",
          borderLeft: "1px solid var(--color-hairline)",
        }}
        onTransitionEnd={(event) => {
          if (event.target === event.currentTarget && !open) {
            onExited?.();
          }
        }}
      >
        {hasOpened ? (
          <>
            <header
              className="flex items-start justify-between gap-3 px-5 py-4"
              style={{ borderBottom: "1px solid var(--color-hairline)" }}
            >
              <div>
                <p className="label-caps">{row.frame_number}</p>
                <h2 className="mt-1 text-xl font-semibold">{step.label}</h2>
                <p className="mt-1 text-[13px]" style={{ color: "var(--color-ink-muted)" }}>
                  {row.vehicle_name ?? "未记录车型"} · {row.customer_name ?? "未记录客户"}
                </p>
              </div>
              <button type="button" className="btn-ghost h-8 w-8 rounded-full p-0" onClick={onClose} aria-label="关闭">
                <X size={16} />
              </button>
            </header>

            <div className="flex-1 overflow-auto px-5 py-5 text-[13px]">
              {error ? (
                <div
                  className="mb-4 rounded-md px-3 py-2 text-[12px]"
                  style={{
                    backgroundColor: "var(--color-danger-wash)",
                    color: "var(--color-danger)",
                  }}
                >
                  {error}
                </div>
              ) : null}

              {step.key === "payment" ? (
                <PaymentPanel row={row} />
              ) : step.key === "profile" ? (
                <ProfilePanel
                  row={row}
                  form={profileForm}
                  canManage={canManageProfile}
                  isPending={profilePending}
                  uploadingSide={uploadingSide}
                  onChange={setProfileForm}
                  onUpload={handleUpload}
                  onSave={() => void handleSaveProfile()}
                />
              ) : step.key === "inspection_dispatch" ? (
                <InspectionDispatchPanel
                  row={row}
                  form={dispatchForm}
                  siteOptions={siteOptions}
                  inspectorOptions={inspectorOptions}
                  canManage={canManageInspection}
                  isPending={inspectionPending}
                  onChange={setDispatchForm}
                  onCreate={() => void handleCreateInspectionTask()}
                  onCancel={() =>
                    void runAction(
                      () => cancelInspectionMutation.mutateAsync(row.frame_number),
                      "验车预约已取消"
                    )
                  }
                />
              ) : step.key === "inspection_return" ? (
                <InspectionReturnPanel
                  row={row}
                  form={resultForm}
                  canManage={canManageInspection}
                  isPending={inspectionPending}
                  onChange={setResultForm}
                  onSubmit={() => void handleSubmitResult()}
                  onRevert={() =>
                    void runAction(
                      () => revertInspectionMutation.mutateAsync(row.frame_number),
                      row.inspection.latest_result === "failed" ? "已退回待送验" : "验车结果已撤销"
                    )
                  }
                />
              ) : step.key === "plate_selection" ? (
                <PlateSelectionPanel
              row={row}
              form={plateForm}
              siteOptions={siteOptions}
              canManage={canManageInspection}
              isPending={platePending}
                  onChange={setPlateForm}
                  onSaveSchedule={() => void handleSaveSchedule()}
                  onPickNumber={() =>
                    void runAction(
                      () => markNumberPickedMutation.mutateAsync(row.frame_number),
                      "已标记选号"
                    )
                  }
                  onRevertNumber={() =>
                    void runAction(
                      () => revertNumberPickedMutation.mutateAsync(row.frame_number),
                      "已退回待选号"
                    )
                  }
                  onRecordPlate={() => void handleRecordPlate()}
                  onRevertPlate={() =>
                    void runAction(
                      () => revertPlateMutation.mutateAsync(row.frame_number),
                      "已退回已选号"
                    )
                  }
                  onShipPlate={() =>
                    void runAction(
                      () => markPlateShippedMutation.mutateAsync(row.frame_number),
                      "已标记邮寄"
                    )
                  }
                  onRevertShipment={() =>
                    void runAction(
                      () => revertPlateShipmentMutation.mutateAsync(row.frame_number),
                      "已退回已上牌"
                    )
                  }
                />
              ) : (
                <CompletionPanel row={row} />
              )}
            </div>
          </>
        ) : null}
      </aside>
    </div>
  );
}

function PaymentPanel({ row }: { row: VehicleStatusRow }) {
  return (
    <PanelBlock title="付款详情" icon={<CreditCard size={16} />}>
      <InfoGrid
        items={[
          ["应收", formatMoney(row.payment.reference_amount)],
          ["已收", formatMoney(row.payment.received_amount)],
          ["未收", formatMoney(row.payment.unsettled_amount)],
          ["结清状态", row.payment.status],
          ["财务单号", row.payment.financial_record_no ?? "未生成"],
        ]}
      />
      <p className="mt-4 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
        付款节点只读，金额以出库单和财务记录为准。
      </p>
    </PanelBlock>
  );
}

function ProfilePanel({
  row,
  form,
  canManage,
  isPending,
  uploadingSide,
  onChange,
  onUpload,
  onSave,
}: {
  row: VehicleStatusRow;
  form: ProfileForm;
  canManage: boolean;
  isPending: boolean;
  uploadingSide: "front" | "back" | null;
  onChange: (next: ProfileForm | ((prev: ProfileForm) => ProfileForm)) => void;
  onUpload: (side: "front" | "back", event: ChangeEvent<HTMLInputElement>) => void;
  onSave: () => void;
}) {
  return (
    <div className="space-y-5">
      <PanelBlock title="车主资料" icon={<FileCheck2 size={16} />}>
        <InfoGrid
          items={[
            ["绑定档案", row.profile.owner_counterparty_id ? "已绑定" : "未绑定"],
            ["缺失字段", row.profile.missing_fields.length ? row.profile.missing_fields.join("、") : "无"],
          ]}
        />
      </PanelBlock>

      <PanelBlock title={row.profile.owner_counterparty_id ? "编辑车主档案" : "新建车主档案"} icon={<FileImage size={16} />}>
        <PermissionNotice allowed={canManage} label="需要往来对象维护权限" />
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="姓名">
            <input
              className="input-ink"
              value={form.name}
              disabled={!canManage}
              onChange={(event) => onChange((prev) => ({ ...prev, name: event.target.value }))}
            />
          </Field>
          <Field label="手机号">
            <input
              className="input-ink font-mono"
              value={form.phone}
              disabled={!canManage}
              onChange={(event) => onChange((prev) => ({ ...prev, phone: event.target.value }))}
            />
          </Field>
          <UploadField
            label="身份证正面"
            href={form.idCardFrontUrl}
            disabled={!canManage}
            pending={uploadingSide === "front"}
            onChange={(event) => onUpload("front", event)}
          />
          <UploadField
            label="身份证反面"
            href={form.idCardBackUrl}
            disabled={!canManage}
            pending={uploadingSide === "back"}
            onChange={(event) => onUpload("back", event)}
          />
        </div>
        <div className="mt-4 flex justify-end">
          <ActionButton disabled={!canManage || isPending} onClick={onSave}>
            {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            保存资料
          </ActionButton>
        </div>
      </PanelBlock>
    </div>
  );
}

function InspectionDispatchPanel({
  row,
  form,
  siteOptions,
  inspectorOptions,
  canManage,
  isPending,
  onChange,
  onCreate,
  onCancel,
}: {
  row: VehicleStatusRow;
  form: DispatchForm;
  siteOptions: Array<{ value: string; label: string }>;
  inspectorOptions: Array<{ value: string; label: string }>;
  canManage: boolean;
  isPending: boolean;
  onChange: (next: DispatchForm | ((prev: DispatchForm) => DispatchForm)) => void;
  onCreate: () => void;
  onCancel: () => void;
}) {
  const canCreate = row.inspection.needs_inspection && row.inspection.inspection_status === "pending";
  const canCancel =
    row.inspection.needs_inspection &&
    row.inspection.inspection_status === "scheduled" &&
    Boolean(row.inspection.current_task_id);

  return (
    <div className="space-y-5">
      <PanelBlock title="送验状态" icon={<Truck size={16} />}>
        <InfoGrid
          items={[
            ["流程", row.inspection.needs_inspection ? "需要验车" : "不需要验车"],
            ["当前状态", statusText(row.inspection.inspection_status)],
            ["任务单号", row.inspection.latest_task_no ?? "未创建"],
            ["预约时间", formatDateTime(row.inspection.scheduled_at)],
          ]}
        />
      </PanelBlock>

      <PanelBlock title="安排送验" icon={<CalendarClock size={16} />}>
        <PermissionNotice allowed={canManage} label="需要验车维护权限" />
        {canCreate ? (
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="检测场">
              <PortalDropdown
                value={form.siteId}
                onChange={(value) => onChange((prev) => ({ ...prev, siteId: value }))}
                options={siteOptions}
                placeholder="选择检测场"
                disabled={!canManage}
                className="h-9 rounded-md"
              />
            </Field>
            <Field label="检测人">
              <PortalDropdown
                value={form.inspectorId}
                onChange={(value) => onChange((prev) => ({ ...prev, inspectorId: value }))}
                options={inspectorOptions}
                placeholder="选择检测人"
                disabled={!canManage}
                className="h-9 rounded-md"
              />
            </Field>
            <Field label="预约时间">
              <input
                type="datetime-local"
                className="input-ink"
                value={form.scheduledLocal}
                disabled={!canManage}
                onChange={(event) =>
                  onChange((prev) => ({ ...prev, scheduledLocal: event.target.value }))
                }
              />
            </Field>
            <Field label="备注">
              <input
                className="input-ink"
                value={form.remark}
                disabled={!canManage}
                onChange={(event) => onChange((prev) => ({ ...prev, remark: event.target.value }))}
              />
            </Field>
            <div className="md:col-span-2 flex justify-end">
              <ActionButton disabled={!canManage || isPending} onClick={onCreate}>
                {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                创建验车任务
              </ActionButton>
            </div>
          </div>
        ) : (
          <MutedText>当前状态不能新建送验任务。</MutedText>
        )}
        {canCancel ? (
          <div className="mt-4 flex justify-end">
            <ActionButton variant="outline" disabled={!canManage || isPending} onClick={onCancel}>
              {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw size={14} />}
              取消本车预约
            </ActionButton>
          </div>
        ) : null}
      </PanelBlock>
    </div>
  );
}

function InspectionReturnPanel({
  row,
  form,
  canManage,
  isPending,
  onChange,
  onSubmit,
  onRevert,
}: {
  row: VehicleStatusRow;
  form: ResultForm;
  canManage: boolean;
  isPending: boolean;
  onChange: (next: ResultForm | ((prev: ResultForm) => ResultForm)) => void;
  onSubmit: () => void;
  onRevert: () => void;
}) {
  const canSubmit = row.inspection.needs_inspection && Boolean(row.inspection.current_task_id);
  const latestResult = row.inspection.latest_result;
  const canRevert =
    row.inspection.needs_inspection && (latestResult === "passed" || latestResult === "failed");
  const revertLabel = latestResult === "failed" ? "退回待送验" : "撤销验车通过";

  return (
    <div className="space-y-5">
      <PanelBlock title="验回状态" icon={<ClipboardCheck size={16} />}>
        <InfoGrid
          items={[
            ["当前状态", statusText(row.inspection.inspection_status)],
            ["最新结果", statusText(row.inspection.latest_result)],
            ["任务单号", row.inspection.latest_task_no ?? "未创建"],
            ["结果备注", row.inspection.latest_result_remark ?? "无"],
          ]}
        />
      </PanelBlock>

      <PanelBlock title="录入验回" icon={<FileCheck2 size={16} />}>
        <PermissionNotice allowed={canManage} label="需要验车维护权限" />
        {canSubmit ? (
          <div className="space-y-3">
            <Field label="结果">
              <PortalDropdown
                value={form.result}
                onChange={(value) =>
                  onChange((prev) => ({ ...prev, result: value as "passed" | "failed" }))
                }
                options={[
                  { value: "passed", label: "通过" },
                  { value: "failed", label: "未通过" },
                ]}
                disabled={!canManage}
                className="h-9 rounded-md"
              />
            </Field>
            <Field label="备注">
              <textarea
                className="input-ink min-h-20 py-2"
                value={form.remark}
                disabled={!canManage}
                onChange={(event) => onChange((prev) => ({ ...prev, remark: event.target.value }))}
              />
            </Field>
            <div className="flex justify-end">
              <ActionButton disabled={!canManage || isPending} onClick={onSubmit}>
                {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                保存验回
              </ActionButton>
            </div>
          </div>
        ) : (
          <MutedText>当前没有待录入结果的验车任务。</MutedText>
        )}

        {canRevert ? (
          <div className="mt-4 flex justify-end">
            <ActionButton variant="outline" disabled={!canManage || isPending} onClick={onRevert}>
              {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw size={14} />}
              {revertLabel}
            </ActionButton>
          </div>
        ) : null}
      </PanelBlock>
    </div>
  );
}

function PlateSelectionPanel({
  row,
  form,
  siteOptions,
  canManage,
  isPending,
  onChange,
  onSaveSchedule,
  onPickNumber,
  onRevertNumber,
  onRecordPlate,
  onRevertPlate,
  onShipPlate,
  onRevertShipment,
}: {
  row: VehicleStatusRow;
  form: PlateForm;
  siteOptions: Array<{ value: string; label: string }>;
  canManage: boolean;
  isPending: boolean;
  onChange: (next: PlateForm | ((prev: PlateForm) => PlateForm)) => void;
  onSaveSchedule: () => void;
  onPickNumber: () => void;
  onRevertNumber: () => void;
  onRecordPlate: () => void;
  onRevertPlate: () => void;
  onShipPlate: () => void;
  onRevertShipment: () => void;
}) {
  const plateReady =
    row.plate.needs_plate &&
    (!row.inspection.needs_inspection || row.inspection.inspection_status === "passed");
  const pending = row.plate.plate_status === "pending";
  const numbered = row.plate.plate_status === "numbered";
  const plated = row.plate.plate_status === "plated";
  const shipped = row.plate.plate_status === "shipped";
  const selectedSiteLabel =
    siteOptions.find((option) => option.value === row.plate.plate_selection_site_id)?.label ??
    (row.plate.plate_selection_site_id ? "已选择检测场" : "未选择");

  return (
    <div className="space-y-5">
      <PanelBlock title="选号状态" icon={<CalendarClock size={16} />}>
        <InfoGrid
          items={[
            ["流程", row.plate.needs_plate ? "需要代办上牌" : "不需要代办上牌"],
            ["上牌状态", statusText(row.plate.plate_status)],
            ["选号预约", formatDateTime(row.plate.plate_selection_scheduled_at)],
            ["检测场", selectedSiteLabel],
            ["号牌", row.plate.plate_number ?? "未录入"],
          ]}
        />
      </PanelBlock>

      <PanelBlock title="选号与上牌" icon={<Send size={16} />}>
        <PermissionNotice allowed={canManage} label="需要验车维护权限" />
        {!plateReady ? <MutedText>当前车辆还不能进入代办上牌流程。</MutedText> : null}
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="选号预约">
            <input
              type="datetime-local"
              className="input-ink"
              value={form.scheduledLocal}
              disabled={!canManage || !plateReady || !pending}
              onChange={(event) =>
                onChange((prev) => ({ ...prev, scheduledLocal: event.target.value }))
              }
            />
          </Field>
          <Field label="检测场">
            <PortalDropdown
              value={form.siteId}
              onChange={(value) => onChange((prev) => ({ ...prev, siteId: value }))}
              options={siteOptions}
              placeholder="选择检测场"
              disabled={!canManage || !plateReady || !pending}
              className="h-9 rounded-md"
            />
          </Field>
          <Field label="号牌">
            <input
              className="input-ink font-mono"
              value={form.plateNumber}
              disabled={!canManage || !plateReady || !(pending || numbered)}
              onChange={(event) => onChange((prev) => ({ ...prev, plateNumber: event.target.value }))}
            />
          </Field>
        </div>

        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <ActionButton
            variant="outline"
            disabled={!canManage || !plateReady || !pending || isPending}
            onClick={onSaveSchedule}
          >
            保存/清除预约
          </ActionButton>
          <ActionButton disabled={!canManage || !plateReady || !pending || isPending} onClick={onPickNumber}>
            标记已选号
          </ActionButton>
          <ActionButton
            variant="outline"
            disabled={!canManage || !plateReady || !numbered || isPending}
            onClick={onRevertNumber}
          >
            <RotateCcw size={14} />
            退回待选号
          </ActionButton>
          <ActionButton
            disabled={!canManage || !plateReady || !(pending || numbered) || isPending}
            onClick={onRecordPlate}
          >
            录入号牌
          </ActionButton>
          <ActionButton
            variant="outline"
            disabled={!canManage || !plateReady || !plated || isPending}
            onClick={onRevertPlate}
          >
            <RotateCcw size={14} />
            退回已选号
          </ActionButton>
          <ActionButton disabled={!canManage || !plateReady || !plated || isPending} onClick={onShipPlate}>
            标记已邮寄
          </ActionButton>
          <ActionButton
            variant="outline"
            disabled={!canManage || !plateReady || !shipped || isPending}
            onClick={onRevertShipment}
          >
            <RotateCcw size={14} />
            退回已上牌
          </ActionButton>
        </div>
      </PanelBlock>
    </div>
  );
}

function CompletionPanel({ row }: { row: VehicleStatusRow }) {
  return (
    <PanelBlock title="完成条件" icon={<ClipboardCheck size={16} />}>
      {row.completion.blocking_reasons.length ? (
        <ul className="space-y-2">
          {row.completion.blocking_reasons.map((reason) => (
            <li
              key={reason}
              className="rounded-md px-3 py-2"
              style={{
                backgroundColor: "var(--color-surface-muted)",
                color: "var(--color-ink-muted)",
              }}
            >
              {reason}
            </li>
          ))}
        </ul>
      ) : (
        <p style={{ color: "var(--color-success)" }}>所有必需节点已完成。</p>
      )}
    </PanelBlock>
  );
}

function PanelBlock({
  title,
  icon,
  children,
}: {
  title: string;
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="space-y-3">
      <h3 className="flex items-center gap-2 text-[14px] font-semibold">
        <span style={{ color: "var(--color-ink-muted)" }}>{icon}</span>
        {title}
      </h3>
      {children}
    </section>
  );
}

function InfoGrid({ items }: { items: Array<[string, ReactNode]> }) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {items.map(([label, value]) => (
        <div
          key={label}
          className="rounded-md px-3 py-2"
          style={{ backgroundColor: "var(--color-surface-muted)" }}
        >
          <p className="label-caps">{label}</p>
          <p className="mt-1 break-words">{value}</p>
        </div>
      ))}
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}

function UploadField({
  label,
  href,
  disabled,
  pending,
  onChange,
}: {
  label: string;
  href: string;
  disabled: boolean;
  pending: boolean;
  onChange: (event: ChangeEvent<HTMLInputElement>) => void;
}) {
  const safeHref = safeExternalHref(href);
  return (
    <Field label={label}>
      <div className="flex min-h-9 flex-wrap items-center gap-2">
        {safeHref ? (
          <a
            href={safeHref}
            target="_blank"
            rel="noreferrer"
            className="text-[12px] underline"
            style={{ color: "var(--color-ink-muted)" }}
          >
            查看
          </a>
        ) : (
          <span className="text-[12px]" style={{ color: "var(--color-ink-subtle)" }}>
            未上传
          </span>
        )}
        <label className="btn-outline cursor-pointer px-2 py-1 text-[12px] aria-disabled:opacity-50">
          {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
          上传
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            disabled={disabled || pending}
            onChange={onChange}
          />
        </label>
      </div>
    </Field>
  );
}

function PermissionNotice({ allowed, label }: { allowed: boolean; label: string }) {
  if (allowed) return null;
  return (
    <p
      className="rounded-md px-3 py-2 text-[12px]"
      style={{ backgroundColor: "var(--color-warning-wash)", color: "var(--color-warning)" }}
    >
      {label}，当前仅可查看。
    </p>
  );
}

function MutedText({ children }: { children: ReactNode }) {
  return (
    <p className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
      {children}
    </p>
  );
}

function ActionButton({
  children,
  disabled,
  variant = "primary",
  onClick,
}: {
  children: ReactNode;
  disabled?: boolean;
  variant?: "primary" | "outline";
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={`${variant === "outline" ? "btn-outline" : "btn-ink"} h-8 px-3 text-[12px]`}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
