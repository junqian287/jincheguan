# Mobile Wholesale Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first wholesale board under `/mobile-app/sales/wholesale`.

**Architecture:** Reuse existing stock-out, sales return, and sales exchange APIs with business type fixed to `批发`. Render outbound/return/exchange tabs, summary metrics, filters, and mobile cards instead of shrinking desktop wholesale pages or dialogs.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing sales modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/sales/wholesale` route.
- Add a mobile wholesale page with permission gate, outbound/return/exchange tabs, stats, search, dealer/status filters, and mobile cards.
- Use `businessType = "批发"` for all queries in this route.
- Add optional query `enabled` support to stock-out read hooks, keeping existing desktop callers enabled by default.
- Reuse the already added enabled support for sales return/exchange hooks.
- Keep desktop wholesale pages and dialogs untouched.
- Do not implement wholesale outbound form, after-sales write actions, print/export, or batch operations in this phase.

## Files

- Create `frontend/src/app/mobile-app/wholesale-static.test.ts`.
- Create `frontend/src/app/mobile-app/sales/wholesale/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileWholesalePage.tsx`.
- Modify `frontend/src/features/sales/stock-out/hooks/useStockOutOrders.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/wholesale-static.test.ts` asserting the route imports `MobileWholesalePage`, does not import desktop wholesale/sales pages or dialogs, and the mobile page references stock-out, sales return, and sales exchange hooks with `BUSINESS_TYPE = "批发"`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/wholesale-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/sales/wholesale/page.tsx`.

### Task 2: Mobile Wholesale Page

- [ ] Add optional `enabled` arguments to stock-out list, stats, meta, and detail hooks.
- [ ] Create `MobileWholesalePage.tsx`.
- [ ] Use permission-gated stock-out, sales return, and sales exchange queries with `BUSINESS_TYPE = "批发"`.
- [ ] Render outbound/return/exchange segmented tabs and summary metrics.
- [ ] Render search, dealer/customer filter, status filter, and mobile cards for each order type.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileWholesalePage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/sales/wholesale` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred write actions.

## Self-Review

- Spec coverage: covers mobile wholesale visibility across outbound, return, and exchange. Defers inventory-affecting mutations to later mobile forms.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileWholesalePage`; stock-out hooks keep default enabled behavior for desktop callers.
