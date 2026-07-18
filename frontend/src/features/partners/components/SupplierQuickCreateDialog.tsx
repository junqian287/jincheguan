"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Loader2, X } from "lucide-react";
import { useCreateCounterparty } from "@/features/partners/hooks/useCounterparties";
import type {
  Counterparty,
  CounterpartyPayload,
  CounterpartyRole,
  CounterpartySubjectType,
} from "@/features/partners/types/counterparty";

interface SupplierQuickCreateDialogProps {
  open: boolean;
  initialName?: string;
  onClose: () => void;
  onCreated: (supplierName: string, counterparty?: Counterparty) => void;
}

interface CounterpartyQuickCreateDialogProps {
  open: boolean;
  role: CounterpartyRole;
  initialName?: string;
  onClose: () => void;
  onCreated: (counterpartyName: string, counterparty?: Counterparty) => void;
}

interface CounterpartyQuickCreateConfig {
  eyebrow: string;
  title: string;
  closeLabel: string;
  nameLabel: string;
  namePlaceholder: string;
  subjectType: CounterpartySubjectType;
  nameRequiredMessage: string;
  errorMessage: string;
  remarkPlaceholder: string;
}

interface CounterpartyQuickCreateForm {
  name: string;
  contact_name: string;
  phone: string;
  address: string;
  remark: string;
}

const EMPTY_FORM: CounterpartyQuickCreateForm = {
  name: "",
  contact_name: "",
  phone: "",
  address: "",
  remark: "",
};

const QUICK_CREATE_CONFIG: Record<CounterpartyRole, CounterpartyQuickCreateConfig> = {
  供应商: {
    eyebrow: "供应商",
    title: "新增供货商",
    closeLabel: "关闭新增供货商",
    nameLabel: "供应商名称",
    namePlaceholder: "公司 / 单位名称",
    subjectType: "企业",
    nameRequiredMessage: "请填写供应商名称",
    errorMessage: "供应商创建失败",
    remarkPlaceholder: "合作条款 / 结算方式",
  },
  客户: {
    eyebrow: "客户",
    title: "新增客户",
    closeLabel: "关闭新增客户",
    nameLabel: "姓名",
    namePlaceholder: "请输入姓名",
    subjectType: "个人",
    nameRequiredMessage: "请填写姓名",
    errorMessage: "客户创建失败",
    remarkPlaceholder: "客户偏好 / 结算备注",
  },
  经销商: {
    eyebrow: "经销商",
    title: "新增经销商",
    closeLabel: "关闭新增经销商",
    nameLabel: "经销商名称",
    namePlaceholder: "经销商 / 单位名称",
    subjectType: "企业",
    nameRequiredMessage: "请填写经销商名称",
    errorMessage: "经销商创建失败",
    remarkPlaceholder: "合作条款 / 结算方式",
  },
  检测人: {
    eyebrow: "检测人",
    title: "新增检测代办人",
    closeLabel: "关闭",
    nameLabel: "姓名 / 简称",
    namePlaceholder: "代办人称呼",
    subjectType: "个人",
    nameRequiredMessage: "请填写名称",
    errorMessage: "创建失败",
    remarkPlaceholder: "联系方式备注",
  },
  检测场: {
    eyebrow: "检测场",
    title: "新增检测场",
    closeLabel: "关闭",
    nameLabel: "检测场名称",
    namePlaceholder: "检测场全称",
    subjectType: "企业",
    nameRequiredMessage: "请填写检测场名称",
    errorMessage: "创建失败",
    remarkPlaceholder: "地址 / 电话备注",
  },
};

