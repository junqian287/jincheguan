import assert from "node:assert/strict";
import { existsSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import {
  VEHICLE_IMAGE_CATEGORIES,
  VEHICLE_IMAGE_LIBRARY,
} from "@/features/catalog/inventory/data/vehicleImageLibrary";

const expectedCategoryCounts = {
  两轮: 14,
  休闲: 22,
  货运: 15,
  汽车: 14,
  快递专用车: 9,
  叉车: 7,
};

test("built-in vehicle image library contains every categorized cover", () => {
  assert.equal(VEHICLE_IMAGE_LIBRARY.length, 81);
  assert.equal(new Set(VEHICLE_IMAGE_LIBRARY.map((image) => image.id)).size, 81);
  assert.equal(new Set(VEHICLE_IMAGE_LIBRARY.map((image) => image.imageUrl)).size, 81);

  for (const category of VEHICLE_IMAGE_CATEGORIES) {
    assert.equal(
      VEHICLE_IMAGE_LIBRARY.filter((image) => image.category === category).length,
      expectedCategoryCounts[category]
    );
  }
});

test("every vehicle library entry points to a non-empty bundled image", () => {
  for (const image of VEHICLE_IMAGE_LIBRARY) {
    const publicPath = decodeURIComponent(image.imageUrl.replace(/^\//, ""));
    const filePath = join(process.cwd(), "public", publicPath);

    assert.equal(existsSync(filePath), true, `${image.name} 图片不存在`);
    assert.ok(statSync(filePath).size > 0, `${image.name} 图片为空`);
  }
});

test("vehicle editor exposes upload and built-in library choices", () => {
  const drawer = readFileSync(
    join(
      process.cwd(),
      "src/features/catalog/inventory/components/VehicleDrawer.tsx"
    ),
    "utf8"
  );
  const dialog = readFileSync(
    join(
      process.cwd(),
      "src/features/catalog/inventory/components/VehicleImageLibraryDialog.tsx"
    ),
    "utf8"
  );

  assert.match(drawer, /上传本地图片/);
  assert.match(drawer, /从车型图库选择/);
  assert.match(drawer, /setValue\("image_url", image\.imageUrl/);
  assert.match(dialog, /VEHICLE_IMAGE_CATEGORIES/);
  assert.match(dialog, /搜索车型名称/);
});
