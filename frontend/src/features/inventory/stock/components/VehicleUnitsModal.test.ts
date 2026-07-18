import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const modalPath = join(
  process.cwd(),
  "src",
  "features",
  "inventory",
  "stock",
  "components",
  "VehicleUnitsModal.tsx"
);

test("vehicle units modal shows only per-vehicle-unit rows", () => {
  const source = readFileSync(modalPath, "utf8");

  assert.match(source, /已录入车架号明细/);
  assert.match(source, /车架号/);
  assert.match(source, /颜色/);
  assert.match(source, /入库单号/);
  assert.match(source, /供应商/);
  assert.match(source, /经办人/);
  assert.match(source, /仓库/);
  assert.match(source, /入库时间/);

  assert.doesNotMatch(source, /SummaryCard/);
  assert.doesNotMatch(source, /MiniSummary/);
  assert.doesNotMatch(source, /当前库存/);
  assert.doesNotMatch(source, /已录车架号/);
  assert.doesNotMatch(source, /未录车架号/);
  assert.doesNotMatch(source, /未录车架号的库存只计数/);
  assert.doesNotMatch(source, /批量调拨/);
  assert.doesNotMatch(source, /调拨已选/);
  assert.doesNotMatch(source, /库存盘点/);
  assert.doesNotMatch(source, /确认盘点/);
  assert.doesNotMatch(source, /useTransferVehicleUnits/);
  assert.doesNotMatch(source, /useStocktakeVehicleSku/);
});
