import test from "node:test";
import assert from "node:assert/strict";
import type { AssistantEditableDraft } from "../types/assistant";
import {
  buildStockInDraftFormState,
  buildStockInDraftUpdatePayload,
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
        unit_cost: "2600",
        vehicle_input: {
          brand: "金彭",
          vehicle_category: "三轮车",
          vehicle_type: "三开",
        },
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

test("buildStockInDraftUpdatePayload sends edited stock-in fields with draft version", () => {
  const form = buildStockInDraftFormState(draft);
  form.rows[0].model_name = "开拓者2-110-405D5标准版";
  form.rows[0].unit_cost = "2650";

  const payload = buildStockInDraftUpdatePayload(draft, form);

  assert.equal(payload.version, "3");
  assert.equal(payload.supplier_name, "测试供应商");
  assert.equal(payload.rows?.[0].model_name, "开拓者2-110-405D5标准版");
  assert.equal(payload.rows?.[0].brand, "金彭");
  assert.equal(payload.rows?.[0].unit_cost, 2650);
});

test("stockInDraftErrorsForRow returns row-level validation messages", () => {
  assert.deepEqual(stockInDraftErrorsForRow(draft, 0), ["第 1 行请填写进价"]);
  assert.deepEqual(stockInDraftErrorsForRow(draft, 1), []);
});

test("isStockInDraftFormDirty detects unsaved stock-in draft edits", () => {
  const form = buildStockInDraftFormState(draft);
  assert.equal(isStockInDraftFormDirty(draft, form), false);

  form.rows[0].model_name = "开拓者2-110-405D5标准版";
  assert.equal(isStockInDraftFormDirty(draft, form), true);
});
