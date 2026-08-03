# AI 工作日志

记录 AI 在本项目中的非平凡改动，方便跨对话溯源。只写可交接事实，不记录推理过程、聊天摘要、敏感信息或完整 diff。

## 记录规则
- 只有非平凡代码、测试、文档、配置改动才追加；纯格式化、错别字或无行为变化的小改动可不写。
- 每条控制在 5-8 行，说明范围、做了什么、关键文件、验证和遗留问题。
- 时间使用本地时间，格式为 `YYYY-MM-DD HH:mm +08:00`。
- 不写 token、账号、真实客户数据、完整隐私报错。
- 业务规则不确定时明确写“未确认”，不要把假设写成事实。

## 模板
```md
## 2026-06-11 15:20 +08:00

- 范围：...
- 做了什么：...
- 关键文件：`...`
- 验证：...
- 遗留：...
```

## 2026-07-22 15:24 +08:00

- 范围：`develop` / `main` 长期分支同步与协作规则。
- 做了什么：将线上稳定分支 `main` 反向合并到开发分支 `develop`，保留双方历史并以已验证的 `main` 内容作为新开发基线；CI 新增 `develop` push / pull request 检查，生产部署仍只由 `main` 触发。
- 文档：将过期的“单主干”说明更新为 `develop` 日常开发、`main` 线上稳定的双分支流程，明确热修复必须同步回 `develop`。
- 关键文件：`.github/workflows/ci.yml`、`README.md`、`docs/architecture/gitflow-branching.md`。
- 验证：业务前端 173 项、管理前端 10 项、后端 324 项测试全部通过，两个前端的 lint 和生产构建通过，生成文档和 `git diff --check` 通过。
- 遗留：`main` 已有的文档检查会把历史域名误判为旧项目名，边界检查会报告 `AppShell` 对 reporting feature 的既有依赖；这两项未混入本次分支同步修复。GitHub 默认分支和分支保护策略也需在远程设置中另行确认。

## 2026-07-21 14:48 +08:00

- 范围：商品档案内置车型图片库与主图选择交互。
- 做了什么：内置 81 张金彭车型封面，按两轮、休闲、货运、汽车、快递专用车和叉车分类；车型主图支持“上传本地图片”或“从车型图库选择”，选择图库图片不联动修改其他商品字段。
- 资源：官网 800×800 封面统一转换为保留透明通道的 AVIF，资源总量由约 34MB 降至约 4.1MB；沿用现有 `image_url`，无需数据库或后端接口迁移。
- 关键文件：`frontend/public/vehicle-image-library/`、`frontend/src/features/catalog/inventory/components/VehicleImageLibraryDialog.tsx`、`frontend/src/features/catalog/inventory/components/VehicleDrawer.tsx`、`frontend/src/features/catalog/inventory/data/vehicleImageLibrary.ts`。
- 验证：前端 167 项测试、`npx tsc --noEmit`、`npm run lint`、`npm run build` 和 `git diff --check` 均通过；抽样回转 PNG 检查图片内容与透明背景正常。
- 遗留：本地前后端服务当前未运行，因此未做登录态页面点击验收；生产使用前仍需确认官网车型图片的长期使用授权和更新机制。

## 2026-07-20 15:47 +08:00

- 范围：`main` 分支商品档案规则集成。
- 做了什么：合并电池自由命名、同品牌同名防重、分仓数量展示与整车预警排除，同时保留公司级自定义车型分类和全商品不维护“在售/停售”状态的既有规则；一并纳入品牌资源、导航和库存界面更新。
- 关键文件：`backend/app/modules/catalog/`、`backend/tests/modules/catalog/`、`frontend/src/features/catalog/inventory/`、`frontend/src/features/inventory/stock/`、`docs/PRODUCT_RULES.md`。
- 验证：后端全量 `323 passed`；前端全量 `161 passed`；`npx tsc --noEmit`、业务前端与管理端 `npm run lint`、`git diff --cached --check` 均通过。
- 遗留：生产构建此前已在同一工作区通过；本次集成时为避免覆盖运行中的开发缓存未重复执行，前后端本地开发服务继续运行。

## 2026-07-20 15:20 +08:00

- 范围：本地后端服务恢复。
- 做了什么：确认 PostgreSQL、Redis 和 MinIO 正常但 8001 端口无后端进程，使用项目 `.venv` 重新启动 FastAPI 开发服务，未修改业务代码或数据。
- 验证：`/health` 返回 200；登录态页面的认证、品牌、电池商品、整车商品和经营总览接口均返回 200；Chrome 电池页面错误提示消失并正常显示空数据状态。
- 遗留：前后端开发服务均保持运行；关闭当前开发进程或电脑重启后，需要分别重新启动 3100 前端与 8001 后端。

## 2026-07-20 15:11 +08:00

- 范围：本地前端开发服务样式资源恢复。
- 做了什么：确认运行中的 `next dev` 与生产构建共用 `.next` 后，开发页面引用的 `/_next/static/css/app/layout.css` 变为 404；重启 3100 端口开发服务恢复资源，未修改业务代码。
- 验证：CSS 请求恢复为 200，已在登录态 Chrome 中刷新 `/inventory/batteries`，导航、筛选区和页面数据均正常渲染。
- 遗留：开发服务运行期间如执行 `npm run build`，构建完成后需要重启 `next dev`，避免继续使用已经失效的开发资源清单。

## 2026-07-20 14:49 +08:00

- 范围：电池商品档案与数量库存展示。
- 做了什么：电池改为直接填写自由名称，不再从规格生成名称；不建立电动车品牌、通用/专用版本关联，隐藏电池状态和预警，同品牌同名校验重复。
- 库存与链路：电池继续按无车架号 SKU 数量走采购、入库、销售和退货；商品列表不展示库存，库存查看补充各仓库数量。
- 关键文件：`backend/app/modules/catalog/`、`backend/app/modules/reporting/application/dashboard_service.py`、`frontend/src/features/catalog/inventory/`、`frontend/src/features/inventory/stock/pages/StockOverviewPage.tsx`、`docs/PRODUCT_RULES.md`。
- 验证：后端全量 `320 passed`；前端全量 `160 passed`，`npx tsc --noEmit`、`npm run lint`、`npm run build`和 `git diff --check` 均通过。
- 遗留：旧电池记录保留原名称和库存，在下次编辑时按新规则归一；本次不追加数据重写迁移。

## 2026-07-19 01:06 +08:00

- 范围：库存列表金额口径
- 做了什么：桌面库存表与手机库存卡片改为展示“库存进价总额”，沿用经营总览库存货值口径，按商品档案进价乘当前 SKU 总库存计算；该列仅向具有 `cost.view` 权限的账号展示。
- 关键文件：`frontend/src/features/catalog/inventory/types/vehicle.ts`、`frontend/src/features/inventory/stock/pages/StockOverviewPage.tsx`、`frontend/src/features/mobile-app/components/MobileVehicleCard.tsx`、`frontend/src/features/mobile-app/pages/MobileStockPage.tsx`、`frontend/src/features/inventory/stock/pages/StockOverviewPage.test.ts`、`docs/PRODUCT_RULES.md`
- 验证：运行聚焦 Node 测试（3 passed）、完整 `npm test`（154 passed）、完整 `npm run lint` 和 `git diff --check`，均通过。
- 遗留：当前口径不是按历史入库批次做 FIFO 或加权成本核算；前端开发服务已恢复并保持运行，应用内浏览器仍因本地 URL 策略未完成截图复核。

## 2026-07-18 13:12 +08:00

- 范围：车型分类自定义与商品销售状态移除
- 做了什么：新增公司级车型分类管理，支持创建、改名、删除和排序；现有分类按公司迁移为可编辑数据，分类改名同步当前车型且不改历史单据快照；移除商品“在售/停售”字段、筛选、标记、仪表盘和 AI 查询依赖；保留两轮车/三轮车及车架号规则。
- 关键文件：`backend/alembic/versions/0081_customize_vehicle_types_and_remove_sale_status.py`、`backend/app/modules/catalog/`、`frontend/src/features/catalog/inventory/`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`docs/PRODUCT_RULES.md`
- 验证：`cd backend && .venv/bin/pytest -q`（319 passed）；Alembic 迁移测试 3 passed；`cd frontend && npm run lint && npm test && npx tsc --noEmit`（146 passed）；`python3 scripts/generate_docs.py --check` 通过。
- 遗留：`python3 scripts/check_docs.py` 仍被历史 `docs/AI_LOG.md` 中的旧 `ebike-erp` 文本拦截，本次未改写历史日志；未在登录后的真实页面进行点击验收。

## 2026-07-04 17:31 +08:00

- 范围：销售出库先选商品后补客户
- 做了什么：销售/批发出库未选客户时允许先录商品、颜色、车架号、数量、备注、上牌方式和明细行；商品与车架号查询不再依赖客户；保存草稿和确认出库按钮不再因未选客户禁用，但提交时仍校验客户必填；收款账户继续在选客户后可用。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`
- 验证：先新增回归测试确认旧实现失败；实现后运行聚焦测试、`cd frontend && npm run lint`、`cd frontend && npm test`、`git diff --check -- frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts docs/AI_LOG.md`，均通过，前端 node 测试 102 passed。
- 遗留：应用内浏览器访问 `http://localhost:3100/stock-out` 被重定向到 `/login`，未完成登录态点击商品的页面交互复核；登录页不空白、无 Next 错误弹层、控制台无 error/warn。

## 2026-07-04 17:18 +08:00

- 范围：销售出库先选商品后补客户规划
- 做了什么：新增实施计划，规划将销售/批发出库从“必须先选客户才能录商品”调整为“可先录商品明细，保存草稿/确认出库时再校验客户必填”；收款账户仍保持选客户后可用。
- 关键文件：`docs/superpowers/plans/2026-07-04-stock-out-product-before-customer.md`
- 验证：运行计划文档占位词扫描和 `git diff --check -- docs/superpowers/plans/2026-07-04-stock-out-product-before-customer.md docs/AI_LOG.md`。
- 遗留：尚未执行前端实现和页面验收。

## 2026-07-04 16:28 +08:00

- 范围：销售出库客户搜索空输入控制
- 做了什么：客户/经销商搜索框只有输入非空文字后才启用搜索和下拉；空输入聚焦不再请求往来对象列表，也不会显示默认客户结果；回车选中同样要求存在搜索文字。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`
- 验证：先新增静态回归测试确认旧实现失败；实现后运行 `cd frontend && node --import tsx --test src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`、`cd frontend && npm run lint`、`cd frontend && npm test`、`git diff --check -- frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`，均通过，前端 node 测试 100 passed。
- 遗留：未在登录后的真实页面截图复核。

## 2026-07-04 16:15 +08:00

- 范围：工作区页签选中态统一
- 做了什么：撤回订单工作台专用的紧凑页签高度，避免订单页 `销售出库` 与普通页面 `车型` 的选中态高度、圆角不一致；订单页仍保留隐藏重复面包屑和压缩业务信息区的整理。
- 关键文件：`frontend/src/shared/layout/PageTabs.tsx`、`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/AppShell.test.ts`
- 验证：先更新 AppShell 静态测试确认当前 `compact` 分支失败；实现后运行 `cd frontend && node --import tsx --test src/shared/layout/AppShell.test.ts`、`cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts`、`cd frontend && npm run lint`、`cd frontend && npm test`、`git diff --check -- frontend/src/shared/layout/AppShell.tsx frontend/src/shared/layout/PageTabs.tsx frontend/src/shared/layout/AppShell.test.ts frontend/src/app/globals.css frontend/src/shared/ui/orderWorkbenchVisual.test.ts docs/AI_LOG.md`，均通过，前端 node 测试 99 passed。
- 遗留：未做登录后的浏览器截图复核。

## 2026-07-03 18:45 +08:00

- 范围：订单操作页上半区视觉整理
- 做了什么：为销售/批发出库、销售/批发退换货、采购下单/入库/退换货等订单工作台增加紧凑模式；订单页隐藏重复面包屑，页签栏降为轻量高度，业务信息区压缩为表格上方工具条，并收紧明细表头高度。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/PageTabs.tsx`、`frontend/src/app/globals.css`、`frontend/src/shared/layout/AppShell.test.ts`、`frontend/src/shared/ui/orderWorkbenchVisual.test.ts`
- 验证：先新增 AppShell 和订单工作台视觉静态测试并确认旧实现失败；实现后运行 `cd frontend && node --import tsx --test src/shared/layout/AppShell.test.ts`、`cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts`、`cd frontend && npm run lint`、`cd frontend && npm test`、`git diff --check -- frontend/src/shared/layout/AppShell.tsx frontend/src/shared/layout/PageTabs.tsx frontend/src/app/globals.css frontend/src/shared/layout/AppShell.test.ts frontend/src/shared/ui/orderWorkbenchVisual.test.ts docs/AI_LOG.md`，均通过，前端 node 测试 99 passed。
- 遗留：应用内浏览器访问 `http://localhost:3100/stock-out` 仍被重定向到 `/login`；本轮未在登录后的真实页面截图复核。

## 2026-07-03 18:08 +08:00

- 范围：订单弹窗明细区标题栏 UI 删除
- 做了什么：删除共享 `OrderDialogSection` 渲染的明细区标题栏（黑色竖线 + 标题文字），同步移除 `order-section-header` 样式；保留 `subtitle/action` 为无标题轻量信息区，避免吞掉入库 SKU 缺失提示。
- 关键文件：`frontend/src/shared/ui/OrderDialog.tsx`、`frontend/src/app/globals.css`、`frontend/src/shared/ui/orderWorkbenchVisual.test.ts`
- 验证：先新增静态回归测试并确认旧标题栏失败；实现后运行 `cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts`、`cd frontend && npm run lint`、`cd frontend && npm test`、`git diff --check -- frontend/src/shared/ui/OrderDialog.tsx frontend/src/app/globals.css frontend/src/shared/ui/orderWorkbenchVisual.test.ts`，均通过；前端代码中 `order-section-header` 与旧黑竖线模式无命中。
- 遗留：应用内浏览器访问 `http://localhost:3100/stock-out` 被重定向到 `/login`，未在登录后的真实页面截图复核。

## 2026-07-03 16:58 +08:00

- 范围：销售出库往来对象选择交互
- 做了什么：将销售/批发出库的客户/经销商选择从 `PortalDropdown` 弹窗改为输入框即时搜索下拉；下拉项只显示姓名并提供 `详情` 入口；详情弹窗可查看手机号、住址、身份证和证件图片并选择该对象；选中对象后输入框右侧隐藏新增 `+`。后续修复下拉层被订单容器裁切的问题，将搜索结果改为 `createPortal` 固定定位浮层。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`、`frontend/src/features/partners/components/SupplierQuickCreateDialog.tsx`
- 验证：先新增销售出库客户搜索和 portal 防裁切静态测试并确认失败；实现后运行 `cd frontend && node --import tsx --test src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`、`cd frontend && npm run lint`、`cd frontend && npm test`，均通过，前端 node 测试 95 passed；应用内浏览器访问 `/stock-out` 被当前会话重定向到 `/login`，未完成登录态截图复核。
- 遗留：本轮未做数据库字段迁移；销售单仍沿用现有 `customer_name` 保存路径，彻底支持同名客户需后续升级为保存往来对象 ID。

## 2026-07-03 15:21 +08:00

- 范围：主应用 B2 稳重 ERP UI 第一阶段落地
- 做了什么：更新设计系统为 B2 稳重 ERP 口径；压平订单工作台输入框、行内选择器、单据区和共享 `PortalDropdown` picker 的渐变/阴影/大圆角；新增静态测试锁定订单控件和平面 picker 规则。
- 关键文件：`docs/DESIGN.md`、`frontend/src/app/globals.css`、`frontend/src/shared/ui/PortalDropdown.tsx`、`frontend/src/shared/ui/orderWorkbenchVisual.test.ts`
- 验证：先运行新增静态测试确认旧样式失败；实现后运行 `cd frontend && node --import tsx --test src/shared/ui/orderWorkbenchVisual.test.ts`、`cd frontend && npm run lint`、`git diff --check`，均通过；浏览器登录本地 `/stock-in`、`/stock-out` 验证控件无渐变/无投影，采购入库 picker 为 6px 圆角、轻阴影、表格结构，console 无 error/warn。
- 遗留：本轮未重做营销页、移动端入库和报表卡片；更深的全站后台页面统一可按 B2 规则后续逐步推进。

## 2026-07-03 15:10 +08:00

- 范围：主应用 B2 稳重 ERP UI 改造规格
- 做了什么：基于可视化对比确认主方向为 `B2 稳重 ERP`，新增设计规格，明确主应用降低前卫感、优先治理出入库/退换货单据工作台、选择器和表格控件的圆角/阴影/颜色/密度规则。
- 关键文件：`docs/superpowers/specs/2026-07-03-b2-erp-ui-design.md`
- 验证：运行 `rg -n "TODO|TBD|待定|不确定|\\?\\?" docs/superpowers/specs/2026-07-03-b2-erp-ui-design.md`，无占位或未决项。
- 遗留：本轮只完成设计规格和讨论稿，尚未改动 `docs/DESIGN.md` 或前端实现。

## 2026-07-02 05:14 +08:00

- 范围：AI助手按车架号查询车辆状态
- 做了什么：当前句子包含真实车架号且询问状态、步骤、进度、验车或上牌时，AI 路由到车辆状态查询；库存类车架号问题仍走库存查询；单个车架号状态结果返回当前步骤、说明、出库单和客户。
- 关键文件：`backend/app/modules/assistant/application/query_understanding_service.py`、`backend/app/modules/assistant/application/business_query_agent_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`。
- 遗留：车辆状态只覆盖已出库并进入交付流程的车辆；仍在库车辆应走库存查询，不返回交付步骤。

## 2026-07-02 05:08 +08:00

- 范围：AI助手按车架号查询车辆状态规划
- 做了什么：新增实施计划，规划让当前句子包含真实车架号且询问状态、步骤、进度、验车或上牌时，AI 路由到现有车辆状态服务；库存类车架号问题仍走库存查询；继续保持单句单动作，不恢复跨轮上下文。
- 关键文件：`docs/superpowers/plans/2026-07-02-ai-vehicle-status-frame-query.md`
- 验证：文档规划变更，未运行代码测试。
- 遗留：尚未执行代码实现；车辆状态范围限定为已出库并进入交付流程的车辆，仍在库车辆应走库存查询。

## 2026-07-02 04:20 +08:00

- 范围：车型管理顶部筛选区布局
- 做了什么：将车型、配件、电瓶管理页的顶部大筛选卡收敛为紧凑工具栏；删除“品牌筛选”“更多筛选”和分隔线，保留品牌、状态/大类筛选、搜索、排序和新建操作。
- 关键文件：`frontend/src/features/catalog/inventory/components/ProductManagementPage.tsx`、`frontend/src/features/catalog/inventory/components/FilterBar.tsx`、`frontend/src/features/catalog/inventory/components/ProductManagementPage.test.ts`
- 验证：运行 `cd frontend && node --import tsx --test src/features/catalog/inventory/components/ProductManagementPage.test.ts`、`cd frontend && npx eslint src/features/catalog/inventory/components/ProductManagementPage.tsx src/features/catalog/inventory/components/FilterBar.tsx src/features/catalog/inventory/components/ProductManagementPage.test.ts`；浏览器验证 `http://localhost:3100/inventory/vehicles` 桌面和 390x844 视口下工具栏可见、旧标题不存在、重置按钮可点击、console 无 error。
- 遗留：390x844 窄屏下工具栏会按控件宽度自然换行；当前 Next Image LCP warning 与本轮布局改动无关。

