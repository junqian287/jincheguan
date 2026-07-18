import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const componentPath = join(
  process.cwd(),
  "src",
  "features",
  "catalog",
  "inventory",
  "components",
  "ProductManagementPage.tsx"
);
const filterBarPath = join(
  process.cwd(),
  "src",
  "features",
  "catalog",
  "inventory",
  "components",
  "FilterBar.tsx"
);

const appRoot = join(process.cwd(), "src", "app", "(app)", "inventory");

test("product management pages start with a compact filter toolbar instead of a redundant title header", () => {
  const source = readFileSync(componentPath, "utf8");
  const filterSource = readFileSync(filterBarPath, "utf8");

  assert.equal(source.includes("<header"), false);
  assert.equal(source.includes("<h1"), false);
  assert.equal(source.includes("text-4xl tracking-tight"), false);
  assert.match(source, /aria-label="商品筛选工具栏"/);
  assert.match(source, /<BrandTabs brands=\{brandsData\}/);
  assert.ok(source.indexOf("<BrandTabs") < source.indexOf("<FilterBar"));
  assert.ok(source.indexOf("<FilterBar") < source.indexOf("<SearchBar"));
  assert.equal(source.includes("品牌筛选"), false);
  assert.equal(filterSource.includes("更多筛选"), false);
  assert.equal(source.includes("borderTop"), false);
  assert.match(filterSource, /className="flex flex-wrap items-end gap-3"/);
});

test("product management routes no longer pass visible page titles", () => {
  const routes = [
    ["vehicles", "整车管理"],
    ["accessories", "配件管理"],
    ["batteries", "电瓶管理"],
  ] as const;

  for (const [route, removedTitle] of routes) {
    const source = readFileSync(join(appRoot, route, "page.tsx"), "utf8");

    assert.equal(source.includes(`title="${removedTitle}"`), false);
  }
});

test("product management keeps create and sort actions after removing the title row", () => {
  const source = readFileSync(componentPath, "utf8");

  assert.match(source, /车型分类排序/);
  assert.match(source, /\{addButtonLabel\}/);
  assert.match(source, /handleAddNew/);
});

test("vehicle product route uses model wording for the create action", () => {
  const source = readFileSync(join(appRoot, "vehicles", "page.tsx"), "utf8");

  assert.match(source, /addButtonLabel="新建车型"/);
  assert.equal(source.includes('addButtonLabel="新增整车"'), false);
});
