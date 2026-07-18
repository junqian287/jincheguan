import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app stock-in route reuses the phone stock-in workflow", () => {
  const route = source("purchase/stock-in/page.tsx");

  assert.match(route, /MobileStockInPage/);
  assert.doesNotMatch(route, /@\/features\/procurement\/stock-in/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile app shell gives stock-in its own fullscreen workflow chrome", () => {
  const shell = source("../../features/mobile-app/components/MobileAppShell.tsx");

  assert.match(shell, /FULLSCREEN_MOBILE_APP_PATHS/);
  assert.match(shell, /\/mobile-app\/purchase\/stock-in/);
  assert.match(shell, /pathname\.startsWith\(path\)/);
  assert.match(shell, /if \(fullscreen\)/);
});