## 2026-07-02 02:59 +08:00

- 范围：AI助手单句单动作查询口径
- 做了什么：撤回助手后端基于 `conversation_id` 的候选车型和上一轮车型继承；每条用户消息独立理解、独立查询、独立反馈。新增 `现在库里都有什么车型？` 全库存车型列表识别；显式车型车架号查询只按当前句子里的车型执行，避免被上一轮车型覆盖。
- 关键文件：`backend/app/modules/assistant/application/query_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：先把 `第一个` 不继承、多车型库存列表、上一轮红果后查询开拓者车架号三个场景改成失败测试；实现后运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`。
- 遗留：本轮暂不支持 `他的车架号`、`第一个` 这类依赖上一轮上下文的追问；用户需要在当前句子里说清车型或查询对象。

## 2026-07-02 02:38 +08:00

- 范围：AI助手库存车架号追问
- 做了什么：库存查询支持用户直接问车型车架号；同一 `conversation_id` 下，上一轮已确定单一车型后，下一轮说 `把他的车架号给我` 会继承上一轮车型并查询可销售车架号；车架号请求优先走库存查询，避免误进车辆状态查询。
- 关键文件：`backend/app/modules/assistant/application/query_service.py`、`backend/app/modules/assistant/application/query_understanding_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：先新增直接问车架号和库存后追问车架号测试确认旧实现失败；实现后运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`。
- 遗留：本轮只处理库存车架号查询和上一轮车型追问；后续如果要支持更复杂的跨轮补颜色、补仓库，需要继续扩展结构化上下文。

## 2026-07-02 02:32 +08:00

- 范围：AI助手多候选确认上下文
- 做了什么：同一 `conversation_id` 下，库存查询出现多个相近车型时，把候选编号和车型名写入助手运行日志；用户下一轮回复 `第一个`、`1` 或具体车型名时，后端会继续上一轮候选并查询单一车型，不再把这句话当成新问题重新开始。
- 关键文件：`backend/app/modules/assistant/application/query_service.py`、`backend/app/modules/assistant/application/inventory_query_agent_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：先新增多轮确认测试确认旧实现失败；实现后运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`。
- 遗留：本轮上下文先覆盖库存多候选车型确认；车架号、指定颜色等更复杂参数补全按已新增实施计划继续扩展。

## 2026-07-02 02:28 +08:00

- 范围：经营总览核心指标和趋势图口径
- 做了什么：将首页大数字改为“本日营业额”，来源为已确认销售出库单金额；右侧四格改为本日、本月、昨日、上月净额；趋势图从收入/支出对比改为卖车数量，月度显示当年 1-12 月，本周显示当前周一到周日和第几周。
- 关键文件：`backend/app/modules/reporting/application/dashboard_service.py`、`backend/app/modules/reporting/contracts/dashboard.py`、`frontend/src/features/reporting/pages/DashboardPage.tsx`、`frontend/src/features/reporting/types/dashboard.ts`、`backend/tests/modules/reporting/test_dashboard.py`、`frontend/src/features/reporting/pages/DashboardPage.test.ts`
- 验证：先写失败测试确认新字段和新图表口径缺失；实现后运行 `cd backend && .venv/bin/python -m pytest tests/modules/reporting/test_dashboard.py -q`、`cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npx eslint src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts src/features/reporting/types/dashboard.ts`；浏览器验证 `http://localhost:3100/dashboard` 月度/本周视图显示正确，console 无 error。
- 遗留：当前仅支持展示当前自然周的“第几周”，未做历史周切换；退货不冲减卖车数量，按已出库销售数量统计。

## 2026-07-02 02:10 +08:00

- 范围：经营总览统计卡片行
- 做了什么：删除经营总览中独立的四张统计卡片行：`库存总量`、`库存货值`、`待处理单据`、`未结清金额`；保留上方经营净额卡、快捷入口和下方走势/待办/风险/单据模块。
- 关键文件：`frontend/src/features/reporting/pages/DashboardPage.tsx`、`frontend/src/features/reporting/pages/DashboardPage.test.ts`
- 验证：先新增 Dashboard 静态测试确认旧卡片行失败；实现后运行 `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npx eslint src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/dashboard` 桌面视口下四个卡片标签不存在，快捷入口和经营走势仍在，console 无 error/warn。
- 遗留：相关数据仍保留在后端总览接口中，本轮只删除首页展示模块。

## 2026-07-02 02:07 +08:00

- 范围：经营总览布局恢复
- 做了什么：回滚“单屏工作台”压缩思路，恢复趋势图、完整待处理/库存风险/经营提醒、最近业务单据等经营总览模块；保留 `新建车型`、`销售出库`、`采购入库`、`库存查看` 快捷入口，并移除页面级 `overflow-hidden` 单屏限制。
- 关键文件：`frontend/src/features/reporting/pages/DashboardPage.tsx`、`frontend/src/features/reporting/pages/DashboardPage.test.ts`
- 验证：先更新 Dashboard 静态测试确认压缩版失败；实现后运行 `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npx eslint src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/dashboard` 桌面和 390x844 移动视口下模块完整、可滚动、无 console error/warn，`新建车型` 可跳转车型页。
- 遗留：本轮只恢复经营总览布局，不重新设计各指标口径；`新建车型?action=new` 会被目标车型页消费后回到车型页 URL。

## 2026-07-02 01:17 +08:00

- 范围：公开 `/pricing` 开通价格页文案收敛
- 做了什么：按浏览器评论将顶部说明缩短，价格改为“待定”，删除黑色价格卡说明段和能力清单，仅保留微信联系入口与开通流程。
- 关键文件：`frontend/src/app/(public)/pricing/page.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：先调整公开路由静态测试并确认旧页面失败，再运行 `cd frontend && node --import tsx --test 'src/app/(public)/public-routes-static.test.ts'`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/pricing` 桌面和 390x844 移动视口显示“待定”，旧价格、说明段和能力清单不存在，控制台无 error/warn。
- 遗留：价格规则仍未确认，页面暂以微信确认开通费用为准。

## 2026-07-02 00:40 +08:00

- 范围：本地启动 / Alembic 迁移阻断修复
- 做了什么：启动本地基础服务时发现 `0080` 迁移的采购退货、采购换货外键约束名超过 PostgreSQL 63 字符限制；仅缩短约束名和对应 downgrade 名称，不改变字段或业务规则。
- 关键文件：`backend/alembic/versions/0080_return_exchange_completion.py`
- 验证：运行 `cd backend && .venv/bin/alembic upgrade head` 成功；`docker compose ps` 显示 PostgreSQL、Redis、MinIO 已运行；`curl http://localhost:8001/health` 返回 `{"status":"ok"}`；`curl http://localhost:3100/` 返回 200。
- 遗留：平台后台 `admin-frontend` 未启动，README 标记为可选。

## 2026-06-30 17:12 +08:00

- 范围：catalog 品牌主数据 / CI 阻断修复
- 做了什么：助手创建整车商品和颜色组前先确保品牌主数据存在且启用；补齐采购、入库、销售和助手相关测试夹具中的品牌创建，避免商品/颜色组接口因品牌不存在返回 400。
- 关键文件：`backend/app/modules/assistant/application/draft_agent_service.py`、`backend/tests/modules/assistant/test_stock_in_agent.py`、`backend/tests/modules/procurement/test_purchase_order.py`、`backend/tests/modules/procurement/test_stock_in.py`、`backend/tests/modules/sales/test_stock_out.py`
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/assistant/test_stock_in_agent.py tests/modules/procurement/test_purchase_order.py tests/modules/procurement/test_stock_in.py tests/modules/sales/test_stock_out.py -q`，496 passed；`cd backend && .venv/bin/python -m pytest -q` 本机仍有 2 个平台后台模型配置测试因本机安全配置返回 400，GitHub 上这两项此前通过。
- 遗留：需等待 GitHub CI 在 main 上重新跑完并触发生产部署；本轮未提交 README、生成文档和计划文档漂移。

## 2026-06-30 16:23 +08:00

- 范围：手机端采购入库底部操作区
- 做了什么：把底部相机入口从内容层悬浮改为保存草稿和确认入库之间的小圆按钮，底部栏改为不透明三列操作区，避免遮挡输入框和明细内容；补充底部操作区可访问标签和源级测试约束。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`
- 验证：先调整测试并确认失败，再运行 `cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check`；另用 mock API 在 390x844 和 1280x720 视口验证底部栏、手动加入明细、确认按钮启用和控制台无报错。
- 遗留：尚未用真实手机浏览器、真实摄像头权限和真实模型图片做端到端验收。

## 2026-06-30 16:06 +08:00

- 范围：手机端采购入库车辆信息表单 / 临时创建整车
- 做了什么：把大块“整车信息识别”模块改为底部悬浮圆形相机按钮；上方新增车辆信息表单，包含品牌、车型名称、车辆大类、车型分类、颜色、车架号、电池规格和电机功率；拍照识别只回填表单，确认加入由用户手动触发；手机临时创建整车接口新增 `motor_power` 保存。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/procurement/stock-in/types/stock-in.ts`、`backend/app/modules/procurement/contracts/mobile_label_recognition.py`、`backend/app/modules/procurement/application/mobile_label_recognition_service.py`
- 验证：先新增/调整测试并确认失败，再运行 `cd backend && .venv/bin/python -m pytest tests/modules/procurement/test_mobile_label_recognition.py -q`、`cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`；另用 mock API 在 390x844 和 1280x720 浏览器视口验证车辆信息表单、圆形相机按钮、手动加入明细和控制台无报错。
- 遗留：尚未用真实账号、真实图片、真实模型 key 和真实后端数据做端到端验收；当前模型识别字段仍只回传品牌、车型、颜色和车架号，电池/电机需要人工补或后续扩展模型输出。

## 2026-06-30 15:25 +08:00

- 范围：手机端采购入库 UI 二次收敛
- 做了什么：按浏览器评论删除顶部入库统计卡，入库信息卡只保留供应商和当前账号经办人；隐藏仓库选择但保留默认仓库提交；车型/颜色字段改为统一横向对齐；识别区改为“整车信息识别”，明确识别车型名、颜色和车架号。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`
- 验证：运行 `cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`；另用 mock API 在 390x844 和 1280x720 浏览器视口验证 `/mobile` 删除顶部统计卡、入库信息卡、整车信息识别、手动加入和控制台无报错。
- 遗留：尚未用真实账号、真实图片、真实模型 key 和真实后端数据做端到端验收。

## 2026-06-30 15:11 +08:00

- 范围：手机端采购入库 UI
- 做了什么：按蓝白功能对齐版重排 `/mobile` 入库页，保留真实的仓库/供应商/经办人、车型/颜色选择、相机拍照/相册上传、手动加入、待人工确认、临时创建、保存草稿和确认入库流程。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`
- 验证：先新增测试并确认失败，再运行 `node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`；另用 mock API 在 390x844 和 1280x720 浏览器视口验证 `/mobile` 加载、手动加入车架号和控制台无报错。
- 遗留：尚未用真实账号、真实图片、真实模型 key 和真实后端数据做端到端验收。

## 2026-06-30 14:08 +08:00

- 范围：账号安全 / 忘记密码规划
- 做了什么：新增手机号强绑定和阿里云短信验证码自助重置密码实施计划，拆分云服务申请、后端验证码/重置接口、前端找回流程、运维启用和验收清单。
- 关键文件：`docs/superpowers/plans/2026-06-30-password-reset-sms.md`
- 验证：文档规划变更，未运行代码测试。
- 遗留：尚未执行代码实现、短信服务申请、生产用户手机号缺口盘点和真实短信验收。

## 2026-06-11 11:07 +08:00

- 范围：前端公开获客入口
- 做了什么：删除公开 `/register` 试用申请页，登录页和营销页不再链接手机号提交入口，改为提示微信联系销售顾问并由后台开通账号。
- 关键文件：`frontend/src/app/(public)/login/page.tsx`、`frontend/src/features/marketing/components/AppleStyleLanding.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：运行 `node --import tsx --test 'src/app/(public)/public-routes-static.test.ts'`。
- 遗留：未写入具体微信号；需由部署环境或运营物料提供联系方式。

## 2026-06-11 11:14 +08:00

- 范围：前端公开订阅页
- 做了什么：删除公开 `/pricing` 订阅页，清理 `PRICING_PATH` 和订阅方案入口；试用到期提示改为微信联系开通，不再跳转订阅页。
- 关键文件：`frontend/src/app/pricing/page.tsx`、`frontend/src/shared/auth/constants.ts`、`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：运行 `npm run test`、`npm run lint`、`python3 scripts/generate_docs.py --check`、`git diff --check`。
- 遗留：未写入具体微信号；需由运营侧在站外或后续配置里提供联系方式。

## 2026-06-11 11:19 +08:00

- 范围：前端公开首页咨询入口
- 做了什么：桌面导航“开通咨询”和移动菜单“微信联系开通”改为可点击二维码下拉面板，面板预留微信好友二维码图片槽位并提供缺图兜底。
- 关键文件：`frontend/src/features/marketing/components/AppleStyleLanding.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：运行 `npm run test`、`npm run lint`、`python3 scripts/generate_docs.py --check`、`git diff --check`；浏览器验证 `http://localhost:3100/` 点击“开通咨询”会展开面板且无控制台错误。
- 遗留：仓库内尚无真实微信好友二维码图片，当前槽位使用 `/contact/wechat-friend-qr.png`，缺图时显示待配置。

## 2026-06-11 02:07 +08:00

- 范围：项目协作 / AI 工作日志
- 做了什么：新增跨对话 AI 工作日志入口，并在 `AGENTS.md` 中约定后续记录方式。
- 关键文件：`docs/AI_LOG.md`、`AGENTS.md`
- 验证：文档改动，未运行测试。
- 遗留：后续非平凡改动需要持续追加日志。

## 2026-06-11 02:12 +08:00

- 范围：项目文档 / 文档审计
- 做了什么：盘点仓库自有 Markdown，刷新过期生成摘要，并补齐 README/AGENTS 的文档分类入口。
- 关键文件：`README.md`、`AGENTS.md`、`docs/generated/api-routes.md`、`docs/generated/db-schema.md`
- 验证：运行 `python3 scripts/check_docs.py`、`python3 scripts/check_boundaries.py`；生成文档刷新前 `python3 scripts/generate_docs.py --check` 发现过期项。
- 遗留：`docs/audits/2026-06-11-security-data-isolation.md` 仍是未跟踪阶段性审计报告，提交前需要决定是否纳入版本库。

## 2026-06-11 02:33 +08:00

- 范围：`admin-frontend` 本地开发启动
- 做了什么：为 `npm run dev` 增加 Next dev wrapper，通过 `NODE_OPTIONS --require` 注入 stdio `EPIPE` 防护，避免日志管道断开后进入异常递归。
- 关键文件：`admin-frontend/scripts/dev-server.mjs`、`admin-frontend/scripts/ignore-epipe.cjs`、`admin-frontend/scripts/dev-epipe-guard.test.mjs`
- 验证：运行 `node --test scripts/dev-epipe-guard.test.mjs`、`npm test`、`npm run lint`；短暂启动 `npm run dev` 并确认 `/login` 返回 200。
- 遗留：当前机器 Node 为非 LTS 的 `v25.9.0`，后续本地开发仍建议切到 Node 22/20 LTS。

## 2026-06-11 09:50 +08:00

- 范围：`admin-frontend` 本地 Node 运行时
- 做了什么：安装项目本地 `node@22.22.3`，新增 `.node-version`，并让 dev wrapper 显式优先使用 `node_modules/node/bin/node` 启动 Next。
- 关键文件：`admin-frontend/package.json`、`admin-frontend/package-lock.json`、`admin-frontend/.node-version`、`admin-frontend/scripts/dev-runtime.mjs`
- 验证：运行 `npm exec -- node -v`、`npm test`、`npm run lint`；短暂启动 `npm run dev`，确认 `/login` 返回 200 且 `next-server` 使用项目本地 Node。
- 遗留：全局 shell 的 `node` 仍是 Homebrew `v25.9.0`，但 `admin-frontend` 的 npm scripts 已使用项目本地 Node 22。

## 2026-06-11 02:49 +08:00

