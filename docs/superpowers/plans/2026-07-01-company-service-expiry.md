# Company Service Expiry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a first-class "service period / expiry time" model so paid customer companies can be opened, extended, viewed, and blocked by service expiry without overloading the existing trial fields.

**Architecture:** Keep the current company-level access model as the source of truth. `CompanyAccess.status` continues to describe lifecycle (`试用`, `正式`, `停用`), while new `service_started_at` and `service_expires_at` fields describe paid service validity for `正式` companies. Existing trial behavior remains unchanged; paid expiry is enforced in the same backend access gate and surfaced in the independent platform admin.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, Pydantic, pytest, Next.js, TypeScript, React, TanStack Query.

---

## Product Decision

- The paid service period belongs to the customer company, not to each employee account.
- Trial period and paid service period are separate concepts:
  - `试用`: controlled by `trial_started_at` and `trial_ends_at`.
  - `正式`: controlled by `service_started_at` and `service_expires_at`.
  - `停用`: blocked immediately.
- For rollout safety, existing `正式` companies with `service_expires_at = null` remain usable and display as "未设置". Platform admins should fill the real expiry during customer cleanup.
- New paid customers should default to 365 days in the platform admin form.
- If a `正式` company has `service_expires_at` in the past, business APIs are blocked with "服务已到期，请联系平台续费"; `/api/v1/auth/me` remains readable so the frontend can show account state.

## File Structure

- Modify: `backend/app/modules/admin/domain/company_access.py`
  Add paid service period columns.
- Create: `backend/alembic/versions/0079_add_company_service_period.py`
  Add nullable `service_started_at` and `service_expires_at` columns and an index on `service_expires_at`.
- Modify: `backend/app/modules/identity/contracts/user.py`
  Return paid service period fields in `CompanyAccessSummary`.
- Modify: `backend/app/modules/admin/contracts/platform.py`
  Accept `service_days` and `service_expires_at` for platform company create/update.
- Modify: `backend/app/modules/admin/application/company_access_service.py`
  Enforce paid expiry for `正式` companies.
- Modify: `backend/app/modules/admin/application/platform_service.py`
  Resolve and update service dates; include audit details through existing output model.
- Modify: `backend/tests/modules/admin/test_platform.py`
  Cover paid company creation, paid expiry blocking, and renewal.
- Modify: `backend/tests/modules/identity/test_auth.py`
  Cover Supabase refresh denial for expired paid companies if the project is running Supabase-auth tests.
- Modify: `frontend/src/shared/auth/types/user.ts`
  Add paid service fields to shared business frontend auth types.
- Modify: `admin-frontend/src/shared/auth/types/user.ts`
  Add paid service fields to platform admin auth types.
- Modify: `admin-frontend/src/features/platform/types.ts`
  Add paid service fields to platform company payloads and summaries.
- Modify: `admin-frontend/src/features/platform/CompaniesPage.tsx`
  Show service expiry and manage service dates in the customer company form.
- Modify: `frontend/src/shared/layout/AppShell.tsx`
  Block and message expired paid companies in the business frontend shell.
- Modify: `docs/PRODUCT_RULES.md`
  Document the company-level service period rule.
- Modify: `docs/AI_LOG.md`
  Record implementation scope, verification, and any remaining rollout cleanup.

---

### Task 1: Add Paid Service Period Data Model

**Files:**
- Create: `backend/alembic/versions/0079_add_company_service_period.py`
- Modify: `backend/app/modules/admin/domain/company_access.py`
- Modify: `backend/app/modules/identity/contracts/user.py`

- [ ] **Step 1: Write the migration**

Create `backend/alembic/versions/0079_add_company_service_period.py`:

```python
"""add company service period

Revision ID: 0079
Revises: 0078
Create Date: 2026-07-01 20:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0079"
down_revision = "0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("company_access", sa.Column("service_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("company_access", sa.Column("service_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        op.f("ix_company_access_service_expires_at"),
        "company_access",
        ["service_expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_company_access_service_expires_at"), table_name="company_access")
    op.drop_column("company_access", "service_expires_at")
    op.drop_column("company_access", "service_started_at")
```

