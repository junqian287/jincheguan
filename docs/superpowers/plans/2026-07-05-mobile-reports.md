# Mobile Reports Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first reporting module under `/mobile-app/reports`.

**Architecture:** Reuse the existing dashboard and profit read APIs. Render the mobile page as operating summary cards, compact sales trend, risk/todo lists, recent documents, and a monthly profit snapshot instead of shrinking desktop charts and tables.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing reporting API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/reports` route.
- Add a mobile reports page with business overview, sales trend toggle, inventory risk, pending todo, recent documents, and profit summary/cards.
- Use permission-gated queries: `finance.manage` unlocks dashboard overview; `profit.view` unlocks profit summary and recent profit lines.
- Keep desktop `DashboardPage` and `ProfitPage` untouched.
- Do not implement export, print, custom BI charts, or full profit-table pagination in this phase.

## Files

- Create `frontend/src/app/mobile-app/reports/page.tsx`.
- Create `frontend/src/app/mobile-app/reports-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileReportsPage.tsx`.
- Modify `frontend/src/features/reporting/hooks/useProfit.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/reports-static.test.ts` asserting the route imports `MobileReportsPage`, does not import desktop reporting pages, and the mobile page references `useDashboardOverview`, `useProfitSummary`, `useProfitLines`, and permission-gated queries.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/reports-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/reports/page.tsx`.

### Task 2: Mobile Reports Page

- [ ] Create `MobileReportsPage.tsx`.
- [ ] Use `useDashboardOverview(canViewDashboard)` for operating overview.
- [ ] Add optional `enabled` arguments to `useProfitSummary` and `useProfitLines`, keeping the default enabled for existing desktop callers.
- [ ] Use profit filters for the current month and call `useProfitSummary` / `useProfitLines` only when `profit.view` is present.
- [ ] Render top metric cards for today's sales, month net, stock count/value, unsettled amount, and warning counts.
- [ ] Render a monthly/weekly sales trend segmented control and phone-sized rows/bars.
- [ ] Render todo/risk/recent-document cards from dashboard data.
- [ ] Render profit summary and recent profit lines as cards; no horizontal table.
- [ ] Render clear no-permission and load-error states.

### Task 3: Verification and Log

- [ ] Export `MobileReportsPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/reports` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred reporting features.

## Self-Review

- Spec coverage: covers mobile reporting entry, business dashboard, profit snapshot, permission gating, and phone-specific rendering. Defers exports and full desktop table behavior.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileReportsPage`; dashboard uses `DashboardOverview`; profit uses `ProfitFilters`.
