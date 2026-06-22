import test from "node:test";
import assert from "node:assert/strict";
import { buildCsv, escapeCsvCell } from "./csv";

test("escapeCsvCell prefixes spreadsheet formulas", () => {
  assert.equal(escapeCsvCell("=HYPERLINK(\"http://evil\")"), `"\'=HYPERLINK(""http://evil"")"`);
  assert.equal(escapeCsvCell("+SUM(1,1)"), `"'+SUM(1,1)"`);
  assert.equal(escapeCsvCell("-10"), `"'-10"`);
  assert.equal(escapeCsvCell("@cmd"), `"'@cmd"`);
});

test("buildCsv quotes and escapes cells", () => {
  assert.equal(buildCsv([["名称", "金额"], ["张三,客户", 12]]), `"名称","金额"\n"张三,客户","12"`);
});
