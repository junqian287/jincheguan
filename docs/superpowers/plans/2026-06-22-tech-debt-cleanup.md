# Jincheguan Tech Debt Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clear the current highest-priority technical debt by fixing brand-master-data regressions, refreshing generated docs, and recording the verified result.

**Architecture:** Keep the public catalog API strict: products and color groups still require an enabled brand. Make AI write tools user-friendly by creating the missing brand through `BrandService` before they call the existing strict catalog services. Direct API tests should prepare brand master data explicitly through the shared test helper.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest, Next.js, npm scripts, repository docs generators.

---

### Task 1: Lock Down The Regression

**Files:**
- Inspect: `backend/app/modules/catalog/application/brand_service.py`
- Inspect: `backend/app/modules/catalog/application/color_group_service.py`
- Inspect: `backend/app/modules/assistant/application/draft_agent_service.py`
- Inspect: `backend/tests/helpers.py`
- Test: `backend/tests/modules/assistant/test_stock_in_agent.py`
- Test: `backend/tests/modules/procurement/test_stock_in.py`

- [ ] **Step 1: Run the focused AI regression**

Run:
```bash
cd backend
.venv/bin/python -m pytest tests/modules/assistant/test_stock_in_agent.py::test_main_agent_creates_color_group_after_confirmation -q
```

Expected before fix: FAIL with `品牌不存在，请先创建品牌`.

- [ ] **Step 2: Run the focused direct API fixture regression**

Run:
```bash
cd backend
.venv/bin/python -m pytest tests/modules/procurement/test_stock_in.py::test_stock_in_vehicle_options_include_battery_and_accessory_products -q
```

Expected before fix: FAIL because the test creates a battery product with a brand that has not been inserted into `catalog_brands`.

### Task 2: Fix Direct API Test Data

**Files:**
- Modify: `backend/tests/modules/procurement/test_stock_in.py`
- Modify: `backend/tests/modules/procurement/test_purchase_order.py`
- Modify: `backend/tests/modules/sales/test_stock_out.py`
- Reuse: `backend/tests/helpers.py`

- [ ] **Step 1: Import `create_brand` beside `with_color_group`**

Use:
```python
from tests.helpers import create_brand, with_color_group
```

- [ ] **Step 2: Create brand master data inside non-vehicle product helpers**

Before direct `POST /api/v1/vehicles` calls for battery/accessory products, call:
```python
await create_brand(client, "品牌名称")
```

Use the exact brand name already present in the payload: `超威`, `原厂件`, or `天能`.

- [ ] **Step 3: Verify focused direct API tests pass**

Run:
```bash
cd backend
.venv/bin/python -m pytest tests/modules/procurement/test_stock_in.py::test_stock_in_vehicle_options_include_battery_and_accessory_products tests/modules/procurement/test_purchase_order.py::test_purchase_order_meta_uses_lazy_vehicle_and_product_options tests/modules/sales/test_stock_out.py::test_stock_out_vehicle_options_include_battery_products -q
```

Expected after fix: PASS.

### Task 3: Fix AI Brand Creation Flow

**Files:**
- Modify: `backend/app/modules/assistant/application/draft_agent_service.py`
- Test: `backend/tests/modules/assistant/test_stock_in_agent.py`

- [ ] **Step 1: Add a small helper in `DraftAgentService`**

Add a private async helper that takes a normalized brand name, lists brands with `status="全部"`, creates the brand if missing, and re-enables it if it is stopped:
```python
async def _ensure_writable_brand(self, brand: str) -> str:
    service = BrandService(self.db, self.current_user)
    existing = next(
        (item for item in await service.list_brands(status="全部") if item.name.casefold() == brand.casefold()),
        None,
    )
    if existing is None:
        created = await service.create_brand(BrandCreate(name=brand))
        return created.name
    if existing.status != "启用":
        updated = await service.update_brand(existing.id, BrandUpdate(status="启用"))
        return updated.name
    return existing.name
```

- [ ] **Step 2: Use the helper before AI product creation**

In `create_product`, after required field validation and before color-group/product creation, normalize `brand` by calling `_ensure_writable_brand`.

- [ ] **Step 3: Use the helper before AI color-group creation**

In `create_color_group`, after required field validation and before `ColorGroupService.create_color_group`, normalize `brand` by calling `_ensure_writable_brand`.

- [ ] **Step 4: Verify focused AI tests pass**

Run:
```bash
cd backend
.venv/bin/python -m pytest tests/modules/assistant/test_stock_in_agent.py::test_main_agent_creates_color_group_after_confirmation tests/modules/assistant/test_stock_in_agent.py::test_main_agent_creates_vehicle_product_from_message tests/modules/assistant/test_stock_in_agent.py::test_main_agent_write_tool_is_idempotent_within_conversation -q
```

Expected after fix: PASS.

### Task 4: Refresh Generated Docs And Log

**Files:**
- Modify: `docs/generated/api-routes.md`
- Modify: `docs/generated/db-schema.md`
- Modify: `docs/generated/frontend-routes.md`
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Regenerate docs**

Run:
```bash
python3 scripts/generate_docs.py
```

- [ ] **Step 2: Append a short AI log entry**

Append one entry dated `2026-06-22 HH:mm +08:00` stating:
- scope: brand master data regression cleanup
- change: AI write tools now ensure brand master data; direct API tests create brand fixtures; generated docs refreshed
- verification: list the final commands actually run
- remaining: mention any skipped or unavailable verification

### Task 5: Final Verification

**Files:**
- Verify all touched files.

- [ ] **Step 1: Run backend full test suite**

Run:
```bash
cd backend
.venv/bin/python -m pytest -q
```

Expected: no failures.

- [ ] **Step 2: Run frontend checks**

Run:
```bash
cd frontend
npm run test
npm run lint
```

Expected: both exit 0.

- [ ] **Step 3: Run admin frontend checks**

Run:
```bash
cd admin-frontend
npm run test
npm run lint
```

Expected: both exit 0.

- [ ] **Step 4: Run docs and boundary checks**

Run:
```bash
python3 scripts/check_docs.py
python3 scripts/check_boundaries.py
python3 scripts/generate_docs.py --check
git diff --check
```

Expected: all exit 0.
