"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  Building2,
  CalendarClock,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { PortalDropdown } from "@/shared/ui";
import {
  useCreatePlatformCompany,
  useDeletePlatformCompany,
  usePlatformCompanies,
  usePlatformCompanyAssistantKey,
  useResetPlatformCompanyAdminPassword,
  useTestPlatformCompanyAssistantKey,
  useUpdatePlatformCompany,
  useUpdatePlatformCompanyAssistantKey,
} from "@/features/platform/usePlatformCompanies";
import type {
  AssistantProvider,
  PlatformCompany,
  PlatformCompanyAssistantKeyPayload,
  PlatformCompanyAssistantKeyTestPayload,
  PlatformCompanyAssistantKeyTestResult,
} from "@/features/platform/types";
import type { CompanyAccessStatus } from "@/shared/auth/types/user";

const ACCESS_STATUSES: CompanyAccessStatus[] = ["试用", "正式", "停用"];
const DEFAULT_PASSWORD = "Owner-pass-2026";
const ASSISTANT_PROVIDER_OPTIONS: Array<{
  value: AssistantProvider;
  label: string;
  defaultBaseUrl: string;
  defaultModel: string;
}> = [
  {
    value: "dashscope",
    label: "通义 / DashScope",
    defaultBaseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    defaultModel: "qwen-plus-latest",
  },
  {
    value: "deepseek",
    label: "DeepSeek",
    defaultBaseUrl: "https://api.deepseek.com",
    defaultModel: "deepseek-v4-flash",
  },
  {
    value: "kimi",
    label: "Kimi / Moonshot",
    defaultBaseUrl: "https://api.moonshot.cn/v1",
    defaultModel: "kimi-k2.5",
  },
  {
    value: "claude",
    label: "Claude / Anthropic",
    defaultBaseUrl: "https://api.anthropic.com",
    defaultModel: "claude-sonnet-4-6",
  },
  {
    value: "custom_openai",
    label: "自定义 OpenAI-compatible",
    defaultBaseUrl: "",
    defaultModel: "",
  },
];
const ASSISTANT_PROVIDER_LABELS: Record<AssistantProvider, string> = {
  dashscope: "通义",
  deepseek: "DeepSeek",
  kimi: "Kimi",
  claude: "Claude",
  custom_openai: "自定义",
};

type DialogMode = "create" | "edit" | "reset" | "key" | "delete";
type DialogState =
  | { open: false; mode: DialogMode; company: null }
  | { open: true; mode: DialogMode; company: PlatformCompany | null };
type AssistantModelForm = {
  provider: AssistantProvider;
  baseUrl: string;
  model: string;
};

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

function formatDateTime(value: string | null) {
  if (!value) return "-";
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
  return "pill pill-warning";
}

function getAssistantProviderDefaults(provider: AssistantProvider) {
  return (
    ASSISTANT_PROVIDER_OPTIONS.find((item) => item.value === provider) ??
    ASSISTANT_PROVIDER_OPTIONS[0]
  );
}

function getKeyStatusLabel(company: PlatformCompany) {
  const providerLabel = ASSISTANT_PROVIDER_LABELS[company.assistant_key.provider];
  if (company.assistant_key.configured) {
    return company.assistant_key.preview
      ? `${providerLabel} ${company.assistant_key.preview}`
      : `${providerLabel} 已配置`;
  }
  return `${providerLabel} 未配置`;
}

function getKeyStatusTone(company: PlatformCompany) {
  if (company.assistant_key.configured) return "pill pill-success";
  return "pill";
}

