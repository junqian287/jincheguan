# Stock-In Approval Permissions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let clerks submit stock-in orders for approval without seeing cost/profit data, and let managers approve with prices before inventory becomes sellable.

**Architecture:** Add a stock-in approval state machine in the procurement module. Split submit and approve capabilities at the API/service layer, redact cost fields for users without cost visibility, and surface pending approval counts through the existing dashboard/todo and header bell surfaces.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Pydantic contracts, pytest, Next.js App Router, React Query, TypeScript.

---

### Task 1: Backend Stock-In State And Permissions

**Files:**
- Modify: `backend/app/shared/security/permissions.py`
- Modify: `backend/app/modules/identity/application/auth_service.py`
- Modify: `backend/app/modules/procurement/domain/stock_in.py`
- Modify: `backend/app/modules/procurement/contracts/stock_in.py`
- Modify: `backend/app/modules/procurement/application/stock_in_service.py`
- Modify: `backend/app/modules/procurement/api/stock_in_orders.py`
- Modify: `backend/tests/modules/procurement/test_stock_in.py`

- [x] Write tests for clerk submit, manager approve, reject/re-submit, duplicate frame checks, and cost redaction.
- [x] Add permission codes `purchase.submit`, `purchase.approve`, `cost.view`, and `profit.view`.
- [x] Add stock-in statuses `待审核` and `已驳回`.
- [x] Add submit, approve, and reject service methods and routes.
- [x] Preserve existing confirm routes for privileged purchase users where possible.

### Task 2: Backend Todo Count

**Files:**
- Modify: `backend/app/modules/reporting/application/dashboard_service.py`
- Modify: `backend/tests/modules/reporting/test_dashboard.py`

- [x] Count `待审核` stock-in orders as dashboard todo item `stock_in_pending_approval`.
- [x] Expose label `待审核入库单` and href `/purchase-documents?kind=stock_in&status=待审核`.

### Task 3: Frontend Permissions And Stock-In UI

**Files:**
- Modify: `frontend/src/shared/auth/types/user.ts`
- Modify: `frontend/src/shared/auth/permissions.ts`
- Modify: `frontend/src/features/procurement/stock-in/types/stock-in.ts`
- Modify: `frontend/src/features/procurement/stock-in/components/StockInOrderDialog.tsx`
- Modify: `frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`
- Modify: `frontend/src/features/procurement/documents/pages/PurchaseDocumentsPage.tsx`

- [x] Add new permission codes and role presets.
- [x] Hide cost inputs and amounts for users without `cost.view`.
- [x] Submit clerk stock-in orders as `待审核`.
- [x] Add approval action for users with `purchase.approve`.
- [x] Add reject action with required reason.

### Task 4: Header Bell Todo Entry

**Files:**
- Modify: `frontend/src/shared/layout/AppShell.tsx`
- Reuse: dashboard API/todo data if already available in layout, otherwise add a small dashboard todo query.

- [x] Replace static `12` badge with real pending todo count.
- [x] Show `待审核入库单` in the bell popover and link to the filtered purchase documents page.

### Task 5: Documentation And Verification

**Files:**
- Modify: `docs/PRODUCT_RULES.md`
- Modify: `docs/AI_LOG.md`

- [x] Document clerk submit / manager approval product rule.
- [x] Run focused backend tests.
- [x] Run frontend lint/tests for touched modules.
- [x] Check the 15 acceptance criteria one by one and record gaps if any.

### Acceptance Review

- Implemented: clerk submit to `待审核`, no sellable inventory before approval, manager approval with required unit cost, reject/re-submit with reason, cost/profit redaction, dashboard/header todo entry, pending duplicate frame-number blocking, audit logging, and generated documentation updates.
- Boundary: current stock-in order model still does not persist original label photos or per-order retail/wholesale price overrides. Approval uses the actual stock-in `unit_cost`; product sale/wholesale price maintenance remains in catalog.
