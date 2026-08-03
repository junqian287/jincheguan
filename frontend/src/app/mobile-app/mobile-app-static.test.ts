import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const routeDir = dirname(fileURLToPath(import.meta.url));

test("mobile app layout uses the dedicated shell behind auth gate", () => {
  const source = readFileSync(join(routeDir, "layout.tsx"), "utf8");

  assert.match(source, /getServerSessionUser/);
  assert.doesNotMatch(source, /redirect\(/);
  assert.match(source, /MobileAppShell/);
  assert.match(source, /AuthGate/);
  assert.doesNotMatch(source, /@\/shared\/layout/);
  assert.doesNotMatch(source, /<AppShell/);
  assert.doesNotMatch(source, /Sidebar/);
});

test("auth gate preserves the current mobile subroute for login redirect", () => {
  const source = readFileSync(join(routeDir, "../../shared/auth/AuthGate.tsx"), "utf8");

  assert.match(source, /window\.location\.pathname/);
  assert.match(source, /window\.location\.search/);
  assert.match(source, /encodeURIComponent\(nextPath\)/);
});

test("mobile app page renders the dedicated mobile client feature", () => {
  const source = readFileSync(join(routeDir, "page.tsx"), "utf8");

  assert.match(source, /MobileRootPage/);
  assert.doesNotMatch(source, /MobileStockInPage/);
  assert.doesNotMatch(source, /@\/shared\/layout/);
  assert.doesNotMatch(source, /<AppShell/);
});
