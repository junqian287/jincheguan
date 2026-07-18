import type {
  VehicleFilters,
  VehicleListResponse,
  Vehicle,
  VehicleTypeDefinition,
  VehicleSkuStocktakePayload,
  VehicleUnitTransferPayload,
  StockStats,
  VehicleUnitLookup,
  VehicleUnits,
} from "@/features/catalog/inventory/types/vehicle";
import type { VehicleFormValues } from "@/features/catalog/inventory/schemas/vehicle";
import { resolvePublicAssetUrl } from "@/shared/lib/assets";
import { apiClient, buildApiUrl, buildAuthHeaders } from "@/shared/lib/api/client";

const BASE = "/api/v1/vehicles";
const DECIMAL_FIELDS = ["cost_price", "sale_price", "wholesale_price"] as const;
const NUMERIC_FIELDS = ["motor_power", ...DECIMAL_FIELDS] as const;

function normalizeVehicleImageUrls(vehicle: Vehicle): Vehicle {
  return {
    ...vehicle,
    image_url: resolvePublicAssetUrl(vehicle.image_url),
    skus: vehicle.skus.map((sku) => ({
      ...sku,
      image_url: resolvePublicAssetUrl(sku.image_url),
    })),
  };
}

export async function fetchVehicles(
  filters: Partial<VehicleFilters>
): Promise<VehicleListResponse> {
  const params: Record<string, string> = {};
  if (filters.brand && filters.brand !== "全部") params.brand = filters.brand;
  if (typeof filters.product_type === "string" && filters.product_type) {
    params.product_type = filters.product_type;
  }
  if (filters.vehicle_category && filters.vehicle_category !== "全部")
    params.vehicle_category = filters.vehicle_category;
  if (filters.vehicle_type && filters.vehicle_type !== "全部")
    params.vehicle_type = filters.vehicle_type;
  if (filters.stock_status && filters.stock_status !== "全部")
    params.stock_status = filters.stock_status;
  if (filters.search?.trim()) params.search = filters.search.trim();
  if (typeof filters.skip === "number") params.skip = String(filters.skip);
  if (typeof filters.limit === "number") params.limit = String(filters.limit);

  const res = await apiClient.get<VehicleListResponse>(BASE, { params });
  return {
    ...res.data,
    items: res.data.items.map(normalizeVehicleImageUrls),
  };
}

function parseOptionalNumber(value: unknown) {
  if (value === undefined || value === null) return undefined;
  if (typeof value === "string" && !value.trim()) return undefined;
  const parsed = parseFloat(String(value));
  return isNaN(parsed) ? undefined : parsed;
}

function normalizeNumericFields<T extends Record<string, unknown>>(payload: T) {
  const next: Record<string, unknown> = { ...payload };

  NUMERIC_FIELDS.forEach((field) => {
    if (!(field in next)) return;
    const normalized = parseOptionalNumber(next[field]);
    if (normalized === undefined) {
      delete next[field];
      return;
    }
    next[field] = normalized;
  });

  return next;
}

export function buildVehicleCreatePayload(data: VehicleFormValues) {
  const productType = data.product_type;
  const batterySpec = data.battery_spec?.trim() ?? "";
  const modelName = data.model_name?.trim() ?? "";
  const compatibleModel = data.compatible_model?.trim() ?? "";

  return normalizeNumericFields({
    ...data,
    model_name: productType === "电池" ? batterySpec : modelName,
    color_group_id: productType === "整车" ? data.color_group_id ?? undefined : undefined,
    compatible_model: productType === "配件" ? compatibleModel : undefined,
    vehicle_category: productType === "整车" ? data.vehicle_category ?? undefined : undefined,
    vehicle_type: productType === "整车" ? data.vehicle_type ?? undefined : undefined,
    motor_power: productType === "整车" ? data.motor_power : undefined,
    battery_spec: productType === "配件" ? undefined : batterySpec || undefined,
    skus: productType === "整车"
      ? data.skus.map((sku) => ({
        color: sku.color?.trim() ?? "",
      }))
      : [],
  });
}

export function buildVehicleUpdatePayload(data: Partial<VehicleFormValues>) {
  const shouldBuildFullPayload = Boolean(
    data.skus ||
    data.product_type === "电池"
  );
  if (shouldBuildFullPayload) {
    return buildVehicleCreatePayload(data as VehicleFormValues);
  }

  return normalizeNumericFields({ ...data });
}

export async function createVehicle(data: VehicleFormValues): Promise<Vehicle> {
  const res = await apiClient.post<Vehicle>(BASE, buildVehicleCreatePayload(data));
  return normalizeVehicleImageUrls(res.data);
}

export async function updateVehicle(
  id: string,
  data: Partial<VehicleFormValues>
): Promise<Vehicle> {
  const res = await apiClient.put<Vehicle>(`${BASE}/${id}`, buildVehicleUpdatePayload(data));
  return normalizeVehicleImageUrls(res.data);
}

export async function deleteVehicle(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}

export async function fetchBrands(productType?: string): Promise<string[]> {
  const res = await apiClient.get<string[]>(`${BASE}/brands`, {
    params: productType ? { product_type: productType } : undefined,
  });
  return res.data;
}

export async function fetchVehicleTypes(): Promise<VehicleTypeDefinition[]> {
  const res = await apiClient.get<VehicleTypeDefinition[]>("/api/v1/vehicle-types");
  return res.data;
}

export async function createVehicleType(name: string): Promise<VehicleTypeDefinition> {
  const res = await apiClient.post<VehicleTypeDefinition>("/api/v1/vehicle-types", { name });
  return res.data;
}

export async function updateVehicleType(
  id: string,
  name: string
): Promise<VehicleTypeDefinition> {
  const res = await apiClient.put<VehicleTypeDefinition>(`/api/v1/vehicle-types/${id}`, { name });
  return res.data;
}

export async function deleteVehicleType(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/vehicle-types/${id}`);
}

export async function reorderVehicleTypes(
  items: Array<Pick<VehicleTypeDefinition, "id" | "sort_order">>
): Promise<VehicleTypeDefinition[]> {
  const res = await apiClient.put<VehicleTypeDefinition[]>("/api/v1/vehicle-types/reorder", items);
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

export async function fetchVehicleUnitByFrameNumber(
  frameNumber: string
): Promise<VehicleUnitLookup> {
  const res = await apiClient.get<VehicleUnitLookup>(`${BASE}/units/by-frame`, {
    params: { frame_number: frameNumber.trim().toUpperCase() },
  });
  return res.data;
}

export async function transferVehicleUnits(
  vehicleId: string,
  payload: VehicleUnitTransferPayload
): Promise<VehicleUnits> {
  const res = await apiClient.post<VehicleUnits>(`${BASE}/${vehicleId}/units/transfer`, payload);
  return res.data;
}

export async function stocktakeVehicleSku(
  vehicleId: string,
  payload: VehicleSkuStocktakePayload
): Promise<VehicleUnits> {
  const res = await apiClient.post<VehicleUnits>(`${BASE}/${vehicleId}/stocktake`, payload);
  return res.data;
}

export async function uploadVehicleImage(
  file: File
): Promise<{ object_key: string; access_url: string }> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(buildApiUrl("/api/v1/upload/image"), {
    method: "POST",
    body: formData,
    credentials: "include",
    headers: buildAuthHeaders(),
  });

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

  const data = (await res.json()) as { object_key: string; access_url: string };
  return {
    ...data,
    access_url: resolvePublicAssetUrl(data.access_url) ?? data.access_url,
  };
}
