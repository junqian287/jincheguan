# Remove Trial Service Expiry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the product-facing trial model and replace customer company access with paid service period management only.

**Architecture:** Keep access control company-scoped in `company_access`. Collapse lifecycle statuses to `正式` and `停用`, add `service_started_at` / `service_expires_at` for paid service validity, and leave legacy trial database columns only as migration compatibility data. Backend access checks, platform admin UI, assistant summaries, and business frontend messaging all read service expiry instead of trial expiry.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, Pydantic, pytest, Next.js, TypeScript, React, node:test.

---

## Acceptance Criteria

- AC1: Platform company access status only supports `正式` and `停用`; API requests with `access_status: "试用"` are rejected.
- AC2: Creating a customer company defaults to `正式` and records a paid service period, defaulting to 365 days when no explicit expiry is provided.
- AC3: Platform admin can view and edit `服务到期`, and the page no longer displays `试用中`, `试用天数`, or `试用截止`.
- AC4: Business frontend no longer displays `免费试用` or `试用已结束`; expired paid service is blocked with renewal wording.
- AC5: Backend business APIs are blocked when a `正式` company's `service_expires_at` is in the past, while `/api/v1/auth/me` remains available for account-state display.
- AC6: Existing `停用` behavior remains unchanged.
- AC7: Existing customer companies with `status = "试用"` are migrated to `正式`; their old `trial_ends_at`, when present, is copied to `service_expires_at` so previous time limits are not silently lost.
- AC8: No procurement, inventory, sales, finance, permission, RLS, password reset, Supabase Auth metadata, or business document behavior is changed beyond the company access gate.
- AC9: Final verification includes focused backend tests, frontend/admin lint or static tests, generated-doc checks if schema docs changed, and a targeted search audit for leftover product-facing trial references.

## Safety Boundaries

- Do not delete the legacy `users.trial_started_at`, `users.trial_ends_at`, `company_access.trial_started_at`, or `company_access.trial_ends_at` columns in this change. They are no longer product-facing, but keeping them avoids risky historical data loss.
- Do not touch stock, procurement, sales, finance, warehouse, counterparty, or reporting domain rules except for tests that authenticate through company access.
- Do not change employee account status semantics (`启用` / `停用`).
- Do not change platform-admin identity rules or `PLATFORM_ADMIN_USER_IDS`.
- Do not edit unrelated dirty worktree files unless they directly contain trial access behavior.
- Do not make existing `正式` companies without `service_expires_at` expire immediately; treat null expiry as "未设置 / not time-limited yet" for rollout safety.

## Files

- Create: `backend/alembic/versions/0079_remove_trial_add_service_period.py`
- Modify: `backend/app/modules/admin/domain/company_access.py`
- Modify: `backend/app/modules/identity/contracts/user.py`
- Modify: `backend/app/modules/admin/contracts/platform.py`
- Modify: `backend/app/modules/admin/application/company_access_service.py`
- Modify: `backend/app/modules/admin/application/platform_service.py`
- Modify: `backend/app/modules/assistant/application/business_query_agent_service.py`
- Modify: `backend/tests/modules/admin/test_platform.py`
- Modify: `backend/tests/modules/identity/test_auth.py`
- Modify: `frontend/src/shared/auth/types/user.ts`
- Modify: `admin-frontend/src/shared/auth/types/user.ts`
- Modify: `admin-frontend/src/features/platform/types.ts`
- Modify: `admin-frontend/src/features/platform/CompaniesPage.tsx`
- Modify: `frontend/src/shared/layout/AppShell.tsx`
- Modify: `frontend/src/shared/layout/AppShell.test.ts`
- Modify: `frontend/src/shared/auth/server.test.ts`
- Modify: `frontend/scripts/smoke-flows.mjs`
- Modify: `docs/PRODUCT_RULES.md`
- Modify: `docs/AI_LOG.md`
- Generated if required: `docs/generated/db-schema.md`, `docs/generated/api-routes.md`

---

### Task 1: Add Service Period Schema and Remove Trial Status

**Files:**
- Create: `backend/alembic/versions/0079_remove_trial_add_service_period.py`
- Modify: `backend/app/modules/admin/domain/company_access.py`
- Modify: `backend/app/modules/identity/contracts/user.py`

