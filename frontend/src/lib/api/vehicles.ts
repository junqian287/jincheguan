import type {
  VehicleFilters,
  VehicleListResponse,
  Vehicle,
  VehicleTypeOrderItem,
  StockStats,
  VehicleUnits,
} from "@/types/vehicle";
import type { VehicleFormValues } from "@/lib/schemas/vehicle";
import { apiClient, buildAuthHeaders } from "./client";

const BASE = "/api/v1/vehicles";

export async function fetchVehicles(
  filters: Partial<VehicleFilters>
): Promise<VehicleListResponse> {
  const params: Record<string, string> = {};
  if (filters.brand && filters.brand !== "全部") params.brand = filters.brand;
  if (filters.status && filters.status !== "全部") params.status = filters.status;
  if (filters.vehicle_category && filters.vehicle_category !== "全部")
    params.vehicle_category = filters.vehicle_category;
  if (filters.vehicle_type && filters.vehicle_type !== "全部")
    params.vehicle_type = filters.vehicle_type;
  if (filters.stock_status && filters.stock_status !== "全部")
    params.stock_status = filters.stock_status;
  if (filters.search?.trim()) params.search = filters.search.trim();

  const res = await apiClient.get<VehicleListResponse>(BASE, { params });
  return res.data;
}

function buildPayload(data: VehicleFormValues) {
  const parseNum = (v: unknown) => {
    const n = parseFloat(String(v));
    return isNaN(n) ? undefined : n;
  };
  return {
    ...data,
    motor_power: parseNum(data.motor_power),
    cost_price: parseNum(data.cost_price),
    sale_price: parseNum(data.sale_price),
    wholesale_price: parseNum(data.wholesale_price),
    skus: data.skus.map((sku) => ({
      color: sku.color?.trim() ?? "",
    })),
  };
}

export async function createVehicle(data: VehicleFormValues): Promise<Vehicle> {
  const res = await apiClient.post<Vehicle>(BASE, buildPayload(data));
  return res.data;
}

export async function updateVehicle(
  id: string,
  data: Partial<VehicleFormValues>
): Promise<Vehicle> {
  const payload = data.skus
    ? buildPayload(data as VehicleFormValues)
    : { ...data, motor_power: data.motor_power ? parseFloat(String(data.motor_power)) : undefined };
  const res = await apiClient.put<Vehicle>(`${BASE}/${id}`, payload);
  return res.data;
}

export async function deleteVehicle(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function fetchBrands(): Promise<string[]> {
  const res = await apiClient.get<string[]>(`${BASE}/brands`);
  return res.data;
}

export async function fetchVehicleTypeOrders(): Promise<VehicleTypeOrderItem[]> {
  const res = await apiClient.get<VehicleTypeOrderItem[]>(`${BASE}/type-orders`);
  return res.data;
}

export async function updateVehicleTypeOrders(
  items: Array<Pick<VehicleTypeOrderItem, "key" | "sort_order">>
): Promise<VehicleTypeOrderItem[]> {
  const res = await apiClient.put<VehicleTypeOrderItem[]>(`${BASE}/type-orders`, items);
  return res.data;
}

export async function fetchStockStats(): Promise<StockStats> {
  const res = await apiClient.get<StockStats>(`${BASE}/stats`);
  return res.data;
}

export async function fetchVehicleUnits(vehicleId: string): Promise<VehicleUnits> {
  const res = await apiClient.get<VehicleUnits>(`${BASE}/${vehicleId}/units`);
  return res.data;
}

export async function getPresignedUrl(
  filename: string,
  contentType: string
): Promise<{ upload_url: string; object_key: string; public_url: string }> {
  const res = await apiClient.post("/api/v1/upload/presigned-url", null, {
    params: { filename, content_type: contentType },
  });
  return res.data;
}

export async function uploadVehicleImage(
  file: File
): Promise<{ object_key: string; public_url: string }> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(
    `${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}/api/v1/upload/image`,
    {
      method: "POST",
      body: formData,
      headers: buildAuthHeaders(),
    }
  );

  if (!res.ok) {
    let detail = "图片上传失败";
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore parse failure and use default detail
    }
    throw new Error(detail);
  }

  return res.json();
}

export async function uploadImageToS3(uploadUrl: string, file: File): Promise<void> {
  const res = await fetch(uploadUrl, {
    method: "PUT",
    body: file,
    headers: { "Content-Type": file.type },
  });
  if (!res.ok) {
    throw new Error(`对象存储上传失败（${res.status}）`);
  }
}
