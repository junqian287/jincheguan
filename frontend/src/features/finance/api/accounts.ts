import { apiClient } from "@/shared/lib/api/client";
import type {
  Account,
  AccountAdjustPayload,
  AccountListResponse,
  AccountPayload,
  AccountStats,
  AccountTransactionListResponse,
} from "@/features/finance/types/account";

const BASE = "/api/v1/accounts";

export async function fetchAccounts(search?: string): Promise<AccountListResponse> {
  const res = await apiClient.get<AccountListResponse>(BASE, {
    params: search?.trim() ? { search: search.trim() } : undefined,
  });
  return res.data;
}

export async function fetchAccountStats(): Promise<AccountStats> {
  const res = await apiClient.get<AccountStats>(`${BASE}/stats`);
  return res.data;
}

export async function createAccount(payload: AccountPayload): Promise<Account> {
  const res = await apiClient.post<Account>(BASE, payload);
  return res.data;
}

export async function updateAccount(id: string, payload: AccountPayload): Promise<Account> {
  const res = await apiClient.put<Account>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function adjustAccount(id: string, payload: AccountAdjustPayload): Promise<Account> {
  const res = await apiClient.post<Account>(`${BASE}/${id}/adjust`, payload);
  return res.data;
}

export async function fetchAccountTransactions(
  id: string,
  limit = 50
): Promise<AccountTransactionListResponse> {
  const res = await apiClient.get<AccountTransactionListResponse>(`${BASE}/${id}/transactions`, {
    params: { limit },
  });
  return res.data;
}
