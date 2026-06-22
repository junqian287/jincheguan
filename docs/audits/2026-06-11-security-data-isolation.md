# 2026-06-11 第一轮上线前审计：安全与数据隔离

> 范围：认证、会话、权限、公司/租户数据隔离、RLS、上传存储、敏感信息、AI 助手安全边界、前端认证与权限入口。  
> 方式：只读审计 + 定向测试 + 子代理并行复核。未修改业务代码。  
> 重要限制：这是上线前第一轮安全与数据隔离审计，不是全仓库逐文件形式化证明，也没有完成采购/销售/库存/财务全业务逻辑审计。审计基于当前工作树；当前仓库已有大量未提交改动。

## 总结

没有发现明确的 P0，例如“未登录可访问业务数据”“普通用户可直接读取其他公司全量数据”“平台管理接口无保护”这类问题。

系统不是裸奔状态。当前代码已经有一批关键防线：业务路由整体挂 active user 校验；多数写接口通过权限依赖进入 service；生产配置有强校验；Postgres RLS 已覆盖大量租户表；上传对象路径带租户前缀；业务实体中的身份证和密钥有加密/遮蔽处理；前端没有把认证 token 存进 localStorage。

但还不建议直接拿去收费上线。第一轮发现 3 个 P1 和多项 P2。P1 建议上线前先修，并用生产同款 Postgres/RLS 环境复验。

## 后续修复状态（2026-06-11 10:01 +08:00）

本报告下方保留第一轮原始发现和证据；以下为后续多轮修复后的当前状态。

- P1-1 已修：`vehicle_units` RLS 已覆盖采购换货来源，见 `backend/alembic/versions/0075_fix_vehicle_units_source_order_rls.py` 和 `backend/tests/shared/migrations/test_vehicle_units_rls.py`。
- P1-2 已修：浏览器登录/刷新响应体不再返回 `access_token`，见 `backend/app/modules/identity/contracts/auth.py` 和 `backend/tests/modules/identity/test_auth.py`。
- P1-3 已修：助手记忆、任务上下文、审计自由文本已增加嵌入式手机号/身份证脱敏与测试，见 `backend/app/shared/security/pii_redaction.py`、`backend/app/modules/assistant/application/security.py`、`backend/tests/modules/assistant/test_security_redaction.py`、`backend/tests/modules/audit/test_audit_redaction.py`。
- P2-1 已修：CSRF 判断已按“请求携带登录 Cookie 就要求 CSRF”处理，`Authorization` header 不再让带 Cookie 的 unsafe 请求跳过校验。
- P2-2 已收敛：`vehicle_units` 相关高风险查询和 RLS 策略已补租户/来源约束，仍建议生产同款 Postgres/RLS 环境继续保留集成验证。
- P2-3 已修：前端本地持久状态已按认证 scope 隔离，并有 `frontend/src/shared/lib/auth-scoped-storage.test.ts` 覆盖。
- P2-4 已修：前端路由权限补齐 dashboard、assistant 管理页等规则，并有 `frontend/src/shared/auth/permissions.test.ts` 覆盖。
- P2-5 已修：权限失败已返回 403，相关后端权限测试已更新。
- P2-6 已修：生产登录限流 Redis 不可用时 fail-closed，见 `backend/app/shared/security/rate_limit.py` 和 `backend/tests/shared/security/test_rate_limit.py`。
- P2-7 已修：公网 staging 已套用生产级安全校验，见 `backend/app/shared/config/settings.py` 和 `backend/tests/shared/config/test_config.py`。
- P2-8 已按当前获客方式收敛：公开试用申请页和订阅页已删除，登录页和营销页改为提示微信联系销售顾问，由后台统一开通账号；暂不接入 lead/CRM/邮件/通知链路。
- 额外修复：生产巡检脚本现在把缺失 `PII_FERNET_KEYS` 视为错误；备份巡检兼容 BSD/macOS `stat`，并支持阿里云 OSS 部署跳过旧 MinIO 备份检查。

## 已验证命令

```bash
cd backend && .venv/bin/pytest tests/shared/config/test_config.py tests/modules/identity/test_auth.py tests/modules/admin/test_permissions.py tests/shared/storage/test_upload.py tests/modules/audit/test_audit_redaction.py tests/modules/admin/test_platform.py -q
```

