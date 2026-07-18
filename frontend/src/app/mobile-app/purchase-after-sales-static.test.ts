import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app purchase after-sales route uses the phone-first page", () => {
  const route = source("purchase/after-sales/page.tsx");

  assert.match(route, /MobilePurchaseAfterSalesPage/);
  assert.doesNotMatch(route, /PurchaseReturnPage|PurchaseExchangePage|PurchaseDocumentsPage/);
  assert.doesNotMatch(route, /PurchaseReturnOrderDialog|PurchaseExchangeOrderDialog/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile purchase after-sales page uses real purchase return and exchange hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobilePurchaseAfterSalesPage.tsx");
  const returnHooks = source("../../features/procurement/purchase-return/hooks/usePurchaseReturnOrders.ts");
  const exchangeHooks = source("../../features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders.ts");

  assert.match(page, /usePurchaseReturnOrders\(returnFilters,\s*canManagePurchase\)/);
  assert.doesNotMatch(page, /usePurchaseReturnStats\(/);
  assert.match(page, /usePurchaseReturnMeta\(canManagePurchase\)/);
  assert.match(page, /usePurchaseExchangeOrders\(exchangeFilters,\s*canManagePurchase\)/);
  assert.doesNotMatch(page, /usePurchaseExchangeStats\(/);
  assert.match(page, /usePurchaseExchangeMeta\(canManagePurchase\)/);
  assert.match(page, /hasPermission\(user,\s*"purchase\.manage"\)/);
  assert.doesNotMatch(page, /PurchaseReturnOrderDialog|PurchaseExchangeOrderDialog|PurchaseDocumentsPage/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
  assert.doesNotMatch(page, /function Metric\b/);

  assert.match(returnHooks, /usePurchaseReturnOrders\(filters: Partial<PurchaseReturnFilters>,\s*enabled = true\)/);
  assert.match(returnHooks, /usePurchaseReturnStats\(enabled = true\)/);
  assert.match(returnHooks, /usePurchaseReturnMeta\(enabled = true\)/);
  assert.match(returnHooks, /usePurchaseReturnOrder\(id: string \| null,\s*enabled = true\)/);
  assert.match(exchangeHooks, /usePurchaseExchangeOrders\(filters: Partial<PurchaseExchangeFilters>,\s*enabled = true\)/);
  assert.match(exchangeHooks, /usePurchaseExchangeStats\(enabled = true\)/);
  assert.match(exchangeHooks, /usePurchaseExchangeMeta\(enabled = true\)/);
  assert.match(exchangeHooks, /usePurchaseExchangeOrder\(id: string \| null,\s*enabled = true\)/);
});
