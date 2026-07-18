"use client";

import { Copy, Edit3, Loader2, Phone, Plus, Search, Users, X } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import {
  type Counterparty,
  type CounterpartyFilters,
  type CounterpartyPayload,
  type CounterpartyRole,
  type CounterpartyStatus,
  type CounterpartySubjectType,
  useCounterparties,
  useCreateCounterparty,
  useUpdateCounterparty,
} from "@/features/partners";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";
import { cn } from "@/shared/lib/utils";

const ROLE_OPTIONS: CounterpartyRole[] = ["客户", "供应商", "经销商", "检测人", "检测场"];
const STATUS_OPTIONS: Array<"全部" | CounterpartyStatus> = ["全部", "启用", "停用"];

const EMPTY_FORM: CounterpartyPayload = {
  subject_type: "个人",
  name: "",
  roles: [],
  contact_name: "",
  phone: "",
  address: "",
  id_card_number: "",
  remark: "",
  status: "启用",
};

function isCounterpartyRole(value: string): value is CounterpartyRole {
  return ROLE_OPTIONS.includes(value as CounterpartyRole);
}

function buildFormFromItem(item: Counterparty): CounterpartyPayload {
  return {
    subject_type: item.subject_type,
    name: item.name,
    roles: item.roles,
    contact_name: item.contact_name ?? "",
    phone: item.phone ?? "",
    address: item.address ?? "",
    id_card_number: item.id_card_number ?? "",
    id_card_front_key: item.id_card_front_key ?? undefined,
    id_card_front_url: item.id_card_front_url ?? undefined,
    id_card_back_key: item.id_card_back_key ?? undefined,
    id_card_back_url: item.id_card_back_url ?? undefined,
    remark: item.remark ?? "",
    status: item.status,
  };
}

