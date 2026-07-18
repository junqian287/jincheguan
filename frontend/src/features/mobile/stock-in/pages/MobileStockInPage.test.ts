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
  assert.match(source, /handleLabelFiles/);
  assert.doesNotMatch(source, /createMobileLabelProduct/);
  assert.doesNotMatch(source, /disabled=\{!activeProduct \|\| recognizing\}/);
  assert.doesNotMatch(source, /disabled=\{!supplierName/);
});

test("mobile stock-in creates unknown matched vehicles through system catalog and color groups", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /createVehicle/);
  assert.match(source, /uploadVehicleImage/);
  assert.match(source, /fetchColorGroups/);
  assert.match(source, /updateColorGroup/);
  assert.match(source, /未找到车辆信息，需要创建车型/);
  assert.match(source, /创建车型/);
  assert.match(source, /颜色组/);
  assert.match(source, /请选择颜色组/);
  assert.match(source, /该颜色会加入所选颜色组/);
  assert.match(source, /vehicle-scroll-area/);
  assert.match(source, /snap-x/);
  assert.match(source, /setVehicleCardIndex\(1\)/);
  assert.match(source, /setVehicleCardIndex\(0\)/);
  assert.match(source, /createStockInProductOptionFromVehicle/);
  assert.doesNotMatch(source, /未匹配到现有商品时，确认录入本车会按当前字段临时创建整车商品/);
  assert.doesNotMatch(source, /const match = await createMobileLabelProduct\(createPayloadFromDraft\(draft\)\)/);
  assert.doesNotMatch(source, /现场录入/);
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
  assert.doesNotMatch(source, /<span className="w-20 shrink-0 text-\[13px\] font-medium text-\[#475467\]">电池规格<\/span>/);
  assert.doesNotMatch(source, /<span className="w-20 shrink-0 text-\[13px\] font-medium text-\[#475467\]">电机功率<\/span>/);
  assert.match(source, /id="mobile-supplier"/);
  assert.match(source, /请选择供应商/);
  assert.match(source, /供应商必须从系统供应商中选择/);
  assert.doesNotMatch(source, /datalist id="mobile-supplier-options"/);
  assert.doesNotMatch(source, /输入或选择供应商/);
  assert.doesNotMatch(source, /brand: result\.fields\.brand/);
  assert.match(source, /aria-label="底部拍照识别入口"/);
  assert.match(source, /aria-label="拍照识别整车信息"/);
  assert.match(source, /aria-label="底部入库操作"/);
  assert.match(source, /aria-label="确认录入本车"/);
  assert.match(source, /buildSingleVehiclePayload/);
  assert.match(source, /submitCurrentVehicle/);
  assert.match(source, /createStockInDraft/);
  assert.match(source, /submitStockInOrder/);
  assert.match(source, /confirmNewStockInOrder/);
  assert.match(source, /canCompanyAdminConfirmStockInDirectly/);
  assert.match(source, /canConfirmDirectly/);
  assert.match(source, /已确认入库/);
  assert.match(source, /确认录入本车/);
  assert.match(source, /最近录入/);
  const cameraIndex = source.indexOf('aria-label="拍照识别整车信息"');
  const confirmIndex = source.indexOf('aria-label="确认录入本车"');
  assert.ok(
    cameraIndex < confirmIndex,
    "camera entry should remain beside the single-vehicle submit action"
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
  assert.doesNotMatch(source, /加入明细/);
  assert.doesNotMatch(source, /待入库明细/);
  assert.doesNotMatch(source, /暂无待入库车架号/);
  assert.doesNotMatch(source, /保存草稿/);
  assert.doesNotMatch(source, /保存入库草稿/);
  assert.doesNotMatch(source, /lines\.map/);
});