- [ ] **Step 2: Add ORM fields**

In `backend/app/modules/admin/domain/company_access.py`, add these columns after `trial_ends_at`:

```python
    service_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    service_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```

- [ ] **Step 3: Add API summary fields**

In `backend/app/modules/identity/contracts/user.py`, update `CompanyAccessSummary`:

```python
class CompanyAccessSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: CompanyAccessStatus
    trial_started_at: datetime | None = None
    trial_ends_at: datetime | None = None
    service_started_at: datetime | None = None
    service_expires_at: datetime | None = None
    activated_at: datetime | None = None
    suspended_at: datetime | None = None
    note: str | None = None
```

- [ ] **Step 4: Run migration sanity check**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/shared/migrations/test_initial_admin_migration.py -q
```

Expected: PASS. If this test does not exercise the new migration in the local test harness, also run the repository's normal Alembic upgrade path used by existing migration checks.

---

### Task 2: Enforce Paid Expiry in Backend Access Rules

**Files:**
- Modify: `backend/app/modules/admin/application/company_access_service.py`
- Test: `backend/tests/modules/admin/test_platform.py`

- [ ] **Step 1: Add failing test for expired paid company**

Add this test near `test_expired_trial_blocks_business_api_but_allows_me` in `backend/tests/modules/admin/test_platform.py`:

```python
@pytest.mark.asyncio
async def test_expired_paid_service_blocks_business_api_but_allows_me(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "过期正式公司",
            "username": "expired-paid-owner@example.com",
            "password": "Expired-paid-owner-2026",
            "real_name": "过期正式管理员",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    result = await db_session.execute(
        select(CompanyAccess).where(CompanyAccess.owner_user_id == company_id)
    )
    access = result.scalar_one()
    access.service_started_at = datetime.now(timezone.utc) - timedelta(days=366)
    access.service_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db_session.flush()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "expired-paid-owner@example.com", "password": "Expired-paid-owner-2026"},
    )
    assert login_res.status_code == 200
    token = login_res.cookies.get("ev_erp_access_token")
    assert token
    client.cookies.clear()

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["company_access"]["service_expires_at"] is not None

    business_res = await client.get("/api/v1/vehicles", headers={"Authorization": f"Bearer {token}"})
    assert business_res.status_code == 403
    assert "服务已到期" in business_res.json()["detail"]
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py::test_expired_paid_service_blocks_business_api_but_allows_me -q
```

Expected: FAIL before implementation because the API contract and ORM fields are not fully wired.

- [ ] **Step 3: Update access logic**

In `backend/app/modules/admin/application/company_access_service.py`, replace `is_company_access_allowed` and `company_access_denial_reason` with:

```python
def is_company_access_allowed(access: CompanyAccess, *, now: datetime | None = None) -> bool:
    if access.status == SUSPENDED_ACCESS_STATUS:
        return False
    current = _ensure_aware(now or datetime.now(timezone.utc))
    if access.status == ACTIVE_ACCESS_STATUS:
        if access.service_expires_at is None:
            return True
        return _ensure_aware(access.service_expires_at) > current
    if access.status == TRIAL_ACCESS_STATUS:
        if access.trial_ends_at is None:
            return True
        return _ensure_aware(access.trial_ends_at) > current
    return False


def company_access_denial_reason(access: CompanyAccess) -> str:
    if access.status == SUSPENDED_ACCESS_STATUS:
        return "公司账号已停用，请联系平台开通"
    if access.status == ACTIVE_ACCESS_STATUS and access.service_expires_at is not None:
        return "服务已到期，请联系平台续费"
    if access.status == TRIAL_ACCESS_STATUS:
        return "免费试用已结束，请联系平台开通正式套餐"
    return "公司账号暂未开通，请联系平台处理"
```

- [ ] **Step 4: Run focused test**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py::test_expired_paid_service_blocks_business_api_but_allows_me -q
```

