import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));

function source(path: string) {
  return readFileSync(join(appDir, path), "utf8");
}

test("mobile catalog and stock routes use mobile pages only", () => {
  const catalog = source("catalog/page.tsx");
  const stock = source("inventory/stock/page.tsx");

  assert.match(catalog, /MobileCatalogPage/);
  assert.match(stock, /MobileStockPage/);
  assert.doesNotMatch(catalog, /ProductManagementPage/);
  assert.doesNotMatch(stock, /StockOverviewPage/);
  assert.doesNotMatch(catalog, /AppShell|Sidebar/);
  assert.doesNotMatch(stock, /AppShell|Sidebar/);
});

test("mobile search route exposes frame and stock search surface", () => {
  const search = source("search/page.tsx");

  assert.match(search, /MobileSearchPage/);
  assert.doesNotMatch(search, /AppShell|Sidebar/);
});
