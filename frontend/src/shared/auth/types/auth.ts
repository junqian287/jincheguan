import type { User } from "@/shared/auth/types/user";

export interface LoginPayload {
  username: string;
  password: string;
}

export interface LoginResponse {
  user: User;
}