- [ ] **Step 1: Write migration**

Create `backend/alembic/versions/0079_remove_trial_add_service_period.py`:

```python
"""remove trial status and add company service period

Revision ID: 0079
Revises: 0078
Create Date: 2026-07-01 20:30:00.000000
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
    op.execute(
        """
        UPDATE company_access
        SET
            service_started_at = COALESCE(activated_at, trial_started_at, created_at, now()),
            service_expires_at = COALESCE(service_expires_at, trial_ends_at),
            activated_at = COALESCE(activated_at, trial_started_at, created_at, now()),
            status = '正式'
        WHERE status = '试用'
        """
    )
    op.execute("ALTER TABLE company_access ALTER COLUMN status SET DEFAULT '正式'")
    op.execute("ALTER TABLE company_access DROP CONSTRAINT IF EXISTS ck_company_access_status")
    op.create_check_constraint(
        "ck_company_access_status",
        "company_access",
        "status IN ('正式', '停用')",
    )


def downgrade() -> None:
    op.execute("ALTER TABLE company_access DROP CONSTRAINT IF EXISTS ck_company_access_status")
    op.create_check_constraint(
        "ck_company_access_status",
        "company_access",
        "status IN ('试用', '正式', '停用')",
    )
    op.execute("ALTER TABLE company_access ALTER COLUMN status SET DEFAULT '试用'")
    op.drop_index(op.f("ix_company_access_service_expires_at"), table_name="company_access")
    op.drop_column("company_access", "service_expires_at")
    op.drop_column("company_access", "service_started_at")
```

- [ ] **Step 2: Update ORM model**

In `backend/app/modules/admin/domain/company_access.py`, make status正式/停用 only and add service fields:

```python
        CheckConstraint(
            "status IN ('正式', '停用')",
            name="ck_company_access_status",
        ),
```

```python
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="正式", server_default="正式", index=True
    )
    trial_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    service_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    service_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```

- [ ] **Step 3: Update user contract**

In `backend/app/modules/identity/contracts/user.py`:

```python
CompanyAccessStatus = Literal["正式", "停用"]
```

```python
class CompanyAccessSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: CompanyAccessStatus
    service_started_at: datetime | None = None
    service_expires_at: datetime | None = None
    activated_at: datetime | None = None
    suspended_at: datetime | None = None
    note: str | None = None
```

Keep `UserOut.trial_started_at` and `UserOut.trial_ends_at` only if tests or older frontend session parsing still require them; otherwise remove them from the public output model in a later cleanup.

---

### Task 2: Backend Access Rules and Platform API

**Files:**
- Modify: `backend/app/modules/admin/application/company_access_service.py`
- Modify: `backend/app/modules/admin/contracts/platform.py`
- Modify: `backend/app/modules/admin/application/platform_service.py`
- Test: `backend/tests/modules/admin/test_platform.py`

- [ ] **Step 1: Write failing backend tests**

Replace trial-specific tests in `backend/tests/modules/admin/test_platform.py` with tests that assert paid-service behavior:

```python
@pytest.mark.asyncio
async def test_platform_admin_can_open_paid_company_for_one_year(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "一年正式公司",
            "username": "one-year-owner@example.com",
            "phone": "13900009101",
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
    assert "trial_ends_at" not in body["access"]
    assert body["access"]["note"] == "已付款一年"
```

```python
@pytest.mark.asyncio
async def test_platform_rejects_trial_access_status(client: AsyncClient):
    res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "不再试用公司",
            "username": "no-trial-owner@example.com",
            "password": "No-trial-owner-2026",
            "real_name": "不再试用管理员",
            "access_status": "试用",
            "trial_days": 7,
        },
    )
    assert res.status_code == 422
```

```python
@pytest.mark.asyncio
async def test_expired_paid_service_blocks_business_api_but_allows_me(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "过期服务公司",
            "username": "expired-service-owner@example.com",
            "password": "Expired-service-owner-2026",
            "real_name": "过期服务管理员",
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
        json={"username": "expired-service-owner@example.com", "password": "Expired-service-owner-2026"},
    )
    assert login_res.status_code == 200
    token = login_res.cookies.get("ev_erp_access_token")
    assert token
    client.cookies.clear()

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200

    business_res = await client.get("/api/v1/vehicles", headers={"Authorization": f"Bearer {token}"})
    assert business_res.status_code == 403
    assert "服务已到期" in business_res.json()["detail"]
```

