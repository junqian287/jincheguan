import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("./document-output.ts", import.meta.url), "utf8");

test("purchase documents export generic product fields", () => {
  const section = source.slice(
    source.indexOf("export function exportPurchaseOrderDetailCsv"),
    source.indexOf("export function exportStockInOrderDetailCsv")
  );

  assert.match(section, /商品类型/);
  assert.match(section, /规格\/款式/);
  assert.match(section, /getProductVariantLabel/);
});

test("stock-in documents distinguish frame tracking from quantity management", () => {
  const section = source.slice(
    source.indexOf("export function exportStockInOrderDetailCsv"),
    source.indexOf("export function exportStockOutOrderDetailCsv")
  );

  assert.match(section, /追踪信息/);
  assert.match(section, /requires_frame_tracking/);
  assert.match(section, /按数量管理/);
});
