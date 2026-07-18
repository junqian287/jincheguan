import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  bindVehicleOwnerCounterparty,
  fetchVehicleStatus,
} from "@/features/vehicle-status/api/vehicle-status";
import type { VehicleStatusFilters } from "@/features/vehicle-status/types/vehicle-status";

export const VEHICLE_STATUS_KEY = "vehicle-status";

export function useVehicleStatus(filters: VehicleStatusFilters, enabled = true) {
  return useQuery({
    queryKey: [VEHICLE_STATUS_KEY, filters],
    queryFn: () => fetchVehicleStatus({ ...filters, limit: 200 }),
    enabled,
    staleTime: 60_000,
  });
}

export function useBindVehicleOwnerCounterparty() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      frameNumber,
      ownerCounterpartyId,
    }: {
      frameNumber: string;
      ownerCounterpartyId: string;
    }) => bindVehicleOwnerCounterparty(frameNumber, ownerCounterpartyId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [VEHICLE_STATUS_KEY] });
      void qc.invalidateQueries({ queryKey: ["counterparties"] });
    },
  });
}
