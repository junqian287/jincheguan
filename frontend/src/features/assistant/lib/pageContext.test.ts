import test from "node:test";
import assert from "node:assert/strict";
import {
  buildAssistantPageContext,
  inferResourceId,
  inferResourceType,
  isLikelyKnowledgeIdentifier,
  isLikelyResourceIdentifier,
  mergeAssistantPageContext,
  getAssistantPageContextOverride,
  setAssistantPageContextOverride,
  subscribeAssistantPageContextOverride,
} from "./pageContext";

test("inferResourceType maps business pages to executable assistant resource types", () => {
  assert.equal(inferResourceType("/reference/color-groups"), "color_group");
  assert.equal(inferResourceType("/stock/warehouses"), "warehouse");
  assert.equal(inferResourceType("/settings/warehouses"), "warehouse");
  assert.equal(inferResourceType("/settings/business"), "business_settings");
  assert.equal(inferResourceType("/system-users"), "admin_user");
  assert.equal(inferResourceType("/platform/companies"), "platform_company");
  assert.equal(inferResourceType("/audit-logs"), "audit_log");
  assert.equal(inferResourceType("/platform/audit"), "audit_log");
  assert.equal(inferResourceType("/assistant/knowledge"), "knowledge_article");
  assert.equal(inferResourceType("/settings/profile"), "profile");
  assert.equal(inferResourceType("/profile"), "profile");
  assert.equal(inferResourceType("/dashboard"), "dashboard");
  assert.equal(inferResourceType("/purchase-order"), "purchase_document");
  assert.equal(inferResourceType("/stock-out"), "stock_out_order");
});

test("buildAssistantPageContext preserves filters and extracts resource id", () => {
  const params = new URLSearchParams();
  params.append("warehouse_id", "550e8400-e29b-41d4-a716-446655440000");
  params.append("status", "启用");
  params.append("status", "停用");

  const context = buildAssistantPageContext("/stock/warehouses", params);

  assert.equal(context.current_path, "/stock/warehouses?warehouse_id=550e8400-e29b-41d4-a716-446655440000&status=%E5%90%AF%E7%94%A8&status=%E5%81%9C%E7%94%A8");
  assert.equal(context.resource_type, "warehouse");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440000");
  assert.deepEqual(context.filters, {
    warehouse_id: "550e8400-e29b-41d4-a716-446655440000",
    status: ["启用", "停用"],
  });
});

test("buildAssistantPageContext extracts product ids from filters", () => {
  const params = new URLSearchParams();
  params.set("product_id", "550e8400-e29b-41d4-a716-446655440002");

  const context = buildAssistantPageContext("/inventory/vehicles", params);

  assert.equal(context.resource_type, "product");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440002");
});

test("buildAssistantPageContext extracts business document ids from filters", () => {
  const purchaseParams = new URLSearchParams();
  purchaseParams.set("id", "550e8400-e29b-41d4-a716-446655440007");
  const purchaseContext = buildAssistantPageContext("/purchase-documents", purchaseParams);

  assert.equal(purchaseContext.resource_type, "purchase_document");
  assert.equal(purchaseContext.resource_id, "550e8400-e29b-41d4-a716-446655440007");

  const salesParams = new URLSearchParams();
  salesParams.set("order_no", "CK202605280001");
  const salesContext = buildAssistantPageContext("/sales-documents", salesParams);

  assert.equal(salesContext.resource_type, "sales_document");
  assert.equal(salesContext.resource_id, "CK202605280001");
});

test("buildAssistantPageContext extracts account ids from filters", () => {
  const params = new URLSearchParams();
  params.set("account_id", "550e8400-e29b-41d4-a716-446655440003");

  const context = buildAssistantPageContext("/accounts", params);

  assert.equal(context.resource_type, "account");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440003");
});

test("buildAssistantPageContext extracts color group ids from filters", () => {
  const params = new URLSearchParams();
  params.set("color_group_id", "550e8400-e29b-41d4-a716-446655440005");

  const context = buildAssistantPageContext("/reference/color-groups", params);

  assert.equal(context.resource_type, "color_group");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440005");
});

