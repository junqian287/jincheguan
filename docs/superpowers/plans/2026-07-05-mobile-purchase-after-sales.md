# Mobile Purchase After-Sales Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first purchase after-sales board under `/mobile-app/purchase/after-sales`.

**Architecture:** Reuse existing purchase return and purchase exchange APIs, hooks, stats, and backend data contracts. Render return/exchange tabs, summary metrics, filters, and mobile cards instead of shrinking the desktop purchase document center or after-sales dialogs.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing purchase return/exchange modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/purchase/after-sales` route.
- Add a mobile purchase after-sales page with permission gate, return/exchange segmented tabs, stats, search, supplier/status filters, and mobile cards.
- Add optional query `enabled` support to purchase return/exchange read hooks, keeping existing desktop callers enabled by default.
- Keep desktop `PurchaseReturnPage`, `PurchaseExchangePage`, `PurchaseDocumentsPage`, and after-sales dialogs untouched.
- Do not implement create/edit/delete/void return or exchange orders in this phase.

## Files

- Create `frontend/src/app/mobile-app/purchase-after-sales-static.test.ts`.
- Create `frontend/src/app/mobile-app/purchase/after-sales/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobilePurchaseAfterSalesPage.tsx`.
- Modify `frontend/src/features/procurement/purchase-return/hooks/usePurchaseReturnOrders.ts`.
- Modify `frontend/src/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/purchase-after-sales-static.test.ts` asserting the route imports `MobilePurchaseAfterSalesPage`, does not import desktop purchase pages/dialogs, and the mobile page references purchase return/exchange hooks plus `hasPermission(user, "purchase.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/purchase-after-sales-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/purchase/after-sales/page.tsx`.

### Task 2: Mobile Purchase After-Sales Page

- [ ] Add optional `enabled` arguments to purchase return/exchange list, stats, meta, and detail hooks.
- [ ] Create `MobilePurchaseAfterSalesPage.tsx`.
- [ ] Use permission-gated purchase return/exchange queries.
- [ ] Render return/exchange segmented tabs and summary metrics.
- [ ] Render search, supplier filter, status filter, and mobile cards for both order types.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobilePurchaseAfterSalesPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/purchase/after-sales` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred write actions.

## Self-Review

- Spec coverage: covers mobile purchase return/exchange visibility and filtering. Defers inventory-affecting mutations to later mobile forms.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobilePurchaseAfterSalesPage`; hooks keep default enabled behavior for desktop callers.
