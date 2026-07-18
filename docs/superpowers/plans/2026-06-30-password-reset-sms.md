# Password Reset With SMS Verification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用户忘记密码时，可以用已绑定手机号接收短信验证码并自助重置密码，同时保留管理员重置和服务器脚本作为兜底。

**Architecture:** 账号身份仍以 `users` 表和 Supabase Auth 为准，手机号作为本系统的强绑定登录和找回密码凭据。后端在 `identity` 模块内新增公开但防枚举的密码重置流程，短信发送封装在 `shared/sms` 基础设施里，验证码只保存 HMAC 摘要和状态，不保存明文。前端主系统和平台后台登录页都接入三步找回流程：发送验证码、校验验证码、设置新密码。

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, Redis rate limit, Supabase Auth REST admin API, Aliyun SMS `SendSms`, Next.js App Router, TypeScript, existing auth API client.

---

## Current State

- `users.phone` 已存在，字段唯一、可空，并支持用户名或手机号登录。
- `AuthService.update_password()` 已支持登录后改密码，并会 `auth_version += 1` 让旧 token 失效。
- `UserService.reset_password()` 支持本公司超级管理员重置员工密码。
- `PlatformService.reset_admin_password()` 支持平台管理员重置客户公司管理员密码。
- `scripts/reset_user_password.py` 是生产服务器兜底脚本，之前生产恢复密码时已验证过 RLS 绕过路径。
- 运维手册 `docs/runbooks/operations-runbook.md` 目前写的是“当前阶段不依赖邮箱或短信找回密码”，本功能上线时必须同步改掉这条规则。
- 主系统登录页 `frontend/src/app/(public)/login/page.tsx` 现在的“忘记密码”只是提示联系管理员。
- 平台后台登录页 `admin-frontend/src/app/login/page.tsx` 还没有自助找回密码流程。
- `backend/app/shared/security/rate_limit.py` 已有 Redis 滑动窗口限流；生产环境 Redis 不可用时会 fail-closed。
- `backend/requirements.txt` 已有阿里云 OCR SDK 和 `alibabacloud_tea_openapi`，还没有短信 SDK `alibabacloud_dysmsapi20170525`。

## Product Rules

### Must Have

- 用户只能通过已绑定手机号找回自己的账号密码。
- 发送验证码接口不能告诉调用方“手机号是否存在”或“账号是否停用”。
- 未绑定手机号的账号不能自助找回，只能走公司超级管理员、平台管理员或服务器脚本兜底。
- 新增账号必须绑定手机号；已有账号逐步补齐手机号，补齐前不强制数据库 `NOT NULL`。
- 账号资料页不允许清空已绑定手机号。
- 验证码有效期默认 5 分钟。
- 单个手机号发送冷却默认 60 秒。
- 单个手机号每小时发送次数默认 5 次。
- 单个 IP 每小时请求发送次数默认 20 次。
- 单个验证码最多尝试 5 次。
- 验证码只保存 HMAC 摘要，不保存明文。
- 验证成功后返回一次性 `reset_token`，有效期默认 10 分钟。
- `reset_token` 用完即失效。
- 新密码必须复用现有 `assert_password_strength()` 规则。
- 重置密码成功后必须让旧登录态失效。
- Supabase Auth 模式下必须同步更新 Supabase 用户密码。
- local Auth 模式下必须更新 `users.password_hash`。
- 重置完成后不自动登录，用户回到登录页重新登录。
- 管理员重置和服务器脚本仍保留，作为手机号不可用或用户离职交接时的兜底。

### Should Have

- 登录页找回密码流程显示手机号后四位遮罩提示，不展示真实完整手机号。
- 验证码发送成功文案统一为“如果手机号已绑定账号，验证码会发送到该手机号”。
- 短信发送失败时，前端显示“验证码发送失败，请稍后重试或联系管理员”，后端日志保留 provider code。
- 平台管理员和门店用户都可使用同一组 `/api/v1/auth/password-reset/*` 接口。
- 管理员用户列表能清楚看到哪些账号未绑定手机号。
- 运维脚本提供生产用户手机号绑定缺口报表。

### Not This Phase

- 不做邮箱找回。
- 不做微信小程序找回。
- 不做语音验证码。
- 不让未登录用户修改绑定手机号。
- 不让短信 provider 直接决定本地用户身份。
- 不把验证码、AccessKey、Supabase service role key 写入日志、审计 detail 或前端错误。
- 不在第一版直接把 `users.phone` 改成数据库 `NOT NULL`；必须先完成生产数据清点和补齐。

## Aliyun SMS Notes

执行前核对阿里云官方文档：

