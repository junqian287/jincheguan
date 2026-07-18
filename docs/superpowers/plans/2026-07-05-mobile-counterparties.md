# Mobile Counterparties Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first counterparties module under `/mobile-app/counterparties`.

**Architecture:** Reuse the existing counterparties API, hooks, types, and backend validation. Render customers, suppliers, dealers, inspectors, and inspection sites as mobile cards with quick create/edit forms instead of shrinking the desktop table and dialogs.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing partners API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/counterparties` route.
- Add a mobile counterparties page with permission gate, role/status/search filters, cards, quick call/copy actions, and create/edit form.
- Add optional query `enabled` support to `useCounterparties`, keeping the default enabled for existing desktop callers.
- Keep desktop `CounterpartiesPage` untouched.
- Do not implement delete, attachment upload, ID card image upload, financial statement dialog, or bulk operations in this phase.

## Files

- Create `frontend/src/app/mobile-app/counterparties/page.tsx`.
- Create `frontend/src/app/mobile-app/counterparties-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileCounterpartiesPage.tsx`.
- Modify `frontend/src/features/partners/hooks/useCounterparties.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/counterparties-static.test.ts` asserting the route imports `MobileCounterpartiesPage`, does not import desktop `CounterpartiesPage`, and the mobile page references `useCounterparties`, `useCreateCounterparty`, `useUpdateCounterparty`, and `hasPermission(user, "counterparties.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/counterparties-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/counterparties/page.tsx`.

### Task 2: Mobile Counterparties Page

- [ ] Add optional `enabled` argument to `useCounterparties`.
- [ ] Create `MobileCounterpartiesPage.tsx`.
- [ ] Use `useCounterparties(counterpartyFilters, canManageCounterparties)` so unauthorized users do not fire the list request.
- [ ] Render total/customer/supplier/dealer stats from the current page result.
- [ ] Render search, role filter, and status filter with mobile controls.
- [ ] Render cards with roles, subject type, status, contact, phone, address, ID card number, and remark.
- [ ] Render phone actions as `tel:` links and copy buttons when phone exists.
- [ ] Render create/edit form with subject type, name, roles, contact, phone, address, ID card number, status, and remark.
- [ ] Submit through `useCreateCounterparty` or `useUpdateCounterparty`; close the form after success.

### Task 3: Verification and Log

- [ ] Export `MobileCounterpartiesPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/counterparties` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred counterparties features.

## Self-Review

- Spec coverage: covers mobile counterparties list, filters, create/edit, role/status management, phone actions, and permission gating. Defers attachments, delete, and statements.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileCounterpartiesPage`; form payload uses `CounterpartyPayload`; list query uses `CounterpartyFilters`.
