# ERP-System 优化记录

这份文档用于持续记录项目的重要优化、重构、性能改进、稳定性修复和工程化收敛工作。

说明：2026-04-23 完成模块化重组后，后端真实实现已收口到 `backend/app/modules/*` 与 `backend/app/shared/*`，前端真实实现已收口到 `frontend/src/features/*` 与 `frontend/src/shared/*`。旧优化记录中的“相关文件”已更新为当前路径。

- 记录范围：
  - 架构调整
  - 后端稳定性修复
  - 数据库与查询优化
  - 前端性能与交互优化
  - 安全、审计、可观测性、运维能力补强
- 记录方式：
  - 后续所有优化统一追加到本文件
  - 每次更新按日期新增一个小节

---

## 2026-04-16

### 1. 拆分 `stock_in/meta`

- 将 `GET /api/v1/stock-in-orders/meta` 收敛为轻量基础数据接口，仅保留：
  - `suppliers`
  - `handlers`
  - `warehouses`
- 不再在 `/meta` 中一次性返回全量 `product_options`
- 新增按需接口：
  - `GET /api/v1/stock-in-orders/vehicle-options`
  - `GET /api/v1/stock-in-orders/product-options?vehicle_id=...`

相关文件：

- `backend/app/modules/procurement/api/stock_in_orders.py`
- `backend/app/modules/procurement/application/stock_in_service.py`
- `backend/app/modules/procurement/contracts/stock_in.py`

### 2. 前端入库弹窗改为按需加载商品

- `StockInOrderDialog` 不再依赖全量 `meta.product_options`
- 弹窗打开后先加载车型列表
- 用户选中车型后，再按 `vehicle_id` 拉取该车型下的商品 / SKU 选项
- 保留原有“品牌 -> 车型 -> 颜色 / SKU”的交互，但底层数据流改成“按需查询”

相关文件：

- `frontend/src/features/procurement/stock-in/components/StockInOrderDialog.tsx`
- `frontend/src/features/procurement/stock-in/api/stock-in.ts`
- `frontend/src/features/procurement/stock-in/hooks/useStockInOrders.ts`
- `frontend/src/features/procurement/stock-in/types/stock-in.ts`

### 3. 清理页面层的全量兜底逻辑

- `stock-in` 页面不再通过 `useVehicles` 全量拉车型后手工拼 `product_options`
- 页面层只消费轻量 `meta`
- 商品选项改由弹窗内部的按需查询逻辑统一处理

相关文件：

- `frontend/src/app/(app)/stock-in/page.tsx`

### 4. 补充回归测试

- 新增测试，确保：
  - `/meta` 已经变轻
  - `/vehicle-options` 可以正常返回车型
  - `/product-options` 可以按车型正常返回商品

相关文件：

- `backend/tests/modules/procurement/test_stock_in.py`

### 5. 验证结果

- `backend/tests/modules/procurement/test_stock_in.py`：`10 passed`
- 后端全量回归：`82 passed`
- 前端 `eslint`：通过
- 前端 `tsc --noEmit`：通过

### 6. 当日结果

- `stock_in` 已完成从“大而全 meta”到“按需 options 接口”的切换
- 这是当时仓库里最后一个需要重点拆分的重型 `/meta` 链路
- 到这一天为止，核心业务模块的重型 `/meta` 拆分工作已基本完成

### 7. 认证会话收口

- 前端彻底移除了旧的本地 token 遗留清理逻辑，不再依赖 `localStorage` 保存登录态
- 浏览器端统一按 `HttpOnly cookie` 会话模型工作
- 后端认证解析顺序改成：
  - 优先读取 cookie 会话
  - `Bearer` 仅作为兼容 fallback

相关文件：

- `backend/app/modules/identity/application/auth_service.py`
- `frontend/src/shared/lib/api/client.ts`
- `frontend/src/shared/layout/AuthProvider.tsx`

### 8. 用户唯一性校验改造

- 用户名 / 手机号唯一性校验从“扫全表再逐个比”改成“精确冲突查询 + 数据库约束兜底”
- `AuthService.update_profile` 和 `UserService.create/update` 增加了 `IntegrityError` 转译
- 重复用户名 / 手机号现在会稳定返回明确业务错误

相关文件：

- `backend/app/modules/identity/application/auth_service.py`
- `backend/app/modules/admin/application/user_service.py`
- `backend/tests/modules/admin/test_users.py`

### 9. 公司 / 员工模型定型

- 明确系统方向为“一个公司下多个员工共享同一套业务数据”
- 将 `tenant_id` 明确为公司标识
- 新增 `company_name`
- 用户模型新增：
  - `company_id`
  - `scope_owner_user_id`
  - `is_company_admin`
- 超级管理员创建的新员工账号会自动加入当前公司
- 业务服务层的大部分 `owner_user_id` 读写已统一切到公司级作用域
- 当前保留为“个人维度”的仍是界面偏好类配置，如：
  - 左侧导航顺序
  - 车型分类顺序

相关文件：

- `backend/app/modules/identity/domain/user.py`
- `backend/alembic/versions/0042_add_user_company_scope.py`
- `backend/app/modules/finance/application/account_service.py`
- `backend/app/modules/partners/application/counterparty_service.py`
- `backend/app/modules/finance/application/finance_service.py`
- `backend/app/modules/catalog/application/vehicle_service.py`
- `backend/app/modules/procurement/application/purchase_order_service.py`
- `backend/app/modules/procurement/application/purchase_return_service.py`
- `backend/app/modules/procurement/application/purchase_exchange_service.py`
- `backend/app/modules/sales/application/sales_return_service.py`
- `backend/app/modules/sales/application/sales_exchange_service.py`
- `backend/app/modules/procurement/application/stock_in_service.py`
- `backend/app/modules/sales/application/stock_out_service.py`

### 10. 审计日志前台化

- 新增前端审计日志页面，可按条件查询和分页查看操作记录
- 支持查看单条日志的详细 JSON 内容
- 审计日志入口已加入设置页
- 后端接口权限收紧为公司管理员可访问

相关文件：

- `backend/app/modules/audit/api/audit_logs.py`
- `frontend/src/app/(app)/audit-logs/page.tsx`
- `frontend/src/features/admin/api/audit-logs.ts`
- `frontend/src/features/admin/hooks/useAuditLogs.ts`
- `frontend/src/features/admin/types/audit-log.ts`
- `frontend/src/app/(app)/settings/page.tsx`

### 11. 前端公司信息透出

- 个人资料页新增：
  - 公司名称
  - 公司标识
- 公司管理员可在个人资料页修改公司名称
- 系统账号页已调整为“公司账号 / 员工账号”语义
- 侧边栏用户信息区新增公司名称展示

相关文件：

- `frontend/src/app/(app)/profile/page.tsx`
- `frontend/src/app/(app)/system-users/page.tsx`
- `frontend/src/shared/layout/Sidebar.tsx`
- `frontend/src/shared/auth/types/user.ts`

### 12. 本轮验证结果

- `backend/tests/modules/identity/test_auth.py backend/tests/modules/admin/test_users.py backend/tests/modules/audit/test_audit_logs.py`：`11 passed`
- 后端全量回归：`84 passed`
- 前端 `eslint`：通过
- 前端 `tsc --noEmit`：通过
