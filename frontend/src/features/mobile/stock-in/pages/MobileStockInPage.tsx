"use client";

import { useEffect, useMemo, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Camera,
  Check,
  ClipboardList,
  Loader2,
  LogOut,
  PackageCheck,
  Plus,
  RefreshCw,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "sonner";
import {
  confirmNewStockInOrder,
  createMobileLabelProduct,
  createStockInDraft,
  fetchStockInMeta,
  fetchStockInProductOptions,
  fetchStockInVehicleOptions,
  recognizeMobileLabelFromImage,
} from "@/features/procurement/stock-in/api/stock-in";
import {
  STOCK_IN_META_KEY,
  STOCK_IN_PRODUCT_OPTIONS_KEY,
  STOCK_IN_VEHICLE_OPTIONS_KEY,
} from "@/features/procurement/stock-in/hooks/useStockInOrders";
import type {
  MobileLabelConfidence,
  MobileLabelCreateProductPayload,
  MobileLabelFields,
  MobileLabelProductMatch,
  MobileLabelRecognizeResult,
  StockInOrderDetail,
  StockInProductOption,
} from "@/features/procurement/stock-in/types/stock-in";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";

type FrameSource = "label" | "ocr" | "manual" | "review";
type MobileVehicleCategory = "两轮车" | "三轮车";
type MobileVehicleType = "" | "休闲" | "三开" | "半棚" | "全棚";

interface MobileLabelCreateDraft {
  brand: string;
  model_name: string;
  vehicle_category: MobileVehicleCategory;
  vehicle_type: MobileVehicleType;
  battery_spec: string;
  motor_power: string;
  color: string;
  cost_price: string;
}

interface FrameEntry {
  id: string;
  value: string;
  source: FrameSource;
  confidence: number | null;
  fileName: string | null;
}

interface MobileLine {
  id: string;
  sku_id: string;
  vehicle_id: string;
  vehicle_label: string;
  brand: string;
  model_name: string;
  vehicle_category: string;
  color: string | null;
  unit_cost: string | null;
  frames: FrameEntry[];
}

interface ReviewItem {
  id: string;
  product: StockInProductOption | null;
  candidate: string;
  editValue: string;
  fileName: string;
  result: MobileLabelRecognizeResult | null;
  warnings: string[];
  fields: MobileLabelFields | null;
  confidence: MobileLabelConfidence | null;
  corrections: string[];
  rawText: string | null;
  createDraft: MobileLabelCreateDraft;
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

function makeId(prefix: string) {
  const random =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `${prefix}-${random}`;
}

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
    vehicle_category: match.vehicle_category,
    vehicle_type: match.vehicle_type,
    battery_spec: match.battery_spec,
    color: match.color,
    current_stock: 0,
    default_unit_cost: match.default_unit_cost == null ? null : String(match.default_unit_cost),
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

function toNumberOrUndefined(value: string | null) {
  if (value == null || value === "") return undefined;
  const next = Number(value);
  return Number.isFinite(next) ? next : undefined;
}

function countFrames(lines: MobileLine[]) {
  return lines.reduce((sum, line) => sum + line.frames.length, 0);
}

function collectFrameOwners(lines: MobileLine[]) {
  const owners = new Map<string, string>();
  for (const line of lines) {
    for (const frame of line.frames) {
      owners.set(frame.value, line.vehicle_label);
    }
  }
  return owners;
}

function createFrameEntry(
  value: string,
  source: FrameSource,
  confidence: number | null = null,
  fileName: string | null = null
): FrameEntry {
  return {
    id: makeId("frame"),
    value,
    source,
    confidence,
    fileName,
  };
}

function confidenceToPercent(value: number | null | undefined) {
  if (value == null) return null;
  return value <= 1 ? value * 100 : value;
}

function formatFrameSource(frame: FrameEntry) {
  const confidence = confidenceToPercent(frame.confidence);
  const suffix = confidence == null ? "" : ` · ${Math.round(confidence)}%`;
  if (frame.source === "label") return `模型识别${suffix}`;
  if (frame.source === "ocr") return `OCR${suffix}`;
  if (frame.source === "review") return "人工确认";
  return "手动录入";
}

function uniqueMessages(messages: string[]) {
  return Array.from(new Set(messages.filter(Boolean)));
}

function createDraftFromFields(
  fields: MobileLabelFields | null | undefined,
  product: StockInProductOption | null
): MobileLabelCreateDraft {
  const category = product?.vehicle_category === "三轮车" ? "三轮车" : "两轮车";
  return {
    brand: fields?.brand ?? product?.brand ?? "",
    model_name: fields?.model_name ?? product?.model_name ?? "",
    vehicle_category: category,
    vehicle_type: "",
    battery_spec: product?.battery_spec ?? "",
    motor_power: "",
    color: fields?.color ?? product?.color ?? "",
    cost_price: product?.default_unit_cost ?? "",
  };
}

function createPayloadFromDraft(draft: MobileLabelCreateDraft): MobileLabelCreateProductPayload {
  return {
    brand: draft.brand.trim(),
    model_name: draft.model_name.trim(),
    vehicle_category: draft.vehicle_category,
    vehicle_type: draft.vehicle_type || null,
    battery_spec: draft.battery_spec.trim() || null,
    motor_power: draft.motor_power.trim() || null,
    color: draft.color.trim(),
    cost_price: draft.cost_price.trim() || null,
  };
}

function createLine(product: StockInProductOption, frames: FrameEntry[]): MobileLine {
  return {
    id: makeId("line"),
    sku_id: product.sku_id,
    vehicle_id: product.vehicle_id,
    vehicle_label: buildVehicleLabel(product),
    brand: product.brand,
    model_name: product.model_name,
    vehicle_category: product.vehicle_category,
    color: product.color,
    unit_cost: product.default_unit_cost,
    frames,
  };
}

function upsertLineFrames(
  currentLines: MobileLine[],
  product: StockInProductOption,
  frames: FrameEntry[]
) {
  const lineIndex = currentLines.findIndex((line) => line.sku_id === product.sku_id);
  if (lineIndex === -1) {
    return [...currentLines, createLine(product, frames)];
  }

  return currentLines.map((line, index) =>
    index === lineIndex
      ? {
          ...line,
          frames: [...line.frames, ...frames],
        }
      : line
  );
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
  const [supplierName, setSupplierName] = useState("");
  const [warehouseName, setWarehouseName] = useState("");
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [skuId, setSkuId] = useState("");
  const [vehicleForm, setVehicleForm] = useState<VehicleEntryForm>({
    brand: "",
    model_name: "",
    vehicle_category: "两轮车",
    vehicle_type: "",
    color: "",
    battery_spec: "",
    motor_power: "",
  });
  const [recognizedProduct, setRecognizedProduct] = useState<StockInProductOption | null>(null);
  const [manualFrameNumber, setManualFrameNumber] = useState("");
  const [lines, setLines] = useState<MobileLine[]>([]);
  const [reviewItems, setReviewItems] = useState<ReviewItem[]>([]);
  const [recognizing, setRecognizing] = useState(false);
  const [creatingProductId, setCreatingProductId] = useState<string | null>(null);
  const [submittingMode, setSubmittingMode] = useState<"draft" | "confirm" | null>(null);

  const canManagePurchases = hasPermission(user, "purchase.manage");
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

  const matchedEntryProduct = useMemo(() => {
    const products = recognizedProduct ? [recognizedProduct, ...trackedProducts] : trackedProducts;
    return products.find((product) => productMatchesVehicleEntry(product, vehicleForm)) ?? null;
  }, [recognizedProduct, trackedProducts, vehicleForm]);

  const frameOwners = useMemo(() => collectFrameOwners(lines), [lines]);
  const totalFrames = countFrames(lines);
  const hasReviewItems = reviewItems.length > 0;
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

  function appendFrames(product: StockInProductOption, frames: FrameEntry[]) {
    if (frames.length === 0) return;
    setLines((current) => upsertLineFrames(current, product, frames));
  }

  function validateFrameForProduct(product: StockInProductOption, frameNumber: string) {
    const formatError = frameValidationError(frameNumber, product.vehicle_category);
    if (formatError) return formatError;
    const existingOwner = frameOwners.get(frameNumber);
    if (existingOwner) return `当前批次已包含该车架号：${existingOwner}`;
    return null;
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

  function fillVehicleFormFromRecognition(
    result: MobileLabelRecognizeResult,
    product: StockInProductOption | null
  ) {
    const nextForm: VehicleEntryForm = product
      ? formFromProduct(product)
      : {
          ...vehicleForm,
          brand: result.fields.brand ?? vehicleForm.brand,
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
      void refetchVehicleOptions();
      void refetchProductOptions();
    } else {
      setVehicleId("");
      setSkuId("");
    }
  }

  function validateVehicleEntryFields() {
    if (!vehicleForm.brand.trim()) return "品牌不能为空";
    if (!vehicleForm.model_name.trim()) return "车型名称不能为空";
    if (!vehicleForm.color.trim()) return "颜色不能为空";
    if (vehicleForm.vehicle_category === "三轮车" && !vehicleForm.vehicle_type) {
      return "三轮车请选择车型分类";
    }
    return null;
  }

  async function handleAddVehicleEntry() {
    const normalized = normalizeFrameNumber(manualFrameNumber);
    if (!normalized) {
      toast.error("请填写车架号");
      return;
    }

    const product = matchedEntryProduct;
    if (product) {
      const error = validateFrameForProduct(product, normalized);
      if (error) {
        toast.error(error);
        return;
      }

      appendFrames(product, [createFrameEntry(normalized, "manual")]);
      setManualFrameNumber("");
      toast.success("已加入待入库列表");
      return;
    }

    const fieldError = validateVehicleEntryFields();
    if (fieldError) {
      toast.error(fieldError);
      return;
    }

    const draft: MobileLabelCreateDraft = {
      brand: vehicleForm.brand,
      model_name: vehicleForm.model_name,
      vehicle_category: vehicleForm.vehicle_category,
      vehicle_type: vehicleForm.vehicle_type,
      battery_spec: vehicleForm.battery_spec,
      motor_power: vehicleForm.motor_power,
      color: vehicleForm.color,
      cost_price: "",
    };

    setCreatingProductId("vehicle-entry");
    try {
      const match = await createMobileLabelProduct(createPayloadFromDraft(draft));
      const createdProduct = productFromMobileLabelMatch(match);
      const error = validateFrameForProduct(createdProduct, normalized);
      if (error) {
        toast.error(error);
        return;
      }

      setRecognizedProduct(createdProduct);
      setVehicleId(createdProduct.vehicle_id);
      setSkuId(createdProduct.sku_id);
      setVehicleForm((current) => ({
        ...formFromProduct(createdProduct),
        motor_power: current.motor_power,
      }));
      void refetchMeta();
      void refetchVehicleOptions();
      appendFrames(createdProduct, [createFrameEntry(normalized, "manual")]);
      setManualFrameNumber("");
      toast.success("已临时创建商品并加入待入库列表");
    } finally {
      setCreatingProductId(null);
    }
  }

  function handleVehicleEntryKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    void handleAddVehicleEntry();
  }

  async function handleLabelFiles(event: ChangeEvent<HTMLInputElement>) {
    const [file] = Array.from(event.target.files ?? []);
    event.target.value = "";

    if (!file) return;

    setRecognizing(true);
    try {
      const result = await recognizeMobileLabelFromImage(file, Array.from(frameOwners.keys()));
      const product = result.matched_product
        ? productFromMobileLabelMatch(result.matched_product)
        : null;
      const candidate = normalizeFrameNumber(result.fields.frame_number);
      const warnings = [...result.warnings];

      if (!candidate) {
        warnings.push("未识别到车架号");
      }
      if (candidate && frameOwners.has(candidate)) {
        warnings.push("当前批次已包含该车架号");
      }
      if (product) {
        const formatError = frameValidationError(candidate, product.vehicle_category);
        if (formatError) {
          warnings.push(formatError);
        }
      } else {
        warnings.push("未匹配到现有商品，确认字段后可临时创建");
      }

      fillVehicleFormFromRecognition(result, product);
      if (warnings.length > 0) {
        toast.warning(uniqueMessages(warnings).join("；"));
      } else {
        toast.success("已识别车辆信息，请确认后加入明细");
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "车辆信息识别失败");
    } finally {
      setRecognizing(false);
    }
  }

  function updateReviewValue(id: string, value: string) {
    setReviewItems((current) =>
      current.map((item) =>
        item.id === id ? { ...item, editValue: normalizeFrameNumber(value) } : item
      )
    );
  }

  function updateReviewCreateDraft(id: string, patch: Partial<MobileLabelCreateDraft>) {
    setReviewItems((current) =>
      current.map((item) =>
        item.id === id ? { ...item, createDraft: { ...item.createDraft, ...patch } } : item
      )
    );
  }

  function removeReviewItem(id: string) {
    setReviewItems((current) => current.filter((item) => item.id !== id));
  }

  function confirmReviewItem(item: ReviewItem) {
    if (!item.product) {
      toast.error("请先临时创建商品");
      return;
    }

    const normalized = normalizeFrameNumber(item.editValue);
    const formatError = frameValidationError(normalized, item.product.vehicle_category);
    if (formatError) {
      toast.error(formatError);
      return;
    }
    if (frameOwners.has(normalized)) {
      toast.error("当前批次已包含该车架号");
      return;
    }

    appendFrames(item.product, [
      createFrameEntry(normalized, "review", item.confidence?.frame_number ?? null, item.fileName),
    ]);
    removeReviewItem(item.id);
    toast.success("已确认加入");
  }

  async function createProductFromReviewItem(item: ReviewItem) {
    const payload = createPayloadFromDraft(item.createDraft);
    if (!payload.brand || !payload.model_name || !payload.color) {
      toast.error("品牌、车型和颜色不能为空");
      return;
    }

    setCreatingProductId(item.id);
    try {
      const match = await createMobileLabelProduct(payload);
      const product = productFromMobileLabelMatch(match);
      const normalized = normalizeFrameNumber(item.editValue || item.candidate);
      const formatError = frameValidationError(normalized, product.vehicle_category);

      setVehicleId(product.vehicle_id);
      setSkuId(product.sku_id);
      void refetchMeta();
      void refetchVehicleOptions();

      if (normalized && !formatError && !frameOwners.has(normalized)) {
        appendFrames(product, [
          createFrameEntry(normalized, "review", item.confidence?.frame_number ?? null, item.fileName),
        ]);
        removeReviewItem(item.id);
        toast.success("已临时创建并加入待入库");
        return;
      }

      setReviewItems((current) =>
        current.map((currentItem) =>
          currentItem.id === item.id
            ? {
                ...currentItem,
                product,
                createDraft: createDraftFromFields(currentItem.fields, product),
                warnings: uniqueMessages([
                  ...currentItem.warnings.filter((warning) => warning !== "未匹配到现有车型或颜色"),
                  formatError ?? "商品已创建，请确认车架号",
                ]),
              }
            : currentItem
        )
      );
      toast.success("商品已临时创建");
    } finally {
      setCreatingProductId(null);
    }
  }

  function removeFrame(lineId: string, frameId: string) {
    setLines((current) =>
      current
        .map((line) =>
          line.id === lineId
            ? { ...line, frames: line.frames.filter((frame) => frame.id !== frameId) }
            : line
        )
        .filter((line) => line.frames.length > 0)
    );
  }

  function resetBatch() {
    setLines([]);
    setReviewItems([]);
    setManualFrameNumber("");
  }

  function buildPayload() {
    const items = lines
      .filter((line) => line.frames.length > 0)
      .map((line) => ({
        sku_id: line.sku_id,
        quantity: line.frames.length,
        unit_cost: toNumberOrUndefined(line.unit_cost),
        frame_numbers: line.frames.map((frame) => frame.value),
      }));

    return {
      inbound_at: new Date().toISOString(),
      supplier_name: supplierName.trim() || undefined,
      handler_name: currentHandlerName || undefined,
      warehouse_name: warehouseName.trim() || undefined,
      items,
    };
  }

  async function submit(mode: "draft" | "confirm") {
    if (lines.length === 0 || totalFrames === 0) {
      toast.error("请先录入车架号");
      return;
    }
    if (!warehouseName.trim()) {
      toast.error("请选择仓库");
      return;
    }
    if (mode === "confirm" && !supplierName.trim()) {
      toast.error("确认入库前必须填写供应商");
      return;
    }
    if (mode === "confirm" && !currentHandlerName) {
      toast.error("确认入库前必须填写经办人");
      return;
    }
    if (mode === "confirm" && hasReviewItems) {
      toast.error("还有待确认的识别结果");
      return;
    }

    setSubmittingMode(mode);
    try {
      const detail: StockInOrderDetail =
        mode === "draft"
          ? await createStockInDraft(buildPayload())
          : await confirmNewStockInOrder(buildPayload());
      toast.success(mode === "draft" ? `草稿已保存：${detail.order_no}` : `入库已确认：${detail.order_no}`);
      resetBatch();
    } finally {
      setSubmittingMode(null);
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
              <input
                id="mobile-supplier"
                value={supplierName}
                list="mobile-supplier-options"
                onChange={(event) => setSupplierName(event.target.value)}
                placeholder="输入或选择供应商"
                className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
              />
              <datalist id="mobile-supplier-options">
                {(meta?.suppliers ?? []).map((supplier) => (
                  <option key={supplier} value={supplier} />
                ))}
              </datalist>
            </label>

            <div className="flex items-center gap-2">
              <span className="w-16 shrink-0 text-[13px] font-medium text-[#475467]">经办人</span>
              <div className="flex h-11 min-w-0 flex-1 items-center rounded-[6px] border border-[#D9E2F1] bg-[#F8FAFC] px-3 text-[13.5px] text-[#111827]">
                {currentHandlerName || "当前账号"}
              </div>
            </div>
          </div>
        </section>

        <section className="space-y-3 rounded-[8px] border border-[#D9E2F1] bg-white p-4">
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
            ) : null}
          </div>

          <div className="grid grid-cols-1 gap-3">
            <label htmlFor="mobile-entry-brand" className="flex items-center gap-2">
              <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">品牌</span>
              <input
                id="mobile-entry-brand"
                value={vehicleForm.brand}
                onChange={(event) => updateVehicleForm({ brand: event.target.value })}
                placeholder="识别或输入品牌"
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

            <label htmlFor="mobile-entry-battery" className="flex items-center gap-2">
              <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">电池规格</span>
              <input
                id="mobile-entry-battery"
                value={vehicleForm.battery_spec}
                onChange={(event) => updateVehicleForm({ battery_spec: event.target.value })}
                placeholder="如 60V"
                className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
              />
            </label>

            <label htmlFor="mobile-entry-motor" className="flex items-center gap-2">
              <span className="w-20 shrink-0 text-[13px] font-medium text-[#475467]">电机功率</span>
              <input
                id="mobile-entry-motor"
                value={vehicleForm.motor_power}
                onChange={(event) =>
                  updateVehicleForm({ motor_power: event.target.value.replace(/[^0-9]/g, "") })
                }
                placeholder="如 800"
                inputMode="numeric"
                className="h-11 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 text-[13.5px] text-[#111827] outline-none transition focus:border-[#0B45C6] focus:bg-[#F8FBFF]"
              />
            </label>

            <button
              type="button"
              onClick={() => void handleAddVehicleEntry()}
              disabled={creatingProductId === "vehicle-entry"}
              className="inline-flex h-11 items-center justify-center gap-2 rounded-[6px] border border-[#BFD0EA] bg-white px-3 text-[13px] font-semibold text-[#0B45C6] transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-55"
            >
              {creatingProductId === "vehicle-entry" ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <Plus size={15} />
              )}
              加入明细
            </button>
          </div>

          <p className="text-[12px] leading-5 text-[#667085]">
            {matchedEntryProduct
              ? `${buildVehicleLabel(matchedEntryProduct)} · ${matchedEntryProduct.color ?? "默认颜色"}`
              : "未匹配到现有商品时，加入明细会按当前字段临时创建整车商品。"}
          </p>
        </section>

        {reviewItems.length > 0 ? (
          <section className="space-y-3 rounded-[8px] border border-[#F3CA76] bg-[#FFF8E6] p-4">
            <div className="flex items-center gap-2">
              <AlertTriangle size={17} className="text-[#B54708]" />
              <div className="min-w-0">
                <h2 className="text-[15px] font-semibold text-[#111827]">待人工确认</h2>
                <p className="mt-0.5 text-[12px] text-[#8A5A00]">
                  {reviewItems.length} 条识别结果待确认，确认后才能入库。
                </p>
              </div>
            </div>

            <div className="space-y-2">
              {reviewItems.map((item) => (
                <div
                  key={item.id}
                  className="rounded-[8px] border border-[#F3CA76] bg-white p-3"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-[12px] text-[var(--color-ink-muted)]">
                        {item.fileName}
                      </p>
                      {item.product ? (
                        <p className="mt-1 text-[12px] text-[var(--color-ink-subtle)]">
                          {buildVehicleLabel(item.product)} · {item.product.color ?? "默认颜色"}
                        </p>
                      ) : (
                        <p className="mt-1 text-[12px] text-[var(--color-warning)]">
                          未匹配到现有商品
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => removeReviewItem(item.id)}
                      className="btn-ghost h-8 w-8 shrink-0 p-0"
                      aria-label="删除待确认结果"
                    >
                      <X size={15} />
                    </button>
                  </div>

                  <div className="mt-3 flex gap-2">
                    <input
                      value={item.editValue}
                      onChange={(event) => updateReviewValue(item.id, event.target.value)}
                      placeholder="修正车架号"
                      className="h-10 min-w-0 flex-1 rounded-[6px] border border-[#D0D7E2] bg-white px-3 font-mono text-[13px] text-[#111827] outline-none focus:border-[#0B45C6]"
                    />
                    <button
                      type="button"
                      onClick={() => confirmReviewItem(item)}
                      className="inline-flex h-10 items-center justify-center rounded-[6px] bg-[#0B45C6] px-3 text-white"
                    >
                      <Check size={15} />
                    </button>
                  </div>

                  {item.fields ? (
                    <div className="mt-2 grid grid-cols-3 gap-1.5 text-[11px] text-[var(--color-ink-subtle)]">
                      <span className="truncate rounded-[6px] bg-[var(--color-surface-muted)] px-2 py-1">
                        {item.fields.brand || "品牌待补"}
                      </span>
                      <span className="truncate rounded-[6px] bg-[var(--color-surface-muted)] px-2 py-1">
                        {item.fields.model_name || "车型待补"}
                      </span>
                      <span className="truncate rounded-[6px] bg-[var(--color-surface-muted)] px-2 py-1">
                        {item.fields.color || "颜色待补"}
                      </span>
                    </div>
                  ) : null}

                  {!item.product ? (
                    <div className="mt-3 space-y-2 rounded-[8px] border border-[#D9E2F1] bg-[#F8FAFC] p-2.5">
                      <div className="grid grid-cols-2 gap-2">
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">品牌</span>
                          <input
                            value={item.createDraft.brand}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, { brand: event.target.value })
                            }
                            className="h-9 w-full rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[12px] text-[#111827] outline-none focus:border-[#0B45C6]"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">车型</span>
                          <input
                            value={item.createDraft.model_name}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, { model_name: event.target.value })
                            }
                            className="h-9 w-full rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[12px] text-[#111827] outline-none focus:border-[#0B45C6]"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">颜色</span>
                          <input
                            value={item.createDraft.color}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, { color: event.target.value })
                            }
                            className="h-9 w-full rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[12px] text-[#111827] outline-none focus:border-[#0B45C6]"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">类别</span>
                          <select
                            value={item.createDraft.vehicle_category}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, {
                                vehicle_category: event.target.value as MobileVehicleCategory,
                              })
                            }
                            className="h-9 w-full appearance-none rounded-[6px] border border-[#D0D7E2] bg-white px-2 text-[12px] text-[#111827] outline-none focus:border-[#0B45C6]"
                          >
                            <option value="两轮车">两轮车</option>
                            <option value="三轮车">三轮车</option>
                          </select>
                        </label>
                      </div>
                      <button
                        type="button"
                        onClick={() => void createProductFromReviewItem(item)}
                        disabled={creatingProductId === item.id}
                        className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-[6px] border border-[#BFD0EA] bg-white text-[13px] font-semibold text-[#0B45C6] disabled:cursor-not-allowed disabled:opacity-55"
                      >
                        {creatingProductId === item.id ? (
                          <Loader2 size={15} className="animate-spin" />
                        ) : (
                          <Plus size={15} />
                        )}
                        临时创建
                      </button>
                    </div>
                  ) : null}

                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {item.warnings.map((warning) => (
                      <span key={warning} className="pill pill-warning">
                        {warning}
                      </span>
                    ))}
                    {item.corrections.map((correction) => (
                      <span key={correction} className="pill pill-warning">
                        {correction}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
        ) : null}

        <section className="space-y-3 rounded-[8px] border border-[#D9E2F1] bg-white p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold text-[#111827]">待入库明细</h2>
            {lines.length > 0 ? (
              <button
                type="button"
                onClick={resetBatch}
                className="h-8 rounded-[6px] px-2 text-[12px] font-medium text-[#667085] hover:bg-[#F2F4F7]"
              >
                清空
              </button>
            ) : null}
          </div>

          {lines.length === 0 ? (
            <div className="flex h-32 flex-col items-center justify-center rounded-[8px] border border-dashed border-[#C9D5E7] bg-[#F8FAFC] text-center text-[13px] text-[#667085]">
              <ClipboardList className="mb-2 h-6 w-6 text-[#98A2B3]" />
              暂无待入库车架号
            </div>
          ) : (
            <div className="space-y-3">
              {lines.map((line) => (
                <div key={line.id} className="space-y-2">
                  <div className="flex items-start justify-between gap-3 border-b border-[var(--color-hairline)] pb-2">
                    <div className="min-w-0">
                      <h3 className="truncate text-[14px] font-semibold text-[#111827]">
                        {line.vehicle_label}
                      </h3>
                      <p className="mt-0.5 text-[12px] text-[#667085]">
                        {line.color ?? "默认颜色"} · {line.frames.length} 台
                      </p>
                    </div>
                    <span className="shrink-0 rounded-[4px] bg-[#ECFDF3] px-2 py-1 text-[11px] font-semibold text-[#027A48]">
                      {line.frames.length}
                    </span>
                  </div>

                  <div className="space-y-1.5">
                    {line.frames.map((frame) => (
                      <div
                        key={frame.id}
                        className="flex min-h-10 items-center justify-between gap-2 rounded-[8px] bg-[#F8FAFC] px-3 py-2"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-mono text-[13px] text-[#111827]">
                            {frame.value}
                          </p>
                          <p className="mt-0.5 text-[11px] text-[#667085]">
                            {formatFrameSource(frame)}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeFrame(line.id, frame.id)}
                          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] p-0 text-[#B42318] hover:bg-[#FEF3F2]"
                          aria-label="删除车架号"
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>

      <footer
        aria-label="底部入库操作"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-[#D9E2F1] bg-white px-4 pb-[calc(10px+env(safe-area-inset-bottom))] pt-3 shadow-[0_-10px_28px_rgba(15,23,42,0.06)]"
      >
        {hasReviewItems ? (
          <div className="mx-auto mb-2 w-full max-w-[520px] rounded-[6px] bg-[#FFF8E6] px-3 py-2 text-center text-[12px] text-[#8A5A00]">
            先处理待确认，再确认入库
          </div>
        ) : null}
        <div className="mx-auto grid w-full max-w-[520px] grid-cols-[minmax(0,1fr)_58px_minmax(0,1fr)] items-end gap-2">
          <button
            type="button"
            onClick={() => void submit("draft")}
            disabled={submittingMode !== null || totalFrames === 0}
            aria-label="保存入库草稿"
            className="inline-flex h-11 min-w-0 items-center justify-center gap-1.5 rounded-[8px] border border-[#BFD0EA] bg-white px-2 text-[13px] font-semibold text-[#0B45C6] shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-55"
          >
            {submittingMode === "draft" ? <Loader2 size={17} className="animate-spin" /> : <Save size={17} />}
            保存草稿
          </button>

          <div role="group" aria-label="底部拍照识别入口" className="flex justify-center">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={recognizing}
              aria-label="拍照识别整车信息"
              className="flex h-12 w-12 -translate-y-1 items-center justify-center rounded-full border-[5px] border-white bg-[#0B45C6] text-white shadow-[0_10px_24px_rgba(11,69,198,0.30)] ring-1 ring-[#D7E5FF] transition active:scale-[0.96] disabled:cursor-not-allowed disabled:bg-[#8AA7D8]"
            >
              {recognizing ? <Loader2 size={22} className="animate-spin" /> : <Camera size={22} />}
            </button>
          </div>

          <button
            type="button"
            onClick={() => void submit("confirm")}
            disabled={submittingMode !== null || totalFrames === 0 || hasReviewItems}
            aria-label="确认采购入库"
            className="inline-flex h-11 min-w-0 items-center justify-center gap-1.5 rounded-[8px] bg-[#0B45C6] px-2 text-[13px] font-semibold text-white shadow-[0_6px_14px_rgba(11,69,198,0.20)] transition active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-[#98A2B3] disabled:shadow-none"
          >
            {submittingMode === "confirm" ? (
              <Loader2 size={17} className="animate-spin" />
            ) : (
              <PackageCheck size={17} />
            )}
            确认入库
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
