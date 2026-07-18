# B2 ERP UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply the confirmed B2 stable ERP visual baseline to the main design guide, order workbench controls, and shared searchable picker without changing business behavior.

**Architecture:** Treat this as a shared-style change, not a page rewrite. Static tests lock the CSS/TSX rules, then `docs/DESIGN.md`, `frontend/src/app/globals.css`, and `frontend/src/shared/ui/PortalDropdown.tsx` are updated so stock-in, stock-out, return, and exchange forms inherit the steadier management-system look.

**Tech Stack:** Next.js, React, TypeScript, Tailwind CSS v4 global CSS, Radix Select, Node native test runner.

---

### Task 1: Lock B2 Visual Rules With Tests

**Files:**
- Create: `frontend/src/shared/ui/orderWorkbenchVisual.test.ts`

- [ ] **Step 1: Write the failing static test**

Create `frontend/src/shared/ui/orderWorkbenchVisual.test.ts`:

```ts
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const sourceRoot = join(process.cwd(), "src");
const globalsCss = readFileSync(join(sourceRoot, "app", "globals.css"), "utf8");
const portalDropdown = readFileSync(join(sourceRoot, "shared", "ui", "PortalDropdown.tsx"), "utf8");

function cssBlock(selector: string) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = globalsCss.match(new RegExp(`${escaped}\\s*\\{([\\s\\S]*?)\\n\\s*\\}`, "m"));
  assert.ok(match, `Missing CSS block: ${selector}`);
  return match[1];
}

test("order workbench inputs use B2 flat ERP controls", () => {
  const inputBlock = cssBlock(".order-dialog-shell .input-ink");
  assert.match(inputBlock, /background:\\s*var\\(--color-surface\\)/);
  assert.match(inputBlock, /box-shadow:\\s*none/);
  assert.doesNotMatch(inputBlock, /linear-gradient/);

  const pickerBlock = cssBlock(".order-picker-control");
  assert.match(pickerBlock, /border-radius:\\s*var\\(--radius\\)/);
  assert.match(pickerBlock, /background:\\s*var\\(--color-surface\\)/);
  assert.match(pickerBlock, /box-shadow:\\s*none/);
  assert.doesNotMatch(pickerBlock, /linear-gradient/);
});

test("search picker uses management-table styling instead of editorial modal styling", () => {
  assert.match(portalDropdown, /className="fixed inset-0 z-\\[110\\] flex items-center justify-center bg-black\\/20 px-4 py-8"/);
  assert.doesNotMatch(portalDropdown, /backdrop-blur-sm/);
  assert.doesNotMatch(portalDropdown, /card-editorial relative flex max-h-\\[80vh\\]/);
  assert.doesNotMatch(portalDropdown, /animate-fade-in-up/);
  assert.match(portalDropdown, /className="relative flex max-h-\\[80vh\\] w-full max-w-5xl flex-col overflow-hidden rounded-md border border-\\[var\\(--color-hairline\\)\\] bg-\\[var\\(--color-surface\\)\\]"/);
  assert.match(portalDropdown, /boxShadow: "var\\(--shadow-sm\\)"/);
});
```

- [ ] **Step 2: Verify the test fails**

Run:

```bash
cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts
```

Expected: FAIL because the order controls still use gradients/shadows and the searchable picker still uses `card-editorial`, `backdrop-blur-sm`, and `animate-fade-in-up`.

### Task 2: Update the Design Guide

**Files:**
- Modify: `docs/DESIGN.md`

- [ ] **Step 1: Merge B2 rules into the current guide**

Update the visual personality from the current editorial/tech wording to B2 stable ERP wording. Keep the existing tokens and implementation references, but add explicit main-app constraints:

```md
**关键词**：稳重 ERP、后台管理感、克制、高信息密度、键盘优先。

主应用采用 B2 稳重 ERP 气质：白色和浅灰承载业务区，深墨色承载主要操作，使用 1px 边框、浅灰表头、字段对齐和稳定行高表达层级。营销页、登录页可以保留更强品牌叙事，主应用不使用大圆角、玻璃拟态、大面积渐变或强投影。
```