结果：`75 passed in 2.92s`

```bash
cd backend && .venv/bin/pytest tests/modules/assistant/test_stock_in_agent.py::test_main_agent_creates_counterparty_with_id_card_after_confirmation tests/modules/assistant/test_stock_in_agent.py::test_main_agent_updates_and_queries_counterparty_id_card tests/modules/assistant/test_stock_in_agent.py::test_assistant_task_context_is_tenant_isolated -q
```

结果：`3 passed in 0.59s`

PII 自由文本脱敏复现：

```bash
cd backend && .venv/bin/python - <<'PY'
from app.modules.assistant.application.security import redact_sensitive_text
from app.modules.audit.application.audit_log_service import to_audit_detail

sample = '新增客户张三，身份证号11010119900101567X，电话13900001111'
print('assistant:', redact_sensitive_text(sample))
print('audit:', to_audit_detail({'message': sample, 'id_card_number': '11010119900101567X'}))
PY
```

输出显示助手文本原样保留身份证和手机号，审计日志只遮蔽字段名为 `id_card_number` 的值，`message` 中嵌入的身份证和手机号原样保留。

## 正向控制

- 业务 API 整体挂在 `protected_router`，统一经过 `get_current_active_user`：`backend/app/bootstrap/api_router.py:35`。
- 生产环境会拒绝弱 `SECRET_KEY`、非安全 cookie、localhost/wildcard CORS、默认 S3/DB 密码、未配置 PII 密钥、非 Supabase auth 等：`backend/app/shared/config/settings.py:160`。
- 后端有 CSRF 中间件、安全响应头、生产环境隐藏 OpenAPI 的控制：`backend/app/bootstrap/application.py:48`。
- RLS 通过 migration 覆盖用户、租户主表、子表、company_access、assistant memory、warehouse stock、profit lines 等。
- 上传对象 key 使用 `tenants/<owner>/<category>/...`，并在解析对象引用时校验 owner。
- 前端统一 API client 使用 cookie + CSRF header，没有发现认证 token 写入 localStorage/sessionStorage。

## P0

未发现。

## P1

### P1-1：`vehicle_units` RLS 策略落后于采购换货台账变更

影响：生产 Postgres/RLS 下，采购换货确认可能被 RLS `WITH CHECK` 拒绝，或换入车架后续对普通公司用户不可见。这个问题更像“生产可用性 + 数据隔离策略错误”，不是已证实的数据泄露。

证据：

- `VehicleUnit.order_id` 现在允许为空，且新增 `source_order_type/source_order_id/source_order_no`：`backend/app/modules/procurement/domain/stock_in.py:159`。
- 旧 RLS 子表策略仍只把 `vehicle_units.order_id` 关联到 `stock_in_orders.id`：`backend/alembic/versions/0064_supabase_auth_sessions_and_rls.py:46`、`backend/alembic/versions/0064_supabase_auth_sessions_and_rls.py:159`。
- `0072` migration 把 `vehicle_units.order_id` 改成 nullable，并新增 source order 字段，但没有同步更新 RLS policy：`backend/alembic/versions/0072_purchase_exchange_frame_ledger.py:33`。
- 采购换货确认确实插入 `VehicleUnit(order_id=None, source_order_type="purchase_exchange")`：`backend/app/modules/procurement/application/purchase_exchange_service.py:523`。

验证方式：

1. 用真实 Postgres 跑到最新 migration。
2. 用普通公司用户创建并确认采购换货单，包含换出车架和换入车架。
3. 观察确认接口是否被 RLS 拒绝；若确认通过，再用同用户查询换入车架是否可见。

建议修复：

- 为 `vehicle_units` 增加能覆盖 `source_order_type='purchase_exchange'` 的 RLS policy，或引入明确的 `owner_user_id` 并迁移/回填。
- 补真实 Postgres/RLS 集成测试，至少覆盖 `stock_in` 和 `purchase_exchange` 两种来源。

### P1-2：登录/刷新响应体仍返回 `access_token`，削弱 HttpOnly Cookie 边界

影响：后端已经设置 HttpOnly cookie，但 JSON 响应体同时返回 bearer token。任何运行在前端 origin 的 XSS、第三方脚本、错误日志或调试采集，都可能读到 token。后端又接受 `Authorization: Bearer`，所以 HttpOnly 的收益被削弱。

