import type { CompanyAccessStatus, CompanyAccessSummary, UserStatus } from "@/shared/auth/types/user";

export interface PlatformCompany {
  id: string;
  company_name: string | null;
  admin_user_id: string;
  username: string;
  phone: string | null;
  real_name: string;
  user_status: UserStatus;
  access: CompanyAccessSummary;
  assistant_key: PlatformCompanyAssistantKey;
  created_at: string;
  last_login_at: string | null;
}

export interface PlatformCompanyAssistantKey {
  configured: boolean;
  preview: string | null;
  provider: AssistantProvider;
  base_url: string | null;
  model: string | null;
  source: "company_settings" | "none";
}

export type AssistantProvider = "dashscope" | "deepseek" | "kimi" | "claude" | "custom_openai";

export interface PlatformCompanyListResponse {
  total: number;
  items: PlatformCompany[];
}

export interface PlatformCompanyCreatePayload {
  company_name: string;
  username?: string;
  phone?: string;
  password: string;
  real_name: string;
  access_status: CompanyAccessStatus;
  service_days?: number;
  service_expires_at?: string;
  note?: string;
}

export interface PlatformCompanyUpdatePayload {
  company_name?: string;
  access_status?: CompanyAccessStatus;
  service_expires_at?: string;
  note?: string;
}

export interface PlatformCompanyAdminPasswordResetPayload {
  password: string;
}

export interface PlatformCompanyAssistantKeyPayload {
  assistant_api_key?: string | null;
  assistant_provider?: AssistantProvider | null;
  assistant_base_url?: string | null;
  assistant_model?: string | null;
  clear_assistant_api_key?: boolean;
}

export interface PlatformCompanyAssistantKeyTestPayload {
  assistant_api_key?: string | null;
  assistant_provider?: AssistantProvider | null;
  assistant_base_url?: string | null;
  assistant_model?: string | null;
  use_saved_key?: boolean;
}

export interface PlatformCompanyAssistantKeyTestResult {
  ok: boolean;
  message: string;
}