test("buildAssistantPageContext extracts admin user ids from filters", () => {
  const params = new URLSearchParams();
  params.set("user_id", "550e8400-e29b-41d4-a716-446655440004");

  const context = buildAssistantPageContext("/system-users", params);

  assert.equal(context.resource_type, "admin_user");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440004");
});

test("buildAssistantPageContext extracts platform company ids from filters", () => {
  const params = new URLSearchParams();
  params.set("platform_company_id", "550e8400-e29b-41d4-a716-446655440006");

  const context = buildAssistantPageContext("/platform/companies", params);

  assert.equal(context.resource_type, "platform_company");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440006");
});

test("buildAssistantPageContext extracts audit log ids from filters", () => {
  const params = new URLSearchParams();
  params.set("audit_log_id", "550e8400-e29b-41d4-a716-446655440008");

  const context = buildAssistantPageContext("/audit-logs", params);

  assert.equal(context.resource_type, "audit_log");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440008");
});

test("buildAssistantPageContext extracts knowledge article keys from filters", () => {
  const params = new URLSearchParams();
  params.set("knowledge_key", "交车SOP");

  const context = buildAssistantPageContext("/assistant/knowledge", params);

  assert.equal(context.resource_type, "knowledge_article");
  assert.equal(context.resource_id, "交车SOP");
});

test("buildAssistantPageContext extracts financial record ids from filters", () => {
  const params = new URLSearchParams();
  params.set("record_id", "550e8400-e29b-41d4-a716-446655440001");

  const context = buildAssistantPageContext("/finance", params);

  assert.equal(context.resource_type, "financial_record");
  assert.equal(context.resource_id, "550e8400-e29b-41d4-a716-446655440001");
});

test("buildAssistantPageContext extracts financial record numbers from path and filters", () => {
  assert.equal(inferResourceId("/finance/JY202605280001", {}), "JY202605280001");
  assert.equal(inferResourceId("/finance", { record_no: "JY202605280002" }), "JY202605280002");
});

test("mergeAssistantPageContext applies selected page object override", () => {
  const base = buildAssistantPageContext("/vehicle-status", new URLSearchParams());

  const context = mergeAssistantPageContext(base, {
    resource_type: "vehicle_unit",
    resource_id: "L6T00000000991003",
    filters: {
      frame_number: "L6T00000000991003",
      vehicle_name: "金戈150-409D5",
    },
  });

  assert.equal(context.current_path, "/vehicle-status");
  assert.equal(context.resource_type, "vehicle_unit");
  assert.equal(context.resource_id, "L6T00000000991003");
  assert.deepEqual(context.filters, {
    frame_number: "L6T00000000991003",
    vehicle_name: "金戈150-409D5",
  });
});

test("setAssistantPageContextOverride notifies subscribers and only latest cleanup clears", () => {
  const snapshots: Array<string | null> = [];
  const unsubscribe = subscribeAssistantPageContextOverride(() => {
    snapshots.push(getAssistantPageContextOverride()?.resource_id ?? null);
  });

  const cleanupFirst = setAssistantPageContextOverride({
    resource_type: "vehicle_unit",
    resource_id: "L6T00000000991003",
  });
  const cleanupSecond = setAssistantPageContextOverride({
    resource_type: "financial_record",
    resource_id: "JY202605280001",
  });

  cleanupFirst();
  assert.equal(getAssistantPageContextOverride()?.resource_id, "JY202605280001");

  cleanupSecond();
  assert.equal(getAssistantPageContextOverride(), null);
  assert.deepEqual(snapshots, ["L6T00000000991003", "JY202605280001", null]);

  unsubscribe();
});

test("inferResourceId accepts business numbers and frame-like ids but rejects route words", () => {
  assert.equal(inferResourceId("/purchase-order/CGXD202605280001", {}), "CGXD202605280001");
  assert.equal(inferResourceId("/vehicle-status/L6T00000000008811", {}), "L6T00000000008811");
  assert.equal(inferResourceId("/inspection", {}), null);
  assert.equal(isLikelyResourceIdentifier("counterparties"), false);
  assert.equal(isLikelyResourceIdentifier("AIADMINUSER"), false);
  assert.equal(isLikelyKnowledgeIdentifier("交车SOP"), true);
  assert.equal(isLikelyKnowledgeIdentifier("交车 SOP"), false);
});
