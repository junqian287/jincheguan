import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";

const sourceRoot = join(process.cwd(), "src");

test("battery catalog uses a user-entered name without product status controls", () => {
  const drawer = readFileSync(
    join(sourceRoot, "features/catalog/inventory/components/VehicleDrawer.tsx"),
    "utf8"
  );
  const page = readFileSync(
    join(sourceRoot, "features/catalog/inventory/components/ProductManagementPage.tsx"),
    "utf8"
  );
  const filterBar = readFileSync(
    join(sourceRoot, "features/catalog/inventory/components/FilterBar.tsx"),
    "utf8"
  );

  assert.match(drawer, /isBatteryProduct \? "电池名称"/);
  assert.match(drawer, /例如：4812金彭专用/);
  assert.doesNotMatch(drawer, /name="status"/);
  assert.doesNotMatch(page, /hideStatusFilter/);
  assert.doesNotMatch(filterBar, /商品状态/);
});

test("stock overview exposes per-warehouse quantities", () => {
  const stockPage = readFileSync(
    join(sourceRoot, "features/inventory/stock/pages/StockOverviewPage.tsx"),
    "utf8"
  );

  assert.match(stockPage, />仓库库存</);
  assert.match(stockPage, /vehicle\.warehouse_stocks/);
  assert.match(stockPage, /stock\.warehouse_name/);
  assert.match(stockPage, /stock\.quantity/);
});

test("stock-out picker shows the battery name and brand without vehicle-brand matching", () => {
  const stockOutDialog = readFileSync(
    join(sourceRoot, "features/sales/stock-out/components/StockOutOrderDialog.tsx"),
    "utf8"
  );

  assert.match(stockOutDialog, /\{item\.label\}/);
  assert.match(stockOutDialog, /\{item\.brand\} · \{item\.vehicle_category\}/);
  assert.doesNotMatch(stockOutDialog, /compatible_battery_brand|preferred_battery_brand/);
});