Expected: PASS after platform contract support is added in Task 3.

---

### Task 3: Add Platform Create and Renewal API Support

**Files:**
- Modify: `backend/app/modules/admin/contracts/platform.py`
- Modify: `backend/app/modules/admin/application/platform_service.py`
- Test: `backend/tests/modules/admin/test_platform.py`

- [ ] **Step 1: Extend platform contracts**

In `backend/app/modules/admin/contracts/platform.py`, update create and update models:

```python
class PlatformCompanyCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=100)
    username: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=30)
    password: str = Field(..., min_length=6, max_length=64)
    real_name: str = Field(..., min_length=1, max_length=50)
    access_status: CompanyAccessStatus = "试用"
    trial_days: int | None = Field(7, ge=1, le=365)
    trial_ends_at: datetime | None = None
    service_days: int | None = Field(None, ge=1, le=3650)
    service_expires_at: datetime | None = None
    note: str | None = Field(None, max_length=500)
```

```python
class PlatformCompanyUpdate(BaseModel):
    company_name: str | None = Field(None, min_length=1, max_length=100)
    access_status: CompanyAccessStatus | None = None
    trial_ends_at: datetime | None = None
    service_expires_at: datetime | None = None
    note: str | None = Field(None, max_length=500)
```

- [ ] **Step 2: Add tests for paid creation and renewal**

Add these tests in `backend/tests/modules/admin/test_platform.py`:

```python
@pytest.mark.asyncio
async def test_platform_admin_can_open_paid_company_for_one_year(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "一年正式公司",
            "username": "one-year-owner@example.com",
            "password": "One-year-owner-2026",
            "real_name": "一年正式管理员",
            "access_status": "正式",
            "service_days": 365,
            "note": "已付款一年",
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["access"]["status"] == "正式"
    assert body["access"]["service_started_at"] is not None
    assert body["access"]["service_expires_at"] is not None
    assert body["access"]["trial_ends_at"] is None
    assert body["access"]["note"] == "已付款一年"
```

```python
@pytest.mark.asyncio
async def test_platform_admin_can_renew_paid_company(client: AsyncClient, db_session: AsyncSession):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "续费正式公司",
            "username": "renew-paid-owner@example.com",
            "password": "Renew-paid-owner-2026",
            "real_name": "续费管理员",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    new_expiry = (datetime.now(timezone.utc) + timedelta(days=730)).isoformat()
    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}",
        json={"access_status": "正式", "service_expires_at": new_expiry, "note": "续费两年"},
    )
    assert update_res.status_code == 200
    body = update_res.json()
    assert body["access"]["status"] == "正式"
    assert body["access"]["service_expires_at"].startswith(new_expiry[:10])
    assert body["access"]["note"] == "续费两年"
```

- [ ] **Step 3: Update date resolution**

In `backend/app/modules/admin/application/platform_service.py`, replace `_resolve_access_dates` with this expanded helper:

```python
    @staticmethod
    def _resolve_access_dates(
        *,
        status: str,
        now: datetime,
        trial_days: int | None = None,
        trial_ends_at: datetime | None = None,
        service_days: int | None = None,
        service_expires_at: datetime | None = None,
    ) -> tuple[datetime | None, datetime | None, datetime | None, datetime | None, datetime | None, datetime | None]:
        if status == "试用":
            return now, trial_ends_at or now + timedelta(days=trial_days or 7), None, None, None, None
        if status == "正式":
            return None, None, now, service_expires_at or now + timedelta(days=service_days or 365), now, None
        if status == "停用":
            return None, None, None, None, None, now
        raise BadRequestError("不支持的开通状态")
```

- [ ] **Step 4: Wire create fields**

In `PlatformService.create_company`, update the unpacking call:

```python
        (
            trial_started_at,
            trial_ends_at,
            service_started_at,
            service_expires_at,
            activated_at,
            suspended_at,
        ) = self._resolve_access_dates(
            status=data.access_status,
            now=now,
            trial_days=data.trial_days,
            trial_ends_at=data.trial_ends_at,
            service_days=data.service_days,
            service_expires_at=data.service_expires_at,
        )
```

