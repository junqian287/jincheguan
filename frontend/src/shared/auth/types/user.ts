export type PermissionCode =
  | "users.manage"
  | "warehouses.manage"
  | "business_settings.manage"
  | "audit.view"
  | "inventory.manage"
  | "counterparties.manage"
  | "purchase.manage"
  | "purchase.submit"
  | "purchase.approve"
  | "sales.manage"
  | "finance.manage"
  | "accounts.manage"
  | "inspection.manage"
  | "cost.view"
  | "profit.view";

export type UserRole = "超级管理员" | "店长" | "销售" | "财务" | "仓管";
export type UserStatus = "启用" | "停用";
export type CompanyAccessStatus = "正式" | "停用";

export interface CompanyAccessSummary {
  status: CompanyAccessStatus;
  service_started_at: string | null;
  service_expires_at: string | null;
  activated_at: string | null;
  suspended_at: string | null;
  note: string | null;
}

export interface User {
  id: string;
  tenant_id: string | null;
  company_id: string;
  company_name: string | null;
  username: string;
  phone: string | null;
  real_name: string;
  role: UserRole;
  is_company_admin: boolean;
  is_platform_admin: boolean;
  permissions: PermissionCode[];
  status: UserStatus;
  company_access: CompanyAccessSummary | null;
  avatar_url: string | null;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserListResponse {
  total: number;
  items: User[];
}

export interface UserCreatePayload {
  username: string;
  phone?: string;
  password: string;
  real_name: string;
  role: UserRole;
  permissions?: PermissionCode[];
  status: UserStatus;
}

export interface UserUpdatePayload {
  phone?: string;
  real_name?: string;
  role?: UserRole;
  permissions?: PermissionCode[];
  status?: UserStatus;
}

export interface ResetPasswordPayload {
  password: string;
}

export interface ProfileUpdatePayload {
  phone?: string;
  real_name?: string;
  company_name?: string;
  avatar_url?: string | null;
}

export interface PasswordUpdatePayload {
  current_password: string;
  new_password: string;
}
