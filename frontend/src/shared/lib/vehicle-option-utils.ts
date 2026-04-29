export interface VehicleOptionIdentity {
  vehicle_id: string;
}

export function buildVehicleOptionsFromProducts<
  ProductOption extends VehicleOptionIdentity,
  VehicleOption extends VehicleOptionIdentity,
>(
  products: ProductOption[] | undefined,
  toVehicleOption: (product: ProductOption) => VehicleOption
): VehicleOption[] {
  const optionsByVehicleId = new Map<string, VehicleOption>();

  for (const product of products ?? []) {
    if (optionsByVehicleId.has(product.vehicle_id)) continue;
    optionsByVehicleId.set(product.vehicle_id, toVehicleOption(product));
  }

  return Array.from(optionsByVehicleId.values());
}

export function mergeVehicleOptions<VehicleOption extends VehicleOptionIdentity>(
  fetchedOptions: VehicleOption[] | undefined,
  selectedVehicleIds: string[],
  optionCache: Record<string, VehicleOption>,
  fallbackOptions: VehicleOption[] = []
): VehicleOption[] {
  const optionsByVehicleId = new Map<string, VehicleOption>();

  for (const item of [
    ...(fetchedOptions ?? []),
    ...selectedVehicleIds.map((vehicleId) => optionCache[vehicleId]).filter(Boolean),
    ...fallbackOptions,
  ]) {
    if (optionsByVehicleId.has(item.vehicle_id)) continue;
    optionsByVehicleId.set(item.vehicle_id, item);
  }

  return Array.from(optionsByVehicleId.values());
}
