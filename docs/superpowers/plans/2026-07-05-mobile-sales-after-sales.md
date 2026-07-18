# Mobile Sales After-Sales Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first retail sales after-sales board under `/mobile-app/sales/after-sales`.

**Architecture:** Reuse existing sales return and sales exchange APIs, hooks, stats, and backend data contracts with business type fixed to `零售`. Render return/exchange tabs, summary metrics, filters, and mobile cards instead of shrinking desktop sales document pages or after-sales dialogs.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing sales return/exchange modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/sales/after-sales` route.
- Add a mobile sales after-sales page with permission gate, return/exchange segmented tabs, stats, search, customer/status filters, and mobile cards.
- Use `businessType = "零售"` for this route; wholesale after-sales remains under the later wholesale mobile route.
- Add optional query `enabled` support to sales return/exchange read hooks, keeping existing desktop callers enabled by default.
- Keep desktop sales pages and after-sales dialogs untouched.
- Do not implement create/edit/delete/void return or exchange orders in this phase.

## Files

- Create `frontend/src/app/mobile-app/sales-after-sales-static.test.ts`.
- Create `frontend/src/app/mobile-app/sales/after-sales/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileSalesAfterSalesPage.tsx`.
- Modify `frontend/src/features/sales/sales-return/hooks/useSalesReturnOrders.ts`.
- Modify `frontend/src/features/sales/sales-exchange/hooks/useSalesExchangeOrders.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/sales-after-sales-static.test.ts` asserting the route imports `MobileSalesAfterSalesPage`, does not import desktop sales pages/dialogs, and the mobile page references sales return/exchange hooks plus `hasPermission(user, "sales.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/sales-after-sales-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/sales/after-sales/page.tsx`.

### Task 2: Mobile Sales After-Sales Page

- [ ] Add optional `enabled` arguments to sales return/exchange list, stats, meta, returnable, and detail hooks.
- [ ] Create `MobileSalesAfterSalesPage.tsx`.
- [ ] Use permission-gated sales return/exchange queries with `BUSINESS_TYPE = "零售"`.
- [ ] Render return/exchange segmented tabs and summary metrics.
- [ ] Render search, customer filter, status filter, and mobile cards for both order types.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileSalesAfterSalesPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/sales/after-sales` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred write actions.

## Self-Review

- Spec coverage: covers mobile retail sales return/exchange visibility and filtering. Defers inventory-affecting mutations to later mobile forms.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileSalesAfterSalesPage`; hooks keep default enabled behavior for desktop callers.
