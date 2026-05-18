"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createPlatformCompany,
  fetchPlatformCompanies,
  updatePlatformCompany,
} from "@/features/admin/api/platform";
import type {
  PlatformCompanyCreatePayload,
  PlatformCompanyUpdatePayload,
} from "@/features/admin/types/platform";

export const PLATFORM_COMPANIES_KEY = "platformCompanies";

export function usePlatformCompanies(search?: string, enabled = true) {
  return useQuery({
    queryKey: [PLATFORM_COMPANIES_KEY, search ?? ""],
    queryFn: () => fetchPlatformCompanies(search),
    enabled,
  });
}

function useInvalidatePlatformCompanies() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [PLATFORM_COMPANIES_KEY] });
  };
}

export function useCreatePlatformCompany() {
  const invalidate = useInvalidatePlatformCompanies();
  return useMutation({
    mutationFn: (payload: PlatformCompanyCreatePayload) => createPlatformCompany(payload),
    onSuccess: () => {
      invalidate();
      toast.success("客户公司已开通");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdatePlatformCompany() {
  const invalidate = useInvalidatePlatformCompanies();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PlatformCompanyUpdatePayload }) =>
      updatePlatformCompany(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("开通状态已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
