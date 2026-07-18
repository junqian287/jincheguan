# Mobile Vehicle Status Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first vehicle status module under `/mobile-app/vehicle-status`.

**Architecture:** Reuse the existing vehicle status reporting API and types. Render each sold vehicle as a mobile progress card with search and step filtering instead of shrinking the desktop process table and action drawer.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing vehicle-status API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/vehicle-status` route.
- Add a mobile vehicle status page with permission gate, search, step filter, status metrics, and vehicle progress cards.
- Add optional query `enabled` support to `useVehicleStatus`, keeping the default enabled for existing desktop callers.
- Keep desktop `VehicleStatusPage` and `VehicleStatusActionDrawer` untouched.
- Do not implement owner binding, inspection dispatch, result submission, plate recording, or revert actions in this phase.

## Files

- Create `frontend/src/app/mobile-app/vehicle-status/page.tsx`.
- Create `frontend/src/app/mobile-app/vehicle-status-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileVehicleStatusPage.tsx`.
- Modify `frontend/src/features/vehicle-status/hooks/useVehicleStatus.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/vehicle-status-static.test.ts` asserting the route imports `MobileVehicleStatusPage`, does not import desktop `VehicleStatusPage`, and the mobile page references `useVehicleStatus` plus `hasPermission(user, "sales.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/vehicle-status-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/vehicle-status/page.tsx`.

### Task 2: Mobile Vehicle Status Page

- [ ] Add optional `enabled` argument to `useVehicleStatus`.
- [ ] Create `MobileVehicleStatusPage.tsx`.
- [ ] Use `useVehicleStatus(vehicleStatusFilters, canManageVehicleStatus)`.
- [ ] Render search, step filter, total/done/issue/current metrics, and progress cards.
- [ ] Each card shows vehicle, frame number, customer, outbound order, payment/profile/inspection/plate/completion states, and blocking reasons.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileVehicleStatusPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/vehicle-status` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred action features.

## Self-Review

- Spec coverage: covers mobile vehicle status viewing, search, step filter, progress states, and permission gating. Defers write actions to a later mobile action drawer.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileVehicleStatusPage`; list query uses `VehicleStatusFilters`.
