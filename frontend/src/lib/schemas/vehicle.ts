import { z } from "zod";

// SKU 只有颜色和库存
export const skuFormSchema = z.object({
  color: z.string().max(50).optional().or(z.literal("")),
  stock: z.number().int().min(0).optional().nullable(),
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
  });

export type VehicleFormValues = z.infer<typeof vehicleFormSchema>;
