import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app wholesale route uses the phone-first page", () => {
  const route = source("sales/wholesale/page.tsx");

  assert.match(route, /MobileWholesalePage/);
  assert.doesNotMatch(route, /StockOutPageContent|SalesReturnPageContent|SalesExchangePageContent/);
  assert.doesNotMatch(route, /WholesaleOutPage|WholesaleDocumentsPage|StockOutOrderDialog|SalesReturnOrderDialog|SalesExchangeOrderDialog/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile wholesale page uses real wholesale hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileWholesalePage.tsx");
  const stockOutHooks = source("../../features/sales/stock-out/hooks/useStockOutOrders.ts");

  assert.match(page, /const BUSINESS_TYPE = "批发" as const/);
  assert.match(page, /useStockOutOrders\(stockOutFilters,\s*canManageSales\)/);
  assert.doesNotMatch(page, /useStockOutStats\(/);
  assert.match(page, /useStockOutMeta\(BUSINESS_TYPE,\s*canManageSales\)/);
  assert.match(page, /useSalesReturnOrders\(returnFilters,\s*BUSINESS_TYPE,\s*canManageSales\)/);
  assert.match(page, /useSalesExchangeOrders\(exchangeFilters,\s*BUSINESS_TYPE,\s*canManageSales\)/);
  assert.doesNotMatch(page, /useSalesReturnStats\(/);
  assert.doesNotMatch(page, /useSalesExchangeStats\(/);
  assert.match(page, /hasPermission\(user,\s*"sales\.manage"\)/);
  assert.doesNotMatch(page, /StockOutOrderDialog|SalesReturnOrderDialog|SalesExchangeOrderDialog/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
  assert.doesNotMatch(page, /function Metric\b/);

  assert.match(stockOutHooks, /useStockOutOrders\(filters: Partial<StockOutFilters>,\s*enabled = true\)/);
  assert.match(stockOutHooks, /useStockOutStats\(businessType\?: SalesBusinessType,\s*enabled = true\)/);
  assert.match(stockOutHooks, /useStockOutMeta\(businessType\?: SalesBusinessType,\s*enabled = true\)/);
  assert.match(stockOutHooks, /useStockOutOrder\(id: string \| null,\s*enabled = true\)/);
});
