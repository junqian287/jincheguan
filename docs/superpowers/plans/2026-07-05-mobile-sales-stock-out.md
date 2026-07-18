# Mobile Sales Stock-Out Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first sales stock-out module under `/mobile-app/sales/stock-out`.

**Architecture:** Reuse the existing sales stock-out API, hooks, types, and backend validation. Add mobile-specific route and page components that use customer-first, warehouse-aware, frame-number-aware controls instead of the desktop order dialog/table.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing sales stock-out API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/sales/stock-out` route.
- Add a mobile sales stock-out page with stats, recent orders, customer/warehouse/account/vehicle/color/frame/price fields, plate handling choice, and confirm action.
- Keep desktop sales pages and dialogs unchanged.
- Do not implement mobile sales return/exchange in this phase.

## Files

- Create `frontend/src/app/mobile-app/sales/stock-out/page.tsx`.
- Create `frontend/src/app/mobile-app/sales-stock-out-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileSalesStockOutPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/sales-stock-out-static.test.ts` that asserts the route imports `MobileSalesStockOutPage`, does not import desktop `StockOutPageContent` or `StockOutOrderDialog`, and the mobile page references `confirmNewStockOutOrder`, `fetchStockOutFrameOptions`, and `plate_handling_type`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/sales-stock-out-static.test.ts`; expected failure because files do not exist.
- [ ] Create `frontend/src/app/mobile-app/sales/stock-out/page.tsx` that renders `MobileSalesStockOutPage`.

### Task 2: Mobile Sales Stock-Out Page

- [ ] Create `MobileSalesStockOutPage.tsx`.
- [ ] Fetch `useStockOutMeta("零售")`, `useStockOutStats("零售")`, `useStockOutOrders({ outbound_type: "零售", limit: 5 })`.
- [ ] Use customer-first interaction: customer must be selected before account, warehouse, product, frame, or confirm.
- [ ] Load vehicle options with `fetchStockOutVehicleOptions(search)` and product/color options with `fetchStockOutProductOptions(vehicleId)`.
- [ ] Load available frame numbers with `fetchStockOutFrameOptions(skuId, warehouseName)`.
- [ ] Confirm one mobile stock-out payload through `confirmNewStockOutOrder`, including `outbound_type: "零售"`, customer, account, handler, warehouse, selected frame number, price, received amount, and `vehicle_unit_inputs` with `plate_handling_type`.

### Task 3: Verification and Log

- [ ] Export `MobileSalesStockOutPage` from `frontend/src/features/mobile-app/index.ts`.
- [ ] Run focused tests for mobile app and sales stock-out.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/sales/stock-out` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and remaining modules.

## Self-Review

- Spec coverage: covers mobile sales stock-out entry, customer-first flow, warehouse-aware frame selection, plate handling, and confirmed write path. It intentionally defers mobile return/exchange.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileSalesStockOutPage`; API payload fields match `StockOutUpsertPayload` and `StockOutOrderItemInput`.
