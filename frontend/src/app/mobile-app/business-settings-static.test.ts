import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app settings route uses the phone-first business settings page", () => {
  const route = source("settings/page.tsx");

  assert.match(route, /MobileBusinessSettingsPage/);
  assert.doesNotMatch(route, /@\/features\/admin\/pages|BusinessSettingsPage from/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile business settings page uses real settings hooks with permission-gated query", () => {
  const page = source("../../features/mobile-app/pages/MobileBusinessSettingsPage.tsx");

  assert.match(page, /useCompanySettings\(canManageSettings\)/);
  assert.match(page, /useUpdateCompanySettings/);
  assert.match(page, /hasPermission\(user,\s*"business_settings\.manage"\)/);
  assert.match(page, /finance_income_categories/);
  assert.match(page, /finance_expense_categories/);
  assert.match(page, /finance_payment_methods/);
  assert.doesNotMatch(page, /@\/features\/admin\/pages|BusinessSettingsPage from/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
