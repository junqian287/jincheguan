# Mobile Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first audit log page under `/mobile-app/settings/audit`.

**Architecture:** Reuse existing audit log API and `useAuditLogs`. Render audit stats, search, action/resource filters, and mobile cards instead of shrinking the desktop audit table.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing admin audit modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/settings/audit` route.
- Add a mobile audit page with permission gate, stats, search, action/resource filters, and audit cards.
- Keep desktop `AuditLogsPage` untouched.
- Do not implement export or advanced date-range UI in this phase.

## Files

- Create `frontend/src/app/mobile-app/audit-static.test.ts`.
- Create `frontend/src/app/mobile-app/settings/audit/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileAuditPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/audit-static.test.ts` asserting the route imports `MobileAuditPage`, does not import desktop `AuditLogsPage`, and the mobile page references `useAuditLogs(filters, canViewAudit)` plus `hasPermission(user, "audit.view")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/audit-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/settings/audit/page.tsx`.

### Task 2: Mobile Audit Page

- [ ] Create `MobileAuditPage.tsx`.
- [ ] Use `useAuditLogs(filters, canViewAudit)`.
- [ ] Render total, actor count, and resource count stats.
- [ ] Render search, action/resource filters, and mobile audit cards.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileAuditPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/settings/audit` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred export/date range features.

## Self-Review

- Spec coverage: covers mobile audit visibility and core filtering. Defers export and advanced date range to later.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileAuditPage`; hook uses existing audit log types.
