import { apiClient, withIdempotency } from "@/shared/lib/api/client";
import type {
  LoginPayload,
  LoginResponse,
  RegisterPayload,
} from "@/shared/auth/types/auth";
import type {
  PasswordUpdatePayload,
  ProfileUpdatePayload,
  User,
} from "@/shared/auth/types/user";

const BASE = "/api/v1/auth";

export async function login(payload: LoginPayload): Promise<LoginResponse> {
  const res = await apiClient.post<LoginResponse>(`${BASE}/login`, payload);
  return res.data;
}

export async function register(payload: RegisterPayload): Promise<LoginResponse> {
  const res = await apiClient.post<LoginResponse>(
    `${BASE}/register`,
    payload,
    withIdempotency("auth:register")
  );
  return res.data;
}

export async function fetchMe(): Promise<User> {
  const res = await apiClient.get<User>(`${BASE}/me`);
  return res.data;
}

export async function updateProfile(payload: ProfileUpdatePayload): Promise<User> {
  const res = await apiClient.put<User>(`${BASE}/profile`, payload);
  return res.data;
}

export async function updatePassword(payload: PasswordUpdatePayload): Promise<void> {
  await apiClient.put(`${BASE}/password`, payload);
}

export async function logout(): Promise<void> {
  await apiClient.post(`${BASE}/logout`);
}
