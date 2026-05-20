import { apiClient } from "@/shared/lib/api/client";
import type {
  PlatformCompany,
  PlatformCompanyAdminPasswordResetPayload,
  PlatformCompanyCreatePayload,
  PlatformCompanyListResponse,
  PlatformCompanyUpdatePayload,
} from "@/features/admin/types/platform";

const BASE = "/api/v1/platform/companies";

export async function fetchPlatformCompanies(search?: string): Promise<PlatformCompanyListResponse> {
  const res = await apiClient.get<PlatformCompanyListResponse>(BASE, {
    params: search?.trim() ? { search: search.trim() } : undefined,
  });
  return res.data;
}

export async function createPlatformCompany(
  payload: PlatformCompanyCreatePayload
): Promise<PlatformCompany> {
  const res = await apiClient.post<PlatformCompany>(BASE, payload);
  return res.data;
}

export async function updatePlatformCompany(
  id: string,
  payload: PlatformCompanyUpdatePayload
): Promise<PlatformCompany> {
  const res = await apiClient.put<PlatformCompany>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function resetPlatformCompanyAdminPassword(
  id: string,
  payload: PlatformCompanyAdminPasswordResetPayload
): Promise<void> {
  await apiClient.put(`${BASE}/${id}/admin-password`, payload);
}