export function CounterpartyQuickCreateDialog({
  open,
  role,
  initialName,
  onClose,
  onCreated,
}: CounterpartyQuickCreateDialogProps) {
  const config = QUICK_CREATE_CONFIG[role];
  const [form, setForm] = useState<CounterpartyQuickCreateForm>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const createMutation = useCreateCounterparty();
  const showContactName = role !== "客户";

  useEffect(() => {
    if (!open) return;
    setForm({ ...EMPTY_FORM, name: initialName?.trim() ?? "" });
    setFormError(null);
  }, [initialName, open]);

  if (!open) return null;

  function updateForm<K extends keyof CounterpartyQuickCreateForm>(
    key: K,
    value: CounterpartyQuickCreateForm[K]
  ) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit() {
    const name = form.name.trim();
    if (!name) {
      setFormError(config.nameRequiredMessage);
      return;
    }

    const payload: CounterpartyPayload = {
      subject_type: config.subjectType,
      name,
      roles: [role],
      contact_name: showContactName ? form.contact_name.trim() || undefined : undefined,
      phone: form.phone.trim() || undefined,
      address: form.address.trim() || undefined,
      remark: form.remark.trim() || undefined,
      status: "启用",
    };

    setFormError(null);
    try {
      const supplier = await createMutation.mutateAsync(payload);
      onCreated(supplier.name, supplier);
      onClose();
    } catch (error) {
      setFormError(error instanceof Error ? error.message : config.errorMessage);
    }
  }

  return (
    <div className="fixed inset-0 z-[140] overflow-y-auto px-4 py-6 animate-fade-in">
      <div
        className="absolute inset-0 backdrop-blur-sm"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={onClose}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <div
          className="card-editorial flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-center justify-between gap-4 px-6 py-5"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div>
              <p className="label-caps mb-1">{config.eyebrow}</p>
              <h3 className="text-[19px] font-medium tracking-tight">{config.title}</h3>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="btn-ghost h-8 w-8 rounded-full p-0"
              aria-label={config.closeLabel}
            >
              <X size={16} />
            </button>
          </div>

          <div className="overflow-auto px-6 py-5">
            <div className="grid gap-4 md:grid-cols-2">
              <QuickCreateField label={config.nameLabel} className="md:col-span-2">
                <input
                  value={form.name}
                  onChange={(event) => updateForm("name", event.target.value)}
                  onKeyDown={(event) => event.key === "Enter" && void handleSubmit()}
                  placeholder={config.namePlaceholder}
                  className="input-ink"
                  autoFocus
                />
              </QuickCreateField>
              {showContactName ? (
                <QuickCreateField label="联系人">
                  <input
                    value={form.contact_name}
                    onChange={(event) => updateForm("contact_name", event.target.value)}
                    className="input-ink"
                  />
                </QuickCreateField>
              ) : null}
              <QuickCreateField label="电话">
                <input
                  value={form.phone}
                  onChange={(event) => updateForm("phone", event.target.value)}
                  placeholder="选填"
                  className="input-ink font-mono"
                />
              </QuickCreateField>
              <QuickCreateField label="地址" className="md:col-span-2">
                <input
                  value={form.address}
                  onChange={(event) => updateForm("address", event.target.value)}
                  className="input-ink"
                />
              </QuickCreateField>
              <QuickCreateField label="备注" className="md:col-span-2">
                <textarea
                  value={form.remark}
                  onChange={(event) => updateForm("remark", event.target.value)}
                  placeholder={config.remarkPlaceholder}
                  className="input-ink min-h-24 py-2.5 leading-relaxed"
                  style={{ height: "auto" }}
                />
              </QuickCreateField>
            </div>
          </div>

          {formError ? (
            <div
              className="px-6 py-3 text-[12px]"
              style={{
                color: "var(--color-danger)",
                borderTop: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-danger-wash)",
              }}
            >
              {formError}
            </div>
          ) : null}

          <div
            className="flex justify-end gap-2 px-6 py-4"
            style={{ borderTop: "1px solid var(--color-hairline)" }}
          >
            <button type="button" onClick={onClose} className="btn-outline">
              取消
            </button>
            <button
              type="button"
              onClick={() => void handleSubmit()}
              disabled={createMutation.isPending}
              className="btn-ink disabled:opacity-60"
            >
              {createMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
              保存并选中
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function SupplierQuickCreateDialog(props: SupplierQuickCreateDialogProps) {
  return <CounterpartyQuickCreateDialog {...props} role="供应商" />;
}

function QuickCreateField({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="label-caps">{label}</span>
      {children}
    </label>
  );
}