export function CompaniesPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<DialogState>({ open: false, mode: "create", company: null });
  const { data, isLoading } = usePlatformCompanies(search);
  const createMutation = useCreatePlatformCompany();
  const updateMutation = useUpdatePlatformCompany();
  const deleteMutation = useDeletePlatformCompany();
  const resetPasswordMutation = useResetPlatformCompanyAdminPassword();
  const updateKeyMutation = useUpdatePlatformCompanyAssistantKey();
  const testKeyMutation = useTestPlatformCompanyAssistantKey();
  const companies = useMemo(() => data?.items ?? [], [data]);
  const stats = useMemo(
    () => ({
      total: companies.length,
      trial: companies.filter((item) => item.access.status === "试用").length,
      active: companies.filter((item) => item.access.status === "正式").length,
      suspended: companies.filter((item) => item.access.status === "停用").length,
      keyed: companies.filter((item) => item.assistant_key.configured).length,
    }),
    [companies]
  );

  async function handleSubmit(form: CompanyFormState) {
    if (dialog.mode === "create") {
      await createMutation.mutateAsync({
        company_name: form.companyName,
        username: form.username.trim() || form.companyName.trim(),
        phone: form.phone || undefined,
        password: form.password,
        real_name: form.realName,
        access_status: form.accessStatus,
        trial_days: form.accessStatus === "试用" ? Number(form.trialDays || 7) : undefined,
        trial_ends_at:
          form.accessStatus === "试用" ? fromDateTimeLocal(form.trialEndsAt) : undefined,
        note: form.note || undefined,
      });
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

  async function handleDelete(company: PlatformCompany) {
    await deleteMutation.mutateAsync(company.id);
    setDialog({ open: false, mode: "create", company: null });
  }

  async function handleKeySubmit(
    company: PlatformCompany,
    key: string,
    clear: boolean,
    config: AssistantModelForm
  ) {
    const normalizedKey = key.trim();
    const payload: PlatformCompanyAssistantKeyPayload = {
      assistant_provider: config.provider,
      assistant_base_url: config.baseUrl || null,
      assistant_model: config.model || null,
    };
    if (clear) {
      payload.clear_assistant_api_key = true;
    } else if (normalizedKey) {
      payload.assistant_api_key = normalizedKey;
    }
    await updateKeyMutation.mutateAsync({
      id: company.id,
      payload,
    });
    setDialog({ open: false, mode: "create", company: null });
  }

  async function handleKeyTest(
    company: PlatformCompany,
    key: string,
    useSavedKey: boolean,
    config: AssistantModelForm
  ): Promise<PlatformCompanyAssistantKeyTestResult> {
    const normalizedKey = key.trim();
    const payload: PlatformCompanyAssistantKeyTestPayload = {
      assistant_provider: config.provider,
      assistant_base_url: config.baseUrl || null,
      assistant_model: config.model || null,
    };
    if (normalizedKey) {
      payload.assistant_api_key = normalizedKey;
    } else {
      payload.use_saved_key = useSavedKey;
    }
    return await testKeyMutation.mutateAsync({
      id: company.id,
      payload,
    });
  }

  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header className="flex flex-col gap-4 border-b border-[var(--color-hairline)] px-6 pb-6 pt-8 sm:flex-row sm:items-end sm:justify-between sm:px-10 lg:px-14">
        <div>
          <p className="label-caps mb-2">Platform</p>
          <h1 className="text-4xl tracking-tight">客户公司管理</h1>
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
          <section className="grid gap-3 sm:grid-cols-5">
            <StatCard label="客户公司" value={stats.total} />
            <StatCard label="试用中" value={stats.trial} />
            <StatCard label="正式开通" value={stats.active} />
            <StatCard label="已停用" value={stats.suspended} />
            <StatCard label="已配 Key" value={stats.keyed} />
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
              <div className="flex items-center gap-2 self-end sm:ml-auto">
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
              <table className="w-full min-w-[1180px] text-[13px]">
                <thead>
                  <tr className="border-b border-[var(--color-hairline)] bg-[var(--color-surface-muted)]">
                    <TH>公司</TH>
                    <TH>管理员</TH>
                    <TH>登录账号</TH>
                    <TH>访问状态</TH>
                    <TH>Agent Key</TH>
                    <TH>试用截止</TH>
                    <TH>最后登录</TH>
                    <TH align="right">操作</TH>
                  </tr>
                </thead>
                <tbody>
                  {isLoading ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-20 text-center">
                        <Loader2 size={18} className="mx-auto animate-spin text-[var(--color-ink-subtle)]" />
                      </td>
                    </tr>
                  ) : companies.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="px-4 py-20 text-center text-[var(--color-ink-subtle)]">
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
                            {company.phone || "-"}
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
                        <TD>
                          <span className={getKeyStatusTone(company)}>
                            <span className="dot" />
                            {getKeyStatusLabel(company)}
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
                              onClick={() => setDialog({ open: true, mode: "key", company })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                            >
                              Agent Key
                            </button>
                            <button
                              type="button"
                              onClick={() => setDialog({ open: true, mode: "reset", company })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                              style={{ color: "var(--color-warning)" }}
                            >
                              重置管理员
                            </button>
                            <button
                              type="button"
                              onClick={() => setDialog({ open: true, mode: "delete", company })}
                              className="btn-ghost h-7 px-2 text-[12px]"
                              style={{ color: "var(--color-danger)" }}
                            >
                              <Trash2 size={12} />
                              删除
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

      {dialog.open && dialog.mode !== "key" && dialog.mode !== "delete" ? (
        <CompanyFormDialog
          mode={dialog.mode}
          company={dialog.company}
          busy={createMutation.isPending || updateMutation.isPending || resetPasswordMutation.isPending}
          onClose={() => setDialog({ open: false, mode: "create", company: null })}
          onSubmit={handleSubmit}
        />
      ) : null}
      {dialog.open && dialog.mode === "key" && dialog.company ? (
        <AssistantKeyDialog
          company={dialog.company}
          busy={updateKeyMutation.isPending}
          testing={testKeyMutation.isPending}
          onClose={() => setDialog({ open: false, mode: "create", company: null })}
          onSubmit={handleKeySubmit}
          onTest={handleKeyTest}
        />
      ) : null}
      {dialog.open && dialog.mode === "delete" && dialog.company ? (
        <DeleteCompanyDialog
          company={dialog.company}
          busy={deleteMutation.isPending}
          onClose={() => setDialog({ open: false, mode: "create", company: null })}
          onConfirm={handleDelete}
        />
      ) : null}
    </div>
  );
}

function CompanyFormDialog({
  mode,
  company,
  busy,
  onClose,
  onSubmit,
}: {
  mode: Exclude<DialogMode, "key" | "delete">;
  company: PlatformCompany | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (form: CompanyFormState) => Promise<void>;
}) {
  const [companyName, setCompanyName] = useState(company?.company_name ?? "");
  const [realName, setRealName] = useState(company?.real_name ?? "");
  const [username, setUsername] = useState(company?.username ?? "");
  const [usernameTouched, setUsernameTouched] = useState(false);
  const [phone, setPhone] = useState(company?.phone ?? "");
  const [password, setPassword] = useState(DEFAULT_PASSWORD);
  const [showPassword, setShowPassword] = useState(false);
  const [accessStatus, setAccessStatus] = useState<CompanyAccessStatus>(company?.access.status ?? "试用");
  const [trialDays, setTrialDays] = useState("7");
  const [trialEndsAt, setTrialEndsAt] = useState(toDateTimeLocal(company?.access.trial_ends_at ?? null));
  const [note, setNote] = useState(company?.access.note ?? "");
  const isResetMode = mode === "reset";
  const isCreateMode = mode === "create";

  useEffect(() => {
    setCompanyName(company?.company_name ?? "");
    setRealName(company?.real_name ?? "");
    setUsername(company?.username ?? "");
    setUsernameTouched(false);
    setPhone(company?.phone ?? "");
    setPassword(DEFAULT_PASSWORD);
    setShowPassword(false);
    setAccessStatus(company?.access.status ?? "试用");
    setTrialDays("7");
    setTrialEndsAt(toDateTimeLocal(company?.access.trial_ends_at ?? null));
    setNote(company?.access.note ?? "");
  }, [company, mode]);

  function handleCompanyNameChange(value: string) {
    setCompanyName(value);
    if (isCreateMode && !usernameTouched) {
      setUsername(value);
    }
  }

  function handleSave() {
    const normalizedCompanyName = companyName.trim();
    const normalizedRealName = realName.trim();
    const normalizedUsername = username.trim();
    const normalizedPhone = phone.trim();
    const normalizedPassword = password.trim();
    const normalizedNote = note.trim();

    if (!isResetMode && !normalizedCompanyName) {
      toast.error("请填写公司名称");
      return;
    }
    if (isCreateMode && !normalizedRealName) {
      toast.error("请填写联系人");
      return;
    }
    if (isCreateMode && !normalizedUsername) {
      toast.error("请填写登录账号");
      return;
    }
    if ((isCreateMode || isResetMode) && !normalizedPassword) {
      toast.error(isResetMode ? "请填写新密码" : "请填写初始密码");
      return;
    }

    void onSubmit({
      companyName: normalizedCompanyName,
      realName: normalizedRealName,
      username: normalizedUsername,
      phone: normalizedPhone,
      password: normalizedPassword,
      accessStatus,
      trialDays: trialDays.trim(),
      trialEndsAt,
      note: normalizedNote,
    });
  }

  const titleMap: Record<
    Exclude<DialogMode, "key" | "delete">,
    { title: string; description: string }
  > = {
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

  return (
    <Modal onClose={onClose}>
      <div className="flex items-start gap-3 border-b border-[var(--color-hairline)] px-6 py-5">
        <div
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md"
          style={{
            backgroundColor: isResetMode ? "var(--color-warning-wash)" : "var(--color-accent-wash)",
            color: isResetMode ? "var(--color-warning)" : "var(--color-accent-pressed)",
          }}
        >
          {isResetMode ? <KeyRound size={18} /> : <Building2 size={18} />}
        </div>
        <div>
          <h2 className="text-[22px] font-medium tracking-tight">{titleMap[mode].title}</h2>
          <p className="mt-1.5 text-[12px] text-[var(--color-ink-muted)]">
            {titleMap[mode].description}
          </p>
        </div>
      </div>

      <div className="px-6 py-5">
        <div className="grid gap-4 md:grid-cols-2">
          <Field label="公司名称" required={!isResetMode}>
            <input
              value={companyName}
              onChange={(event) => handleCompanyNameChange(event.target.value)}
              disabled={isResetMode}
              placeholder="客户公司名称"
              className="input-ink w-full disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
            />
          </Field>
          <Field label="联系人" required={isCreateMode}>
            <input
              value={realName}
              onChange={(event) => setRealName(event.target.value)}
              disabled={!isCreateMode}
              placeholder="首个超级管理员姓名"
              className="input-ink w-full disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
            />
          </Field>
          <Field label="登录账号" required={isCreateMode}>
            <input
              value={username}
              onChange={(event) => {
                setUsername(event.target.value);
                setUsernameTouched(true);
              }}
              disabled={!isCreateMode}
              autoComplete="username"
              placeholder="客户管理员登录账号"
              className="input-ink w-full font-mono disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
            />
          </Field>
          <Field label="手机号">
            <input
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              disabled={!isCreateMode}
              type="tel"
              className="input-ink w-full font-mono disabled:cursor-not-allowed disabled:bg-[var(--color-surface-muted)]"
            />
          </Field>
          {isCreateMode || isResetMode ? (
            <Field label={isResetMode ? "新密码" : "初始密码"} required>
              <div className="relative">
                <input
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  placeholder={isResetMode ? "新的登录密码" : "初始登录密码"}
                  className="input-ink w-full pr-10 font-mono"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  className="absolute right-2 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-[var(--color-ink-subtle)] transition-colors hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                  aria-label={showPassword ? "隐藏密码" : "显示密码"}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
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
              {isCreateMode && accessStatus === "试用" ? (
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

        {isCreateMode ? (
          <div className="mt-5 flex gap-3 rounded-md border border-[var(--color-warning-border)] bg-[var(--color-warning-wash)] p-3 text-[12px] leading-5 text-[var(--color-warning)]">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" />
            创建后会立即开通客户公司和首个超级管理员账号。
          </div>
        ) : null}

        <div className="mt-6 flex justify-end gap-2 border-t border-[var(--color-hairline)] pt-4">
          <button type="button" onClick={onClose} className="btn-outline">
            取消
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={busy}
            className="btn-ink disabled:opacity-60"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : null}
            {isResetMode ? "重置密码" : "保存"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function DeleteCompanyDialog({
  company,
  busy,
  onClose,
  onConfirm,
}: {
  company: PlatformCompany;
  busy: boolean;
  onClose: () => void;
  onConfirm: (company: PlatformCompany) => Promise<void>;
}) {
  const expectedName = (company.company_name || company.username).trim();
  const [confirmText, setConfirmText] = useState("");
  const canConfirm = confirmText.trim() === expectedName;

  function handleConfirm() {
    if (!canConfirm) {
      toast.error("请输入完整公司名称");
      return;
    }
    void onConfirm(company);
  }

  return (
    <Modal onClose={onClose} maxWidth="max-w-lg">
      <div className="flex items-start gap-3 border-b border-[var(--color-hairline)] px-6 py-5">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-[var(--color-danger-wash)] text-[var(--color-danger)]">
          <Trash2 size={18} />
        </div>
        <div className="min-w-0">
          <h2 className="text-[22px] font-medium tracking-tight">删除客户公司</h2>
          <p className="mt-1.5 truncate text-[12px] text-[var(--color-ink-muted)]">
            {expectedName}
          </p>
        </div>
      </div>

      <div className="px-6 py-5">
        <div className="flex gap-3 rounded-md border border-[var(--color-danger)] bg-[var(--color-danger-wash)] p-3 text-[12px] leading-5 text-[var(--color-danger)]">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          只允许删除未产生业务数据的客户公司。已有业务数据时，请改为停用。
        </div>

        <Field label="确认公司名称" className="mt-4" required>
          <input
            value={confirmText}
            onChange={(event) => setConfirmText(event.target.value)}
            className="input-ink w-full"
            placeholder={expectedName}
          />
        </Field>

        <div className="mt-6 flex justify-end gap-2 border-t border-[var(--color-hairline)] pt-4">
          <button type="button" onClick={onClose} className="btn-outline">
            取消
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={busy || !canConfirm}
            className="btn-ink disabled:opacity-60"
            style={{ backgroundColor: "var(--color-danger)" }}
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : null}
            确认删除
          </button>
        </div>
      </div>
    </Modal>
  );
}

function AssistantKeyDialog({
  company,
  busy,
  testing,
  onClose,
  onSubmit,
  onTest,
}: {
  company: PlatformCompany;
  busy: boolean;
  testing: boolean;
  onClose: () => void;
  onSubmit: (
    company: PlatformCompany,
    key: string,
    clear: boolean,
    config: AssistantModelForm
  ) => Promise<void>;
  onTest: (
    company: PlatformCompany,
    key: string,
    useSavedKey: boolean,
    config: AssistantModelForm
  ) => Promise<PlatformCompanyAssistantKeyTestResult>;
}) {
  const { data, isLoading } = usePlatformCompanyAssistantKey(company.id, true);
  const [key, setKey] = useState("");
  const [provider, setProvider] = useState<AssistantProvider>(company.assistant_key.provider);
  const [baseUrl, setBaseUrl] = useState(company.assistant_key.base_url ?? "");
  const [model, setModel] = useState(company.assistant_key.model ?? "");
  const [clear, setClear] = useState(false);
  const [testResult, setTestResult] = useState<PlatformCompanyAssistantKeyTestResult | null>(null);
  const status = data ?? company.assistant_key;
  const providerDefaults = getAssistantProviderDefaults(provider);
  const normalizedConfig: AssistantModelForm = {
    provider,
    baseUrl: baseUrl.trim(),
    model: model.trim(),
  };
  const configChanged =
    provider !== status.provider ||
    normalizedConfig.baseUrl !== (status.base_url ?? "").trim() ||
    normalizedConfig.model !== (status.model ?? "").trim();
  const canSubmit = clear || key.trim().length > 0 || configChanged;
  const canTestSavedKey = !key.trim() && status.configured && !isLoading;
  const canTest = !clear && (key.trim().length > 0 || canTestSavedKey);

  useEffect(() => {
    const nextStatus = data ?? company.assistant_key;
    const nextDefaults = getAssistantProviderDefaults(nextStatus.provider);
    setKey("");
    setProvider(nextStatus.provider);
    setBaseUrl(nextStatus.base_url ?? nextDefaults.defaultBaseUrl);
    setModel(nextStatus.model ?? nextDefaults.defaultModel);
    setClear(false);
    setTestResult(null);
  }, [company.assistant_key, company.id, data]);

  function handleProviderChange(nextProvider: AssistantProvider) {
    const nextDefaults = getAssistantProviderDefaults(nextProvider);
    setProvider(nextProvider);
    setBaseUrl(nextDefaults.defaultBaseUrl);
    setModel(nextDefaults.defaultModel);
    setTestResult(null);
  }

  function validateModelConfig() {
    if (provider === "custom_openai" && !normalizedConfig.baseUrl) {
      toast.error("自定义模型请填写 Base URL");
      return false;
    }
    if (provider === "custom_openai" && !normalizedConfig.model) {
      toast.error("自定义模型请填写模型名称");
      return false;
    }
    return true;
  }

  function handleSave() {
    if (!validateModelConfig()) return;
    void onSubmit(company, key, clear, normalizedConfig);
  }

  async function handleTest() {
    if (!validateModelConfig()) return;
    const normalizedKey = key.trim();
    if (!normalizedKey && !status.configured) {
      setTestResult({ ok: false, message: "请先填写 Agent Key" });
      return;
    }
    try {
      const result = await onTest(
        company,
        normalizedKey,
        !normalizedKey && status.configured,
        normalizedConfig
      );
      setTestResult(result);
    } catch (err) {
      const message = err instanceof Error ? err.message : "连通性测试失败";
      setTestResult({ ok: false, message });
      toast.error(message);
    }
  }

  return (
    <Modal onClose={onClose} maxWidth="max-w-2xl">
      <div className="flex items-start gap-3 border-b border-[var(--color-hairline)] px-6 py-5">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-[var(--color-accent-wash)] text-[var(--color-accent-pressed)]">
          <KeyRound size={18} />
        </div>
        <div className="min-w-0">
          <h2 className="truncate text-[22px] font-medium tracking-tight">Agent Key</h2>
          <p className="mt-1.5 truncate text-[12px] text-[var(--color-ink-muted)]">
            {company.company_name || company.username}
          </p>
        </div>
      </div>
      <div className="px-6 py-5">
        <div className="mb-4 flex flex-wrap gap-2 text-[12px]">
          {isLoading ? (
            <span className="pill">加载中</span>
          ) : (
            <span
              className={
                status.configured
                  ? "pill pill-success"
                  : "pill"
              }
            >
              <span className="dot" />
              {status.configured
                ? status.preview
                  ? `专属 Key ${status.preview}`
                  : "专属 Key"
                : "未配置"}
            </span>
          )}
          <span className="pill">{ASSISTANT_PROVIDER_LABELS[status.provider]}</span>
          {status.model ? <span className="pill">{status.model}</span> : null}
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <Field label="模型供应商">
            <select
              value={provider}
              onChange={(event) => handleProviderChange(event.target.value as AssistantProvider)}
              className="input-ink w-full"
            >
              {ASSISTANT_PROVIDER_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="模型名称">
            <input
              value={model}
              onChange={(event) => {
                setModel(event.target.value);
                setTestResult(null);
              }}
              className="input-ink w-full font-mono"
              placeholder={providerDefaults.defaultModel || "如 gpt-4o-mini"}
            />
          </Field>
        </div>

        <Field label="Base URL" className="mt-4">
          <input
            value={baseUrl}
            onChange={(event) => {
              setBaseUrl(event.target.value);
              setTestResult(null);
            }}
            className="input-ink w-full font-mono"
            placeholder={providerDefaults.defaultBaseUrl || "https://example.com/v1"}
          />
        </Field>

        <Field label="Agent API Key" className="mt-4">
          <input
            value={key}
            onChange={(event) => {
              setKey(event.target.value);
              setClear(false);
              setTestResult(null);
            }}
            disabled={clear}
            type="password"
            autoComplete="new-password"
            className="input-ink w-full font-mono disabled:opacity-60"
            placeholder={status.configured ? "留空则保留当前 Key" : "粘贴新的 Key"}
          />
        </Field>

        {testResult ? (
          <div
            className={`mt-3 rounded-md border px-3 py-2 text-[12px] leading-5 ${
              testResult.ok
                ? "border-[var(--color-success)] bg-[var(--color-success-wash)] text-[var(--color-success)]"
                : "border-[var(--color-danger)] bg-[var(--color-danger-wash)] text-[var(--color-danger)]"
            }`}
          >
            {testResult.message}
          </div>
        ) : null}

        {status.configured ? (
          <label className="mt-4 flex items-center gap-2 text-[13px] text-[var(--color-ink-muted)]">
            <input
              type="checkbox"
              checked={clear}
              onChange={(event) => {
                setClear(event.target.checked);
                if (event.target.checked) setKey("");
                setTestResult(null);
              }}
            />
            清空后台保存的 Agent Key（保留模型配置）
          </label>
        ) : null}

        <div className="mt-6 flex justify-end gap-2 border-t border-[var(--color-hairline)] pt-4">
          <button type="button" onClick={onClose} className="btn-outline">
            取消
          </button>
          <button
            type="button"
            onClick={() => void handleTest()}
            disabled={testing || !canTest}
            className="btn-outline disabled:opacity-60"
          >
            {testing ? <Loader2 size={14} className="animate-spin" /> : null}
            测试连通性
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={busy || !canSubmit}
            className="btn-ink disabled:opacity-60"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : null}
            保存配置
          </button>
        </div>
      </div>
    </Modal>
  );
}

function Modal({
  children,
  onClose,
  maxWidth = "max-w-4xl",
}: {
  children: ReactNode;
  onClose: () => void;
  maxWidth?: string;
}) {
  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center px-4 py-6">
      <button
        type="button"
        aria-label="关闭弹窗"
        className="absolute inset-0 bg-[color:hsl(220_14%_10%_/_0.46)] backdrop-blur-[2px]"
        onClick={onClose}
      />
      <section
        role="dialog"
        aria-modal="true"
        className={`card-editorial relative z-10 max-h-[88vh] w-full ${maxWidth} overflow-auto animate-fade-in-up`}
      >
        {children}
      </section>
    </div>
  );
}

function Field({
  label,
  children,
  className,
  required = false,
}: {
  label: string;
  children: ReactNode;
  className?: string;
  required?: boolean;
}) {
  return (
    <label className={className}>
      <span className="label-caps">
        {label}
        {required ? <span className="ml-0.5 text-[var(--color-danger)]">*</span> : null}
      </span>
      <div className="mt-2">{children}</div>
    </label>
  );
}

function StatCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card-flat p-5">
      <div className="label-caps">{label}</div>
      <div className="mt-3 text-[26px] font-semibold tracking-tight text-[var(--color-ink)]">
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
  align?: "left" | "right";
}) {
  const alignClass = align === "right" ? "text-right" : "text-left";
  return (
    <th
      className={`px-4 py-3 ${alignClass} text-[11px] font-semibold uppercase tracking-[0.08em] text-[var(--color-ink-subtle)]`}
    >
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
  align?: "left" | "right";
  muted?: boolean;
  mono?: boolean;
}) {
  const alignClass = align === "right" ? "text-right" : "text-left";
  return (
    <td
      className={`px-4 py-4 align-middle ${alignClass} ${muted ? "text-[var(--color-ink-muted)]" : "text-[var(--color-ink)]"} ${
        mono ? "font-mono text-[12px]" : ""
      }`}
    >
      {children}
    </td>
  );
}
