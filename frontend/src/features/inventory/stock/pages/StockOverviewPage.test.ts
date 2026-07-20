import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { getStockCostTotal, type Vehicle } from "../../../catalog/inventory/types/vehicle";

const sourceRoot = join(process.cwd(), "src");

const inventorySurfaceFiles = [
  "features/inventory/stock/pages/StockOverviewPage.tsx",
  "features/mobile-app/pages/MobileStockPage.tsx",
  "features/mobile-app/components/MobileVehicleCard.tsx",
  "features/mobile-app/components/MobileVehicleDetailSheet.tsx",
  "features/catalog/inventory/types/vehicle.ts",
  "features/catalog/inventory/api/vehicles.ts",
] as const;

test("inventory surfaces do not expose derived stock statuses", () => {
  const removedPatterns = [
    "库存状态",
    "stock_status",
    "STOCK_STATUSES",
    "getStockStatusLabel",
  ] as const;

  for (const relativePath of inventorySurfaceFiles) {
    const source = readFileSync(join(sourceRoot, relativePath), "utf8");

    for (const pattern of removedPatterns) {
      assert.equal(
        source.includes(pattern),
        false,
        `${relativePath} still contains removed inventory status code: ${pattern}`
      );
    }
  }
});

test("inventory surfaces keep actual stock quantities", () => {
  const desktop = readFileSync(join(sourceRoot, inventorySurfaceFiles[0]), "utf8");
  const mobileCard = readFileSync(join(sourceRoot, inventorySurfaceFiles[2]), "utf8");

  assert.match(desktop, /当前库存/);
  assert.match(mobileCard, /当前库存/);
});

test("inventory list shows the permission-gated purchase-price total for current stock", () => {
  const desktop = readFileSync(join(sourceRoot, inventorySurfaceFiles[0]), "utf8");
  const mobileCard = readFileSync(join(sourceRoot, inventorySurfaceFiles[2]), "utf8");
  const vehicle = {
    cost_price: "2800.50",
    sale_price: "3499.50",
    skus: [{ stock: 2 }, { stock: 1 }],
  } as Vehicle;

  assert.match(desktop, /库存进价总额/);
  assert.match(desktop, /hasPermission\(user, "cost\.view"\)/);
  assert.match(mobileCard, /库存进价总额/);
  assert.doesNotMatch(desktop, /库存售价总额/);
  assert.equal(getStockCostTotal(vehicle), 8401.5);
});