- 范围：前台登录态稳定性 / 核心业务 smoke
- 做了什么：服务端受保护布局在 access cookie 缺失或失效时会尝试用 refresh cookie 恢复会话；业务 smoke 增加采购退货、采购换货、销售退货、销售换货确认和财务记录校验。
- 关键文件：`frontend/src/shared/auth/server.ts`、`frontend/src/shared/auth/server.test.ts`、`frontend/scripts/smoke-flows.mjs`
- 验证：运行 `npm run smoke`、`npm run test`。
- 遗留：生产部署仍需用真实域名/安全 cookie 配置做一次登录过期后的浏览器级会话刷新演练。

## 2026-06-11 09:55 +08:00

- 范围：第二/第三轮上线前审计修复
- 做了什么：取消误导性的公开试用假提交状态，改为复制咨询信息并提示联系销售顾问；清理营销页未使用的 `NestedCtaButton`，消除前端 lint 告警。
- 关键文件：`frontend/src/app/(public)/register/page.tsx`、`frontend/src/app/(public)/register/page-static.test.ts`、`frontend/src/features/marketing/components/AppleStyleLanding.tsx`
- 验证：运行 `npm run test`、`npm run lint`、`npm run build`、`npm run smoke`、`./.venv/bin/pytest`、`git diff --check`。
- 遗留：公开试用仍未接入真实 lead/CRM/邮件/通知链路；上线销售获客前需要补真实线索落库或通知。

## 2026-06-11 10:53 +08:00

- 范围：第四轮上线前可靠性 / 运维审计
- 做了什么：补齐 API 慢请求耗时和未处理异常日志；生产/公网 staging 配置拒绝明文 HTTP CORS；生产巡检将缺失 `PII_FERNET_KEYS` 判为错误；备份巡检兼容 BSD/macOS `stat`，并支持阿里云 OSS 部署跳过旧 MinIO 备份检查。
- 关键文件：`backend/app/bootstrap/application.py`、`backend/app/shared/config/settings.py`、`scripts/audit_production.sh`、`scripts/check_backups.sh`、`docs/runbooks/operations-runbook.md`
- 验证：运行 `./.venv/bin/pytest`、`python3 scripts/check_docs.py`、`python3 scripts/check_boundaries.py`、`python3 scripts/generate_docs.py --check`、`sh -n scripts/audit_production.sh`、`sh -n scripts/check_backups.sh`、`git diff --check`。
- 遗留：未实际连接生产 ECS/RDS/OSS 执行 `audit_production.sh`，上线前仍需在服务器真实 `.env` 和云资源上跑一次。

## 2026-06-11 10:57 +08:00

- 范围：前后台性能优化 / 读路径和请求缓存
- 做了什么：`vehicle-status` 未过滤列表改为 SQL count + 分页后再 hydrate；Dashboard 待办计数和最近单据改为单次聚合/union 查询；前端拆分出库草稿与确认后的 query invalidation，并提高车辆状态和利润报表 stale time。
- 关键文件：`backend/app/modules/reporting/application/vehicle_status_service.py`、`backend/app/modules/reporting/application/dashboard_service.py`、`frontend/src/features/sales/stock-out/lib/queryInvalidation.ts`、`frontend/src/features/sales/stock-out/hooks/useStockOutOrders.ts`、`docker-compose.yml`
- 验证：运行 `backend/.venv/bin/pytest backend/tests/bootstrap/test_application.py backend/tests/shared/config/test_config.py backend/tests/modules/reporting/test_dashboard.py backend/tests/modules/reporting/test_vehicle_status.py backend/tests/modules/reporting/test_profit.py -q`、`cd frontend && npm run test`、`cd frontend && npm run lint`。
- 遗留：未接入真实生产 `pg_stat_statements`/`EXPLAIN ANALYZE` 数据；后续索引或汇总表优化应基于线上慢查询样本决定。

## 2026-06-11 11:34 +08:00

- 范围：前台 AI 助手图片入库消息展示
- 做了什么：修复图片-only 入库时把后端兜底意图“入库”显示成用户输入的问题；请求意图和用户可见消息分离，并补源码级回归测试。
- 关键文件：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`。
- 遗留：未发现同类 `content` 兜底默认业务动作的第二处实现。

## 2026-06-11 14:10 +08:00

- 范围：前台 AI 助手运行中停止交互
- 做了什么：AI 请求支持 `AbortSignal`；输入框发送按钮在任务运行中切换为停止按钮，点击后中止当前请求，取消错误不再追加失败消息。
- 关键文件：`frontend/src/features/assistant/api/assistant.ts`、`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts frontend/src/features/assistant/api/assistant.ts docs/AI_LOG.md`。
- 遗留：当前停止按钮取消的是本次前端 HTTP 请求；后端如已进入不可中断的非流式处理，仍应继续评估服务端主动取消能力。

## 2026-06-11 14:13 +08:00

- 范围：前台 AI 助手输入框按钮视觉
- 做了什么：按参考图将发送态从纸飞机改为黑圆白色上箭头，停止态改为黑圆白色实心方块，并更新回归测试。
- 关键文件：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`。
- 遗留：未做浏览器截图比对；本次为单按钮图标和尺寸微调。

## 2026-06-11 14:21 +08:00

- 范围：前台 AI 助手空状态
- 做了什么：移除空状态中间的图标、标题和快捷话术，只保留一行按本地时间生成的问候语；新增上午/中午/下午/晚上问候函数和测试。
- 关键文件：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/lib/greeting.ts`、`frontend/src/features/assistant/lib/greeting.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts frontend/src/features/assistant/lib/greeting.ts frontend/src/features/assistant/lib/greeting.test.ts docs/AI_LOG.md`。
- 遗留：问候语按浏览器当前时间判断；没有做跨时段自动刷新定时器。

## 2026-06-11 15:12 +08:00

- 范围：前台 AI 助手入库确认视觉结构
- 做了什么：去掉入库确认内部的圆角卡片边框；车辆列表改为平面分隔线结构，异常详情改为行内浅底色区域，避免卡片套卡片。
- 关键文件：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts docs/AI_LOG.md`。
- 遗留：未做浏览器截图比对；本次先收敛嵌套卡片结构问题。

## 2026-06-11 15:17 +08:00

- 范围：前台 AI 助手入库确认异常详情
- 做了什么：移除异常展开区里的“来源/识别”元信息，只保留需要用户处理的字段、勾选项和错误提示。
- 关键文件：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts docs/AI_LOG.md`。
- 遗留：识别原始数据仍保留在草稿数据结构中，当前前台默认不展示。

## 2026-06-11 15:25 +08:00

- 范围：前台 AI 助手入库确认表单布局
- 做了什么：供应商/仓库字段改为聊天宽度下单列、超宽时双列；下拉控件补 `w-full min-w-0`，避免两列挤压重叠。
- 关键文件：`frontend/src/features/assistant/components/AssistantStockInPanel.tsx`、`frontend/src/features/assistant/components/AssistantStockInPanel.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/assistant/components/AssistantStockInPanel.tsx frontend/src/features/assistant/components/AssistantStockInPanel.test.ts docs/AI_LOG.md`。
- 遗留：未做浏览器截图比对；本次按当前聊天宽度问题修复布局断点。

## 2026-06-11 15:33 +08:00

- 范围：前台 AI 助手全局入口
- 做了什么：移除左侧导航里的 AI 助理入口和页面悬浮入口；顶部栏新增四角星 AI 按钮，点击后从右侧打开 AI 抽屉，复用现有紧凑版助手面板。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/Sidebar.tsx`、`frontend/src/shared/layout/navigationConfig.ts`、`frontend/src/shared/layout/AppShell.test.ts`
- 验证：运行 `cd frontend && npm run test`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/shared/layout/AppShell.tsx frontend/src/shared/layout/Sidebar.tsx frontend/src/shared/layout/navigationConfig.ts frontend/src/shared/layout/AppShell.test.ts docs/AI_LOG.md`。
- 遗留：浏览器自动化未能附着到当前本地页面，未完成实际截图比对。

## 2026-06-22 14:22 +08:00

- 范围：GitHub Actions 前端测试修复
- 做了什么：修正 AI 助手问候语测试的时区依赖，用本地时间构造测试日期，避免 GitHub runner 的 UTC 时区把 `+08:00` 用例断言成晚上。
- 关键文件：`frontend/src/features/assistant/lib/greeting.test.ts`
- 验证：先在 `frontend/` 用 `TZ=UTC npm test -- --test-name-pattern='getAssistantTimeGreeting'` 复现失败，再运行 `TZ=UTC npm test`、`npm run lint`、`npm run build`；另运行 `cd admin-frontend && npm run build`、`cd backend && .venv/bin/python -m pytest`。
- 遗留：尚未推送到 GitHub 触发新的 CI；推送后需确认 `Deploy Aliyun Production` 重新执行并成功。

## 2026-06-22 14:49 +08:00

- 范围：catalog 品牌主数据 / 颜色组与商品品牌流程
- 做了什么：新增 `catalog_brands` 品牌主数据、品牌 API、品牌管理页面和资料导航入口；颜色组与商品写入改为校验启用品牌；旧 `/vehicles/brands` 改读品牌主数据；品牌改名同步当前商品与颜色组，历史单据品牌快照不改。
- 关键文件：`backend/app/modules/catalog/application/brand_service.py`、`backend/alembic/versions/0077_add_catalog_brands.py`、`frontend/src/features/catalog/brands/pages/BrandsPage.tsx`、`frontend/src/features/catalog/color-groups/pages/ColorGroupsPage.tsx`、`frontend/src/features/catalog/inventory/components/VehicleDrawer.tsx`
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/catalog/test_brands.py tests/modules/catalog/test_color_groups.py tests/modules/catalog/test_vehicles.py -q`、`cd backend && .venv/bin/python -m pytest tests/shared/migrations/test_alembic_revisions.py -q`、`cd backend && .venv/bin/python -m pytest tests/bootstrap/test_application.py -q`、`cd frontend && npm run lint`。
- 遗留：`tests/shared/migrations/test_postgres_alembic_upgrade.py` 在当前环境跳过；未做浏览器截图验证品牌管理页面。

## 2026-06-22 16:00 +08:00

- 范围：catalog 颜色组套色校验方案
- 做了什么：制定 `xxx/xxx` 套色颜色名修复计划，明确只做结构校验、全角斜杠规范化、整车 SKU 同步规范化和后端/前端测试范围。
- 关键文件：`docs/superpowers/plans/2026-06-22-dual-tone-color-validation.md`
- 验证：仅制定计划，未执行代码修改和测试。
- 遗留：待按计划实施并运行验收测试。

## 2026-06-22 16:04 +08:00

