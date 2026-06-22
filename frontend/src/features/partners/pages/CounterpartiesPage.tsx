"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Clock3,
  Loader2,
  Plus,
  Search,
  Trash2,
  TrendingDown,
  TrendingUp,
  Users,
  Wallet,
  X,
} from "lucide-react";
import {
  type Counterparty,
  type CounterpartyFilters,
  type CounterpartyPayload,
  type CounterpartyRole,
  type CounterpartyStatus,
  type CounterpartySubjectType,
  useCounterparties,
  useCreateCounterparty,
  useDeleteCounterparty,
  useUpdateCounterparty,
} from "@/features/partners";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { useFinancialStatement } from "@/features/finance";
import { PortalDropdown } from "@/shared/ui";
import { safeExternalHref } from "@/shared/lib/safe-url";
import { cn, formatPrice } from "@/shared/lib/utils";
import { uploadAttachment } from "@/shared/storage/api/upload";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

const PAGE_SIZE = 12;
const ROLE_OPTIONS: CounterpartyRole[] = ["客户", "供应商", "经销商", "检测人", "检测场"];
const SUBJECT_TYPE_OPTIONS: CounterpartySubjectType[] = ["个人", "企业"];

const DEFAULT_FILTERS: CounterpartyFilters = {
  role: "全部",
  status: "全部",
  search: "",
};

const EMPTY_FORM: CounterpartyPayload = {
  subject_type: "企业",
  name: "",
  roles: [],
  contact_name: "",
  phone: "",
  address: "",
  id_card_number: "",
  id_card_front_key: undefined,
  id_card_front_url: undefined,
  id_card_back_key: undefined,
  id_card_back_url: undefined,
  remark: "",
  status: "启用",
};

