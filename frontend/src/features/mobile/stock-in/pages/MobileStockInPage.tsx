"use client";

import { useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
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
  StockInVehicleOption,
} from "@/features/procurement/stock-in/types/stock-in";
import { useAuth } from "@/shared/auth";
import { hasPermission } from "@/shared/auth/permissions";

type FrameSource = "label" | "ocr" | "manual" | "review";
type MobileVehicleCategory = "两轮车" | "三轮车";

interface MobileLabelCreateDraft {
  brand: string;
  model_name: string;
  vehicle_category: MobileVehicleCategory;
  vehicle_type: "" | "休闲" | "三开" | "半棚" | "全棚";
  battery_spec: string;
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

function buildVehicleOptionLabel(
  option: Pick<StockInVehicleOption, "brand" | "model_name" | "vehicle_type" | "battery_spec">
) {
  return [option.brand, option.model_name, option.vehicle_type, option.battery_spec]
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
    <label htmlFor={id} className="space-y-1.5">
      <span className="label-caps text-[var(--color-ink-muted)]">{label}</span>
      <select
        id={id}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        className="input-ink h-11 appearance-none bg-[var(--color-surface)] text-[13.5px] disabled:bg-[var(--color-surface-sunken)] disabled:text-[var(--color-ink-faint)]"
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
  const [handlerName, setHandlerName] = useState("");
  const [warehouseName, setWarehouseName] = useState("");
  const [vehicleSearch, setVehicleSearch] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [skuId, setSkuId] = useState("");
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
    isFetching: vehicleOptionsFetching,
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
    isLoading: productOptionsLoading,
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

  const activeProduct = useMemo(
    () => trackedProducts.find((product) => product.sku_id === skuId) ?? null,
    [skuId, trackedProducts]
  );

  const frameOwners = useMemo(() => collectFrameOwners(lines), [lines]);
  const totalFrames = countFrames(lines);
  const hasReviewItems = reviewItems.length > 0;
  const productOptionsError = Boolean(vehicleId) && productOptionsIsError;
  const mobileOptionsLoading = metaLoading || vehicleOptionsLoading;
  const mobileOptionsError = metaIsError || vehicleOptionsIsError || productOptionsError;

  useEffect(() => {
    if (!handlerName && user?.real_name) {
      setHandlerName(user.real_name);
    }
  }, [handlerName, user?.real_name]);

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

  function handleVehicleChange(nextVehicleId: string) {
    setVehicleId(nextVehicleId);
    setSkuId("");
  }

  function refetchMobileOptions() {
    void refetchMeta();
    void refetchVehicleOptions();
    if (vehicleId) {
      void refetchProductOptions();
    }
  }

  function handleAddManualFrame() {
    if (!activeProduct) {
      toast.error("请选择车型和颜色");
      return;
    }
    const normalized = normalizeFrameNumber(manualFrameNumber);
    const error = validateFrameForProduct(activeProduct, normalized);
    if (error) {
      toast.error(error);
      return;
    }

    appendFrames(activeProduct, [createFrameEntry(normalized, "manual")]);
    setManualFrameNumber("");
    toast.success("已加入待入库列表");
  }

  async function handleLabelFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";

    if (files.length === 0) return;

    const existingFrames = new Set(frameOwners.keys());
    const additionsByProduct = new Map<
      string,
      { product: StockInProductOption; frames: FrameEntry[] }
    >();
    const nextReviewItems: ReviewItem[] = [];
    let autoAddedCount = 0;

    setRecognizing(true);
    try {
      for (const file of files) {
        try {
          const result = await recognizeMobileLabelFromImage(file, Array.from(existingFrames));
          const product = result.matched_product
            ? productFromMobileLabelMatch(result.matched_product)
            : null;
          const candidate = normalizeFrameNumber(result.fields.frame_number);
          const warnings = [...result.warnings];

          if (!candidate) {
            warnings.push("未识别到车架号");
          }
          if (candidate && existingFrames.has(candidate)) {
            warnings.push("当前批次已包含该车架号");
          }
          if (product) {
            const formatError = frameValidationError(candidate, product.vehicle_category);
            if (formatError) {
              warnings.push(formatError);
            }
          } else {
            warnings.push("未匹配到现有车型或颜色");
          }

          if (result.status === "matched" && product && candidate && warnings.length === 0) {
            existingFrames.add(candidate);
            const entry = createFrameEntry(
              candidate,
              "label",
              result.confidence.frame_number,
              file.name
            );
            const current = additionsByProduct.get(product.sku_id);
            if (current) {
              current.frames.push(entry);
            } else {
              additionsByProduct.set(product.sku_id, { product, frames: [entry] });
            }
            autoAddedCount += 1;
            continue;
          }

          nextReviewItems.push({
            id: makeId("review"),
            product,
            candidate,
            editValue: candidate,
            fileName: file.name,
            result,
            warnings: warnings.length > 0 ? uniqueMessages(warnings) : ["需要人工确认"],
            fields: result.fields,
            confidence: result.confidence,
            corrections: result.corrections,
            rawText: result.raw_text,
            createDraft: createDraftFromFields(result.fields, product),
          });
        } catch (error) {
          nextReviewItems.push({
            id: makeId("review"),
            product: activeProduct,
            candidate: "",
            editValue: "",
            fileName: file.name,
            result: null,
            warnings: [error instanceof Error ? error.message : "车架号识别失败"],
            fields: null,
            confidence: null,
            corrections: [],
            rawText: null,
            createDraft: createDraftFromFields(null, activeProduct),
          });
        }
      }

      for (const addition of additionsByProduct.values()) {
        appendFrames(addition.product, addition.frames);
      }
      if (nextReviewItems.length > 0) {
        setReviewItems((current) => [...nextReviewItems, ...current]);
      }
      if (autoAddedCount > 0) {
        toast.success(`已识别 ${autoAddedCount} 台车`);
      }
      if (nextReviewItems.length > 0) {
        toast.warning(`${nextReviewItems.length} 张照片需要人工确认`);
      }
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
      handler_name: handlerName.trim() || undefined,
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
    if (mode === "confirm" && !handlerName.trim()) {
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
      <MobileFrame userName={user?.real_name} onLogout={() => void logout()}>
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
    <MobileFrame userName={user?.real_name} onLogout={() => void logout()}>
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        multiple
        className="hidden"
        onChange={(event) => void handleLabelFiles(event)}
      />

      <main className="mx-auto flex w-full max-w-[520px] flex-col gap-4 px-4 pb-[calc(96px+env(safe-area-inset-bottom))] pt-4">
        <section className="rounded-[8px] bg-[var(--color-rail)] px-4 py-4 text-white shadow-md">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h1 className="font-sans text-[22px] font-semibold leading-tight tracking-normal">
                入库录入
              </h1>
              <p className="mt-1 text-[12px] text-white/60">
                {warehouseName || "未选仓库"} · {totalFrames} 台待入库
              </p>
            </div>
            <div className="rounded-[8px] bg-white/10 px-3 py-2 text-right">
              <div className="text-[22px] font-semibold leading-none tabular-nums">{totalFrames}</div>
              <div className="mt-1 text-[11px] text-white/58">车架号</div>
            </div>
          </div>
        </section>

        <section className="space-y-3 rounded-[8px] bg-[var(--color-surface)] p-4 shadow-[inset_0_0_0_1px_var(--color-hairline)]">
          <div className="grid grid-cols-1 gap-3">
            <ProductSelect
              id="mobile-warehouse"
              label="仓库"
              value={warehouseName}
              disabled={metaLoading}
              onChange={setWarehouseName}
            >
              <option value="">选择仓库</option>
              {(meta?.warehouses ?? []).map((warehouse) => (
                <option key={warehouse} value={warehouse}>
                  {warehouse}
                </option>
              ))}
            </ProductSelect>

            <label htmlFor="mobile-supplier" className="space-y-1.5">
              <span className="label-caps text-[var(--color-ink-muted)]">供应商</span>
              <input
                id="mobile-supplier"
                value={supplierName}
                list="mobile-supplier-options"
                onChange={(event) => setSupplierName(event.target.value)}
                placeholder="输入或选择供应商"
                className="input-ink h-11 text-[13.5px]"
              />
              <datalist id="mobile-supplier-options">
                {(meta?.suppliers ?? []).map((supplier) => (
                  <option key={supplier} value={supplier} />
                ))}
              </datalist>
            </label>

            <label htmlFor="mobile-handler" className="space-y-1.5">
              <span className="label-caps text-[var(--color-ink-muted)]">经办人</span>
              <input
                id="mobile-handler"
                value={handlerName}
                list="mobile-handler-options"
                onChange={(event) => setHandlerName(event.target.value)}
                placeholder="经办人"
                className="input-ink h-11 text-[13.5px]"
              />
              <datalist id="mobile-handler-options">
                {(meta?.handlers ?? []).map((handler) => (
                  <option key={handler} value={handler} />
                ))}
              </datalist>
            </label>
          </div>
        </section>

        <section className="space-y-3 rounded-[8px] bg-[var(--color-surface)] p-4 shadow-[inset_0_0_0_1px_var(--color-hairline)]">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-[15px] font-semibold text-[var(--color-ink)]">车型与颜色</h2>
            {mobileOptionsError ? (
              <button
                type="button"
                onClick={refetchMobileOptions}
                className="btn-ghost h-8 px-2 text-[12px]"
              >
                <RefreshCw size={14} />
                重试
              </button>
            ) : null}
          </div>

          <label htmlFor="mobile-vehicle-search" className="space-y-1.5">
            <span className="label-caps text-[var(--color-ink-muted)]">搜索车型</span>
            <input
              id="mobile-vehicle-search"
              value={vehicleSearch}
              onChange={(event) => setVehicleSearch(event.target.value)}
              placeholder="输入品牌、车型或规格"
              className="input-ink h-11 text-[13.5px]"
            />
          </label>

          {mobileOptionsLoading ? (
            <div className="flex h-28 items-center justify-center text-[13px] text-[var(--color-ink-muted)]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              正在加载入库资料…
            </div>
          ) : vehicleOptions.length === 0 ? (
            <div className="rounded-[8px] bg-[var(--color-warning-wash)] px-3 py-3 text-[13px] leading-6 text-[var(--color-ink-muted)]">
              {vehicleSearch.trim() ? "没有匹配的可录车架号车型。" : "暂无可录车架号的整车商品。"}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3">
              <ProductSelect
                id="mobile-vehicle"
                label="车型"
                value={vehicleId}
                disabled={vehicleOptionsFetching}
                onChange={handleVehicleChange}
              >
                <option value="">选择车型</option>
                {vehicleOptions.map((option) => (
                  <option key={option.vehicle_id} value={option.vehicle_id}>
                    {buildVehicleOptionLabel(option)}
                  </option>
                ))}
              </ProductSelect>

              <ProductSelect
                id="mobile-color"
                label="颜色"
                value={skuId}
                disabled={!vehicleId || productOptionsLoading || trackedProducts.length === 0}
                onChange={setSkuId}
              >
                <option value="">
                  {productOptionsLoading
                    ? "加载颜色中"
                    : trackedProducts.length === 0
                      ? "该车型暂无可录颜色"
                      : "选择颜色"}
                </option>
                {colorOptions.map((product) => (
                  <option key={product.sku_id} value={product.sku_id}>
                    {product.color ?? "默认颜色"}
                  </option>
                ))}
              </ProductSelect>
            </div>
          )}
        </section>

        <section className="space-y-3 rounded-[8px] bg-[var(--color-surface)] p-4 shadow-[inset_0_0_0_1px_var(--color-hairline)]">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-[15px] font-semibold text-[var(--color-ink)]">车架号采集</h2>
            {activeProduct ? (
              <span className="pill pill-accent">{activeProduct.vehicle_category}</span>
            ) : null}
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={recognizing}
              className="btn-ink h-12 text-[14px] disabled:cursor-not-allowed disabled:opacity-55"
            >
              {recognizing ? <Loader2 size={17} className="animate-spin" /> : <Camera size={17} />}
              拍标签识别
            </button>
            <button
              type="button"
              onClick={handleAddManualFrame}
              disabled={!activeProduct}
              className="btn-outline h-12 text-[14px] disabled:cursor-not-allowed disabled:opacity-55"
            >
              <Plus size={17} />
              手动加入
            </button>
          </div>

          <div className="flex gap-2">
            <input
              value={manualFrameNumber}
              onChange={(event) => setManualFrameNumber(normalizeFrameNumber(event.target.value))}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  handleAddManualFrame();
                }
              }}
              placeholder="手动输入车架号"
              autoCapitalize="characters"
              spellCheck={false}
              className="input-ink h-11 flex-1 font-mono text-[14px] uppercase"
            />
          </div>

