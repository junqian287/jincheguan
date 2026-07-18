import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app finance route uses the phone-first page", () => {
  const route = source("finance/records/page.tsx");

  assert.match(route, /MobileFinanceRecordsPage/);
  assert.doesNotMatch(route, /FinancePage/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile finance page uses real finance APIs with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileFinanceRecordsPage.tsx");

  assert.doesNotMatch(page, /fetchFinancialStats/);
  assert.match(page, /fetchFinancialMeta/);
  assert.match(page, /fetchFinancialRecords/);
  assert.match(page, /createFinancialRecord/);
  assert.match(page, /enabled:\s*canManageFinance/);
  assert.match(page, /related_order_type:\s*"无"/);
  assert.doesNotMatch(page, /function Metric\b/);
  assert.doesNotMatch(page, /FinancePage/);
});