- `SendSms` API 文档：[api-dysmsapi-2017-05-25-sendsms](https://help.aliyun.com/zh/sms/developer-reference/api-dysmsapi-2017-05-25-sendsms)
- API 调用入门：[use-sms-api](https://help.aliyun.com/zh/sms/getting-started/use-sms-api)

落地约束：

- 需要在阿里云短信服务里完成实名认证、开通服务、短信签名审核、短信模板审核。
- 短信模板建议固定为：`验证码为${code}，5分钟内有效，请勿泄露。`
- 后端调用 `SendSms` 时传入 `PhoneNumbers`、`SignName`、`TemplateCode`、`TemplateParam`。
- `TemplateParam` 只传 JSON 字符串，例如 `{"code":"123456"}`。
- 不依赖 `SendSms` 做幂等，系统自己用 Redis 和数据库状态控制重复发送。
- AccessKey 使用最小权限 RAM 用户，不使用主账号 AccessKey。
- 生产密钥只放部署环境变量，不提交仓库。

## API Design

### Request Code

```http
POST /api/v1/auth/password-reset/request-code
Content-Type: application/json
```

Request:

```json
{
  "phone": "13800138000"
}
```

Response:

```json
{
  "message": "如果手机号已绑定账号，验证码会发送到该手机号",
  "expires_in_seconds": 300,
  "resend_after_seconds": 60
}
```

Behavior:

- 无论手机号是否存在，响应都返回 200。
- 手机号格式无效时返回 400：`手机号格式不正确`。
- 未绑定账号、账号停用、短信配置关闭时，都不发送短信，但仍返回同一条泛化 message。
- 命中限流时返回 400：`验证码请求过于频繁，请稍后再试`。
- 发送成功后记录 `password_reset_verifications` 一行。

### Verify Code

```http
POST /api/v1/auth/password-reset/verify-code
Content-Type: application/json
```

Request:

```json
{
  "phone": "13800138000",
  "code": "123456"
}
```

Response:

```json
{
  "reset_token": "opaque-one-time-token",
  "expires_in_seconds": 600
}
```

Behavior:

- 验证码错误、过期、已使用、尝试次数耗尽，都返回 400：`验证码无效或已过期`。
- 验证成功后写入 `verified_at`，生成一次性 `reset_token_hash`。
- 返回前端的是原始 `reset_token`，数据库只保存 token HMAC 摘要。

### Confirm Reset

```http
POST /api/v1/auth/password-reset/confirm
Content-Type: application/json
```

Request:

```json
{
  "reset_token": "opaque-one-time-token",
  "new_password": "Store-pass-2026"
}
```

Response:

```json
{
  "message": "密码已重置，请使用新密码登录"
}
```

Behavior:

- `reset_token` 无效、过期或已使用，返回 400：`重置凭证无效或已过期`。
- 新密码不满足强度时复用现有密码强度错误。
- 新密码与当前密码相同时返回 400：`新密码不能与当前密码相同`。
- 重置成功后写入 `consumed_at`，用户 `auth_version += 1`。
- Supabase Auth 模式调用 `SupabaseAuthProvider.update_user_password()`。
- local Auth 模式写入 `get_password_hash(new_password)`。
- 写入审计日志 `action="self_reset_password"`，`resource_type="user"`，detail 不包含手机号明文、验证码或 token。

## Data Model

Create: `backend/app/modules/identity/domain/password_reset_verification.py`

Table: `password_reset_verifications`

Columns:

- `id UUID primary key`
- `user_id UUID not null references users(id) on delete cascade`
- `phone String(30) not null`
- `code_hash String(128) not null`
- `reset_token_hash String(128) nullable unique`
- `status String(20) not null default 'sent'`
- `attempt_count Integer not null default 0`
- `provider String(30) not null default 'aliyun'`
- `provider_biz_id String(120) nullable`
- `client_ip_hash String(128) nullable`
- `user_agent_hash String(128) nullable`
- `expires_at DateTime(timezone=True) not null`
- `verified_at DateTime(timezone=True) nullable`
- `reset_token_expires_at DateTime(timezone=True) nullable`
- `consumed_at DateTime(timezone=True) nullable`
- `created_at DateTime(timezone=True) not null server_default now()`
- `updated_at DateTime(timezone=True) not null server_default now() onupdate now()`

Indexes:

- `ix_password_reset_verifications_user_created_at` on `(user_id, created_at)`
- `ix_password_reset_verifications_phone_created_at` on `(phone, created_at)`
- `ix_password_reset_verifications_reset_token_hash` unique on `reset_token_hash`
- `ix_password_reset_verifications_expires_at` on `expires_at`

Statuses:

- `sent`
- `verified`
- `consumed`
- `expired`
- `locked`

## File Structure

Backend:

- Modify: `backend/requirements.txt`
  - Add `alibabacloud_dysmsapi20170525==4.5.1`.
- Modify: `backend/app/shared/config/settings.py`
  - Add SMS provider, credentials, template and password reset limit settings.
- Create: `backend/app/shared/sms/__init__.py`
  - Export SMS client types.
- Create: `backend/app/shared/sms/client.py`
  - Define `SmsClient` protocol, `SmsSendResult`, and `get_sms_client()`.
- Create: `backend/app/shared/sms/aliyun_sms.py`
  - Wrap Aliyun `SendSms` call and normalize provider errors.
- Create: `backend/tests/shared/sms/test_aliyun_sms.py`
  - Mock Aliyun SDK client and cover success, provider failure, disabled config.
- Create: `backend/app/modules/identity/domain/password_reset_verification.py`
  - SQLAlchemy model for reset verification rows.
- Create: `backend/alembic/versions/0078_add_password_reset_verifications.py`
  - Add table and indexes.
- Modify: `backend/app/modules/identity/contracts/auth.py`
  - Add request/response contracts for the three password reset endpoints.
- Modify: `backend/app/modules/identity/application/auth_service.py`
  - Add password reset request, verification, and confirm logic.
- Modify: `backend/app/modules/identity/api/auth.py`
  - Add public endpoints under `/auth/password-reset/*`.
- Modify: `backend/app/shared/security/rate_limit.py`
  - Add password reset send and verify limits.
- Modify: `backend/app/modules/admin/contracts/platform.py`
  - Keep platform admin password reset unchanged.
- Modify: `backend/app/modules/identity/contracts/user.py`
  - Make user creation phone required at API level once product gate is checked.
- Modify: `backend/app/modules/admin/application/user_service.py`
  - Reject creating or updating users without phone; reject clearing phone.
- Modify: `backend/app/modules/admin/application/platform_service.py`
  - Reject creating platform company admin without phone.
- Test: `backend/tests/modules/identity/test_auth.py`
  - Add self-service reset tests.
- Test: `backend/tests/modules/admin/test_users.py`
  - Add phone required and phone cannot clear tests.
- Test: `backend/tests/modules/admin/test_platform.py`
  - Add platform company admin phone required test.

Frontend:

- Modify: `frontend/src/shared/auth/types/auth.ts`
  - Add password reset request/response types.
- Modify: `frontend/src/shared/auth/api/auth.ts`
  - Add `requestPasswordResetCode`, `verifyPasswordResetCode`, `confirmPasswordReset`.
- Create: `frontend/src/features/auth/components/PasswordResetDialog.tsx`
  - Implement three-step reset UI for main system.
- Create: `frontend/src/features/auth/components/PasswordResetDialog.test.tsx`
  - Cover state transitions and API error copy.
- Modify: `frontend/src/app/(public)/login/page.tsx`
  - Replace the current help modal with the reset dialog.
- Modify: `frontend/src/features/admin/pages/SettingsPage.tsx`
  - Surface bound-phone requirement in profile section if that component owns profile fields.
- Modify: `frontend/src/shared/auth/types/user.ts`
  - Align phone required payload types for user creation/update.

Admin frontend:

- Modify: `admin-frontend/src/shared/auth/types/auth.ts`
  - Add password reset request/response types.
- Modify: `admin-frontend/src/shared/auth/api/auth.ts`
  - Add reset API functions.
- Create: `admin-frontend/src/features/auth/components/PasswordResetDialog.tsx`
  - Implement same flow with platform-backstage visual style.
- Create: `admin-frontend/src/features/auth/components/PasswordResetDialog.test.tsx`
  - Cover success path and generic no-enumeration message.
- Modify: `admin-frontend/src/app/login/page.tsx`
  - Add “忘记密码？” entry.
- Modify: `admin-frontend/src/features/account/AccountSettingsPage.tsx`
  - Mark phone as required and prevent blank submit.
- Modify: `admin-frontend/src/features/platform/CompaniesPage.tsx`
  - Require customer company admin phone during create/edit.

Docs and ops:

- Modify: `docs/runbooks/operations-runbook.md`
  - Replace current manual-only password recovery section with SMS self-service plus manual fallback.
- Modify: `docs/PRODUCT_RULES.md`
  - Add account phone binding and password reset rules.
- Modify: `docs/AI_LOG.md`
  - Record implementation and validation after executing this plan.
- Create: `scripts/report_users_without_phone.py`
  - Print users missing phone, grouped by company and role.

## Task 0: Product And Cloud Service Gate

**Files:**
- Modify: `docs/runbooks/operations-runbook.md`
- Modify: `docs/PRODUCT_RULES.md`

- [ ] **Step 1: Confirm paid cloud service scope**

  Confirm the deployment will use 阿里云短信服务 for mainland China mobile verification, not email, WeChat, or manual-only reset.

- [ ] **Step 2: Apply for SMS service**

  In 阿里云控制台, complete service activation, real-name requirements, SMS signature review, and SMS template review.

  Required template content:

  ```text
  验证码为${code}，5分钟内有效，请勿泄露。
  ```

- [ ] **Step 3: Create least-privilege RAM credentials**

  Create a RAM user or RAM role that can call SMS `SendSms`. Store credentials only in production secret storage.

  Required environment variables:

  ```bash
  ALIYUN_SMS_ACCESS_KEY_ID=
  ALIYUN_SMS_ACCESS_KEY_SECRET=
  ALIYUN_SMS_SIGN_NAME=
  ALIYUN_SMS_TEMPLATE_CODE=
  ALIYUN_SMS_ENDPOINT=dysmsapi.aliyuncs.com
  PASSWORD_RESET_SMS_ENABLED=true
  PASSWORD_RESET_CODE_TTL_SECONDS=300
  PASSWORD_RESET_TOKEN_TTL_SECONDS=600
  PASSWORD_RESET_RESEND_COOLDOWN_SECONDS=60
  PASSWORD_RESET_PHONE_SEND_LIMIT_PER_HOUR=5
  PASSWORD_RESET_IP_SEND_LIMIT_PER_HOUR=20
  PASSWORD_RESET_VERIFY_LIMIT_PER_HOUR=20
  ```

- [ ] **Step 4: Inventory existing users without phone**

  Run the report script after Task 9 exists:

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python ../scripts/report_users_without_phone.py
  ```

  Acceptance:

  - Output lists username, real_name, role, tenant/company id.
  - Output does not include passwords, tokens, or verification codes.
  - Users without phone are tracked before enforcing database `NOT NULL`.

- [ ] **Step 5: Update product rule docs before release**

  In `docs/PRODUCT_RULES.md`, record:

  - New users must bind phone.
  - Existing users without phone can still log in, but cannot self-reset password.
  - Bound phone cannot be cleared through profile or user management.
  - Manual reset paths remain available for exceptional cases.

## Task 1: SMS Infrastructure Client

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `backend/app/shared/config/settings.py`
- Create: `backend/app/shared/sms/__init__.py`
- Create: `backend/app/shared/sms/client.py`
- Create: `backend/app/shared/sms/aliyun_sms.py`
- Test: `backend/tests/shared/sms/test_aliyun_sms.py`

- [ ] **Step 1: Add dependency**

  Add this exact line to `backend/requirements.txt`:

  ```text
  alibabacloud_dysmsapi20170525==4.5.1
  ```

- [ ] **Step 2: Add settings**

  Add settings in `backend/app/shared/config/settings.py` near existing Aliyun OCR settings:

  ```python
  PASSWORD_RESET_SMS_ENABLED: bool = False
  PASSWORD_RESET_CODE_TTL_SECONDS: int = 300
  PASSWORD_RESET_TOKEN_TTL_SECONDS: int = 600
  PASSWORD_RESET_RESEND_COOLDOWN_SECONDS: int = 60
  PASSWORD_RESET_PHONE_SEND_LIMIT_PER_HOUR: int = 5
  PASSWORD_RESET_IP_SEND_LIMIT_PER_HOUR: int = 20
  PASSWORD_RESET_VERIFY_LIMIT_PER_HOUR: int = 20
  ALIYUN_SMS_ACCESS_KEY_ID: str | None = None
  ALIYUN_SMS_ACCESS_KEY_SECRET: str | None = None
  ALIYUN_SMS_ENDPOINT: str = "dysmsapi.aliyuncs.com"
  ALIYUN_SMS_SIGN_NAME: str | None = None
  ALIYUN_SMS_TEMPLATE_CODE: str | None = None
  ALIYUN_SMS_CONNECT_TIMEOUT_MS: int = 5_000
  ALIYUN_SMS_READ_TIMEOUT_MS: int = 10_000
  ```

  Add these fields to `normalize_optional_string`.

- [ ] **Step 3: Add production validation**

  In `validate_production_safety()`, when `PASSWORD_RESET_SMS_ENABLED` is true, require all SMS credentials, sign name, and template code.

  Expected startup failure message format:

  ```text
  ALIYUN_SMS_SIGN_NAME must be set when PASSWORD_RESET_SMS_ENABLED=true in production
  ```

- [ ] **Step 4: Create SMS protocol**

  Create `backend/app/shared/sms/client.py`:

  ```python
  from dataclasses import dataclass
  from typing import Protocol


  class SmsProviderError(Exception):
      def __init__(self, message: str, *, provider_code: str | None = None) -> None:
          super().__init__(message)
          self.provider_code = provider_code


  @dataclass(frozen=True)
  class SmsSendResult:
      provider: str
      biz_id: str | None = None


  class SmsClient(Protocol):
      async def send_password_reset_code(self, *, phone: str, code: str) -> SmsSendResult:
          ...
  ```

- [ ] **Step 5: Create Aliyun implementation**

  Create `backend/app/shared/sms/aliyun_sms.py` with a small adapter around `SendSmsRequest`.

  Required behavior:

  - If `PASSWORD_RESET_SMS_ENABLED=false`, raise `SmsProviderError("sms disabled")`.
  - Use `settings.ALIYUN_SMS_SIGN_NAME`.
  - Use `settings.ALIYUN_SMS_TEMPLATE_CODE`.
  - Send template param exactly as `{"code": code}`.
  - Return `SmsSendResult(provider="aliyun", biz_id=response.body.biz_id)`.
  - Raise `SmsProviderError("sms provider rejected request", provider_code=response.body.code)` when provider code is not `OK`.

- [ ] **Step 6: Write unit tests**

  Add tests in `backend/tests/shared/sms/test_aliyun_sms.py`:

  - `test_aliyun_sms_sends_password_reset_code_with_template_param`
  - `test_aliyun_sms_disabled_rejects_send`
  - `test_aliyun_sms_provider_error_includes_code`

- [ ] **Step 7: Run SMS tests**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python -m pytest tests/shared/sms/test_aliyun_sms.py -q
  ```

  Expected: all tests pass without real network calls.

## Task 2: Verification Model And Migration

**Files:**
- Create: `backend/app/modules/identity/domain/password_reset_verification.py`
- Create: `backend/alembic/versions/0078_add_password_reset_verifications.py`
- Test: `backend/tests/modules/identity/test_auth.py`

- [ ] **Step 1: Create domain model**

  Implement the model described in `Data Model`. Keep it in the identity module because the row is part of auth recovery, not a general messaging log.

- [ ] **Step 2: Create migration**

  Add `backend/alembic/versions/0078_add_password_reset_verifications.py` with revision `0078` and `down_revision = "0077"`.

  Upgrade must:

  - Create `password_reset_verifications`.
  - Add check constraint for status values.
  - Create indexes listed in `Data Model`.

  Downgrade must:

  - Drop indexes.
  - Drop table.

- [ ] **Step 3: Import model**

  Ensure the model is imported through the same metadata path used by tests and Alembic so `Base.metadata.create_all` creates it in SQLite test runs.

- [ ] **Step 4: Run migration sanity check**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python -m pytest tests/modules/identity/test_auth.py::test_default_admin_can_login_and_get_me -q
  ```

  Expected: existing auth test still passes.

## Task 3: Password Reset Contracts

**Files:**
- Modify: `backend/app/modules/identity/contracts/auth.py`
- Modify: `frontend/src/shared/auth/types/auth.ts`
- Modify: `admin-frontend/src/shared/auth/types/auth.ts`

- [ ] **Step 1: Add backend Pydantic contracts**

  Add:

  ```python
  class PasswordResetRequestCodeInput(BaseModel):
      phone: str = Field(..., min_length=1, max_length=30)


  class PasswordResetRequestCodeOut(BaseModel):
      message: str
      expires_in_seconds: int
      resend_after_seconds: int


  class PasswordResetVerifyCodeInput(BaseModel):
      phone: str = Field(..., min_length=1, max_length=30)
      code: str = Field(..., min_length=4, max_length=6)


  class PasswordResetVerifyCodeOut(BaseModel):
      reset_token: str
      expires_in_seconds: int


  class PasswordResetConfirmInput(BaseModel):
      reset_token: str = Field(..., min_length=32, max_length=256)
      new_password: str = Field(..., min_length=6, max_length=64)


  class PasswordResetMessageOut(BaseModel):
      message: str
  ```

- [ ] **Step 2: Add frontend TypeScript types**

  Add matching interfaces in both frontend auth type files:

  ```ts
  export interface PasswordResetRequestCodePayload {
    phone: string;
  }

  export interface PasswordResetRequestCodeResponse {
    message: string;
    expires_in_seconds: number;
    resend_after_seconds: number;
  }

  export interface PasswordResetVerifyCodePayload {
    phone: string;
    code: string;
  }

  export interface PasswordResetVerifyCodeResponse {
    reset_token: string;
    expires_in_seconds: number;
  }

  export interface PasswordResetConfirmPayload {
    reset_token: string;
    new_password: string;
  }

  export interface PasswordResetMessageResponse {
    message: string;
  }
  ```

- [ ] **Step 3: Run type-adjacent tests**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/frontend
  npm run test
  ```

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/admin-frontend
  npm run test
  ```

  Expected: existing tests pass before UI changes.

## Task 4: Password Reset Service

**Files:**
- Modify: `backend/app/modules/identity/application/auth_service.py`
- Modify: `backend/app/shared/security/security.py`
- Test: `backend/tests/modules/identity/test_auth.py`

- [ ] **Step 1: Add helper functions**

  In `security.py`, add helpers:

  ```python
  def create_otp_code(length: int = 6) -> str:
      ...


  def create_opaque_token(byte_length: int = 32) -> str:
      ...


  def hmac_token(value: str, *, purpose: str) -> str:
      ...
  ```

  Requirements:

  - `create_otp_code()` uses `secrets.randbelow`.
  - OTP is numeric and zero-padded.
  - `hmac_token()` uses `settings.SECRET_KEY` and includes purpose in the signing input.

- [ ] **Step 2: Add phone normalization**

  In `AuthService`, add `_normalize_mainland_phone(value: str) -> str`.

  Behavior:

  - Remove spaces and hyphens.
  - Accept `+86` prefix and convert to 11-digit mainland number.
  - Accept only `1` followed by 10 digits.
  - Reject invalid format with `BadRequestError("手机号格式不正确")`.

- [ ] **Step 3: Add no-enumeration user lookup**

  Add `_get_password_reset_user_by_phone(phone: str) -> User | None`.

  Behavior:

  - Query with RLS bypass.
  - Return enabled user only.
  - Return `None` if no user, disabled user, or user has no `auth_user_id` in Supabase mode.
  - Do not raise user-specific errors.

- [ ] **Step 4: Add request code service method**

  Add `request_password_reset_code(data, *, client_ip, user_agent)`.

  Behavior:

  - Normalize phone.
  - Enforce send limits.
  - Always return `PasswordResetRequestCodeOut` with generic message.
  - If user is not eligible, do not call SMS provider.
  - If eligible, generate 6-digit code.
  - Save HMAC code hash, expiry, client hash, and provider result.
  - Send SMS through `get_sms_client().send_password_reset_code()`.
  - If provider send fails, raise `BadRequestError("验证码发送失败，请稍后重试")`.

- [ ] **Step 5: Add verify code service method**

  Add `verify_password_reset_code(data, *, client_ip)`.

  Behavior:

  - Normalize phone and code.
  - Enforce verify limits.
  - Load latest `sent` row for phone where `expires_at > now`.
  - Increment `attempt_count` on every failed match.
  - At 5 failed attempts, mark row `locked`.
  - On match, set `verified_at`, status `verified`, create opaque `reset_token`, store token HMAC, set token expiry, return raw token.

- [ ] **Step 6: Add confirm reset service method**

  Add `confirm_password_reset(data)`.

  Behavior:

  - Hash incoming token with purpose `password-reset-token`.
  - Load matching row where status `verified`, token not expired, `consumed_at is None`.
  - Load user with RLS bypass.
  - Validate password strength.
  - Reject same password in local mode using `verify_password()`.
  - In Supabase mode, call `update_user_password()`.
  - In local mode, write `password_hash`.
  - Increment `auth_version`.
  - Mark verification consumed.
  - Write audit log using the user as actor and resource.
  - Flush and refresh as needed.

- [ ] **Step 7: Add backend tests**

  Add tests:

  - `test_password_reset_request_code_sends_sms_for_bound_phone`
  - `test_password_reset_request_code_does_not_enumerate_unknown_phone`
  - `test_password_reset_verify_code_returns_one_time_token`
  - `test_password_reset_confirm_updates_local_password_and_invalidates_token`
  - `test_password_reset_confirm_updates_supabase_password`
  - `test_password_reset_code_locks_after_failed_attempts`
  - `test_password_reset_rejects_unbound_account`
  - `test_password_reset_rejects_reused_reset_token`
  - `test_password_reset_does_not_log_code_or_token`

- [ ] **Step 8: Run auth tests**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python -m pytest tests/modules/identity/test_auth.py -q
  ```

  Expected: all identity auth tests pass.

## Task 5: Public API Routes And Rate Limits

**Files:**
- Modify: `backend/app/modules/identity/api/auth.py`
- Modify: `backend/app/shared/security/rate_limit.py`
- Test: `backend/tests/shared/security/test_rate_limit.py`
- Test: `backend/tests/modules/identity/test_auth.py`

- [ ] **Step 1: Add client metadata helper**

  Reuse existing `_client_ip(request)` in `auth.py` and pass `request.headers.get("user-agent")` into the service.

- [ ] **Step 2: Add routes**

  Add:

  ```python
  @router.post("/password-reset/request-code", response_model=PasswordResetRequestCodeOut)
  async def request_password_reset_code(...):
      ...

  @router.post("/password-reset/verify-code", response_model=PasswordResetVerifyCodeOut)
  async def verify_password_reset_code(...):
      ...

  @router.post("/password-reset/confirm", response_model=PasswordResetMessageOut)
  async def confirm_password_reset(...):
      ...
  ```

- [ ] **Step 3: Add rate limit helpers**

  Add functions:

  - `enforce_password_reset_send_rate_limit(phone: str, client_ip: str | None)`
  - `record_password_reset_send(phone: str, client_ip: str | None)`
  - `enforce_password_reset_verify_rate_limit(phone: str, client_ip: str | None)`
  - `record_password_reset_verify_failure(phone: str, client_ip: str | None)`

  Key format:

  ```text
  ratelimit:password-reset:send:phone:<sha256>
  ratelimit:password-reset:send:ip:<sha256>
  ratelimit:password-reset:verify:phone:<sha256>
  ratelimit:password-reset:verify:ip:<sha256>
  ```

- [ ] **Step 4: Check CSRF behavior**

  Public reset routes do not require auth cookies. Existing CSRF middleware only checks unsafe methods when the auth cookie is present. Add a regression test:

  - no auth cookie, no CSRF header, request-code returns 200 or validation error, not 403.
  - with auth cookie and no CSRF header, route returns 403.

- [ ] **Step 5: Run route and rate limit tests**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python -m pytest tests/modules/identity/test_auth.py tests/shared/security/test_rate_limit.py -q
  ```

  Expected: all tests pass.

## Task 6: Strong Phone Binding

**Files:**
- Modify: `backend/app/modules/identity/contracts/user.py`
- Modify: `backend/app/modules/identity/application/auth_service.py`
- Modify: `backend/app/modules/admin/application/user_service.py`
- Modify: `backend/app/modules/admin/application/platform_service.py`
- Modify: `frontend/src/shared/auth/types/user.ts`
- Modify: `admin-frontend/src/shared/auth/types/user.ts`
- Test: `backend/tests/modules/admin/test_users.py`
- Test: `backend/tests/modules/admin/test_platform.py`
- Test: `backend/tests/modules/identity/test_auth.py`

- [ ] **Step 1: Require phone for new users**

  Change `UserCreate.phone` to required at API level:

  ```python
  phone: str = Field(..., min_length=1, max_length=30)
  ```

  Normalize and validate with the same mainland phone helper.

- [ ] **Step 2: Require phone for platform company admin creation**

  In platform company create contract and service, reject blank phone with:

  ```text
  管理员手机号不能为空
  ```

- [ ] **Step 3: Prevent clearing phone**

  In profile and user update services, if `phone` is supplied as blank or `None`, raise:

  ```text
  手机号不能为空
  ```

- [ ] **Step 4: Keep database nullable for existing data**

  Do not add database `NOT NULL` in this phase. Keep `nullable=True` until the production report shows zero real users missing phone.

- [ ] **Step 5: Add backend tests**

  Add tests:

  - creating user without phone returns 400.
  - updating user phone to blank returns 400.
  - profile update phone blank returns 400.
  - platform company admin create without phone returns 400.
  - existing user with phone can update real name without resubmitting phone.

- [ ] **Step 6: Align frontend types**

  Change create payloads so phone is required where user creation forms submit new accounts.

- [ ] **Step 7: Run admin and auth tests**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python -m pytest tests/modules/admin/test_users.py tests/modules/admin/test_platform.py tests/modules/identity/test_auth.py -q
  ```

  Expected: all tests pass.

## Task 7: Main Frontend Password Reset Flow

**Files:**
- Modify: `frontend/src/shared/auth/api/auth.ts`
- Modify: `frontend/src/shared/auth/types/auth.ts`
- Create: `frontend/src/features/auth/components/PasswordResetDialog.tsx`
- Create: `frontend/src/features/auth/components/PasswordResetDialog.test.tsx`
- Modify: `frontend/src/app/(public)/login/page.tsx`

- [ ] **Step 1: Add API functions**

  Add:

  ```ts
  export async function requestPasswordResetCode(
    payload: PasswordResetRequestCodePayload,
  ): Promise<PasswordResetRequestCodeResponse> {
    const res = await apiClient.post<PasswordResetRequestCodeResponse>(
      `${BASE}/password-reset/request-code`,
      payload,
    );
    return res.data;
  }
  ```

  Add matching `verifyPasswordResetCode()` and `confirmPasswordReset()`.

- [ ] **Step 2: Create dialog component**

  The component state machine:

  - `phone`: user enters phone.
  - `code`: user enters code.
  - `new_password`: user enters new password.
  - `done`: show success message and return to login.

  Required controls:

  - phone input with `autoComplete="tel"`.
  - code input with `inputMode="numeric"`.
  - new password input with `autoComplete="new-password"`.
  - resend button disabled during cooldown.
  - close button.

- [ ] **Step 3: Replace help modal**

  In `frontend/src/app/(public)/login/page.tsx`, replace the existing “联系管理员” modal with `PasswordResetDialog`.

- [ ] **Step 4: Add UI tests**

  Add tests:

  - requesting code displays generic success message.
  - verify code advances to password step.
  - confirm password displays success message.
  - API failure displays returned error.
  - resend button stays disabled during cooldown.

- [ ] **Step 5: Run frontend tests and lint**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/frontend
  npm run test
  npm run lint
  ```

  Expected: tests and lint pass.

## Task 8: Admin Frontend Password Reset Flow

**Files:**
- Modify: `admin-frontend/src/shared/auth/api/auth.ts`
- Modify: `admin-frontend/src/shared/auth/types/auth.ts`
- Create: `admin-frontend/src/features/auth/components/PasswordResetDialog.tsx`
- Create: `admin-frontend/src/features/auth/components/PasswordResetDialog.test.tsx`
- Modify: `admin-frontend/src/app/login/page.tsx`
- Modify: `admin-frontend/src/features/account/AccountSettingsPage.tsx`
- Modify: `admin-frontend/src/features/platform/CompaniesPage.tsx`

- [ ] **Step 1: Add admin API functions**

  Add the same reset API functions as the main frontend.

- [ ] **Step 2: Add admin dialog**

  Match the compact platform-backstage style in `admin-frontend/src/app/login/page.tsx`. Do not reuse the main frontend visual component by cross-importing across app roots.

- [ ] **Step 3: Add login entry**

  Add a “忘记密码？” text button below the password input or above the submit button.

- [ ] **Step 4: Require phone in account settings**

  In `AccountSettingsPage`, reject blank `phone` before submit with:

  ```text
  请输入手机号
  ```

- [ ] **Step 5: Require phone in customer company admin forms**

  In `CompaniesPage`, keep phone required for create/edit flows and block reset dialog submissions that accidentally clear phone.

- [ ] **Step 6: Add admin frontend tests**

  Add tests:

  - platform login reset dialog opens.
  - generic request-code message renders.
  - blank phone in account settings is rejected before API call.

- [ ] **Step 7: Run admin frontend tests and lint**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/admin-frontend
  npm run test
  npm run lint
  ```

  Expected: tests and lint pass.

## Task 9: Ops Report Script And Runbook

**Files:**
- Create: `scripts/report_users_without_phone.py`
- Modify: `docs/runbooks/operations-runbook.md`
- Modify: `docs/PRODUCT_RULES.md`

- [ ] **Step 1: Add report script**

  Script behavior:

  - Load backend settings and DB session.
  - Query users where `phone is null` or trimmed phone is empty.
  - Print `id`, `tenant_id`, `username`, `real_name`, `role`, `status`.
  - Exit 0 when no rows are missing phone.
  - Exit 2 when rows are missing phone.

- [ ] **Step 2: Document password recovery**

  Replace manual-only section in `docs/runbooks/operations-runbook.md` with:

  - 用户自助：登录页使用绑定手机号接收验证码。
  - 员工兜底：本公司超级管理员在系统用户里重置。
  - 客户公司管理员兜底：平台管理员在客户公司管理里重置。
  - 平台管理员兜底：服务器脚本 `scripts/reset_user_password.py`。
  - 用户无手机号：先由管理员核验身份并补绑手机号，再让用户自助改密或由管理员重置。

- [ ] **Step 3: Document provider settings**

  Add required SMS env vars and deployment checks to the runbook.

- [ ] **Step 4: Run docs check**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan
  python3 scripts/check_docs.py
  ```

  Expected: documentation check passes.

## Task 10: End-To-End Verification

**Files:**
- Modify: `docs/AI_LOG.md`

- [ ] **Step 1: Backend test suite**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/backend
  .venv/bin/python -m pytest tests/modules/identity/test_auth.py tests/modules/admin/test_users.py tests/modules/admin/test_platform.py tests/shared/security/test_rate_limit.py tests/shared/sms/test_aliyun_sms.py -q
  ```

  Expected: all selected backend tests pass.

- [ ] **Step 2: Frontend test and lint**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/frontend
  npm run test
  npm run lint
  ```

  Expected: tests and lint pass.

- [ ] **Step 3: Admin frontend test and lint**

  ```bash
  cd /Users/qianqian/Develpoment/jincheguan/admin-frontend
  npm run test
  npm run lint
  ```

  Expected: tests and lint pass.

- [ ] **Step 4: Browser smoke**

  Start backend, frontend, and admin frontend locally. Verify:

  - Main login page opens reset dialog.
  - Requesting code with unknown phone shows generic success message.
  - Requesting code with bound phone calls mocked SMS client in local test mode.
  - Wrong code is rejected.
  - Correct code allows password reset.
  - Old token cannot access `/api/v1/auth/me`.
  - New password can login.
  - Reset token cannot be reused.

- [ ] **Step 5: Production dry run before enabling real sends**

  Deploy with:

  ```bash
  PASSWORD_RESET_SMS_ENABLED=false
  ```

  Verify:

  - App starts.
  - Existing login still works.
  - Manual admin reset still works.
  - Request-code endpoint returns generic message and sends no SMS.

- [ ] **Step 6: Production enablement**

  After SMS signature and template are approved, deploy with:

  ```bash
  PASSWORD_RESET_SMS_ENABLED=true
  ```

  Verify with one internal test account:

  - SMS received.
  - Password reset succeeds.
  - Old login session is invalidated.
  - Audit log has `self_reset_password`.
  - No raw code or token appears in application logs.

- [ ] **Step 7: Append AI log**

  Append `docs/AI_LOG.md` with:

  - Scope.
  - Files changed.
  - Verification commands.
  - Production enablement status.
  - Remaining gaps, especially real SMS approval or real production smoke if not completed.

## Rollback Plan

- Set `PASSWORD_RESET_SMS_ENABLED=false` to stop sending SMS while keeping current login and administrator reset paths.
- Keep the new endpoints deployed but inactive for real sends; request-code returns generic no-send behavior.
- If password reset confirm has a defect, disable the frontend entry and keep backend endpoint behind SMS disabled config.
- Existing administrator reset APIs and `scripts/reset_user_password.py` remain usable.
- Do not drop `password_reset_verifications` during incident rollback; preserve rows for investigation.

## Acceptance Checklist

- [ ] Unknown phone cannot be distinguished from known phone by response body.
- [ ] Unknown phone does not send SMS.
- [ ] Bound phone sends exactly one SMS per successful request.
- [ ] Repeated sends respect cooldown and hourly limits.
- [ ] Verification code expires after 5 minutes.
- [ ] Wrong code locks after 5 failed attempts.
- [ ] Reset token expires after 10 minutes.
- [ ] Reset token is one-time use.
- [ ] Password strength is identical to existing password update rules.
- [ ] Reset success invalidates old access tokens and refresh sessions.
- [ ] Supabase password updates through provider admin API.
- [ ] local Auth password updates `users.password_hash`.
- [ ] New user creation requires phone.
- [ ] Profile and user management cannot clear phone.
- [ ] Existing users without phone can still login.
- [ ] Existing users without phone cannot self-reset password.
- [ ] Frontend and admin frontend both expose reset flow.
- [ ] Runbook no longer says password recovery is manual-only.
- [ ] SMS credentials are required in production only when SMS reset is enabled.
- [ ] Logs and audit entries do not contain code, reset token, AccessKey, service role key, or full SMS payload.
