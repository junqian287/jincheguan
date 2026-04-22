export function pickWarehouseName(
  currentValue: string | null | undefined,
  warehouses: string[] | undefined
) {
  const normalizedCurrent = currentValue?.trim() ?? "";
  if (normalizedCurrent) return normalizedCurrent;
  return warehouses?.find((item) => item.trim())?.trim() ?? "";
}

export function buildWarehouseOptions(
  warehouses: string[] | undefined,
  currentValue?: string | null
) {
  const normalizedCurrent = currentValue?.trim() ?? "";
  const names = Array.from(
    new Set(
      (warehouses ?? [])
        .map((item) => item.trim())
        .filter(Boolean)
    )
  );

  if (normalizedCurrent && !names.includes(normalizedCurrent)) {
    names.unshift(normalizedCurrent);
  }

  return names.map((name) => ({
    value: name,
    label:
      name === normalizedCurrent && !(warehouses ?? []).some((item) => item.trim() === name)
        ? `${name}（当前仓库）`
        : name,
  }));
}
