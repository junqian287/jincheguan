import { apiClient } from "@/shared/lib/api/client";
import type {
  PlatformCompany,
  PlatformCompanyAdminPasswordResetPayload,
  PlatformCompanyAssistantKey,
  PlatformCompanyAssistantKeyPayload,
  PlatformCompanyAssistantKeyTestPayload,
  PlatformCompanyAssistantKeyTestResult,
  PlatformCompanyCreatePayload,
  PlatformCompanyListResponse,
  PlatformCompanyUpdatePayload,
} from "@/features/platform/types";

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

export async function deletePlatformCompany(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function resetPlatformCompanyAdminPassword(
  id: string,
  payload: PlatformCompanyAdminPasswordResetPayload
): Promise<void> {
  await apiClient.put(`${BASE}/${id}/admin-password`, payload);
}

export async function fetchPlatformCompanyAssistantKey(
  id: string
): Promise<PlatformCompanyAssistantKey> {
  const res = await apiClient.get<PlatformCompanyAssistantKey>(`${BASE}/${id}/assistant-key`);
  return res.data;
}

export async function updatePlatformCompanyAssistantKey(
  id: string,
  payload: PlatformCompanyAssistantKeyPayload
): Promise<PlatformCompanyAssistantKey> {
  const res = await apiClient.put<PlatformCompanyAssistantKey>(
    `${BASE}/${id}/assistant-key`,
    payload
  );
  return res.data;
}

export async function testPlatformCompanyAssistantKey(
  id: string,
  payload: PlatformCompanyAssistantKeyTestPayload
): Promise<PlatformCompanyAssistantKeyTestResult> {
  const res = await apiClient.post<PlatformCompanyAssistantKeyTestResult>(
    `${BASE}/${id}/assistant-key/test`,
    payload
  );
  return res.data;
}
