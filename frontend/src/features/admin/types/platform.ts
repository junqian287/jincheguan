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
  created_at: string;
  last_login_at: string | null;
}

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
  trial_days?: number;
  trial_ends_at?: string;
  note?: string;
}

export interface PlatformCompanyUpdatePayload {
  company_name?: string;
  access_status?: CompanyAccessStatus;
  trial_ends_at?: string;
  note?: string;
}

export interface PlatformCompanyAdminPasswordResetPayload {
  password: string;
}