- [ ] **Step 2: Run tests to verify red**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py::test_platform_admin_can_open_paid_company_for_one_year tests/modules/admin/test_platform.py::test_platform_rejects_trial_access_status tests/modules/admin/test_platform.py::test_expired_paid_service_blocks_business_api_but_allows_me -q
```

Expected: FAIL before implementation.

- [ ] **Step 3: Update access service**

In `backend/app/modules/admin/application/company_access_service.py`, remove trial status branching:

```python
ACTIVE_ACCESS_STATUS = "正式"
SUSPENDED_ACCESS_STATUS = "停用"
```

```python
async def ensure_company_access(db: AsyncSession, *, owner_user_id: uuid.UUID) -> CompanyAccess:
    result = await db.execute(
        select(CompanyAccess).where(CompanyAccess.owner_user_id == owner_user_id)
    )
    access = result.scalar_one_or_none()
    if access is not None:
        return access

    now = datetime.now(timezone.utc)
    access = CompanyAccess(
        owner_user_id=owner_user_id,
        status=ACTIVE_ACCESS_STATUS,
        activated_at=now,
        service_started_at=now,
    )
    db.add(access)
    await db.flush()
    await db.refresh(access)
    return access
```

```python
def is_company_access_allowed(access: CompanyAccess, *, now: datetime | None = None) -> bool:
    if access.status == SUSPENDED_ACCESS_STATUS:
        return False
    if access.status == ACTIVE_ACCESS_STATUS:
        if access.service_expires_at is None:
            return True
        current = _ensure_aware(now or datetime.now(timezone.utc))
        return _ensure_aware(access.service_expires_at) > current
    return False
```

```python
def company_access_denial_reason(access: CompanyAccess) -> str:
    if access.status == SUSPENDED_ACCESS_STATUS:
        return "公司账号已停用，请联系平台开通"
    if access.status == ACTIVE_ACCESS_STATUS and access.service_expires_at is not None:
        return "服务已到期，请联系平台续费"
    return "公司账号暂未开通，请联系平台处理"
```

- [ ] **Step 4: Update platform API contracts**

In `backend/app/modules/admin/contracts/platform.py`, remove trial fields and add service fields:

```python
class PlatformCompanyCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=100)
    username: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=30)
    password: str = Field(..., min_length=6, max_length=64)
    real_name: str = Field(..., min_length=1, max_length=50)
    access_status: CompanyAccessStatus = "正式"
    service_days: int | None = Field(365, ge=1, le=3650)
    service_expires_at: datetime | None = None
    note: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def normalize_company_fields(self) -> "PlatformCompanyCreate":
        normalized_company_name = self.company_name.strip()
        if not normalized_company_name:
            raise ValueError("公司名称不能为空")
        normalized_username = (self.username or "").strip() or normalized_company_name
        if len(normalized_username) > 50:
            raise ValueError("登录账号最多 50 个字符")
        self.username = normalized_username
        return self
```

```python
class PlatformCompanyUpdate(BaseModel):
    company_name: str | None = Field(None, min_length=1, max_length=100)
    access_status: CompanyAccessStatus | None = None
    service_expires_at: datetime | None = None
    note: str | None = Field(None, max_length=500)
```

- [ ] **Step 5: Update platform service**

In `backend/app/modules/admin/application/platform_service.py`, replace `_resolve_access_dates`:

```python
    @staticmethod
    def _resolve_access_dates(
        *,
        status: str,
        now: datetime,
        service_days: int | None = None,
        service_expires_at: datetime | None = None,
    ) -> tuple[datetime | None, datetime | None, datetime | None, datetime | None]:
        if status == "正式":
            return now, service_expires_at or now + timedelta(days=service_days or 365), now, None
        if status == "停用":
            return None, None, None, now
        raise BadRequestError("不支持的开通状态")
```

Update `create_company` unpacking:

```python
        service_started_at, service_expires_at, activated_at, suspended_at = self._resolve_access_dates(
            status=data.access_status,
            now=now,
            service_days=data.service_days,
            service_expires_at=data.service_expires_at,
        )
