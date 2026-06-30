import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const sourcePath = join(
  process.cwd(),
  "src",
  "features",
  "mobile",
  "stock-in",
  "pages",
  "MobileStockInPage.tsx"
);

test("mobile stock-in loads vehicles and SKU colors through lazy stock-in option endpoints", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /fetchStockInVehicleOptions/);
  assert.match(source, /fetchStockInProductOptions/);
  assert.match(source, /STOCK_IN_VEHICLE_OPTIONS_KEY/);
  assert.match(source, /STOCK_IN_PRODUCT_OPTIONS_KEY/);
  assert.equal(source.includes("meta?.product_options"), false);
});

test("mobile stock-in recognizes label photos before product selection", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /recognizeMobileLabelFromImage/);
  assert.match(source, /createMobileLabelProduct/);
  assert.match(source, /handleLabelFiles/);
  assert.doesNotMatch(source, /disabled=\{!activeProduct \|\| recognizing\}/);
});
