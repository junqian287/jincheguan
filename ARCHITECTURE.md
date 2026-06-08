# 架构总览

这是金车管的顶层架构地图。更细的模块边界见 [docs/architecture/module-boundaries.md](docs/architecture/module-boundaries.md)。

## 系统形态

- 后端：FastAPI，应用装配在 `backend/app/bootstrap/`
- 后端业务域：真实业务逻辑放在 `backend/app/modules/<domain>/`
- 后端共享层：配置、数据库、安全、存储、日志等放在 `backend/app/shared/`
- 前端：Next.js App Router，路由树在 `frontend/src/app/`
- 前端业务模块：页面、组件、hook、API、类型放在 `frontend/src/features/<domain>/`
- 前端共享层：认证、布局、基础 UI、存储、API 工具放在 `frontend/src/shared/`

## 模块归属

- `identity`：认证、会话、当前用户
- `admin`：用户、公司设置、导航排序、平台开户和审计访问
- `catalog`：商品主数据、车型、SKU
- `partners`：往来单位、客户、供应商、经销商
- `inventory`：仓库、库存视图、单车台账
- `procurement`：采购下单、入库、采购退货、采购换货
- `sales`：出库、销售退货、销售换货
- `finance`：资金账户、财务记录、对账方向
- `files`：带认证的上传 API，底层使用共享对象存储
- `assistant`：AI 助手入口、LangGraph 编排、工具调用、审计回放
- `reporting`：Dashboard 和聚合视图
- `audit`：审计日志写入和查询

## 契约规则

- 后端 route 只处理 HTTP 层，业务行为交给 service。
- API 请求和响应必须有明确的 Pydantic contract。
- 前端 API 数据清洗放在 feature API module、hook 或 shared API client。
- 跨业务代码只有在确实是基础设施或基础 UI 时才进入 `shared/`。

## 风险模型

库存流转、采购/销售单据状态、财务联动、权限作用域、migration 都是高风险路径。改这些地方时优先补窄测试和契约检查。

## 相关文档

- [docs/architecture/module-boundaries.md](docs/architecture/module-boundaries.md)
- [docs/architecture/assistant-agent.md](docs/architecture/assistant-agent.md)
- [docs/architecture/assistant-langgraph.md](docs/architecture/assistant-langgraph.md)
- [docs/architecture/gitflow-branching.md](docs/architecture/gitflow-branching.md)
- [docs/PRODUCT_RULES.md](docs/PRODUCT_RULES.md)
- [docs/TECH_DEBT.md](docs/TECH_DEBT.md)
- [docs/runbooks/operations-runbook.md](docs/runbooks/operations-runbook.md)
