import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const publicAppDir = dirname(fileURLToPath(import.meta.url));
const sourceRoot = join(publicAppDir, "..", "..");
const thisFile = fileURLToPath(import.meta.url);

function readSourceFiles(directory: string): Array<{ path: string; source: string }> {
  const files: Array<{ path: string; source: string }> = [];

  for (const entry of readdirSync(directory)) {
    const fullPath = join(directory, entry);
    const stats = statSync(fullPath);

    if (stats.isDirectory()) {
      files.push(...readSourceFiles(fullPath));
      continue;
    }

    if (fullPath === thisFile) continue;
    if (!/\.(ts|tsx)$/.test(entry)) continue;

    files.push({ path: fullPath, source: readFileSync(fullPath, "utf8") });
  }

  return files;
}

test("public trial application route is removed", () => {
  assert.equal(existsSync(join(publicAppDir, "register", "page.tsx")), false);
});

test("public pricing route exists", () => {
  assert.equal(existsSync(join(publicAppDir, "pricing", "page.tsx")), true);
});

test("frontend source does not link visitors to removed public trial route", () => {
  for (const { source } of readSourceFiles(sourceRoot)) {
    assert.equal(source.includes("REGISTER_PATH"), false);
    assert.equal(source.includes("/register"), false);
  }
});

test("marketing consult controls route to pricing page", () => {
  const source = readFileSync(
    join(sourceRoot, "features", "marketing", "components", "AppleStyleLanding.tsx"),
    "utf8"
  );

  assert.equal(source.includes('const PRICING_PATH = "/pricing";'), true);
  assert.equal(source.includes("href={PRICING_PATH}"), true);
  assert.equal(source.includes("开始"), true);
  assert.equal(source.includes("微信联系开通"), false);
});

test("pricing page shows pending price and WeChat QR code", () => {
  const source = readFileSync(join(publicAppDir, "pricing", "page.tsx"), "utf8");

  assert.equal(source.includes("金车管开通价格"), true);
  assert.equal(source.includes("开通费用和账号配置，微信确认。"), true);
  assert.equal(source.includes("待定"), true);
  assert.equal(source.includes("¥1999"), false);
  assert.equal(source.includes("/ 年"), false);
  assert.equal(source.includes("包含基础经营系统"), false);
  assert.equal(source.includes("商品档案、整车与配件库存"), false);
  assert.equal(source.includes('src="/contact/wechat-friend-qr.png"'), true);
  assert.equal(source.includes("扫码开始"), true);
});

test("marketing navigation links to active homepage sections", () => {
  const source = readFileSync(
    join(sourceRoot, "features", "marketing", "components", "AppleStyleLanding.tsx"),
    "utf8"
  );

  assert.equal(source.includes('{ label: "产品功能", href: "#features" }'), true);
  assert.equal(source.includes('{ label: "解决方案", href: "#pain-points" }'), true);
  assert.equal(source.includes('{ label: "价格开通", href: PRICING_PATH }'), true);
  assert.equal(source.includes('{ label: "帮助中心", href: "#help-center" }'), true);
  assert.equal(source.includes('id="features"'), true);
  assert.equal(source.includes('id="pain-points"'), true);
  assert.equal(source.includes('id="help-center"'), true);
});
