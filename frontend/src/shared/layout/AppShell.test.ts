import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const layoutDir = join(process.cwd(), "src", "shared", "layout");
const appShellPath = join(layoutDir, "AppShell.tsx");
const pageTabsPath = join(layoutDir, "PageTabs.tsx");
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

test("app shell renders unlimited workspace page tabs in the content area beside sidebar", () => {
  const source = readFileSync(appShellPath, "utf8");
  const pageTabsSource = readFileSync(pageTabsPath, "utf8");

  assert.match(source, /<PageTabs/);
  assert.match(source, /usePageTabs/);
  assert.ok(source.indexOf("<PageTabs") > source.indexOf("<Sidebar"));
  assert.match(source, /<div className="relative flex min-w-0 flex-1 flex-col overflow-hidden">\s*<PageTabs/);
  assert.match(pageTabsSource, /aria-label="已打开页面"/);
  assert.match(pageTabsSource, /overflow-x-auto/);
  assert.equal(pageTabsSource.includes("slice(0,"), false);
});

test("order workspaces hide duplicated breadcrumbs while keeping standard page tab selection shape", () => {
  const source = readFileSync(appShellPath, "utf8");
  const pageTabsSource = readFileSync(pageTabsPath, "utf8");

  for (const path of [
    "/purchase-order",
    "/stock-in",
    "/purchase-return",
    "/purchase-exchange",
    "/stock-out",
    "/sales-return",
    "/sales-exchange",
    "/wholesale-out",
    "/wholesale-return",
    "/wholesale-exchange",
  ]) {
    assert.match(source, new RegExp(`"${path}"`));
  }

  assert.match(source, /const isOrderWorkspace = ORDER_WORKSPACE_PATHS\.some/);
  assert.match(source, /hideBreadcrumb=\{isOrderWorkspace\}/);
  assert.doesNotMatch(source, /compact=\{isOrderWorkspace\}/);
  assert.match(source, /breadcrumbItems\.length > 0/);

  assert.doesNotMatch(pageTabsSource, /compact\?: boolean/);
  assert.doesNotMatch(pageTabsSource, /compact = false/);
  assert.doesNotMatch(pageTabsSource, /compact \?/);
  assert.match(pageTabsSource, /className="z-20 flex h-11/);
  assert.match(pageTabsSource, /h-10 max-w-\[220px\].*rounded-t-md/);
});

test("app shell help button opens WeChat support dropdown", () => {
  const source = readFileSync(appShellPath, "utf8");

  assert.match(source, /helpMenuOpen/);
  assert.match(source, /aria-label="帮助与微信支持"/);
  assert.match(source, /aria-haspopup="dialog"/);
  assert.match(source, /src="\/contact\/wechat-friend-qr\.png"/);
  assert.match(source, /alt="云车管微信支持二维码"/);
  assert.match(source, /sizes="180px"\n\s+priority/);
  assert.equal(source.includes("扫码添加微信"), false);
  assert.equal(source.includes("开通、账套和使用问题都可以直接联系。"), false);
});

test("app shell uses service expiry wording and no trial banner", () => {
  const source = readFileSync(appShellPath, "utf8");

  assert.equal(source.includes("TrialBanner"), false);
  assert.equal(source.includes("免费试用"), false);
  assert.equal(source.includes("试用已结束"), false);
  assert.match(source, /服务已到期/);
  assert.match(source, /服务剩余/);
  assert.match(source, /service_expires_at/);
});

test("inventory navigation group uses concise product label", () => {
  const appShellSource = readFileSync(appShellPath, "utf8");
  const navigationSource = readFileSync(navigationConfigPath, "utf8");

  assert.match(navigationSource, /inventory: \{ href: "\/inventory", label: "商品"/);
  assert.match(navigationSource, /export const INVENTORY_GROUP = \{\n\s+key: "inventory",\n\s+label: "商品"/);
  assert.match(navigationSource, /\{ href: "\/inventory\/vehicles", label: "车型"/);
  assert.equal(navigationSource.includes('label: "商品信息"'), false);
  assert.equal(appShellSource.includes('{ label: "商品信息" }, { label: "整车" }'), false);
  assert.match(appShellSource, /\{ path: "\/inventory\/vehicles", items: \[\{ label: "商品" \}, \{ label: "车型" \}\] \}/);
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
