import { apiClient } from "@/shared/lib/api/client";
import type {
  ResetPasswordPayload,
  User,
  UserCreatePayload,
  UserListResponse,
  UserUpdatePayload,
} from "@/shared/auth/types/user";

const BASE = "/api/v1/users";

export async function fetchUsers(search?: string): Promise<UserListResponse> {
  const res = await apiClient.get<UserListResponse>(BASE, {
    params: search?.trim() ? { search: search.trim() } : undefined,
  });
  return res.data;
}

export async function createUser(payload: UserCreatePayload): Promise<User> {
  const res = await apiClient.post<User>(BASE, payload);
  return res.data;
}

export async function updateUser(id: string, payload: UserUpdatePayload): Promise<User> {
  const res = await apiClient.put<User>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function resetUserPassword(id: string, payload: ResetPasswordPayload): Promise<void> {
  await apiClient.put(`${BASE}/${id}/reset-password`, payload);
}