When creating `CompanyAccess`, include:

```python
            service_started_at=service_started_at,
            service_expires_at=service_expires_at,
```

- [ ] **Step 5: Wire update fields**

In `PlatformService.update_company`, inside `if data.access_status is not None`, update the `正式` branch:

```python
            elif data.access_status == "正式":
                access.activated_at = access.activated_at or now
                access.service_started_at = access.service_started_at or now
                if data.service_expires_at is not None:
                    access.service_expires_at = data.service_expires_at
                elif access.service_expires_at is None:
                    access.service_expires_at = now + timedelta(days=365)
                access.suspended_at = None
```

After the status block, allow expiry-only edits:

```python
        elif data.service_expires_at is not None:
            access.service_expires_at = data.service_expires_at
            access.service_started_at = access.service_started_at or now
```

- [ ] **Step 6: Run platform API tests**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py -q
```

Expected: PASS.

---

### Task 4: Update Platform Admin UI for Service Periods

**Files:**
- Modify: `admin-frontend/src/features/platform/types.ts`
- Modify: `admin-frontend/src/shared/auth/types/user.ts`
- Modify: `frontend/src/shared/auth/types/user.ts`
- Modify: `admin-frontend/src/features/platform/CompaniesPage.tsx`

- [ ] **Step 1: Extend TypeScript access summary types**

In both `frontend/src/shared/auth/types/user.ts` and `admin-frontend/src/shared/auth/types/user.ts`, update `CompanyAccessSummary`:

```ts
export interface CompanyAccessSummary {
  status: CompanyAccessStatus;
  trial_started_at: string | null;
  trial_ends_at: string | null;
  service_started_at: string | null;
  service_expires_at: string | null;
  activated_at: string | null;
  suspended_at: string | null;
  note: string | null;
}
```

- [ ] **Step 2: Extend platform payload types**

In `admin-frontend/src/features/platform/types.ts`, update payloads:

```ts
export interface PlatformCompanyCreatePayload {
  company_name: string;
  username?: string;
  phone?: string;
  password: string;
  real_name: string;
  access_status: CompanyAccessStatus;
  trial_days?: number;
  trial_ends_at?: string;
  service_days?: number;
  service_expires_at?: string;
  note?: string;
}
```

```ts
export interface PlatformCompanyUpdatePayload {
  company_name?: string;
  access_status?: CompanyAccessStatus;
  trial_ends_at?: string;
  service_expires_at?: string;
  note?: string;
}
```

- [ ] **Step 3: Extend form state**

In `admin-frontend/src/features/platform/CompaniesPage.tsx`, update `CompanyFormState`:

```ts
interface CompanyFormState {
  companyName: string;
  realName: string;
  username: string;
  phone: string;
  password: string;
  accessStatus: CompanyAccessStatus;
  trialDays: string;
  trialEndsAt: string;
  serviceDays: string;
  serviceExpiresAt: string;
  note: string;
}
```

- [ ] **Step 4: Submit service fields**

In `handleSubmit`, update create payload:

```ts
        service_days: form.accessStatus === "正式" ? Number(form.serviceDays || 365) : undefined,
        service_expires_at:
          form.accessStatus === "正式" ? fromDateTimeLocal(form.serviceExpiresAt) : undefined,
```

Update edit payload:

```ts
            service_expires_at:
              form.accessStatus === "正式" ? fromDateTimeLocal(form.serviceExpiresAt) : undefined,
```

- [ ] **Step 5: Show service expiry in table**

Change the table header from one expiry column to two clear columns:

```tsx
                    <TH>试用截止</TH>
                    <TH>服务到期</TH>
```

For each row, render:

```tsx
                        <TD muted mono>
                          {formatDateTime(company.access.trial_ends_at)}
                        </TD>
                        <TD muted mono>
                          {formatDateTime(company.access.service_expires_at)}
                        </TD>
