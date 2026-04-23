import { apiClient } from "@/shared/lib/api/client";
import type {
  CompanySettings,
  CompanySettingsPayload,
} from "@/features/admin/types/company-settings";

const BASE = "/api/v1/company-settings";

export async function fetchCompanySettings(): Promise<CompanySettings> {
  const res = await apiClient.get<CompanySettings>(BASE);
  return res.data;
}

export async function updateCompanySettings(
  payload: CompanySettingsPayload
): Promise<CompanySettings> {
  const res = await apiClient.put<CompanySettings>(BASE, payload);
  return res.data;
}
