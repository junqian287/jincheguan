export type UserRole = "超级管理员" | "用户";
export type UserStatus = "启用" | "停用";

export interface User {
  id: string;
  tenant_id: string | null;
  username: string;
  phone: string | null;
  real_name: string;
  role: UserRole;
  status: UserStatus;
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
  status: UserStatus;
}

export interface UserUpdatePayload {
  phone?: string;
  real_name?: string;
  role?: UserRole;
  status?: UserStatus;
}

export interface ResetPasswordPayload {
  password: string;
}

export interface ProfileUpdatePayload {
  phone?: string;
  real_name?: string;
}

export interface PasswordUpdatePayload {
  current_password: string;
  new_password: string;
}
