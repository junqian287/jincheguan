import { apiClient } from "@/shared/lib/api/client";
import type {
  Counterparty,
  CounterpartyFilters,
  CounterpartyListResponse,
  CounterpartyPayload,
} from "@/features/partners/types/counterparty";

const BASE = "/api/v1/counterparties";

export async function fetchCounterparty(id: string): Promise<Counterparty> {
  const res = await apiClient.get<Counterparty>(`${BASE}/${id}`);
  return res.data;
}

export async function fetchCounterparties(
  filters: Partial<CounterpartyFilters>
): Promise<CounterpartyListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.role && filters.role !== "全部") params.role = filters.role;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;
  const res = await apiClient.get<CounterpartyListResponse>(BASE, { params });
  return res.data;
}

export async function createCounterparty(payload: CounterpartyPayload): Promise<Counterparty> {
  const res = await apiClient.post<Counterparty>(BASE, payload);
  return res.data;
}

export async function updateCounterparty(id: string, payload: Partial<CounterpartyPayload>): Promise<Counterparty> {
  const res = await apiClient.put<Counterparty>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function deleteCounterparty(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
