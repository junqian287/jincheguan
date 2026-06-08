import type {
  AssistantDraftUpdatePayload,
  AssistantEditableDraft,
  AssistantStockInDraftRowPatch,
} from "@/features/assistant/types/assistant";

export interface AssistantStockInDraftRowForm {
  row_index: number;
  file_name: string;
  model_name: string;
  brand: string;
  color: string;
  frame_number: string;
  vehicle_category: "两轮车" | "三轮车" | "";
  vehicle_type: "休闲" | "三开" | "半棚" | "全棚" | "";
  unit_cost: string;
}

export interface AssistantStockInDraftForm {
  supplier_name: string;
  warehouse_name: string;
  rows: AssistantStockInDraftRowForm[];
}

export function buildStockInDraftFormState(draft: AssistantEditableDraft): AssistantStockInDraftForm {
  const stockIn = draft.stock_in;
  const submitRows = Array.isArray(draft.submit_payload.rows)
    ? (draft.submit_payload.rows as Array<Record<string, unknown>>)
    : [];
  return {
    supplier_name: stringValue(stockIn?.draft_payload.supplier_name),
    warehouse_name: stringValue(stockIn?.draft_payload.warehouse_name),
    rows: (stockIn?.rows ?? []).map((row, index) => {
      const submitRow = submitRows[index] ?? {};
      const vehicleInput = isRecord(submitRow.vehicle_input) ? submitRow.vehicle_input : {};
      return {
        row_index: index,
        file_name: row.file_name,
        model_name: stringValue(row.model_name ?? row.system_model_name),
        brand: stringValue(vehicleInput.brand ?? row.brand ?? row.create_vehicle_prefill?.brand),
        color: stringValue(row.color ?? row.system_color),
        frame_number: stringValue(row.frame_number ?? row.raw_frame_number),
        vehicle_category: vehicleCategoryValue(
          vehicleInput.vehicle_category ?? row.vehicle_category ?? row.create_vehicle_prefill?.vehicle_category
        ),
        vehicle_type: vehicleTypeValue(vehicleInput.vehicle_type ?? row.create_vehicle_prefill?.vehicle_type),
        unit_cost: stringValue(submitRow.unit_cost ?? row.unit_cost),
      };
    }),
  };
}

export function buildStockInDraftUpdatePayload(
  draft: AssistantEditableDraft,
  form: AssistantStockInDraftForm
): AssistantDraftUpdatePayload {
  return {
    version: draft.version,
    supplier_name: form.supplier_name.trim() || null,
    warehouse_name: form.warehouse_name.trim() || null,
    rows: form.rows.map((row): AssistantStockInDraftRowPatch => ({
      row_index: row.row_index,
      model_name: row.model_name.trim() || null,
      brand: row.brand.trim() || null,
      color: row.color.trim() || null,
      frame_number: row.frame_number.trim() || null,
      vehicle_category: row.vehicle_category || null,
      vehicle_type: row.vehicle_type || null,
      unit_cost: numberOrNull(row.unit_cost),
    })),
  };
}

export function isStockInDraftFormDirty(
  draft: AssistantEditableDraft,
  form: AssistantStockInDraftForm
): boolean {
  const persisted = buildStockInDraftFormState(draft);
  if (persisted.supplier_name !== form.supplier_name) return true;
  if (persisted.warehouse_name !== form.warehouse_name) return true;
  if (persisted.rows.length !== form.rows.length) return true;
  return persisted.rows.some((row, index) => {
    const current = form.rows[index];
    return (
      row.model_name !== current.model_name ||
      row.brand !== current.brand ||
      row.color !== current.color ||
      row.frame_number !== current.frame_number ||
      row.vehicle_category !== current.vehicle_category ||
      row.vehicle_type !== current.vehicle_type ||
      row.unit_cost !== current.unit_cost
    );
  });
}

export function stockInDraftErrorsForRow(draft: AssistantEditableDraft, rowIndex: number): string[] {
  return draft.validation_errors
    .filter((error) => error.row_index === rowIndex)
    .map((error) => error.message);
}

function stringValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  return String(value);
}

function numberOrNull(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function vehicleCategoryValue(value: unknown): AssistantStockInDraftRowForm["vehicle_category"] {
  return value === "两轮车" || value === "三轮车" ? value : "";
}

function vehicleTypeValue(value: unknown): AssistantStockInDraftRowForm["vehicle_type"] {
  return value === "休闲" || value === "三开" || value === "半棚" || value === "全棚" ? value : "";
}
