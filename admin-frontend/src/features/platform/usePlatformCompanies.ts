"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  createPlatformCompany,
  deletePlatformCompany,
  fetchPlatformCompanies,
  fetchPlatformCompanyAssistantKey,
  resetPlatformCompanyAdminPassword,
  testPlatformCompanyAssistantKey,
  updatePlatformCompanyAssistantKey,
  updatePlatformCompany,
} from "@/features/platform/api";
import type {
  PlatformCompanyAdminPasswordResetPayload,
  PlatformCompanyAssistantKeyPayload,
  PlatformCompanyAssistantKeyTestPayload,
  PlatformCompanyCreatePayload,
  PlatformCompanyUpdatePayload,
} from "@/features/platform/types";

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

export function useDeletePlatformCompany() {
  const invalidate = useInvalidatePlatformCompanies();
  return useMutation({
    mutationFn: (id: string) => deletePlatformCompany(id),
    onSuccess: () => {
      invalidate();
      toast.success("客户公司已删除");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useResetPlatformCompanyAdminPassword() {
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: PlatformCompanyAdminPasswordResetPayload;
    }) => resetPlatformCompanyAdminPassword(id, payload),
    onSuccess: () => toast.success("管理员密码已重置"),
    onError: (err: Error) => toast.error(err.message),
  });
}

export function usePlatformCompanyAssistantKey(id?: string, enabled = true) {
  return useQuery({
    queryKey: [PLATFORM_COMPANIES_KEY, id, "assistantKey"],
    queryFn: () => fetchPlatformCompanyAssistantKey(id ?? ""),
    enabled: Boolean(id) && enabled,
  });
}

export function useUpdatePlatformCompanyAssistantKey() {
  const invalidate = useInvalidatePlatformCompanies();
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: PlatformCompanyAssistantKeyPayload;
    }) => updatePlatformCompanyAssistantKey(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("Agent Key 已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useTestPlatformCompanyAssistantKey() {
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: PlatformCompanyAssistantKeyTestPayload;
    }) => testPlatformCompanyAssistantKey(id, payload),
  });
}
