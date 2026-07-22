import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const sourceRoot = join(process.cwd(), "src");
const globalsCss = readFileSync(join(sourceRoot, "app", "globals.css"), "utf8");
const orderDialog = readFileSync(join(sourceRoot, "shared", "ui", "OrderDialog.tsx"), "utf8");
const portalDropdown = readFileSync(join(sourceRoot, "shared", "ui", "PortalDropdown.tsx"), "utf8");

function cssBlock(selector: string) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = globalsCss.match(new RegExp(`${escaped}\\s*\\{([\\s\\S]*?)\\n\\s*\\}`, "m"));
  assert.ok(match, `Missing CSS block: ${selector}`);
  return match[1];
}

test("order workbench inputs use B2 flat ERP controls", () => {
  const inputBlock = cssBlock(".order-dialog-shell .input-ink");
  assert.match(inputBlock, /background:\s*var\(--color-surface\)/);
  assert.match(inputBlock, /box-shadow:\s*none/);
  assert.doesNotMatch(inputBlock, /linear-gradient/);

  const pickerBlock = cssBlock(".order-picker-control");
  assert.match(pickerBlock, /border-radius:\s*var\(--radius\)/);
  assert.match(pickerBlock, /background:\s*var\(--color-surface\)/);
  assert.match(pickerBlock, /box-shadow:\s*none/);
  assert.doesNotMatch(pickerBlock, /linear-gradient/);
});

test("icon-only actions keep a legible glyph and click target", () => {
  const actionBlock = cssBlock("button[aria-label]:has(> svg:only-child)");
  const glyphBlock = cssBlock("button[aria-label] > svg:only-child");

  assert.match(actionBlock, /min-width:\s*36px/);
  assert.match(actionBlock, /min-height:\s*36px/);
  assert.match(glyphBlock, /width:\s*20px/);
  assert.match(glyphBlock, /height:\s*20px/);
});

test("single-column pickers use a compact anchored list while multi-column pickers keep the management table", () => {
  assert.match(portalDropdown, /const compactPicker = picker\.columns\.length === 1/);
  assert.match(portalDropdown, /data-picker-presentation="compact"/);
  assert.match(portalDropdown, /Math\.max\(rect\.width, 288\)/);
  assert.match(portalDropdown, /role="listbox"/);
  assert.match(portalDropdown, /<CompactPickerEmptyState/);

  assert.match(
    portalDropdown,
    /className="fixed inset-0 z-\[110\] flex items-center justify-center bg-black\/20 px-4 py-8"/
  );
  assert.doesNotMatch(portalDropdown, /backdrop-blur-sm/);
  assert.doesNotMatch(portalDropdown, /card-editorial relative flex max-h-\[80vh\]/);
  assert.doesNotMatch(portalDropdown, /animate-fade-in-up/);
  assert.match(
    portalDropdown,
    /className="relative flex max-h-\[80vh\] w-full max-w-5xl flex-col overflow-hidden border border-\[var\(--color-hairline\)\] bg-\[var\(--color-surface\)\]"/
  );
  assert.match(portalDropdown, /borderRadius: "var\(--radius\)"/);
  assert.match(portalDropdown, /boxShadow: "var\(--shadow-sm\)"/);
});

test("order dialog detail sections do not render decorative title bars", () => {
  assert.doesNotMatch(orderDialog, /order-section-header/);
  assert.doesNotMatch(orderDialog, /h-4 w-0\.5/);
  assert.doesNotMatch(orderDialog, /className="label-caps">\{title\}/);
  assert.doesNotMatch(globalsCss, /\.order-section-header/);
});

test("page-mode order forms use a compact toolbar above the line table", () => {
  const infoBlock = cssBlock('.order-dialog-shell[data-presentation="page"] .order-info-section');
  assert.match(infoBlock, /padding:\s*0\.75rem var\(--order-page-pad-x\)/);
  assert.match(infoBlock, /border-top:\s*0/);
  assert.doesNotMatch(infoBlock, /padding:\s*1rem var\(--order-page-pad-x\)/);

  const labelBlock = cssBlock('.order-dialog-shell[data-presentation="page"] .order-form-field .label-caps');
  assert.match(labelBlock, /font-size:\s*10\.5px/);

  const tableHeadBlock = cssBlock(".order-line-table thead th");
  assert.match(tableHeadBlock, /height:\s*40px/);
  assert.match(tableHeadBlock, /padding-top:\s*0/);
  assert.match(tableHeadBlock, /padding-bottom:\s*0/);
});
