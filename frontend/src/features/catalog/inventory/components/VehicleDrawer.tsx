"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useForm, Controller, useFieldArray, type UseFormRegisterReturn } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  X, Upload, Zap, Info, Loader2, Layers, DollarSign, ChevronDown, Check, Plus, Palette, Images,
} from "lucide-react";
import Image from "next/image";
import { AccessoryVehiclePickerDialog } from "@/features/catalog/inventory/components/AccessoryVehiclePickerDialog";
import { VehicleImageLibraryDialog } from "@/features/catalog/inventory/components/VehicleImageLibraryDialog";
import { cn } from "@/shared/lib/utils";
import { PortalDropdown } from "@/shared/ui";
import { vehicleFormSchema, type VehicleFormValues } from "@/features/catalog/inventory/schemas/vehicle";
import { PRODUCT_TYPES, getProductTypeLabel } from "@/features/catalog/inventory/types/vehicle";
import type { ProductType, Vehicle, VehicleType } from "@/features/catalog/inventory/types/vehicle";
import { fetchVehicles } from "@/features/catalog/inventory/api/vehicles";
import type { ColorGroup } from "@/features/catalog/color-groups/types/color-group";
import {
  useColorGroups,
  useCreateColorGroup,
  useUpdateColorGroup,
} from "@/features/catalog/color-groups/hooks/useColorGroups";
import { normalizeColor } from "@/features/catalog/color-groups/lib/colorValidation";
import { ColorTagEditor, mergeColorLists } from "@/features/catalog/color-groups/components/ColorTagEditor";
import {
  useCreateVehicle,
  useUpdateVehicle,
  useUploadVehicleImage,
  useBrands,
} from "@/features/catalog/inventory/hooks/useVehicles";
import { useCreateCatalogBrand } from "@/features/catalog/brands/hooks/useBrands";

interface VehicleDrawerProps {
  open: boolean;
  onClose: () => void;
  vehicle?: Vehicle | null;
  vehicleTypes?: VehicleType[];
  defaultProductType?: ProductType;
  lockProductType?: boolean;
}

type ColorGroupQuickDialogMode = "create" | "append";

type ColorGroupQuickDialogState =
  | { open: false; mode: ColorGroupQuickDialogMode }
  | { open: true; mode: ColorGroupQuickDialogMode };

interface ColorGroupQuickDialogSubmit {
  name?: string;
  colors: string[];
}

const EMPTY_SKU = {
  color: "",
};

const DUPLICATE_MODEL_NAME_MESSAGE = "车型名称已存在";
const DUPLICATE_BATTERY_NAME_MESSAGE = "该品牌下电池名称已存在";
const JINPENG_OFFICIAL_WEBSITE_URL = "https://www.jpddc.com/";

