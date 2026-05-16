import { apiClient } from "@/shared/lib/api/client";
import type {
  VehicleStatusFilters,
  VehicleStatusListResponse,
} from "@/features/vehicle-status/types/vehicle-status";

const BASE = "/api/v1/vehicle-status";

export async function fetchVehicleStatus(
  filters: Partial<VehicleStatusFilters> & { skip?: number; limit?: number }
): Promise<VehicleStatusListResponse> {
  const res = await apiClient.get<VehicleStatusListResponse>(BASE, {
    params: {
      search: filters.search || undefined,
      skip: filters.skip,
      limit: filters.limit,
    },
  });
  return res.data;
}

export async function bindVehicleOwnerCounterparty(
  frameNumber: string,
  ownerCounterpartyId: string
): Promise<{ frame_number: string; owner_counterparty_id: string }> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.put<{ frame_number: string; owner_counterparty_id: string }>(
    `${BASE}/vehicle-units/${enc}/owner-counterparty`,
    { owner_counterparty_id: ownerCounterpartyId }
  );
  return res.data;
}