          {activeProduct ? (
            <p className="text-[12px] leading-5 text-[var(--color-ink-muted)]">
              {buildVehicleLabel(activeProduct)} · {activeProduct.color ?? "默认颜色"}
            </p>
          ) : null}
        </section>

        {reviewItems.length > 0 ? (
          <section className="space-y-3 rounded-[8px] bg-[var(--color-warning-wash)] p-4 shadow-[inset_0_0_0_1px_hsl(35_85%_88%)]">
            <div className="flex items-center gap-2">
              <AlertTriangle size={17} className="text-[var(--color-warning)]" />
              <h2 className="text-[15px] font-semibold text-[var(--color-ink)]">待人工确认</h2>
            </div>

            <div className="space-y-2">
              {reviewItems.map((item) => (
                <div
                  key={item.id}
                  className="rounded-[8px] bg-[var(--color-surface)] p-3 shadow-[inset_0_0_0_1px_hsl(35_85%_88%)]"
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
                      className="input-ink h-10 flex-1 font-mono text-[13px]"
                    />
                    <button
                      type="button"
                      onClick={() => confirmReviewItem(item)}
                      className="btn-ink h-10 px-3"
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
                    <div className="mt-3 space-y-2 rounded-[8px] bg-[var(--color-surface-muted)] p-2.5">
                      <div className="grid grid-cols-2 gap-2">
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">品牌</span>
                          <input
                            value={item.createDraft.brand}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, { brand: event.target.value })
                            }
                            className="input-ink h-9 text-[12px]"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">车型</span>
                          <input
                            value={item.createDraft.model_name}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, { model_name: event.target.value })
                            }
                            className="input-ink h-9 text-[12px]"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="label-caps text-[var(--color-ink-muted)]">颜色</span>
                          <input
                            value={item.createDraft.color}
                            onChange={(event) =>
                              updateReviewCreateDraft(item.id, { color: event.target.value })
                            }
                            className="input-ink h-9 text-[12px]"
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
                            className="input-ink h-9 appearance-none bg-[var(--color-surface)] text-[12px]"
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
                        className="btn-outline h-10 w-full text-[13px] disabled:cursor-not-allowed disabled:opacity-55"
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

        <section className="space-y-3 rounded-[8px] bg-[var(--color-surface)] p-4 shadow-[inset_0_0_0_1px_var(--color-hairline)]">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-semibold text-[var(--color-ink)]">待入库明细</h2>
            {lines.length > 0 ? (
              <button type="button" onClick={resetBatch} className="btn-ghost h-8 px-2 text-[12px]">
                清空
              </button>
            ) : null}
          </div>

          {lines.length === 0 ? (
            <div className="flex h-32 flex-col items-center justify-center rounded-[8px] bg-[var(--color-surface-muted)] text-center text-[13px] text-[var(--color-ink-muted)]">
              <ClipboardList className="mb-2 h-6 w-6 text-[var(--color-ink-faint)]" />
              暂无待入库车架号
            </div>
          ) : (
            <div className="space-y-3">
              {lines.map((line) => (
                <div key={line.id} className="space-y-2">
                  <div className="flex items-start justify-between gap-3 border-b border-[var(--color-hairline)] pb-2">
                    <div className="min-w-0">
                      <h3 className="truncate text-[14px] font-semibold text-[var(--color-ink)]">
                        {line.vehicle_label}
                      </h3>
                      <p className="mt-0.5 text-[12px] text-[var(--color-ink-muted)]">
                        {line.color ?? "默认颜色"} · {line.frames.length} 台
                      </p>
                    </div>
                    <span className="pill pill-success shrink-0">{line.frames.length}</span>
                  </div>

                  <div className="space-y-1.5">
                    {line.frames.map((frame) => (
                      <div
                        key={frame.id}
                        className="flex min-h-10 items-center justify-between gap-2 rounded-[8px] bg-[var(--color-surface-muted)] px-3 py-2"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-mono text-[13px] text-[var(--color-ink)]">
                            {frame.value}
                          </p>
                          <p className="mt-0.5 text-[11px] text-[var(--color-ink-subtle)]">
                            {formatFrameSource(frame)}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeFrame(line.id, frame.id)}
                          className="btn-ghost h-8 w-8 shrink-0 p-0 text-[var(--color-danger)]"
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

      <footer className="fixed inset-x-0 bottom-0 z-20 border-t border-[var(--color-hairline)] bg-[var(--color-surface)]/94 px-4 pb-[calc(10px+env(safe-area-inset-bottom))] pt-3 backdrop-blur">
        <div className="mx-auto grid w-full max-w-[520px] grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => void submit("draft")}
            disabled={submittingMode !== null || totalFrames === 0}
            className="btn-outline h-12 text-[14px] disabled:cursor-not-allowed disabled:opacity-55"
          >
            {submittingMode === "draft" ? <Loader2 size={17} className="animate-spin" /> : <Save size={17} />}
            保存草稿
          </button>
          <button
            type="button"
            onClick={() => void submit("confirm")}
            disabled={submittingMode !== null || totalFrames === 0 || hasReviewItems}
            className="btn-ink h-12 text-[14px] disabled:cursor-not-allowed disabled:opacity-55"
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
    <div className="min-h-[100dvh] bg-[var(--color-canvas)]">
      <header className="sticky top-0 z-20 border-b border-[var(--color-hairline)] bg-[var(--color-canvas)]/92 px-4 pt-[calc(10px+env(safe-area-inset-top))] backdrop-blur">
        <div className="mx-auto flex h-12 w-full max-w-[520px] items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-[var(--color-ink)] text-[13px] font-semibold text-white">
                C
              </span>
              <div className="min-w-0">
                <p className="truncate text-[14px] font-semibold text-[var(--color-ink)]">
                  金车管移动端
                </p>
                <p className="truncate text-[11px] text-[var(--color-ink-muted)]">
                  {userName || "当前账号"}
                </p>
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="btn-ghost h-9 w-9 shrink-0 p-0"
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
