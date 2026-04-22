import { apiClient } from "./client";
import type { DashboardOverview } from "@/types/dashboard";

const BASE = "/api/v1/dashboard";

export async function fetchDashboardOverview(): Promise<DashboardOverview> {
  const res = await apiClient.get<DashboardOverview>(BASE);
  return res.data;
}
