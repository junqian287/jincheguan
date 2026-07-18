import assert from "node:assert/strict";
import test from "node:test";
import {
  formatProcurementQuantity,
  getProductVariantLabel,
  requiresFrameTracking,
  resolveProcurementProductType,
} from "./product-presentation";

test("resolves legacy vehicle categories as whole vehicles", () => {
  assert.equal(resolveProcurementProductType({ vehicle_category: "三轮车" }), "整车");
  assert.equal(requiresFrameTracking({ vehicle_category: "两轮车" }), true);
  assert.equal(formatProcurementQuantity(2, { product_type: "整车" }), "2 台");
});

test("presents batteries and accessories as quantity-managed products", () => {
  assert.equal(requiresFrameTracking({ product_type: "电池" }), false);
  assert.equal(getProductVariantLabel({ product_type: "电池", battery_spec: "60V32Ah" }), "60V32Ah");
  assert.equal(
    getProductVariantLabel({ product_type: "配件", compatible_model: "先锋 Pro" }),
    "适配 先锋 Pro"
  );
  assert.equal(formatProcurementQuantity(7, { product_type: "配件" }), "7");
});
