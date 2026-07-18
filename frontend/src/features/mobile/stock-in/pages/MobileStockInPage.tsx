"use client";

import { useEffect, useMemo, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Camera,
  ImagePlus,
  Loader2,
  LogOut,
  PackageCheck,
  Plus,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";
import {
  confirmNewStockInOrder,
  createStockInDraft,
  fetchStockInMeta,
  fetchStockInProductOptions,
  fetchStockInVehicleOptions,
  recognizeMobileLabelFromImage,
  submitStockInOrder,
} from "@/features/procurement/stock-in/api/stock-in";
import { fetchColorGroups, updateColorGroup } from "@/features/catalog/color-groups/api/color-groups";
import { createVehicle, uploadVehicleImage } from "@/features/catalog/inventory/api/vehicles";
import {
  STOCK_IN_META_KEY,
  STOCK_IN_PRODUCT_OPTIONS_KEY,
  STOCK_IN_VEHICLE_OPTIONS_KEY,
} from "@/features/procurement/stock-in/hooks/useStockInOrders";
import { canCompanyAdminConfirmStockInDirectly } from "@/features/procurement/stock-in/lib/permissions";
import type {
  MobileLabelProductMatch,
  MobileLabelRecognizeResult,
  StockInProductOption,
} from "@/features/procurement/stock-in/types/stock-in";
import type { ColorGroup } from "@/features/catalog/color-groups/types/color-group";
import type { Vehicle } from "@/features/catalog/inventory/types/vehicle";
import type { VehicleFormValues } from "@/features/catalog/inventory/schemas/vehicle";
import {
  buildColorGroupPayloadWithColor,
  findColorGroupsContainingColor,
  normalizeMobileSkuColor,
} from "@/features/mobile/stock-in/lib/mobileCreateVehicle";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";

type MobileVehicleCategory = "两轮车" | "三轮车";
type MobileVehicleType = "" | "休闲" | "三开" | "半棚" | "全棚";

interface LastRecordedVehicle {
  orderNo: string;
  vehicleLabel: string;
  color: string | null;
  frameNumber: string;
}

const TRACKED_CATEGORIES = new Set(["两轮车", "三轮车"]);
const MOBILE_VEHICLE_TYPES: Exclude<MobileVehicleType, "">[] = ["休闲", "三开", "半棚", "全棚"];

interface VehicleEntryForm {
  brand: string;
  model_name: string;
  vehicle_category: MobileVehicleCategory;
  vehicle_type: MobileVehicleType;
  color: string;
  battery_spec: string;
  motor_power: string;
}

interface MobileCreateVehicleForm {
  brand: string;
  model_name: string;
  vehicle_category: MobileVehicleCategory;
  vehicle_type: MobileVehicleType;
  motor_power: string;
  battery_spec: string;
  cost_price: string;
  sale_price: string;
  wholesale_price: string;
  color_group_id: string;
  color: string;
}

const EMPTY_CREATE_VEHICLE_FORM: MobileCreateVehicleForm = {
  brand: "",
  model_name: "",
  vehicle_category: "两轮车",
  vehicle_type: "",
  motor_power: "",
  battery_spec: "",
  cost_price: "",
  sale_price: "",
  wholesale_price: "",
  color_group_id: "",
  color: "",
};

function requiresFrameNumberTracking(vehicleCategory: string | null | undefined) {
  return TRACKED_CATEGORIES.has(vehicleCategory ?? "");
}

function getAllowedFrameNumberLengths(vehicleCategory: string | null | undefined) {
  if (vehicleCategory === "三轮车") return [17];
  if (vehicleCategory === "两轮车") return [15, 17];
  return [];
}

function formatAllowedLengths(lengths: number[]) {
  return lengths.join(" 或 ");
}

function normalizeFrameNumber(value: string | null | undefined) {
  return (value ?? "")
    .normalize("NFKC")
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "");
}

function frameValidationError(frameNumber: string, vehicleCategory: string) {
  if (!frameNumber) return "车架号不能为空";
  if (!/^[A-Z0-9]+$/.test(frameNumber)) return "车架号只能包含英文字母和数字";

  const allowedLengths = getAllowedFrameNumberLengths(vehicleCategory);
  if (allowedLengths.length > 0 && !allowedLengths.includes(frameNumber.length)) {
    return `${vehicleCategory}车架号必须为 ${formatAllowedLengths(allowedLengths)} 位`;
  }
  return null;
}

function buildVehicleLabel(product: Pick<StockInProductOption, "brand" | "model_name" | "vehicle_type" | "battery_spec">) {
  return [product.brand, product.model_name, product.vehicle_type, product.battery_spec]
    .filter(Boolean)
    .join(" ");
}

function productFromMobileLabelMatch(match: MobileLabelProductMatch): StockInProductOption {
  return {
    sku_id: match.sku_id,
    vehicle_id: match.vehicle_id,
    label: buildVehicleLabel(match),
    brand: match.brand,
    model_name: match.model_name,
    product_type: "整车",
    requires_frame_tracking: true,
    vehicle_category: match.vehicle_category,
    vehicle_type: match.vehicle_type,
    battery_spec: match.battery_spec,
    compatible_model: null,
    color: match.color,
    current_stock: 0,
    default_unit_cost: match.default_unit_cost == null ? null : String(match.default_unit_cost),
    available: true,
    unavailable_reason: null,
  };
}

