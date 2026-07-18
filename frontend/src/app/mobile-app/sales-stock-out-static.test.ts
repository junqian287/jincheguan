import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app sales stock-out route uses the phone-first page", () => {
  const route = source("sales/stock-out/page.tsx");

  assert.match(route, /MobileSalesStockOutPage/);
  assert.doesNotMatch(route, /StockOutPageContent|StockOutOrderDialog/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile sales stock-out page uses real sales APIs and frame-aware payloads", () => {
  const page = source("../../features/mobile-app/pages/MobileSalesStockOutPage.tsx");

  assert.match(page, /confirmNewStockOutOrder/);
  assert.match(page, /fetchStockOutFrameOptions/);
  assert.match(page, /fetchStockOutProductOptions/);
  assert.match(page, /fetchStockOutVehicleOptions/);
  assert.match(page, /plate_handling_type/);
  assert.match(page, /vehicle_unit_inputs/);
  assert.match(page, /outbound_type:\s*"零售"/);
  assert.doesNotMatch(page, /StockOutOrderDialog/);
});
