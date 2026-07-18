# Mobile Inventory Catalog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the mobile-client inventory and catalog entries into usable phone-first pages instead of placeholders.

**Architecture:** Reuse existing catalog/inventory API hooks and types, but render them through mobile-specific pages under `/mobile-app`. Keep the existing desktop pages untouched; mobile pages use cards, compact search/filter controls, bottom-safe spacing, and detail sheets rather than desktop tables.

**Tech Stack:** Next.js App Router, React, TypeScript, existing React Query hooks, existing vehicle/catalog API modules, node:test static tests, ESLint.

---

## Scope

This plan implements:

- `/mobile-app/catalog` 商品档案移动页。
- `/mobile-app/inventory/stock` 库存查看移动页.
- `/mobile-app/search` mobile global search for frame number / stock search entry.
- Reusable mobile inventory cards, filters, and detail drawer.
- Static tests that prevent desktop page imports and verify route/module coverage.

This plan does not implement create/edit product forms, warehouse transfer, stocktake, or procurement/sales writing flows. Those remain follow-up module plans.

## File Structure

- Create `frontend/src/app/mobile-app/catalog/page.tsx`
  Route wrapper for mobile catalog.

- Create `frontend/src/app/mobile-app/inventory/stock/page.tsx`
  Route wrapper for mobile stock view.

- Create `frontend/src/app/mobile-app/search/page.tsx`
  Route wrapper for mobile global search.

- Create `frontend/src/app/mobile-app/catalog-inventory-static.test.ts`
  Static checks for route imports and phone-first implementation boundaries.

- Create `frontend/src/features/mobile-app/components/MobileVehicleCard.tsx`
  Reusable compact vehicle card for mobile catalog/stock/search.

- Create `frontend/src/features/mobile-app/components/MobileVehicleDetailSheet.tsx`
  Bottom sheet with product/SKU/price/stock/frame summary.

- Create `frontend/src/features/mobile-app/pages/MobileCatalogPage.tsx`
  Product catalog mobile list with product type chips, search, and card results.

- Create `frontend/src/features/mobile-app/pages/MobileStockPage.tsx`
  Stock mobile list with stats, warning filters, search, and card results.

- Create `frontend/src/features/mobile-app/pages/MobileSearchPage.tsx`
  Shared mobile search page for frame number and stock lookup.

- Modify `frontend/src/features/mobile-app/index.ts`
  Export the new mobile pages.

- Modify `docs/AI_LOG.md`
  Record implementation and verification.

## Task 1: Add Routes and Static Test

**Files:**
- Create `frontend/src/app/mobile-app/catalog/page.tsx`
- Create `frontend/src/app/mobile-app/inventory/stock/page.tsx`
- Create `frontend/src/app/mobile-app/search/page.tsx`
- Create `frontend/src/app/mobile-app/catalog-inventory-static.test.ts`

- [ ] **Step 1: Write route static test**

Create `frontend/src/app/mobile-app/catalog-inventory-static.test.ts` with source checks:

```ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const appDir = dirname(fileURLToPath(import.meta.url));

function source(path: string) {
  return readFileSync(join(appDir, path), "utf8");
}

test("mobile catalog and stock routes use mobile pages only", () => {
  const catalog = source("catalog/page.tsx");
  const stock = source("inventory/stock/page.tsx");

  assert.match(catalog, /MobileCatalogPage/);
  assert.match(stock, /MobileStockPage/);
  assert.doesNotMatch(catalog, /ProductManagementPage/);
  assert.doesNotMatch(stock, /StockOverviewPage/);
  assert.doesNotMatch(catalog, /AppShell|Sidebar/);
  assert.doesNotMatch(stock, /AppShell|Sidebar/);
});

test("mobile search route exposes frame and stock search surface", () => {
  const search = source("search/page.tsx");

  assert.match(search, /MobileSearchPage/);
  assert.doesNotMatch(search, /AppShell|Sidebar/);
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd frontend && node --import tsx --test src/app/mobile-app/catalog-inventory-static.test.ts
```