function createStockInProductOptionFromVehicle(vehicle: Vehicle, color: string): StockInProductOption {
  const normalizedColor = normalizeMobileSkuColor(color);
  const sku =
    vehicle.skus.find((item) => normalizeMobileSkuColor(item.color) === normalizedColor) ??
    vehicle.skus[0];

  return {
    sku_id: sku?.id ?? "",
    vehicle_id: vehicle.id,
    label: buildVehicleLabel({
      brand: vehicle.brand,
      model_name: vehicle.model_name,
      vehicle_type: vehicle.vehicle_type,
      battery_spec: vehicle.battery_spec,
    }),
    brand: vehicle.brand,
    model_name: vehicle.model_name,
    product_type: "整车",
    requires_frame_tracking: true,
    vehicle_category: vehicle.vehicle_category ?? "两轮车",
    vehicle_type: vehicle.vehicle_type,
    battery_spec: vehicle.battery_spec,
    compatible_model: vehicle.compatible_model,
    color: sku?.color ?? normalizedColor,
    current_stock: sku?.stock ?? 0,
    default_unit_cost: vehicle.cost_price == null ? null : String(vehicle.cost_price),
    available: true,
    unavailable_reason: null,
  };
}

function vehicleCategoryFromValue(value: string | null | undefined): MobileVehicleCategory {
  return value === "三轮车" ? "三轮车" : "两轮车";
}

function normalizeCompare(value: string | null | undefined) {
  return (value ?? "").trim().toLocaleLowerCase();
}

function formFromProduct(product: StockInProductOption): VehicleEntryForm {
  return {
    brand: product.brand,
    model_name: product.model_name,
    vehicle_category: vehicleCategoryFromValue(product.vehicle_category),
    vehicle_type:
      product.vehicle_type === "休闲" ||
      product.vehicle_type === "三开" ||
      product.vehicle_type === "半棚" ||
      product.vehicle_type === "全棚"
        ? product.vehicle_type
        : "",
    color: product.color ?? "",
    battery_spec: product.battery_spec ?? "",
    motor_power: "",
  };
}

function productMatchesVehicleEntry(product: StockInProductOption, form: VehicleEntryForm) {
  if (!normalizeCompare(form.model_name) || !normalizeCompare(form.color)) {
    return false;
  }
  if (normalizeCompare(form.brand) && normalizeCompare(product.brand) !== normalizeCompare(form.brand)) {
    return false;
  }
  if (
    normalizeCompare(form.model_name) &&
    normalizeCompare(product.model_name) !== normalizeCompare(form.model_name)
  ) {
    return false;
  }
  if (vehicleCategoryFromValue(product.vehicle_category) !== form.vehicle_category) {
    return false;
  }
  if (form.vehicle_type && normalizeCompare(product.vehicle_type) !== normalizeCompare(form.vehicle_type)) {
    return false;
  }
  if (normalizeCompare(form.color) && normalizeCompare(product.color) !== normalizeCompare(form.color)) {
    return false;
  }
  if (
    normalizeCompare(form.battery_spec) &&
    normalizeCompare(product.battery_spec) !== normalizeCompare(form.battery_spec)
  ) {
    return false;
  }
  return true;
}

function uniqueMessages(messages: string[]) {
  return Array.from(new Set(messages.filter(Boolean)));
}

function createVehicleFormFromEntry(form: VehicleEntryForm): MobileCreateVehicleForm {
  return {
    ...EMPTY_CREATE_VEHICLE_FORM,
    brand: form.brand,
    model_name: form.model_name,
    vehicle_category: form.vehicle_category,
    vehicle_type: form.vehicle_type,
    battery_spec: form.battery_spec,
    motor_power: form.motor_power,
    color: form.color,
  };
}

function validateCreateVehicleForm(form: MobileCreateVehicleForm) {
  if (!form.brand.trim()) return "品牌不能为空";
  if (!form.model_name.trim()) return "车型名称不能为空";
  if (form.vehicle_category === "三轮车" && !form.vehicle_type) return "三轮车请选择车型分类";
  if (!form.color.trim()) return "颜色不能为空";
  if (!form.color_group_id) return "请选择颜色组";
  return null;
}

function buildCatalogVehicleFormValues(
  form: MobileCreateVehicleForm,
  imageUrl: string | null
): VehicleFormValues {
  return {
    product_type: "整车",
    color_group_id: form.color_group_id,
    brand: form.brand.trim(),
    model_name: form.model_name.trim(),
    compatible_model: "",
    vehicle_category: form.vehicle_category,
    vehicle_type: form.vehicle_category === "三轮车" ? form.vehicle_type || null : null,
    motor_power: form.motor_power.trim() || null,
    battery_spec: form.battery_spec.trim(),
    cost_price: form.cost_price.trim() || null,
    sale_price: form.sale_price.trim() || null,
    wholesale_price: form.wholesale_price.trim() || null,
    image_url: imageUrl,
    status: "在售",
    skus: [{ color: normalizeMobileSkuColor(form.color) }],
  };
}

function colorGroupOptionLabel(group: ColorGroup) {
  const colors = group.colors.length > 0 ? group.colors.join("、") : "暂无颜色";
  return `${group.name}（${colors}）`;
}

function ProductSelect({
  id,
  label,
  value,
  disabled,
  children,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  disabled?: boolean;
  children: React.ReactNode;
  onChange: (value: string) => void;
}) {
  return (
    <label htmlFor={id} className="flex items-center gap-2">
      <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">{label}</span>
      <select
        id={id}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        className="h-11 min-w-0 flex-1 appearance-none rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF] disabled:bg-[#F2F4F7] disabled:text-[#98A2B3]"
      >
        {children}
      </select>
    </label>
  );
}

