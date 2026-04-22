"use client";

import { useMemo, useState, type ReactNode } from "react";
import { Clock3, Loader2, Plus, Search, Trash2, TrendingDown, TrendingUp, Users, Wallet, X } from "lucide-react";
import { PortalDropdown } from "@/components/ui/PortalDropdown";
import {
  useCounterparties,
  useCreateCounterparty,
  useDeleteCounterparty,
  useUpdateCounterparty,
} from "@/lib/hooks/useCounterparties";
import { useFinancialStatement } from "@/lib/hooks/useFinancialRecords";
import { cn, formatPrice } from "@/lib/utils";
import type {
  Counterparty,
  CounterpartyFilters,
  CounterpartyPayload,
  CounterpartyRole,
  CounterpartyStatus,
  CounterpartySubjectType,
} from "@/types/counterparty";

const PAGE_SIZE = 12;
const ROLE_OPTIONS: CounterpartyRole[] = ["客户", "供应商", "经销商"];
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
  remark: "",
  status: "启用",
};

export default function CounterpartiesPage() {
  const [filters, setFilters] = useState<CounterpartyFilters>(DEFAULT_FILTERS);
  const [searchInput, setSearchInput] = useState("");
  const [page, setPage] = useState(0);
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

  const roleStats = useMemo(
    () => ({
      total: rows.length,
      customers: rows.filter((item) => item.roles.includes("客户")).length,
      suppliers: rows.filter((item) => item.roles.includes("供应商")).length,
      dealers: rows.filter((item) => item.roles.includes("经销商")).length,
    }),
    [rows]
  );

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
    if (!window.confirm(`确认删除往来对象“${item.name}”吗？`)) return;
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

  return (
    <div className="flex h-full flex-col bg-gray-50">
      <header className="flex flex-col gap-3 border-b border-gray-100 bg-white px-4 py-3 sm:h-14 sm:flex-row sm:items-center sm:justify-between sm:px-6 sm:py-0 lg:px-8">
        <h1 className="text-sm font-semibold text-gray-900">往来对象管理</h1>
        <button
          onClick={handleOpenCreate}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          <Plus size={15} />
          新增往来对象
        </button>
      </header>

      <div className="flex-1 overflow-auto px-8 py-5">
        <div className="space-y-5">
          <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={Users} label="往来对象总数" value={String(roleStats.total)} />
            <StatCard icon={Users} label="客户数量" value={String(roleStats.customers)} />
            <StatCard icon={Users} label="供应商数量" value={String(roleStats.suppliers)} />
            <StatCard icon={Users} label="经销商数量" value={String(roleStats.dealers)} />
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-5">
            <div className="flex flex-wrap items-end gap-3">
              <FilterField label="角色">
                <PortalDropdown
                  value={filters.role}
                  onChange={(value) => updateFilters({ role: value })}
                  options={["全部", ...ROLE_OPTIONS].map((item) => ({ value: item, label: item }))}
                  className="h-10 rounded-xl"
                />
              </FilterField>
              <FilterField label="状态">
                <PortalDropdown
                  value={filters.status}
                  onChange={(value) => updateFilters({ status: value })}
                  options={["全部", "启用", "停用"].map((item) => ({ value: item, label: item }))}
                  className="h-10 rounded-xl"
                />
              </FilterField>
              <FilterField label="搜索">
                <div className="relative">
                  <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="名称 / 联系人 / 电话"
                    className="h-10 w-56 rounded-xl border border-gray-200 pl-9 pr-3 text-sm"
                  />
                </div>
              </FilterField>
              <button
                onClick={handleSearch}
                className="rounded-xl bg-gray-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-black"
              >
                搜索
              </button>
              <button
                onClick={handleReset}
                className="rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50"
              >
                重置
              </button>
            </div>
          </section>

          <section className="overflow-hidden rounded-2xl border border-gray-100 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-sm">
                <thead className="bg-gray-50 text-xs text-gray-500">
                  <tr>
                    <th className="px-4 py-3 text-left font-medium">对象名称</th>
                    <th className="px-4 py-3 text-left font-medium">主体类型</th>
                    <th className="px-4 py-3 text-left font-medium">角色</th>
                    <th className="px-4 py-3 text-left font-medium">联系人</th>
                    <th className="px-4 py-3 text-left font-medium">电话</th>
                    <th className="px-4 py-3 text-left font-medium">地址</th>
                    <th className="px-4 py-3 text-left font-medium">状态</th>
                    <th className="px-4 py-3 text-left font-medium">备注</th>
                    <th className="px-4 py-3 text-right font-medium">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-20 text-center text-gray-400">
                        <Loader2 size={20} className="mx-auto animate-spin" />
                      </td>
                    </tr>
                  ) : pagedRows.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-20 text-center text-sm text-gray-400">
                        暂无往来对象
                      </td>
                    </tr>
                  ) : (
                    pagedRows.map((item) => (
                      <tr
                        key={item.id}
                        onClick={() => setStatementItem(item)}
                        className="cursor-pointer border-t border-gray-100 transition hover:bg-gray-50"
                      >
                        <td className="px-4 py-4 font-medium text-gray-900">{item.name}</td>
                        <td className="px-4 py-4 text-gray-600">{item.subject_type}</td>
                        <td className="px-4 py-4">
                          <div className="flex flex-wrap gap-2">
                            {item.roles.map((role) => (
                              <span key={role} className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700">
                                {role}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="px-4 py-4 text-gray-600">{item.contact_name || "—"}</td>
                        <td className="px-4 py-4 text-gray-600">{item.phone || "—"}</td>
                        <td className="px-4 py-4 text-gray-600">{item.address || "—"}</td>
                        <td className="px-4 py-4">
                          <span
                            className={cn(
                              "rounded-full border px-2.5 py-1 text-xs font-medium",
                              item.status === "启用"
                                ? "border-green-200 bg-green-50 text-green-700"
                                : "border-gray-200 bg-gray-100 text-gray-600"
                            )}
                          >
                            {item.status}
                          </span>
                        </td>
                        <td className="px-4 py-4 text-gray-600">{item.remark || "—"}</td>
                        <td className="px-4 py-4">
                          <div className="flex justify-end gap-2">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleOpenEdit(item);
                              }}
                              className="rounded-lg border border-gray-200 px-3 py-1.5 text-xs text-gray-700 hover:bg-gray-50"
                            >
                              编辑
                            </button>
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                void handleDelete(item);
                              }}
                              className="rounded-lg border border-red-200 px-3 py-1.5 text-xs text-red-600 hover:bg-red-50"
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {total > 0 ? (
              <div className="flex items-center justify-between border-t border-gray-100 px-4 py-3 text-xs text-gray-500">
                <span>
                  显示 {page * PAGE_SIZE + 1} 到 {Math.min((page + 1) * PAGE_SIZE, total)}，共 {total} 条
                </span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage((prev) => Math.max(0, prev - 1))}
                    disabled={page === 0}
                    className="rounded-lg border border-gray-200 px-3 py-1.5 disabled:opacity-40"
                  >
                    上一页
                  </button>
                  <span>
                    {page + 1} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((prev) => Math.min(totalPages - 1, prev + 1))}
                    disabled={page >= totalPages - 1}
                    className="rounded-lg border border-gray-200 px-3 py-1.5 disabled:opacity-40"
                  >
                    下一页
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      </div>

      {dialogOpen ? (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-black/40 px-4 py-6">
          <div className="flex min-h-full items-center justify-center">
          <div className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
              <h3 className="text-lg font-semibold text-gray-900">
                {editingItem ? "编辑往来对象" : "新增往来对象"}
              </h3>
              <button
                onClick={() => setDialogOpen(false)}
                className="rounded-full p-2 text-gray-400 hover:bg-gray-100 hover:text-gray-700"
              >
                <X size={18} />
              </button>
            </div>

            <div className="overflow-auto px-6 py-5">
              <div className="grid gap-4 md:grid-cols-2">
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
                    className="h-11 rounded-xl"
                  />
                </Field>
                <Field label={form.subject_type === "个人" ? "姓名" : "单位名称"}>
                  <input
                    value={form.name}
                    onChange={(e) => setForm((prev) => ({ ...prev, name: e.target.value }))}
                    className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  />
                </Field>
                <Field label="状态">
                  <PortalDropdown
                    value={form.status}
                    onChange={(value) => setForm((prev) => ({ ...prev, status: value as CounterpartyStatus }))}
                    options={["启用", "停用"].map((item) => ({ value: item, label: item }))}
                    className="h-11 rounded-xl"
                  />
                </Field>
                <Field label={form.subject_type === "个人" ? "联系人（选填）" : "联系人"}>
                  <input
                    value={form.contact_name ?? ""}
                    onChange={(e) => setForm((prev) => ({ ...prev, contact_name: e.target.value }))}
                    className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  />
                </Field>
                <Field label="电话">
                  <input
                    value={form.phone ?? ""}
                    onChange={(e) => setForm((prev) => ({ ...prev, phone: e.target.value }))}
                    className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  />
                </Field>
                <Field label="地址" className="md:col-span-2">
                  <input
                    value={form.address ?? ""}
                    onChange={(e) => setForm((prev) => ({ ...prev, address: e.target.value }))}
                    className="h-11 w-full rounded-xl border border-gray-200 px-3 text-sm"
                  />
                </Field>
                <div className={cn("flex flex-col gap-1.5", "md:col-span-2")}>
                  <span className="text-xs font-medium text-gray-500">角色</span>
                  <div className="flex flex-wrap gap-3">
                    {ROLE_OPTIONS.map((role) => {
                      const active = form.roles.includes(role);
                      return (
                        <button
                          key={role}
                          type="button"
                          onClick={() => toggleRole(role)}
                          className={cn(
                            "rounded-xl border px-4 py-2 text-sm font-medium transition",
                            active
                              ? "border-blue-200 bg-blue-50 text-blue-700"
                              : "border-gray-200 text-gray-700 hover:bg-gray-50"
                          )}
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
                    className="min-h-24 w-full rounded-xl border border-gray-200 px-3 py-3 text-sm"
                  />
                </Field>
              </div>
            </div>

            {formError ? (
              <div className="px-6 text-sm text-red-600">{formError}</div>
            ) : null}

            <div className="flex justify-end gap-3 border-t border-gray-100 px-6 py-4">
              <button
                onClick={() => setDialogOpen(false)}
                className="rounded-xl border border-gray-200 px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50"
              >
                取消
              </button>
              <button
                onClick={() => void handleSubmit()}
                disabled={createMutation.isPending || updateMutation.isPending}
                className="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {createMutation.isPending || updateMutation.isPending ? "保存中..." : "保存"}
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
    item
      ? {
          counterparty_name: item.name,
        }
      : null,
    Boolean(item)
  );
  const statement = statementQuery.data;

  if (!item) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4 py-6">
      <div className="flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <div>
            <h3 className="text-xl font-semibold text-gray-900">{item.name} 往来记录</h3>
            <p className="mt-1 text-sm text-gray-500">查看这位往来对象的应收、应付和历史往来明细。</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-full p-2 text-gray-400 transition hover:bg-gray-100 hover:text-gray-700"
          >
            <X size={18} />
          </button>
        </div>

        <div className="overflow-auto px-6 py-5">
          <div className="rounded-2xl border border-gray-100 bg-gray-50 p-4">
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <InfoField label="主体类型" value={item.subject_type} />
              <InfoField label="角色" value={item.roles.join("、")} />
              <InfoField label="联系人" value={item.contact_name || "—"} />
              <InfoField label="电话" value={item.phone || "—"} />
              <InfoField label="地址" value={item.address || "—"} className="xl:col-span-2" />
              <InfoField label="状态" value={item.status} />
              <InfoField label="备注" value={item.remark || "—"} />
            </div>
          </div>

          {statementQuery.isLoading ? (
            <div className="mt-6 flex h-56 items-center justify-center rounded-2xl border border-gray-100 bg-white">
              <Loader2 size={22} className="animate-spin text-gray-400" />
            </div>
          ) : statementQuery.isError ? (
            <div className="mt-6 rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
              {statementQuery.error instanceof Error ? statementQuery.error.message : "往来记录加载失败"}
            </div>
          ) : statement ? (
            <>
              <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
                <StatementMetric
                  label="应收未收"
                  value={statement.summary.unsettled_income}
                  icon={TrendingUp}
                  accent="text-emerald-700"
                  bg="bg-emerald-50"
                />
                <StatementMetric
                  label="应付未付"
                  value={statement.summary.unsettled_expense}
                  icon={TrendingDown}
                  accent="text-rose-700"
                  bg="bg-rose-50"
                />
                <StatementMetric
                  label="往来差额"
                  value={statement.summary.unsettled_balance}
                  icon={Wallet}
                  accent="text-blue-700"
                  bg="bg-blue-50"
                />
                <StatementMetric
                  label="往来记录数"
                  value={`${statement.summary.record_count}`}
                  suffix="条"
                  icon={Clock3}
                  accent="text-amber-700"
                  bg="bg-amber-50"
                />
              </div>

              <div className="mt-4 grid gap-3 md:grid-cols-4">
                <MiniMetric label="累计收入" value={statement.summary.period_income} />
                <MiniMetric label="累计支出" value={statement.summary.period_expense} />
                <MiniMetric label="累计净额" value={statement.summary.period_net} />
                <MiniMetric label="当前未结清" value={statement.summary.unsettled_balance} />
              </div>

              <div className="mt-5 overflow-hidden rounded-2xl border border-gray-100">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[1100px] text-sm">
                    <thead className="bg-gray-50 text-xs text-gray-500">
                      <tr>
                        <th className="px-4 py-3 text-left font-medium">日期</th>
                        <th className="px-4 py-3 text-left font-medium">单号</th>
                        <th className="px-4 py-3 text-left font-medium">类型</th>
                        <th className="px-4 py-3 text-left font-medium">分类</th>
                        <th className="px-4 py-3 text-right font-medium">金额</th>
                        <th className="px-4 py-3 text-right font-medium">未结清</th>
                        <th className="px-4 py-3 text-left font-medium">状态</th>
                        <th className="px-4 py-3 text-left font-medium">资金账户</th>
                        <th className="px-4 py-3 text-left font-medium">关联单据</th>
                        <th className="px-4 py-3 text-left font-medium">备注</th>
                      </tr>
                    </thead>
                    <tbody>
                      {statement.items.length === 0 ? (
                        <tr>
                          <td colSpan={10} className="px-4 py-16 text-center text-sm text-gray-400">
                            当前还没有往来记录
                          </td>
                        </tr>
                      ) : (
                        statement.items.map((record) => (
                          <tr key={record.id} className="border-t border-gray-100">
                            <td className="px-4 py-4 text-gray-500">{formatDate(record.occurred_at)}</td>
                            <td className="px-4 py-4 font-medium text-gray-900">{record.record_no}</td>
                            <td className="px-4 py-4 text-gray-600">{record.entry_type}</td>
                            <td className="px-4 py-4 text-gray-600">{record.category}</td>
                            <td className="px-4 py-4 text-right font-medium text-gray-900">
                              {formatPrice(Number(record.amount))}
                            </td>
                            <td className="px-4 py-4 text-right text-amber-700">
                              {formatPrice(Number(record.unsettled_amount))}
                            </td>
                            <td className="px-4 py-4 text-gray-600">{record.status}</td>
                            <td className="px-4 py-4 text-gray-600">{record.account_name || "—"}</td>
                            <td className="px-4 py-4 text-gray-600">
                              {record.related_order_type === "无"
                                ? "—"
                                : `${record.related_order_type} ${record.related_order_no ?? ""}`.trim()}
                            </td>
                            <td className="px-4 py-4 text-gray-600">{record.remark || "—"}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="mt-6 rounded-2xl border border-dashed border-gray-200 bg-gray-50 px-6 py-12 text-center text-sm text-gray-400">
              暂时没有可展示的往来数据
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function StatCard({ icon: Icon, label, value }: { icon: typeof Users; label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="flex items-center gap-3">
        <div className="rounded-xl bg-blue-50 p-3 text-blue-600">
          <Icon size={20} />
        </div>
        <div>
          <div className="text-xs text-gray-500">{label}</div>
          <div className="mt-1 text-2xl font-semibold text-gray-900">{value}</div>
        </div>
      </div>
    </div>
  );
}

function StatementMetric({
  label,
  value,
  icon: Icon,
  accent,
  bg,
  suffix,
}: {
  label: string;
  value: string;
  icon: typeof Users;
  accent: string;
  bg: string;
  suffix?: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5">
      <div className="flex items-center gap-3">
        <div className={cn("rounded-xl p-3", bg, accent)}>
          <Icon size={20} />
        </div>
        <div>
          <div className="text-xs text-gray-500">{label}</div>
          <div className={cn("mt-1 text-2xl font-semibold", accent)}>
            {suffix ? `${value}${suffix}` : formatPrice(Number(value))}
          </div>
        </div>
      </div>
    </div>
  );
}

function MiniMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-gray-50 px-4 py-3">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="mt-1 text-lg font-semibold text-gray-900">{formatPrice(Number(value))}</div>
    </div>
  );
}

function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-gray-500">{label}</span>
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
      <span className="text-xs font-medium text-gray-500">{label}</span>
      {children}
    </div>
  );
}

function InfoField({
  label,
  value,
  className,
}: {
  label: string;
  value: string;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <span className="text-xs font-medium text-gray-500">{label}</span>
      <div className="rounded-xl border border-gray-200 bg-white px-3 py-2.5 text-sm text-gray-700">
        {value}
      </div>
    </div>
  );
}

function formatDate(value: string | null | undefined) {
  if (!value) return "—";
  return value.slice(0, 10);
}
