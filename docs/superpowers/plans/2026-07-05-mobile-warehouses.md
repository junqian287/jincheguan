# Mobile Warehouses Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first warehouse management page under `/mobile-app/settings/warehouses`.

**Architecture:** Reuse existing warehouse APIs, hooks, mutations, and backend validation. Render warehouse stats, search, mobile cards, and create/edit form instead of shrinking the desktop warehouse table.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing warehouse modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/settings/warehouses` route.
- Add a mobile warehouse page with permission gate, stats, search, warehouse cards, and create/edit form.
- Support creating and updating warehouses with existing `WarehousePayload`.
- Keep desktop `WarehouseManagementPage` untouched.
- Do not implement delete in this phase.

## Files

- Create `frontend/src/app/mobile-app/warehouses-static.test.ts`.
- Create `frontend/src/app/mobile-app/settings/warehouses/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileWarehousesPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/warehouses-static.test.ts` asserting the route imports `MobileWarehousesPage`, does not import desktop `WarehouseManagementPage`, and the mobile page references warehouse hooks plus `hasPermission(user, "warehouses.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/warehouses-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/settings/warehouses/page.tsx`.

### Task 2: Mobile Warehouse Page

- [ ] Create `MobileWarehousesPage.tsx`.
- [ ] Use `useWarehouses(search, canManageWarehouses)`, `useCreateWarehouse`, and `useUpdateWarehouse`.
- [ ] Render total/enabled/default stats.
- [ ] Render search and warehouse cards.
- [ ] Render create/edit form with name, contact, phone, address, status, default flag, and remark.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileWarehousesPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/settings/warehouses` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred delete action.

## Self-Review

- Spec coverage: covers mobile warehouse viewing and basic maintenance. Defers delete to avoid high-risk mobile destructive action.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileWarehousesPage`; hooks use existing warehouse types and payloads.
