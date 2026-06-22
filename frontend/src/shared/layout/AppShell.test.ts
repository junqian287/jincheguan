import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const layoutDir = join(process.cwd(), "src", "shared", "layout");
const appShellPath = join(layoutDir, "AppShell.tsx");
const sidebarPath = join(layoutDir, "Sidebar.tsx");
const navigationConfigPath = join(layoutDir, "navigationConfig.ts");

test("app shell exposes assistant through top bar drawer, not floating entry", () => {
  const source = readFileSync(appShellPath, "utf8");

  assert.equal(source.includes("AssistantFloatingEntry"), false);
  assert.match(source, /assistantDrawerOpen/);
  assert.match(source, /function AssistantSideDrawer/);
  assert.match(source, /aria-label=\{assistantOpen \? "关闭 AI 助理" : "打开 AI 助理"\}/);
  assert.match(source, /<Sparkles size=\{20\} strokeWidth=\{1\.8\} \/>/);
  assert.match(source, /<AssistantSideDrawer/);
});

test("assistant is not rendered in left navigation", () => {
  const navigationSource = readFileSync(navigationConfigPath, "utf8");
  const sidebarSource = readFileSync(sidebarPath, "utf8");

  const defaultNavStart = navigationSource.indexOf("export const DEFAULT_NAV_KEYS");
  const defaultNavEnd = navigationSource.indexOf("] as const;", defaultNavStart);
  assert.notEqual(defaultNavStart, -1);
  assert.notEqual(defaultNavEnd, -1);

  const defaultNavBlock = navigationSource.slice(defaultNavStart, defaultNavEnd);
  assert.equal(defaultNavBlock.includes('"assistant"'), false);
  assert.equal(navigationSource.includes("assistant: { href: \"/assistant\""), false);
  assert.match(sidebarSource, /\.filter\(\(key\) => key !== "assistant"\)/);
  assert.equal(sidebarSource.includes('return ["assistant"'), false);
});
