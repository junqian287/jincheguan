# Brand Master Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make brand a catalog master-data resource so brands can be created before color groups or products.

**Architecture:** Add `catalog_brands` in the `catalog` module, expose thin FastAPI routes backed by `BrandService`, and make vehicles/color groups validate against active brands. Keep existing order and finance `brand` fields as historical snapshots.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Alembic, Pydantic, pytest, Next.js, React Query, TypeScript.

---

### Task 1: Backend Brand Master Data

**Files:**
- Create: `backend/app/modules/catalog/domain/brand.py`
- Create: `backend/app/modules/catalog/contracts/brand.py`
- Create: `backend/app/modules/catalog/application/brand_service.py`
- Create: `backend/app/modules/catalog/api/brands.py`
- Create: `backend/tests/modules/catalog/test_brands.py`
- Modify: `backend/app/modules/catalog/domain/__init__.py`
- Modify: `backend/app/modules/catalog/contracts/__init__.py`
- Modify: `backend/app/modules/catalog/application/__init__.py`
- Modify: `backend/app/modules/catalog/api/__init__.py`
- Modify: `backend/app/bootstrap/api_router.py`

- [ ] Write tests for create/list/update/delete/status and product/color-group references.
- [ ] Run `cd backend && pytest backend/tests/modules/catalog/test_brands.py -q` and confirm missing route/model failures.
- [ ] Implement brand ORM, contracts, service, API, and route registration.
- [ ] Re-run brand tests until green.

### Task 2: Enforce Brands In Vehicles And Color Groups

**Files:**
- Modify: `backend/app/modules/catalog/application/vehicle_service.py`
- Modify: `backend/app/modules/catalog/application/color_group_service.py`
- Modify: `backend/tests/helpers.py`
- Modify: `backend/tests/modules/catalog/test_vehicles.py`
- Modify: `backend/tests/modules/catalog/test_color_groups.py`

- [ ] Add tests showing vehicles and color groups reject missing or disabled brands.
- [ ] Run catalog tests and confirm the new tests fail for the expected reason.
- [ ] Reuse `BrandService.ensure_active_brand` from vehicle and color-group writes.
- [ ] Update helpers to create active brands before color groups.
- [ ] Re-run catalog tests until green.

### Task 3: Migration

**Files:**
- Create: `backend/alembic/versions/0077_add_catalog_brands.py`

- [ ] Add migration creating `catalog_brands`.
- [ ] Backfill distinct brands from `vehicles.brand` and `color_groups.brand`.
- [ ] Keep order, finance, procurement, and sales brand snapshots unchanged.
- [ ] Run migration revision tests.

### Task 4: Frontend Brand Management

**Files:**
- Create: `frontend/src/features/catalog/brands/api/brands.ts`
- Create: `frontend/src/features/catalog/brands/hooks/useBrands.ts`
- Create: `frontend/src/features/catalog/brands/types/brand.ts`
- Create: `frontend/src/features/catalog/brands/pages/BrandsPage.tsx`
- Create: `frontend/src/features/catalog/brands/index.ts`
- Create: `frontend/src/app/(app)/reference/brands/page.tsx`
- Modify: `frontend/src/shared/layout/navigationConfig.ts`
- Modify: `frontend/src/shared/layout/AppShell.tsx`

- [ ] Implement brand API hooks using existing feature-local API patterns.
- [ ] Add a compact brand management page with create/edit/status/delete actions.
- [ ] Add `资料 -> 品牌管理` route and breadcrumbs.

### Task 5: Frontend Integration

**Files:**
- Modify: `frontend/src/features/catalog/inventory/api/vehicles.ts`
- Modify: `frontend/src/features/catalog/inventory/hooks/useVehicles.ts`
- Modify: `frontend/src/features/catalog/inventory/components/VehicleDrawer.tsx`
- Modify: `frontend/src/features/catalog/color-groups/pages/ColorGroupsPage.tsx`

- [ ] Change brand options to use brand master data while keeping legacy `fetchBrands` shape for callers.
- [ ] Add quick-create brand support in vehicle drawer and color-group dialog.
- [ ] Ensure switching brand clears incompatible color group and selected colors.

### Task 6: Verification And Log

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] Run `cd backend && pytest backend/tests/modules/catalog/test_brands.py backend/tests/modules/catalog/test_color_groups.py backend/tests/modules/catalog/test_vehicles.py`.
- [ ] Run `cd frontend && npm run lint`.
- [ ] If feasible, run broader backend tests touched by brand option consumers.
- [ ] Update `docs/AI_LOG.md` with scope, result, verification, and residual risk.
