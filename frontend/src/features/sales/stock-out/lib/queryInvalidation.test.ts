import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  getStockOutInvalidationKeys,
  STOCK_OUT_FRAME_OPTIONS_KEY,
  STOCK_OUT_ORDERS_KEY,
  STOCK_OUT_PRODUCT_OPTIONS_KEY,
  STOCK_OUT_VEHICLE_OPTIONS_KEY,
} from "./queryInvalidation";

function keyNames(scope: "draft" | "confirmed") {
  return getStockOutInvalidationKeys(scope).map((key) => String(key[0]));
}

describe("getStockOutInvalidationKeys", () => {
  it("keeps draft invalidation away from inventory-heavy option caches", () => {
    const keys = keyNames("draft");

    assert.ok(keys.includes(STOCK_OUT_ORDERS_KEY));
    assert.ok(!keys.includes(STOCK_OUT_VEHICLE_OPTIONS_KEY));
    assert.ok(!keys.includes(STOCK_OUT_PRODUCT_OPTIONS_KEY));
    assert.ok(!keys.includes(STOCK_OUT_FRAME_OPTIONS_KEY));
    assert.ok(!keys.includes("vehicles"));
    assert.ok(!keys.includes("stockStats"));
  });

  it("refreshes inventory-affecting caches after confirmed stock-out", () => {
    const keys = keyNames("confirmed");

    assert.ok(keys.includes(STOCK_OUT_VEHICLE_OPTIONS_KEY));
    assert.ok(keys.includes(STOCK_OUT_PRODUCT_OPTIONS_KEY));
    assert.ok(keys.includes(STOCK_OUT_FRAME_OPTIONS_KEY));
    assert.ok(keys.includes("vehicles"));
    assert.ok(keys.includes("stockStats"));
  });
});