function normalizeVehicleModelNameForCompare(value: string | null | undefined) {
  return (value ?? "").trim().replace(/\s+/g, " ").toLocaleLowerCase();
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

function buildFormPayload(data: VehicleFormValues) {
  if (data.product_type === "整车") {
    return {
      ...data,
      color_group_id: data.color_group_id ?? null,
      compatible_model: "",
      skus: normalizeSkuList(data.skus),
    };
  }

  if (data.product_type === "电池") {
    return {
      ...data,
      model_name: data.model_name?.trim() ?? "",
      compatible_model: "",
      color_group_id: null,
      vehicle_category: null,
      vehicle_type: null,
      motor_power: undefined as unknown as number,
      battery_spec: "",
      skus: [],
    };
  }

  return {
    ...data,
    battery_spec: "",
    color_group_id: null,
    vehicle_category: null,
    vehicle_type: null,
    motor_power: undefined as unknown as number,
    skus: [],
  };
}

function buildColorChoices(group: ColorGroup | null, selectedColors: string[]) {
  const groupColors = group?.colors ?? [];
  const groupColorKeys = new Set(groupColors.map((color) => color.toLocaleLowerCase()));
  const choices = groupColors.map((color) => ({ color, historical: false }));

  selectedColors.forEach((color) => {
    if (groupColorKeys.has(color.toLocaleLowerCase())) return;
    choices.push({ color, historical: true });
  });

  return choices;
}

export function VehicleDrawer({
  open,
  onClose,
  vehicle,
  vehicleTypes = [],
  defaultProductType = "整车",
  lockProductType = false,
}: VehicleDrawerProps) {
  const isEdit = !!vehicle;
  const coverInputRef = useRef<HTMLInputElement>(null);
  const [coverPreview, setCoverPreview] = useState<string | null>(null);
  const [accessoryVehiclePickerOpen, setAccessoryVehiclePickerOpen] = useState(false);
  const [vehicleImageLibraryOpen, setVehicleImageLibraryOpen] = useState(false);
  const [colorGroupDialog, setColorGroupDialog] = useState<ColorGroupQuickDialogState>({
    open: false,
    mode: "create",
  });
  // 首次打开后才渲染表单内容，避免 SSR/Hydration 时默认值不一致。
  const [hasOpened, setHasOpened] = useState(false);
  useEffect(() => { if (open) setHasOpened(true); }, [open]);

  const createMutation = useCreateVehicle();
  const updateMutation = useUpdateVehicle();
  const uploadMutation = useUploadVehicleImage();
  const createColorGroupMutation = useCreateColorGroup();
  const updateColorGroupMutation = useUpdateColorGroup();

  const {
    register,
    handleSubmit,
    reset,
    control,
    setValue,
    setError,
    clearErrors,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<VehicleFormValues>({
    resolver: zodResolver(vehicleFormSchema),
  });

  const { replace } = useFieldArray({
    control,
    name: "skus",
  });

  // 打开时重置表单
  useEffect(() => {
    if (!open) return;

    if (vehicle) {
      reset({
        product_type: lockProductType ? defaultProductType : vehicle.product_type,
        color_group_id: vehicle.color_group_id,
        brand: vehicle.brand,
        model_name: vehicle.model_name,
        compatible_model: vehicle.compatible_model ?? "",
        vehicle_category: vehicle.vehicle_category,
        vehicle_type: vehicle.vehicle_type ?? undefined,
        motor_power: vehicle.motor_power ?? (undefined as unknown as number),
        battery_spec: vehicle.product_type === "整车" ? vehicle.battery_spec ?? "" : "",
        cost_price: vehicle.cost_price ?? "",
        sale_price: vehicle.sale_price ?? "",
        wholesale_price: vehicle.wholesale_price ?? "",
        image_url: vehicle.image_url ?? "",
        skus: vehicle.skus.map((s) => ({
          color: s.color ?? "",
        })),
      });
      setCoverPreview(vehicle.image_url ?? null);
    } else {
      reset({
        product_type: defaultProductType,
        color_group_id: null,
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
        skus: [],
      });
      setCoverPreview(null);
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

  async function validateProductNameUnique(
    modelName: string | null | undefined,
    productType: ProductType
  ) {
    if (productType !== "整车" && productType !== "电池") {
      clearErrors("model_name");
      return true;
    }

    const normalizedName = normalizeVehicleModelNameForCompare(modelName);
    if (!normalizedName) return true;
    if (productType === "电池" && !normalizedBrand) return true;

    try {
      const result = await fetchVehicles({
        product_type: productType,
        brand: productType === "电池" ? normalizedBrand : undefined,
        search: normalizedName,
        limit: 100,
      });
      const duplicate = result.items.find((item) => (
        item.id !== vehicle?.id &&
        normalizeVehicleModelNameForCompare(item.model_name) === normalizedName
      ));

      if (duplicate) {
        setError("model_name", {
          type: "manual",
          message: productType === "电池"
            ? DUPLICATE_BATTERY_NAME_MESSAGE
            : DUPLICATE_MODEL_NAME_MESSAGE,
        });
        return false;
      }
      clearErrors("model_name");
      return true;
    } catch {
      return true;
    }
  }

  async function onSubmit(data: VehicleFormValues) {
    const payload = buildFormPayload({
      ...data,
      product_type: lockProductType ? defaultProductType : data.product_type,
    });

    const isUniqueModelName = await validateProductNameUnique(
      payload.model_name,
      payload.product_type
    );
    if (!isUniqueModelName) return;

    try {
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
    } catch (error) {
      if (
        error instanceof Error &&
        [DUPLICATE_MODEL_NAME_MESSAGE, DUPLICATE_BATTERY_NAME_MESSAGE].some((message) =>
          error.message.includes(message)
        )
      ) {
        setError("model_name", {
          type: "server",
          message: error.message.includes(DUPLICATE_BATTERY_NAME_MESSAGE)
            ? DUPLICATE_BATTERY_NAME_MESSAGE
            : DUPLICATE_MODEL_NAME_MESSAGE,
        });
        return;
      }
      throw error;
    }
  }

  const isLoading =
    isSubmitting ||
    createMutation.isPending ||
    updateMutation.isPending ||
    uploadMutation.isPending ||
    createColorGroupMutation.isPending ||
    updateColorGroupMutation.isPending;

  const watchedCover = watch("image_url");
  const watchedProductType = watch("product_type");
  const currentProductType = lockProductType ? defaultProductType : (watchedProductType ?? defaultProductType);
  const watchedBrand = watch("brand");
  const normalizedBrand = (watchedBrand ?? "").trim();
  const watchedCategory = watch("vehicle_category");
  const watchedCompatibleModel = watch("compatible_model");
  const watchedColorGroupId = watch("color_group_id") ?? "";
  const watchedSkuValue = watch("skus");
  const watchedSkus = useMemo(() => watchedSkuValue ?? [], [watchedSkuValue]);
  const isVehicleProduct = watchedProductType === "整车";
  const isBatteryProduct = watchedProductType === "电池";
  const isAccessoryProduct = watchedProductType === "配件";
  const shouldLoadColorGroups = isVehicleProduct && open && Boolean(normalizedBrand);
  const {
    data: colorGroups = [],
    isLoading: colorGroupsLoading,
    refetch: refetchColorGroups,
  } = useColorGroups({
    brand: normalizedBrand,
    enabled: shouldLoadColorGroups,
  });

  useEffect(() => {
    if (isVehicleProduct || isBatteryProduct) return;
    clearErrors("model_name");
  }, [clearErrors, isBatteryProduct, isVehicleProduct]);

  useEffect(() => {
    if (isAccessoryProduct) return;
    setAccessoryVehiclePickerOpen(false);
  }, [isAccessoryProduct]);

  useEffect(() => {
    if (open) return;
    setAccessoryVehiclePickerOpen(false);
    setVehicleImageLibraryOpen(false);
    setColorGroupDialog({ open: false, mode: "create" });
  }, [open]);

  const colorGroupOptions = useMemo(
    () => colorGroups.map((group) => ({ value: group.id, label: group.name })),
    [colorGroups]
  );
  const selectedColorGroup = useMemo(
    () => colorGroups.find((group) => group.id === watchedColorGroupId) ?? null,
    [colorGroups, watchedColorGroupId]
  );
  const selectedColors = useMemo(
    () => normalizeSkuList(watchedSkus).map((sku) => sku.color),
    [watchedSkus]
  );
  const selectedColorKeys = useMemo(
    () => new Set(selectedColors.map((color) => color.toLocaleLowerCase())),
    [selectedColors]
  );
  const colorChoices = useMemo(
    () => buildColorChoices(selectedColorGroup, selectedColors),
    [selectedColorGroup, selectedColors]
  );

  useEffect(() => {
    if (!open || !isVehicleProduct) return;
    if (!normalizedBrand) {
      if (watchedColorGroupId) {
        setValue("color_group_id", null, {
          shouldDirty: true,
          shouldValidate: true,
        });
      }
      if (selectedColors.length > 0) replace([]);
      return;
    }
    if (colorGroupsLoading || !watchedColorGroupId) return;
    const groupStillAvailable = colorGroups.some((group) => group.id === watchedColorGroupId);
    if (!groupStillAvailable) {
      setValue("color_group_id", null, {
        shouldDirty: true,
        shouldValidate: true,
      });
      replace([]);
    }
  }, [
    colorGroups,
    colorGroupsLoading,
    isVehicleProduct,
    normalizedBrand,
    open,
    replace,
    selectedColors.length,
    setValue,
    watchedColorGroupId,
  ]);

  function setSelectedColors(colors: string[]) {
    replace(colors.map((color) => ({ ...EMPTY_SKU, color })));
  }

  function handleColorGroupChange(groupId: string) {
    setValue("color_group_id", groupId || null, {
      shouldDirty: true,
      shouldValidate: true,
    });
    const group = colorGroups.find((item) => item.id === groupId);
    const allowed = new Set(group?.colors ?? []);
    setSelectedColors(selectedColors.filter((color) => allowed.has(color)));
  }

  function handleToggleColor(color: string) {
    const key = color.toLocaleLowerCase();
    if (selectedColorKeys.has(key)) {
      setSelectedColors(selectedColors.filter((item) => item.toLocaleLowerCase() !== key));
      return;
    }
    setSelectedColors([...selectedColors, color]);
  }

  async function handleQuickColorGroupSubmit(payload: ColorGroupQuickDialogSubmit) {
    if (!normalizedBrand) {
      throw new Error("先填写品牌");
    }

    if (colorGroupDialog.mode === "create") {
      const createdGroup = await createColorGroupMutation.mutateAsync({
        brand: normalizedBrand,
        name: payload.name ?? "",
        colors: payload.colors,
      });
      await refetchColorGroups();
      setValue("color_group_id", createdGroup.id, {
        shouldDirty: true,
        shouldValidate: true,
      });
      setSelectedColors(createdGroup.colors);
      clearErrors("color_group_id");
      clearErrors("skus");
      return;
    }

    if (!selectedColorGroup) {
      throw new Error("请先选择颜色组");
    }

    const addedColors = payload.colors;
    const nextGroupColors = mergeColorLists(selectedColorGroup.colors, addedColors);
    const updatedGroup = await updateColorGroupMutation.mutateAsync({
      id: selectedColorGroup.id,
      payload: {
        brand: selectedColorGroup.brand,
        name: selectedColorGroup.name,
        colors: nextGroupColors,
      },
    });
    await refetchColorGroups();
    setValue("color_group_id", updatedGroup.id, {
      shouldDirty: true,
      shouldValidate: true,
    });
    setSelectedColors(mergeColorLists(selectedColors, addedColors));
    clearErrors("skus");
  }

  return (
    <>
      <div
        onClick={onClose}
        className={cn(
          "fixed inset-0 z-40 transition-opacity duration-300",
          open ? "opacity-100 pointer-events-auto" : "opacity-0 pointer-events-none"
        )}
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
      />

      <aside
        className={cn(
          "fixed right-0 top-0 h-full w-[540px] z-50 flex flex-col",
          "transition-transform duration-300 ease-out",
          open ? "translate-x-0" : "translate-x-full"
        )}
        style={{ backgroundColor: "var(--color-surface)", boxShadow: "var(--shadow-lg)" }}
      >
        {hasOpened && <>
        <header
          className="flex items-center justify-between px-6 py-5 flex-shrink-0"
          style={{ borderBottom: "1px solid var(--color-hairline)" }}
        >
          <div>
            <h2 className="font-display text-[20px] tracking-tight" style={{ color: "var(--color-ink)" }}>
              {isEdit ? "修改商品信息" : "新增商品"}
            </h2>
          </div>
          <button
            onClick={onClose}
            className="btn-ghost p-2"
            style={{ color: "var(--color-ink-muted)" }}
            aria-label="关闭"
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
            <div className={cn("grid gap-4", isBatteryProduct ? "grid-cols-1" : "grid-cols-2")}>
              <Field label="商品类型" error={errors.product_type?.message}>
                {lockProductType ? (
                  <StaticValue value={getProductTypeLabel(defaultProductType)} />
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
                          if (nextType !== "整车") {
                            replace([]);
                            setValue("color_group_id", null);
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
                        getOptionLabel={getProductTypeLabel}
                        hasError={!!errors.product_type}
                      />
                    )}
                  />
                )}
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
              <Field
                label={isVehicleProduct ? "车型名称" : isBatteryProduct ? "电池名称" : "配件名称"}
                error={errors.model_name?.message}
              >
                <input
                  {...register("model_name", {
                    onChange: () => {
                      if (
                        errors.model_name?.message === DUPLICATE_MODEL_NAME_MESSAGE ||
                        errors.model_name?.message === DUPLICATE_BATTERY_NAME_MESSAGE
                      ) {
                        clearErrors("model_name");
                      }
                    },
                    onBlur: (event: React.FocusEvent<HTMLInputElement>) => {
                      void validateProductNameUnique(event.target.value, currentProductType);
                    },
                  })}
                  className={inputCls(!!errors.model_name)}
                  placeholder={isBatteryProduct ? "例如：4812金彭专用" : undefined}
                />
              </Field>
            </div>

            {isAccessoryProduct && (
              <Field label="所属车型" error={errors.compatible_model?.message}>
                <div className="relative">
                  <input
                    {...register("compatible_model")}
                    className={cn(inputCls(!!errors.compatible_model), "pr-11")}
                    placeholder="输入或点击 + 选择"
                  />
                  <button
                    type="button"
                    onClick={() => setAccessoryVehiclePickerOpen(true)}
                    className="absolute right-2 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center transition-colors"
                    style={{
                      borderRadius: "var(--radius-full)",
                      border: "1px solid var(--color-hairline)",
                      backgroundColor: "var(--color-surface)",
                      color: "var(--color-ink-muted)",
                    }}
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
                    <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-[var(--color-ink-faint)]">kW</span>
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
            <p className="-mt-1 text-xs text-[var(--color-ink-faint)]">
              {isVehicleProduct ? "价格按车型共享" : "统一价格"}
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
          <Section
            icon={<Upload size={14} />}
            title="商品主图"
            titleAction={
              <a
                href={JINPENG_OFFICIAL_WEBSITE_URL}
                target="_blank"
                rel="noreferrer"
                className="text-[12px] font-medium text-[var(--color-ink-muted)] transition-colors hover:text-[var(--color-ink)] hover:underline focus-visible:outline-none"
              >
                金彭官网
              </a>
            }
          >
            <ImageUploader
              preview={coverPreview || watchedCover || null}
              inputRef={coverInputRef}
              onChange={handleCoverChange}
              uploading={uploadMutation.isPending}
              showLibrary={isVehicleProduct}
              onLibraryOpen={() => setVehicleImageLibraryOpen(true)}
            />
          </Section>

          {/* ── SKU 颜色款式列表 ── */}
          {isVehicleProduct && (
          <Section icon={<Layers size={14} />} title="颜色款式">
            {typeof errors.skus?.root?.message === "string" && (
              <p className="text-[11.5px] -mt-1" style={{ color: "var(--color-danger)" }}>
                {errors.skus.root.message}
              </p>
            )}
            {errors.skus?.[0]?.color?.message && (
              <p className="text-[11.5px] -mt-1" style={{ color: "var(--color-danger)" }}>
                {errors.skus[0]?.color?.message}
              </p>
            )}
            <div
              className="p-4 space-y-3"
              style={{
                borderRadius: "var(--radius-lg)",
                border: "1px solid var(--color-hairline)",
                backgroundColor: "var(--color-surface-muted)",
              }}
            >
              <div className="space-y-1">
                <p className="label-caps" style={{ color: "var(--color-ink)" }}>
                  颜色配置
                </p>
                {isEdit ? (
                  <p className="text-[12px]" style={{ color: "var(--color-ink-muted)" }}>
                    已有入库记录的车型仍可新增颜色；原有颜色、库存和历史记录会保留，旧颜色不能删除或改名。
                  </p>
                ) : null}
              </div>

              <Field label="颜色组" error={errors.color_group_id?.message}>
                <div className="flex gap-2">
                  <div className="min-w-0 flex-1">
                    <PortalDropdown
                      value={watchedColorGroupId}
                      onChange={handleColorGroupChange}
                      options={colorGroupOptions}
                      placeholder={
                        !normalizedBrand
                          ? "先填写品牌"
                          : colorGroupsLoading
                            ? "颜色组加载中"
                            : "选择颜色组"
                      }
                      disabled={!normalizedBrand}
                      loading={colorGroupsLoading}
                      hasError={!!errors.color_group_id}
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setColorGroupDialog({ open: true, mode: "create" })}
                    disabled={!normalizedBrand}
                    title={!normalizedBrand ? "先填写品牌" : undefined}
                    className={cn(
                      "btn-outline flex-shrink-0 px-3",
                      !normalizedBrand && "cursor-not-allowed opacity-50"
                    )}
                  >
                    <Plus size={14} />
                    新建颜色组
                  </button>
                </div>
              </Field>

              <div
                className="px-3 py-3 min-h-16"
                style={{
                  borderRadius: "var(--radius-md)",
                  border: "1px dashed var(--color-hairline)",
                  backgroundColor: "var(--color-surface)",
                }}
              >
                <div className="mb-3 flex items-center justify-between gap-2">
                  <p className="label-caps" style={{ color: "var(--color-ink)" }}>
                    组内颜色
                  </p>
                  {selectedColorGroup ? (
                    <button
                      type="button"
                      onClick={() => setColorGroupDialog({ open: true, mode: "append" })}
                      disabled={updateColorGroupMutation.isPending}
                      className={cn(
                        "btn-outline px-2.5 py-1.5 text-[12px]",
                        updateColorGroupMutation.isPending && "cursor-not-allowed opacity-60"
                      )}
                    >
                      <Plus size={13} />
                      添加颜色
                    </button>
                  ) : null}
                </div>
                {colorChoices.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {colorChoices.map(({ color, historical }) => (
                      <ColorOptionChip
                        key={color}
                        color={color}
                        selected={selectedColorKeys.has(color.toLocaleLowerCase())}
                        historical={historical}
                        onToggle={() => handleToggleColor(color)}
                      />
                    ))}
                  </div>
                ) : (
                  <p className="text-[12.5px]" style={{ color: "var(--color-ink-faint)" }}>
                    {!normalizedBrand
                      ? "请先填写品牌。"
                      : watchedColorGroupId
                        ? "当前颜色组暂无颜色。"
                        : "请选择当前品牌的颜色组。"}
                  </p>
                )}
              </div>
            </div>
          </Section>
          )}
        </form>

        <footer
          className="px-6 py-4 flex gap-3 flex-shrink-0"
          style={{
            borderTop: "1px solid var(--color-hairline)",
            backgroundColor: "var(--color-surface-muted)",
          }}
        >
          <button type="button" onClick={onClose} className="btn-outline flex-1 justify-center">
            取消
          </button>
          <button
            type="submit"
            form="vehicle-form"
            disabled={isLoading}
            className={cn("btn-ink flex-1 justify-center", isLoading && "opacity-60 cursor-not-allowed")}
          >
            {isLoading ? (
              <>
                <Loader2 size={14} className="animate-spin" />
                保存中...
              </>
            ) : (
              "保存"
            )}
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
      <VehicleImageLibraryDialog
        open={vehicleImageLibraryOpen}
        onClose={() => setVehicleImageLibraryOpen(false)}
        selectedImageUrl={watchedCover || null}
        initialCategory={watchedCategory === "两轮车" ? "两轮" : "全部"}
        onSelect={(image) => {
          setValue("image_url", image.imageUrl, {
            shouldDirty: true,
            shouldValidate: true,
          });
          setCoverPreview(image.imageUrl);
          if (coverInputRef.current) coverInputRef.current.value = "";
        }}
      />
      <ColorGroupQuickDialog
        open={colorGroupDialog.open}
        mode={colorGroupDialog.mode}
        brand={normalizedBrand}
        selectedGroup={selectedColorGroup}
        busy={createColorGroupMutation.isPending || updateColorGroupMutation.isPending}
        onClose={() => setColorGroupDialog({ open: false, mode: "create" })}
        onSubmit={handleQuickColorGroupSubmit}
      />
    </>
  );
}

function ColorGroupQuickDialog({
  open,
  mode,
  brand,
  selectedGroup,
  busy,
  onClose,
  onSubmit,
}: {
  open: boolean;
  mode: ColorGroupQuickDialogMode;
  brand: string;
  selectedGroup: ColorGroup | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (payload: ColorGroupQuickDialogSubmit) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [colors, setColors] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const isCreate = mode === "create";

  useEffect(() => {
    if (!open) return;
    setName("");
    setColors([]);
    setError(null);
  }, [mode, open, selectedGroup?.id]);

  if (!open) return null;

  async function handleSubmit() {
    const normalizedName = name.trim();

    if (!brand) {
      setError("先填写品牌");
      return;
    }

    if (isCreate && !normalizedName) {
      setError("请填写颜色组名称");
      return;
    }

    if (!isCreate && !selectedGroup) {
      setError("请先选择颜色组");
      return;
    }

    if (colors.length === 0) {
      setError("请至少添加一个颜色");
      return;
    }

    try {
      await onSubmit({
        name: isCreate ? normalizedName : undefined,
        colors,
      });
      onClose();
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "颜色组保存失败");
    }
  }

  return createPortal(
    <div className="fixed inset-0 z-[80] overflow-y-auto px-4 py-6 animate-fade-in">
      <div
        className="absolute inset-0"
        style={{ backgroundColor: "rgba(12, 13, 16, 0.55)" }}
        onClick={busy ? undefined : onClose}
      />
      <div className="relative flex min-h-full items-center justify-center">
        <div
          role="dialog"
          aria-modal="true"
          className="card-editorial flex max-h-[90vh] w-full max-w-lg flex-col overflow-hidden animate-fade-in-up"
          style={{ borderRadius: "var(--radius-2xl)" }}
        >
          <div
            className="flex items-start justify-between px-5 py-4"
            style={{ borderBottom: "1px solid var(--color-hairline)" }}
          >
            <div className="flex items-center gap-3">
              <span
                className="flex h-9 w-9 items-center justify-center"
                style={{
                  borderRadius: "var(--radius-md)",
                  backgroundColor: "var(--color-accent-wash)",
                  color: "var(--color-accent)",
                }}
              >
                <Palette size={17} />
              </span>
              <div>
                <div className="font-display text-[18px] tracking-tight" style={{ color: "var(--color-ink)" }}>
                  {isCreate ? "新建颜色组" : "添加颜色"}
                </div>
                <p className="mt-1 text-[12px]" style={{ color: "var(--color-ink-faint)" }}>
                  {brand}
                  {!isCreate && selectedGroup ? ` / ${selectedGroup.name}` : null}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              disabled={busy}
              aria-label="关闭颜色组弹窗"
              className={cn("btn-ghost p-2", busy && "cursor-not-allowed opacity-60")}
              style={{ color: "var(--color-ink-muted)" }}
            >
              <X size={16} />
            </button>
          </div>

          <div className="space-y-4 overflow-auto px-5 py-5">
            {isCreate ? (
              <Field label="颜色组名称">
                <input
                  value={name}
                  onChange={(event) => {
                    setName(event.target.value);
                    if (error) setError(null);
                  }}
                  disabled={busy}
                  className={cn("input-ink w-full", busy && "cursor-not-allowed opacity-60")}
                  placeholder="主推车型颜色组 / 常用车型颜色组"
                />
              </Field>
            ) : null}

            <Field label="组内颜色">
              <ColorTagEditor
                colors={colors}
                onChange={(nextColors) => {
                  setColors(nextColors);
                  if (error) setError(null);
                }}
                disabled={busy}
                emptyText="暂未添加颜色。"
              />
            </Field>

            {error ? (
              <p className="text-[12px]" style={{ color: "var(--color-danger)" }}>
                {error}
              </p>
            ) : null}
          </div>

          <div
            className="flex items-center justify-end gap-3 px-5 py-4"
            style={{
              borderTop: "1px solid var(--color-hairline)",
              backgroundColor: "var(--color-surface-muted)",
            }}
          >
            <button type="button" onClick={onClose} disabled={busy} className="btn-outline disabled:opacity-60">
              取消
            </button>
            <button
              type="button"
              onClick={() => void handleSubmit()}
              disabled={busy}
              className="btn-ink disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : null}
              保存
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
}

function ColorOptionChip({
  color,
  selected,
  historical,
  onToggle,
}: {
  color: string;
  selected: boolean;
  historical: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-pressed={selected}
      className="inline-flex items-center gap-2 px-3 py-1.5 text-[12.5px] transition-colors"
      style={{
        borderRadius: "var(--radius-full)",
        border: `1px solid ${selected ? "var(--color-ink)" : "var(--color-hairline)"}`,
        backgroundColor: selected ? "var(--color-ink)" : "var(--color-surface-muted)",
        color: selected ? "var(--color-canvas)" : "var(--color-ink)",
      }}
    >
      <span>{color}</span>
      {historical ? (
        <span
          className="text-[10px]"
          style={{ color: selected ? "var(--color-canvas)" : "var(--color-ink-faint)" }}
        >
          历史
        </span>
      ) : null}
    </button>
  );
}

/* ─── ImageUploader（主封面） ─── */

function ImageUploader({
  preview,
  inputRef,
  onChange,
  uploading,
  showLibrary,
  onLibraryOpen,
}: {
  preview: string | null;
  inputRef: React.RefObject<HTMLInputElement | null>;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  uploading: boolean;
  showLibrary: boolean;
  onLibraryOpen: () => void;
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
      <div className={cn("mb-3 grid gap-3", showLibrary ? "grid-cols-2" : "grid-cols-1")}>
        <button
          type="button"
          onClick={handlePickerOpen}
          disabled={uploading}
          className="btn-outline justify-center disabled:cursor-not-allowed disabled:opacity-60"
        >
          {uploading ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
          {uploading ? "上传中..." : "上传本地图片"}
        </button>
        {showLibrary ? (
          <button
            type="button"
            onClick={onLibraryOpen}
            disabled={uploading}
            className="btn-outline justify-center disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Images size={14} />
            从车型图库选择
          </button>
        ) : null}
      </div>
      <div
        onClick={handlePickerOpen}
        className={cn(
          "relative overflow-hidden cursor-pointer transition-colors",
          uploading && "pointer-events-none opacity-90",
          preview ? "h-48" : "h-32"
        )}
        style={{
          border: "1px dashed var(--color-hairline)",
          borderRadius: "var(--radius-lg)",
          backgroundColor: "var(--color-surface-muted)",
        }}
        onMouseEnter={(e) => (e.currentTarget.style.borderColor = "var(--color-ink)")}
        onMouseLeave={(e) => (e.currentTarget.style.borderColor = "var(--color-hairline)")}
      >
        {preview ? (
          <>
            <Image
              src={preview}
              alt=""
              fill
              aria-hidden="true"
              className="object-cover scale-110 blur-xl opacity-15"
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
              <div
                className="absolute inset-0 flex flex-col items-center justify-center gap-2 backdrop-blur-sm"
                style={{
                  backgroundColor: "rgba(253, 253, 252, 0.75)",
                  color: "var(--color-ink-muted)",
                }}
              >
                <Loader2 size={20} className="animate-spin" />
                <span className="text-[11.5px]">上传中...</span>
              </div>
            )}
          </>
        ) : (
          <div
            className="h-full flex flex-col items-center justify-center gap-2"
            style={{ color: "var(--color-ink-faint)" }}
          >
            {uploading ? <Loader2 size={20} className="animate-spin" /> : <Upload size={20} />}
            <span className="text-[11.5px]">
              {uploading ? "上传中..." : showLibrary ? "上传图片或从车型图库选择" : "点击或拖拽图片到此区域"}
            </span>
          </div>
        )}
      </div>
    </>
  );
}

/* ─── 工具组件 ─── */

function Section({
  icon,
  title,
  titleAction,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  titleAction?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <span
          className="flex h-6 w-6 items-center justify-center"
          style={{
            borderRadius: "var(--radius-sm)",
            backgroundColor: "var(--color-ink-wash)",
            color: "var(--color-ink)",
          }}
        >
          {icon}
        </span>
        <h3 className="label-caps" style={{ color: "var(--color-ink)" }}>
          {title}
        </h3>
        {titleAction}
      </div>
      <div className="space-y-3">{children}</div>
    </div>
  );
}

function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="label-caps block mb-1.5">{label}</label>
      {children}
      {error && (
        <p className="text-[11.5px] mt-1" style={{ color: "var(--color-danger)" }}>
          {error}
        </p>
      )}
    </div>
  );
}

function StaticValue({ value }: { value: string }) {
  return (
    <div
      className="flex h-9 items-center px-3 text-[13px]"
      style={{
        borderRadius: "var(--radius)",
        border: "1px solid var(--color-hairline)",
        backgroundColor: "var(--color-surface-muted)",
        color: "var(--color-ink-muted)",
      }}
    >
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
      <span
        className="pointer-events-none absolute inset-y-0 right-0 flex w-10 items-center justify-center text-[13px] select-none font-mono"
        style={{ color: "var(--color-ink-faint)" }}
      >
        ¥
      </span>
      <input
        type="text"
        inputMode="decimal"
        {...registration}
        className={cn(
          "input-ink w-full pr-11 font-mono tabular-nums",
          hasError && "input-ink-error",
          "[appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
        )}
        style={{
          paddingRight: "2.75rem",
          ...(highlight ? { color: "var(--color-accent)", fontWeight: 500 } : {}),
        }}
      />
    </div>
  );
}

function inputCls(hasError: boolean, readOnly = false) {
  return cn(
    "input-ink w-full",
    hasError && "input-ink-error",
    readOnly && "cursor-default"
  );
}

/* ─── Portal 下拉选择（用于 transform 容器内，避免原生 select 定位偏移） ─── */

interface PortalSelectProps {
  value: string;
  onChange: (v: string) => void;
  options: string[];
  placeholder?: string;
  hasError?: boolean;
  getOptionLabel?: (v: string) => string;
}

function PortalSelect({
  value,
  onChange,
  options,
  placeholder = "请选择",
  hasError = false,
  getOptionLabel = (v) => v,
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

  const label = value ? getOptionLabel(value) : placeholder;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        aria-expanded={open}
        aria-haspopup="listbox"
        onClick={handleToggle}
        className={cn("input-ink flex items-center justify-between text-left", hasError && "input-ink-error")}
      >
        <span style={{ color: value ? "var(--color-ink)" : "var(--color-ink-faint)" }}>{label}</span>
        <ChevronDown
          size={12}
          className={cn("flex-shrink-0 ml-1 transition-transform duration-150", open && "rotate-180")}
          style={{ color: "var(--color-ink-faint)" }}
        />
      </button>

      {open && createPortal(
        <div
          ref={panelRef}
          role="listbox"
          style={{
            ...panelStyle,
            backgroundColor: "var(--color-surface)",
            border: "1px solid var(--color-hairline)",
            borderRadius: "var(--radius-md)",
            boxShadow: "var(--shadow-md)",
          }}
          className="py-1 overflow-hidden"
        >
          {options.map((opt) => {
            const isActive = opt === value;
            return (
              <button
                key={opt}
                type="button"
                role="option"
                aria-selected={isActive}
                onMouseDown={() => { onChange(opt); setOpen(false); }}
                className="flex items-center justify-between w-full px-3 py-2 text-[13px] text-left transition-colors"
                style={{
                  color: isActive ? "var(--color-ink)" : "var(--color-ink-muted)",
                  backgroundColor: isActive ? "var(--color-surface-muted)" : "transparent",
                  fontWeight: isActive ? 500 : 400,
                }}
                onMouseEnter={(e) => {
                  if (!isActive) e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                }}
                onMouseLeave={(e) => {
                  if (!isActive) e.currentTarget.style.backgroundColor = "transparent";
                }}
              >
                {getOptionLabel(opt)}
                {isActive && <Check size={12} className="flex-shrink-0 ml-1" style={{ color: "var(--color-ink)" }} />}
              </button>
            );
          })}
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
      className="flex h-9 overflow-hidden"
      style={{
        borderRadius: "var(--radius)",
        border: `1px solid ${hasError ? "var(--color-danger)" : "var(--color-hairline)"}`,
        backgroundColor: hasError ? "var(--color-danger-wash)" : "var(--color-surface)",
      }}
    >
      {options.map((opt, i) => {
        const active = value === opt.key;
        return (
          <button
            key={opt.key}
            type="button"
            onClick={() => onChange(opt.key)}
            className="flex-1 flex items-center justify-center text-[13px] transition-colors select-none"
            style={{
              borderRight: i === 0 ? "1px solid var(--color-hairline)" : "none",
              backgroundColor: active ? "var(--color-ink)" : "transparent",
              color: active ? "var(--color-canvas)" : "var(--color-ink-muted)",
              fontWeight: active ? 500 : 400,
            }}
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
  const createBrandMutation = useCreateCatalogBrand();
  const [open, setOpen] = useState(false);
  const [isFiltering, setIsFiltering] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [panelStyle, setPanelStyle] = useState<React.CSSProperties>({});

  const normalizedValue = value.trim().toLowerCase();
  const filtered = isFiltering
    ? allBrands.filter((brand) => brand.toLowerCase().includes(normalizedValue))
    : allBrands;
  const exactMatch = allBrands.some((brand) => brand.toLowerCase() === normalizedValue);
  const canCreateBrand = Boolean(value.trim()) && !exactMatch;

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

  async function handleCreateBrand() {
    const name = value.trim();
    if (!name || createBrandMutation.isPending) return;
    const created = await createBrandMutation.mutateAsync({ name });
    onChange(created.name);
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
        className={cn("input-ink w-full pr-8", hasError && "input-ink-error")}
      />
      <ChevronDown
        size={12}
        className={cn(
          "absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none transition-transform duration-150",
          open && "rotate-180"
        )}
        style={{ color: "var(--color-ink-faint)" }}
      />

      {open && (filtered.length > 0 || canCreateBrand) && createPortal(
        <div
          ref={panelRef}
          style={{
            ...panelStyle,
            backgroundColor: "var(--color-surface)",
            border: "1px solid var(--color-hairline)",
            borderRadius: "var(--radius-md)",
            boxShadow: "var(--shadow-md)",
          }}
          className="py-1 overflow-hidden"
        >
          {canCreateBrand ? (
            <button
              type="button"
              onMouseDown={(event) => {
                event.preventDefault();
                void handleCreateBrand();
              }}
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] transition-colors"
              style={{ color: "var(--color-accent)" }}
            >
              {createBrandMutation.isPending ? <Loader2 size={13} className="animate-spin" /> : <Plus size={13} />}
              新建品牌“{value.trim()}”
            </button>
          ) : null}
          {filtered.map((brand) => {
            const isActive = brand === value;
            return (
              <button
                key={brand}
                type="button"
                onMouseDown={() => handleSelect(brand)}
                className="flex items-center w-full px-3 py-2 text-[13px] text-left transition-colors"
                style={{
                  color: isActive ? "var(--color-ink)" : "var(--color-ink-muted)",
                  backgroundColor: isActive ? "var(--color-surface-muted)" : "transparent",
                  fontWeight: isActive ? 500 : 400,
                }}
                onMouseEnter={(e) => {
                  if (!isActive) e.currentTarget.style.backgroundColor = "var(--color-surface-muted)";
                }}
                onMouseLeave={(e) => {
                  if (!isActive) e.currentTarget.style.backgroundColor = "transparent";
                }}
              >
                {brand}
              </button>
            );
          })}
        </div>,
        document.body
      )}
    </div>
  );
}
