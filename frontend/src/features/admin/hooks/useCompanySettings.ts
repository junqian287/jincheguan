"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  fetchCompanySettings,
  updateCompanySettings,
} from "@/features/admin/api/company-settings";
import type { CompanySettingsPayload } from "@/features/admin/types/company-settings";

export const COMPANY_SETTINGS_KEY = "companySettings";

export function useCompanySettings(enabled = true) {
  return useQuery({
    queryKey: [COMPANY_SETTINGS_KEY],
    queryFn: fetchCompanySettings,
    enabled,
  });
}

export function useUpdateCompanySettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: CompanySettingsPayload) => updateCompanySettings(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [COMPANY_SETTINGS_KEY] });
      qc.invalidateQueries({ queryKey: ["financialMeta"] });
      toast.success("经营参数已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
