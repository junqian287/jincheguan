# Mobile Inspection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first inspection and plate module under `/mobile-app/inspection`.

**Architecture:** Reuse the existing inspection APIs, hooks, and backend validation. Render pending inspection vehicles, inspection tasks, and plate vehicles as mobile cards with segmented tabs and search instead of shrinking the desktop tables and dialogs.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing inspection API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/inspection` route.
- Add a mobile inspection page with permission gate, three tabs, pending vehicle cards, inspection task cards, and plate vehicle cards.
- Add optional query `enabled` support to inspection read hooks, keeping the default enabled for existing desktop callers.
- Keep desktop `InspectionPage` and `InspectionTaskDialog` untouched.
- Do not implement create task, submit result, plate schedule, plate number, shipment, or revert actions in this phase.

## Files

- Create `frontend/src/app/mobile-app/inspection/page.tsx`.
- Create `frontend/src/app/mobile-app/inspection-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileInspectionPage.tsx`.
- Modify `frontend/src/features/inspection/hooks/useInspection.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/inspection-static.test.ts` asserting the route imports `MobileInspectionPage`, does not import desktop `InspectionPage`, and the mobile page references inspection read hooks plus `hasPermission(user, "inspection.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/inspection-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/inspection/page.tsx`.

### Task 2: Mobile Inspection Page

- [ ] Add optional `enabled` arguments to `usePendingInspectionVehicles`, `useInspectionTasks`, `useInspectionTask`, and `usePlateVehicles`.
- [ ] Create `MobileInspectionPage.tsx`.
- [ ] Use `usePendingInspectionVehicles(pendingSearch, canManageInspection)`, `useInspectionTasks(canManageInspection)`, and `usePlateVehicles(plateSearch, canManageInspection)`.
- [ ] Render pending/task/plate segmented tabs and summary metrics.
- [ ] Render mobile cards for pending vehicles, tasks, and plate vehicles.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileInspectionPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/inspection` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred action features.

## Self-Review

- Spec coverage: covers mobile inspection/plate viewing, search, tabs, and permission gating. Defers write actions to later mobile forms.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileInspectionPage`; hooks use existing inspection types and query keys.