证据：

- `LoginOut` 包含 `access_token`：`backend/app/modules/identity/contracts/auth.py:11`。
- 登录和刷新接口 response model 都是 `LoginOut`：`backend/app/modules/identity/api/auth.py:46`、`backend/app/modules/identity/api/auth.py:68`。
- `login_session` 和 `refresh_supabase_session` 都把 access token 放进响应对象：`backend/app/modules/identity/application/auth_service.py:78`、`backend/app/modules/identity/application/auth_service.py:173`。
- Cookie 本身是 HttpOnly：`backend/app/modules/identity/application/auth_service.py:390`。
- 后端接受 bearer token：`backend/app/modules/identity/application/auth_service.py:462`。

验证方式：

1. 调用 `POST /api/v1/auth/login`。
2. 检查 JSON body 是否包含 `access_token`。
3. 用该 token 调 `Authorization: Bearer <token>` 访问 `/api/v1/auth/me`。

建议修复：

- 浏览器登录/刷新接口只返回 `user` 和必要元数据，不返回 access token。
- 如确实需要面向机器调用的 bearer token，单独设计非浏览器 API，权限、过期时间、审计和 CORS 策略分开。

### P1-3：AI 助手记忆/任务上下文/审计自由文本会保留嵌入式 PII

影响：用户在 AI 对话里输入“身份证号/手机号”等自由文本时，可能原样进入 assistant conversation、task context 或 audit detail。业务实体字段上的身份证加密和遮蔽并不能覆盖这条路径。

证据：

- 助手脱敏只处理敏感 key 和带标签的密码/密钥，不处理身份证号和手机号模式：`backend/app/modules/assistant/application/security.py:9`、`backend/app/modules/assistant/application/security.py:63`。
- task context 保存时调用 `redact_sensitive_data`，但底层文本脱敏缺少 PII 规则：`backend/app/modules/assistant/application/memory_service.py:187`。
- 对话记忆保存用户消息时调用 `redact_sensitive_text`：`backend/app/modules/assistant/application/main_agent_service.py:690`。
- 审计日志只在字段名或整段字符串像 PII 时遮蔽，嵌入在句子里的 PII 不会被遮蔽：`backend/app/modules/audit/application/audit_log_service.py:123`。
- 本报告上方的手工命令已经复现。

建议修复：

- 在助手安全模块和审计 sanitizer 中加入文本级手机号、身份证号等 PII regex 脱敏。
- 给 `assistant_conversation_messages`、`assistant_task_contexts`、audit detail 增加嵌入式 PII 测试。
- 回查已有生产/测试数据，决定是否需要一次性清理旧 conversation/task context/audit detail。

## P2

### P2-1：CSRF 跳过条件和认证取 token 顺序不一致

影响：CSRF 中间件看到任意 `Authorization` header 就跳过校验；但认证逻辑优先用 cookie，只有没有 cookie 才用 bearer。带 cookie 的 unsafe 请求如果附带任意 Authorization header，可能跳过 CSRF 后仍按 cookie 身份执行。正常 CORS 配置下风险较低，若可信 origin 被 XSS 或 CORS 配错，风险上升。

证据：`backend/app/bootstrap/application.py:68`、`backend/app/modules/identity/application/auth_service.py:462`。

建议：认证和 CSRF 对“本次请求到底使用 cookie 还是 bearer”的判断保持一致；只有确实采用 bearer 认证时才跳过 CSRF。

### P2-2：`VehicleUnit.frame_number` 全局主键 + 部分查询缺少显式租户过滤

影响：SQLite 测试环境可能看到其他租户车架；Postgres/RLS 环境可能从“查不到重复”变成插入时全局 PK 冲突或 500。不是已证实泄露，但会制造环境差异。

证据：

- `frame_number` 是 `vehicle_units` 主键，模型本身没有 `owner_user_id`：`backend/app/modules/procurement/domain/stock_in.py:176`。
- 入库确认重复车架检查只按 `VehicleUnit.frame_number` 查。
- 库存锁定也有按车架查 `VehicleUnit` 的路径。

建议：关键查询显式 join 到租户主表，或给 `vehicle_units` 增加 `owner_user_id` 并建立 `(owner_user_id, frame_number)` 级别约束；再补跨租户重复车架测试。

