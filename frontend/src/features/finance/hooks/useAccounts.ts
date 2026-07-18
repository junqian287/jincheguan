"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  adjustAccount,
  createAccount,
  fetchAccounts,
  fetchAccountStats,
  fetchAccountTransactions,
  updateAccount,
} from "@/features/finance/api/accounts";
import type {
  AccountAdjustPayload,
  AccountPayload,
} from "@/features/finance/types/account";

export const ACCOUNTS_KEY = "walletAccounts";
export const ACCOUNT_STATS_KEY = "walletAccountStats";
export const ACCOUNT_TRANSACTIONS_KEY = "walletAccountTransactions";

export function useAccounts(search?: string, enabled = true) {
  return useQuery({
    queryKey: [ACCOUNTS_KEY, search ?? ""],
    queryFn: () => fetchAccounts(search),
    enabled,
  });
}

export function useAccountStats(enabled = true) {
  return useQuery({
    queryKey: [ACCOUNT_STATS_KEY],
    queryFn: fetchAccountStats,
    enabled,
  });
}

export function useAccountTransactions(accountId?: string, enabled = true) {
  return useQuery({
    queryKey: [ACCOUNT_TRANSACTIONS_KEY, accountId ?? ""],
    queryFn: () => fetchAccountTransactions(accountId!),
    enabled: enabled && Boolean(accountId),
  });
}

function useInvalidateAccountQueries() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: [ACCOUNTS_KEY] });
    qc.invalidateQueries({ queryKey: [ACCOUNT_STATS_KEY] });
    qc.invalidateQueries({ queryKey: [ACCOUNT_TRANSACTIONS_KEY] });
    qc.invalidateQueries({ queryKey: ["financialMeta"] });
    qc.invalidateQueries({ queryKey: ["financialRecords"] });
    qc.invalidateQueries({ queryKey: ["financialStats"] });
    qc.invalidateQueries({ queryKey: ["stockOutMeta"] });
  };
}

export function useCreateAccount() {
  const invalidate = useInvalidateAccountQueries();
  return useMutation({
    mutationFn: (payload: AccountPayload) => createAccount(payload),
    onSuccess: () => {
      invalidate();
      toast.success("资金账户已创建");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useUpdateAccount() {
  const invalidate = useInvalidateAccountQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AccountPayload }) => updateAccount(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("资金账户已更新");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}

export function useAdjustAccount() {
  const invalidate = useInvalidateAccountQueries();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AccountAdjustPayload }) => adjustAccount(id, payload),
    onSuccess: () => {
      invalidate();
      toast.success("账户余额已调整");
    },
    onError: (err: Error) => toast.error(err.message),
  });
}
