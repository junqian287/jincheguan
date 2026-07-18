import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));
const source = (path: string) => readFileSync(join(appDir, path), "utf8");

test("mobile app assistant route uses the phone-first page", () => {
  const route = source("assistant/page.tsx");

  assert.match(route, /MobileAssistantPage/);
  assert.doesNotMatch(route, /@\/features\/assistant\/pages|AssistantPage from/);
  assert.doesNotMatch(route, /AppShell|Sidebar/);
});

test("mobile assistant page uses the real compact assistant panel", () => {
  const page = source("../../features/mobile-app/pages/MobileAssistantPage.tsx");

  assert.match(page, /AssistantPanel/);
  assert.match(page, /compact/);
  assert.doesNotMatch(page, /@\/features\/assistant\/pages|AssistantPage from|assistant\/runs/);
  assert.doesNotMatch(page, /<table|overflow-x-auto/);
});
