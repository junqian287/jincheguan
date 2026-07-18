import test from "node:test";
import assert from "node:assert/strict";

import { getActiveNavigationHref } from "./sidebarActivePath";

test("active navigation child prefers the longest matching nested route", () => {
  const stockChildren = ["/stock", "/stock/warehouses"];

  assert.equal(getActiveNavigationHref("/stock/warehouses", stockChildren), "/stock/warehouses");
});

test("active navigation child keeps prefix matching for deeper detail routes", () => {
  const inventoryChildren = ["/inventory/vehicles", "/inventory/accessories", "/inventory/batteries"];

  assert.equal(getActiveNavigationHref("/inventory/vehicles/abc", inventoryChildren), "/inventory/vehicles");
});

test("active navigation child ignores partial path segment matches", () => {
  const purchaseChildren = ["/stock-in", "/purchase-order"];

  assert.equal(getActiveNavigationHref("/stock-inbox", purchaseChildren), null);
});
