"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useForm, Controller, useFieldArray, type UseFormRegisterReturn } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  X, Upload, Zap, Info, Loader2, Trash2, Layers, DollarSign, ChevronDown, Check, Plus,
} from "lucide-react";
import Image from "next/image";
import { AccessoryVehiclePickerDialog } from "@/features/catalog/inventory/components/AccessoryVehiclePickerDialog";
import { cn } from "@/shared/lib/utils";
import { vehicleFormSchema, type VehicleFormValues } from "@/features/catalog/inventory/schemas/vehicle";
import { PRODUCT_TYPES, VEHICLE_TYPES, VEHICLE_STATUSES } from "@/features/catalog/inventory/types/vehicle";
import type { ProductType, Vehicle, VehicleType } from "@/features/catalog/inventory/types/vehicle";
import {
  useCreateVehicle,
  useUpdateVehicle,
  useUploadVehicleImage,
  useBrands,
  useVehicleColorSuggestions,
} from "@/features/catalog/inventory/hooks/useVehicles";

interface VehicleDrawerProps {
  open: boolean;
  onClose: () => void;
  vehicle?: Vehicle | null;
  vehicleTypes?: VehicleType[];
  defaultProductType?: ProductType;
  lockProductType?: boolean;
}

const EMPTY_SKU = {
  color: "",
};

function normalizeColor(value: string | null | undefined) {
  return (value ?? "").trim();
}

function normalizeSkuList(
  skus: Array<{ color?: string | null }>
) {
  return skus
    .map((sku) => ({
      color: normalizeColor(sku.color),
    }))
    .filter((sku) => sku.color);
}

function isSameSkuColors(
  left: Array<{ color?: string | null }>,
  right: Array<{ color?: string | null }>
) {
  const normalizedLeft = normalizeSkuList(left);
  const normalizedRight = normalizeSkuList(right);

  if (normalizedLeft.length !== normalizedRight.length) return false;

  return normalizedLeft.every((sku, index) => sku.color === normalizedRight[index]?.color);
}

