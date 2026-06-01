"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  CalendarClock,
  KeyRound,
  Loader2,
  Plus,
  Search,
  ShieldCheck,
} from "lucide-react";
import {
  useCreatePlatformCompany,
  usePlatformCompanies,
  useResetPlatformCompanyAdminPassword,
  useUpdatePlatformCompany,
  type CompanyAccessStatus,
  type PlatformCompany,
} from "@/features/admin";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import { useAuth } from "@/shared/auth";
import { PortalDropdown } from "@/shared/ui";
import { usePersistentPageState } from "@/shared/layout/hooks/usePersistentPageState";

const ACCESS_STATUSES: CompanyAccessStatus[] = ["试用", "正式", "停用"];
const DEFAULT_PASSWORD = "Owner-pass-2026";
type DialogMode = "create" | "edit" | "reset";

type DialogState =
  | { open: false; mode: DialogMode; company: null }
  | { open: true; mode: DialogMode; company: PlatformCompany | null };

function formatDateTime(value: string | null) {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN");
}

function toDateTimeLocal(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function fromDateTimeLocal(value: string) {
  if (!value) return undefined;
  return new Date(value).toISOString();
}

function getAccessTone(status: CompanyAccessStatus) {
  if (status === "正式") return "pill pill-success";
  if (status === "停用") return "pill pill-danger";
  return "pill";
}

export function PlatformCompaniesPage({
  embedded = false,
}: {
  embedded?: boolean;
} = {}) {
  const { user } = useAuth();
  const [searchInput, setSearchInput] = usePersistentPageState("platform-companies.searchInput", "");
  const [search, setSearch] = usePersistentPageState("platform-companies.search", "");
  const [dialog, setDialog] = useState<DialogState>({ open: false, mode: "create", company: null });
  const [pendingCreate, setPendingCreate] = useState<CompanyFormState | null>(null);
  const canManagePlatform = Boolean(user?.is_platform_admin);
  const { data, isLoading } = usePlatformCompanies(search, canManagePlatform);
  const createMutation = useCreatePlatformCompany();
  const updateMutation = useUpdatePlatformCompany();
  const resetPasswordMutation = useResetPlatformCompanyAdminPassword();
  const companies = useMemo(() => data?.items ?? [], [data]);
  const stats = useMemo(
    () => ({
      total: companies.length,
      trial: companies.filter((item) => item.access.status === "试用").length,
      active: companies.filter((item) => item.access.status === "正式").length,
      suspended: companies.filter((item) => item.access.status === "停用").length,
    }),
    [companies]
  );
  const assistantContextCompany = dialog.open ? dialog.company : null;

  useEffect(() => {
    if (!assistantContextCompany) return undefined;

    return setAssistantPageContextOverride({
      resource_type: "platform_company",
      resource_id: assistantContextCompany.id,
      filters: {
        platform_company_id: assistantContextCompany.id,
        company_id: assistantContextCompany.id,
        admin_user_id: assistantContextCompany.admin_user_id,
        company_name: assistantContextCompany.company_name || undefined,
        company: assistantContextCompany.company_name || undefined,
        username: assistantContextCompany.username,
        real_name: assistantContextCompany.real_name,
        phone: assistantContextCompany.phone || undefined,
        access_status: assistantContextCompany.access.status,
      },
    });
  }, [assistantContextCompany]);

  async function handleSubmit(form: CompanyFormState) {
    if (dialog.mode === "create") {
      setPendingCreate(form);
      return;
    } else if (dialog.company) {
      if (dialog.mode === "edit") {
        await updateMutation.mutateAsync({
          id: dialog.company.id,
          payload: {
            company_name: form.companyName,
            access_status: form.accessStatus,
            trial_ends_at:
              form.accessStatus === "试用" ? fromDateTimeLocal(form.trialEndsAt) : undefined,
            note: form.note || undefined,
          },
        });
      } else if (dialog.mode === "reset") {
        await resetPasswordMutation.mutateAsync({
          id: dialog.company.id,
          payload: { password: form.password },
        });
      }
    }
    setDialog({ open: false, mode: "create", company: null });
  }

  async function handleConfirmCreate() {
    if (!pendingCreate) return;
    await createMutation.mutateAsync({
      company_name: pendingCreate.companyName,
      username: pendingCreate.username.trim() || pendingCreate.companyName.trim(),
      phone: pendingCreate.phone || undefined,
      password: pendingCreate.password,
      real_name: pendingCreate.realName,
      access_status: pendingCreate.accessStatus,
      trial_days:
        pendingCreate.accessStatus === "试用" ? Number(pendingCreate.trialDays || 7) : undefined,
      trial_ends_at:
        pendingCreate.accessStatus === "试用" ? fromDateTimeLocal(pendingCreate.trialEndsAt) : undefined,
      note: pendingCreate.note || undefined,
    });
    setPendingCreate(null);
    setDialog({ open: false, mode: "create", company: null });
  }

  if (!canManagePlatform) {
    return (
      <div className="flex h-full items-center justify-center px-8">
        <div className="card-editorial max-w-md px-10 py-12 text-center">
          <ShieldCheck className="mx-auto h-8 w-8 text-[var(--color-warning)]" />
          <h1 className="mt-4 text-[24px]">无平台后台权限</h1>
          <p className="mt-2 text-[13px] text-[var(--color-ink-muted)]">
            当前账号不是平台管理员，不能管理客户公司。
          </p>
        </div>
      </div>
    );
  }

  if (dialog.open) {
    return (
      <>
      <CompanyFormPage
        mode={dialog.mode}
        company={dialog.company}
        busy={createMutation.isPending || updateMutation.isPending || resetPasswordMutation.isPending}
        onBack={() => {
          setPendingCreate(null);
          setDialog({ open: false, mode: "create", company: null });
        }}
        onSubmit={handleSubmit}
      />
      {pendingCreate ? (
        <CreateCompanyConfirmDialog
          form={pendingCreate}
          busy={createMutation.isPending}
          onCancel={() => setPendingCreate(null)}
          onConfirm={() => void handleConfirmCreate()}
        />
      ) : null}
      </>
    );
  }

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header
        className={
          embedded
            ? "flex flex-col gap-4 border-b border-[var(--color-hairline)] px-6 pb-6 pt-8 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
            : "flex flex-col gap-4 border-b border-[var(--color-hairline)] px-6 pb-6 pt-8 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14"
        }
      >
        <div>
          {!embedded ? <p className="label-caps mb-2">Platform</p> : null}
          <h1 className={embedded ? "text-[28px] font-medium tracking-tight" : "text-4xl tracking-tight"}>
            客户公司管理
          </h1>
        </div>
        <button
          type="button"
          onClick={() => setDialog({ open: true, mode: "create", company: null })}
          className="btn-ink"
        >
          <Plus size={14} />
          创建客户公司
        </button>
      </header>

      <div className="flex-1 overflow-auto px-6 py-8 sm:px-10 lg:px-14">
        <div className="space-y-6">
          <section className="grid gap-3 sm:grid-cols-4">
            <StatCard label="客户公司" value={stats.total} />
            <StatCard label="试用中" value={stats.trial} />
            <StatCard label="正式开通" value={stats.active} />
            <StatCard label="已停用" value={stats.suspended} />
          </section>

          <section className="card-flat p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <Field label="搜索">
                <div className="relative">
                  <Search
                    size={13}
                    className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-subtle)]"
                  />
                  <input
                    value={searchInput}
                    onChange={(event) => setSearchInput(event.target.value)}
                    onKeyDown={(event) => event.key === "Enter" && setSearch(searchInput.trim())}
                    placeholder="公司 / 管理员 / 账号 / 手机号"
                    className="input-ink w-full pr-8 sm:w-72"
                  />
                </div>
              </Field>
              <div className="sm:ml-auto flex items-center gap-2 self-end">
                <button
                  type="button"
                  onClick={() => {
                    setSearchInput("");
                    setSearch("");
                  }}
                  className="btn-outline"
                >
                  重置
                </button>
                <button type="button" onClick={() => setSearch(searchInput.trim())} className="btn-ink">
                  <Search size={13} />
                  搜索
                </button>
              </div>
            </div>
          </section>

          <section className="card-flat overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1040px] text-[13px]">
                <thead>
                  <tr className="border-b border-[var(--color-hairline)] bg-[var(--color-surface-muted)]">
                    <TH>公司</TH>
                    <TH>管理员</TH>
                    <TH>登录账号</TH>
                    <TH>访问状态</TH>
                    <TH>试用截止</TH>
                    <TH>最后登录</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-20 text-center">
                        <Loader2 size={18} className="mx-auto animate-spin text-[var(--color-ink-subtle)]" />
                      </td>
                    </tr>
                  ) : companies.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-20 text-center text-[var(--color-ink-subtle)]">
                        暂无客户公司
                      </td>
                    </tr>
                  ) : (
                    companies.map((company) => (
                      <tr key={company.id} className="border-t border-[var(--color-hairline)]">
                        <TD>
                          <span className="font-medium">{company.company_name || "未设置公司名称"}</span>
                          <span className="mt-1 block font-mono text-[11px] text-[var(--color-ink-subtle)]">
                            {company.id}
                          </span>
                        </TD>
                        <TD>
                          <span className="font-medium">{company.real_name}</span>
                          <span className="mt-1 block font-mono text-[11px] text-[var(--color-ink-subtle)]">
                            {company.phone || "—"}
                          </span>
                        </TD>
                        <TD mono muted>
                          {company.username}
                        </TD>
                        <TD>
                          <span className={getAccessTone(company.access.status)}>
                            <span className="dot" />
                            {company.access.status}
                          </span>
                        </TD>
                        <TD muted mono>
                          {formatDateTime(company.access.trial_ends_at)}
                        </TD>
                        <TD muted mono>
                          {formatDateTime(company.last_login_at)}
                        </TD>
                        <TD align="right">
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setDialog({ open: true, mode: "edit", company })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                            >
                              管理开通
                            </button>
                            <button
                              type="button"
                              onClick={() => setDialog({ open: true, mode: "reset", company })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                              style={{ color: "var(--color-warning)" }}
                            >
                              重置管理员
                            </button>
                          </div>
                        </TD>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

interface CompanyFormState {
  companyName: string;
  realName: string;
  username: string;
  phone: string;
  password: string;
  accessStatus: CompanyAccessStatus;
  trialDays: string;
  trialEndsAt: string;
  note: string;
}

function CompanyFormPage({
  mode,
  company,
  busy,
  onBack,
  onSubmit,
}: {
  mode: DialogMode;
  company: PlatformCompany | null;
  busy: boolean;
  onBack: () => void;
  onSubmit: (form: CompanyFormState) => Promise<void>;
}) {
  const [companyName, setCompanyName] = useState(company?.company_name ?? "");
  const [realName, setRealName] = useState(company?.real_name ?? "");
  const [username, setUsername] = useState(company?.username ?? "");
  const [usernameTouched, setUsernameTouched] = useState(false);
  const [phone, setPhone] = useState(company?.phone ?? "");
  const [password, setPassword] = useState(DEFAULT_PASSWORD);
  const [accessStatus, setAccessStatus] = useState<CompanyAccessStatus>(company?.access.status ?? "试用");
  const [trialDays, setTrialDays] = useState("7");
  const [trialEndsAt, setTrialEndsAt] = useState(toDateTimeLocal(company?.access.trial_ends_at ?? null));
  const [note, setNote] = useState(company?.access.note ?? "");

  useEffect(() => {
    setCompanyName(company?.company_name ?? "");
    setRealName(company?.real_name ?? "");
    setUsername(company?.username ?? "");
    setUsernameTouched(false);
    setPhone(company?.phone ?? "");
    setPassword(DEFAULT_PASSWORD);
    setAccessStatus(company?.access.status ?? "试用");
    setTrialDays("7");
    setTrialEndsAt(toDateTimeLocal(company?.access.trial_ends_at ?? null));
    setNote(company?.access.note ?? "");
  }, [company, mode]);

  function handleCompanyNameChange(value: string) {
    setCompanyName(value);
    if (mode === "create" && !usernameTouched) {
      setUsername(value);
    }
  }

  function handleUsernameChange(value: string) {
    setUsername(value);
    setUsernameTouched(true);
  }

  const isResetMode = mode === "reset";
  const titleMap: Record<DialogMode, { title: string; description: string }> = {
    create: {
      title: "创建客户公司",
      description: "新客户由平台创建公司主体和首个超级管理员账号。",
    },
    edit: {
      title: "管理客户公司",
      description: "维护客户公司的开通状态、试用截止和备注。",
    },
    reset: {
      title: "重置管理员密码",
      description: "为客户公司的首个超级管理员设置新的登录密码。",
    },
  };
  const title = titleMap[mode].title;
  const description = titleMap[mode].description;

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)] animate-fade-in">
      <header className="border-b border-[var(--color-hairline)] px-6 py-5 sm:px-10 lg:px-14">
        <button type="button" onClick={onBack} className="btn-ghost mb-4 h-8 px-2 text-[12px]">
          <ArrowLeft size={13} />
          返回客户公司管理
        </button>
        <div className="flex items-start gap-3">
          <div
            className="flex h-10 w-10 items-center justify-center rounded-md"
            style={{
              backgroundColor: isResetMode ? "var(--color-warning-wash)" : "var(--color-accent-wash)",
              color: isResetMode ? "var(--color-warning)" : "var(--color-accent-pressed)",
            }}
          >
            {isResetMode ? <KeyRound size={18} /> : <Building2 size={18} />}
          </div>
          <div>
            <h1 className="text-[28px] font-medium tracking-tight">
              {title}
            </h1>
            <p className="mt-1.5 text-[12px] text-[var(--color-ink-muted)]">
              {description}
            </p>
          </div>
        </div>
      </header>

      <div className="flex-1 overflow-auto px-6 py-6 sm:px-10 lg:px-14">
        <section className="card-flat max-w-4xl overflow-hidden">
          <div className="px-7 py-6">
            <div className="grid gap-4 md:grid-cols-2">
              <Field label="公司名称">
                <input
                  value={companyName}
                  onChange={(event) => handleCompanyNameChange(event.target.value)}
                  disabled={isResetMode}
                  className="input-ink w-full disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
                />
              </Field>
              <Field label="联系人">
                <input
                  value={realName}
                  onChange={(event) => setRealName(event.target.value)}
                  disabled={mode === "edit" || isResetMode}
                  className="input-ink w-full disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
                />
              </Field>
              <Field label="登录账号">
                <input
                  value={username}
                  onChange={(event) => handleUsernameChange(event.target.value)}
                  disabled={mode === "edit" || isResetMode}
                  autoComplete="username"
                  className="input-ink w-full font-mono disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
                />
              </Field>
              <Field label="手机号">
                <input
                  value={phone}
                  onChange={(event) => setPhone(event.target.value)}
                  disabled={mode === "edit" || isResetMode}
                  type="tel"
                  className="input-ink w-full font-mono disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
                />
              </Field>
              {mode === "create" || isResetMode ? (
                <Field label={isResetMode ? "新密码" : "初始密码"}>
                  <input
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    type="password"
                    autoComplete="new-password"
                    className="input-ink w-full font-mono"
                  />
                </Field>
              ) : null}
              {!isResetMode ? (
                <>
                  <Field label="开通状态">
                    <PortalDropdown
                      value={accessStatus}
                      onChange={(value) => setAccessStatus(value as CompanyAccessStatus)}
                      options={ACCESS_STATUSES.map((item) => ({ value: item, label: item }))}
                      className="w-full"
                    />
                  </Field>
                  {mode === "create" && accessStatus === "试用" ? (
                    <Field label="试用天数">
                      <input
                        value={trialDays}
                        onChange={(event) => setTrialDays(event.target.value)}
                        type="number"
                        min={1}
                        max={365}
                        className="input-ink w-full font-mono"
                      />
                    </Field>
                  ) : null}
                  {accessStatus === "试用" ? (
                    <Field label="试用截止">
                      <div className="relative">
                        <CalendarClock
                          size={14}
                          className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-subtle)]"
                        />
                        <input
                          value={trialEndsAt}
                          onChange={(event) => setTrialEndsAt(event.target.value)}
                          type="datetime-local"
                          className="input-ink w-full pr-9 font-mono"
                        />
                      </div>
                    </Field>
                  ) : null}
                  <Field label="备注" className="md:col-span-2">
                    <textarea
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      rows={3}
                      className="input-ink w-full resize-none"
                    />
                  </Field>
                </>
              ) : null}
            </div>

            <div className="mt-6 flex justify-end gap-2 border-t border-[var(--color-hairline)] pt-4">
              <button type="button" onClick={onBack} className="btn-outline">
                取消
              </button>
              <button
                type="button"
                onClick={() =>
                  void onSubmit({
                    companyName,
                    realName,
                    username,
                    phone,
                    password,
                    accessStatus,
                    trialDays,
                    trialEndsAt,
                    note,
                  })
                }
                disabled={busy}
                className="btn-ink disabled:opacity-60"
              >
                {busy ? <Loader2 size={14} className="animate-spin" /> : null}
                {isResetMode ? "重置密码" : "保存"}
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}

