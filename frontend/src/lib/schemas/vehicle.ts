import { z } from "zod";

function normalizeColor(value: string) {
  return value.trim();
}

const COLOR_KEYWORDS = [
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
];

function isValidColorName(value: string) {
  const normalized = normalizeColor(value);
  if (!normalized) return false;
  if (!/^[\u4e00-\u9fa5]+$/.test(normalized)) return false;
  return COLOR_KEYWORDS.some((keyword) => normalized.includes(keyword));
}

// SKU 只维护颜色，不在车型层维护库存
export const skuFormSchema = z.object({
  color: z
    .string()
    .max(50)
    .transform(normalizeColor)
    .refine(isValidColorName, "请输入中文颜色名称，例如白色、冰沙绿、冰川蓝"),
});

export type SKUFormValues = z.infer<typeof skuFormSchema>;

// 车型级别，包含价格
export const vehicleFormSchema = z
  .object({
    brand: z.string().min(1, "品牌不能为空").max(50),
    model_name: z.string().min(1, "车型名称不能为空").max(100),
    vehicle_category: z.enum(["两轮车", "三轮车"], {
      required_error: "请选择车辆大类",
    }),
    // 三轮车必填，两轮车可为空
    vehicle_type: z
      .enum(["休闲", "三开", "半棚", "全棚"])
      .nullable()
      .optional(),
    motor_power: z.union([z.string(), z.number()]).optional().nullable(),
    battery_spec: z.string().max(50).optional().or(z.literal("")),
    // 价格（车型级别）
    cost_price: z.union([z.string(), z.number()]).optional().nullable(),
    sale_price: z.union([z.string(), z.number()]).optional().nullable(),
    wholesale_price: z.union([z.string(), z.number()]).optional().nullable(),
    image_url: z.string().optional().nullable().or(z.literal("")),
    status: z.enum(["在售", "停售"]),
    skus: z.array(skuFormSchema).min(1, "至少添加一个颜色款式"),
  })
  .superRefine((data, ctx) => {
    if (data.vehicle_category === "三轮车" && !data.vehicle_type) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "三轮车请选择车型分类",
        path: ["vehicle_type"],
      });
    }

    const colorIndexMap = new Map<string, number[]>();
    let hasNonEmptyColor = false;

    data.skus.forEach((sku, index) => {
      const normalizedColor = normalizeColor(sku.color);
      if (!normalizedColor) {
        if (data.skus.length > 1) {
          ctx.addIssue({
            code: z.ZodIssueCode.custom,
            message: "已添加多条颜色款式时，颜色不能为空",
            path: ["skus", index, "color"],
          });
        }
        return;
      }

      hasNonEmptyColor = true;
      const key = normalizedColor.toLocaleLowerCase();
      colorIndexMap.set(key, [...(colorIndexMap.get(key) ?? []), index]);
    });

    if (!hasNonEmptyColor) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "请至少填写一个颜色",
        path: ["skus", 0, "color"],
      });
    }

    colorIndexMap.forEach((indexes, color) => {
      if (indexes.length < 2) return;
      indexes.forEach((index) => {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: `颜色“${data.skus[index]?.color || color}”重复，请检查`,
          path: ["skus", index, "color"],
        });
      });
    });
  });

export type VehicleFormValues = z.infer<typeof vehicleFormSchema>;
