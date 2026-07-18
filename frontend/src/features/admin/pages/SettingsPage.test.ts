import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

const settingsPagePath = join(process.cwd(), "src", "features", "admin", "pages", "SettingsPage.tsx");
const sidebarPath = join(process.cwd(), "src", "shared", "layout", "Sidebar.tsx");
const sharedLayoutIndexPath = join(process.cwd(), "src", "shared", "layout", "index.ts");
const navigationOrderDialogPath = join(process.cwd(), "src", "shared", "layout", "NavigationOrderDialog.tsx");
const navigationHookPath = join(process.cwd(), "src", "shared", "layout", "hooks", "useNavigation.ts");
const navigationApiPath = join(process.cwd(), "src", "shared", "layout", "api", "navigation.ts");
const navigationTypePath = join(process.cwd(), "src", "shared", "layout", "types", "navigation.ts");

test("general settings no longer exposes navigation order editing", () => {
  const source = readFileSync(settingsPagePath, "utf8");

  assert.equal(source.includes("导航栏顺序"), false);
  assert.equal(source.includes("保存顺序"), false);
  assert.equal(source.includes("当前第"), false);
  assert.equal(source.includes("OrderMoveButton"), false);
  assert.equal(source.includes("useUpdateNavigationItems"), false);
  assert.equal(source.includes("useNavigationItems"), false);
});

test("general settings exposes stock-out plate handling toggle", () => {
  const source = readFileSync(settingsPagePath, "utf8");

  assert.match(source, /useStockOutPlateHandlingPreference/);
  assert.match(source, /销售出库上牌方式/);
  assert.match(source, /显示代办 \/ 自办选择/);
  assert.match(source, /type="checkbox"/);
});

test("sidebar uses fixed default navigation order", () => {
  const source = readFileSync(sidebarPath, "utf8");

  assert.equal(source.includes("useNavigationItems"), false);
  assert.match(source, /const orderedKeys: string\[\] = \[\.\.\.DEFAULT_NAV_KEYS\]/);
});

test("navigation order editor code is removed from shared layout exports", () => {
  const sharedLayoutIndex = readFileSync(sharedLayoutIndexPath, "utf8");

  assert.equal(sharedLayoutIndex.includes("NavigationOrderDialog"), false);
  assert.equal(existsSync(navigationOrderDialogPath), false);
  assert.equal(existsSync(navigationHookPath), false);
  assert.equal(existsSync(navigationApiPath), false);
  assert.equal(existsSync(navigationTypePath), false);
});