function CreateCompanyConfirmDialog({
  form,
  busy,
  onCancel,
  onConfirm,
}: {
  form: CompanyFormState;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const loginAccount = form.username.trim() || form.companyName.trim();

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center px-4 py-6">
      <button
        type="button"
        aria-label="关闭创建确认"
        className="absolute inset-0 bg-[color:hsl(220_14%_10%_/_0.46)] backdrop-blur-[2px]"
        onClick={busy ? undefined : onCancel}
      />
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="create-company-confirm-title"
        className="card-editorial relative z-10 w-full max-w-lg overflow-hidden animate-fade-in-up"
      >
        <div className="flex items-start gap-3 border-b border-[var(--color-hairline)] px-6 py-5">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-[var(--color-warning-wash)] text-[var(--color-warning)]">
            <AlertTriangle size={18} />
          </div>
          <div className="min-w-0">
            <h2 id="create-company-confirm-title" className="text-[20px] font-medium tracking-tight">
              确认创建客户公司
            </h2>
            <p className="mt-1 text-[12px] leading-5 text-[var(--color-ink-muted)]">
              创建后会生成客户公司主体和首个超级管理员账号。
            </p>
          </div>
        </div>
        <div className="space-y-3 px-6 py-5 text-[13px]">
          <ConfirmRow label="公司名称" value={form.companyName || "—"} />
          <ConfirmRow label="登录账号" value={loginAccount || "—"} mono />
          <ConfirmRow label="联系人" value={form.realName || "—"} />
          <ConfirmRow label="开通状态" value={form.accessStatus} />
          {form.accessStatus === "试用" ? (
            <ConfirmRow
              label="试用期限"
              value={form.trialEndsAt ? new Date(form.trialEndsAt).toLocaleString("zh-CN") : `${form.trialDays || 7} 天`}
            />
          ) : null}
        </div>
        <div className="flex justify-end gap-2 border-t border-[var(--color-hairline)] px-6 py-4">
          <button type="button" onClick={onCancel} disabled={busy} className="btn-outline disabled:opacity-60">
            返回检查
          </button>
          <button type="button" onClick={onConfirm} disabled={busy} className="btn-ink disabled:opacity-60">
            {busy ? <Loader2 size={14} className="animate-spin" /> : null}
            确认创建
          </button>
        </div>
      </section>
    </div>
  );
}

function ConfirmRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-md bg-[var(--color-surface-muted)] px-3 py-2.5">
      <span className="shrink-0 text-[var(--color-ink-subtle)]">{label}</span>
      <span className={`min-w-0 text-right text-[var(--color-ink)] ${mono ? "font-mono" : ""}`}>
        {value}
      </span>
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
    <label className={`flex flex-col gap-1.5 ${className ?? ""}`}>
      <span className="label-caps">{label}</span>
      {children}
    </label>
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
    <th className="px-4 py-3 text-[10px] font-medium uppercase tracking-[0.08em] text-[var(--color-ink-subtle)]" style={{ textAlign: align }}>
      {children}
    </th>
  );
}

function TD({
  children,
  align = "left",
  muted = false,
  mono = false,
}: {
  children: ReactNode;
  align?: "left" | "right" | "center";
  muted?: boolean;
  mono?: boolean;
}) {
  return (
    <td
      className={`px-4 py-3.5 ${mono ? "font-mono tabular-nums" : ""}`}
      style={{ textAlign: align, color: muted ? "var(--color-ink-muted)" : "var(--color-ink)" }}
    >
      {children}
    </td>
  );
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="card-flat p-5">
      <span className="label-caps">{label}</span>
      <div className="mt-3 font-display text-[28px] tracking-tight tabular-nums text-[var(--color-ink)]">
        {value}
      </div>
    </div>
  );
}
