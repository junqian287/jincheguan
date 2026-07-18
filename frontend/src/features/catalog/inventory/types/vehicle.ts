export type ProductType = "整车" | "电池" | "配件";
export type VehicleCategory = "两轮车" | "三轮车";
export type VehicleType = "休闲" | "三开" | "半棚" | "全棚";
export type VehicleStatus = "在售" | "停售";
export type StockStatus = "全部" | "库存正常" | "低库存" | "缺货";

export const PRODUCT_TYPES: ProductType[] = ["整车", "电池", "配件"];
export const VEHICLE_CATEGORIES: VehicleCategory[] = ["两轮车", "三轮车"];
// 统一管理车型分类的展示顺序，列表分组、筛选项、表单选项都复用这里。
export const VEHICLE_TYPES: VehicleType[] = ["三开", "休闲", "半棚", "全棚"];
export const VEHICLE_STATUSES: VehicleStatus[] = ["在售", "停售"];
export const STOCK_STATUSES: StockStatus[] = ["全部", "库存正常", "低库存", "缺货"];

export const LOW_STOCK_THRESHOLD = 10;

export function getProductTypeLabel(productType: string | null | undefined): string {
  if (!productType) return "";
  return productType === "整车" ? "车型" : productType;
}

export interface VehicleSKU {
  id: string;
  vehicle_id: string;
  color: string | null;
  stock: number;
  image_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface Vehicle {
  id: string;
  color_group_id: string | null;
  product_type: ProductType;
  brand: string;
  model_name: string;
  compatible_model: string | null;
  vehicle_category: VehicleCategory | null;
  vehicle_type: VehicleType | null;
  motor_power: number | null;
  battery_spec: string | null;
  stock_warning: number;
  cost_price: string | null;
  sale_price: string | null;
  wholesale_price: string | null;
  image_url: string | null;
  status: VehicleStatus;
  skus: VehicleSKU[];
  created_at: string;
  updated_at: string;
}

export interface VehicleListResponse {
  total: number;
  items: Vehicle[];
}

export interface VehicleTypeOrderItem {
  key: VehicleType;
  label: string;
  sort_order: number;
}

export interface VehicleFilters {
  brand?: string;
  product_type?: string;
  status: string;
  vehicle_category: string;
  vehicle_type: string;
  stock_status: string;
  search: string;
  skip?: number;
  limit?: number;
}

/** 所有 SKU 库存之和 */
export function getTotalStock(vehicle: Vehicle): number {
  return vehicle.skus.reduce((sum, s) => sum + s.stock, 0);
}

/** 车型售价（直接读取车型级别价格） */
export function getSalePrice(vehicle: Vehicle): number | null {
  return vehicle.sale_price ? parseFloat(vehicle.sale_price) : null;
}

/** 展示用的库存状态（基于车型预警值） */
export function getStockStatusLabel(vehicle: Vehicle): string {
  const total = getTotalStock(vehicle);
  if (total === 0) return "缺货";
  if (total <= vehicle.stock_warning) return "低库存";
  return "库存正常";
}

export function getStockBadgeStyle(total: number, warning = LOW_STOCK_THRESHOLD): string {
  if (total === 0) return "text-[var(--color-danger)]";
  if (total <= warning) return "text-[var(--color-warning)]";
  return "text-[var(--color-ink)]";
}

export interface StockStats {
  total_models: number;
  total_stock: number;
  low_stock_models: number;
  out_of_stock_models: number;
}

export interface VehicleUnitRecord {
  frame_number: string;
  sku_id: string;
  sku_color: string | null;
  order_id: string | null;
  order_no: string;
  source_order_type: string;
  source_order_id: string | null;
  source_order_no: string | null;
  inbound_at: string;
  supplier_name: string | null;
  handler_name: string | null;
  warehouse_name: string | null;
  status: string;
  outbound_order_id: string | null;
  outbound_order_no: string | null;
  outbound_type: string | null;
  customer_name: string | null;
  outbound_at: string | null;
}

export interface VehicleUnitLookup extends VehicleUnitRecord {
  vehicle_id: string;
  vehicle_name: string;
  brand: string;
  product_type: ProductType;
  vehicle_category: VehicleCategory | null;
  vehicle_type: VehicleType | null;
  battery_spec: string | null;
  needs_plate: boolean;
  needs_inspection: boolean;
  inspection_status: string;
  plate_status: string;
  plate_number: string | null;
}

export interface VehicleUnits {
  vehicle_id: string;
  vehicle_name: string;
  tracked_count: number;
  untracked_count: number;
  current_stock: number;
  stock_consistency_status: string;
  stock_consistency_note: string | null;
  items: VehicleUnitRecord[];
}

export interface VehicleUnitTransferPayload {
  frame_numbers: string[];
  target_warehouse_name: string;
  remark?: string;
}

export interface VehicleSkuStocktakePayload {
  sku_id: string;
  actual_quantity: number;
  frame_numbers?: string[];
  remark?: string;
}

/** 卡片展示图：优先使用车型主图，没有则取第一个有图的 SKU */
export function getDisplayImage(vehicle: Vehicle): string | null {
  if (vehicle.image_url) return vehicle.image_url;
  const skuWithImg = vehicle.skus.find((s) => s.image_url);
  return skuWithImg?.image_url ?? null;
}
