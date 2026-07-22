import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const dialogPath = join(
  process.cwd(),
  "src",
  "features",
  "sales",
  "stock-out",
  "components",
  "StockOutOrderDialog.tsx"
);

function getFieldBlock(label: string) {
  const source = readFileSync(dialogPath, "utf8");
  const start = source.indexOf(`<OrderDialogField label="${label}">`);
  assert.notEqual(start, -1, `${label} field should exist`);
  const end = source.indexOf("</OrderDialogField>", start);
  assert.notEqual(end, -1, `${label} field should close`);
  return source.slice(start, end);
}

function getCustomerFieldBlock() {
  const source = readFileSync(dialogPath, "utf8");
  const start = source.indexOf("<OrderDialogField label={customerLabel}>");
  assert.notEqual(start, -1, "customer field should exist");
  const end = source.indexOf("</OrderDialogField>", start);
  assert.notEqual(end, -1, "customer field should close");
  return source.slice(start, end);
}

function getLineItemsBlock() {
  const source = readFileSync(dialogPath, "utf8");
  const start = source.indexOf("form.items.map((row) => {");
  assert.notEqual(start, -1, "line item map should exist");
  const end = source.indexOf("</tbody>", start);
  assert.notEqual(end, -1, "line item map should end inside detail table body");
  return source.slice(start, end);
}

function getFooterActionBlock() {
  const source = readFileSync(dialogPath, "utf8");
  const start = source.indexOf("<OrderDialogFooter>");
  assert.notEqual(start, -1, "footer should exist");
  const end = source.indexOf("</OrderDialogFooter>", start);
  assert.notEqual(end, -1, "footer should close");
  return source.slice(start, end);
}

test("stock-out date stays editable before customer selection", () => {
  const dateField = getFieldBlock("出库日期");

  assert.match(dateField, /type="date"/);
  assert.match(dateField, /disabled=\{readOnly\}/);
  assert.doesNotMatch(dateField, /requireCustomerFirst/);
});

test("owner profile panel is tied to agency plate handling only", () => {
  const source = readFileSync(dialogPath, "utf8");
  const panelConditionStart = source.indexOf("const hasOwnerProfilePanel =");
  assert.notEqual(panelConditionStart, -1, "owner profile panel condition should exist");
  const panelCondition = source.slice(panelConditionStart, source.indexOf(";", panelConditionStart) + 1);

  assert.match(
    panelCondition,
    /const hasOwnerProfilePanel = plateHandlingEnabled && requiresFrameTracking && row\.plateHandling === "agency";/
  );
  assert.match(source, /if \(agencyFlag\) anyPlateProfileRow = true;/);
  assert.doesNotMatch(panelCondition, /row\.plateHandling !== "none"/);
  assert.doesNotMatch(source, /agencyFlag \|\| selfHandledFlag\) anyPlateProfileRow = true/);
});

