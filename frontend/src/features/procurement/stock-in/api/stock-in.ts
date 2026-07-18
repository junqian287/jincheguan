import { apiClient, buildApiUrl, buildAuthHeaders, withIdempotency } from "@/shared/lib/api/client";
import type {
  MobileLabelCreateProductPayload,
  MobileLabelProductMatch,
  MobileLabelRecognizeResult,
  StockInFilters,
  StockInMeta,
  StockInOrderDetail,
  StockInOrderItemInput,
  StockInOrderListResponse,
  StockInProductOption,
  StockInStats,
  StockInVehicleOption,
  StockInVinOcrResult,
} from "@/features/procurement/stock-in/types/stock-in";

const BASE = "/api/v1/stock-in-orders";

export interface StockInUpsertPayload {
  inbound_at?: string;
  supplier_name?: string;
  handler_name?: string;
  warehouse_name?: string;
  items: StockInOrderItemInput[];
}

export async function fetchStockInOrders(
  filters: Partial<StockInFilters>
): Promise<StockInOrderListResponse> {
  const params: Record<string, string | number> = {};
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.supplier_name && filters.supplier_name !== "全部") {
    params.supplier_name = filters.supplier_name;
  }
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (filters.start_date) params.start_date = filters.start_date;
  if (filters.end_date) params.end_date = filters.end_date;
  if (typeof filters.skip === "number") params.skip = filters.skip;
  if (typeof filters.limit === "number") params.limit = filters.limit;

  const res = await apiClient.get<StockInOrderListResponse>(BASE, { params });
  return res.data;
}

export async function fetchStockInStats(): Promise<StockInStats> {
  const res = await apiClient.get<StockInStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchStockInMeta(): Promise<StockInMeta> {
  const res = await apiClient.get<StockInMeta>(`${BASE}/meta`);
  return res.data;
}

export async function fetchStockInVehicleOptions(
  search?: string,
  limit = 300
): Promise<StockInVehicleOption[]> {
  const params: Record<string, string | number> = { limit };
  if (search?.trim()) params.search = search.trim();
  const res = await apiClient.get<StockInVehicleOption[]>(`${BASE}/vehicle-options`, { params });
  return res.data;
}

export async function fetchStockInProductOptions(
  vehicleId: string
): Promise<StockInProductOption[]> {
  const res = await apiClient.get<StockInProductOption[]>(`${BASE}/product-options`, {
    params: { vehicle_id: vehicleId },
  });
  return res.data;
}

export async function recognizeStockInVinFromImage(file: File): Promise<StockInVinOcrResult> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(buildApiUrl(`${BASE}/vin-ocr/recognize`), {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: buildAuthHeaders(),
  });

  if (!res.ok) {
    let detail = "车架号识别失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore parse failure and use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as StockInVinOcrResult;
}

export async function recognizeMobileLabelFromImage(
  file: File,
  currentBatchFrameNumbers: string[] = []
): Promise<MobileLabelRecognizeResult> {
  const formData = new FormData();
  formData.append("file", file);
  if (currentBatchFrameNumbers.length > 0) {
    formData.append("current_batch_frame_numbers", JSON.stringify(currentBatchFrameNumbers));
  }

  const res = await fetch(buildApiUrl(`${BASE}/mobile-label/recognize`), {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: buildAuthHeaders(),
  });

  if (!res.ok) {
    let detail = "车辆标签识别失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore parse failure and use default detail
    }
    throw new Error(detail);
  }

  return (await res.json()) as MobileLabelRecognizeResult;
}

export async function createMobileLabelProduct(
  payload: MobileLabelCreateProductPayload
): Promise<MobileLabelProductMatch> {
  const res = await apiClient.post<MobileLabelProductMatch>(
    `${BASE}/mobile-label/create-product`,
    payload
  );
  return res.data;
}

export async function getStockInOrder(id: string): Promise<StockInOrderDetail> {
  const res = await apiClient.get<StockInOrderDetail>(`${BASE}/${id}`);
  return res.data;
}

export async function createStockInDraft(
  payload: StockInUpsertPayload
): Promise<StockInOrderDetail> {
  const res = await apiClient.post<StockInOrderDetail>(BASE, payload);
  return res.data;
}

export async function updateStockInDraft(
  id: string,
  payload: StockInUpsertPayload
): Promise<StockInOrderDetail> {
  const res = await apiClient.put<StockInOrderDetail>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function confirmNewStockInOrder(
  payload: StockInUpsertPayload
): Promise<StockInOrderDetail> {
  const res = await apiClient.post<StockInOrderDetail>(
    `${BASE}/confirm`,
    payload,
    withIdempotency("stock-in-confirm-new")
  );
  return res.data;
}

export async function confirmExistingStockInOrder(
  id: string,
  payload?: StockInUpsertPayload
): Promise<StockInOrderDetail> {
  const res = await apiClient.post<StockInOrderDetail>(
    `${BASE}/${id}/confirm`,
    payload,
    withIdempotency("stock-in-confirm-existing")
  );
  return res.data;
}

export async function submitStockInOrder(id: string): Promise<StockInOrderDetail> {
  const res = await apiClient.post<StockInOrderDetail>(`${BASE}/${id}/submit`);
  return res.data;
}

export async function approveStockInOrder(
  id: string,
  payload: StockInUpsertPayload
): Promise<StockInOrderDetail> {
  const res = await apiClient.post<StockInOrderDetail>(
    `${BASE}/${id}/approve`,
    payload,
    withIdempotency("stock-in-approve")
  );
  return res.data;
}

export async function rejectStockInOrder(id: string, reason: string): Promise<StockInOrderDetail> {
  const res = await apiClient.post<StockInOrderDetail>(`${BASE}/${id}/reject`, { reason });
  return res.data;
}

export async function deleteStockInDraft(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
