import test from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const helperPath = join(
  process.cwd(),
  "src",
  "features",
  "mobile",
  "stock-in",
  "lib",
  "mobileCreateVehicle.ts"
);

async function loadHelper() {
  if (!existsSync(helperPath)) {
    assert.fail("mobileCreateVehicle helper is missing");
  }

  return import(pathToFileURL(helperPath).href) as Promise<
    typeof import("./mobileCreateVehicle")
  >;
}

test("finds existing color groups by normalized recognized color", async () => {
  const { findColorGroupsContainingColor } = await loadHelper();

  const groups = [
    {
      id: "cg-1",
      brand: "豆奇",
      name: "常规色",
      colors: ["珍珠白", "冰沙绿"],
      created_at: "",
      updated_at: "",
    },
    {
      id: "cg-2",
      brand: "豆奇",
      name: "拼色",
      colors: ["薰衣草紫／芳草白"],
      created_at: "",
      updated_at: "",
    },
  ];

  assert.deepEqual(
    findColorGroupsContainingColor(groups, " 薰衣草紫/芳草白 ").map((group) => group.id),
    ["cg-2"]
  );
});

test("does not append a duplicate color when the selected group already contains it", async () => {
  const { buildColorGroupPayloadWithColor } = await loadHelper();

  const group = {
    id: "cg-1",
    brand: "豆奇",
    name: "拼色",
    colors: ["薰衣草紫/芳草白"],
    created_at: "",
    updated_at: "",
  };

  assert.equal(buildColorGroupPayloadWithColor(group, "薰衣草紫／芳草白"), null);
});

test("appends recognized color to the selected system color group when missing", async () => {
  const { buildColorGroupPayloadWithColor } = await loadHelper();

  const group = {
    id: "cg-1",
    brand: "豆奇",
    name: "拼色",
    colors: ["珍珠白"],
    created_at: "",
    updated_at: "",
  };

  assert.deepEqual(buildColorGroupPayloadWithColor(group, " 薰衣草紫/芳草白 "), {
    brand: "豆奇",
    name: "拼色",
    colors: ["珍珠白", "薰衣草紫/芳草白"],
  });
});