### P2-3：前端 localStorage 页面状态未按用户/公司隔离

影响：同一浏览器换账号后，搜索词、选中对象 ID、AI conversation id 等可能残留。后端仍会拦截越权数据，但体验上可能泄露上一个账号的关键词、手机号、VIN 或业务上下文。

证据：

- 通用页面状态 key 只包含页面 key，不包含 user/company：`frontend/src/shared/layout/hooks/usePersistentPageState.ts:5`。
- AI 会话 id 使用全局 localStorage key：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx:95`。

建议：localStorage key 加入当前用户或公司 scope；退出登录时清理业务状态；对可能含手机号/VIN/客户名的搜索词降低持久化范围。

### P2-4：前端路由权限和后端接口权限不完全一致

影响：用户可进入页面后再被接口拒绝，造成“页面能看但按钮失败”的体验。后端没有因此越权，但售卖给真实客户时会显得不稳定。

证据：

- 前端 `PATH_PERMISSION_RULES` 没覆盖 `/dashboard`、`/assistant/runs`、`/assistant/knowledge` 等：`frontend/src/shared/auth/permissions.ts:66`。
- dashboard 后端要求 `finance.manage`：`backend/app/modules/reporting/api/dashboard.py:16`。
- assistant replay 要 `audit.view`，knowledge 写入要 `business_settings.manage`：`backend/app/modules/assistant/api/stock_in_agent.py:59`、`backend/app/modules/assistant/api/stock_in_agent.py:67`。
- knowledge 页面直接展示保存入口：`frontend/src/features/assistant/pages/AssistantKnowledgePage.tsx:156`。

建议：把后端权限 contract 变成前端导航/路由守卫的单一来源，或者至少补一份权限矩阵测试。

### P2-5：权限失败返回 400，而不是 403

影响：不构成越权，但会影响审计、告警和客户端错误处理。

证据：权限依赖抛 `BadRequestError`，测试也固化了 400。

建议：新增 `ForbiddenError`/403，并逐步调整权限失败路径和前端处理。

### P2-6：登录限流 Redis 异常时降级为进程内计数

影响：多 worker、重启、Redis 故障时，暴力破解防护强度低于配置。

建议：生产 Redis 不可用时至少打高优先级告警；更严格的做法是在生产登录限流后端不可用时 fail closed 或切到共享备用存储。

### P2-7：生产安全强校验只在 `ENVIRONMENT=production` 生效

影响：如果公网预发或真实客户试用环境使用 `staging/development`，就可能带弱密钥、local auth、非安全 cookie 或默认凭据跑真实数据。

证据：`backend/app/shared/config/settings.py:160`。

建议：所有公网/真实数据环境都用 production 级安全开关；部署前强制运行 `scripts/audit_production.sh`。

### P2-8：公开申请页是假提交，会丢售前线索

影响：用户看到“申请已提交，销售顾问将在 10 分钟内联系您”，但代码只 `setTimeout`，没有发 API、邮件或通知。

证据：`frontend/src/app/(public)/register/page.tsx:35`。

建议：要么接入真实 lead/CRM/邮件/Slack 通知，要么改成明确的联系方式入口，不要展示已提交成功。

## 未定性为漏洞的观察

- 当前系统没有看到独立 `store_id`/门店级 RBAC，更像“公司租户 + 仓库维度”。文档没有定义门店级隔离规则，所以本轮不把“缺少门店级权限”定为漏洞。
- `frontend/src/shared/auth/server.ts` 在服务端刷新 session 后直接返回 user，但没有把后端 `Set-Cookie` 转发给浏览器，可能导致偶发刷新/登录态体验问题。建议后续 UX/会话稳定性轮次验证。

## 建议上线前顺序

1. 先修 3 个 P1，并加测试。
2. 用生产同款 Postgres 跑一次 RLS 集成验证，重点覆盖 `vehicle_units`、采购换货、跨租户 ID 注入。
3. 开第二个 Goal：审计库存、采购、销售、退换货、财务联动的业务逻辑，不和安全审计混在一起。
4. 开第三个 Goal：按真实店员角色跑端到端 UX 冒烟，包括老板、店长、销售、财务、仓管。
5. 上线前做部署演练：生产 env 审计、数据库 migration 回滚预案、备份恢复、日志/告警、对象存储权限、Supabase 配置。
