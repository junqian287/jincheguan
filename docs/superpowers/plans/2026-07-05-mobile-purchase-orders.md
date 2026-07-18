# Mobile Purchase Orders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first purchase order workspace under `/mobile-app/purchase/orders`.

**Architecture:** Reuse the existing purchase order APIs, hooks, mutations, and backend validation. Render status metrics, filters, recent purchase order cards, and a single-line quick order form for mobile use instead of shrinking the desktop order form or purchase document table.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing purchase order modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/purchase/orders` route.
- Add a mobile purchase order page with permission gate, stats, status/search filters, recent order cards, and a quick one-item order form.
- Support saving a quick order as draft and confirming a new quick order.
- Add optional query `enabled` support to purchase order read hooks, keeping existing desktop callers enabled by default.
- Keep desktop `PurchaseOrderPage`, `PurchaseDocumentsPage`, and `PurchaseOrderDialog` untouched.
- Do not implement multi-line editing, existing-order editing, draft deletion, print/export, inbound marking, purchase return, or purchase exchange in this phase.

## Files

- Create `frontend/src/app/mobile-app/purchase/orders/page.tsx`.
- Create `frontend/src/app/mobile-app/purchase-orders-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobilePurchaseOrdersPage.tsx`.
- Modify `frontend/src/features/procurement/purchase-order/hooks/usePurchaseOrders.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/purchase-orders-static.test.ts` asserting the route imports `MobilePurchaseOrdersPage`, does not import desktop purchase pages/dialogs, and the mobile page references purchase order hooks plus `hasPermission(user, "purchase.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/purchase-orders-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/purchase/orders/page.tsx`.

### Task 2: Mobile Purchase Order Page

- [ ] Add optional `enabled` arguments to `usePurchaseOrders`, `usePurchaseOrderStats`, `usePurchaseOrderMeta`, and `usePurchaseOrder`.
- [ ] Create `MobilePurchaseOrdersPage.tsx`.
- [ ] Use `usePurchaseOrders(filters, canManagePurchase)`, `usePurchaseOrderStats(canManagePurchase)`, and `usePurchaseOrderMeta(canManagePurchase)`.
- [ ] Render status metrics, search, status filter, and recent purchase order cards.
- [ ] Render a quick one-line order form using `meta.product_options`.
- [ ] Support `useCreatePurchaseOrderDraft` and `useConfirmNewPurchaseOrder`.
- [ ] Render no-permission, loading, empty, error, and last-saved states.

### Task 3: Verification and Log

- [ ] Export `MobilePurchaseOrdersPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/purchase/orders` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred advanced purchase document features.

## Self-Review

- Spec coverage: covers mobile purchase order viewing, filtering, status metrics, and quick create/confirm. Defers complex purchase document operations to later dedicated mobile phases.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobilePurchaseOrdersPage`; hooks keep default enabled behavior for desktop callers.