export function MobileCounterpartiesPage() {
  const { user } = useAuth();
  const canManageCounterparties = hasPermission(user, "counterparties.manage");
  const [role, setRole] = useState<"全部" | CounterpartyRole>("全部");
  const [status, setStatus] = useState<"全部" | CounterpartyStatus>("全部");
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Counterparty | null>(null);
  const [form, setForm] = useState<CounterpartyPayload>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const counterpartyFilters = useMemo<Partial<CounterpartyFilters>>(
    () => ({
      role,
      status,
      search,
      limit: 80,
    }),
    [role, search, status]
  );

  const counterpartiesQuery = useCounterparties(counterpartyFilters, canManageCounterparties);
  const createMutation = useCreateCounterparty();
  const updateMutation = useUpdateCounterparty();
  const rows = useMemo(
    () => counterpartiesQuery.data?.items ?? [],
    [counterpartiesQuery.data?.items]
  );
  const isSaving = createMutation.isPending || updateMutation.isPending;

  function applySearch() {
    setSearch(searchDraft.trim());
  }

  function resetFilters() {
    setRole("全部");
    setStatus("全部");
    setSearch("");
    setSearchDraft("");
  }

  function openCreate() {
    setEditingItem(null);
    setForm({
      ...EMPTY_FORM,
      roles: isCounterpartyRole(role) ? [role] : [],
    });
    setFormError(null);
    setFormOpen(true);
  }

  function openEdit(item: Counterparty) {
    setEditingItem(item);
    setForm(buildFormFromItem(item));
    setFormError(null);
    setFormOpen(true);
  }

  function closeForm() {
    setFormOpen(false);
    setEditingItem(null);
    setFormError(null);
  }

  function updateForm<K extends keyof CounterpartyPayload>(key: K, value: CounterpartyPayload[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function toggleRole(value: CounterpartyRole) {
    setForm((current) => ({
      ...current,
      roles: current.roles.includes(value)
        ? current.roles.filter((item) => item !== value)
        : [...current.roles, value],
    }));
  }

  async function submitForm() {
    const name = form.name.trim();
    if (!name) {
      setFormError(form.subject_type === "个人" ? "请填写姓名" : "请填写单位名称");
      return;
    }
    if (form.roles.length === 0) {
      setFormError("请至少选择一个往来角色");
      return;
    }

    const payload: CounterpartyPayload = {
      subject_type: form.subject_type,
      name,
      roles: form.roles,
      contact_name: form.contact_name?.trim() || undefined,
      phone: form.phone?.trim() || undefined,
      address: form.address?.trim() || undefined,
      id_card_number: form.id_card_number?.trim() || undefined,
      remark: form.remark?.trim() || undefined,
      status: form.status,
    };

    try {
      if (editingItem) {
        await updateMutation.mutateAsync({ id: editingItem.id, payload });
      } else {
        await createMutation.mutateAsync(payload);
      }
      closeForm();
    } catch {
      // Mutation hooks already show the backend error toast.
    }
  }

  async function copyPhone(phone: string) {
    if (!navigator.clipboard) {
      toast.error("当前浏览器不支持复制");
      return;
    }
    await navigator.clipboard.writeText(phone);
    toast.success("电话已复制");
  }

  if (!canManageCounterparties) {
    return (
      <div className="flex min-h-[62dvh] items-center justify-center">
        <Notice
          title="暂无往来对象权限"
          text="请联系管理员开通往来对象权限后再使用手机端客户/供应商资料。"
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-start justify-between gap-3 px-1">
        <div>
          <h1 className="text-[20px] font-semibold text-[#111827]">往来对象</h1>
          <div className="mt-1 text-[12px] text-[#64748b]">客户、供应商、经销商和上牌相关联系人</div>
        </div>
        <button
          type="button"
          onClick={openCreate}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-[12px] font-medium text-white"
        >
          <Plus size={14} />
          新增
        </button>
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
            placeholder="搜索名称、联系人、电话"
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
            onClick={resetFilters}
            className="h-10 rounded-xl border border-[#e5e7eb] px-3 text-[13px] font-medium text-[#475569]"
          >
            重置
          </button>
        </div>

        <MobileSelect
          label="角色"
          value={role}
          onChange={(value) => setRole(value as "全部" | CounterpartyRole)}
          options={["全部", ...ROLE_OPTIONS].map((item) => ({ value: item, label: item }))}
        />
        <div className="grid grid-cols-3 gap-2">
          {STATUS_OPTIONS.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setStatus(item)}
              className={cn(
                "h-9 rounded-xl border text-[13px] font-medium",
                status === item ? "border-[#111827] bg-[#111827] text-white" : "border-[#e5e7eb] bg-white text-[#475569]"
              )}
            >
              {item === "全部" ? "全部状态" : item}
            </button>
          ))}
        </div>
      </section>

      {formOpen ? (
        <CounterpartyForm
          editing={Boolean(editingItem)}
          form={form}
          error={formError}
          saving={isSaving}
          onChange={updateForm}
          onToggleRole={toggleRole}
          onCancel={closeForm}
          onSubmit={submitForm}
        />
      ) : null}

      <section className="space-y-2">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-[16px] font-semibold text-[#111827]">资料列表</h2>
          <span className="text-[12px] text-[#64748b]">{counterpartiesQuery.isFetching ? "同步中" : `${rows.length} 条`}</span>
        </div>
        {counterpartiesQuery.isLoading ? (
          <LoadingState />
        ) : rows.length === 0 ? (
          <EmptyState text="暂无往来对象" />
        ) : (
          rows.map((item) => (
            <CounterpartyCard
              key={item.id}
              item={item}
              onEdit={() => openEdit(item)}
              onCopyPhone={copyPhone}
            />
          ))
        )}
      </section>
    </div>
  );
}

function CounterpartyForm({
  editing,
  form,
  error,
  saving,
  onChange,
  onToggleRole,
  onCancel,
  onSubmit,
}: {
  editing: boolean;
  form: CounterpartyPayload;
  error: string | null;
  saving: boolean;
  onChange: <K extends keyof CounterpartyPayload>(key: K, value: CounterpartyPayload[K]) => void;
  onToggleRole: (role: CounterpartyRole) => void;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <section className="space-y-3 rounded-xl border border-[#cbd5e1] bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <h2 className="text-[16px] font-semibold text-[#111827]">{editing ? "编辑资料" : "新增资料"}</h2>
        <button type="button" onClick={onCancel} className="rounded-lg p-2 text-[#64748b]">
          <X size={17} />
        </button>
      </div>

      <div className="grid grid-cols-2 rounded-xl border border-[#e5e7eb] bg-[#f8fafc] p-1">
        {(["个人", "企业"] as CounterpartySubjectType[]).map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => onChange("subject_type", item)}
            className={cn(
              "h-9 rounded-lg text-[13px] font-medium",
              form.subject_type === item ? "bg-[#111827] text-white" : "text-[#475569]"
            )}
          >
            {item}
          </button>
        ))}
      </div>

      <MobileInput
        label={form.subject_type === "个人" ? "姓名" : "单位名称"}
        value={form.name}
        onChange={(value) => onChange("name", value)}
        placeholder={form.subject_type === "个人" ? "填写客户姓名" : "填写单位名称"}
      />

      <div className="space-y-2">
        <div className="text-[12px] font-medium text-[#475569]">角色</div>
        <div className="flex flex-wrap gap-2">
          {ROLE_OPTIONS.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => onToggleRole(item)}
              className={cn(
                "rounded-full border px-3 py-1.5 text-[12px] font-medium",
                form.roles.includes(item)
                  ? "border-[#111827] bg-[#111827] text-white"
                  : "border-[#e5e7eb] bg-white text-[#475569]"
              )}
            >
              {item}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <MobileInput
          label="联系人"
          value={form.contact_name ?? ""}
          onChange={(value) => onChange("contact_name", value)}
          placeholder="联系人"
        />
        <MobileInput
          label="电话"
          value={form.phone ?? ""}
          onChange={(value) => onChange("phone", value)}
          placeholder="手机号"
          inputMode="tel"
        />
      </div>

      <MobileInput
        label="地址"
        value={form.address ?? ""}
        onChange={(value) => onChange("address", value)}
        placeholder="门店/收货/上牌地址"
      />
      <MobileInput
        label="身份证号"
        value={form.id_card_number ?? ""}
        onChange={(value) => onChange("id_card_number", value)}
        placeholder="用于上牌资料，可不填"
      />

      <MobileSelect
        label="状态"
        value={form.status}
        onChange={(value) => onChange("status", value as CounterpartyStatus)}
        options={["启用", "停用"].map((item) => ({ value: item, label: item }))}
      />

      <label className="block space-y-1">
        <span className="text-[12px] font-medium text-[#475569]">备注</span>
        <textarea
          value={form.remark ?? ""}
          onChange={(event) => onChange("remark", event.target.value)}
          className="min-h-[72px] w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 py-2 text-[13px] outline-none focus:border-[#111827]"
          placeholder="可记录合作方式、开票、收货偏好等"
        />
      </label>

      {error ? <div className="rounded-lg bg-[#fef2f2] px-3 py-2 text-[12px] text-[#b91c1c]">{error}</div> : null}

      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={onCancel}
          className="h-10 rounded-xl border border-[#e5e7eb] text-[13px] font-medium text-[#475569]"
        >
          取消
        </button>
        <button
          type="button"
          onClick={onSubmit}
          disabled={saving}
          className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-[#111827] text-[13px] font-medium text-white disabled:opacity-60"
        >
          {saving ? <Loader2 size={15} className="animate-spin" /> : null}
          保存
        </button>
      </div>
    </section>
  );
}