Tighten component rules so main-app inputs/buttons/selectors use 4px to 6px radius, flat background, and no glow.

- [ ] **Step 2: Check guide consistency**

Run:

```bash
rg -n "技术感|serif 标题作为品质锚点|rounded-\\[10px\\]|圆角 10px|20px — hero panels|外发光" docs/DESIGN.md
```

Expected: any remaining matches must be clearly scoped to marketing/brand surfaces or removed from main-app guidance.

### Task 3: Flatten Order Workbench Styling

**Files:**
- Modify: `frontend/src/app/globals.css`

- [ ] **Step 1: Implement B2 order control CSS**

Change order-specific input and picker CSS so the key blocks are flat:

```css
.order-dialog-shell .input-ink {
  background: var(--color-surface);
  border-radius: var(--radius);
  box-shadow: none;
  transition:
    border-color var(--duration-fast) var(--ease-standard),
    background-color var(--duration-fast) var(--ease-standard);
}

.order-dialog-shell .input-ink:hover {
  background: var(--color-surface);
  box-shadow: none;
}

.order-dialog-shell .input-ink:focus,
.order-dialog-shell .input-ink:focus-visible,
.order-dialog-shell .input-ink[data-state="open"],
.order-dialog-shell .input-ink[aria-expanded="true"] {
  border-color: var(--color-focus-line) !important;
  background: var(--color-focus-surface);
  box-shadow: none !important;
}

.order-picker-control {
  border-color: var(--color-hairline-strong);
  border-radius: var(--radius);
  background: var(--color-surface);
  box-shadow: none;
}
```

Also remove gradients from `order-line-control-box`, `order-quantity-input`, `order-money-input`, `order-summary-input`, `order-line-card`, `order-line-card-header`, `order-line-card-band`, and `order-card-metric`.

- [ ] **Step 2: Verify the CSS test still fails only on PortalDropdown**

Run:

```bash
cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts
```

Expected: FAIL remains until Task 4 updates the searchable picker.

### Task 4: Restyle PortalDropdown Picker

**Files:**
- Modify: `frontend/src/shared/ui/PortalDropdown.tsx`

- [ ] **Step 1: Implement B2 picker shell**

Replace the picker overlay/shell classes with flat management-system styling:

```tsx
<div className="fixed inset-0 z-[110] flex items-center justify-center bg-black/20 px-4 py-8">
  <div className="absolute inset-0" onClick={() => handleOpen(false)} />

  <div
    className="relative flex max-h-[80vh] w-full max-w-5xl flex-col overflow-hidden rounded-md border border-[var(--color-hairline)] bg-[var(--color-surface)]"
    style={{ boxShadow: "var(--shadow-sm)" }}
  >
```

Keep `createPortal`, search behavior, loading state, empty state, selectable table rows, and action button behavior unchanged.

- [ ] **Step 2: Verify the static test passes**

Run:

```bash
cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts
```

Expected: PASS.

### Task 5: Final Verification and Log

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Run focused frontend checks**

Run:

```bash
cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts
cd frontend && npm run lint
```

Expected: test passes and lint exits successfully, allowing existing warnings if the current script reports warnings without failing.

- [ ] **Step 2: Browser-check two high-value routes**

With frontend dev server running, open:

```text
http://localhost:3100/stock-in
http://localhost:3100/stock-out
```

Confirm the visible brand/model/color/frame controls are flatter, the searchable picker is no longer editorial, and no text overlap or obvious console error appears.

- [ ] **Step 3: Update AI log**

Add a short `docs/AI_LOG.md` entry with scope, files, verification, and any remaining risk.

- [ ] **Step 4: Diff hygiene**

Run:

```bash
git diff --check -- docs/DESIGN.md docs/AI_LOG.md docs/superpowers/specs/2026-07-03-b2-erp-ui-design.md docs/superpowers/plans/2026-07-03-b2-erp-ui-implementation.md frontend/src/app/globals.css frontend/src/shared/ui/PortalDropdown.tsx frontend/src/shared/ui/orderWorkbenchVisual.test.ts
```

Expected: no whitespace errors.
