# Mobile Finance Records Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first finance records module under `/mobile-app/finance/records`.

**Architecture:** Reuse existing financial records API, types, and backend validation. Render finance as mobile summary cards, quick receipt/payment form, and recent record cards instead of shrinking the desktop finance table.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing finance API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/finance/records` route.
- Add a mobile finance records page with monthly stats, quick income/expense creation, filters, and recent records.
- Use permission-gated queries so users without `finance.manage` do not fire finance API requests.
- Keep desktop finance pages untouched.
- Do not implement statement export, aging report, payment voucher uploads, or linked order detail viewing in this phase.

## Files

- Create `frontend/src/app/mobile-app/finance/records/page.tsx`.
- Create `frontend/src/app/mobile-app/finance-records-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileFinanceRecordsPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/finance-records-static.test.ts` asserting the route imports `MobileFinanceRecordsPage`, does not import desktop `FinancePage`, and the mobile page references `fetchFinancialStats`, `fetchFinancialMeta`, `fetchFinancialRecords`, and `createFinancialRecord`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/finance-records-static.test.ts`; expected failure because files do not exist.
- [ ] Create route wrapper `frontend/src/app/mobile-app/finance/records/page.tsx`.

### Task 2: Mobile Finance Page

- [ ] Create `MobileFinanceRecordsPage.tsx`.
- [ ] Use `useQuery` with existing finance API functions and `enabled: canManageFinance`.
- [ ] Render monthly income, expense, net, and unsettled amount cards.
- [ ] Render a quick receipt/payment form with entry type, category, counterparty, account, payment method, settlement status, amount, and remark.
- [ ] Submit `createFinancialRecord` payload with `related_order_type: "无"` and invalidate finance query keys.
- [ ] Render recent financial record cards with type, category, counterparty, account, status, amount, and occurred date.

### Task 3: Verification and Log

- [ ] Export `MobileFinanceRecordsPage`.
- [ ] Run focused mobile tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/finance/records` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and remaining modules.

## Self-Review

- Spec coverage: covers mobile finance summary, income/expense creation, recent records, and permission gating. Defers advanced finance reports/export/upload to later phases.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: payload uses `FinancialRecordPayload`; route imports `MobileFinanceRecordsPage`.