```

Also update the table `min-w` and `colSpan` counts by one column.

- [ ] **Step 6: Add service period controls**

In `CompanyFormDialog`, add state:

```ts
  const [serviceDays, setServiceDays] = useState("365");
  const [serviceExpiresAt, setServiceExpiresAt] = useState(
    toDateTimeLocal(company?.access.service_expires_at ?? null)
  );
```

Reset state in the existing `useEffect`:

```ts
    setServiceDays("365");
    setServiceExpiresAt(toDateTimeLocal(company?.access.service_expires_at ?? null));
```

Include values in `handleSave`:

```ts
      serviceDays: serviceDays.trim(),
      serviceExpiresAt,
```

Render these controls after the trial controls:

```tsx
              {isCreateMode && accessStatus === "正式" ? (
                <Field label="服务天数">
                  <input
                    value={serviceDays}
                    onChange={(event) => setServiceDays(event.target.value)}
                    type="number"
                    min={1}
                    max={3650}
                    className="input-ink w-full font-mono"
                  />
                </Field>
              ) : null}
              {accessStatus === "正式" ? (
                <Field label="服务到期">
                  <div className="relative">
                    <CalendarClock
                      size={14}
                      className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-subtle)]"
                    />
                    <input
                      value={serviceExpiresAt}
                      onChange={(event) => setServiceExpiresAt(event.target.value)}
                      type="datetime-local"
                      className="input-ink w-full pr-9 font-mono"
                    />
                  </div>
                </Field>
              ) : null}
```

- [ ] **Step 7: Run admin frontend lint**

Run:

```bash
cd admin-frontend
npm run lint
```

Expected: PASS.

---

### Task 5: Update Business Frontend Expiry Messaging

**Files:**
- Modify: `frontend/src/shared/layout/AppShell.tsx`
- Test: `frontend/src/shared/layout/AppShell.test.tsx`

- [ ] **Step 1: Add paid expiry helper**

In `frontend/src/shared/layout/AppShell.tsx`, add:

```ts
function getDaysRemaining(value: string | null | undefined) {
  if (!value) return null;
  const end = new Date(value).getTime();
  if (Number.isNaN(end)) return null;
  const remaining = end - Date.now();
  return Math.max(0, Math.ceil(remaining / (24 * 60 * 60 * 1000)));
}
```

Replace `getTrialDaysRemaining` usages with `getDaysRemaining`.

- [ ] **Step 2: Block expired paid service**

Update `isCompanyAccessBlocked`:

```ts
function isCompanyAccessBlocked(user: ReturnType<typeof useAuth>["user"]) {
  const access = user?.company_access;
  if (!access || user?.is_platform_admin) return false;
  if (access.status === "停用") return true;
  if (access.status === "试用") {
    const end = access.trial_ends_at ? new Date(access.trial_ends_at).getTime() : null;
    return end !== null && Number.isFinite(end) && end <= Date.now();
  }
  if (access.status === "正式") {
    const end = access.service_expires_at ? new Date(access.service_expires_at).getTime() : null;
    return end !== null && Number.isFinite(end) && end <= Date.now();
  }
  return false;
}
```

- [ ] **Step 3: Show paid service banner**

Compute remaining days:

```ts
  const serviceDaysRemaining =
    user?.company_access?.status === "正式"
      ? getDaysRemaining(user.company_access.service_expires_at)
      : null;
```

Render a compact banner near the existing trial banner:

```tsx
            {trialDaysRemaining !== null ? <TrialBanner daysRemaining={trialDaysRemaining} /> : null}
            {serviceDaysRemaining !== null ? <ServiceBanner daysRemaining={serviceDaysRemaining} /> : null}
