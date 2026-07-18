import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const dialogPath = join(
  process.cwd(),
  "src",
  "features",
  "partners",
  "components",
  "SupplierQuickCreateDialog.tsx"
);

function extractRoleConfig(source: string, role: string, nextRole: string) {
  const start = source.indexOf(`  ${role}: {`);
  const end = source.indexOf(`  ${nextRole}: {`, start);

  assert.notEqual(start, -1);
  assert.notEqual(end, -1);

  return source.slice(start, end);
}

test("customer quick create shows one name field instead of duplicate contact fields", () => {
  const source = readFileSync(dialogPath, "utf8");
  const customerConfig = extractRoleConfig(source, "客户", "经销商");

  assert.match(customerConfig, /nameLabel:\s*"姓名"/);
  assert.equal(customerConfig.includes("客户姓名"), false);
  assert.match(source, /const showContactName = role !== "客户"/);
  assert.match(source, /showContactName \?\s*\(\s*<QuickCreateField label="联系人">/);
  assert.match(source, /contact_name: showContactName \? form\.contact_name\.trim\(\) \|\| undefined : undefined/);
});
