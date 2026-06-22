# Performance Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve observable and user-facing performance for the main operating workflows without changing inventory, finance, or permission semantics.

**Architecture:** Start with API timing logs and narrow regression tests, then optimize read-heavy reporting/list endpoints and frontend request behavior. Keep write flows synchronous and transaction-bound; use caching only for read-only aggregates or metadata with company-scoped keys.

**Tech Stack:** FastAPI, SQLAlchemy asyncio, PostgreSQL, Redis-ready settings, Next.js App Router, React Query, pytest, ESLint.

---

### Task 1: API Request Timing Observability

**Files:**
- Modify: `backend/app/shared/config/settings.py`
- Modify: `backend/app/bootstrap/application.py`
- Test: `backend/tests/shared/config/test_config.py`
- Test: `backend/tests/bootstrap/test_application.py`

- [x] Add `API_SLOW_REQUEST_THRESHOLD_MS` setting with a development-safe default.
- [x] Add a FastAPI middleware that logs `api_request` for slow requests and `api_request_error` for unhandled request failures.
- [x] Verify middleware does not consume response bodies or change status codes.

### Task 2: Vehicle Status Read Path

**Files:**
- Modify: `backend/app/modules/reporting/application/vehicle_status_service.py`
- Test: `backend/tests/modules/reporting/test_vehicle_status.py`

- [x] Preserve current response contract and step semantics.
- [x] Push pagination into the initial outbound unit query when no step filter is present.
- [x] Keep step-filtered requests correct by applying the existing derived-step filter before slicing.
- [x] Add a regression test proving unfiltered pagination returns the requested page and avoids loading unrelated rows.

### Task 3: Dashboard Query Fan-Out

**Files:**
- Modify: `backend/app/modules/reporting/application/dashboard_service.py`
- Test: `backend/tests/modules/reporting/test_dashboard.py`

- [x] Replace per-document sequential todo counts with a single owner-scoped aggregate query.
- [x] Replace sequential recent-document fetches with a single owner-scoped union query while preserving final sort order.
- [x] Keep all counts owner-scoped and status-compatible.

### Task 4: Frontend Request Behavior

**Files:**
- Modify: `frontend/src/features/sales/stock-out/hooks/useStockOutOrders.ts`
- Modify: `frontend/src/features/vehicle-status/hooks/useVehicleStatus.ts`
- Modify: `frontend/src/features/reporting/hooks/useProfit.ts`

- [x] Increase stale time for read-heavy reports and vehicle status to reduce refetch churn.
- [x] Narrow stock-out invalidation so drafts do not evict vehicle option caches unnecessarily.
- [x] Keep confirmed stock-out invalidation broad enough to refresh inventory-affecting views.

### Task 5: Documentation And Verification

**Files:**
- Modify: `docs/AI_LOG.md`

- [x] Record scope, result, verification, and remaining risks in `docs/AI_LOG.md`.
- [x] Run focused backend tests for reporting and observability changes.
- [x] Run frontend lint or focused TypeScript-compatible lint command.