```

Set `User` trial fields to omitted/null and include service fields in `CompanyAccess`:

```python
            service_started_at=service_started_at,
            service_expires_at=service_expires_at,
```

In `update_company`, remove the `试用` branch. For `正式`:

```python
            if data.access_status == "正式":
                access.activated_at = access.activated_at or now
                access.service_started_at = access.service_started_at or now
                if data.service_expires_at is not None:
                    access.service_expires_at = data.service_expires_at
                elif access.service_expires_at is None:
                    access.service_expires_at = now + timedelta(days=365)
                access.suspended_at = None
            elif data.access_status == "停用":
                access.suspended_at = now
```

Handle expiry-only updates:

```python
        elif data.service_expires_at is not None:
            access.service_started_at = access.service_started_at or now
            access.service_expires_at = data.service_expires_at
```

- [ ] **Step 6: Run focused backend tests**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py -q
```

Expected: PASS or unrelated pre-existing failures only after reading output.

---

### Task 3: Update Platform Admin UI

**Files:**
- Modify: `admin-frontend/src/shared/auth/types/user.ts`
- Modify: `frontend/src/shared/auth/types/user.ts`
- Modify: `admin-frontend/src/features/platform/types.ts`
- Modify: `admin-frontend/src/features/platform/CompaniesPage.tsx`

- [ ] **Step 1: Add static frontend tests**

If no existing admin frontend static test is available, use `rg` verification in Task 6. The required UI outcome is:

```text
admin-frontend/src/features/platform/CompaniesPage.tsx contains "服务到期"
admin-frontend/src/features/platform/CompaniesPage.tsx does not contain "试用中"
admin-frontend/src/features/platform/CompaniesPage.tsx does not contain "试用天数"
admin-frontend/src/features/platform/CompaniesPage.tsx does not contain "试用截止"
```

- [ ] **Step 2: Update TypeScript types**

In both auth type files:

```ts
export type CompanyAccessStatus = "正式" | "停用";

export interface CompanyAccessSummary {
  status: CompanyAccessStatus;
  service_started_at: string | null;
  service_expires_at: string | null;
  activated_at: string | null;
  suspended_at: string | null;
  note: string | null;
}
```

In `admin-frontend/src/features/platform/types.ts`:

```ts
export interface PlatformCompanyCreatePayload {
  company_name: string;
  username?: string;
  phone?: string;
  password: string;
  real_name: string;
  access_status: CompanyAccessStatus;
  service_days?: number;
  service_expires_at?: string;
  note?: string;
}
```

```ts
export interface PlatformCompanyUpdatePayload {
  company_name?: string;
  access_status?: CompanyAccessStatus;
  service_expires_at?: string;
  note?: string;
}
```

- [ ] **Step 3: Update platform company page**

In `admin-frontend/src/features/platform/CompaniesPage.tsx`:

```ts
const ACCESS_STATUSES: CompanyAccessStatus[] = ["正式", "停用"];
```

Update `CompanyFormState`:

```ts
interface CompanyFormState {
  companyName: string;
  realName: string;
  username: string;
  phone: string;
  password: string;
  accessStatus: CompanyAccessStatus;
  serviceDays: string;
  serviceExpiresAt: string;
  note: string;
}
```

Replace trial payload fields with service fields:

```ts
        service_days: form.accessStatus === "正式" ? Number(form.serviceDays || 365) : undefined,
        service_expires_at:
          form.accessStatus === "正式" ? fromDateTimeLocal(form.serviceExpiresAt) : undefined,
```

Replace stats:

```ts
      total: companies.length,
      active: companies.filter((item) => item.access.status === "正式").length,
      suspended: companies.filter((item) => item.access.status === "停用").length,
      keyed: companies.filter((item) => item.assistant_key.configured).length,
```

Render stat labels:

```tsx
            <StatCard label="客户公司" value={stats.total} />
            <StatCard label="正式开通" value={stats.active} />
            <StatCard label="已停用" value={stats.suspended} />
            <StatCard label="已配 Key" value={stats.keyed} />
```

Replace table header:

```tsx
                    <TH>服务到期</TH>
```

Render service expiry:

