import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app finance accounts route uses the phone-first page", () => {
  const route = source("finance/accounts/page.tsx");

  assert.match(route, /MobileFinanceAccountsPage/);
  assert.doesNotMatch(route, /features\/finance\/pages|AccountsPage\s+from/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile finance accounts page uses real account hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileFinanceAccountsPage.tsx");
  const hook = source("../../features/finance/hooks/useAccounts.ts");

  assert.match(page, /useAccounts\(accountSearch,\s*canManageAccounts\)/);
  assert.doesNotMatch(page, /useAccountStats\(/);
  assert.match(page, /useAccountTransactions\(selectedAccount\?\.id,\s*canManageAccounts\)/);
  assert.match(page, /useCreateAccount\(\)/);
  assert.match(page, /useUpdateAccount\(\)/);
  assert.match(page, /useAdjustAccount\(\)/);
  assert.match(page, /hasPermission\(user,\s*"accounts\.manage"\)/);
  assert.match(hook, /useAccounts\(search\?:\s*string,\s*enabled = true\)/);
  assert.match(hook, /useAccountStats\(enabled = true\)/);
  assert.match(hook, /useAccountTransactions\(accountId\?:\s*string,\s*enabled = true\)/);
  assert.doesNotMatch(page, /function Metric\b/);
  assert.doesNotMatch(page, /features\/finance\/pages|PortalDropdown/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
