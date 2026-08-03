import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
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

test("public Android download route and signed APK exist", () => {
  const downloadPagePath = join(publicAppDir, "download", "page.tsx");
  const latestRoutePath = join(sourceRoot, "app", "downloads", "android", "latest", "route.ts");
  const apkPath = join(sourceRoot, "..", "public", "downloads", "yuncheguan-android-v1.0.0.apk");
  const qrPath = join(sourceRoot, "..", "public", "downloads", "yuncheguan-download-page-qr.png");

  assert.equal(existsSync(downloadPagePath), true);
  assert.equal(existsSync(latestRoutePath), true);
  assert.equal(existsSync(apkPath), true);
  assert.equal(existsSync(qrPath), true);

  const digest = createHash("sha256").update(readFileSync(apkPath)).digest("hex");
  assert.equal(digest, "87d367e13bacc588c19315e9aaa5934722fd608377cd82eb6653cb2e4434bda6");
});

test("download page exposes install guidance, multi-platform entries, and stable APK endpoint", () => {
  const source = readFileSync(join(publicAppDir, "download", "page.tsx"), "utf8");

  assert.equal(source.includes("下载 Android 安装包"), true);
  assert.equal(source.includes("四步完成安装"), true);
  assert.equal(source.includes("与现有应用签名不一致"), true);
  assert.equal(source.includes("解析软件包错误"), true);
  assert.equal(source.includes("允许安装未知应用"), true);
  assert.equal(source.includes("全平台入口"), true);
  assert.equal(source.includes('name: "iOS"'), true);
  assert.equal(source.includes('name: "HarmonyOS"'), true);
  assert.equal(source.includes('name: "Windows"'), true);
  assert.equal(source.includes('name: "macOS"'), true);
  assert.equal(source.includes('name: "Web 管理端"'), true);
  assert.equal(source.includes('status: "筹备中"'), true);
  assert.equal(source.includes('status: "规划中"'), true);
  assert.equal(source.includes("ANDROID_RELEASE.downloadPath"), true);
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

  assert.equal(source.includes("云车管开通价格"), true);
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
  assert.equal(source.includes('{ label: "下载 App", href: DOWNLOAD_PATH }'), true);
  assert.equal(source.includes('{ label: "价格开通", href: PRICING_PATH }'), true);
  assert.equal(source.includes('{ label: "帮助中心", href: "#help-center" }'), true);
  assert.equal(source.includes('id="features"'), true);
  assert.equal(source.includes('id="pain-points"'), true);
  assert.equal(source.includes('id="help-center"'), true);
});
