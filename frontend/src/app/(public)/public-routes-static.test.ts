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

test("public pricing route is removed", () => {
  assert.equal(existsSync(join(sourceRoot, "app", "pricing", "page.tsx")), false);
});

test("frontend source does not link visitors to removed public acquisition routes", () => {
  for (const { source } of readSourceFiles(sourceRoot)) {
    assert.equal(source.includes("REGISTER_PATH"), false);
    assert.equal(source.includes("/register"), false);
    assert.equal(source.includes("PRICING_PATH"), false);
    assert.equal(source.includes("/pricing"), false);
  }
});

test("marketing consult control exposes a WeChat QR dropdown", () => {
  const source = readFileSync(
    join(sourceRoot, "features", "marketing", "components", "AppleStyleLanding.tsx"),
    "utf8"
  );

  assert.equal(source.includes('aria-controls="wechat-consult-panel"'), true);
  assert.equal(source.includes('aria-expanded={consultOpen}'), true);
  assert.equal(source.includes('id="wechat-consult-panel"'), true);
  assert.equal(source.includes('src="/contact/wechat-friend-qr.png"'), true);
});
