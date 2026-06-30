import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const sourcePath = join(
  process.cwd(),
  "src",
  "features",
  "mobile",
  "stock-in",
  "pages",
  "MobileStockInPage.tsx"
);

test("mobile stock-in loads vehicles and SKU colors through lazy stock-in option endpoints", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /fetchStockInVehicleOptions/);
  assert.match(source, /fetchStockInProductOptions/);
  assert.match(source, /STOCK_IN_VEHICLE_OPTIONS_KEY/);
  assert.match(source, /STOCK_IN_PRODUCT_OPTIONS_KEY/);
  assert.equal(source.includes("meta?.product_options"), false);
});

test("mobile stock-in recognizes label photos before product selection", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /recognizeMobileLabelFromImage/);
  assert.match(source, /createMobileLabelProduct/);
  assert.match(source, /handleLabelFiles/);
  assert.doesNotMatch(source, /disabled=\{!activeProduct \|\| recognizing\}/);
});

test("mobile stock-in UI stays aligned with implemented upload and submit flow", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /入库信息/);
  assert.match(source, /currentHandlerName/);
  assert.match(source, /车辆信息/);
  assert.match(source, /品牌/);
  assert.match(source, /车型名称/);
  assert.match(source, /车辆大类/);
  assert.match(source, /车型分类/);
  assert.match(source, /颜色/);
  assert.match(source, /车架号/);
  assert.match(source, /电池规格/);
  assert.match(source, /电机功率/);
  assert.match(source, /aria-label="底部拍照识别入口"/);
  assert.match(source, /aria-label="拍照识别整车信息"/);
  assert.match(source, /aria-label="底部入库操作"/);
  assert.match(source, /aria-label="保存入库草稿"/);
  assert.match(source, /aria-label="确认采购入库"/);
  assert.match(source, /先处理待确认/);
  assert.match(source, /保存草稿/);
  assert.match(source, /确认入库/);
  const saveIndex = source.indexOf('aria-label="保存入库草稿"');
  const cameraIndex = source.indexOf('aria-label="拍照识别整车信息"');
  const confirmIndex = source.indexOf('aria-label="确认采购入库"');
  assert.ok(
    saveIndex < cameraIndex && cameraIndex < confirmIndex,
    "camera entry should sit between draft and confirm actions"
  );
  assert.doesNotMatch(source, /手机端采购入库/);
  assert.doesNotMatch(source, /入库录入/);
  assert.doesNotMatch(source, /批次信息/);
  assert.doesNotMatch(source, /只填一次/);
  assert.doesNotMatch(source, /id="mobile-handler"/);
  assert.doesNotMatch(source, /整车信息识别/);
  assert.doesNotMatch(source, /车架号采集/);
  assert.doesNotMatch(source, /拍标签识别/);
  assert.doesNotMatch(source, /从相册选择/);
  assert.doesNotMatch(source, /系统库存/);
});