Expected: FAIL because the route files do not exist.

- [ ] **Step 3: Create route wrappers**

Create route wrappers:

```tsx
"use client";

import { MobileCatalogPage } from "@/features/mobile-app";

export default function MobileCatalogRoutePage() {
  return <MobileCatalogPage />;
}
```

Use the same pattern for `MobileStockPage` and `MobileSearchPage`.

## Task 2: Add Mobile Vehicle Card and Detail Sheet

**Files:**
- Create `frontend/src/features/mobile-app/components/MobileVehicleCard.tsx`
- Create `frontend/src/features/mobile-app/components/MobileVehicleDetailSheet.tsx`

- [ ] **Step 1: Implement mobile vehicle card**

Create `MobileVehicleCard.tsx` with props `{ vehicle, mode, onOpen }`. It must display product type label, brand/model, category/type, total stock, stock status, colors, sale price, and a “详情” action.

- [ ] **Step 2: Implement mobile detail sheet**

Create `MobileVehicleDetailSheet.tsx` with props `{ vehicle, open, onClose }`. It must render as a bottom sheet and display model summary, SKU colors/stocks, warning value, sale/wholesale prices, and frame-number availability summary. It must not use a desktop table.

## Task 3: Implement Mobile Catalog, Stock, and Search Pages

**Files:**
- Create `frontend/src/features/mobile-app/pages/MobileCatalogPage.tsx`
- Create `frontend/src/features/mobile-app/pages/MobileStockPage.tsx`
- Create `frontend/src/features/mobile-app/pages/MobileSearchPage.tsx`
- Modify `frontend/src/features/mobile-app/index.ts`

- [ ] **Step 1: Implement catalog page**

Use `useVehicles` with mobile filters. Render product type chips, search input, loading/empty states, and `MobileVehicleCard` list.

- [ ] **Step 2: Implement stock page**

Use `useStockStats` and `useVehicles`. Render stock metric cards, warning chips, search input, loading/empty states, and stock-focused `MobileVehicleCard` list.

- [ ] **Step 3: Implement search page**

Use `useSearchParams` for `scope=frame` or default stock search. Render a single search input and list matching vehicle cards. If the query looks like a frame number, open matching detail sheet if available.

- [ ] **Step 4: Export pages**

Update `frontend/src/features/mobile-app/index.ts` to export the three new pages.

## Task 4: Verify

**Files:**
- Test `frontend/src/app/mobile-app/catalog-inventory-static.test.ts`
- Test `frontend/src/app/mobile-app/mobile-app-static.test.ts`
- Test `frontend/src/features/mobile-app/lib/navigation.test.ts`
- Modify `docs/AI_LOG.md`

- [ ] **Step 1: Run focused tests**

```bash
cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/features/mobile-app/lib/navigation.test.ts
```

Expected: PASS.

- [ ] **Step 2: Run lint**

```bash
cd frontend && npx eslint src/app/mobile-app src/features/mobile-app
```

Expected: PASS.

- [ ] **Step 3: Run full frontend checks**

```bash
cd frontend && npm run lint
cd frontend && npm run test
```

Expected: PASS.

- [ ] **Step 4: Browser check**

Open `http://localhost:3100/mobile-app/catalog`, `http://localhost:3100/mobile-app/inventory/stock`, and `http://localhost:3100/mobile-app/search`. Unauthenticated state should redirect to `/login?next=/mobile-app`; authenticated state should render mobile pages without desktop sidebar.

- [ ] **Step 5: Append AI log**

Append concise `docs/AI_LOG.md` entry with scope, files, verification, and remaining business modules.

## Self-Review

- Spec coverage: covers mobile product catalog, inventory stock, search entry, mobile cards, detail sheet, and verification. It intentionally defers create/edit/write flows.
- Placeholder scan: no unresolved placeholders. The plan uses explicit files, route names, and verification commands.
- Type consistency: route pages export `MobileCatalogPage`, `MobileStockPage`, and `MobileSearchPage`, all exported from `frontend/src/features/mobile-app/index.ts`.
