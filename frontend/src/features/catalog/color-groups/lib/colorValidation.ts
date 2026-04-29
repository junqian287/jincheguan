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
  return (value ?? "").trim();
}

export function isValidColorName(value: string | null | undefined) {
  const normalized = normalizeColor(value);
  if (!normalized) return false;
  if (!/^[\u4e00-\u9fff]+$/u.test(normalized)) return false;
  return COLOR_KEYWORDS.some((keyword) => normalized.includes(keyword));
}