function CounterpartyCard({
  item,
  onEdit,
  onCopyPhone,
}: {
  item: Counterparty;
  onEdit: () => void;
  onCopyPhone: (phone: string) => void;
}) {
  return (
    <article className="rounded-xl border border-[#e5e7eb] bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate text-[15px] font-semibold text-[#111827]">{item.name}</div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            <Pill label={item.subject_type} tone="neutral" />
            {item.roles.map((role) => (
              <Pill key={role} label={role} tone={role === "客户" ? "success" : "neutral"} />
            ))}
            <Pill label={item.status} tone={item.status === "启用" ? "success" : "danger"} />
          </div>
        </div>
        <button
          type="button"
          onClick={onEdit}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#e5e7eb] text-[#475569]"
          aria-label={`编辑 ${item.name}`}
        >
          <Edit3 size={15} />
        </button>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <Info label="联系人" value={item.contact_name || "未填写"} />
        <Info label="电话" value={item.phone || "未填写"} />
        <Info label="身份证" value={item.id_card_number || "未填写"} />
        <Info label="更新时间" value={formatDate(item.updated_at)} />
      </div>

      {item.address ? <div className="mt-3 text-[12px] text-[#64748b]">地址：{item.address}</div> : null}
      {item.remark ? <div className="mt-2 text-[12px] text-[#64748b]">备注：{item.remark}</div> : null}

      {item.phone ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <a
            href={`tel:${item.phone}`}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-[#111827] text-[13px] font-medium text-white"
          >
            <Phone size={14} />
            拨号
          </a>
          <button
            type="button"
            onClick={() => onCopyPhone(item.phone as string)}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl border border-[#e5e7eb] text-[13px] font-medium text-[#475569]"
          >
            <Copy size={14} />
            复制电话
          </button>
        </div>
      ) : null}
    </article>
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

function MobileInput({
  label,
  value,
  onChange,
  placeholder,
  inputMode,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  inputMode?: React.HTMLAttributes<HTMLInputElement>["inputMode"];
}) {
  return (
    <label className="block space-y-1">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        inputMode={inputMode}
        className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
        placeholder={placeholder}
      />
    </label>
  );
}

function MobileSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-[12px] font-medium text-[#475569]">{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 w-full rounded-xl border border-[#e5e7eb] bg-[#f8fafc] px-3 text-[13px] outline-none focus:border-[#111827]"
      >
        {options.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function Pill({ label, tone }: { label: string; tone: "neutral" | "success" | "danger" }) {
  return (
    <span
      className={cn(
        "rounded-full px-2 py-1 text-[11px] font-medium",
        tone === "neutral" && "bg-[#f1f5f9] text-[#475569]",
        tone === "success" && "bg-[#dcfce7] text-[#166534]",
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
      正在同步往来对象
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

function Notice({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-xl border border-[#e5e7eb] bg-white p-4 text-center">
      <Users size={24} className="mx-auto text-[#64748b]" />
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
