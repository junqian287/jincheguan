export type ProcurementProductType = "整车" | "电池" | "配件";

interface ProductPresentationInput {
  product_type?: ProcurementProductType | null;
  vehicle_category?: string | null;
  sku_color?: string | null;
  color?: string | null;
  battery_spec?: string | null;
  compatible_model?: string | null;
}

export function resolveProcurementProductType(
  product: ProductPresentationInput
): ProcurementProductType {
  if (product.product_type) return product.product_type;
  return product.vehicle_category === "两轮车" || product.vehicle_category === "三轮车"
    ? "整车"
    : product.vehicle_category === "电池"
      ? "电池"
      : "配件";
}

export function requiresFrameTracking(product: ProductPresentationInput): boolean {
  return resolveProcurementProductType(product) === "整车";
}

export function getProductVariantLabel(product: ProductPresentationInput): string {
  const productType = resolveProcurementProductType(product);
  if (productType === "整车") return product.sku_color || product.color || "未选颜色";
  if (productType === "电池") return product.battery_spec || "标准款";
  return product.compatible_model ? `适配 ${product.compatible_model}` : "标准款";
}

export function formatProcurementQuantity(
  quantity: number,
  product: ProductPresentationInput
): string {
  return requiresFrameTracking(product) ? `${quantity} 台` : String(quantity);
}