export default function CounterpartiesPage() {
  const [filters, setFilters] = usePersistentPageState<CounterpartyFilters>(
    "counterparties.filters",
    DEFAULT_FILTERS
  );
  const [searchInput, setSearchInput] = usePersistentPageState("counterparties.searchInput", "");
  const [page, setPage] = usePersistentPageState("counterparties.page", 0);
  const [editingItem, setEditingItem] = useState<Counterparty | null>(null);
  const [statementItem, setStatementItem] = useState<Counterparty | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [form, setForm] = useState<CounterpartyPayload>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const { data, isLoading } = useCounterparties(filters);
  const createMutation = useCreateCounterparty();
  const updateMutation = useUpdateCounterparty();
  const deleteMutation = useDeleteCounterparty();

  const rows = useMemo(() => data?.items ?? [], [data]);
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const pagedRows = rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const assistantContextCounterparty = dialogOpen ? editingItem : statementItem;

  const roleStats = useMemo(
    () => ({
      total: rows.length,
      customers: rows.filter((item) => item.roles.includes("客户")).length,
      suppliers: rows.filter((item) => item.roles.includes("供应商")).length,
      dealers: rows.filter((item) => item.roles.includes("经销商")).length,
    }),
    [rows]
  );

  useEffect(() => {
    if (!assistantContextCounterparty) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "counterparty",
      resource_id: assistantContextCounterparty.id,
      filters: {
        counterparty_id: assistantContextCounterparty.id,
        counterparty_name: assistantContextCounterparty.name,
        name: assistantContextCounterparty.name,
        roles: assistantContextCounterparty.roles,
        subject_type: assistantContextCounterparty.subject_type,
        status: assistantContextCounterparty.status,
      },
    });
  }, [assistantContextCounterparty]);

  function updateFilters(partial: Partial<CounterpartyFilters>) {
    setFilters((prev) => ({ ...prev, ...partial }));
    setPage(0);
  }

  function handleSearch() {
    updateFilters({ search: searchInput.trim() });
  }

  function handleReset() {
    setSearchInput("");
    setFilters(DEFAULT_FILTERS);
    setPage(0);
  }

  function handleOpenCreate() {
    setEditingItem(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setDialogOpen(true);
  }

  function handleOpenEdit(item: Counterparty) {
    setEditingItem(item);
    setForm({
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
    });
    setFormError(null);
    setDialogOpen(true);
  }

  async function handleSubmit() {
    const name = form.name.trim();
    if (!name) {
      setFormError(form.subject_type === "个人" ? "请填写姓名" : "请填写单位名称");
      return;
    }
    if (form.roles.length === 0) {
      setFormError("请至少选择一个角色");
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
      id_card_front_key: form.id_card_front_key,
      id_card_front_url: form.id_card_front_url,
      id_card_back_key: form.id_card_back_key,
      id_card_back_url: form.id_card_back_url,
      remark: form.remark?.trim() || undefined,
      status: form.status,
    };

    setFormError(null);
    if (editingItem) {
      await updateMutation.mutateAsync({ id: editingItem.id, payload });
    } else {
      await createMutation.mutateAsync(payload);
    }
    setDialogOpen(false);
  }

  async function handleDelete(item: Counterparty) {
    if (!window.confirm(`确认删除往来对象"${item.name}"吗？`)) return;
    await deleteMutation.mutateAsync(item.id);
  }

  function toggleRole(role: CounterpartyRole) {
    setForm((prev) => ({
      ...prev,
      roles: prev.roles.includes(role)
        ? prev.roles.filter((item) => item !== role)
        : [...prev.roles, role],
    }));
  }

  const idCardFrontHref = safeExternalHref(form.id_card_front_url);
  const idCardBackHref = safeExternalHref(form.id_card_back_url);

  return (
    <div className="flex h-full flex-col" style={{ backgroundColor: "var(--color-canvas)" }}>
      {/* Editorial header ---------------------------------------------- */}
      <header
        className="flex flex-col gap-4 px-6 pt-8 pb-6 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        style={{ borderBottom: "1px solid var(--color-hairline)" }}
      >
        <div>
          <h1 className="text-4xl tracking-tight">往来对象</h1>
        </div>
        <button onClick={handleOpenCreate} className="btn-ink whitespace-nowrap">
          <Plus size={14} />
          新增往来对象
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          {/* Stat strip ---------------------------------------------- */}
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="往来对象总数" value={roleStats.total} tone="ink" />
            <StatCard label="客户数量" value={roleStats.customers} tone="muted" />
            <StatCard label="供应商数量" value={roleStats.suppliers} tone="muted" />
            <StatCard label="经销商数量" value={roleStats.dealers} tone="muted" />
          </section>

          {/* Filter bar ---------------------------------------------- */}
          <section className="card-flat p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="角色">
                <PortalDropdown
                  value={filters.role}
                  onChange={(value) => updateFilters({ role: value })}
                  options={["全部", ...ROLE_OPTIONS].map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "启用", "停用"].map((item) => ({ value: item, label: item }))}
                  className="h-9 rounded-md"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2"
                    style={{ color: "var(--color-ink-subtle)" }}
                  />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="名称 / 联系人 / 电话"
                    className="input-ink w-64 pr-8"
                  />
                </div>
              </FilterField>
              <div className="ml-auto flex items-center gap-2 pt-5">
                <button onClick={handleReset} className="btn-outline">
                  重置
                </button>
                <button onClick={handleSearch} className="btn-ink">
                  <Search size={13} />
                  搜索
                </button>
              </div>
            </div>
          </section>

          {/* Table --------------------------------------------------- */}
          <section className="card-flat overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                    <TH>对象名称</TH>
                    <TH>主体</TH>
                    <TH>角色</TH>
                    <TH>联系人</TH>
                    <TH>电话</TH>
                    <TH>地址</TH>
                    <TH>状态</TH>
                    <TH>备注</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-20 text-center">
                        <Loader2
                          size={18}
                          className="mx-auto animate-spin"
                          style={{ color: "var(--color-ink-subtle)" }}
                        />
                      </td>
                    </tr>
                  ) : pagedRows.length === 0 ? (
                    <tr>
                      <td
                        colSpan={9}
                        className="px-4 py-20 text-center text-[13px]"
                        style={{ color: "var(--color-ink-subtle)" }}
                      >
                        暂无往来对象
                      </td>
                    </tr>
                  ) : (
                    pagedRows.map((item) => (
                      <tr
                        key={item.id}
                        onClick={() => setStatementItem(item)}
                        className="cursor-pointer transition-colors"
                        style={{
                          borderTop: "1px solid var(--color-hairline)",
                        }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.backgroundColor = "";
                        }}
                      >
                        <TD>
                          <span style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                            {item.name}
                          </span>
                        </TD>
                        <TD>
                          <span className="pill">{item.subject_type}</span>
                        </TD>
                        <TD>
                          <div className="flex flex-wrap gap-1.5">
                            {item.roles.map((role) => (
                              <span key={role} className="pill pill-accent">
                                {role}
                              </span>
                            ))}
                          </div>
                        </TD>
                        <TD muted>{item.contact_name || "—"}</TD>
                        <TD muted mono>
                          {item.phone || "—"}
                        </TD>
                        <TD muted>
                          <span className="line-clamp-1">{item.address || "—"}</span>
                        </TD>
                        <TD>
                          <span
                            className={item.status === "启用" ? "pill pill-success" : "pill"}
                          >
                            <span className="dot" />
                            {item.status}
                          </span>
                        </TD>
                        <TD muted>
                          <span className="line-clamp-1">{item.remark || "—"}</span>
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-2">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleOpenEdit(item);
                              }}
                              className="btn-ghost h-7 px-2 text-[12px]"
                            >
                              编辑
                            </button>
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                void handleDelete(item);
                              }}
                              className="btn-ghost h-7 px-2 text-[12px]"
                              style={{ color: "var(--color-danger)" }}
                              aria-label="删除"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 ? (
              <div
                className="flex items-center justify-between px-5 py-3 text-[12px]"
                style={{
                  borderTop: "1px solid var(--color-hairline)",
                  color: "var(--color-ink-muted)",
                }}
              >
                <span>
                  显示 <span className="font-mono">{page * PAGE_SIZE + 1}</span>
                  <span className="mx-1" style={{ color: "var(--color-ink-faint)" }}>
                    –
                  </span>
                  <span className="font-mono">{Math.min((page + 1) * PAGE_SIZE, total)}</span>
                  <span className="mx-1.5" style={{ color: "var(--color-ink-faint)" }}>
                    ·
                  </span>
                  共 <span className="font-mono">{total}</span> 条
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                    disabled={page === 0}
                    className="btn-outline h-7 px-3 text-[12px] disabled:opacity-40"
                  >
                    上一页
                  </button>
                  <span className="font-mono" style={{ color: "var(--color-ink-muted)" }}>
                    {page + 1} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={page >= totalPages - 1}
                    className="btn-outline h-7 px-3 text-[12px] disabled:opacity-40"
                  >
                    下一页
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      </div>

      {/* Create / Edit dialog ---------------------------------------- */}
      {dialogOpen ? (
        <div
          className="fixed inset-0 z-50 overflow-y-auto px-4 py-6 animate-fade-in"
          style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
        >
          <div className="flex min-h-full items-center justify-center">
            <div
              className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden card-editorial animate-fade-in-up"
              style={{ borderRadius: "var(--radius-2xl)" }}
            >
              <div
                className="flex items-center justify-between px-7 py-5"
                style={{ borderBottom: "1px solid var(--color-hairline)" }}
              >
                <div>
                  <p className="label-caps mb-1">
                    {editingItem ? "编辑" : "新增"}
                  </p>
                  <h3 className="text-[19px] font-medium tracking-tight">
                    {editingItem ? "编辑往来对象" : "新增往来对象"}
                  </h3>
                </div>
                <button
                  onClick={() => setDialogOpen(false)}
                  className="btn-ghost h-8 w-8 p-0 rounded-full"
                  aria-label="关闭"
                >
                  <X size={16} />
                </button>
              </div>

              <div className="overflow-auto px-7 py-6">
                <div className="grid gap-5 md:grid-cols-2">
                  <Field label="主体类型">
                    <PortalDropdown
                      value={form.subject_type}
                      onChange={(value) =>
                        setForm((prev) => ({
                          ...prev,
                          subject_type: value as CounterpartySubjectType,
                        }))
                      }
                      options={SUBJECT_TYPE_OPTIONS.map((item) => ({ value: item, label: item }))}
                      className="h-9 rounded-md"
                    />
                  </Field>
                  <Field label={form.subject_type === "个人" ? "姓名" : "单位名称"}>
                    <input
                      value={form.name}
                      onChange={(e) => setForm((prev) => ({ ...prev, name: e.target.value }))}
                      placeholder={form.subject_type === "个人" ? "客户姓名" : "公司 / 单位名称"}
                      className="input-ink"
                    />
                  </Field>
                  <Field label="状态">
                    <PortalDropdown
                      value={form.status}
                      onChange={(value) =>
                        setForm((prev) => ({ ...prev, status: value as CounterpartyStatus }))
                      }
                      options={["启用", "停用"].map((item) => ({ value: item, label: item }))}
                      className="h-9 rounded-md"
                    />
                  </Field>
                  <Field label={form.subject_type === "个人" ? "联系人（选填）" : "联系人"}>
                    <input
                      value={form.contact_name ?? ""}
                      onChange={(e) =>
                        setForm((prev) => ({ ...prev, contact_name: e.target.value }))
                      }
                      className="input-ink"
                    />
                  </Field>
                  <Field label="电话">
                    <input
                      value={form.phone ?? ""}
                      onChange={(e) => setForm((prev) => ({ ...prev, phone: e.target.value }))}
                      className="input-ink font-mono"
                    />
                  </Field>
                  <Field label="地址" className="md:col-span-2">
                    <input
                      value={form.address ?? ""}
                      onChange={(e) => setForm((prev) => ({ ...prev, address: e.target.value }))}
                      className="input-ink"
                    />
                  </Field>
                  <Field label="身份证号（上牌）">
                    <input
                      value={form.id_card_number ?? ""}
                      onChange={(e) => setForm((prev) => ({ ...prev, id_card_number: e.target.value }))}
                      className="input-ink font-mono"
                      placeholder="可选"
                    />
                  </Field>
                  <Field label="身份证正面">
                    <div className="flex flex-wrap items-center gap-2">
                      {idCardFrontHref ? (
                        <a
                          href={idCardFrontHref}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[12px] underline"
                          style={{ color: "var(--color-ink-muted)" }}
                        >
                          查看
                        </a>
                      ) : null}
                      <label className="btn-outline cursor-pointer px-2 py-1 text-[12px]">
                        上传
                        <input
                          type="file"
                          accept="image/jpeg,image/png,image/webp"
                          className="hidden"
                          onChange={async (e) => {
                            const file = e.target.files?.[0];
                            if (!file) return;
                            try {
                              const r = await uploadAttachment(file, "counterparty_attachment");
                              setForm((prev) => ({
                                ...prev,
                                id_card_front_key: r.object_key,
                                id_card_front_url: r.access_url,
                              }));
                            } catch (err) {
                              setFormError(err instanceof Error ? err.message : "上传失败");
                            }
                            e.target.value = "";
                          }}
                        />
                      </label>
                    </div>
                  </Field>
                  <Field label="身份证反面">
                    <div className="flex flex-wrap items-center gap-2">
                      {idCardBackHref ? (
                        <a
                          href={idCardBackHref}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[12px] underline"
                          style={{ color: "var(--color-ink-muted)" }}
                        >
                          查看
                        </a>
                      ) : null}
                      <label className="btn-outline cursor-pointer px-2 py-1 text-[12px]">
                        上传
                        <input
                          type="file"
                          accept="image/jpeg,image/png,image/webp"
                          className="hidden"
                          onChange={async (e) => {
                            const file = e.target.files?.[0];
                            if (!file) return;
                            try {
                              const r = await uploadAttachment(file, "counterparty_attachment");
                              setForm((prev) => ({
                                ...prev,
                                id_card_back_key: r.object_key,
                                id_card_back_url: r.access_url,
                              }));
                            } catch (err) {
                              setFormError(err instanceof Error ? err.message : "上传失败");
                            }
                            e.target.value = "";
                          }}
                        />
                      </label>
                    </div>
                  </Field>
                  <div className="md:col-span-2 flex flex-col gap-2">
                    <span className="label-caps">角色</span>
                    <div className="flex flex-wrap gap-2">
                      {ROLE_OPTIONS.map((role) => {
                        const active = form.roles.includes(role);
                        return (
                          <button
                            key={role}
                            type="button"
                            onClick={() => toggleRole(role)}
                            className="inline-flex items-center gap-1.5 rounded-md px-3 py-2 text-[13px] font-medium transition-all duration-150"
                            style={
                              active
                                ? {
                                    backgroundColor: "var(--color-ink)",
                                    color: "hsl(0 0% 100%)",
                                    boxShadow: "inset 0 1px 0 rgb(255 255 255 / 0.08)",
                                  }
                                : {
                                    backgroundColor: "var(--color-surface)",
                                    color: "var(--color-ink-muted)",
                                    boxShadow: "inset 0 0 0 1px var(--color-hairline)",
                                  }
                            }
                          >
                            {role}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  <Field label="备注" className="md:col-span-2">
                    <textarea
                      value={form.remark ?? ""}
                      onChange={(e) => setForm((prev) => ({ ...prev, remark: e.target.value }))}
                      placeholder="合作条款 / 结算方式"
                      className="input-ink min-h-24 py-2.5 leading-relaxed"
                      style={{ height: "auto" }}
                    />
                  </Field>
                </div>
              </div>

              {formError ? (
                <div
                  className="px-7 py-3 text-[12px]"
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
                className="flex justify-end gap-2 px-7 py-4"
                style={{ borderTop: "1px solid var(--color-hairline)" }}
              >
                <button onClick={() => setDialogOpen(false)} className="btn-outline">
                  取消
                </button>
                <button
                  onClick={() => void handleSubmit()}
                  disabled={createMutation.isPending || updateMutation.isPending}
                  className="btn-ink disabled:opacity-60"
                >
                  {createMutation.isPending || updateMutation.isPending ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : null}
                  保存
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      <CounterpartyStatementDialog item={statementItem} onClose={() => setStatementItem(null)} />
    </div>
  );
}

function CounterpartyStatementDialog({
  item,
  onClose,
}: {
  item: Counterparty | null;
  onClose: () => void;
}) {
  const statementQuery = useFinancialStatement(
    item ? { counterparty_name: item.name } : null,
    Boolean(item)
  );
  const statement = statementQuery.data;

  if (!item) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 py-6 animate-fade-in"
      style={{ backgroundColor: "hsl(222 22% 6% / 0.48)" }}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden card-editorial animate-fade-in-up"
        style={{ borderRadius: "var(--radius-2xl)" }}
      >
        <div
          className="flex items-center justify-between px-7 py-5"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <h3 className="text-[20px] font-medium tracking-tight">
              {item.name}
              <span className="ml-2 text-[13px]" style={{ color: "var(--color-ink-subtle)" }}>
                · 往来记录
              </span>
            </h3>
            <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
              应收、应付和历史往来。
            </p>
          </div>
          <button onClick={onClose} className="btn-ghost h-8 w-8 p-0 rounded-full" aria-label="关闭">
            <X size={16} />
          </button>
        </div>

        <div className="overflow-auto px-7 py-6">
          <div
            className="rounded-lg p-5"
            style={{
              backgroundColor: "var(--color-surface-muted)",
              boxShadow: "inset 0 0 0 1px var(--color-hairline)",
            }}
          >
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <InfoField label="主体类型" value={item.subject_type} />
              <InfoField label="角色" value={item.roles.join("、")} />
              <InfoField label="联系人" value={item.contact_name || "—"} />
              <InfoField label="电话" value={item.phone || "—"} mono />
              <InfoField label="地址" value={item.address || "—"} className="xl:col-span-2" />
              <InfoField label="状态" value={item.status} />
              <InfoField label="备注" value={item.remark || "—"} />
            </div>
          </div>

          {statementQuery.isLoading ? (
            <div
              className="mt-6 flex h-56 items-center justify-center rounded-lg"
              style={{
                backgroundColor: "var(--color-surface)",
                boxShadow: "inset 0 0 0 1px var(--color-hairline)",
              }}
            >
              <Loader2
                size={20}
                className="animate-spin"
                style={{ color: "var(--color-ink-subtle)" }}
              />
            </div>
          ) : statementQuery.isError ? (
            <div
              className="mt-6 rounded-lg px-5 py-4 text-[13px]"
              style={{
                backgroundColor: "var(--color-danger-wash)",
                color: "var(--color-danger)",
                boxShadow: "inset 0 0 0 1px hsl(2 70% 90%)",
              }}
            >
              {statementQuery.error instanceof Error
                ? statementQuery.error.message
                : "往来记录加载失败"}
            </div>
          ) : statement ? (
            <>
              <div className="mt-6 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <StatementMetric
                  label="应收未收"
                  value={statement.summary.unsettled_income}
                  icon={<TrendingUp size={14} />}
                  tone="success"
                />
                <StatementMetric
                  label="应付未付"
                  value={statement.summary.unsettled_expense}
                  icon={<TrendingDown size={14} />}
                  tone="danger"
                />
                <StatementMetric
                  label="往来差额"
                  value={statement.summary.unsettled_balance}
                  icon={<Wallet size={14} />}
                  tone="ink"
                />
                <StatementMetric
                  label="往来记录数"
                  value={`${statement.summary.record_count}`}
                  suffix="条"
                  icon={<Clock3 size={14} />}
                  tone="muted"
                />
              </div>

              <div className="mt-3 grid gap-3 md:grid-cols-4">
                <MiniMetric label="累计收入" value={statement.summary.period_income} />
                <MiniMetric label="累计支出" value={statement.summary.period_expense} />
                <MiniMetric label="累计净额" value={statement.summary.period_net} />
                <MiniMetric label="当前未结清" value={statement.summary.unsettled_balance} />
              </div>

              <div className="mt-5 overflow-hidden card-flat">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[1100px] text-[13px]">
                    <thead>
                      <tr style={{ borderBottom: "1px solid var(--color-hairline)" }}>
                        <TH>日期</TH>
                        <TH>单号</TH>
                        <TH>类型</TH>
                        <TH>分类</TH>
                        <TH align="right">金额</TH>
                        <TH align="right">未结清</TH>
                        <TH>状态</TH>
                        <TH>资金账户</TH>
                        <TH>关联单据</TH>
                        <TH>备注</TH>
                      </tr>
                    </thead>
                    <tbody>
                      {statement.items.length === 0 ? (
                        <tr>
                          <td
                            colSpan={10}
                            className="px-4 py-16 text-center text-[13px]"
                            style={{ color: "var(--color-ink-subtle)" }}
                          >
                            当前还没有往来记录
                          </td>
                        </tr>
                      ) : (
                        statement.items.map((record) => (
                          <tr
                            key={record.id}
                            style={{ borderTop: "1px solid var(--color-hairline)" }}
                          >
                            <TD muted mono>
                              {formatDate(record.occurred_at)}
                            </TD>
                            <TD mono>
                              <span style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                                {record.record_no}
                              </span>
                            </TD>
                            <TD muted>{record.entry_type}</TD>
                            <TD muted>{record.category}</TD>
                            <TD align="right" mono>
                              <span style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                                {formatPrice(Number(record.amount))}
                              </span>
                            </TD>
                            <TD align="right" mono>
                              <span style={{ color: "hsl(35 85% 36%)" }}>
                                {formatPrice(Number(record.unsettled_amount))}
                              </span>
                            </TD>
                            <TD>
                              <span className="pill">{record.status}</span>
                            </TD>
                            <TD muted>{record.account_name || "—"}</TD>
                            <TD muted>
                              {record.related_order_type === "无"
                                ? "—"
                                : `${record.related_order_type} ${record.related_order_no ?? ""}`.trim()}
                            </TD>
                            <TD muted>{record.remark || "—"}</TD>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div
              className="mt-6 rounded-lg px-6 py-12 text-center text-[13px]"
              style={{
                backgroundColor: "var(--color-surface-muted)",
                color: "var(--color-ink-subtle)",
                boxShadow: "inset 0 0 0 1px var(--color-hairline)",
              }}
            >
              暂时没有可展示的往来数据
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ============================================================================
// Subcomponents
// ============================================================================

function StatCard({
  label,
  value,
  tone = "muted",
}: {
  label: string;
  value: number | string;
  tone?: "ink" | "muted";
}) {
  return (
    <div className="card-flat p-5">
      <p className="label-caps">{label}</p>
      <p
        className="mt-3 font-display text-3xl tracking-tight tabular-nums"
        style={{
          color: tone === "ink" ? "var(--color-ink)" : "var(--color-ink)",
          lineHeight: 1,
        }}
      >
        {value}
      </p>
      <div className="mt-3 flex items-center gap-1.5">
        <Users size={11} style={{ color: "var(--color-ink-subtle)" }} />
        <span className="text-[11px]" style={{ color: "var(--color-ink-subtle)" }}>
          当前过滤下
        </span>
      </div>
    </div>
  );
}

function StatementMetric({
  label,
  value,
  icon,
  tone,
  suffix,
}: {
  label: string;
  value: string;
  icon: ReactNode;
  tone: "success" | "danger" | "ink" | "muted";
  suffix?: string;
}) {
  const color =
    tone === "success"
      ? "var(--color-success)"
      : tone === "danger"
        ? "var(--color-danger)"
        : tone === "ink"
          ? "var(--color-ink)"
          : "var(--color-ink-muted)";
  return (
    <div className="card-flat p-5">
      <div className="flex items-center gap-1.5">
        <span style={{ color }}>{icon}</span>
        <p className="label-caps">{label}</p>
      </div>
      <p
        className="mt-3 font-display text-[26px] tracking-tight tabular-nums"
        style={{ color, lineHeight: 1 }}
      >
        {suffix ? `${value}${suffix}` : formatPrice(Number(value))}
      </p>
    </div>
  );
}

function MiniMetric({ label, value }: { label: string; value: string }) {
  return (
    <div
      className="rounded-md px-4 py-3"
      style={{
        backgroundColor: "var(--color-surface-muted)",
        boxShadow: "inset 0 0 0 1px var(--color-hairline)",
      }}
    >
      <p className="label-caps">{label}</p>
      <p
        className="mt-1.5 text-[15px] font-mono tabular-nums"
        style={{ color: "var(--color-ink)", fontWeight: 500 }}
      >
        {formatPrice(Number(value))}
      </p>
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function Field({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <span className="label-caps">{label}</span>
      {children}
    </div>
  );
}

function InfoField({
  label,
  value,
  className,
  mono,
}: {
  label: string;
  value: string;
  className?: string;
  mono?: boolean;
}) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <span className="label-caps">{label}</span>
      <div
        className={cn(
          "rounded-md px-3 py-2 text-[13px]",
          mono && "font-mono"
        )}
        style={{
          backgroundColor: "var(--color-surface)",
          color: "var(--color-ink)",
          boxShadow: "inset 0 0 0 1px var(--color-hairline)",
        }}
      >
        {value}
      </div>
    </div>
  );
}

function TH({
  children,
  align = "left",
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
}) {
  return (
    <th
      className="label-caps px-4 py-3"
      style={{
        textAlign: align,
        backgroundColor: "var(--color-surface-muted)",
      }}
    >
      {children}
    </th>
  );
}

function TD({
  children,
  align = "left",
  muted,
  mono,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  muted?: boolean;
  mono?: boolean;
}) {
  return (
    <td
      className={cn("px-4 py-3.5", mono && "font-mono")}
      style={{
        textAlign: align,
        color: muted ? "var(--color-ink-muted)" : "var(--color-ink)",
        verticalAlign: "middle",
      }}
    >
      {children}
    </td>
  );
}

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  return value.slice(0, 10);
}