```tsx
                        <TD muted mono>
                          {formatDateTime(company.access.service_expires_at)}
                        </TD>
```

Default form state:

```ts
  const [accessStatus, setAccessStatus] = useState<CompanyAccessStatus>(company?.access.status ?? "正式");
  const [serviceDays, setServiceDays] = useState("365");
  const [serviceExpiresAt, setServiceExpiresAt] = useState(
    toDateTimeLocal(company?.access.service_expires_at ?? null)
  );
```

Render service fields:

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

- [ ] **Step 4: Run admin frontend lint**

Run:

```bash
cd admin-frontend
npm run lint
```

Expected: PASS.

---

### Task 4: Update Business Frontend and Assistant Text

**Files:**
- Modify: `frontend/src/shared/layout/AppShell.tsx`
- Modify: `frontend/src/shared/layout/AppShell.test.ts`
- Modify: `frontend/src/shared/auth/server.test.ts`
- Modify: `frontend/scripts/smoke-flows.mjs`
- Modify: `backend/app/modules/assistant/application/business_query_agent_service.py`

- [ ] **Step 1: Add static acceptance checks**

In `frontend/src/shared/layout/AppShell.test.ts`, add:

```ts
test("app shell uses service expiry wording and no trial banner", () => {
  const source = readFileSync(appShellPath, "utf8");

  assert.equal(source.includes("TrialBanner"), false);
  assert.equal(source.includes("免费试用"), false);
  assert.equal(source.includes("试用已结束"), false);
  assert.match(source, /服务已到期/);
  assert.match(source, /服务剩余/);
  assert.match(source, /service_expires_at/);
});
```

- [ ] **Step 2: Update business frontend shell**

In `frontend/src/shared/layout/AppShell.tsx`, replace trial helper with:

```ts
function getServiceDaysRemaining(serviceExpiresAt: string | null | undefined) {
  if (!serviceExpiresAt) return null;
  const end = new Date(serviceExpiresAt).getTime();
  if (Number.isNaN(end)) return null;
  const remaining = end - Date.now();
  return Math.max(0, Math.ceil(remaining / (24 * 60 * 60 * 1000)));
}
```

Update blocking:

```ts
function isCompanyAccessBlocked(user: ReturnType<typeof useAuth>["user"]) {
  const access = user?.company_access;
  if (!access || user?.is_platform_admin) return false;
  if (access.status === "停用") return true;
  if (access.status === "正式") {
    const end = access.service_expires_at ? new Date(access.service_expires_at).getTime() : null;
    return end !== null && Number.isFinite(end) && end <= Date.now();
  }
  return false;
}
```

Use service banner:

```ts
  const serviceDaysRemaining =
    user?.company_access?.status === "正式"
      ? getServiceDaysRemaining(user.company_access.service_expires_at)
      : null;
```

```tsx
              {serviceDaysRemaining !== null ? <ServiceBanner daysRemaining={serviceDaysRemaining} /> : null}
```

Replace blocked message:

```tsx
          当前公司服务已到期或账号已停用，请联系平台续费或开通后继续使用。
```

Replace `TrialBanner` with `ServiceBanner`:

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
        <span className="self-start rounded-full px-3 py-1 text-[12px] font-medium text-[var(--color-accent)] md:self-auto">
          微信联系续费
        </span>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Update tests and smoke payloads**

In `frontend/src/shared/auth/server.test.ts`, update `testUser.company_access` type assumptions if needed and keep legacy top-level trial fields only if `User` still exposes them.

In `frontend/scripts/smoke-flows.mjs`, replace:

```js
      access_status: "试用",
      trial_days: 7,
```

with:

```js
      access_status: "正式",
      service_days: 365,
```

- [ ] **Step 4: Update assistant platform company answer**

In `backend/app/modules/assistant/application/business_query_agent_service.py`, change:

```python
        normalized_status = access_status if access_status in {"全部", "正式", "停用"} else "全部"
```

and replace `试用截止` output with:

```python
            service_expires_at = (
                access.service_expires_at.strftime("%Y-%m-%d")
                if access.service_expires_at
                else "未设置"
            )
```

```python
                    f"   服务到期：{service_expires_at}",
```

- [ ] **Step 5: Run frontend static tests**

