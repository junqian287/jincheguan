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

test("app shell uses breadcrumb hierarchy without workspace tabs", () => {
  const source = readFileSync(appShellPath, "utf8");

  assert.match(source, /ROUTE_BREADCRUMBS/);
  assert.match(source, /getBreadcrumbItems\(pathname\)/);
  assert.match(source, /breadcrumbItems\.length > 0/);
  assert.match(source, /aria-label="当前位置"/);
  assert.match(source, /<ChevronRight size=\{15\}/);
  assert.doesNotMatch(source, /PageTabs/);
  assert.doesNotMatch(source, /workspaceTabs/);
  assert.doesNotMatch(source, /已打开页面/);
});

test("breadcrumb hierarchy covers representative business routes", () => {
  const source = readFileSync(appShellPath, "utf8");

  assert.match(source, /\{ path: "\/inventory\/vehicles", items: \[\{ label: "商品" \}, \{ label: "车型" \}\] \}/);
  assert.match(source, /\{ path: "\/stock", items: \[\{ label: "库存" \}, \{ label: "库存查看" \}\] \}/);
  assert.match(source, /\{ path: "\/purchase-order", items: \[\{ label: "采购" \}, \{ label: "采购下单" \}\] \}/);
  assert.match(source, /\{ path: "\/finance", items: \[\{ label: "财务" \}, \{ label: "经营收支" \}\] \}/);
  assert.match(source, /\{ path: "\/profit", items: \[\{ label: "财务" \}, \{ label: "利润" \}\] \}/);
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

test("profit navigation is nested under finance", () => {
  const navigationSource = readFileSync(navigationConfigPath, "utf8");
  const defaultNavStart = navigationSource.indexOf("export const DEFAULT_NAV_KEYS");
  const defaultNavEnd = navigationSource.indexOf("] as const;", defaultNavStart);
  const defaultNavBlock = navigationSource.slice(defaultNavStart, defaultNavEnd);

  assert.match(
    navigationSource,
    /export const FINANCE_GROUP = \{[\s\S]*\{ href: "\/profit", label: "利润", icon: TrendingUp \}/
  );
  assert.equal(defaultNavBlock.includes('"profit"'), false);
});

test("sidebar keeps flyout hover distinct from route selection", () => {
  const source = readFileSync(sidebarPath, "utf8");

  assert.match(source, /const flyoutRowClass/);
  assert.match(source, /const flyoutIconClass/);
  assert.match(
    source,
    /groupActive\s*\? activeRowClass\s*:\s*flyoutOpen\s*\? flyoutRowClass\s*:\s*inactiveRowClass/
  );
  assert.match(
    source,
    /groupActive\s*\? activeIconClass\s*:\s*flyoutOpen\s*\? flyoutIconClass\s*:\s*inactiveIconClass/
  );
  assert.doesNotMatch(source, /groupActive \|\| flyoutOpen \? activeRowClass/);
  assert.doesNotMatch(source, /groupActive \|\| flyoutOpen \? activeIconClass/);
});
