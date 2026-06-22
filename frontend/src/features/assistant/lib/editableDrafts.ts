import type {
  AssistantStockInCandidate,
  AssistantDraftValidationError,
  AssistantDraftUpdatePayload,
  AssistantEditableDraft,
  AssistantStockInDraftRowPatch,
} from "@/features/assistant/types/assistant";

export interface AssistantStockInDraftRowForm {
  row_index: number;
  file_name: string;
  ocr_model_name: string;
  ocr_color: string;
  matched_model_name: string;
  matched_color: string;
  sku_id: string;
  status: string;
  frame_number: string;
  unit_cost: string;
  selected_vehicle_id: string;
  corrected_color: string;
  add_missing_color: boolean;
  candidates: AssistantStockInCandidate[];
}

export interface AssistantStockInDraftForm {
  supplier_name: string;
  warehouse_name: string;
  rows: AssistantStockInDraftRowForm[];
}

export type AssistantStockInDraftFilter = "issues" | "all" | "unit_cost" | "vehicle" | "frame";

export interface AssistantStockInDraftStats {
  totalRows: number;
  matchedRows: number;
  issueRows: number;
  readyRows: number;
  missingUnitCostRows: number;
  vehicleIssueRows: number;
  frameIssueRows: number;
  topLevelErrors: number;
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
      return {
        row_index: index,
        file_name: row.file_name,
        ocr_model_name: stringValue(submitRow.ocr_model_name ?? row.model_name),
        ocr_color: stringValue(submitRow.ocr_color ?? row.color),
        matched_model_name: stringValue(submitRow.matched_model_name ?? row.system_model_name),
        matched_color: stringValue(submitRow.matched_color ?? row.system_color),
        sku_id: stringValue(submitRow.sku_id ?? row.sku_id),
        status: stringValue(submitRow.status ?? row.status),
        frame_number: stringValue(row.frame_number ?? row.raw_frame_number),
        unit_cost: stringValue(submitRow.unit_cost ?? row.unit_cost ?? (row.sku_id ? 0 : null)),
        selected_vehicle_id: stringValue(submitRow.selected_vehicle_id ?? row.vehicle_id),
        corrected_color: stringValue(submitRow.corrected_color ?? submitRow.missing_color ?? row.color ?? row.system_color),
        add_missing_color: Boolean(submitRow.add_missing_color),
        candidates: row.candidates ?? [],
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
      frame_number: row.frame_number.trim() || null,
      unit_cost: numberOrNull(row.unit_cost),
      selected_vehicle_id: row.selected_vehicle_id.trim() || null,
      corrected_color: row.corrected_color.trim() || null,
      add_missing_color: row.add_missing_color,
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
      row.frame_number !== current.frame_number ||
      row.unit_cost !== current.unit_cost ||
      row.selected_vehicle_id !== current.selected_vehicle_id ||
      row.corrected_color !== current.corrected_color ||
      row.add_missing_color !== current.add_missing_color
    );
  });
}

export function stockInDraftErrorsForRow(draft: AssistantEditableDraft, rowIndex: number): string[] {
  return draft.validation_errors
    .filter((error) => error.row_index === rowIndex)
    .map((error) => error.message);
}

export function stockInDraftValidationErrorsForRow(
  draft: AssistantEditableDraft,
  rowIndex: number
): AssistantDraftValidationError[] {
  return draft.validation_errors.filter((error) => error.row_index === rowIndex);
}

export function stockInDraftTopLevelErrors(draft: AssistantEditableDraft): string[] {
  return draft.validation_errors
    .filter((error) => error.row_index === null)
    .map((error) => error.message);
}

export function buildStockInDraftStats(draft: AssistantEditableDraft): AssistantStockInDraftStats {
  const totalRows = draft.stock_in?.rows.length ?? 0;
  const matchedRows = draft.stock_in?.matched_count ?? 0;
  const issueRowIndexes = new Set<number>();
  const missingUnitCostRowIndexes = new Set<number>();
  const vehicleIssueRowIndexes = new Set<number>();
  const frameIssueRowIndexes = new Set<number>();
  let topLevelErrors = 0;

  for (const error of draft.validation_errors) {
    if (error.row_index === null) {
      topLevelErrors += 1;
      continue;
    }
    issueRowIndexes.add(error.row_index);
    if (error.field === "unit_cost") missingUnitCostRowIndexes.add(error.row_index);
    if (error.field === "rows") {
      vehicleIssueRowIndexes.add(error.row_index);
    }
    if (error.field === "frame_number") frameIssueRowIndexes.add(error.row_index);
  }

  return {
    totalRows,
    matchedRows,
    issueRows: issueRowIndexes.size,
    readyRows: Math.max(totalRows - issueRowIndexes.size, 0),
    missingUnitCostRows: missingUnitCostRowIndexes.size,
    vehicleIssueRows: vehicleIssueRowIndexes.size,
    frameIssueRows: frameIssueRowIndexes.size,
    topLevelErrors,
  };
}

export function filterStockInDraftRowIndexes(
  draft: AssistantEditableDraft,
  filter: AssistantStockInDraftFilter
): number[] {
  const rows = draft.stock_in?.rows ?? [];
  return rows
    .map((_, index) => index)
    .filter((index) => {
      if (filter === "all") return true;
      const errors = stockInDraftValidationErrorsForRow(draft, index);
      if (filter === "issues") return errors.length > 0;
      if (filter === "unit_cost") return errors.some((error) => error.field === "unit_cost");
      if (filter === "frame") return errors.some((error) => error.field === "frame_number");
      return errors.some((error) => error.field === "rows");
    });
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
