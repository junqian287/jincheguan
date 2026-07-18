import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app purchase orders route uses the phone-first page", () => {
  const route = source("purchase/orders/page.tsx");

  assert.match(route, /MobilePurchaseOrdersPage/);
  assert.doesNotMatch(route, /PurchaseOrderPage|PurchaseDocumentsPage|PurchaseOrderDialog/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile purchase orders page uses real purchase order hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobilePurchaseOrdersPage.tsx");
  const hooks = source("../../features/procurement/purchase-order/hooks/usePurchaseOrders.ts");

  assert.match(page, /usePurchaseOrders\(filters,\s*canManagePurchase\)/);
  assert.doesNotMatch(page, /usePurchaseOrderStats\(/);
  assert.match(page, /usePurchaseOrderMeta\(canManagePurchase\)/);
  assert.match(page, /useCreatePurchaseOrderDraft/);
  assert.match(page, /useConfirmNewPurchaseOrder/);
  assert.match(page, /hasPermission\(user,\s*"purchase\.manage"\)/);
  assert.match(page, /product_options/);
  assert.doesNotMatch(page, /PurchaseOrderDialog|PurchaseDocumentsPage/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
  assert.doesNotMatch(page, /function Metric\b/);

  assert.match(hooks, /usePurchaseOrders\(filters: Partial<PurchaseOrderFilters>,\s*enabled = true\)/);
  assert.match(hooks, /usePurchaseOrderStats\(enabled = true\)/);
  assert.match(hooks, /usePurchaseOrderMeta\(enabled = true\)/);
  assert.match(hooks, /usePurchaseOrder\(id: string \| null,\s*enabled = true\)/);
});
