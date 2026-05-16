import { apiClient } from "@/shared/lib/api/client";
import type {
  InspectionPendingVehicle,
  PlateVehicleRow,
  VehicleInspectionTaskDetail,
  VehicleInspectionTaskSummary,
} from "@/features/inspection/types/inspection";

const BASE = "/api/v1/inspection";

export async function fetchPendingInspectionVehicles(params?: {
  search?: string;
  skip?: number;
  limit?: number;
}): Promise<{ total: number; items: InspectionPendingVehicle[] }> {
  const res = await apiClient.get<{ total: number; items: InspectionPendingVehicle[] }>(
    `${BASE}/pending-vehicles`,
    { params }
  );
  return res.data;
}

export async function fetchInspectionTasks(params?: {
  skip?: number;
  limit?: number;
}): Promise<{ total: number; items: VehicleInspectionTaskSummary[] }> {
  const res = await apiClient.get<{ total: number; items: VehicleInspectionTaskSummary[] }>(
    `${BASE}/tasks`,
    { params }
  );
  return res.data;
}

export async function fetchInspectionTask(taskId: string): Promise<VehicleInspectionTaskDetail> {
  const res = await apiClient.get<VehicleInspectionTaskDetail>(`${BASE}/tasks/${taskId}`);
  return res.data;
}

export async function createInspectionTask(payload: {
  frame_numbers: string[];
  inspection_site_id: string;
  inspector_id: string;
  scheduled_at?: string | null;
  remark?: string | null;
}): Promise<VehicleInspectionTaskDetail> {
  const res = await apiClient.post<VehicleInspectionTaskDetail>(`${BASE}/tasks`, payload);
  return res.data;
}

export async function submitInspectionResults(
  taskId: string,
  payload: {
    items: { frame_number: string; result: "passed" | "failed"; result_remark?: string | null }[];
  }
): Promise<VehicleInspectionTaskDetail> {
  const res = await apiClient.post<VehicleInspectionTaskDetail>(
    `${BASE}/tasks/${taskId}/results`,
    payload
  );
  return res.data;
}

export async function fetchPlateVehicles(params?: {
  search?: string;
  skip?: number;
  limit?: number;
}): Promise<{ total: number; items: PlateVehicleRow[] }> {
  const res = await apiClient.get<{ total: number; items: PlateVehicleRow[] }>(
    `${BASE}/plate-vehicles`,
    { params }
  );
  return res.data;
}

export async function markNumberPicked(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(`${BASE}/vehicle-units/${enc}/number-picked`);
  return res.data;
}

export async function updatePlateSelectionSchedule(
  frameNumber: string,
  payload: { scheduled_at: string | null; inspection_site_id?: string | null }
): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.put<PlateVehicleRow>(
    `${BASE}/vehicle-units/${enc}/plate-selection-schedule`,
    payload
  );
  return res.data;
}

export async function cancelCurrentInspection(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(
    `${BASE}/vehicle-units/${enc}/cancel-current-inspection`
  );
  return res.data;
}

export async function revertInspectionResult(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(
    `${BASE}/vehicle-units/${enc}/revert-inspection-result`
  );
  return res.data;
}

export async function recordPlateNumber(frameNumber: string, plate_number: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(`${BASE}/vehicle-units/${enc}/plate`, {
    plate_number,
  });
  return res.data;
}

export async function revertNumberPicked(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(
    `${BASE}/vehicle-units/${enc}/revert-number-picked`
  );
  return res.data;
}

export async function revertPlate(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(`${BASE}/vehicle-units/${enc}/revert-plate`);
  return res.data;
}

export async function markPlateShipped(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(`${BASE}/vehicle-units/${enc}/ship-plate`);
  return res.data;
}

export async function revertPlateShipment(frameNumber: string): Promise<PlateVehicleRow> {
  const enc = encodeURIComponent(frameNumber);
  const res = await apiClient.post<PlateVehicleRow>(
    `${BASE}/vehicle-units/${enc}/revert-plate-shipment`
  );
  return res.data;
}
