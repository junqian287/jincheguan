export const COLOR_KEYWORDS = [
  "红",
  "橙",
  "黄",
  "绿",
  "青",
  "蓝",
  "紫",
  "黑",
  "白",
  "灰",
  "银",
  "金",
  "粉",
  "棕",
  "褐",
  "咖",
  "米",
  "卡其",
] as const;

export function normalizeColor(value: string | null | undefined) {
  const normalized = (value ?? "").trim().replaceAll("／", "/");
  if (!normalized.includes("/")) return normalized;
  return normalized
    .split("/")
    .map((part) => part.trim())
    .join("/");
}

function isSingleColorName(value: string) {
  if (!/^[\u4e00-\u9fff]+$/u.test(value)) return false;
  return COLOR_KEYWORDS.some((keyword) => value.includes(keyword));
}

export function isValidColorName(value: string | null | undefined) {
  const normalized = normalizeColor(value);
  if (!normalized) return false;

  if (!normalized.includes("/")) {
    return isSingleColorName(normalized);
  }

  const parts = normalized.split("/");
  return parts.length >= 2 && parts.every((part) => part.length > 0);
}
