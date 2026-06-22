import test from "node:test";
import assert from "node:assert/strict";
import type { AssistantEditableDraft } from "../types/assistant";
import {
  buildStockInDraftStats,
  buildStockInDraftFormState,
  buildStockInDraftUpdatePayload,
  filterStockInDraftRowIndexes,
  isStockInDraftFormDirty,
  stockInDraftErrorsForRow,
} from "./editableDrafts";

const draft: AssistantEditableDraft = {
  draft_id: "conversation-1",
  action_id: "conversation-1",
  action_type: "stock_in_auto",
  company_id: "company-1",
  owner_user_id: "company-1",
  created_by_user_id: "user-1",
  status: "waiting_for_confirmation",
  version: "3",
  editable_fields: [],
  validation_errors: [{ field: "unit_cost", message: "第 1 行请填写进价", row_index: 0 }],
  display_summary: "入库草稿：待确认",
  submit_payload: {
    rows: [
      {
        ocr_model_name: "开拓者2-110-40505标准版",
        ocr_color: "冰川蓝",
        matched_model_name: null,
        matched_color: null,
        sku_id: null,
        status: "vehicle_not_found",
        unit_cost: "2600",
      },
    ],
  },
  unsupported_reason: null,
  stock_in: {
    message: "已识别 1 张图片",
    matched_count: 0,
    issue_count: 1,
    can_create_draft: false,
    can_confirm: false,
    draft_payload: {
      supplier_name: "测试供应商",
      warehouse_name: "主仓库",
      items: [],
    },
    rows: [
      {
        file_name: "label.jpg",
        status: "vehicle_not_found",
        raw_frame_number: "LBUDWDT01T8945814",
        frame_number: "LBUDWDT01T8945814",
        model_name: "开拓者2-110-40505标准版",
        color: "冰川蓝",
        label_date: null,
        confidence: 86,
        vehicle_id: null,
        sku_id: null,
        brand: null,
        vehicle_category: null,
        system_model_name: null,
        system_color: null,
        unit_cost: null,
        duplicate_order_no: null,
        warnings: ["系统中没有匹配车型"],
        candidates: [],
        create_vehicle_prefill: {
          brand: "金彭",
          model_name: "开拓者2-110-40505标准版",
          color: "冰川蓝",
          product_type: "整车",
          vehicle_category: "三轮车",
          vehicle_type: "三开",
          cost_price: null,
        },
      },
    ],
  },
};

test("buildStockInDraftUpdatePayload sends only stock-in editable fields with draft version", () => {
  const form = buildStockInDraftFormState(draft);
  form.rows[0].frame_number = "LBUDWDT01T8945815";
  form.rows[0].unit_cost = "2650";

  const payload = buildStockInDraftUpdatePayload(draft, form);

  assert.equal(payload.version, "3");
  assert.equal(payload.supplier_name, "测试供应商");
  assert.equal(payload.rows?.[0].frame_number, "LBUDWDT01T8945815");
  assert.equal(payload.rows?.[0].unit_cost, 2650);
  assert.equal("model_name" in (payload.rows?.[0] ?? {}), false);
  assert.equal("brand" in (payload.rows?.[0] ?? {}), false);
  assert.equal("color" in (payload.rows?.[0] ?? {}), false);
  assert.equal("vehicle_category" in (payload.rows?.[0] ?? {}), false);
  assert.equal("vehicle_type" in (payload.rows?.[0] ?? {}), false);
});

test("buildStockInDraftFormState defaults matched row unit cost to zero", () => {
  const matchedDraft: AssistantEditableDraft = {
    ...draft,
    validation_errors: [],
    submit_payload: {
      rows: [
        {
          sku_id: "sku-1",
          status: "matched",
          unit_cost: null,
        },
      ],
    },
    stock_in: {
      ...draft.stock_in!,
      matched_count: 1,
      issue_count: 0,
      can_create_draft: true,
      can_confirm: true,
      rows: [
        {
          ...draft.stock_in!.rows[0],
          status: "matched",
          vehicle_id: "vehicle-1",
          sku_id: "sku-1",
          system_model_name: "开拓者2-110-405D5标准版",
          system_color: "冰川蓝",
          unit_cost: null,
          warnings: [],
        },
      ],
    },
  };

  const form = buildStockInDraftFormState(matchedDraft);

  assert.equal(form.rows[0].unit_cost, "0");
});

test("stockInDraftErrorsForRow returns row-level validation messages", () => {
  assert.deepEqual(stockInDraftErrorsForRow(draft, 0), ["第 1 行请填写进价"]);
  assert.deepEqual(stockInDraftErrorsForRow(draft, 1), []);
});

test("isStockInDraftFormDirty detects unsaved stock-in draft edits", () => {
  const form = buildStockInDraftFormState(draft);
  assert.equal(isStockInDraftFormDirty(draft, form), false);

  form.rows[0].unit_cost = "2650";
  assert.equal(isStockInDraftFormDirty(draft, form), true);
});

test("buildStockInDraftStats counts stock-in draft issue groups", () => {
  const stats = buildStockInDraftStats(draft);

  assert.equal(stats.totalRows, 1);
  assert.equal(stats.issueRows, 1);
  assert.equal(stats.missingUnitCostRows, 1);
  assert.equal(stats.readyRows, 0);
});

test("filterStockInDraftRowIndexes filters stock-in draft rows by issue type", () => {
  assert.deepEqual(filterStockInDraftRowIndexes(draft, "issues"), [0]);
  assert.deepEqual(filterStockInDraftRowIndexes(draft, "unit_cost"), [0]);
  assert.deepEqual(filterStockInDraftRowIndexes(draft, "frame"), []);
  assert.deepEqual(filterStockInDraftRowIndexes(draft, "vehicle"), []);
  assert.deepEqual(filterStockInDraftRowIndexes(draft, "all"), [0]);
});