function parseBatchColors(value: string) {
  const seen = new Set<string>();
  return value
    .split(/[，,]+/)
    .map(normalizeColor)
    .filter((color) => {
      if (!color) return false;
      const key = color.toLocaleLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

function isLikelyColorName(value: string) {
  const normalized = normalizeColor(value);
  if (!normalized) return false;
  if (!/^[\u4e00-\u9fa5]+$/.test(normalized)) return false;
  return [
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
  ].some((keyword) => normalized.includes(keyword));
}

function buildFormPayload(data: VehicleFormValues) {
  if (data.product_type === "整车") {
    return {
      ...data,
      compatible_model: "",
      skus: normalizeSkuList(data.skus),
    };
  }

  if (data.product_type === "电池") {
    const batterySpec = data.battery_spec?.trim() ?? "";
    return {
      ...data,
      model_name: batterySpec,
      compatible_model: "",
      vehicle_category: null,
      vehicle_type: null,
      motor_power: undefined as unknown as number,
      battery_spec: batterySpec,
      skus: [],
    };
  }

  return {
    ...data,
    battery_spec: "",
    vehicle_category: null,
    vehicle_type: null,
    motor_power: undefined as unknown as number,
    skus: [],
  };
}

export function VehicleDrawer({
  open,
  onClose,
  vehicle,
  vehicleTypes = VEHICLE_TYPES,
  defaultProductType = "整车",
  lockProductType = false,
}: VehicleDrawerProps) {
  const isEdit = !!vehicle;
  const coverInputRef = useRef<HTMLInputElement>(null);
  const [coverPreview, setCoverPreview] = useState<string | null>(null);
  const [colorInput, setColorInput] = useState("");
  const [colorInputError, setColorInputError] = useState<string | null>(null);
  const [accessoryVehiclePickerOpen, setAccessoryVehiclePickerOpen] = useState(false);
  // 首次打开后才渲染表单内容，避免 SSR/Hydration 时 <select> 默认值不一致
  const [hasOpened, setHasOpened] = useState(false);
  useEffect(() => { if (open) setHasOpened(true); }, [open]);

  const createMutation = useCreateVehicle();
  const updateMutation = useUpdateVehicle();
  const uploadMutation = useUploadVehicleImage();

  const {
    register,
    handleSubmit,
    reset,
    control,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<VehicleFormValues>({
    resolver: zodResolver(vehicleFormSchema),
  });

  const { fields, append, remove, replace } = useFieldArray({
    control,
    name: "skus",
  });

  // 打开时重置表单
  useEffect(() => {
    if (!open) return;

    if (vehicle) {
      reset({
        product_type: lockProductType ? defaultProductType : vehicle.product_type,
        brand: vehicle.brand,
        model_name: vehicle.model_name,
        compatible_model: vehicle.compatible_model ?? "",
        vehicle_category: vehicle.vehicle_category,
        vehicle_type: vehicle.vehicle_type ?? undefined,
        motor_power: vehicle.motor_power ?? (undefined as unknown as number),
        battery_spec: vehicle.battery_spec ?? "",
        cost_price: vehicle.cost_price ?? "",
        sale_price: vehicle.sale_price ?? "",
        wholesale_price: vehicle.wholesale_price ?? "",
        image_url: vehicle.image_url ?? "",
        status: vehicle.status,
        skus: vehicle.skus.map((s) => ({
          color: s.color ?? "",
        })),
      });
      setCoverPreview(vehicle.image_url ?? null);
      setColorInput("");
      setColorInputError(null);
    } else {
      reset({
        product_type: defaultProductType,
        brand: "",
        model_name: "",
        compatible_model: "",
        vehicle_category: undefined,
        vehicle_type: undefined,
        motor_power: undefined as unknown as number,
        battery_spec: "",
        cost_price: "",
        sale_price: "",
        wholesale_price: "",
        image_url: "",
        status: "在售",
        skus: [],
      });
      setCoverPreview(null);
      setColorInput("");
      setColorInputError(null);
      if (coverInputRef.current) coverInputRef.current.value = "";
    }
  }, [defaultProductType, lockProductType, open, vehicle, reset]);

  // 上传车型主封面
  async function handleCoverChange(e: React.ChangeEvent<HTMLInputElement>) {
    if (uploadMutation.isPending) return;

    const file = e.target.files?.[0];
    if (!file) return;
    const previewUrl = URL.createObjectURL(file);
    const previousImageUrl = watch("image_url") || vehicle?.image_url || null;

    setCoverPreview(previewUrl);

    try {
      const url = await uploadMutation.mutateAsync(file);
      setValue("image_url", url);
      setCoverPreview(url);
    } catch {
      setCoverPreview(previousImageUrl);
      if (coverInputRef.current) coverInputRef.current.value = "";
    } finally {
      URL.revokeObjectURL(previewUrl);
    }
  }

  async function onSubmit(data: VehicleFormValues) {
    const payload = buildFormPayload({
      ...data,
      product_type: lockProductType ? defaultProductType : data.product_type,
    });

    if (isEdit && vehicle) {
      const nextData: Partial<VehicleFormValues> = { ...payload };

      if (payload.product_type === vehicle.product_type && isSameSkuColors(payload.skus, vehicle.skus)) {
        delete nextData.skus;
      }

      await updateMutation.mutateAsync({ id: vehicle.id, data: nextData });
    } else {
      await createMutation.mutateAsync(payload);
    }
    onClose();
  }

  const isLoading =
    isSubmitting ||
    createMutation.isPending ||
    updateMutation.isPending ||
    uploadMutation.isPending;

  const watchedCover = watch("image_url");
  const watchedProductType = watch("product_type");
  const watchedBrand = watch("brand");
  const watchedCategory = watch("vehicle_category");
  const watchedVehicleType = watch("vehicle_type");
  const watchedCompatibleModel = watch("compatible_model");
  const watchedSkus = watch("skus") ?? [];
  const isVehicleProduct = watchedProductType === "整车";
  const isBatteryProduct = watchedProductType === "电池";
  const isAccessoryProduct = watchedProductType === "配件";

  useEffect(() => {
    if (isAccessoryProduct) return;
    setAccessoryVehiclePickerOpen(false);
  }, [isAccessoryProduct]);

  useEffect(() => {
    if (open) return;
    setAccessoryVehiclePickerOpen(false);
  }, [open]);

  const usedColorKeys = new Set(
    watchedSkus
      .map((sku) => normalizeColor(sku?.color))
      .filter(Boolean)
      .map((color) => color.toLocaleLowerCase())
  );
  const shouldLoadSuggestedColors = Boolean(
    watchedProductType === "整车" &&
    normalizeColor(watchedBrand) &&
    watchedCategory &&
    (watchedCategory === "两轮车" || watchedVehicleType)
  );
  const { data: suggestedColorVehicles } = useVehicleColorSuggestions(
    {
      product_type: "整车",
      brand: normalizeColor(watchedBrand) || undefined,
      vehicle_category: watchedCategory || undefined,
      vehicle_type:
        watchedCategory === "三轮车" ? watchedVehicleType ?? undefined : undefined,
      status: "全部",
      stock_status: "全部",
      search: "",
    },
    shouldLoadSuggestedColors
  );

  const suggestedColors = Array.from(
    new Set(
      (suggestedColorVehicles?.items ?? [])
        .filter((item) => item.id !== vehicle?.id)
        .flatMap((item) => item.skus.map((sku) => normalizeColor(sku.color)))
        .filter((color): color is string => Boolean(color))
    )
  );

  function appendColorRows(colors: string[]) {
    if (colors.length === 0) return;
    const nextRows = colors.map((color) => ({ ...EMPTY_SKU, color }));
    const hasOnlyEmptyRows = watchedSkus.every((sku) => !normalizeColor(sku?.color));
    if (fields.length === 0 || hasOnlyEmptyRows) {
      replace(nextRows);
      return;
    }
    append(nextRows);
  }

  function handleAddColors(rawValue: string) {
    const parsedColors = parseBatchColors(rawValue);
    if (parsedColors.length === 0) {
      setColorInputError("请输入颜色名称");
      return;
    }

    const invalidColors = parsedColors.filter((color) => !isLikelyColorName(color));
    if (invalidColors.length > 0) {
      setColorInputError(`“${invalidColors[0]}”不是有效的颜色名称，请重新输入`);
      return;
    }

    const nextColors = parsedColors.filter(
      (color) => !usedColorKeys.has(color.toLocaleLowerCase())
    );
    setColorInputError(null);
    appendColorRows(nextColors);
    setColorInput("");
  }

  function handleAddSuggestedColor(color: string) {
    setColorInputError(null);
    appendColorRows([color]);
  }

  function handleColorInputKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key !== "Enter") return;
    e.preventDefault();
    handleAddColors(colorInput);
  }

  return (
    <>
      {/* 遮罩：淡入淡出 */}
      <div
        onClick={onClose}
        className={cn(
          "fixed inset-0 bg-black/40 z-40 backdrop-blur-sm transition-opacity duration-300",
          open ? "opacity-100 pointer-events-auto" : "opacity-0 pointer-events-none"
        )}
      />

      {/* 抽屉：从右侧滑入 */}
      <aside
        className={cn(
          "fixed right-0 top-0 h-full w-[520px] bg-white shadow-2xl z-50 flex flex-col",
          "transition-transform duration-300 ease-out",
          open ? "translate-x-0" : "translate-x-full"
        )}
      >
        {/* 仅在客户端首次打开后渲染表单，避免 SSR hydration 不一致 */}
        {hasOpened && <>
        {/* 头部 */}
        <header className="flex items-center justify-between px-6 py-4 border-b border-gray-100 flex-shrink-0">
          <h2 className="text-base font-semibold text-gray-900">
            {isEdit ? "修改商品信息" : "新增商品"}
          </h2>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full hover:bg-gray-100 flex items-center justify-center text-gray-400"
          >
            <X size={16} />
          </button>
        </header>

        {/* 表单区 */}
        <form
          id="vehicle-form"
          onSubmit={handleSubmit(onSubmit)}
          className="flex-1 overflow-y-auto px-6 py-5 space-y-6"
        >
          {/* ── 基本信息 ── */}
          <Section icon={<Info size={14} />} title="基本信息">
            <div className="grid grid-cols-2 gap-4">
              <Field label="商品类型" error={errors.product_type?.message}>
                {lockProductType ? (
                  <StaticValue value={defaultProductType} />
                ) : (
                  <Controller
                    name="product_type"
                    control={control}
                    render={({ field }) => (
                      <PortalSelect
                        value={field.value ?? ""}
                        onChange={(value) => {
                          const nextType = value as ProductType;
                          field.onChange(nextType);
                          setColorInput("");
                          setColorInputError(null);
                          if (nextType !== "整车") {
                            replace([]);
                            setValue("vehicle_category", null);
                            setValue("vehicle_type", null);
                            setValue("motor_power", undefined as unknown as number);
                          }
                        if (nextType !== "电池") {
                          setValue("battery_spec", "");
                        }
                          if (nextType !== "配件") {
                            setValue("compatible_model", "");
                          }
                        }}
                        options={PRODUCT_TYPES}
                        hasError={!!errors.product_type}
                      />
                    )}
                  />
                )}
              </Field>
              <Field label="商品状态" error={errors.status?.message}>
                <Controller
                  name="status"
                  control={control}
                  render={({ field }) => (
                    <PortalSelect
                      value={field.value ?? ""}
                      onChange={field.onChange}
                      options={VEHICLE_STATUSES}
                      hasError={!!errors.status}
                    />
                  )}
                />
              </Field>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <Field label={isAccessoryProduct ? "所属品牌" : "品牌"} error={errors.brand?.message}>
                <Controller
                  name="brand"
                  control={control}
                  render={({ field }) => (
                    <BrandCombobox
                      value={field.value ?? ""}
                      onChange={field.onChange}
                      hasError={!!errors.brand}
                    />
                  )}
                />
              </Field>
              {isBatteryProduct ? (
                <Field label="电池规格" error={errors.battery_spec?.message}>
                  <input
                    {...register("battery_spec")}
                    className={inputCls(!!errors.battery_spec)}
                    placeholder="例如：60V48Ah水电"
                  />
                </Field>
              ) : (
                <Field
                  label={isVehicleProduct ? "车型名称" : "配件名称"}
                  error={errors.model_name?.message}
                >
                  <input
                    {...register("model_name")}
                    className={inputCls(!!errors.model_name)}
                  />
                </Field>
              )}
            </div>

            {isAccessoryProduct && (
              <Field label="所属车型" error={errors.compatible_model?.message}>
                <div className="relative">
                  <input
                    {...register("compatible_model")}
                    className={cn(inputCls(!!errors.compatible_model), "pr-11")}
                    placeholder="可手动输入，或点击右侧 + 选择车型"
                  />
                  <button
                    type="button"
                    onClick={() => setAccessoryVehiclePickerOpen(true)}
                    className="absolute right-2 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-full border border-gray-200 bg-white text-gray-400 transition-colors hover:border-blue-200 hover:text-blue-600"
                    aria-label="选择所属车型"
                  >
                    <Plus size={13} />
                  </button>
                </div>
              </Field>
            )}

            {isVehicleProduct && (
              <Field label="车辆大类" error={errors.vehicle_category?.message}>
                <Controller
                  name="vehicle_category"
                  control={control}
                  render={({ field }) => (
                    <CategoryToggle
                      value={field.value ?? null}
                      onChange={(v) => {
                        field.onChange(v);
                        if (v === "两轮车") {
                          setValue("vehicle_type", null);
                        }
                      }}
                      hasError={!!errors.vehicle_category}
                    />
                  )}
                />
              </Field>
            )}

            {/* 第三行：三轮车子类型（仅三轮车显示） */}
            {isVehicleProduct && watchedCategory === "三轮车" && (
              <Field label="车型分类" error={errors.vehicle_type?.message}>
                <Controller
                  name="vehicle_type"
                  control={control}
                  render={({ field }) => (
                    <PortalSelect
                      value={field.value ?? ""}
                      onChange={field.onChange}
                      options={vehicleTypes}
                      placeholder="请选择车型分类"
                      hasError={!!errors.vehicle_type}
                    />
                  )}
                />
              </Field>
            )}
          </Section>

          {/* ── 技术规格 ── */}
          {isVehicleProduct && (
            <Section icon={<Zap size={14} />} title="技术规格">
              <div className="grid grid-cols-2 gap-4">
                <Field label="电机功率" error={errors.motor_power?.message}>
                  <div className="relative">
                    <input
                      type="text"
                      inputMode="numeric"
                      {...register("motor_power")}
                      className={cn(inputCls(!!errors.motor_power), "pr-10")}
                    />
                    <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 text-xs">kW</span>
                  </div>
                </Field>
                <Field label="电池规格" error={errors.battery_spec?.message}>
                  <input
                    {...register("battery_spec")}
                    className={inputCls(!!errors.battery_spec)}
                  />
                </Field>
              </div>
            </Section>
          )}

          {/* ── 价格设置（车型级别） ── */}
          <Section icon={<DollarSign size={14} />} title="价格设置">
            <p className="text-xs text-gray-400 -mt-1">
              {isVehicleProduct ? "同一款整车各颜色共享价格" : "当前商品统一使用同一组价格"}
            </p>
            <div className="grid grid-cols-3 gap-3">
              <Field label="进价" error={errors.cost_price?.message}>
                <PriceInput
                  registration={register("cost_price")}
                  hasError={!!errors.cost_price}
                />
              </Field>
              <Field label="售价" error={errors.sale_price?.message}>
                <PriceInput
                  registration={register("sale_price")}
                  hasError={!!errors.sale_price}
                  highlight
                />
              </Field>
              <Field label="批发价" error={errors.wholesale_price?.message}>
                <PriceInput
                  registration={register("wholesale_price")}
                  hasError={!!errors.wholesale_price}
                />
              </Field>
            </div>
          </Section>

          {/* ── 商品主图 ── */}
          <Section icon={<Upload size={14} />} title="商品主图">
            <ImageUploader
              preview={coverPreview || watchedCover || null}
              inputRef={coverInputRef}
              onChange={handleCoverChange}
              uploading={uploadMutation.isPending}
            />
          </Section>

          {/* ── SKU 颜色款式列表 ── */}
          {isVehicleProduct && (
          <Section icon={<Layers size={14} />} title="颜色款式">
            {typeof errors.skus?.root?.message === "string" && (
              <p className="text-xs text-red-500 -mt-1">{errors.skus.root.message}</p>
            )}
            <p className="text-xs text-gray-500 -mt-1">
              这里只维护颜色款式，不维护库存数量。库存只能通过入库管理和出库管理变更。
            </p>

            <div className="rounded-xl border border-gray-100 bg-gray-50/70 p-4 space-y-3">
              <div className="space-y-1">
                <p className="text-sm font-medium text-gray-700">颜色配置</p>
                <p className="text-xs text-gray-500">
                  请输入中文颜色名称，支持回车添加，也支持用逗号一次输入多个颜色。
                </p>
              </div>

              <div className="flex gap-2">
                <input
                  value={colorInput}
                  onChange={(e) => {
                    setColorInput(e.target.value);
                    if (colorInputError) setColorInputError(null);
                  }}
                  onKeyDown={handleColorInputKeyDown}
                  list="vehicle-common-colors"
                  placeholder="输入颜色，例如：白色 或 冰沙绿，冰川蓝，炫酷灰"
                  className={cn(
                    "flex-1 w-full px-3 py-2 text-sm border rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
                    colorInputError ? "border-red-300 bg-red-50" : "border-gray-200"
                  )}
                />
                <button
                  type="button"
                  onClick={() => handleAddColors(colorInput)}
                  disabled={!colorInput.trim()}
                  className={cn(
                    "px-4 py-2 text-sm rounded-lg font-medium transition-colors",
                    colorInput.trim()
                      ? "bg-blue-600 text-white hover:bg-blue-700"
                      : "bg-gray-100 text-gray-400 cursor-not-allowed"
                  )}
                >
                  添加
                </button>
              </div>

              {colorInputError && (
                <p className="text-xs text-red-500 -mt-1">{colorInputError}</p>
              )}

              {shouldLoadSuggestedColors && suggestedColors.length > 0 && (
                <div className="rounded-xl border border-gray-200 bg-white px-3 py-3 space-y-2">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-gray-700">已有颜色</p>
                    <p className="text-xs text-gray-400">
                      同品牌、同车辆大类{watchedCategory === "三轮车" && watchedVehicleType ? "、同车型分类" : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {suggestedColors.map((color) => (
                      <button
                        key={color}
                        type="button"
                        onClick={() => handleAddSuggestedColor(color)}
                        disabled={usedColorKeys.has(color.toLocaleLowerCase())}
                        className={cn(
                          "rounded-full border px-3 py-1.5 text-sm font-medium transition-colors",
                          usedColorKeys.has(color.toLocaleLowerCase())
                            ? "cursor-default border-gray-200 bg-gray-100 text-gray-400"
                            : "border-blue-200 bg-blue-50 text-blue-700 hover:border-blue-300 hover:bg-blue-100"
                        )}
                      >
                        {color}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="rounded-xl border border-dashed border-gray-200 bg-white px-3 py-3 min-h-16">
                {fields.length > 0 && watchedSkus.some((sku) => normalizeColor(sku?.color)) ? (
                  <div className="flex flex-wrap gap-2">
                    {fields.map((field, index) => (
                      <ColorTag
                        key={field.id}
                        index={index}
                        errors={errors}
                        colorValue={watchedSkus[index]?.color ?? ""}
                        onRemove={() => remove(index)}
                      />
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-gray-400">暂未添加颜色，先从上方输入颜色后点击添加。</p>
                )}
              </div>
            </div>
          </Section>
          )}
        </form>

        {/* 底部 */}
        <footer className="px-6 py-4 border-t border-gray-100 flex gap-3 flex-shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="flex-1 py-2.5 text-sm text-gray-700 border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors font-medium"
          >
            取消
          </button>
          <button
            type="submit"
            form="vehicle-form"
            disabled={isLoading}
            className={cn(
              "flex-1 py-2.5 text-sm text-white bg-blue-600 rounded-lg font-medium transition-colors",
              isLoading ? "opacity-60 cursor-not-allowed" : "hover:bg-blue-700"
            )}
          >
            {isLoading ? (
              <span className="flex items-center justify-center gap-2">
                <Loader2 size={14} className="animate-spin" />
                保存中...
              </span>
            ) : "保存"}
          </button>
        </footer>
        </>}
      </aside>

      <AccessoryVehiclePickerDialog
        open={accessoryVehiclePickerOpen}
        onClose={() => setAccessoryVehiclePickerOpen(false)}
        selectedBrand={watchedBrand}
        selectedModelName={watchedCompatibleModel ?? ""}
        vehicleTypes={vehicleTypes}
        onSelect={(selectedVehicle) => {
          setValue("brand", selectedVehicle.brand, {
            shouldDirty: true,
            shouldValidate: true,
          });
          setValue("compatible_model", selectedVehicle.model_name, {
            shouldDirty: true,
            shouldValidate: true,
          });
        }}
      />
    </>
  );
}

/* ─── SKU 颜色款式行 ─── */

interface ColorTagProps {
  index: number;
  errors: ReturnType<typeof useForm<VehicleFormValues>>["formState"]["errors"];
  colorValue: string;
  onRemove?: () => void;
}

function ColorTag({ index, errors, colorValue, onRemove }: ColorTagProps) {
  const skuErrors = errors.skus?.[index];
  const normalizedColor = normalizeColor(colorValue);

  return (
    <div className="inline-flex flex-col gap-1">
      <div
        className={cn(
          "inline-flex items-center gap-2 rounded-full border px-3 py-2 bg-gray-50",
          skuErrors?.color ? "border-red-300 bg-red-50" : "border-gray-200"
        )}
      >
        <span className="text-sm text-gray-700 whitespace-nowrap">
          {normalizedColor || `颜色${index + 1}`}
        </span>
        {onRemove && (
          <button
            type="button"
            onClick={onRemove}
            className="text-red-400 hover:text-red-600 transition-colors"
            aria-label={`删除颜色 ${normalizedColor || index + 1}`}
          >
            <Trash2 size={13} />
          </button>
        )}
      </div>
      {skuErrors?.color?.message && (
        <p className="text-xs text-red-500 px-1">{skuErrors.color.message}</p>
      )}
    </div>
  );
}

/* ─── ImageUploader（主封面） ─── */

function ImageUploader({
  preview,
  inputRef,
  onChange,
  uploading,
}: {
  preview: string | null;
  inputRef: React.RefObject<HTMLInputElement | null>;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  uploading: boolean;
}) {
  function handlePickerOpen() {
    if (!inputRef.current || uploading) return;
    // Reset the input so selecting the same file still fires onChange.
    inputRef.current.value = "";
    inputRef.current.click();
  }

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={onChange}
        disabled={uploading}
      />
      <div
        onClick={handlePickerOpen}
        className={cn(
          "relative border-2 border-dashed border-gray-200 rounded-xl overflow-hidden cursor-pointer bg-gradient-to-br from-slate-100 via-white to-slate-100",
          "hover:border-blue-400 transition-colors",
          uploading && "pointer-events-none opacity-90",
          preview ? "h-48" : "h-32"
        )}
      >
        {preview ? (
          <>
            <Image
              src={preview}
              alt=""
              fill
              aria-hidden="true"
              className="object-cover scale-110 blur-xl opacity-20"
              unoptimized
            />
            <Image
              src={preview}
              alt="封面"
              fill
              className="object-contain p-3"
              unoptimized
            />
            {uploading && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-white/70 backdrop-blur-sm text-gray-700">
                <Loader2 size={22} className="animate-spin" />
                <span className="text-xs">上传中...</span>
              </div>
            )}
          </>
        ) : (
          <div className="h-full flex flex-col items-center justify-center text-gray-400 gap-2">
            {uploading ? <Loader2 size={22} className="animate-spin" /> : <Upload size={22} />}
            <span className="text-xs">{uploading ? "上传中..." : "点击或拖拽图片到此区域"}</span>
          </div>
        )}
      </div>
    </>
  );
}

/* ─── 工具组件 ─── */

function Section({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="flex items-center gap-1.5 mb-3">
        <span className="text-blue-600">{icon}</span>
        <h3 className="text-sm font-semibold text-gray-700">{title}</h3>
      </div>
      <div className="space-y-3">{children}</div>
    </div>
  );
}

function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-xs text-gray-500 mb-1.5">{label}</label>
      {children}
      {error && <p className="text-xs text-red-500 mt-1">{error}</p>}
    </div>
  );
}

function StaticValue({ value }: { value: string }) {
  return (
    <div className="flex h-9 items-center rounded-lg border border-gray-200 bg-gray-50 px-3 text-sm text-gray-700">
      {value}
    </div>
  );
}

function PriceInput({
  registration,
  hasError,
  highlight = false,
}: {
  registration: UseFormRegisterReturn;
  hasError: boolean;
  highlight?: boolean;
}) {
  return (
    <div className="relative">
      <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-sm select-none">¥</span>
      <input
        type="text"
        inputMode="decimal"
        {...registration}
        className={cn(
          "w-full pl-7 pr-3 py-2 text-sm border rounded-lg transition-colors",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          "[appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none",
          hasError ? "border-red-300 bg-red-50" : "border-gray-200 bg-white",
          highlight && "text-blue-600 font-medium"
        )}
      />
    </div>
  );
}

function inputCls(hasError: boolean, readOnly = false) {
  return cn(
    "w-full px-3 py-2 text-sm border rounded-lg transition-colors",
    "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
    hasError ? "border-red-300 bg-red-50" : "border-gray-200",
    readOnly ? "bg-gray-50 text-gray-500 cursor-default" : "bg-white"
  );
}

/* ─── Portal 下拉选择（用于 transform 容器内，避免原生 select 定位偏移） ─── */

interface PortalSelectProps {
  value: string;
  onChange: (v: string) => void;
  options: string[];
  placeholder?: string;
  hasError?: boolean;
}

function PortalSelect({
  value,
  onChange,
  options,
  placeholder = "请选择",
  hasError = false,
}: PortalSelectProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<React.CSSProperties>({});

  function updatePosition() {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    setPanelStyle({
      position: "fixed",
      top: rect.bottom + 4,
      left: rect.left,
      width: rect.width,
      zIndex: 9999,
    });
  }

  function handleToggle() {
    if (open) { setOpen(false); return; }
    updatePosition();
    setOpen(true);
  }

  useEffect(() => {
    if (!open) return;
    function onMouseDown(e: MouseEvent) {
      if (
        triggerRef.current?.contains(e.target as Node) ||
        panelRef.current?.contains(e.target as Node)
      ) return;
      setOpen(false);
    }
    document.addEventListener("mousedown", onMouseDown);
    return () => document.removeEventListener("mousedown", onMouseDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("resize", updatePosition);
    return () => {
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("resize", updatePosition);
    };
  }, [open]);

  const label = value || placeholder;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onClick={handleToggle}
        className={cn(
          "w-full flex items-center justify-between h-9 px-3 text-sm border rounded-lg bg-white transition-colors",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          open ? "border-blue-400 ring-2 ring-blue-500/20" : hasError ? "border-red-300 bg-red-50" : "border-gray-200 hover:border-gray-300"
        )}
      >
        <span className={value ? "text-gray-800" : "text-gray-400"}>{label}</span>
        <ChevronDown
          size={13}
          className={cn(
            "text-gray-400 flex-shrink-0 ml-1 transition-transform duration-150",
            open && "rotate-180"
          )}
        />
      </button>

      {open && createPortal(
        <div
          ref={panelRef}
          style={panelStyle}
          className="bg-white border border-gray-200 rounded-lg shadow-lg py-1 overflow-hidden"
        >
          {options.map((opt) => (
            <button
              key={opt}
              type="button"
              onMouseDown={() => { onChange(opt); setOpen(false); }}
              className={cn(
                "flex items-center justify-between w-full px-3 py-2 text-sm text-left transition-colors",
                opt === value ? "text-blue-600 bg-blue-50 font-medium" : "text-gray-700 hover:bg-gray-50"
              )}
            >
              {opt}
              {opt === value && <Check size={13} className="flex-shrink-0 ml-1 text-blue-500" />}
            </button>
          ))}
        </div>,
        document.body
      )}
    </>
  );
}

/* ─── 车辆大类切换按钮 ─── */

function CategoryToggle({
  value,
  onChange,
  hasError,
}: {
  value: string | null;
  onChange: (v: string) => void;
  hasError: boolean;
}) {
  const options = [
    { key: "三轮车" },
    { key: "两轮车" },
  ];

  return (
    <div
      className={cn(
        "flex h-9 rounded-lg border overflow-hidden",
        hasError ? "border-red-300" : "border-gray-200"
      )}
    >
      {options.map((opt, i) => {
        const active = value === opt.key;
        return (
          <button
            key={opt.key}
            type="button"
            onClick={() => onChange(opt.key)}
            className={cn(
                "flex-1 flex items-center justify-center text-sm font-medium transition-all duration-150 select-none",
                i === 0 && "border-r border-gray-200",
                active
                  ? "bg-blue-600 text-white border-blue-600"
                  : "bg-white text-gray-500 hover:bg-gray-50"
              )}
            >
              {opt.key}
          </button>
        );
      })}
    </div>
  );
}

/* ─── 品牌 Combobox（可输入 + 可选择已有品牌） ─── */

function BrandCombobox({
  value,
  onChange,
  hasError,
}: {
  value: string;
  onChange: (v: string) => void;
  hasError: boolean;
}) {
  const { data: allBrands = [] } = useBrands("全部");
  const [open, setOpen] = useState(false);
  const [isFiltering, setIsFiltering] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<React.CSSProperties>({});

  const normalizedValue = value.trim().toLowerCase();
  const filtered = isFiltering
    ? allBrands.filter((brand) => brand.toLowerCase().includes(normalizedValue))
    : allBrands;

  function updatePosition() {
    if (!inputRef.current) return;
    const rect = inputRef.current.getBoundingClientRect();
    setPanelStyle({
      position: "fixed",
      top: rect.bottom + 4,
      left: rect.left,
      width: rect.width,
      zIndex: 9999,
    });
  }

  function handleFocus() {
    updatePosition();
    setIsFiltering(false);
    setOpen(true);
  }

  function handleSelect(brand: string) {
    onChange(brand);
    setIsFiltering(false);
    setOpen(false);
    inputRef.current?.blur();
  }

  // 失焦时：若输入内容和已有品牌大小写不同但实质相同，自动修正为规范写法
  function handleBlur() {
    const match = allBrands.find(
      (b) => b.toLowerCase() === value.trim().toLowerCase()
    );
    if (match && match !== value) onChange(match);
    setIsFiltering(false);
    // 延迟关闭，让点击下拉项的 mousedown 先触发
    setTimeout(() => setOpen(false), 150);
  }

  // 点击外部关闭
  useEffect(() => {
    if (!open) return;
    function onMouseDown(e: MouseEvent) {
      if (
        inputRef.current?.contains(e.target as Node) ||
        panelRef.current?.contains(e.target as Node)
      )
        return;
      setOpen(false);
    }
    document.addEventListener("mousedown", onMouseDown);
    return () => document.removeEventListener("mousedown", onMouseDown);
  }, [open]);

  // 滚动/缩放同步面板位置
  useEffect(() => {
    if (!open) return;
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("resize", updatePosition);
    return () => {
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("resize", updatePosition);
    };
  }, [open]);

  return (
    <div className="relative">
      <input
        ref={inputRef}
        type="text"
        value={value}
        onChange={(e) => {
          setIsFiltering(true);
          onChange(e.target.value);
          if (!open) {
            updatePosition();
            setOpen(true);
          }
        }}
        onFocus={handleFocus}
        onBlur={handleBlur}
        placeholder="输入或选择品牌"
        className={cn(
          "w-full px-3 py-2 pr-8 text-sm border rounded-lg transition-colors bg-white",
          "focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400",
          hasError ? "border-red-300 bg-red-50" : "border-gray-200"
        )}
      />
      {/* 下拉箭头图标 */}
      <ChevronDown
        size={13}
        className={cn(
          "absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none transition-transform duration-150",
          open && "rotate-180"
        )}
      />

      {/* 下拉面板：用 Portal 渲染到 body，绕过 <aside> transform 的 containing block 限制 */}
      {open && filtered.length > 0 && createPortal(
        <div
          ref={panelRef}
          style={panelStyle}
          className="bg-white border border-gray-200 rounded-lg shadow-lg py-1 overflow-hidden"
        >
          {filtered.map((brand) => (
            <button
              key={brand}
              type="button"
              onMouseDown={() => handleSelect(brand)}
              className={cn(
                "flex items-center w-full px-3 py-2 text-sm text-left transition-colors",
                brand === value
                  ? "text-blue-600 bg-blue-50 font-medium"
                  : "text-gray-700 hover:bg-gray-50"
              )}
            >
              {brand}
            </button>
          ))}
        </div>,
        document.body
      )}
    </div>
  );
}
