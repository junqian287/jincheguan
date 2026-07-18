import type { ColorGroup, ColorGroupPayload } from "@/features/catalog/color-groups/types/color-group";
import { normalizeColor } from "@/features/catalog/color-groups/lib/colorValidation";

export function normalizeMobileSkuColor(value: string | null | undefined) {
  return normalizeColor(value);
}

function colorKey(value: string | null | undefined) {
  return normalizeMobileSkuColor(value).toLocaleLowerCase();
}

export function colorGroupContainsColor(group: Pick<ColorGroup, "colors">, color: string) {
  const target = colorKey(color);
  if (!target) return false;
  return group.colors.some((item) => colorKey(item) === target);
}

export function findColorGroupsContainingColor(groups: ColorGroup[], color: string) {
  return groups.filter((group) => colorGroupContainsColor(group, color));
}

export function buildColorGroupPayloadWithColor(
  group: ColorGroup,
  color: string
): ColorGroupPayload | null {
  const normalizedColor = normalizeMobileSkuColor(color);
  if (!normalizedColor || colorGroupContainsColor(group, normalizedColor)) return null;

  return {
    brand: group.brand,
    name: group.name,
    colors: [...group.colors, normalizedColor],
  };
}
