import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app sales after-sales route uses the phone-first page", () => {
  const route = source("sales/after-sales/page.tsx");

  assert.match(route, /MobileSalesAfterSalesPage/);
  assert.doesNotMatch(route, /SalesReturnPageContent|SalesExchangePageContent|SalesDocumentsPage/);
  assert.doesNotMatch(route, /SalesReturnOrderDialog|SalesExchangeOrderDialog/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile sales after-sales page uses real sales return and exchange hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileSalesAfterSalesPage.tsx");
  const returnHooks = source("../../features/sales/sales-return/hooks/useSalesReturnOrders.ts");
  const exchangeHooks = source("../../features/sales/sales-exchange/hooks/useSalesExchangeOrders.ts");

  assert.match(page, /const BUSINESS_TYPE = "零售" as const/);
  assert.match(page, /useSalesReturnOrders\(returnFilters,\s*BUSINESS_TYPE,\s*canManageSales\)/);
  assert.doesNotMatch(page, /useSalesReturnStats\(/);
  assert.match(page, /useSalesReturnMeta\(BUSINESS_TYPE,\s*canManageSales\)/);
  assert.match(page, /useSalesExchangeOrders\(exchangeFilters,\s*BUSINESS_TYPE,\s*canManageSales\)/);
  assert.doesNotMatch(page, /useSalesExchangeStats\(/);
  assert.match(page, /useSalesExchangeMeta\(BUSINESS_TYPE,\s*canManageSales\)/);
  assert.match(page, /hasPermission\(user,\s*"sales\.manage"\)/);
  assert.doesNotMatch(page, /SalesReturnOrderDialog|SalesExchangeOrderDialog|SalesDocumentsPage/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
  assert.doesNotMatch(page, /function Metric\b/);

  assert.match(returnHooks, /businessType\?: SalesBusinessType,\s*enabled = true/);
  assert.match(returnHooks, /useSalesReturnStats\(businessType\?: SalesBusinessType,\s*enabled = true\)/);
  assert.match(returnHooks, /useSalesReturnMeta\(businessType\?: SalesBusinessType,\s*enabled = true\)/);
  assert.match(returnHooks, /useSalesReturnOrder\(id: string \| null,\s*enabled = true\)/);
  assert.match(exchangeHooks, /businessType\?: SalesBusinessType,\s*enabled = true/);
  assert.match(exchangeHooks, /useSalesExchangeStats\(businessType\?: SalesBusinessType,\s*enabled = true\)/);
  assert.match(exchangeHooks, /useSalesExchangeMeta\(businessType\?: SalesBusinessType,\s*enabled = true\)/);
  assert.match(exchangeHooks, /useSalesExchangeOrder\(id: string \| null,\s*enabled = true\)/);
});