```

Add:

```tsx
function ServiceBanner({ daysRemaining }: { daysRemaining: number }) {
  const isEnded = daysRemaining <= 0;
  return (
    <div className="sticky top-0 z-20 border-b border-[var(--color-hairline)] bg-[var(--color-surface)]/90 backdrop-blur-md">
      <div className="flex flex-col gap-2 px-6 py-2.5 text-[13px] md:flex-row md:items-center md:justify-between md:px-10">
        <div className="flex items-center gap-2.5">
          <span className="dot-pulse text-[var(--color-accent)]" />
          <span className="text-[var(--color-ink)]">
            {isEnded ? (
              <>
                <span className="font-medium">服务已到期</span>
                <span className="ml-2 text-[var(--color-ink-muted)]">· 继续使用请联系平台续费</span>
              </>
            ) : (
              <>
                服务剩余{" "}
                <span className="tabular-nums font-mono font-medium text-[var(--color-ink)]">
                  {daysRemaining}
                </span>{" "}
                天
                <span className="ml-2 text-[var(--color-ink-muted)]">· 到期前请联系平台续费</span>
              </>
            )}
          </span>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Update blocked message**

Update `CompanyAccessBlockedState` text:

```tsx
          当前公司服务已到期、试用已结束或账号已停用，请联系平台开通或续费后继续使用。
```

- [ ] **Step 5: Run business frontend tests and lint**

Run:

```bash
cd frontend
npm run test -- AppShell
npm run lint
```

Expected: PASS.

---

### Task 6: Documentation and Final Verification

**Files:**
- Modify: `docs/PRODUCT_RULES.md`
- Modify: `docs/AI_LOG.md`
- Optional generated docs: `docs/generated/api-routes.md`, `docs/generated/db-schema.md`

- [ ] **Step 1: Update product rules**

In `docs/PRODUCT_RULES.md`, under `账号开通`, add:

```markdown
- 付费服务期限按客户公司管理，不按单个员工账号管理。
- `试用` 使用试用截止时间；`正式` 使用服务到期时间；`停用` 立即禁止业务访问。
- 存量正式公司如果服务到期时间为空，视为未设置期限，不在本次迁移中自动停用。
```

- [ ] **Step 2: Update AI log**

Append a short entry to `docs/AI_LOG.md`:

```markdown
- 时间：2026-07-01
- 范围：客户公司服务期限 / 到期时间
- 做了什么：新增公司级正式服务期限字段，平台后台可查看和维护服务到期时间，后端业务访问按正式服务到期拦截。
- 验证：运行后端平台测试、业务前端 lint/test、平台后台 lint。
- 遗留：存量正式公司需要平台管理员补录真实服务到期时间。
```

- [ ] **Step 3: Regenerate generated docs if schema output changes**

Run:

```bash
python3 scripts/generate_docs.py --check
```

If it fails because schema docs are stale, run:

```bash
python3 scripts/generate_docs.py
```

Then review changes in `docs/generated/db-schema.md`.

- [ ] **Step 4: Run focused backend verification**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py tests/modules/identity/test_auth.py -q
```

Expected: PASS.

- [ ] **Step 5: Run focused frontend verification**

Run:

```bash
cd admin-frontend
npm run lint
cd ../frontend
npm run test -- AppShell
npm run lint
```

Expected: PASS.

---

## Rollout Notes

- Do not migrate existing `trial_ends_at` into `service_expires_at`; that would confuse trials with paid service.
- Do not block existing `正式` companies that have no service expiry yet. Display them as "未设置" and let platform admins backfill dates.
- For a customer who paid one year today, set:
  - `access_status = "正式"`
  - `service_started_at = now`
  - `service_expires_at = now + 365 days`
  - `note = "已付款一年"` or a more specific payment reference.
- A future billing ledger can be added later. This plan intentionally only adds access validity, not invoicing, payment reconciliation, or automatic renewal.

## Self-Review

- Spec coverage: paid service period, platform viewing, renewal, expiry blocking, trial separation, and rollout safety are all covered.
- Placeholder scan: no `TBD`, `TODO`, or "implement later" placeholders remain.
- Type consistency: backend uses `service_started_at` and `service_expires_at`; platform payloads use `service_days` and `service_expires_at`; frontend summaries use the same snake_case response fields.
