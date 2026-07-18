# Dashboard Sales Metrics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Adjust the dashboard hero and trend chart so revenue and sold-vehicle counts come from confirmed sales stock-out orders, while net amounts continue to come from financial records.

**Architecture:** Extend the dashboard API with sales-specific summary and trend fields instead of overloading finance trend data. The frontend will render the hero as daily turnover, the four mini metrics as net-period comparison, and the chart as single-series sold quantity.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic contracts, Next.js React, TypeScript.

---

### Task 1: Backend Sales Metrics

**Files:**
- Modify: `backend/app/modules/reporting/contracts/dashboard.py`
- Modify: `backend/app/modules/reporting/application/dashboard_service.py`
- Test: `backend/tests/modules/reporting/test_dashboard.py`

- [ ] **Step 1: Write failing backend tests**
  - Add helpers for creating an account and confirming a sales stock-out order.
  - Extend `test_dashboard_overview_returns_real_metrics` to assert:
    - `hero.today_sales_amount` equals the confirmed stock-out order amount.
    - `hero.yesterday_net`, `hero.today_net`, `hero.month_net`, and `hero.previous_month_net` come from finance records.
    - `sales_monthly_trend` has 12 points for January through December.
    - The current month and current week trend points count confirmed sold quantity.
    - A draft stock-out order is not counted in sales amount or sold quantity.

- [ ] **Step 2: Verify backend test fails**
  - Run: `cd backend && .venv/bin/python -m pytest tests/modules/reporting/test_dashboard.py::test_dashboard_overview_returns_real_metrics -q`
  - Expected: FAIL because dashboard hero and sales trend fields are missing.

- [ ] **Step 3: Implement backend fields**
  - Add `today_sales_amount`, `yesterday_net`, and sales trend response fields to the dashboard contract.
  - Add SQL aggregation over `StockOutOrder` where `status == "已出库"` for daily turnover, 12-month quantity trend, and current-week quantity trend.
  - Keep financial net metrics sourced from `FinancialRecord`.

- [ ] **Step 4: Verify backend tests pass**
  - Run: `cd backend && .venv/bin/python -m pytest tests/modules/reporting/test_dashboard.py -q`

### Task 2: Frontend Dashboard Rendering

**Files:**
- Modify: `frontend/src/features/reporting/types/dashboard.ts`
- Modify: `frontend/src/features/reporting/pages/DashboardPage.tsx`
- Test: `frontend/src/features/reporting/pages/DashboardPage.test.ts`

- [ ] **Step 1: Write failing frontend tests**
  - Assert the hero label is `本日营业额` and value reads `data.hero.today_sales_amount`.
  - Assert the four mini metrics are `本日净额`, `本月净额`, `昨日净额`, `上月净额`.
  - Assert the chart uses `sales_monthly_trend`, `sales_weekly_trend`, and `sold_quantity`.
  - Assert income/expense legend copy is removed from the chart.

- [ ] **Step 2: Verify frontend test fails**
  - Run: `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`
  - Expected: FAIL because the page still renders finance income/expense chart code.

- [ ] **Step 3: Implement frontend rendering**
  - Update dashboard types for the new API fields.
  - Use sales trend arrays for the chart.
  - Replace dual income/expense bars with one sold-quantity bar per period.
  - Show the backend week period label next to `本周`.

- [ ] **Step 4: Verify frontend checks pass**
  - Run: `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`
  - Run: `cd frontend && npx eslint src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts src/features/reporting/types/dashboard.ts`

### Task 3: Final Verification

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Browser verification**
  - Open `http://localhost:3100/dashboard`.
  - Confirm the page shows `本日营业额`, the four requested net metrics, and a sold-quantity chart.

- [ ] **Step 2: Record work log**
  - Add a short `docs/AI_LOG.md` entry with changed scope, verification, and remaining risk.

- [ ] **Step 3: Diff hygiene**
  - Run: `git diff --check -- backend/app/modules/reporting/application/dashboard_service.py backend/app/modules/reporting/contracts/dashboard.py backend/tests/modules/reporting/test_dashboard.py frontend/src/features/reporting/types/dashboard.ts frontend/src/features/reporting/pages/DashboardPage.tsx frontend/src/features/reporting/pages/DashboardPage.test.ts docs/AI_LOG.md docs/superpowers/plans/2026-07-02-dashboard-sales-metrics.md`