export function MobileStockInPage() {
  const { user, logout } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const createVehicleImageInputRef = useRef<HTMLInputElement | null>(null);
  const vehicleCardScrollRef = useRef<HTMLDivElement | null>(null);
  const [supplierName, setSupplierName] = useState("");
  const [warehouseName, setWarehouseName] = useState("");
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [skuId, setSkuId] = useState("");
  const [vehicleCardIndex, setVehicleCardIndex] = useState<0 | 1>(0);
  const [vehicleForm, setVehicleForm] = useState<VehicleEntryForm>({
    brand: "",
    model_name: "",
    vehicle_category: "两轮车",
    vehicle_type: "",
    color: "",
    battery_spec: "",
    motor_power: "",
  });
  const [createVehicleForm, setCreateVehicleForm] = useState<MobileCreateVehicleForm>(
    EMPTY_CREATE_VEHICLE_FORM
  );
  const [createVehicleImageFile, setCreateVehicleImageFile] = useState<File | null>(null);
  const [createVehicleImagePreview, setCreateVehicleImagePreview] = useState<string | null>(null);
  const [recognizedProduct, setRecognizedProduct] = useState<StockInProductOption | null>(null);
  const [manualFrameNumber, setManualFrameNumber] = useState("");
  const [lastRecordedVehicle, setLastRecordedVehicle] = useState<LastRecordedVehicle | null>(null);
  const [recognizing, setRecognizing] = useState(false);
  const [creatingVehicle, setCreatingVehicle] = useState(false);
  const [submittingMode, setSubmittingMode] = useState<"vehicle" | null>(null);

  const canManagePurchases = hasPermission(user, "purchase.manage");
  const canConfirmDirectly = canCompanyAdminConfirmStockInDirectly(user);
  const {
    data: meta,
    isLoading: metaLoading,
    isError: metaIsError,
    refetch: refetchMeta,
  } = useQuery({
    queryKey: [STOCK_IN_META_KEY, "mobile"],
    queryFn: fetchStockInMeta,
    enabled: canManagePurchases,
  });
  const {
    data: vehicleOptionData,
    isLoading: vehicleOptionsLoading,
    isError: vehicleOptionsIsError,
    refetch: refetchVehicleOptions,
  } = useQuery({
    queryKey: [STOCK_IN_VEHICLE_OPTIONS_KEY, "mobile", vehicleSearch.trim()],
    queryFn: () => fetchStockInVehicleOptions(vehicleSearch.trim() || undefined),
    enabled: canManagePurchases,
    staleTime: 30_000,
  });
  const {
    data: productOptionData,
    isError: productOptionsIsError,
    refetch: refetchProductOptions,
  } = useQuery({
    queryKey: [STOCK_IN_PRODUCT_OPTIONS_KEY, "mobile", vehicleId],
    queryFn: () => fetchStockInProductOptions(vehicleId),
    enabled: canManagePurchases && Boolean(vehicleId),
    staleTime: 30_000,
  });
  const {
    data: createVehicleColorGroups = [],
    isLoading: createVehicleColorGroupsLoading,
    refetch: refetchCreateVehicleColorGroups,
  } = useQuery({
    queryKey: ["mobile-create-vehicle-color-groups", createVehicleForm.brand.trim()],
    queryFn: () => fetchColorGroups({ brand: createVehicleForm.brand.trim() }),
    enabled: canManagePurchases && Boolean(createVehicleForm.brand.trim()),
    staleTime: 30_000,
  });

  const trackedProducts = useMemo(
    () =>
      (productOptionData ?? []).filter(
        (product) =>
          product.available !== false && requiresFrameNumberTracking(product.vehicle_category)
      ),
    [productOptionData]
  );

  const vehicleOptions = useMemo(
    () =>
      (vehicleOptionData ?? []).filter(
        (option) =>
          option.available !== false && requiresFrameNumberTracking(option.vehicle_category)
      ),
    [vehicleOptionData]
  );

  const colorOptions = useMemo(
    () => trackedProducts.filter((product) => product.vehicle_id === vehicleId),
    [trackedProducts, vehicleId]
  );
  const recommendedColorGroups = useMemo(
    () => findColorGroupsContainingColor(createVehicleColorGroups, createVehicleForm.color),
    [createVehicleColorGroups, createVehicleForm.color]
  );
  const selectedColorGroup = useMemo(
    () =>
      createVehicleColorGroups.find((group) => group.id === createVehicleForm.color_group_id) ??
      null,
    [createVehicleColorGroups, createVehicleForm.color_group_id]
  );
  const selectedColorGroupPatch = selectedColorGroup
    ? buildColorGroupPayloadWithColor(selectedColorGroup, createVehicleForm.color)
    : null;

  const matchedEntryProduct = useMemo(() => {
    const products = recognizedProduct ? [recognizedProduct, ...trackedProducts] : trackedProducts;
    return products.find((product) => productMatchesVehicleEntry(product, vehicleForm)) ?? null;
  }, [recognizedProduct, trackedProducts, vehicleForm]);

  const supplierOptions = useMemo(() => meta?.suppliers ?? [], [meta?.suppliers]);
  const productOptionsError = Boolean(vehicleId) && productOptionsIsError;
  const mobileOptionsLoading = metaLoading || vehicleOptionsLoading;
  const mobileOptionsError = metaIsError || vehicleOptionsIsError || productOptionsError;
  const currentHandlerName = user?.real_name?.trim() || user?.username?.trim() || "";

  useEffect(() => {
    if (!warehouseName && meta?.warehouses?.length) {
      setWarehouseName(meta.warehouses[0]);
    }
  }, [meta?.warehouses, warehouseName]);

  useEffect(() => {
    const current = vehicleCardScrollRef.current;
    if (!current) return;
    current.scrollTo({
      left: current.clientWidth * vehicleCardIndex,
      behavior: "smooth",
    });
  }, [vehicleCardIndex]);

  useEffect(() => {
    if (createVehicleForm.color_group_id || recommendedColorGroups.length !== 1) return;
    setCreateVehicleForm((current) => ({
      ...current,
      color_group_id: current.color_group_id || recommendedColorGroups[0].id,
    }));
  }, [createVehicleForm.color_group_id, recommendedColorGroups]);

  useEffect(() => {
    return () => {
      if (createVehicleImagePreview) URL.revokeObjectURL(createVehicleImagePreview);
    };
  }, [createVehicleImagePreview]);

  useEffect(() => {
    if (!supplierName || supplierOptions.includes(supplierName)) return;
    setSupplierName("");
  }, [supplierName, supplierOptions]);

  useEffect(() => {
    if (!vehicleId && vehicleOptions.length > 0) {
      setVehicleId(vehicleOptions[0].vehicle_id);
    }
  }, [vehicleId, vehicleOptions]);

  useEffect(() => {
    if (!vehicleId) return;
    const currentSkuStillValid = colorOptions.some((product) => product.sku_id === skuId);
    if (!currentSkuStillValid) {
      setSkuId(colorOptions[0]?.sku_id ?? "");
    }
  }, [colorOptions, skuId, vehicleId]);

  function validateFrameForProduct(product: StockInProductOption, frameNumber: string) {
    return frameValidationError(frameNumber, product.vehicle_category);
  }

  function refetchMobileOptions() {
    void refetchMeta();
    void refetchVehicleOptions();
    if (vehicleId) {
      void refetchProductOptions();
    }
  }

  function updateVehicleForm(patch: Partial<VehicleEntryForm>) {
    setVehicleForm((current) => {
      const next = { ...current, ...patch };
      if (next.vehicle_category === "两轮车") {
        next.vehicle_type = "";
      }
      return next;
    });
    if (patch.model_name != null || patch.brand != null || patch.battery_spec != null) {
      const search = [patch.brand ?? vehicleForm.brand, patch.model_name ?? vehicleForm.model_name, patch.battery_spec ?? vehicleForm.battery_spec]
        .filter(Boolean)
        .join(" ");
      setVehicleSearch(search);
    }
  }

  function updateCreateVehicleForm(patch: Partial<MobileCreateVehicleForm>) {
    setCreateVehicleForm((current) => {
      const next = { ...current, ...patch };
      if (patch.brand != null && normalizeCompare(patch.brand) !== normalizeCompare(current.brand)) {
        next.color_group_id = "";
      }
      if (next.vehicle_category === "两轮车") {
        next.vehicle_type = "";
      }
      return next;
    });
  }

  function seedCreateVehicleFormFromEntry(form: VehicleEntryForm) {
    setCreateVehicleForm((current) => {
      const next = createVehicleFormFromEntry(form);
      return {
        ...current,
        ...next,
        color_group_id:
          normalizeCompare(current.brand) === normalizeCompare(next.brand)
            ? current.color_group_id
            : "",
      };
    });
  }

  function handleCreateVehicleImageChange(event: ChangeEvent<HTMLInputElement>) {
    const [file] = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!file) return;

    setCreateVehicleImageFile(file);
    setCreateVehicleImagePreview((current) => {
      if (current) URL.revokeObjectURL(current);
      return URL.createObjectURL(file);
    });
  }

  async function createVehicleFromCurrentForm() {
    const fieldError = validateCreateVehicleForm(createVehicleForm);
    if (fieldError) {
      toast.error(fieldError);
      return;
    }
    if (!selectedColorGroup) {
      toast.error("请选择颜色组");
      return;
    }

    setCreatingVehicle(true);
    try {
      const colorGroupPatch = buildColorGroupPayloadWithColor(
        selectedColorGroup,
        createVehicleForm.color
      );
      if (colorGroupPatch) {
        await updateColorGroup(selectedColorGroup.id, colorGroupPatch);
        void refetchCreateVehicleColorGroups();
      }

      const imageUrl = createVehicleImageFile
        ? (await uploadVehicleImage(createVehicleImageFile)).access_url
        : null;
      const vehicle = await createVehicle(buildCatalogVehicleFormValues(createVehicleForm, imageUrl));
      const product = createStockInProductOptionFromVehicle(vehicle, createVehicleForm.color);
      if (!product.sku_id) {
        toast.error("创建车型后未找到颜色 SKU");
        return;
      }

      setRecognizedProduct(product);
      setVehicleId(product.vehicle_id);
      setSkuId(product.sku_id);
      setVehicleForm(formFromProduct(product));
      setVehicleSearch([product.brand, product.model_name, product.battery_spec].filter(Boolean).join(" "));
      setVehicleCardIndex(0);
      void refetchMeta();
      void refetchVehicleOptions();
      toast.success("车型已创建，请确认后录入本车");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "车型创建失败");
    } finally {
      setCreatingVehicle(false);
    }
  }

  function fillVehicleFormFromRecognition(
    result: MobileLabelRecognizeResult,
    product: StockInProductOption | null
  ) {
    const nextForm: VehicleEntryForm = product
      ? formFromProduct(product)
      : {
          ...vehicleForm,
          brand: vehicleForm.brand,
          model_name: result.fields.model_name ?? vehicleForm.model_name,
          color: result.fields.color ?? vehicleForm.color,
        };

    setVehicleForm(nextForm);
    setManualFrameNumber(normalizeFrameNumber(result.fields.frame_number));
    setRecognizedProduct(product);
    setVehicleSearch([nextForm.brand, nextForm.model_name, nextForm.battery_spec].filter(Boolean).join(" "));

    if (product) {
      setVehicleId(product.vehicle_id);
      setSkuId(product.sku_id);
      setVehicleCardIndex(0);
      void refetchVehicleOptions();
      void refetchProductOptions();
    } else {
      setVehicleId("");
      setSkuId("");
      seedCreateVehicleFormFromEntry(nextForm);
      setVehicleCardIndex(1);
    }
  }

  function buildSingleVehiclePayload(product: StockInProductOption, frameNumber: string) {
    return {
      inbound_at: new Date().toISOString(),
      supplier_name: supplierName.trim() || undefined,
      handler_name: currentHandlerName || undefined,
      warehouse_name: warehouseName.trim() || undefined,
      items: [
        {
          sku_id: product.sku_id,
          quantity: 1,
          frame_numbers: [frameNumber],
        },
      ],
    };
  }

  async function submitCurrentVehicle() {
    const normalized = normalizeFrameNumber(manualFrameNumber);
    if (!normalized) {
      toast.error("请填写车架号");
      return;
    }
    if (!warehouseName.trim()) {
      toast.error("请选择仓库");
      return;
    }
    if (!supplierName.trim()) {
      toast.error("录入前必须填写供应商");
      return;
    }
    if (!supplierOptions.includes(supplierName.trim())) {
      toast.error("供应商必须从系统供应商中选择");
      return;
    }
    if (!currentHandlerName) {
      toast.error("当前账号缺少经办人信息");
      return;
    }
    const product = matchedEntryProduct;
    setSubmittingMode("vehicle");
    try {
      if (!product) {
        seedCreateVehicleFormFromEntry(vehicleForm);
        setVehicleCardIndex(1);
        toast.error("未找到车辆信息，需要创建车型");
        return;
      }

      const error = validateFrameForProduct(product, normalized);
      if (error) {
        toast.error(error);
        return;
      }

      const payload = buildSingleVehiclePayload(product, normalized);
      let detail;
      if (canConfirmDirectly) {
        detail = await confirmNewStockInOrder(payload);
      } else {
        const draft = await createStockInDraft(payload);
        detail = await submitStockInOrder(draft.id);
      }
      setLastRecordedVehicle({
        orderNo: detail.order_no,
        vehicleLabel: buildVehicleLabel(product),
        color: product.color,
        frameNumber: normalized,
      });
      setManualFrameNumber("");
      toast.success(
        canConfirmDirectly
          ? `已确认入库：${detail.order_no}`
          : `已提交审核：${detail.order_no}`
      );
    } finally {
      setSubmittingMode(null);
    }
  }

  function handleVehicleEntryKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    void submitCurrentVehicle();
  }

  async function handleLabelFiles(event: ChangeEvent<HTMLInputElement>) {
    const [file] = Array.from(event.target.files ?? []);
    event.target.value = "";

    if (!file) return;

    setRecognizing(true);
    try {
      const result = await recognizeMobileLabelFromImage(file, []);
      const product = result.matched_product
        ? productFromMobileLabelMatch(result.matched_product)
        : null;
      const candidate = normalizeFrameNumber(result.fields.frame_number);
      const warnings = [...result.warnings];

      if (!candidate) {
        warnings.push("未识别到车架号");
      }
      if (product) {
        const formatError = frameValidationError(candidate, product.vehicle_category);
        if (formatError) {
          warnings.push(formatError);
        }
      } else {
        warnings.push("未找到车辆信息，需要创建车型");
      }

      fillVehicleFormFromRecognition(result, product);
      if (warnings.length > 0) {
        toast.warning(uniqueMessages(warnings).join("；"));
      } else {
        toast.success("已识别车辆信息，请确认后录入本车");
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "车辆信息识别失败");
    } finally {
      setRecognizing(false);
    }
  }

  if (!canManagePurchases) {
    return (
      <MobileFrame userName={currentHandlerName} onLogout={() => void logout()}>
        <div className="flex min-h-[70dvh] items-center justify-center px-5">
          <div className="w-full rounded-[8px] bg-[var(--color-surface)] p-5 text-center shadow-[inset_0_0_0_1px_var(--color-hairline)]">
            <AlertTriangle className="mx-auto h-7 w-7 text-[var(--color-warning)]" />
            <h1 className="mt-4 font-sans text-[18px] font-semibold tracking-normal text-[var(--color-ink)]">
              暂无采购入库权限
            </h1>
            <p className="mt-2 text-[13px] leading-6 text-[var(--color-ink-muted)]">
              请联系管理员开通采购入库权限后再使用手机端入库。
            </p>
          </div>
        </div>
      </MobileFrame>
    );
  }

  return (
    <MobileFrame userName={currentHandlerName} onLogout={() => void logout()}>
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(event) => void handleLabelFiles(event)}
      />

      <main className="mx-auto flex w-full max-w-[520px] flex-col gap-3 px-4 pb-[calc(128px+env(safe-area-inset-bottom))] pt-4">
        <section className="space-y-3 rounded-[8px] border border-[#D9E2F1] bg-white p-4">
          <h2 className="text-[15px] font-semibold text-[#111827]">入库信息</h2>
          <div className="grid grid-cols-1 gap-3">
            <label htmlFor="mobile-supplier" className="flex items-center gap-2">
              <span className="w-16 shrink-0 text-[13px] font-medium text-[#475467]">供应商</span>
              <select
                id="mobile-supplier"
                value={supplierName}
                onChange={(event) => setSupplierName(event.target.value)}
                disabled={metaLoading || supplierOptions.length === 0}
                className="h-11 min-w-0 flex-1 appearance-none rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF] disabled:bg-[#F2F4F7] disabled:text-[#98A2B3]"
              >
                <option value="">
                  {metaLoading
                    ? "加载供应商中"
                    : supplierOptions.length > 0
                      ? "请选择供应商"
                      : "暂无启用供应商"}
                </option>
                {supplierOptions.map((supplier) => (
                  <option key={supplier} value={supplier} />
                ))}
              </select>
            </label>

            <div className="flex items-center gap-2">
              <span className="w-16 shrink-0 text-[13px] font-medium text-[#475467]">经办人</span>
              <div className="flex h-11 min-w-0 flex-1 items-center rounded-[6px] border border-[#D9E2F1] bg-[#F8FAFC] px-3 text-[13.5px] text-[#111827]">
                {currentHandlerName || "当前账号"}
              </div>
            </div>
          </div>
        </section>

        <div className="space-y-2">
          <div
            id="vehicle-scroll-area"
            ref={vehicleCardScrollRef}
            className="flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-smooth"
          >
            <section className="min-w-full snap-start space-y-3 rounded-[8px] border border-[#D9E2F1] bg-white p-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[15px] font-semibold text-[#111827]">车辆信息</h2>
                {mobileOptionsError ? (
                  <button
                    type="button"
                    onClick={refetchMobileOptions}
                    className="inline-flex h-8 items-center gap-1 rounded-[6px] px-2 text-[12px] font-medium text-[#0B45C6] hover:bg-[#EEF5FF]"
                  >
                    <RefreshCw size={14} />
                    重试
                  </button>
                ) : matchedEntryProduct ? (
                  <span className="rounded-[4px] bg-[#EEF5FF] px-2 py-1 text-[11px] font-medium text-[#0B45C6]">
                    已匹配
                  </span>
                ) : mobileOptionsLoading ? (
                  <span className="rounded-[4px] bg-[#F2F4F7] px-2 py-1 text-[11px] font-medium text-[#667085]">
                    匹配中
                  </span>
                ) : (
                  <span className="rounded-[4px] bg-[#FFF8E6] px-2 py-1 text-[11px] font-medium text-[#B54708]">
                    待创建
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3">
                <label htmlFor="mobile-entry-brand" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">品牌</span>
                  <input
                    id="mobile-entry-brand"
                    value={vehicleForm.brand}
                    onChange={(event) => updateVehicleForm({ brand: event.target.value })}
                    placeholder="手动填写品牌"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <label htmlFor="mobile-entry-model" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">车型名称</span>
                  <input
                    id="mobile-entry-model"
                    value={vehicleForm.model_name}
                    onChange={(event) => updateVehicleForm({ model_name: event.target.value })}
                    placeholder="识别或输入车型"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <ProductSelect
                  id="mobile-entry-category"
                  label="车辆大类"
                  value={vehicleForm.vehicle_category}
                  onChange={(value) =>
                    updateVehicleForm({ vehicle_category: value as MobileVehicleCategory })
                  }
                >
                  <option value="两轮车">两轮车</option>
                  <option value="三轮车">三轮车</option>
                </ProductSelect>

                <ProductSelect
                  id="mobile-entry-type"
                  label="车型分类"
                  value={vehicleForm.vehicle_type}
                  disabled={vehicleForm.vehicle_category !== "三轮车"}
                  onChange={(value) => updateVehicleForm({ vehicle_type: value as MobileVehicleType })}
                >
                  <option value="">两轮车可不填</option>
                  {MOBILE_VEHICLE_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </ProductSelect>

                <label htmlFor="mobile-entry-color" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">颜色</span>
                  <input
                    id="mobile-entry-color"
                    value={vehicleForm.color}
                    onChange={(event) => updateVehicleForm({ color: event.target.value })}
                    placeholder="识别或输入颜色"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <label htmlFor="mobile-entry-frame" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">车架号</span>
                  <input
                    id="mobile-entry-frame"
                    value={manualFrameNumber}
                    onChange={(event) => setManualFrameNumber(normalizeFrameNumber(event.target.value))}
                    onKeyDown={handleVehicleEntryKeyDown}
                    placeholder="识别或输入车架号"
                    autoCapitalize="characters"
                    spellCheck={false}
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 font-mono text-[14px] text-[#111827] uppercase outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>
              </div>

              <div className="space-y-2 text-[12px] leading-5 text-[#667085]">
                <p>
                  {matchedEntryProduct
                    ? `${buildVehicleLabel(matchedEntryProduct)} · ${matchedEntryProduct.color ?? "默认颜色"}`
                    : "未找到车辆信息，需要创建车型"}
                </p>
                {!matchedEntryProduct && !mobileOptionsLoading ? (
                  <button
                    type="button"
                    onClick={() => {
                      seedCreateVehicleFormFromEntry(vehicleForm);
                      setVehicleCardIndex(1);
                    }}
                    className="inline-flex h-9 items-center gap-1 rounded-[6px] border border-[#F3CA76] bg-[#FFF8E6] px-3 text-[12px] font-semibold text-[#B54708]"
                  >
                    <Plus size={14} />
                    创建车型
                  </button>
                ) : null}
              </div>
            </section>

            <section className="min-w-full snap-start space-y-3 rounded-[8px] border border-[#D9E2F1] bg-white p-4">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[15px] font-semibold text-[#111827]">创建车型</h2>
                <button
                  type="button"
                  onClick={() => setVehicleCardIndex(0)}
                  className="inline-flex h-8 items-center rounded-[6px] px-2 text-[12px] font-medium text-[#0B45C6] hover:bg-[#EEF5FF]"
                >
                  返回车辆信息
                </button>
              </div>

              <input
                ref={createVehicleImageInputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={handleCreateVehicleImageChange}
              />

              <div className="grid grid-cols-1 gap-3">
                <div className="flex items-start gap-2">
                  <span className="w-20 shrink-0 pt-2 text-[13px] font-medium text-[#475467]">图片</span>
                  <div className="min-w-0 flex-1 space-y-2">
                    <button
                      type="button"
                      onClick={() => createVehicleImageInputRef.current?.click()}
                      className="inline-flex h-10 items-center gap-2 rounded-[6px] border border-[#BFD0EA] bg-white px-3 text-[13px] font-semibold text-[#0B45C6]"
                    >
                      <ImagePlus size={15} />
                      {createVehicleImagePreview ? "更换图片" : "上传图片"}
                    </button>
                    {createVehicleImagePreview ? (
                      <div
                        role="img"
                        aria-label="车型图片预览"
                        className="h-24 w-24 rounded-[6px] border border-[#D9E2F1] bg-cover bg-center"
                        style={{ backgroundImage: `url(${createVehicleImagePreview})` }}
                      />
                    ) : null}
                  </div>
                </div>

                <label htmlFor="mobile-create-brand" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">品牌</span>
                  <input
                    id="mobile-create-brand"
                    value={createVehicleForm.brand}
                    onChange={(event) => updateCreateVehicleForm({ brand: event.target.value })}
                    placeholder="选择颜色组前先填写品牌"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <label htmlFor="mobile-create-model" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">车型名称</span>
                  <input
                    id="mobile-create-model"
                    value={createVehicleForm.model_name}
                    onChange={(event) => updateCreateVehicleForm({ model_name: event.target.value })}
                    placeholder="识别出的车型名称"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <ProductSelect
                  id="mobile-create-category"
                  label="车的类型"
                  value={createVehicleForm.vehicle_category}
                  onChange={(value) =>
                    updateCreateVehicleForm({ vehicle_category: value as MobileVehicleCategory })
                  }
                >
                  <option value="两轮车">两轮车</option>
                  <option value="三轮车">三轮车</option>
                </ProductSelect>

                <ProductSelect
                  id="mobile-create-type"
                  label="车型分类"
                  value={createVehicleForm.vehicle_type}
                  disabled={createVehicleForm.vehicle_category !== "三轮车"}
                  onChange={(value) =>
                    updateCreateVehicleForm({ vehicle_type: value as MobileVehicleType })
                  }
                >
                  <option value="">两轮车可不填</option>
                  {MOBILE_VEHICLE_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </ProductSelect>

                <label htmlFor="mobile-create-motor" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">电机</span>
                  <input
                    id="mobile-create-motor"
                    value={createVehicleForm.motor_power}
                    onChange={(event) => updateCreateVehicleForm({ motor_power: event.target.value })}
                    placeholder="例如 800"
                    inputMode="decimal"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <label htmlFor="mobile-create-battery" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">电池</span>
                  <input
                    id="mobile-create-battery"
                    value={createVehicleForm.battery_spec}
                    onChange={(event) => updateCreateVehicleForm({ battery_spec: event.target.value })}
                    placeholder="例如 60V"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>

                <div className="grid grid-cols-3 gap-2">
                  <label htmlFor="mobile-create-cost" className="space-y-1">
                    <span className="text-[12px] font-medium text-[#475467]">进价</span>
                    <input
                      id="mobile-create-cost"
                      value={createVehicleForm.cost_price}
                      onChange={(event) => updateCreateVehicleForm({ cost_price: event.target.value })}
                      inputMode="decimal"
                      className="h-10 w-full rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[13px] text-[#111827] outline-none focus:border-[#0B45C6]"
                    />
                  </label>
                  <label htmlFor="mobile-create-sale" className="space-y-1">
                    <span className="text-[12px] font-medium text-[#475467]">售价</span>
                    <input
                      id="mobile-create-sale"
                      value={createVehicleForm.sale_price}
                      onChange={(event) => updateCreateVehicleForm({ sale_price: event.target.value })}
                      inputMode="decimal"
                      className="h-10 w-full rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[13px] text-[#111827] outline-none focus:border-[#0B45C6]"
                    />
                  </label>
                  <label htmlFor="mobile-create-wholesale" className="space-y-1">
                    <span className="text-[12px] font-medium text-[#475467]">批发价</span>
                    <input
                      id="mobile-create-wholesale"
                      value={createVehicleForm.wholesale_price}
                      onChange={(event) =>
                        updateCreateVehicleForm({ wholesale_price: event.target.value })
                      }
                      inputMode="decimal"
                      className="h-10 w-full rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[13px] text-[#111827] outline-none focus:border-[#0B45C6]"
                    />
                  </label>
                </div>

                <label htmlFor="mobile-create-color-group" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">颜色组</span>
                  <select
                    id="mobile-create-color-group"
                    value={createVehicleForm.color_group_id}
                    onChange={(event) => updateCreateVehicleForm({ color_group_id: event.target.value })}
                    disabled={
                      !createVehicleForm.brand.trim() ||
                      createVehicleColorGroupsLoading ||
                      createVehicleColorGroups.length === 0
                    }
                    className="h-11 min-w-0 flex-1 appearance-none rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF] disabled:bg-[#F2F4F7] disabled:text-[#98A2B3]"
                  >
                    <option value="">
                      {createVehicleColorGroupsLoading
                        ? "加载颜色组中"
                        : createVehicleColorGroups.length > 0
                          ? "请选择颜色组"
                          : "该品牌暂无颜色组"}
                    </option>
                    {createVehicleColorGroups.map((group) => (
                      <option key={group.id} value={group.id}>
                        {colorGroupOptionLabel(group)}
                      </option>
                    ))}
                  </select>
                </label>

                <label htmlFor="mobile-create-color" className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">颜色</span>
                  <input
                    id="mobile-create-color"
                    value={createVehicleForm.color}
                    onChange={(event) => updateCreateVehicleForm({ color: event.target.value })}
                    placeholder="识别出的颜色"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
                  />
                </label>
              </div>

              <div className="space-y-2 text-[12px] leading-5 text-[#667085]">
                {recommendedColorGroups.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {recommendedColorGroups.map((group) => (
                      <button
                        key={group.id}
                        type="button"
                        onClick={() => updateCreateVehicleForm({ color_group_id: group.id })}
                        className="rounded-[4px] bg-[#EEF5FF] px-2 py-1 text-[11px] font-medium text-[#0B45C6]"
                      >
                        {group.name}
                      </button>
                    ))}
                  </div>
                ) : null}
                {selectedColorGroup ? (
                  <p>
                    {selectedColorGroupPatch
                      ? "该颜色会加入所选颜色组"
                      : "颜色已存在于所选颜色组"}
                  </p>
                ) : createVehicleForm.brand.trim() ? (
                  <p>请选择颜色组；不选颜色组无法入库。</p>
                ) : (
                  <p>填写品牌后选择系统颜色组。</p>
                )}
              </div>

              <button
                type="button"
                onClick={() => void createVehicleFromCurrentForm()}
                disabled={creatingVehicle}
                className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-[8px] bg-[#0B45C6] px-3 text-[14px] font-semibold text-white disabled:cursor-not-allowed disabled:bg-[#98A2B3]"
              >
                {creatingVehicle ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
                创建车型
              </button>
            </section>
          </div>

          <div className="flex justify-center gap-1.5">
            <button
              type="button"
              aria-label="车辆信息"
              onClick={() => setVehicleCardIndex(0)}
              className={`h-1.5 rounded-full transition-all ${
                vehicleCardIndex === 0 ? "w-5 bg-[#0B45C6]" : "w-1.5 bg-[#C9D5E7]"
              }`}
            />
            <button
              type="button"
              aria-label="创建车型"
              onClick={() => {
                seedCreateVehicleFormFromEntry(vehicleForm);
                setVehicleCardIndex(1);
              }}
              className={`h-1.5 rounded-full transition-all ${
                vehicleCardIndex === 1 ? "w-5 bg-[#0B45C6]" : "w-1.5 bg-[#C9D5E7]"
              }`}
            />
          </div>
        </div>

        <section className="space-y-3 rounded-[8px] border border-[#D9E2F1] bg-white p-4">
          <h2 className="text-[15px] font-semibold text-[#111827]">最近录入</h2>

          {lastRecordedVehicle ? (
            <div className="rounded-[8px] border border-[#D9E2F1] bg-[#F8FAFC] p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-[14px] font-semibold text-[#111827]">
                    {lastRecordedVehicle.vehicleLabel}
                  </p>
                  <p className="mt-1 font-mono text-[13px] text-[#111827]">
                    {lastRecordedVehicle.frameNumber}
                  </p>
                  <p className="mt-1 text-[12px] text-[#667085]">
                    {lastRecordedVehicle.color ?? "默认颜色"} · {lastRecordedVehicle.orderNo}
                  </p>
                </div>
                <span className="shrink-0 rounded-[4px] bg-[#ECFDF3] px-2 py-1 text-[11px] font-semibold text-[#027A48]">
                  已录入
                </span>
              </div>
            </div>
          ) : (
            <div className="flex min-h-20 items-center rounded-[8px] border border-dashed border-[#C9D5E7] bg-[#F8FAFC] px-3 text-[13px] text-[#667085]">
              当前还没有录入车辆，识别或手填信息后点击底部按钮确认录入本车。
            </div>
          )}
        </section>
      </main>

      <footer
        aria-label="底部入库操作"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-[#D9E2F1] bg-white px-4 pb-[calc(10px+env(safe-area-inset-bottom))] pt-3 shadow-[0_-10px_28px_rgba(15,23,42,0.06)]"
      >
        <div className="mx-auto w-full max-w-[520px] pt-4">
          <div
            role="group"
            aria-label="底部拍照识别入口"
            className="absolute left-1/2 top-0 flex -translate-x-1/2 -translate-y-1/2 justify-center"
          >
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={recognizing}
              aria-label="拍照识别整车信息"
              className="flex h-[52px] w-[52px] items-center justify-center rounded-full border-[6px] border-white bg-[#0B45C6] text-white shadow-[0_10px_24px_rgba(11,69,198,0.30)] ring-1 ring-[#D7E5FF] transition active:scale-[0.96] disabled:cursor-not-allowed disabled:bg-[#8AA7D8]"
            >
              {recognizing ? <Loader2 size={22} className="animate-spin" /> : <Camera size={22} />}
            </button>
          </div>

          <button
            type="button"
            onClick={() => void submitCurrentVehicle()}
            disabled={submittingMode !== null}
            aria-label="确认录入本车"
            className="inline-flex h-12 w-full min-w-0 items-center justify-center gap-2 rounded-[8px] bg-[#0B45C6] px-3 text-[14px] font-semibold text-white shadow-[0_6px_14px_rgba(11,69,198,0.20)] transition active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-[#98A2B3] disabled:shadow-none"
          >
            {submittingMode === "vehicle" || creatingVehicle ? (
              <Loader2 size={17} className="animate-spin" />
            ) : (
              <PackageCheck size={17} />
            )}
            确认录入本车
          </button>
        </div>
      </footer>
    </MobileFrame>
  );
}

function MobileFrame({
  userName,
  onLogout,
  children,
}: {
  userName?: string;
  onLogout: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-[100dvh] bg-[#F5F7FA]">
      <header className="sticky top-0 z-20 border-b border-[#D9E2F1] bg-white/94 px-4 pt-[calc(10px+env(safe-area-inset-top))] backdrop-blur">
        <div className="mx-auto flex h-12 w-full max-w-[520px] items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => window.history.back()}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] text-[#0B45C6] hover:bg-[#EEF5FF]"
                aria-label="返回"
              >
                <ArrowLeft size={17} />
              </button>
              <div className="min-w-0">
                <p className="truncate text-[15px] font-semibold text-[#0B45C6]">
                  采购入库
                </p>
                <p className="truncate text-[11px] text-[#667085]">
                  {userName || "当前账号"}
                </p>
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[8px] p-0 text-[#667085] hover:bg-[#F2F4F7] hover:text-[#0B45C6]"
            aria-label="退出登录"
          >
            <LogOut size={16} />
          </button>
        </div>
      </header>
      {children}
    </div>
  );
}
