# 模块边界与协作约定

这份文档描述本项目当前模块化重组后的协作边界。

目标：

- 让多人协作时先按业务域分工，而不是按 `services/`、`hooks/` 之类的技术层分工
- 让页面和路由只做装配，不再直接拼接散落在全局目录里的实现细节
- 移除旧的全局桶目录，避免后续多人协作继续回到技术层分工

## 当前目录策略

### 后端

- `backend/app/bootstrap/`
  - 应用装配入口
  - 负责创建 `FastAPI app`、挂中间件、组装路由
- `backend/app/shared/`
  - 跨模块共享基础设施
  - 包括配置、数据库、异常、安全、日志、对象存储、幂等
- `backend/app/modules/*`
  - 按业务域划分的协作边界
  - 每个模块优先使用 `api/`、`application/`、`contracts/`、`domain/` 分层
  - `domain/` 放 ORM 模型和领域数据结构
  - `contracts/` 放接口请求 / 响应模型
  - `application/` 放业务服务和用例编排
  - `api/` 放 FastAPI 路由

### 前端

- `frontend/src/shared/`
  - 布局、认证、通用 UI、跨模块通用脚手架、通用工具
- `frontend/src/features/`
  - 按业务域收口页面、组件、hooks、api、类型和局部工具
- `frontend/src/app/`
  - Next.js 路由与页面装配
  - 只保留薄路由包装，页面级实现优先下沉到 `features/*/pages`

### 测试与文档

- `backend/tests/modules/`
  - 后端模块级回归测试
  - 目录与 `backend/app/modules/*` 镜像
- `backend/tests/shared/`
  - 数据库、迁移、配置、存储等共享基础设施测试
- `docs/architecture/`
  - 架构、模块边界、Gitflow
- `docs/DESIGN.md`
  - UI 设计系统
- `docs/PRODUCT_RULES.md`
  - 产品规则
- `docs/TECH_DEBT.md`
  - 技术债和功能缺口
- `docs/generated/`
  - 由脚本生成的 API、数据库、前端路由摘要
- `docs/runbooks/`
  - 排障、运维、备份恢复手册
- `assets/marketing/raw/`
  - 原始营销素材，不混入业务源码目录

## 模块划分

### `identity`

- 认证
- 登录态
- 当前用户

### `admin`

- 系统账号
- 公司设置
- 导航排序
- 审计访问能力

### `catalog`

- 商品主数据
- 车型 / SKU
- 商品信息管理

### `partners`

- 往来单位
- 客户 / 供应商 / 经销商

### `inventory`

- 仓库
- 库存视图
- 车架号台账
- 库存调拨 / 盘点入口

### `procurement`

- 采购下单
- 入库
- 采购退货
- 采购换货

### `sales`

- 出库
- 销售退货
- 销售换货

### `finance`

- 资金账户
- 经营收支
- 对账 / 账龄

### `files`

- 文件上传入口
- 上传响应契约
- 调用 `shared/storage` 的底层对象存储能力

### `reporting`

- Dashboard
- 聚合视图

### `audit`

- 审计日志写入与查询

### `marketing`

- 官网首页
- 营销 Hero
- 公共品牌动效

### `documents`

- 前端业务单据导出
- 前端业务单据打印
- 跨采购 / 销售页面复用的单据展示工具

## 协作建议

推荐按模块分工，而不是按前后端或技术层硬切：

- 一组负责 `catalog + inventory`
- 一组负责 `procurement + sales`
- 一组负责 `finance`
- 一组负责 `identity + admin + audit`

这样做的原因：

- 一个业务需求通常横跨页面、hook、api、后端服务和模型
- 如果按技术层分工，改一个需求需要多人同时碰全局桶目录
- 按模块分工后，绝大多数改动都能收敛到单个业务域

## 已移除的旧全局桶目录

以下旧目录已经完成迁移并移除，不再作为兼容层保留：

- 后端旧技术层目录：`api/v1`、`services`、`models`、`schemas`、`core`
- 前端旧技术层目录：`components`、`lib`、`types`

当前真实实现入口：

- 后端：
  - 业务路由：`backend/app/modules/*/api`
  - 业务服务：`backend/app/modules/*/application`
  - 接口契约：`backend/app/modules/*/contracts`
  - 领域模型：`backend/app/modules/*/domain`
  - 共享基础设施：`backend/app/shared/*`
- 前端：
  - 业务页面 / 组件 / API / Hooks / Types：`frontend/src/features/*`
  - 认证、布局、通用 UI、通用工具：`frontend/src/shared/*`

原则：

- 新代码必须优先从 `modules/*`、`features/*`、`shared/*` 进入
- 不要重新创建旧的全局桶目录
- 如果确实需要跨模块复用，先判断是否属于 `shared/*`，否则保留在业务域内

## 开发规则

- 页面层只做路由装配和交互编排
- 业务逻辑优先进入模块入口，不再继续往全局桶目录扩散
- 跨模块依赖要显式经过模块公共入口
- 不允许在单个需求里同时随意扩散到多个无关模块
- 后端 `modules/`、`shared/`、`bootstrap/` 不允许重新依赖旧技术层目录
- 前端 `app/`、`features/`、`shared/` 不允许重新依赖旧技术层目录
- 后端 `shared/` 不直接依赖业务模块；模型注册这类组合根职责放在 `bootstrap/`
- 前端 `shared/` 不直接依赖 `features/`；跨业务的单据打印 / 导出放在 `features/documents`

## 当前完成状态

- 后端路由、服务、schema、ORM 模型已经收口到模块目录或共享目录
- 前端页面、业务组件、api、hooks、types、通用工具已经收口到 `features/` 或 `shared/`
- 后端测试已经按模块镜像到 `backend/tests/modules/*` 和 `backend/tests/shared/*`
- 文档已经按 `architecture / generated / runbooks` 和少量顶层主题文档归位
- 原始营销素材已经移入 `assets/marketing/raw`
- 旧全局桶目录已经移除，当前结构已经完成主目标重组
- 当前结构已经适合多人按业务域协作

## 后续工作

后续不再建议继续做大规模目录搬运。更有价值的是按业务域做小步重构：

1. 给 `inventory` 补更明确的库存真相源服务边界
2. 给 `procurement` 和 `sales` 补单据状态流转测试
3. 给 `finance` 补资金联动和对账回归测试
4. 给前端关键 feature 补组件级或 e2e 回归测试