Run:

```bash
cd frontend
npm run test -- AppShell
```

Expected: PASS.

---

### Task 5: Documentation and Search Audit

**Files:**
- Modify: `docs/PRODUCT_RULES.md`
- Modify: `docs/AI_LOG.md`
- Generated if required: `docs/generated/db-schema.md`, `docs/generated/api-routes.md`

- [ ] **Step 1: Update product rules**

In `docs/PRODUCT_RULES.md`, update `账号开通`:

```markdown
- 公开自助注册入口下线，新客户公司由平台管理员在“平台开户”中创建。
- 平台开通会创建客户公司主体、首个公司超级管理员、默认公司设置和公司访问状态。
- 公司访问状态归属公司主体，不归属单个员工账号。
- 当前不提供试用状态；客户公司只有“正式”和“停用”两类访问状态。
- 付费服务期限按客户公司管理，不按单个员工账号管理。
- “正式”公司使用服务到期时间控制业务访问；“停用”公司立即禁止业务访问。
```

- [ ] **Step 2: Update AI log**

Append:

```markdown
- 时间：2026-07-01
- 范围：客户公司试用状态下线与服务到期管理
- 做了什么：移除产品可见的试用开通状态，客户公司改为正式/停用，正式客户通过服务到期时间管理访问。
- 验证：运行后端平台/认证相关测试、业务前端 AppShell 静态测试、前后台 lint，并执行试用关键词搜索审计。
- 遗留：历史数据库 trial 字段暂保留为兼容字段，后续确认无依赖后再单独迁移删除。
```

- [ ] **Step 3: Run search audit**

Run:

```bash
rg -n "试用|免费试用|trial|trial_ends_at|trial_started_at" backend/app frontend/src admin-frontend/src frontend/scripts docs/PRODUCT_RULES.md docs/AI_LOG.md
```

Expected allowed leftovers only:

- `docs/PRODUCT_RULES.md` explaining that trial is not offered.
- `docs/AI_LOG.md` historical log entries.
- Alembic migration or ORM legacy fields if included in the search path.
- No platform admin labels like `试用中`, `试用天数`, `试用截止`.
- No active API contract fields named `trial_days` or `trial_ends_at`.
- No access status literal `试用` outside migration downgrade or historical docs.

- [ ] **Step 4: Run generated docs check**

Run:

```bash
python3 scripts/generate_docs.py --check
```

If it reports stale generated docs, run:

```bash
python3 scripts/generate_docs.py
```

Then review generated diffs.

---

### Task 6: Final Verification Against Acceptance Criteria

**Files:**
- No new edits unless verification exposes a gap.

- [ ] **Step 1: Backend focused verification**

Run:

```bash
cd backend
.venv/bin/python -m pytest tests/modules/admin/test_platform.py tests/modules/identity/test_auth.py -q
```

Expected: PASS, or report exact pre-existing failures if unrelated.

- [ ] **Step 2: Frontend verification**

Run:

```bash
cd frontend
npm run test -- AppShell
npm run lint
```

Expected: PASS.

- [ ] **Step 3: Admin frontend verification**

Run:

```bash
cd admin-frontend
npm run lint
```

Expected: PASS.

- [ ] **Step 4: Acceptance checklist**

Verify each criterion explicitly:

```text
AC1: CompanyAccessStatus excludes "试用"; backend rejects "试用".
AC2: Platform create defaults to formal service and service expiry.
AC3: Platform admin UI shows service expiry and no trial controls.
AC4: Business frontend has service expiry wording and no trial wording.
AC5: Expired formal service blocks business APIs but allows /auth/me.
AC6: Suspended company behavior unchanged.
AC7: Migration converts old trial rows to formal rows and preserves old end date as service expiry.
AC8: No unrelated business module files changed except tests/auth type consumers.
AC9: Search audit and focused tests were run.
```

## Self-Review

- Spec coverage: the plan covers acceptance criteria before implementation, safety boundaries, test-first behavior, trial removal, service expiry replacement, migration safety, final search audit, and final criteria-based verification.
- Placeholder scan: no placeholders remain.
- Type consistency: `service_started_at`, `service_expires_at`, `service_days`, `CompanyAccessStatus = "正式" | "停用"` are used consistently.
