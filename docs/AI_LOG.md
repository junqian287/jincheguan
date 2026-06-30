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
