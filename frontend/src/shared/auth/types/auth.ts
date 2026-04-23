import type { User } from "@/shared/auth/types/user";

export interface LoginPayload {
  username: string;
  password: string;
}

export interface RegisterPayload {
  company_name: string;
  username: string;
  phone?: string;
  password: string;
  real_name: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}
