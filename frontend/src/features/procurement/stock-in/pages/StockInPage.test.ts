import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const sourcePath = join(process.cwd(), "src", "features", "procurement", "stock-in", "pages", "StockInPage.tsx");

test("company admin confirms a new or draft stock-in directly", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /canCompanyAdminConfirmStockInDirectly/);
  assert.match(source, /useConfirmNewStockInOrder/);
  assert.match(source, /useConfirmExistingStockInOrder/);
  assert.match(source, /canConfirmDirectly && dialogSeed\?\.status === "草稿"/);
  assert.match(source, /confirmNewMutation\.mutateAsync\(payload\)/);
});

test("non-admin stock-in keeps the submit-for-approval flow", () => {
  const source = readFileSync(sourcePath, "utf8");

  assert.match(source, /createDraftMutation\.mutateAsync\(payload\)/);
  assert.match(source, /submitMutation\.mutateAsync\(draft\.id\)/);
});