- 范围：catalog 颜色组套色校验
- 做了什么：支持 `xxx/xxx` 和 `xxx／xxx` 套色颜色名，保存时统一成半角 `/`；整车 SKU 颜色同步使用规范化逻辑，避免全角斜杠和空格导致颜色组匹配失败。
- 关键文件：`backend/app/modules/catalog/application/color_group_service.py`、`backend/app/modules/catalog/application/vehicle_service.py`、`frontend/src/features/catalog/color-groups/lib/colorValidation.ts`、`frontend/src/features/catalog/color-groups/components/ColorTagEditor.tsx`
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/catalog/test_brands.py tests/modules/catalog/test_color_groups.py tests/modules/catalog/test_vehicles.py -q`、`cd frontend && npm run test -- --test-name-pattern='color'`、`cd frontend && npm run lint`、`git diff --check`。
- 遗留：本轮不做颜色语义识别，符合 `xxx/xxx` 结构的文本都会作为套色通过。

## 2026-06-22 16:12 +08:00

- 范围：README 项目入口文档
- 做了什么：补齐独立 `admin-frontend` 的本地启动、访问地址、部署入口和项目结构说明，并把主前端表述收敛为业务前端。
- 关键文件：`README.md`
- 验证：运行 `python3 scripts/check_docs.py`、`git diff --check -- README.md`。
- 遗留：未启动本地服务；本轮只核对和更新文档入口。

## 2026-06-22 16:28 +08:00

- 范围：catalog 品牌主数据回归清理 / 生成文档
- 做了什么：AI 创建商品和颜色组时先确保品牌主数据存在并启用；采购、入库、销售和 AI 测试夹具显式创建品牌；刷新 `docs/generated/*`。
- 关键文件：`backend/app/modules/assistant/application/draft_agent_service.py`、`backend/tests/modules/assistant/test_stock_in_agent.py`、`backend/tests/modules/procurement/test_stock_in.py`、`backend/tests/modules/sales/test_stock_out.py`、`docs/generated/api-routes.md`
- 验证：运行 `cd backend && .venv/bin/python -m pytest -q`、`cd frontend && npm run test && npm run lint`、`cd admin-frontend && npm run test && npm run lint`、`python3 scripts/check_docs.py && python3 scripts/check_boundaries.py && python3 scripts/generate_docs.py --check`。
- 遗留：未做浏览器截图验证；本轮只处理后端回归、测试夹具和生成文档漂移。

## 2026-06-22 17:24 +08:00

- 范围：生产后端运行日志接入阿里云 SLS
- 做了什么：在 `jincheguan-prod/backend-app` 配置 Docker 标准输出采集，机器组使用自定义标识 `jincheguan-prod-main`；旧 Logtail 因 Docker API 版本不兼容替换为 LoongCollector 3.2.6，只采集 `com.docker.compose.service=backend` 的 stdout/stderr。
- 关键配置：阿里云 SLS Project `jincheguan-prod`、Logstore `backend-app`、采集配置 `backend-app-stdout`、生产采集器容器 `logtail`。
- 验证：生产 ECS 上 LoongCollector 运行正常并识别 `/aliyun-backend-1`；触发 `/health` 请求后，SLS 查询页可看到 `content: INFO ... "GET /health HTTP/1.1" 200 OK`，日志来源为 `aliyun-backend-1`。
- 遗留：当前先开全文索引，未做字段索引和告警规则；后续可基于稳定日志字段补结构化解析、错误率告警和保留策略复核。

## 2026-06-28 17:21 +08:00

- 范围：手机端采购入库商品选择
- 做了什么：手机端 `/mobile` 入库页改用 `/stock-in-orders/vehicle-options` 和 `/product-options` 懒加载车型与颜色，避免依赖已为空的 `/meta.product_options`；保留车旁拍照识别、手动录入、保存草稿和确认入库流程。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`
- 验证：先运行新增测试确认失败，再运行 `cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`；另用本地 mock API 在 390x844 手机视口验证登录后 `/mobile` 可加载车型/颜色并手动加入车架号。
- 遗留：尚未接真实数据库和真实 OCR 做端到端验收；本轮先修复手机端选商品链路。

## 2026-06-30 12:45 +08:00

- 范围：手机端采购入库扫码需求方案
- 做了什么：根据用户纠正，把手机端入库计划从“先选车型/颜色再拍照或手输车架号”改为“扫描车辆二维码、自动匹配商品/SKU/车架号、确认加入批次；未知二维码可临时创建商品并绑定扫码映射”。
- 关键文件：`docs/superpowers/plans/2026-06-28-mobile-field-stock-in.md`
- 验证：运行 `git diff --check -- docs/superpowers/plans/2026-06-28-mobile-field-stock-in.md docs/AI_LOG.md`。
- 遗留：尚未实现扫码 API、二维码映射表和手机端摄像头扫码 UI；编码前需确认二维码是单车唯一还是车型/SKU 共用。

## 2026-06-30 12:52 +08:00

- 范围：手机端采购入库 OCR 标签识别方案
- 做了什么：根据用户进一步澄清，把方案从“解析二维码内容并建立扫码映射表”改为“拍摄二维码旁边的文字标签，用 OCR 识别车型、颜色、车架号，再匹配商品/SKU”；第一阶段不新增二维码映射表。
- 关键文件：`docs/superpowers/plans/2026-06-28-mobile-field-stock-in.md`
- 验证：运行 `git diff --check -- docs/superpowers/plans/2026-06-28-mobile-field-stock-in.md docs/AI_LOG.md`。
- 遗留：尚未实现标签 OCR 接口、商品候选匹配和手机端拍照确认 UI；编码前最好收集几张真实车辆标签照片。

## 2026-06-30 12:55 +08:00

- 范围：手机端采购入库多模态识别方案
- 做了什么：根据用户计划接入多模态大模型，把方案从“传统 OCR + 规则抽取”调整为“多模态模型输出严格 JSON、字段置信度和纠错说明；系统再用商品库匹配并人工确认”；模型不直接决定 SKU 或入库结果。
- 关键文件：`docs/superpowers/plans/2026-06-28-mobile-field-stock-in.md`
- 验证：运行 `git diff --check -- docs/superpowers/plans/2026-06-28-mobile-field-stock-in.md docs/AI_LOG.md`。
- 遗留：尚未实现多模态 provider、模型响应校验、真实图片识别验收；编码前仍建议收集真实标签照片作为测试样本。

## 2026-06-30 13:16 +08:00

- 范围：手机端采购入库多模态标签识别
- 做了什么：新增手机端车辆标签识别接口，后端调用 OpenAI-compatible 多模态模型输出品牌、车型、颜色、车架号 JSON，再匹配现有整车 SKU；手机端拍照不再要求先选商品，匹配成功直接加入批次，未匹配时可在待确认卡片临时创建商品后加入。
- 关键文件：`backend/app/modules/procurement/application/mobile_label_model_client.py`、`backend/app/modules/procurement/application/mobile_label_recognition_service.py`、`backend/app/modules/procurement/api/stock_in_orders.py`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/procurement/test_mobile_label_recognition.py tests/modules/procurement/test_stock_in_vin_ocr.py tests/modules/procurement/test_stock_in.py -q`、`cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run lint`、`python3 scripts/generate_docs.py --check`、`git diff --check`。
- 遗留：未用真实门店照片和真实模型 key 做端到端验收；临时创建商品仍依赖品牌主数据已存在且启用，不在本流程自动创建品牌。

## 2026-06-30 18:42 +08:00

- 范围：手机端采购入库单车录入
- 做了什么：把 `/mobile` 入库页从“先加入待入库明细再批量确认”改为“输入或识别一辆、录入一辆”；当前表单直接提交一台整车入库，成功后只清空车架号并显示最近录入，保留车型/颜色便于连续录同款车。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`
- 验证：先更新源码测试并确认旧流程测试失败，再运行 `cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`、`cd frontend && npm run build`、`git diff --check -- frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`。
- 遗留：本地 3100 已重启并可访问，但 8001 后端未启动，浏览器只能到登录页，未完成登录后的真实页面截图验证；真实 OCR 图片和真实数据库端到端仍需单独验收。

## 2026-07-01 16:40 +08:00

- 范围：公开首页微信开通入口
- 做了什么：裁切用户提供的微信好友二维码并放入公开资源；首页顶部、首屏主按钮、手机菜单和底部 CTA 统一使用微信二维码弹层，避免首屏“微信联系开通”只像装饰按钮。
- 关键文件：`frontend/public/contact/wechat-friend-qr.png`、`frontend/src/features/marketing/components/AppleStyleLanding.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：运行 `cd frontend && node --import tsx --test src/app/(public)/public-routes-static.test.ts`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/marketing/components/AppleStyleLanding.tsx frontend/src/app/(public)/public-routes-static.test.ts docs/AI_LOG.md`；浏览器验证 1280x720 和 390x844 首屏 CTA 均可打开真实二维码且无新增控制台 error/warn。
- 遗留：二维码内容来自用户提供图片，未做真实微信扫码验收。

## 2026-07-01 16:43 +08:00

- 范围：公开首页顶部导航
- 做了什么：首页导航改为 `产品功能`、`解决方案`、`价格开通`、`帮助中心`；为开通 CTA 和页脚补锚点，手机菜单展开高度改为视口自适应，并给微信二维码图片加 `priority` 处理首屏弹层警告。
- 关键文件：`frontend/src/features/marketing/components/AppleStyleLanding.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：运行 `cd frontend && node --import tsx --test 'src/app/(public)/public-routes-static.test.ts'`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/` 桌面导航四个入口可见，点击 `价格开通` 可滚动到开通区，390x844 手机菜单四个入口和微信二维码弹层完整显示。
- 遗留：`帮助中心` 暂时锚到页脚信息区，后续有独立帮助中心页面后可改为真实路由。

## 2026-07-01 16:49 +08:00

- 范围：应用顶部帮助入口
- 做了什么：把顶部帮助占位按钮改为 `帮助与微信支持` 下拉层，展示现有微信二维码；点击外部或按 Escape 可关闭，并和用户菜单互斥。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/AppShell.test.ts`
- 验证：先新增 `AppShell` 测试确认失败，再运行 `cd frontend && node --import tsx --test src/shared/layout/AppShell.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/dashboard` 当前视口和 390x844 手机视口都能打开二维码弹层、Escape 关闭，reload 后相关 console error/warn 为空。
- 遗留：未做真实微信扫码验收；当前 `cd frontend && npm run test` 会被未跟踪的 `frontend/src/features/assistant/components/AssistantPanel.test.ts` 阻断，缺少的 `AssistantPanel.tsx` 与本轮 header 改动无关。

## 2026-07-01 16:48 +08:00

- 范围：公开价格开通页
- 做了什么：新增 `/pricing` 价格开通页，暂定门店版 `¥1999 / 年`，展示包含能力、开通流程和微信二维码；首页导航与“开通咨询/微信联系开通”CTA 改为跳转价格页。
- 关键文件：`frontend/src/app/(public)/pricing/page.tsx`、`frontend/src/features/marketing/components/AppleStyleLanding.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`、`docs/generated/frontend-routes.md`
- 验证：运行 `cd frontend && node --import tsx --test 'src/app/(public)/public-routes-static.test.ts'`、`cd frontend && npm run lint`、`git diff --check -- frontend/src/features/marketing/components/AppleStyleLanding.tsx frontend/src/app/(public)/public-routes-static.test.ts frontend/src/app/(public)/pricing/page.tsx docs/generated/frontend-routes.md`；`curl -I http://localhost:3100/pricing` 返回 200；浏览器验证首页点击 `价格开通` 跳转 `/pricing`，1280x720 和 390x844 页面无新增控制台 error/warn，价格与二维码正常显示。
- 遗留：`¥1999 / 年` 为暂定价格，尚未设计多套餐、试用或线上支付流程。

## 2026-07-01 17:15 +08:00

- 范围：常规设置 / 主导航顺序
- 做了什么：移除常规设置里的导航栏顺序编辑功能；侧边栏改为固定使用系统默认导航顺序，不再读取前端导航顺序接口；删除前端导航顺序对话框、hook、API 和类型文件。
- 关键文件：`frontend/src/features/admin/pages/SettingsPage.tsx`、`frontend/src/shared/layout/Sidebar.tsx`、`frontend/src/features/admin/pages/SettingsPage.test.ts`
- 验证：先新增测试确认旧功能失败，再运行 `cd frontend && node --import tsx --test src/features/admin/pages/SettingsPage.test.ts`、`cd frontend && node --import tsx --test src/shared/layout/AppShell.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/settings` 常规设置不再显示 `导航栏顺序`、`保存顺序`、`上移`、`下移`，相关 console error/warn 为空。
- 遗留：后端 `navigation_item_orders` 表和接口暂未删除，本轮只移除前端自定义顺序入口和前端使用链路。

## 2026-07-01 16:56 +08:00

- 范围：AI助手只读查询重构
- 做了什么：把 AI助手收敛为只读查询模式，保留 `/assistant/messages` 和 `/assistant/runs`；新增本地规则查询 service，支持库存、商品、车辆状态、经营概况和财务概况查询；删除旧 stock-in agent、draft、knowledge、tool gateway、LangGraph 编排、memory/task context ORM、旧写入 contracts、旧前端 stock-in 面板和知识库页面。
- 关键文件：`backend/app/modules/assistant/application/query_service.py`、`backend/app/modules/assistant/api/assistant.py`、`backend/app/modules/assistant/contracts/main_agent.py`、`frontend/src/features/assistant/components/AssistantPanel.tsx`、`frontend/src/features/assistant/api/assistant.ts`、`docs/superpowers/plans/2026-07-01-ai-assistant-readonly-refactor.md`
- 验证：先运行新增后端/前端测试确认旧链路失败；重构后运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`、`backend/.venv/bin/python -m pytest backend/tests/modules/procurement/test_mobile_label_recognition.py backend/tests/modules/procurement/test_stock_in_vin_ocr.py -q`、`cd frontend && node --import tsx --test src/features/assistant/components/AssistantPanel.test.ts src/features/assistant/lib/pageContext.test.ts src/shared/auth/permissions.test.ts`、`cd frontend && npm run lint -- --quiet`、`python3 scripts/generate_docs.py --check`。
- 遗留：AI助手当前不做任何写入、图片识别、草稿确认或知识库维护；未启动浏览器做登录后真实 UI 截图，后续若恢复写入能力需要重新设计独立验收标准。

## 2026-07-01 17:53 +08:00

- 范围：采购入库审核与成本权限
- 做了什么：新增 `purchase.submit`、`purchase.approve`、`cost.view`、`profit.view` 权限；店员创建入库单后提交为 `待审核`，不写库存且隐藏成本；老板审核补进价后确认入库，待审核单进入待办中心；支持驳回原因、重新提交、待审核车架号重复拦截，并同步采购单据、手机入库、导出/打印和利润权限边界。
- 关键文件：`backend/app/modules/procurement/application/stock_in_service.py`、`backend/app/modules/procurement/api/stock_in_orders.py`、`frontend/src/features/procurement/stock-in/components/StockInOrderDialog.tsx`、`frontend/src/features/procurement/documents/pages/PurchaseDocumentsPage.tsx`、`frontend/src/shared/layout/AppShell.tsx`、`docs/PRODUCT_RULES.md`
- 验证：运行 `backend/.venv/bin/python -m pytest backend/tests/modules/procurement/test_stock_in.py backend/tests/modules/procurement/test_documents.py backend/tests/modules/reporting/test_dashboard.py::test_dashboard_includes_pending_stock_in_approval_todo backend/tests/modules/reporting/test_profit.py::test_profit_permission_and_owner_scope backend/tests/modules/admin/test_permissions.py -q`、`cd frontend && npm run test -- src/shared/auth/permissions.test.ts src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run lint`、`python3 scripts/generate_docs.py --check`。
- 遗留：本轮没有新增真实照片持久化；审核页展示和流转会保留已有识别/录入字段，后续如要把入库拍照原图作为单据附件，需要单独设计附件存储和权限。

## 2026-07-01 18:10 +08:00

- 范围：客户公司试用状态下线与服务到期管理
- 做了什么：移除产品可见的试用开通状态，客户公司访问状态收敛为“正式/停用”；正式客户通过 `service_started_at`、`service_expires_at` 管理服务期限，平台后台显示和维护“服务到期”，业务前端改为服务到期/续费提示。
- 关键文件：`backend/app/modules/admin/domain/company_access.py`、`backend/app/modules/admin/application/company_access_service.py`、`backend/app/modules/admin/application/platform_service.py`、`admin-frontend/src/features/platform/CompaniesPage.tsx`、`frontend/src/shared/layout/AppShell.tsx`、`docs/superpowers/plans/2026-07-01-remove-trial-service-expiry.md`
- 验证：先新增后端平台开户和前端 AppShell 验收测试确认旧逻辑失败，再运行聚焦测试、前后台 lint、生成文档检查和试用关键词搜索审计。
- 遗留：历史数据库 `trial_started_at`、`trial_ends_at` 字段暂保留为兼容字段，只在迁移中用于把旧试用到期时间复制为服务到期时间；后续确认无依赖后再单独迁移删除。

## 2026-07-01 18:28 +08:00

- 范围：手机端采购入库扫码录车体验方案
- 做了什么：根据真实车辆标签照片和现有手机端代码，整理供应商来源、品牌/车型识别、未匹配商品、入库单结构、电池/电机字段和识别速度的产品方案；新增后续实现计划文档。
- 关键文件：`docs/superpowers/plans/2026-07-01-mobile-stock-in-label-ux-rematch.md`
- 验证：仅做需求分析和文档整理，未改功能代码；后续实现时需要补后端识别匹配测试、手机端流程测试和真实照片验收。
- 遗留：需要确认产品决策后再执行：未知商品采用“待匹配后补全商品资料”还是保留手机端快速创建。

## 2026-07-01 18:44 +08:00

- 范围：手机端采购入库扫码录车交互修正
- 做了什么：供应商改为只能从系统启用供应商中选择，并在提交时校验；识别结果不再自动填品牌，后端忽略模型品牌参与匹配，并支持把误拆到品牌里的车型前缀合回完整车型匹配商品；手机录车表单移除电池规格和电机功率，主按钮改为 `确认录入本车`。
- 关键文件：`backend/app/modules/procurement/application/mobile_label_model_client.py`、`backend/app/modules/procurement/application/mobile_label_recognition_service.py`、`backend/tests/modules/procurement/test_mobile_label_recognition.py`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`docs/superpowers/plans/2026-07-01-mobile-stock-in-label-ux-rematch.md`
- 验证：先补后端和前端失败测试；实现后运行 `backend/.venv/bin/python -m pytest backend/tests/modules/procurement/test_mobile_label_recognition.py -q`、`cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`cd frontend && npm run lint`、`git diff --check -- <本轮相关文件>`。
- 遗留：本轮按要求未做未知商品 `待匹配/补全商品资料` 工作流，也未做条码优先、图片压缩等识别速度优化。

## 2026-07-01 19:28 +08:00

- 范围：手机端采购入库未知车型创建与颜色组联动
- 做了什么：未匹配到系统车型时，手机端不再隐藏临时创建商品，而是在车辆信息区横向滑到 `创建车型` 卡片；创建卡片补齐图片、品牌、车型、车的类型、电机、电池、进价/售价/批发价、颜色组和颜色字段；颜色组必须来自系统颜色组，若所选组没有识别颜色则先更新该颜色组再创建整车，创建成功后回填当前扫码车辆继续入库；移除手机端旧的 `createMobileLabelProduct` 临时创建入口。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/features/mobile/stock-in/lib/mobileCreateVehicle.ts`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`、`frontend/src/features/mobile/stock-in/lib/mobileCreateVehicle.test.ts`、`docs/superpowers/plans/2026-07-01-mobile-stock-in-label-ux-rematch.md`
- 验证：先新增页面源码测试和颜色组 helper 行为测试确认失败；实现后运行 `cd frontend && node --import tsx --test src/features/mobile/stock-in/pages/MobileStockInPage.test.ts src/features/mobile/stock-in/lib/mobileCreateVehicle.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`、`backend/.venv/bin/python -m pytest backend/tests/modules/procurement/test_mobile_label_recognition.py -q`、`git diff --check -- <本轮相关文件>`；`curl -I http://localhost:3100/mobile` 返回登录重定向，页面可编译。
- 遗留：未登录浏览器做真实扫码端到端验收；本轮仍未做条码优先和图片压缩提速。

## 2026-07-01 23:49 +08:00

- 范围：客户快速新增弹窗
- 做了什么：客户快速新增主字段从 `客户姓名` 改为 `姓名`，并移除客户场景重复的 `联系人` 字段；供应商、经销商等非客户角色仍保留联系人字段。
- 关键文件：`frontend/src/features/partners/components/SupplierQuickCreateDialog.tsx`、`frontend/src/features/partners/components/SupplierQuickCreateDialog.test.ts`
- 验证：先新增测试确认旧界面失败；实现后运行 `cd frontend && node --import tsx --test src/features/partners/components/SupplierQuickCreateDialog.test.ts`、`cd frontend && npm run lint -- --quiet`、`git diff --check -- frontend/src/features/partners/components/SupplierQuickCreateDialog.tsx frontend/src/features/partners/components/SupplierQuickCreateDialog.test.ts docs/AI_LOG.md`；浏览器验证 `http://localhost:3100/stock-out` 打开客户快速新增弹窗仅显示 `姓名`、`电话`、`地址`、`备注`，无 `客户姓名` 或 `联系人`，console error/warn 为空。
- 遗留：本轮只调整快速新增客户弹窗，未改往来对象完整编辑页的个人联系人选填字段。

## 2026-07-01 23:46 +08:00

- 范围：销售出库日期编辑
- 做了什么：销售出库单新建/编辑时，出库日期仍默认当天，但不再因“请先选择客户”流程被禁用；客户、账户、仓库和明细的前置选择限制保持不变。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`
- 验证：先新增前端源码测试确认旧实现失败，再运行 `cd frontend && node --import tsx --test src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`。
- 遗留：未做登录后浏览器真实出库表单验收。

## 2026-07-01 23:52 +08:00

- 范围：销售出库上牌方式切换
- 做了什么：出库明细的车主上牌资料表单只在选择 `代办` 时展开；切换为 `自办` 后收起资料表单，且不再触发客户上牌资料同步。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`
- 验证：先新增前端源码测试确认旧实现失败；实现后运行 `cd frontend && node --import tsx --test src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`。
- 遗留：尝试用内置浏览器验证 `/stock-out`，但浏览器会话在打开/刷新页面时连续超时并重置；未完成真实页面交互截图验收。

## 2026-07-01 23:47 +08:00

- 范围：库存查看整车详情弹窗
- 做了什么：整车库存详情弹窗移除库存汇总、未录车架号说明、批量调拨和库存盘点区域，只保留已录入车架号明细表；同步移除弹窗内勾选列和调拨/盘点相关状态。
- 关键文件：`frontend/src/features/inventory/stock/components/VehicleUnitsModal.tsx`、`frontend/src/features/inventory/stock/components/VehicleUnitsModal.test.ts`
- 验证：先新增前端源码测试确认旧弹窗失败；实现后运行 `cd frontend && node --import tsx --test src/features/inventory/stock/components/VehicleUnitsModal.test.ts`、`cd frontend && npx eslint src/features/inventory/stock/components/VehicleUnitsModal.tsx src/features/inventory/stock/components/VehicleUnitsModal.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/stock` 点击整车行后弹窗只显示车架号明细，且无 `批量调拨`、`库存盘点`、汇总卡片和 console error/warn。
- 遗留：`cd frontend && npm run test` 目前被无关的 `frontend/src/features/partners/components/SupplierQuickCreateDialog.test.ts` 阻断，测试期望客户字段为 `姓名`，当前代码为 `客户姓名`。

## 2026-07-01 23:49 +08:00

- 范围：后台工作区页签栏
- 做了什么：在后台 `AppShell` 顶部新增横向滚动页签栏；普通功能页按 pathname 去重，带 `id/order_id/product_id/customer_id/counterparty_id` 等详情标识的 URL 按完整 href 保留多个；`经营总览` 固定不可关闭，关闭当前页签后回到左侧相邻页签；页签状态按公司和用户隔离存储，退出/切换账号时清理。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/PageTabs.tsx`、`frontend/src/shared/layout/workspaceTabs.ts`、`frontend/src/shared/layout/pageTabs.test.ts`、`frontend/src/shared/lib/auth-scoped-storage.ts`
- 验证：先新增页签规则和 AppShell 集成测试确认失败；实现后运行 `cd frontend && node --import tsx --test src/shared/layout/pageTabs.test.ts src/shared/layout/AppShell.test.ts src/shared/lib/auth-scoped-storage.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3101/dashboard` 下页签非空、普通功能页不重复、`order-a/order-b` 单据详情可同时保留、点击 `采购入库` 页签可切换到 `/stock-in?filter=todo`、关闭当前页签回到 `经营总览`，新增交互期间 console error/warn 为空。
- 遗留：本轮实现路由级页签；现有业务弹窗详情没有重构为真正独立页面，未保存表单草稿仍需各业务页单独接入持久化/脏状态提示。

## 2026-07-01 23:57 +08:00

- 范围：采购/销售退货换货完全版
- 做了什么：采购退货和采购换货新增来源入库单约束；销售退货支持原出库单或销售换货单来源；四类退换货补齐确认后二次确认和作废入口；后端作废按无后续流转反向库存、单车、财务冲销和利润快照；财务记录新增冲销状态链路；无车架号采购/销售退货按数量校验来源剩余可退数量。
- 关键文件：`backend/app/modules/procurement/application/purchase_return_service.py`、`backend/app/modules/procurement/application/purchase_exchange_service.py`、`backend/app/modules/sales/application/sales_return_service.py`、`backend/app/modules/sales/application/sales_exchange_service.py`、`backend/app/modules/finance/application/finance_service.py`、`frontend/src/features/procurement/purchase-return/components/PurchaseReturnOrderDialog.tsx`、`frontend/src/features/sales/sales-return/components/SalesReturnOrderDialog.tsx`、`docs/PRODUCT_RULES.md`
- 验证：运行采购退货、采购换货、销售退货、销售换货、财务、利润和出入库回归测试；运行 `cd frontend && npm run lint`。
- 遗留：本轮未实现无车架号采购/销售换货；采购退货/换货已补来源入库单可处理明细接口和前端过滤，销售侧后续可继续把同类“可退/可换明细”抽成独立详情面板。

## 2026-07-02 00:07 +08:00

- 范围：公开 `/pricing` 404 和前端构建阻断
- 做了什么：确认 `/pricing` 页面源码存在但部署构建被阻断；移除手机入库页面里残留的旧状态清理 `setCreatingProductId(null)`；将后台 `(app)` 和 `/mobile` 登录态布局显式标记为动态渲染，避免受保护页面在构建期被静态预渲染导致 `webpack-runtime` 报错。
- 关键文件：`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`frontend/src/app/(app)/layout.tsx`、`frontend/src/app/mobile/layout.tsx`
- 验证：`cd frontend && npm test -- public-routes-static`、`cd frontend && npm run build`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3101/` 点击 `开通咨询` 进入 `http://localhost:3101/pricing`，桌面和 390px 移动宽度均显示 `金车管开通价格`、`¥1999`，无 404 和 console error/warn。
- 遗留：截图中的线上 404 仍需等包含 `/pricing` 的工作区改动被提交并重新部署后才会消失。

## 2026-07-02 00:07 +08:00

- 范围：常规设置 / 销售出库上牌方式开关
- 做了什么：在 `设置 -> 常规` 增加 `销售出库上牌方式` 开关，按公司和账号保存到本地偏好；默认开启。关闭后销售出库明细隐藏 `上牌方式` 列和代办/自办按钮，确认出库不再要求选择上牌方式，也不会同步车主上牌资料。
- 关键文件：`frontend/src/features/admin/pages/SettingsPage.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/lib/plateHandlingPreference.ts`、`frontend/src/shared/lib/auth-scoped-storage.ts`
- 验证：先新增前端源码和偏好 helper 测试确认旧实现失败；实现后运行 `cd frontend && node --import tsx --test src/features/sales/stock-out/lib/plateHandlingPreference.test.ts src/features/admin/pages/SettingsPage.test.ts src/features/sales/stock-out/components/StockOutOrderDialog.test.ts src/shared/lib/auth-scoped-storage.test.ts`、`cd frontend && npm run lint`、`git diff --check -- <本轮相关文件>`。
- 遗留：未做浏览器真实点击开关和出库表单截图验收。

## 2026-07-02 00:19 +08:00

- 范围：线上 `www` 域名登录后回到登录页
- 做了什么：确认 `https://www.comebike-erp.com/login` 会把认证请求发到 `https://comebike-erp.com/api/v1/auth/login`，登录 Cookie 属于主域名而不是 `www`，保护页因此拿不到会话并重新回到登录页；阿里云 HTTPS Nginx 模板新增 `www.{{DOMAIN}}` 到 `{{DOMAIN}}` 的 301 规范化跳转，HTTP 入口也同时覆盖 `www.{{DOMAIN}}`。
- 关键文件：`deploy/aliyun/nginx-https.conf.template`、`deploy/aliyun/nginx-acme-http.conf.template`、`.github/workflows/deploy-aliyun.yml`、`deploy/aliyun/README.md`
- 验证：本地 `http://localhost:3100/login` 用 `admin/admin123` 可进入 `/dashboard`；线上主域名 `/health` 返回 `{"status":"ok"}`；线上 `www` 假账号登录复现请求跨到主域名、Cookie 写到 `comebike-erp.com` 的错域行为；线上证书 SAN 包含 `comebike-erp.com` 和 `www.comebike-erp.com`；运行 `git diff --check -- deploy/aliyun/nginx-https.conf.template deploy/aliyun/nginx-acme-http.conf.template .github/workflows/deploy-aliyun.yml deploy/aliyun/README.md docs/AI_LOG.md`。
- 遗留：需要把更新后的 Nginx 模板渲染并 reload 到生产 ECS 后，`www.comebike-erp.com` 才会真正 301 到主域名。

## 2026-07-02 00:48 +08:00

- 范围：后台工作区页签栏位置
- 做了什么：把页签栏从 `TopBar` 下方的全宽位置移动到左侧导航右侧的主工作区顶部；左侧导航上方不再被页签占用，页签只和右侧内容区对齐。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/AppShell.test.ts`
- 验证：先更新 AppShell 测试确认旧布局失败；实现后运行 `cd frontend && node --import tsx --test src/shared/layout/AppShell.test.ts src/shared/layout/pageTabs.test.ts`、`cd frontend && npm run test`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3101/dashboard` 下页签栏 `left=252`、左侧导航 `right=252`，无框架错误覆盖层且 console error/warn 为空。
- 遗留：本轮只调整页签栏位置，未改变页签去重、详情多开和关闭逻辑。

## 2026-07-02 01:03 +08:00

- 范围：商品管理页顶部空间
- 做了什么：移除整车、配件、电瓶商品页冗余的大标题 header；把排序/新增按钮保留到筛选卡片右侧，让品牌筛选区域上移成为首屏内容。
- 关键文件：`frontend/src/features/catalog/inventory/components/ProductManagementPage.tsx`、`frontend/src/features/catalog/inventory/components/ProductManagementPage.test.ts`、`frontend/src/app/(app)/inventory/vehicles/page.tsx`
- 验证：先新增静态回归测试确认旧标题行失败；实现后运行 `cd frontend && node --import tsx --test src/features/catalog/inventory/components/ProductManagementPage.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/inventory/vehicles` 桌面和 390px 宽度均无 `整车管理` 大标题，`品牌筛选`、`新增整车`、`整车分类排序` 保留且 console error/warn 为空；配件和电瓶页也确认无对应管理标题。
- 遗留：本轮只调整三类商品管理页，未改其它业务模块自有标题布局。

## 2026-07-02 02:01 +08:00

- 范围：AI助手查询理解层
- 做了什么：新增 `query_understanding_service`，把 AI 助手分流从固定词表改为“结构化理解 -> 业务查询”；有 Agent Key 时可调用大模型抽取 `intent/subject`，无 key 或模型失败时用商品库候选兜底；`红果PRO` 可被 `库里有多少辆红果？`、`店里有红果吗？`、`帮我看看红果有没有货` 命中；多个相近车型命中时不替用户选择，而是列候选库存并要求确认具体车型。
- 关键文件：`backend/app/modules/assistant/application/query_understanding_service.py`、`backend/app/modules/assistant/application/query_service.py`、`backend/app/modules/assistant/application/inventory_query_agent_service.py`、`backend/tests/modules/assistant/test_readonly_assistant.py`
- 验证：先新增 `库里有多少辆红果？` 唯一候选、多候选、`店里有红果吗？` 和 `帮我看看红果有没有货` 测试并确认失败；实现后运行 `backend/.venv/bin/python -m pytest backend/tests/modules/assistant -q`，8 passed。
- 联调：本地测试环境配置 DashScope Agent Key 后，默认 `qwen-plus-latest` 返回 `Model.AccessDenied`；改用 `/models` 可见且可调用的 `qwen3.7-plus`，HTTP 调用 `/api/v1/assistant/messages` 验证 `店里有红果吗？`、`帮我看看红果有没有货` 走 `source=model` 并返回 `红果PRO 当前库存 3 辆`，`红果多少钱？` 被分流为 `product_query`。
- 遗留：本轮仍保持只读查询，不恢复写入型 Agent；测试 key 已写入本地 `.env` 和本地 admin/test 公司设置，不进入 git。

## 2026-07-02 02:22 +08:00

- 范围：AI助手库存车架号查询规划
- 做了什么：新增实施计划，规划支持车型全部可销售车架号、指定颜色车架号、指定颜色库存数量；方案要求查询理解层抽取 `subject/color/inventory_query_kind`，库存和车架号仍只从数据库读取，多候选车型要求用户确认。
- 关键文件：`docs/superpowers/plans/2026-07-02-ai-inventory-frame-number-query.md`
- 验证：运行 `git diff --check -- docs/superpowers/plans/2026-07-02-ai-inventory-frame-number-query.md docs/AI_LOG.md`。
- 遗留：本轮只做实施规划，尚未执行代码实现；计划默认只输出 `in_stock` 的在库可销售车架号。

## 2026-07-02 01:13 +08:00

- 范围：后台左侧导航库存二级菜单选中态
- 做了什么：将侧边栏子菜单 active 判断改为当前组内最长路径匹配，避免 `/stock/warehouses` 同时点亮 `/stock` 的“库存查看”和“存货仓库”。
- 关键文件：`frontend/src/shared/layout/Sidebar.tsx`、`frontend/src/shared/layout/sidebarActivePath.ts`、`frontend/src/shared/layout/sidebarActivePath.test.ts`
- 验证：先新增路径匹配测试确认缺少规则；实现后运行 `cd frontend && node --import tsx --test src/shared/layout/AppShell.test.ts src/shared/layout/sidebarActivePath.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/stock/warehouses` 点击左侧“库存”后，可见弹层中“库存查看”非 active、“存货仓库” active，console error/warn 为空。
- 遗留：`cd frontend && npm run test` 仍有 1 个既有失败：`features/admin/pages/AuditLogsPage.tsx` 命中 `text-4xl tracking-tight` 大标题规则，和本轮侧边栏改动无关；lint 仍有 2 个既有 unused warning。

## 2026-07-02 01:14 +08:00

- 范围：首页快捷入口和车型文案
- 做了什么：经营总览首页旧 KPI 卡片区替换为四个方正快捷入口：`新建车型`、`销售出库`、`采购入库`、`库存查看`；`新建车型` 跳转到车型页并通过 `?action=new` 自动打开新建抽屉；商品导航、面包屑、页签、商品类型展示和筛选文案从可见的 `整车` 调整为 `车型`，内部 `product_type="整车"` 枚举不变。
- 关键文件：`frontend/src/features/reporting/pages/DashboardPage.tsx`、`frontend/src/features/catalog/inventory/components/ProductManagementPage.tsx`、`frontend/src/features/catalog/inventory/types/vehicle.ts`、`frontend/src/shared/layout/navigationConfig.ts`
- 验证：运行 `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts src/features/catalog/inventory/components/ProductManagementPage.test.ts src/shared/layout/AppShell.test.ts` 通过 11 项；`cd frontend && npm run lint` 通过；浏览器验证 `http://localhost:3100/dashboard` 显示四个快捷入口，点击 `新建车型` 进入 `/inventory/vehicles` 并自动打开新建抽屉，抽屉商品类型显示 `车型` 且 console error/warn 为空。
- 遗留：全量 `cd frontend && npm run test` 仍有一个未触碰失败：`features/admin/pages/AuditLogsPage.tsx` 命中 `compactBusinessPages.test.ts` 的 `text-4xl tracking-tight` 旧断言；移动宽度浏览器复查两次因浏览器会话超时未完成，已恢复默认视口。

## 2026-07-02 01:32 +08:00

- 范围：首页单屏化
- 做了什么：将经营总览从长报表页收成首屏工作台；移除趋势图、三栏长列表和最近业务单据表；压缩标题、经营净额、指标卡、快捷入口和提醒卡的字号、高度、间距，并用 `h-full overflow-hidden` 固定为单屏布局。
- 关键文件：`frontend/src/features/reporting/pages/DashboardPage.tsx`、`frontend/src/features/reporting/pages/DashboardPage.test.ts`
- 验证：运行 `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npm run lint -- src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts`、`git diff --check -- frontend/src/features/reporting/pages/DashboardPage.tsx frontend/src/features/reporting/pages/DashboardPage.test.ts docs/AI_LOG.md`，均通过。
- 遗留：浏览器访问 `http://localhost:3100/dashboard` 被当前会话登录态重定向到 `/login`，未在真实登录态下复验截图；本轮没有代填账号密码。

## 2026-07-02 01:16 +08:00

- 范围：后台业务页大标题收紧
- 做了什么：移除库存、往来对象、资金账户、经营收支、品牌、颜色、仓库、员工、审计、验车、车辆状态、采购/销售单据、利润、设置和个人资料等后台业务页的独立大标题行；将新增、导出、保存、重置等操作保留并下沉到首个业务卡片或筛选区。
- 关键文件：`frontend/src/shared/layout/compactBusinessPages.test.ts`、`frontend/src/features/finance/pages/FinancePage.tsx`、`frontend/src/features/catalog/brands/pages/BrandsPage.tsx`、`frontend/src/features/vehicle-status/pages/VehicleStatusPage.tsx`、`frontend/src/features/inspection/pages/InspectionPage.tsx`
- 验证：先新增静态测试确认旧大标题失败；实现后运行 `cd frontend && node --import tsx --test src/shared/layout/compactBusinessPages.test.ts src/features/catalog/inventory/components/ProductManagementPage.test.ts`、`cd frontend && npm run lint`、`cd frontend && npm run test`，全量前端 node 测试 85 passed；浏览器批量验证 17 个后台路由均无 28px+ 可见大标题、无框架错误覆盖层且 console error/warn 为空，并截图验证财务桌面和品牌移动布局。
- 遗留：公开官网、登录页、打印/导出 HTML、错误/无权限页和经营总览运营大屏按本轮确认范围保留自身标题。

## 2026-07-02 03:06 +08:00

- 范围：公开页开通按钮文案
- 做了什么：将公开营销页和价格页的开通 CTA 可见文案从 `微信联系开通` 调整为 `开始`，价格页二维码提示同步为 `扫码开始`。
- 关键文件：`frontend/src/features/marketing/components/AppleStyleLanding.tsx`、`frontend/src/features/marketing/components/ColorBendsHero.tsx`、`frontend/src/app/(public)/pricing/page.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`
- 验证：运行 `cd frontend && node --import tsx --test 'src/app/(public)/public-routes-static.test.ts'`、`cd frontend && npm run lint -- 'src/app/(public)/public-routes-static.test.ts' 'src/app/(public)/pricing/page.tsx' src/features/marketing/components/AppleStyleLanding.tsx src/features/marketing/components/ColorBendsHero.tsx`。
- 遗留：本轮只调整公开页按钮文案，没有改动开通流程和价格展示逻辑。

## 2026-07-02 03:13 +08:00

- 范围：价格开通页二维码视觉比例
- 做了什么：收窄 `/pricing` 右侧开通卡片宽度，限制二维码最大尺寸，并同步收紧标题、价格卡和信息卡字号/间距，降低二维码区域占比。
- 关键文件：`frontend/src/app/(public)/pricing/page.tsx`
- 验证：运行 `cd frontend && node --import tsx --test 'src/app/(public)/public-routes-static.test.ts'`、`cd frontend && npm run lint -- 'src/app/(public)/pricing/page.tsx' 'src/app/(public)/public-routes-static.test.ts'`；浏览器验证桌面 `/pricing` 右侧卡片约 `390px`、二维码约 `260px`，console error/warn 为空；移动 390px 宽度下二维码约 `250px` 且无横向溢出。
- 遗留：本轮只调整视觉尺寸，没有改动二维码图片、价格状态和开通流程文案。

## 2026-07-02
- 范围：调整经营总览本日营业额旁的提示文案，后端补充 yesterday_sales_amount 与 today_sales_change_rate，前端改为显示较昨日上升/下降百分比。
- 结果：删除“已出库销售额/草稿单不计入”的展示说明，生产构建会跟随显示新的同比昨日短提示。
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/reporting/test_dashboard.py -q`、`cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npx eslint src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts src/features/reporting/types/dashboard.ts`；应用内浏览器登录本地 `/dashboard` 验证首屏显示 `较昨日上升 103.8%`，旧提示文案不存在，console error/warn 为空。
- 遗留：应用内浏览器 viewport 切换到 390px 手机宽度时连续超时，未完成移动截图复核；桌面首屏已验证。

## 2026-07-02
- 范围：经营总览下方提醒卡片区
- 结果：删除 `今日待处理`、`库存风险排行`、`经营提醒` 三张卡片及对应 loading 骨架，保留营业额、快捷入口、销量图和最近业务单据。
- 验证：先新增 `dashboard removes the lower reminder card row` 静态回归测试并确认失败；实现后运行 `cd frontend && node --import tsx --test src/features/reporting/pages/DashboardPage.test.ts`、`cd frontend && npx eslint src/features/reporting/pages/DashboardPage.tsx src/features/reporting/pages/DashboardPage.test.ts`，均通过。
- 遗留：尚待浏览器复核实际 `/dashboard` 页面滚动顺序和首屏截图。

## 2026-07-02 04:17 +08:00

- 范围：AI助手默认欢迎文案
- 做了什么：删除助手空状态的说明段落、快捷问题和顶部能力副标题；默认欢迎语改为登录账号显示名加时间问候，并补充 `早上好` 时间段；后续将裸文字空状态美化为带头像标识、浅底边框和柔和阴影的小欢迎面板。
- 关键文件：`frontend/src/features/assistant/components/AssistantPanel.tsx`、`frontend/src/features/assistant/lib/greeting.ts`
- 验证：先新增助手面板和问候测试确认旧实现失败；实现后运行 `cd frontend && node --import tsx --test src/features/assistant/lib/greeting.test.ts src/features/assistant/components/AssistantPanel.test.ts`、`cd frontend && npm run lint`；浏览器验证 `http://localhost:3100/assistant` 和车辆状态页右侧抽屉均显示美化后的 `王竣谦，早上好` 欢迎面板，旧说明文案和快捷问题不存在，输入前发送按钮禁用且 console error/warn 为空。
- 遗留：本轮只调整助手默认欢迎区，没有改动后端查询能力。

## 2026-07-05 21:07 +08:00

- 范围：移动客户端第一版完整方案设计和基础工程计划
- 做了什么：新增完整移动客户端设计规格，明确 Capacitor Android App 壳、Next.js 手机端专用页面、现有 FastAPI 后端复用、移动端信息架构、功能范围、验收标准和实施顺序；新增第一阶段基础工程实施计划，拆出 App 壳、`/mobile-app` 入口、移动端导航和首页骨架。
- 关键文件：`docs/superpowers/specs/2026-07-05-mobile-app-full-client-design.md`、`docs/superpowers/plans/2026-07-05-mobile-app-foundation.md`
- 验证：运行规格/计划占位词扫描和 `git diff --check -- docs/superpowers/plans/2026-07-05-mobile-app-foundation.md docs/superpowers/specs/2026-07-05-mobile-app-full-client-design.md docs/AI_LOG.md`。
- 遗留：尚未实现 App 壳和移动端页面；下一步按基础工程计划执行代码改动。

## 2026-07-05 21:15 +08:00

- 范围：移动客户端基础工程第一阶段
- 做了什么：新增 Capacitor Android App 壳配置和 `/mobile-app` 手机端专用入口，建立底部五栏导航、权限过滤模块清单、首页骨架、业务模块抽屉和静态测试，避免直接复用电脑端侧边栏缩小版。
- 关键文件：`mobile-shell/capacitor.config.ts`、`frontend/src/app/mobile-app/page.tsx`、`frontend/src/features/mobile-app/lib/navigation.ts`、`frontend/src/features/mobile-app/components/MobileAppShell.tsx`
- 验证：运行 `cd mobile-shell && npm install && npm run cap -- --version` 显示 Capacitor `7.6.7`；运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/features/mobile-app/lib/navigation.test.ts`、`cd frontend && npx eslint src/app/mobile-app src/features/mobile-app`、`cd frontend && npm run lint`、`cd frontend && npm run test`，前端 node 测试 108 passed；浏览器访问 `http://localhost:3100/mobile-app` 会跳转 `/login?next=/mobile-app`，无 Next 错误页，控制台只有 React DevTools info。
- 遗留：本阶段只完成 App 壳和移动端基础框架；商品、库存、采购、销售、财务等业务模块仍需按后续计划接入。

## 2026-07-05 21:30 +08:00

- 范围：移动客户端商品、库存和车架号查询第二阶段
- 做了什么：新增 `/mobile-app/catalog`、`/mobile-app/inventory/stock`、`/mobile-app/search` 三个手机端页面，使用筛选条、搜索框、移动卡片和底部详情抽屉呈现商品档案、整车库存和现场查询；补充只读车架号查询 API，按车架号返回单车台账、仓库、入库单、状态、验车/上牌信息；移动详情按 `cost.view` 控制成本价；移动登录跳转保留子路由和查询参数。
- 关键文件：`frontend/src/features/mobile-app/pages/MobileCatalogPage.tsx`、`frontend/src/features/mobile-app/pages/MobileStockPage.tsx`、`frontend/src/features/mobile-app/pages/MobileSearchPage.tsx`、`backend/app/modules/catalog/api/vehicles.py`、`backend/app/modules/catalog/application/vehicle_service.py`
- 验证：运行 `cd backend && .venv/bin/python -m pytest tests/modules/catalog/test_vehicles.py -q`，15 passed；运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，9 passed；运行 `cd frontend && npm run test`，111 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/catalog`、`/mobile-app/inventory/stock`、`/mobile-app/search?scope=frame` 未登录跳转登录页并保留 `next`。
- 遗留：本阶段仍是商品/库存只读与详情查询，移动端采购入库、销售出库、财务和报表写入流程还未接入。

## 2026-07-05 21:40 +08:00

- 范围：移动客户端采购入库接入
- 做了什么：新增 `/mobile-app/purchase/stock-in` 路由，复用现有 `MobileStockInPage` 的拍照识别、车型建档、车架号录入和提交审核流程；移动 App 壳对该路径启用全屏业务模式，避免通用 header/bottom nav 与入库页自身操作栏重叠；新增接入计划和静态测试。
- 关键文件：`frontend/src/app/mobile-app/purchase/stock-in/page.tsx`、`frontend/src/app/mobile-app/purchase-stock-in-static.test.ts`、`frontend/src/features/mobile-app/components/MobileAppShell.tsx`、`docs/superpowers/plans/2026-07-05-mobile-purchase-stock-in.md`
- 验证：运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/features/mobile-app/lib/navigation.test.ts src/features/mobile/stock-in/pages/MobileStockInPage.test.ts`，15 passed；运行 `cd frontend && npm run test`，113 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/purchase/stock-in` 未登录跳转 `/login?next=%2Fmobile-app%2Fpurchase%2Fstock-in`。
- 遗留：本阶段只完成采购入库进入新 App 壳；销售出库、采购/销售退换、财务和报表移动页仍待接入。

## 2026-07-05 21:52 +08:00

- 范围：移动客户端销售出库第一阶段
- 做了什么：新增 `/mobile-app/sales/stock-out` 手机端销售出库页，提供销售统计、近期出库单、客户优先选择、仓库/账户/车型/颜色/车架号选择、售价/实收录入、代办/自办上牌方式和真实确认出库提交；复用现有销售出库 API 和后端库存/车架号/财务校验，不复用桌面出库弹窗。
- 关键文件：`frontend/src/app/mobile-app/sales/stock-out/page.tsx`、`frontend/src/features/mobile-app/pages/MobileSalesStockOutPage.tsx`、`frontend/src/app/mobile-app/sales-stock-out-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-sales-stock-out.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/features/mobile-app/lib/navigation.test.ts src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`，21 passed；运行 `cd frontend && npm run test`，115 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/sales/stock-out` 未登录跳转 `/login?next=%2Fmobile-app%2Fsales%2Fstock-out`。
- 遗留：本阶段支持单车快速销售出库；多明细批量出库、批发出库、销售退货/换货、财务收付款完整移动页和移动报表仍待接入。

## 2026-07-05 22:05 +08:00

- 范围：移动客户端财务收支第一阶段
- 做了什么：新增 `/mobile-app/finance/records` 手机端财务页，提供本月收入/支出/净额/未结清统计、快速新增收款/付款记录、收支类型和结清状态筛选、搜索及近期记录卡片；使用财务 API 的权限 gated query，避免无财务权限时提前请求；不复用桌面财务大表格。
- 关键文件：`frontend/src/app/mobile-app/finance/records/page.tsx`、`frontend/src/features/mobile-app/pages/MobileFinanceRecordsPage.tsx`、`frontend/src/app/mobile-app/finance-records-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-finance-records.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，15 passed；运行 `cd frontend && npm run test`，117 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/finance/records` 未登录跳转 `/login?next=%2Fmobile-app%2Ffinance%2Frecords`。
- 遗留：本阶段只覆盖独立收支记录；关联单据结算、付款登记弹层、附件上传、对账单、账龄报表和资金账户移动页仍待接入。

## 2026-07-05 22:18 +08:00

- 范围：移动客户端经营报表第一阶段
- 做了什么：新增 `/mobile-app/reports` 手机端报表页，按手机场景重组经营总览、销量趋势、待办提醒、库存风险、最近单据、本月利润和最近利润明细；复用 dashboard/profit 读接口，新增利润 hook 的可选 enabled 参数，确保未授权账号不提前请求利润接口；不复用桌面图表和横向利润表格。
- 关键文件：`frontend/src/app/mobile-app/reports/page.tsx`、`frontend/src/features/mobile-app/pages/MobileReportsPage.tsx`、`frontend/src/features/reporting/hooks/useProfit.ts`、`frontend/src/app/mobile-app/reports-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-reports.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/reports-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，17 passed；运行 `cd frontend && npm run test`，119 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/reports` 未登录跳转 `/login?next=%2Fmobile-app%2Freports`，控制台 error 仅为未登录态 auth/me、refresh、logout 的 401/400。
- 遗留：本阶段只覆盖只读经营看板和利润快照；导出、打印、完整利润分页表、按自定义日期筛选和更细的移动 BI 图表仍待后续接入。

## 2026-07-05 22:32 +08:00

- 范围：移动客户端往来对象第一阶段
- 做了什么：新增 `/mobile-app/counterparties` 手机端往来对象页，提供客户/供应商/经销商/检测相关对象的统计、搜索、角色/状态筛选、卡片列表、拨号/复制电话、新增和编辑表单；复用 partners API 和现有 mutation hooks，给 `useCounterparties` 增加可选 enabled 参数，避免无权限时提前请求；不复用桌面大表格和弹窗。
- 关键文件：`frontend/src/app/mobile-app/counterparties/page.tsx`、`frontend/src/features/mobile-app/pages/MobileCounterpartiesPage.tsx`、`frontend/src/features/partners/hooks/useCounterparties.ts`、`frontend/src/app/mobile-app/counterparties-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-counterparties.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，19 passed；运行 `cd frontend && npm run test`，121 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/counterparties` 未登录跳转 `/login?next=%2Fmobile-app%2Fcounterparties`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段不含删除、附件上传、身份证图片上传、往来对账单和批量操作；后续仍需接入资金账户、验车上牌、车辆状态、设置、员工和审计等移动页。

## 2026-07-05 22:45 +08:00

- 范围：移动客户端资金账户第一阶段
- 做了什么：新增 `/mobile-app/finance/accounts` 手机端资金账户页，提供账户余额统计、账户搜索、账户卡片、最近流水、新增/编辑账户和账户调账；复用 finance account API 和现有 mutation hooks，给账户查询 hooks 增加可选 enabled 参数，避免无权限时提前请求；不复用桌面资金账户表格和弹窗。
- 关键文件：`frontend/src/app/mobile-app/finance/accounts/page.tsx`、`frontend/src/features/mobile-app/pages/MobileFinanceAccountsPage.tsx`、`frontend/src/features/finance/hooks/useAccounts.ts`、`frontend/src/app/mobile-app/finance-accounts-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-finance-accounts.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，21 passed；运行 `cd frontend && npm run test`，123 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/finance/accounts` 未登录跳转 `/login?next=%2Fmobile-app%2Ffinance%2Faccounts`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段不含账户删除、流水导出、对账核销和高级流水筛选；验车上牌、车辆状态、设置、员工和审计等移动页仍待接入。

## 2026-07-05 22:58 +08:00

- 范围：移动客户端车辆状态第一阶段
- 做了什么：新增 `/mobile-app/vehicle-status` 手机端车辆状态页，提供销售车辆状态统计、车架号/车型/客户搜索、当前流程筛选、付款/资料/验车/上牌/完成进度卡片和阻塞原因展示；复用 vehicle-status reporting API，给 `useVehicleStatus` 增加可选 enabled 参数，避免无销售权限时提前请求；不复用桌面流程表格和复杂动作抽屉。
- 关键文件：`frontend/src/app/mobile-app/vehicle-status/page.tsx`、`frontend/src/features/mobile-app/pages/MobileVehicleStatusPage.tsx`、`frontend/src/features/vehicle-status/hooks/useVehicleStatus.ts`、`frontend/src/app/mobile-app/vehicle-status-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-vehicle-status.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，23 passed；运行 `cd frontend && npm run test`，125 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/vehicle-status` 未登录跳转 `/login?next=%2Fmobile-app%2Fvehicle-status`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只读查看车辆状态；车主绑定、验车派单/回执、选号预约、车牌录入、回退动作和验车上牌独立移动页仍待接入。

## 2026-07-05 23:12 +08:00

- 范围：移动客户端验车上牌第一阶段
- 做了什么：新增 `/mobile-app/inspection` 手机端验车上牌页，提供待检车辆、验车任务、选号/上牌三类数据的手机分段入口、搜索、统计和卡片列表；复用 inspection API 和现有 hooks，给 inspection 读 hooks 增加可选 enabled 参数，避免无验车权限时提前请求；不复用桌面验车表格和派单弹窗。
- 关键文件：`frontend/src/app/mobile-app/inspection/page.tsx`、`frontend/src/features/mobile-app/pages/MobileInspectionPage.tsx`、`frontend/src/features/inspection/hooks/useInspection.ts`、`frontend/src/app/mobile-app/inspection-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-inspection.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，25 passed；运行 `cd frontend && npm run test`，127 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/inspection` 未登录跳转 `/login?next=%2Fmobile-app%2Finspection`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只读查看待检/任务/上牌数据；移动端新建验车任务、录入验车结果、选号预约、车牌录入、发放车牌和回退动作仍待接入。

## 2026-07-05 22:15 +08:00

- 范围：移动客户端采购下单第一阶段
- 做了什么：新增 `/mobile-app/purchase/orders` 手机端采购下单工作台，提供采购统计、近期采购单筛选/搜索、单品快速下单、保存草稿和确认下单；复用 purchase order API 和现有 mutation hooks，给采购下单读 hooks 增加可选 enabled 参数，避免无采购权限时提前请求；不复用桌面采购单据中心和采购下单弹窗。
- 关键文件：`frontend/src/app/mobile-app/purchase/orders/page.tsx`、`frontend/src/features/mobile-app/pages/MobilePurchaseOrdersPage.tsx`、`frontend/src/features/procurement/purchase-order/hooks/usePurchaseOrders.ts`、`frontend/src/app/mobile-app/purchase-orders-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-purchase-orders.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，27 passed；运行 `cd frontend && npm run test`，129 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/purchase/orders` 未登录跳转 `/login?next=%2Fmobile-app%2Fpurchase%2Forders`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只支持单品快速采购下单和近期采购单查看；多明细编辑、已有草稿编辑/删除、打印导出、采购入库标记、采购退货和采购换货移动页仍待接入。

## 2026-07-05 22:20 +08:00

- 范围：移动客户端采购退换第一阶段
- 做了什么：新增 `/mobile-app/purchase/after-sales` 手机端采购退换看板，提供采购退货/采购换货分段、统计指标、供应商/状态/搜索筛选和单据卡片；复用 purchase return/exchange API 和现有 hooks，给采购退换读 hooks 增加可选 enabled 参数，避免无采购权限时提前请求；不复用桌面采购单据中心和退换弹窗。
- 关键文件：`frontend/src/app/mobile-app/purchase/after-sales/page.tsx`、`frontend/src/features/mobile-app/pages/MobilePurchaseAfterSalesPage.tsx`、`frontend/src/features/procurement/purchase-return/hooks/usePurchaseReturnOrders.ts`、`frontend/src/features/procurement/purchase-exchange/hooks/usePurchaseExchangeOrders.ts`、`frontend/src/app/mobile-app/purchase-after-sales-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-purchase-after-sales.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，29 passed；运行 `cd frontend && npm run test`，131 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/purchase/after-sales` 未登录跳转 `/login?next=%2Fmobile-app%2Fpurchase%2Fafter-sales`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只读查看采购退货/换货；手机端新建/编辑/删除草稿、确认、作废、退换明细录入和打印导出仍待接入。

## 2026-07-05 22:24 +08:00

- 范围：移动客户端销售退换第一阶段
- 做了什么：新增 `/mobile-app/sales/after-sales` 手机端零售销售退换看板，提供销售退货/销售换货分段、统计指标、客户/状态/搜索筛选和单据卡片；复用 sales return/exchange API 和现有 hooks，固定 business type 为 `零售`，给销售退换读 hooks 增加可选 enabled 参数，避免无销售权限时提前请求；不复用桌面销售单据中心和退换弹窗。
- 关键文件：`frontend/src/app/mobile-app/sales/after-sales/page.tsx`、`frontend/src/features/mobile-app/pages/MobileSalesAfterSalesPage.tsx`、`frontend/src/features/sales/sales-return/hooks/useSalesReturnOrders.ts`、`frontend/src/features/sales/sales-exchange/hooks/useSalesExchangeOrders.ts`、`frontend/src/app/mobile-app/sales-after-sales-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-sales-after-sales.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/sales-after-sales-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，31 passed；运行 `cd frontend && npm run test`，133 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/sales/after-sales` 未登录跳转 `/login?next=%2Fmobile-app%2Fsales%2Fafter-sales`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只读查看零售销售退货/换货；手机端新建/编辑/删除草稿、确认、作废、退换明细录入和批发退换仍待接入。

## 2026-07-05 22:29 +08:00

- 范围：移动客户端批发业务第一阶段
- 做了什么：新增 `/mobile-app/sales/wholesale` 手机端批发看板，提供批发出库/批发退货/批发换货分段、统计指标、经销商/状态/搜索筛选和单据卡片；复用 stock-out、sales return、sales exchange API 和现有 hooks，固定 business type 为 `批发`，给 stock-out 读 hooks 增加可选 enabled 参数，避免无销售权限时提前请求；不复用桌面批发单据页和弹窗。
- 关键文件：`frontend/src/app/mobile-app/sales/wholesale/page.tsx`、`frontend/src/features/mobile-app/pages/MobileWholesalePage.tsx`、`frontend/src/features/sales/stock-out/hooks/useStockOutOrders.ts`、`frontend/src/app/mobile-app/wholesale-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-wholesale.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/sales-after-sales-static.test.ts src/app/mobile-app/wholesale-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，33 passed；运行 `cd frontend && npm run test`，135 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/sales/wholesale` 未登录跳转 `/login?next=%2Fmobile-app%2Fsales%2Fwholesale`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只读查看批发出库/退货/换货；手机端批发出库表单、批发退换写入、打印导出和批量操作仍待接入。

## 2026-07-05 22:32 +08:00

- 范围：移动客户端仓库管理第一阶段
- 做了什么：新增 `/mobile-app/settings/warehouses` 手机端仓库管理页，提供仓库统计、搜索、仓库卡片、新增仓库和编辑仓库表单；复用 warehouses API 和现有 hooks/mutations，按 `warehouses.manage` 权限 gating 查询；不复用桌面仓库大表格。
- 关键文件：`frontend/src/app/mobile-app/settings/warehouses/page.tsx`、`frontend/src/features/mobile-app/pages/MobileWarehousesPage.tsx`、`frontend/src/app/mobile-app/warehouses-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-warehouses.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/sales-after-sales-static.test.ts src/app/mobile-app/wholesale-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/app/mobile-app/warehouses-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，35 passed；运行 `cd frontend && npm run test`，137 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/settings/warehouses` 未登录跳转 `/login?next=%2Fmobile-app%2Fsettings%2Fwarehouses`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段不含手机端删除仓库；员工权限、审计、经营设置和 AI 助手移动页仍待接入。

## 2026-07-05 22:35 +08:00

- 范围：移动客户端员工权限第一阶段
- 做了什么：新增 `/mobile-app/settings/users` 手机端员工权限看板，提供员工统计、搜索、账号卡片、角色/状态/管理员标识、最近登录和权限摘要；复用 users API 和 `useUsers`，按 `users.manage` 权限 gating 查询；不复用桌面员工管理页。
- 关键文件：`frontend/src/app/mobile-app/settings/users/page.tsx`、`frontend/src/features/mobile-app/pages/MobileUsersPage.tsx`、`frontend/src/app/mobile-app/users-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-users.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/sales-after-sales-static.test.ts src/app/mobile-app/wholesale-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/app/mobile-app/warehouses-static.test.ts src/app/mobile-app/users-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，37 passed；运行 `cd frontend && npm run test`，139 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/settings/users` 未登录跳转 `/login?next=%2Fmobile-app%2Fsettings%2Fusers`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段只读查看员工和权限；手机端创建员工、编辑权限、停用账号和重置密码仍待接入。

## 2026-07-05 22:39 +08:00

- 范围：移动客户端操作审计第一阶段
- 做了什么：新增 `/mobile-app/settings/audit` 手机端操作审计页，提供审计统计、搜索、动作/对象筛选和审计记录卡片；复用 audit logs API 和 `useAuditLogs`，按 `audit.view` 权限 gating 查询；不复用桌面审计大表格。
- 关键文件：`frontend/src/app/mobile-app/settings/audit/page.tsx`、`frontend/src/features/mobile-app/pages/MobileAuditPage.tsx`、`frontend/src/app/mobile-app/audit-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-audit.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/sales-after-sales-static.test.ts src/app/mobile-app/wholesale-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/app/mobile-app/warehouses-static.test.ts src/app/mobile-app/users-static.test.ts src/app/mobile-app/audit-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，39 passed；运行 `cd frontend && npm run test`，141 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/settings/audit` 未登录跳转 `/login?next=%2Fmobile-app%2Fsettings%2Faudit`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：本阶段不含审计导出和高级日期范围筛选；经营设置和 AI 助手移动页仍待接入。

## 2026-07-05 22:43 +08:00

- 范围：移动客户端经营设置第一阶段
- 做了什么：新增 `/mobile-app/settings` 手机端经营设置页，提供默认库存预警、收入分类、支出分类和支付方式字典的手机表单与预览；复用 company settings API 和现有 hooks/mutation，按 `business_settings.manage` 权限 gating 查询；不复用桌面设置页。
- 关键文件：`frontend/src/app/mobile-app/settings/page.tsx`、`frontend/src/features/mobile-app/pages/MobileBusinessSettingsPage.tsx`、`frontend/src/app/mobile-app/business-settings-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-business-settings.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行 `cd frontend && node --import tsx --test src/app/mobile-app/mobile-app-static.test.ts src/app/mobile-app/catalog-inventory-static.test.ts src/app/mobile-app/purchase-orders-static.test.ts src/app/mobile-app/purchase-after-sales-static.test.ts src/app/mobile-app/purchase-stock-in-static.test.ts src/app/mobile-app/sales-stock-out-static.test.ts src/app/mobile-app/sales-after-sales-static.test.ts src/app/mobile-app/wholesale-static.test.ts src/app/mobile-app/finance-records-static.test.ts src/app/mobile-app/finance-accounts-static.test.ts src/app/mobile-app/reports-static.test.ts src/app/mobile-app/counterparties-static.test.ts src/app/mobile-app/vehicle-status-static.test.ts src/app/mobile-app/inspection-static.test.ts src/app/mobile-app/warehouses-static.test.ts src/app/mobile-app/users-static.test.ts src/app/mobile-app/audit-static.test.ts src/app/mobile-app/business-settings-static.test.ts src/features/mobile-app/lib/navigation.test.ts`，41 passed；运行 `cd frontend && npm run test`，143 passed；运行 `cd frontend && npm run lint` 和相关 `git diff --check` 均通过；Playwright 手机视口验证 `/mobile-app/settings` 未登录跳转 `/login?next=%2Fmobile-app%2Fsettings`，控制台 error 仅为未登录态 auth 请求 401/400。
- 遗留：AI 助手移动页仍待接入；经营设置更细的设置分组后续按实际业务继续拆分。

## 2026-07-05 22:47 +08:00

- 范围：移动客户端 AI 助手第一阶段
- 做了什么：新增 `/mobile-app/assistant` 手机端 AI 助手页，使用手机专用标题和容器承载真实 `AssistantPanel compact`，复用现有助手消息 API、上下文和只读查询能力；不复用桌面 `AssistantPage` 的运行回放入口和绝对定位操作。
- 关键文件：`frontend/src/app/mobile-app/assistant/page.tsx`、`frontend/src/features/mobile-app/pages/MobileAssistantPage.tsx`、`frontend/src/app/mobile-app/assistant-static.test.ts`、`docs/superpowers/plans/2026-07-05-mobile-assistant.md`
- 验证：先运行新静态测试确认路由缺失失败；实现后运行聚焦移动静态测试，43 passed；运行 `cd frontend && npm run test`，145 passed；运行 `cd frontend && npm run lint` 通过；Playwright 验证 `/mobile-app/assistant` 未登录最终跳转 `/login?next=%2Fmobile-app%2Fassistant`，控制台 error 仅为未登录态 auth 请求 401/400；相关 `git diff --check` 通过。
- 遗留：本阶段不含手机端运行回放；助手能力仍保持只读/query-first 边界。

## 2026-07-06 01:29 +08:00

- 范围：Android 内测安装包交付准备
- 做了什么：在 `mobile-shell` 下生成 Capacitor Android 原生工程 `android/`，补 `www/index.html` 占位 webDir，新增 debug 构建脚本、移动壳 README 构建说明、Android 内测安装包 runbook 和本轮执行计划；保持 App 壳加载 `/mobile-app`，未改业务规则、未改生产数据、未发布线上。
- 关键文件：`mobile-shell/android/`、`mobile-shell/www/index.html`、`mobile-shell/package.json`、`mobile-shell/README.md`、`docs/runbooks/android-internal-apk.md`、`docs/superpowers/plans/2026-07-06-android-internal-apk.md`
- 验证：`cd mobile-shell && npm run doctor && npm run sync` 通过，Capacitor 检测 Android 工程正常；`cd frontend && npm run test`，145 passed；`cd frontend && npm run lint` 通过；相关 `git diff --check` 通过。
- 阻塞：`cd mobile-shell && npm run build:android:debug` 失败于 Android SDK 路径缺失，Gradle 报 `SDK location not found`；本机未发现标准 `~/Library/Android/sdk` 和 Android Studio。还缺手机可访问的公网 IP/域名或局域网测试地址、真实测试账号和 release 签名证书。

## 2026-07-18

- 范围：桌面端与移动端汇总数字卡清理。
- 做了什么：删除品牌、仓库、库存、往来单位、采购/销售单据、财务、资金账户、利润、用户、审计、车辆状态、经营总览及对应移动页中的顶部或弹窗汇总数字卡；保留筛选、表格、表单、快捷入口和业务内容卡；同步移除仅为这些卡片发起的统计查询、废弃组件与导入。
- 关键文件：`frontend/src/features/{catalog,inventory,partners,procurement,sales,finance,reporting,admin,vehicle-status,mobile-app}/`、`frontend/src/shared/orders/` 及相关静态测试。
- 验证：全局检索未发现遗留的 `StatCard`、`StatementMetric`、`MiniMetric`、`StatusMetric` 或汇总 `Metric` 组件；`cd frontend && npm run lint`、`npm test`（145 passed）、`npx tsc --noEmit` 均通过。
- 遗留：无。

## 2026-07-18

- 范围：发布前全栈验证稳定性。
- 做了什么：固定平台 Agent 自定义公网地址测试的 DNS 返回值，避免外部 DNS 将示例域名解析为非公网地址而误触 SSRF 防护；补充本地 Codex、Playwright 和 TypeScript 构建缓存忽略规则。
- 关键文件：`backend/tests/modules/admin/test_platform.py`、`.gitignore`。
- 验证：后端全量测试 316 passed；前端 145 tests、管理端 6 tests，两个前端的 lint 与 TypeScript 检查、Android Capacitor doctor 均通过。
- 遗留：Android debug APK 仍受本机缺少 Android SDK 限制。

## 2026-07-18 14:43 +08:00

- 范围：产品品牌由“金车管”更新为“云车管”。
- 做了什么：重绘云朵与 Y 形业务流转路径组成的深炭黑/橙色矢量 Logo，生成主站、平台后台、PWA、favicon、Android 各密度图标和横竖屏启动图；同步更新前后端应用名、页面文案、元数据、移动壳名称和当前文档。为保持已安装 App 升级兼容及用户本地状态，保留 `com.jincheguan.mobile`、`jincheguan.*` 存储键和部署标识。
- 关键文件：`frontend/public/brand/yuncheguan-logo*.{svg,png}`、`frontend/src/shared/ui/ProductLogo.tsx`、`admin-frontend/src/shared/ui/ProductLogo.tsx`、`frontend/src/app/`、`mobile-shell/android/app/src/main/res/`、`frontend/scripts/generate-brand-assets.mjs`。
- 验证：主前端 lint、145 tests、production build 通过；平台后台 lint、6 tests、production build 通过；后端配置测试 24 passed；Android XML 与 Capacitor 配置校验通过；Playwright 实页检查首页和登录页均显示“云车管”且 Logo 比例正常。Android debug APK 构建仍因本机未配置 Android SDK 路径而无法执行。
- 遗留：`docs/superpowers/` 和旧 `docs/AI_LOG.md` 条目中的“金车管”为历史记录，未回写；旧的 `jincheguan-logo*` 静态文件保留但已无运行时代码引用。

## 2026-07-18 15:34 +08:00

- 范围：采购下单与采购入库支持整车、电池、配件。
- 做了什么：采购下单商品接口放开电池和配件，采购/入库契约补充商品类型和车架号追踪语义；桌面单据行增加商品类型，规格、车架号和数量按商品类型展示；打印导出改为通用商品字段。整车继续按车架号管理，电池和配件按数量入库及作废。
- 关键文件：`backend/app/modules/procurement/`、`backend/tests/modules/procurement/test_purchase_order.py`、`backend/tests/modules/procurement/test_stock_in.py`、`frontend/src/features/procurement/`、`frontend/src/features/documents/lib/document-output.ts`。
- 验证：`cd backend && .venv/bin/python -m pytest tests/modules/procurement -q` 为 53 passed；`cd frontend && npm run test` 为 150 passed；前端 TypeScript、lint 和 production build 均通过。
- 遗留：本轮不实现采购单到入库单的部分入库关联，也不改变采购下单生成应付的现有财务规则；手机拍照入库继续只处理整车。

## 2026-07-18 16:02 +08:00

- 范围：采购等单据的单列搜索选择器紧凑化。
- 做了什么：参考销售出库客户输入框的就地选择方式，共享 `PortalDropdown` 对单列数据改用贴近字段的紧凑搜索弹层；品牌、供应商、仓库、收款账户等不再打开大面积表格弹窗，多列商品选择仍保留管理表格弹窗。弹层支持视口边缘避让、上下自动换向、滚动重定位、搜索、选中、外部点击和 Esc 关闭。
- 关键文件：`frontend/src/shared/ui/PortalDropdown.tsx`、`frontend/src/shared/ui/orderWorkbenchVisual.test.ts`、`docs/DESIGN.md`。
- 验证：前端 TypeScript、全量 lint 和 `npm run test`（149 passed）通过；Playwright 实页预览确认两项品牌数据以约 288px 宽的锚点列表展示，搜索过滤、选择回填和自动收起正常。
- 遗留：无。

## 2026-07-18 16:08 +08:00

- 范围：公司超管采购入库免自审。
- 做了什么：桌面端和手机端识别公司超级管理员的入库确认权限，新建或已有草稿直接调用确认入库接口并写入库存；普通录入账号继续提交待审核，待审核单审核流保持不变；同步修正操作文案和产品规则。
- 关键文件：`frontend/src/features/procurement/stock-in/`、`frontend/src/features/mobile/stock-in/pages/MobileStockInPage.tsx`、`docs/PRODUCT_RULES.md`。
- 验证：`cd frontend && npm run test` 为 154 passed，`npx tsc --noEmit` 和 `npm run lint` 通过；`cd backend && .venv/bin/python -m pytest tests/modules/procurement/test_stock_in.py -q` 为 17 passed；相关 `git diff --check` 通过。
- 遗留：无。

## 2026-07-18 23:16 +08:00

- 范围：桌面端默认经营总览与工作页签显示逻辑。
- 做了什么：经营总览继续作为关闭最后一个业务页后的默认落点，但不再占用可见页签；仅有经营总览时整条页签栏不渲染，打开其他业务页面后才显示对应业务页签。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/workspaceTabs.ts`、`frontend/src/shared/layout/pageTabs.test.ts`、`frontend/src/shared/layout/AppShell.test.ts`。
- 验证：相关布局与页签测试 11 passed；`npx tsc --noEmit`、`npm run lint` 和 `git diff --check` 通过。
- 遗留：未改动页签视觉样式；活动页签焦点态的视觉收敛可在后续单独处理。

## 2026-07-18 23:21 +08:00

- 范围：库存查看派生状态能力清理。
- 做了什么：删除桌面端和移动端库存状态筛选、状态列/卡片、说明弹层、状态着色及对应公共类型、前端请求参数、后端公开查询参数和响应属性；普通车型列表不再关联库存汇总。低库存/缺货经营预警改走内部风险筛选继续保留，未改库存数量、预警值、报表或数据。
- 关键文件：`frontend/src/features/{inventory/stock,catalog/inventory,mobile-app}/`、`backend/app/modules/catalog/`、`backend/app/modules/assistant/application/business_query_agent_service.py`、`backend/tests/modules/catalog/test_vehicles.py`。
- 验证：前端 `npm run test` 157 passed、`npx tsc --noEmit`、`npm run lint`、`npm run build` 通过；后端 catalog 16 passed、assistant 只读查询 14 passed；相关运行时代码残留扫描和 `git diff --check` 通过。
- 遗留：无。

## 2026-07-19 00:25 +08:00

- 范围：桌面端页面层级与工作页签合并。
- 做了什么：删除应用顶部的面包屑页面层级，将可见业务页签移入原 64px 顶栏，与通知、帮助和用户操作共用一层；移除内容区第二行页签栏，活动页签改用底边和轻底色，焦点提示收进页签内部。经营总览继续作为无业务页签时的默认落点且不显示固定页签。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/PageTabs.tsx`、`frontend/src/shared/layout/AppShell.test.ts`、`docs/DESIGN.md`。
- 验证：相关布局与页签测试 11 passed，前端全量测试 157 passed；`npx tsc --noEmit`、`npm run lint` 和 `git diff --check` 通过；开发服务热更新后业务路由编译正常。
- 遗留：无。

## 2026-07-19 00:39 +08:00

- 范围：桌面端导航最终收敛为页面层级。
- 做了什么：恢复 64px 顶栏左侧的页面层级，普通业务页显示“父级 > 当前页”，经营总览显示单级标题；删除顶部工作标签、关闭按钮、标签持久化状态及对应组件和测试，不再保留“已打开页面”概念或第二行导航。
- 关键文件：`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/layout/AppShell.test.ts`、`frontend/src/shared/layout/{PageTabs.tsx,workspaceTabs.ts,pageTabs.test.ts}`、`docs/DESIGN.md`。
- 验证：相关应用外壳测试 7 passed，前端全量测试 153 passed；前端 TypeScript、lint、运行时代码残留扫描和 `git diff --check` 通过；开发服务热更新后经营总览、库存和商品等业务路由编译正常。
- 遗留：无。

## 2026-07-19 15:04 +08:00

- 范围：全端品牌 Logo 替换。
- 做了什么：使用用户提供的 1024×1024 PNG 统一替换业务前端、平台后台、favicon、PWA/Apple 图标、Android 各密度桌面图标和横竖屏启动图；同步更新方形 Logo 的组件尺寸与资源生成脚本，旧静态别名也指向新标识，避免后续重新生成时回退。
- 关键文件：`frontend/public/brand/`、`admin-frontend/public/brand/`、`frontend/src/shared/ui/ProductLogo.tsx`、`admin-frontend/src/shared/ui/ProductLogo.tsx`、`frontend/src/app/`、`admin-frontend/src/app/`、`mobile-shell/android/app/src/main/res/`、`frontend/scripts/generate-brand-assets.mjs`。
- 验证：源 PNG 与用户文件 SHA-256 一致；业务前端与平台后台 lint、production build 均通过；Playwright 实页复核两套登录页，Logo 比例正常且无拉伸；`git diff --check` 通过。
- 遗留：无。

## 2026-07-19

- 范围：应用侧栏色彩层级调整。
- 做了什么：将主导航侧栏定稿为明确的深海军蓝实底，显著降低明度并保留蓝色色相，当前项保持白底深蓝字，并同步调整普通文字、图标、悬停和分隔线的反色层级；桌面、折叠和移动侧栏共用同一组 token。路由激活态与分组浮层打开态保持分离，悬停其他主导航时仅显示半透明白色反馈，不会产生第二个白色选中态；白色桌面浮层内的当前子项仍使用深蓝底白字，保证可辨识度。
- 关键文件：`frontend/src/app/globals.css`、`frontend/src/shared/layout/Sidebar.tsx`、`frontend/src/shared/layout/AppShell.test.ts`、`docs/DESIGN.md`。
- 验证：前端 lint、应用外壳相关测试和 `git diff --check` 通过；浏览器在采购下单页实测侧栏渲染为深海军蓝 `rgb(28, 56, 110)`，当前“采购”保持白底深蓝字。
- 遗留：无。

## 2026-07-21 15:04 +08:00

- 范围：销售出库未选客户时的颜色加载。
- 做了什么：商品选择后立即按车型加载 SKU，不再依赖客户；颜色栏区分加载中、加载失败、无可出库库存和真实无颜色 SKU，失败时支持点击重试，避免把未加载数据误报为“无颜色区分”。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`。
- 验证：销售出库聚焦测试 9 passed；前端全量测试 168 passed；`npx tsc --noEmit`、`npm run lint` 和相关 `git diff --check` 通过。
- 遗留：无。

## 2026-07-21 15:11 +08:00

- 范围：全局纯图标操作按钮可见性与点击热区。
- 做了什么：将带无障碍标签且仅含图标的按钮统一为至少 36×36px 点击区和 20px 图标，覆盖销售出库客户新增、快捷创建弹窗关闭以及系统内同类新增、关闭、查看、编辑和删除入口；同步更新 UI 规范和回归测试。
- 关键文件：`frontend/src/app/globals.css`、`frontend/src/shared/ui/orderWorkbenchVisual.test.ts`、`docs/DESIGN.md`。
- 验证：前端全量测试 169 passed；`npm run lint`、`npx tsc --noEmit`、`npm run build` 和 `git diff --check` 通过；生产构建产物保留 36px 点击区与 20px 图标规则。
- 遗留：无。

## 2026-07-21 15:25 +08:00

- 范围：Next.js 开发服务与生产构建产物隔离。
- 问题：运行中的 `next dev` 与 `next build` 共用 `.next`，生产构建覆盖开发态 CSS/JS 后，页面引用资源全部 404 并退化为无样式 HTML；这是 2026-07-20 后第二次复现。
- 做了什么：业务前端和平台后台的开发产物统一改用 `.next-dev`，生产构建继续使用 `.next`；同步补齐 Git/ESLint/TypeScript 配置、回归测试、README 和专项排障手册。
- 关键文件：`frontend/next.config.mjs`、`admin-frontend/next.config.mjs`、两套 `next-build-isolation.test.ts`、`docs/runbooks/frontend-next-assets.md`。
- 验证：保持 3100 dev 运行时执行业务前端 production build，构建后页面及 8 个开发态 CSS/JS 资源仍全部为 200；业务前端 170 tests，前后台 lint、TypeScript、构建和平台后台 7 tests 均通过。
- 遗留：无；3100 业务前端开发服务已恢复并继续运行。

## 2026-07-21 15:44 +08:00

- 范围：本地开发环境登录链路修复与前后端就绪检查。
- 问题：重启业务前端后只验证了页面和静态资源，没有同步检查后端；当 `8001` 后端未运行时，登录请求经前端代理失败并显示“服务器内部错误”。
- 做了什么：以 `backend-dev` Docker 服务恢复并持续运行后端；业务前端和平台后台在 `npm run dev` 前强制检查所配置后端的 `/health`，不可用时阻止启动并给出恢复命令；Docker 开发前端产物挂载同步改为 `.next-dev`；新增本地全栈排障手册和回归测试。
- 关键文件：`frontend/scripts/check-dev-backend.mjs`、`admin-frontend/scripts/check-dev-backend.mjs`、两套 `package.json`、`docker-compose.yml`、`docs/runbooks/local-dev-stack.md`。
- 验证：`8001/health` 返回 200；`3100/api/v1/auth/me` 未登录返回预期 401；通过 `3100` 代理执行管理员登录及会话查询均返回 200；业务前端 173 tests、平台后台 10 tests，双方 lint、TypeScript、Docker Compose 配置和 `git diff --check` 均通过。
- 遗留：无；`backend-dev` 当前健康运行且配置为 `restart: unless-stopped`。

## 2026-07-21 17:25 +08:00

- 范围：已有入库记录车型的颜色追加流程。
- 问题：桌面端编辑车型时提交完整颜色列表，后端按重建 SKU 处理；车型只要存在入库记录就会被整体拦截，导致无法安全新增颜色。
- 做了什么：有入库历史时改为只追加缺少的颜色 SKU，新 SKU 初始库存为 0；原 SKU 主键、库存余额、车架号台账和历史单据关联全部保留。删除或改名旧颜色仍禁止，并返回具体旧颜色；编辑页同步说明规则。
- 关键文件：`backend/app/modules/catalog/application/vehicle_service.py`、`backend/tests/modules/catalog/test_vehicles.py`、`frontend/src/features/catalog/inventory/components/VehicleDrawer.tsx`、`docs/PRODUCT_RULES.md`。
- 验证：车型后端测试 21 passed；新增用例验证旧 SKU、库存、仓库余额和车架号关联不变，新颜色库存为 0，删除旧颜色返回 400；业务前端 173 tests、lint、TypeScript 和相关 `git diff --check` 通过。
- 遗留：无。

## 2026-07-24 07:58 +08:00

- 范围：桌面端主导航财务分组调整。
- 做了什么：将“利润”从一级主菜单移入“财务”子菜单，并把利润页的页面层级同步为“财务 > 利润”；财务分组现在对经营收支、资金账户或利润任一权限可见，保留细分页面权限过滤。
- 关键文件：`frontend/src/shared/layout/navigationConfig.ts`、`frontend/src/shared/layout/AppShell.tsx`、`frontend/src/shared/auth/permissions.ts`。
- 验证：前端全量测试 175 passed；`npx tsc --noEmit`、`npm run lint` 通过。
- 遗留：无。

## 2026-07-24 10:07 +08:00

- 范围：桌面端销售出库上牌交互收敛。
- 做了什么：将明细行“代办 / 自办”按钮改为单一“上牌”复选框，勾选记录门店代办、未勾选记录客户自办；取消按商品行自动展开车主资料，改为订单级上牌数量与资料状态提示，并通过单个右侧抽屉维护本单所有上牌车辆共用的客户资料。
- 关键文件：`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.tsx`、`frontend/src/features/sales/stock-out/components/StockOutOrderDialog.test.ts`、`frontend/src/app/globals.css`。
- 验证：销售出库聚焦测试 9 passed，前端全量测试 175 passed；`npx tsc --noEmit`、`npm run lint`、路由开发编译和相关 `git diff --check` 通过。
- 遗留：应用内浏览器在本轮前端服务启动前进入了错误页，后续受导航安全策略限制未完成实页截图复核；实现已通过类型、lint、测试和开发路由编译验证。

## 2026-07-26

- 范围：Android 移动端首批试用持续完善计划与基线审计。
- 做了什么：基于现有 `/mobile-app`、Capacitor Android 壳和历史移动端计划，以首批超级管理员试用场景检查库存车辆查询、零售出库和车辆状态三条核心流程；在 390×844 视口登录并检查首页、库存、出库和车辆状态，保存逐步截图与 UX/无障碍风险，未提交出库单或修改业务数据。
- 关键文件：`docs/superpowers/plans/2026-07-26-android-mobile-app.md`、`docs/audits/android-mobile-app-first-trial-2026-07-26/`。
- 验证：后端健康接口返回 200；移动端相关聚焦测试 13 passed；审计截图 8 张均为有效 JPEG；`git diff --check` 通过。
- 遗留：需确认“车辆状态”的业务范围、不同角色首页的高频入口、出库是否采用二次确认；Android SDK、正式 HTTPS 环境和 release 签名仍待准备。

- 范围：Android 移动端首批外部 UI 草案。
- 结果：此前生成的外部 UI 草案经用户评审未通过，已从产品需求和实施计划中移除，不作为后续设计或开发基线。
- 遗留：需在前端 PRD 确认后重新设计手机端 UI。

- 范围：Android 移动端首批试用前端产品需求文档。
- 做了什么：在不编写代码的前提下，将首批试用目标、核心场景、12 个 MVP 页面、逐页模块结构、手机优先视觉规范、加载/空/错误/成功状态和前端业务约束整理为可评审 PRD；页面范围独立来自业务需求，不采用此前未通过评审的外部 UI 草案。
- 关键文件：`docs/superpowers/specs/2026-07-26-android-mobile-app-first-trial-frontend-prd.md`、`docs/superpowers/plans/2026-07-26-android-mobile-app.md`。
- 验证：PRD 已逐项覆盖用户要求的六类内容，并与库存、销售、权限产品规则及 2026-07-26 移动端审计结论交叉核对；`git diff --check` 通过。
- 遗留：车辆状态范围、其他 ERP 入口、出库确认层级、销售差额、公司切换和车架号扫描仍需产品确认。

- 范围：Stitch Android 移动端 UI 生成上下文。
- 做了什么：基于现有代码、产品规则、前端 PRD 和移动端实页审计，整理可直接交给 Stitch 的项目背景、MVP 边界、业务真相、12 个页面、设计 token、组件、样例数据、状态矩阵、素材说明、分批提示词和验收清单；明确现有截图只用于理解业务，不复制已知移动端问题。
- 关键文件：`docs/stitch/android-mobile-app-ui-context.md`。
- 验证：与库存台账、销售出库、车辆状态、认证权限和 Android 移动端 PRD 交叉核对；Markdown 结构和仓库内引用检查通过，`git diff --check` 通过；`python3 scripts/check_docs.py` 仍被历史 `docs/AI_LOG.md` 中已记录的旧 `ebike-erp` 域名文本拦截。
- 遗留：车辆库存流转是否并入状态页、“全部功能”入口、额外确认对话框、公司切换、扫码和欠款规则仍需产品确认，文档已采用最小 MVP 默认值并标记。

- 范围：Android 移动端产品定位与权限设计修正。
- 做了什么：明确产品是面向超级管理员、店长、销售、财务和仓管的通用 Android 移动端，老板仅作为公司超级管理员首批试用；将 Stitch 文档改名并扩充为 16 个页面，补齐权限化底部导航、业务中心、角色预设、15 个权限码、报表字段差异、员工账号与逐项授权、深链无权限和多角色生成提示词；同步修正首批试用 PRD 与实施计划中的单角色专属定位。
- 关键文件：`docs/stitch/android-mobile-app-ui-context.md`、`docs/superpowers/specs/2026-07-26-android-mobile-app-first-trial-frontend-prd.md`、`docs/superpowers/plans/2026-07-26-android-mobile-app.md`。
- 验证：已对照 `permissions.ts` 与移动端 `navigation.ts` 核对 5 个角色预设、15 个权限码及导航/模块映射；Stitch 文档包含 16 个主页面和 7 组提示词，Markdown 表格、仓库引用、空白检查与 `git diff --check` 均通过。`python3 scripts/check_docs.py` 仍仅被历史 `docs/AI_LOG.md` 中已记录的旧 `ebike-erp` 文本拦截。
- 遗留：车辆状态是否合并库存流转、额外确认对话框、公司切换、扫码和欠款规则仍待产品确认。

- 范围：Stitch 核心文档改为可直接上传的设计任务书。
- 做了什么：删除面向上传者的使用教程、复制提示词、图片上传建议、本地文件路径和仓库来源说明；将开头、生成批次、交付物、验收项和指令优先级全部改为直接下达给 Stitch 的设计指令，并保留 16 个页面、7 个生成批次、5 类角色和 15 个权限码。
- 关键文件：`docs/stitch/android-mobile-app-ui-context.md`。
- 验证：标题编号连续；未发现教程性措辞、本地路径或外部链接；16 个页面、7 个生成批次、15 个权限码均完整；Markdown 表格、代码围栏和空白检查通过。
- 遗留：无。

## 2026-07-30

- 范围：Stitch Android 移动端 UI 功能一致性与页面完整性校准。
- 做了什么：审查现有 15 个画面，确认缺少车辆状态列表且存在汽车品牌、燃油车业务、虚构权限项和导航层级错误；在 Stitch 中补齐 16 个主页面与 16 个加载/空/错误/成功/权限状态页面，并继续生成 P05–P12 业务内容终版、P13–P16 权限内容终版及精确权限码终版。
- 关键校准：统一使用电动车门店业务样例；销售出库采用客户、选车、收款与上牌、确认、成功五步链路；员工授权仅允许现有 5 类角色和 15 个权限码；补充无权限、审批、失败、空状态及不同角色差异。
- 验证：Stitch 画布中 P01–P16、S01–S16 均已生成；P16 精确权限终版逐项核对为 15 个权限码，无虚构权限项；导航终检已要求顶层页无返回键、内页使用返回键、全局移除汉堡菜单。
- 关键文件：`docs/audits/stitch-mobile-ui-2026-07-30/`。
- 遗留：Stitch 保留了最早一批旧画面作为生成历史，验收与后续导出应以带“内容终版”“权限内容终版”“权限码精确终版”标记的页面为准。

## 2026-07-31

- 范围：云车管 Android 第一版 UI、权限、原生壳、签名与交付。
- 做了什么：以 Stitch P01–P16/S01–S16 终版为视觉基线重做手机登录、首页、业务中心、库存与车型详情、五步销售出库、车辆状态、报表、我的和员工角色权限；底部导航与业务入口按现有权限过滤，业务数据继续使用真实后端。完善 Capacitor Android 壳、品牌图标和启动图、Android 返回键、网络状态、相机可选硬件、正式服务连接失败页、release 安全配置与独立签名，并生成桌面安装交付包。
- 关键文件：`frontend/src/features/mobile-app/`、`frontend/src/app/mobile-app/`、`frontend/src/app/(public)/login/page.tsx`、`mobile-shell/`、`.gitignore`、`design-qa.md`、`docs/android-app-v1.0.0-handoff.md`、`docs/audits/android-app-qa-2026-07-31/`、`scripts/check_docs.py`。
- 验证：前端 ESLint、176 项测试与 production build 通过；Android Gradle `test lint` 与签名 release build 通过；APK v1/v2/v3/v4 签名、包名、版本、SDK、权限和 release 配置核验通过；API 35 arm64 模拟器完成安装、冷启动、真实本地后端登录、库存与详情、销售出库入口、员工分权和 Android 返回键验证；文档检查与设计 QA 最终通过。
- 遗留：APK 指向正式 `https://comebike-erp.com/mobile-app`；本次未替用户执行生产分支发布，正式环境展示本轮新 UI 仍取决于现有 main → CI → 生产发布流程。模拟器所在网络直连正式 443 端口被拒绝，发布包已验证会进入内置重试页；电脑侧正式地址返回 200，仍建议在一台实体华为手机上完成最终网络、相机和安装权限复核。

## 2026-08-01

- 范围：官网 Android APK 下载页与安装失败自助排查。
- 做了什么：新增公开 `/download` 页面、正式域名二维码、华为安装步骤、旧签名冲突/解析失败/外部来源权限说明和文件签名摘要；新增稳定下载接口 `/downloads/android/latest`，以附件方式分发 v1.0.0 正式签名 APK；官网导航增加“下载 App”入口。
- 关键文件：`frontend/src/app/(public)/download/page.tsx`、`frontend/src/app/downloads/android/latest/route.ts`、`frontend/src/features/downloads/androidRelease.ts`、`frontend/public/downloads/`、`design-qa.md`、`docs/audits/download-page-2026-08-01/`。
- 验证：前端 ESLint、TypeScript、178 项测试和 production build 通过；桌面与 `390×844` 手机视口实际点击均触发浏览器下载事件；接口返回正确 APK MIME、附件文件名和 `5,754,400` 字节，下载文件 SHA-256 与 release APK 一致；下载页控制台无 error，设计 QA 通过。
- 遗留：本轮未执行生产环境发布；正式二维码与 `https://comebike-erp.com/download` 的可用性取决于现有发布流程将本次前端改动和 APK 一并上线。

## 2026-08-02 18:04 +08:00

- 范围：官网手机 App 下载页的 Stitch 风格重构与多端入口预留。
- 做了什么：在独立 Stitch 项目生成桌面/移动设计稿，按参考图重做纯色品牌首屏、Android 下载主动作、版本信息条和六端平台矩阵；iOS、HarmonyOS、Windows、macOS 以不可点击状态预留，Web 管理端保持可登录。
- 数据与行为：继续使用现有正式 APK、二维码、版本、哈希和稳定下载接口；保留华为安装步骤、常见失败排查和发布文件校验。
- 关键文件：`frontend/src/app/(public)/download/page.tsx`、`frontend/src/app/(public)/public-routes-static.test.ts`、`design-qa.md`、`docs/audits/download-page-2026-08-02/`。
- 验证：TypeScript、ESLint、178 项前端测试、production build 和目标文件空白检查通过；桌面 `1440×900`、手机 `390×844` 复验无横向溢出或控制台错误，APK 下载接口与 SHA-256 核验通过。
- 遗留：未执行生产环境发布；其他客户端入口仅作为发布计划占位，后续需在实际安装包或商店地址确认后启用。

## 2026-08-03 09:00 +08:00

- 范围：本机不可再生项目状态的 GitHub 恢复快照。
- 做了什么：在用户明确不保留外部备份的前提下，将本地环境配置、Android release keystore 与钥匙串密码、现有及最新 PostgreSQL 逻辑备份、本地 MinIO 数据、Vercel 关联信息和 Android 本机配置收敛为单一恢复归档；排除依赖目录与构建缓存。
- 关键文件：`recovery/jincheguan-local-recovery-2026-08-03.tar.gz`、`recovery/jincheguan-local-recovery-2026-08-03.tar.gz.sha256`、`docs/runbooks/github-recovery-snapshot.md`。
- 验证：最新 PostgreSQL 备份生成成功；归档可完整读取且包含 15 个预期成员；归档 SHA-256、嵌套 MinIO 快照、JKS 与钥匙串密码配对将于提交前复核。
- 遗留：归档内凭据与业务数据没有额外加密，仓库必须保持 Private 并限制协作者权限。