test("stock-out plate handling UI follows the general settings preference", () => {
  const source = readFileSync(dialogPath, "utf8");

  assert.match(source, /useStockOutPlateHandlingPreference/);
  assert.match(source, /const \[plateHandlingEnabled\] = useStockOutPlateHandlingPreference\(user\);/);
  assert.match(
    source,
    /kind === "confirm" && plateHandlingEnabled && requiresFrameTracking && row\.plateHandling === "none"/
  );
  assert.match(source, /\{plateHandlingEnabled \? \(/);
  assert.match(source, /plateHandlingEnabled && requiresFrameTracking/);
});

test("stock-out customer field uses compact counterparty search with details", () => {
  const source = readFileSync(dialogPath, "utf8");
  const customerField = getCustomerFieldBlock();
  const searchComponentStart = source.indexOf("function CounterpartySearchInput(");
  assert.notEqual(searchComponentStart, -1, "counterparty search input should exist");
  const searchComponent = source.slice(searchComponentStart, source.indexOf("function CounterpartyDetailDialog", searchComponentStart));

  assert.match(customerField, /<CounterpartySearchInput/);
  assert.doesNotMatch(customerField, /<PortalDropdown/);
  assert.match(customerField, /selectedCounterparty=\{selectedCounterpartyForCustomer\}/);
  assert.match(customerField, /onOpenDetail=\{setCounterpartyDetail\}/);
  assert.match(searchComponent, /item\.name/);
  assert.doesNotMatch(searchComponent, /item\.phone/);
  assert.doesNotMatch(searchComponent, /item\.address/);
  assert.doesNotMatch(searchComponent, /item\.id_card_number/);
  assert.match(searchComponent, /详情/);
  assert.match(searchComponent, /canCreate && !selectedCounterparty/);
});

test("stock-out counterparty search dropdown is portaled to avoid clipping", () => {
  const source = readFileSync(dialogPath, "utf8");
  const searchComponentStart = source.indexOf("function CounterpartySearchInput(");
  assert.notEqual(searchComponentStart, -1, "counterparty search input should exist");
  const searchComponent = source.slice(searchComponentStart, source.indexOf("function CounterpartyDetailDialog", searchComponentStart));

  assert.match(source, /import \{ createPortal \} from "react-dom";/);
  assert.match(searchComponent, /getBoundingClientRect/);
  assert.match(searchComponent, /position: "fixed"/);
  assert.match(searchComponent, /zIndex: 9999/);
  assert.match(searchComponent, /createPortal\(/);
});

test("stock-out counterparty search dropdown waits for typed search text", () => {
  const source = readFileSync(dialogPath, "utf8");
  const searchComponentStart = source.indexOf("function CounterpartySearchInput(");
  assert.notEqual(searchComponentStart, -1, "counterparty search input should exist");
  const searchComponent = source.slice(searchComponentStart, source.indexOf("function CounterpartyDetailDialog", searchComponentStart));

  assert.match(searchComponent, /const hasSearchKeyword = searchKeyword\.length > 0;/);
  assert.match(searchComponent, /const canShowDropdown = open && !disabled && hasSearchKeyword;/);
  assert.doesNotMatch(searchComponent, /const canShowDropdown = open && !disabled;/);
});

test("stock-out line item entry stays available before customer selection", () => {
  const source = readFileSync(dialogPath, "utf8");
  const lineItemsBlock = getLineItemsBlock();
  const productQueriesStart = source.indexOf("const productOptionQueries = useQueries({");
  assert.notEqual(productQueriesStart, -1, "product option queries should exist");
  const productQueriesBlock = source.slice(
    productQueriesStart,
    source.indexOf("const productOptionsByVehicle", productQueriesStart)
  );

  assert.match(source, /const customerFirstMessage = `请先选择\$\{customerLabel\}`;/);
  assert.match(source, /const requireCustomerFirst = !readOnly && !hasSelectedCustomer;/);
  assert.doesNotMatch(lineItemsBlock, /disabled=\{readOnly \|\| requireCustomerFirst\}/);
  assert.doesNotMatch(lineItemsBlock, /requireCustomerFirst \? customerFirstMessage : "选择出库商品"/);
  assert.match(lineItemsBlock, /disabled=\{readOnly \|\| !row\.vehicle_id\}/);
  assert.match(lineItemsBlock, /row\.vehicle_label \|\| "选择出库商品"/);
  assert.match(source, /open && !readOnly && Boolean\(vehiclePickerRowId\)/);
  assert.match(productQueriesBlock, /enabled: open && Boolean\(vehicleId\)/);
  assert.match(source, /enabled: open && !readOnly && Boolean\(selectedWarehouseName\)/);
  assert.doesNotMatch(source, /open && !readOnly && hasSelectedCustomer && Boolean\(vehiclePickerRowId\)/);
  assert.doesNotMatch(productQueriesBlock, /hasSelectedCustomer/);
  assert.doesNotMatch(source, /enabled: open && !readOnly && hasSelectedCustomer && Boolean\(selectedWarehouseName\)/);
  assert.match(source, /\{vehiclePickerRowId \? \(/);
  assert.doesNotMatch(source, /\{vehiclePickerRowId && !requireCustomerFirst \? \(/);
});

test("stock-out color field distinguishes loading, failure, no stock, and true no-color SKUs", () => {
  const lineItemsBlock = getLineItemsBlock();

  assert.match(lineItemsBlock, /const productOptionQuery =/);
  assert.match(lineItemsBlock, /productOptionQuery\?\.isLoading/);
  assert.match(lineItemsBlock, /productOptionQuery\?\.isError/);
  assert.match(lineItemsBlock, /const noColorSku = availableSkuOptions\.find/);
  assert.match(lineItemsBlock, /颜色加载中/);
  assert.match(lineItemsBlock, /颜色加载失败，点击重试/);
  assert.match(lineItemsBlock, /无颜色区分/);
  assert.match(lineItemsBlock, /暂无可出库库存/);
});

test("stock-out submit remains customer-gated by validation instead of disabled actions", () => {
  const source = readFileSync(dialogPath, "utf8");
  const footerBlock = getFooterActionBlock();
  const submitStart = source.indexOf('async function handleSubmit(kind: "draft" | "confirm")');
  assert.notEqual(submitStart, -1, "submit handler should exist");
  const submitBlock = source.slice(submitStart, source.indexOf("const discountValue", submitStart));

  assert.match(submitBlock, /if \(!form\.customer_name\.trim\(\)\) \{/);
  assert.match(submitBlock, /setValidationError\(customerFirstMessage\);/);
  assert.match(footerBlock, /disabled=\{busy \|\| !dirty\}/);
  assert.match(footerBlock, /disabled=\{busy\}/);
  assert.doesNotMatch(footerBlock, /disabled=\{busy \|\| !dirty \|\| requireCustomerFirst\}/);
  assert.doesNotMatch(footerBlock, /disabled=\{busy \|\| requireCustomerFirst\}/);
});
