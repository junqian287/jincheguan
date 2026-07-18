import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const panelPath = join(process.cwd(), "src", "features", "assistant", "components", "AssistantPanel.tsx");
const assistantApiPath = join(process.cwd(), "src", "features", "assistant", "api", "assistant.ts");
const assistantPagePath = join(process.cwd(), "src", "features", "assistant", "pages", "AssistantPage.tsx");
const assistantTypesPath = join(process.cwd(), "src", "features", "assistant", "types", "assistant.ts");

test("assistant keeps product name and frames current stage as read-only", () => {
  const panelSource = readFileSync(panelPath, "utf8");
  const pageSource = readFileSync(assistantPagePath, "utf8");

  assert.match(panelSource, /AI助手/);
  assert.match(pageSource, /AI助手/);
  assert.equal(panelSource.includes("查询助手"), false);
  assert.equal(pageSource.includes("查询助手"), false);
});

test("assistant empty state greets the logged-in account and removes old default copy", () => {
  const panelSource = readFileSync(panelPath, "utf8");

  assert.match(panelSource, /useAuth\(\)/);
  assert.match(panelSource, /user\?\.real_name/);
  assert.match(panelSource, /getAssistantTimeGreeting/);
  assert.equal(panelSource.includes("我是AI助手"), false);
  assert.equal(panelSource.includes("当前只支持查询"), false);
  assert.equal(panelSource.includes("当前只支持查询，不会替你写入或修改业务数据"), false);
  assert.equal(panelSource.includes("红果PRO红色还有几台？"), false);
  assert.equal(panelSource.includes("直接问库存"), false);
});

test("assistant empty state presents the greeting as a polished welcome panel", () => {
  const panelSource = readFileSync(panelPath, "utf8");

  assert.match(panelSource, /accountInitial/);
  assert.match(panelSource, /rounded-lg border border-\[var\(--color-hairline\)\]/);
  assert.match(panelSource, /bg-\[var\(--color-surface-muted\)\]/);
  assert.match(panelSource, /shadow-\[0_16px_40px_rgba\(15,23,42,0\.08\)\]/);
});

test("assistant frontend API only exposes messages and runs", () => {
  const source = readFileSync(assistantApiPath, "utf8");

  assert.match(source, /export async function dispatchAssistantMessage/);
  assert.match(source, /export async function listAssistantRuns/);
  assert.equal(source.includes("stock-in/prepare"), false);
  assert.equal(source.includes("/drafts/"), false);
  assert.equal(source.includes("/knowledge"), false);
  assert.equal(source.includes("prepareAssistantStockInFromImages"), false);
  assert.equal(source.includes("confirmAssistantDraft"), false);
});

test("assistant panel has no legacy write or upload surface", () => {
  const source = readFileSync(panelPath, "utf8");

  assert.equal(source.includes('type="file"'), false);
  assert.equal(source.includes("入库草稿"), false);
  assert.equal(source.includes("保存草稿"), false);
  assert.equal(source.includes("确认入库"), false);
  assert.equal(source.includes("AssistantStockIn"), false);
  assert.equal(source.includes("prepareAssistantStockInFromImages"), false);
  assert.equal(source.includes("confirmAssistantDraft"), false);
});

test("assistant types are read-only intents only", () => {
  const source = readFileSync(assistantTypesPath, "utf8");
  const intentStart = source.indexOf("export type AssistantIntent");
  const intentEnd = source.indexOf("export interface AssistantPageContext", intentStart);
  assert.notEqual(intentStart, -1);
  assert.notEqual(intentEnd, -1);
  const intentBlock = source.slice(intentStart, intentEnd);

  assert.match(intentBlock, /inventory_query/);
  assert.match(intentBlock, /product_query/);
  assert.match(intentBlock, /vehicle_status_query/);
  assert.match(intentBlock, /capability_help/);
  assert.equal(intentBlock.includes('"stock_in"'), false);
  assert.equal(intentBlock.includes("_draft"), false);
  assert.equal(intentBlock.includes("_confirm"), false);
  assert.equal(intentBlock.includes("_create"), false);
  assert.equal(intentBlock.includes("_update"), false);
  assert.equal(intentBlock.includes("_delete"), false);
});
