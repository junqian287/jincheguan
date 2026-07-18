import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app counterparties route uses the phone-first page", () => {
  const route = source("counterparties/page.tsx");

  assert.match(route, /MobileCounterpartiesPage/);
  assert.doesNotMatch(route, /features\/partners\/pages|CounterpartiesPage\s+from/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile counterparties page uses real partner hooks with permission-gated queries", () => {
  const page = source("../../features/mobile-app/pages/MobileCounterpartiesPage.tsx");
  const hook = source("../../features/partners/hooks/useCounterparties.ts");

  assert.match(page, /useCounterparties\(counterpartyFilters,\s*canManageCounterparties\)/);
  assert.match(page, /useCreateCounterparty\(\)/);
  assert.match(page, /useUpdateCounterparty\(\)/);
  assert.match(page, /hasPermission\(user,\s*"counterparties\.manage"\)/);
  assert.match(hook, /useCounterparties\(filters:\s*Partial<CounterpartyFilters>,\s*enabled = true\)/);
  assert.doesNotMatch(page, /features\/partners\/pages|PortalDropdown/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
