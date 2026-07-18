# AGENTS.md
这是给编码 agent 使用的简短入口地图。正文保持中文；路径、命令、代码名保持原样，方便和仓库对应。

## 使命
云车管是电动车门店经营系统，覆盖商品、库存、采购、销售、财务、文件、后台管理、审计和报表。

默认原则：
- 小步、安全地改动，优先贴合本地已有模式
- 除非任务明确要求，不改变已有可工作的行为
- 不臆造代码、测试、文档里没有的产品规则
- 业务规则放在所属模块附近，不随意扩散

## 信息优先级
当信息冲突时，按这个顺序判断：
1. 正在运行的代码和测试
2. ORM 模型、schema、API contract、service 行为
3. [README.md](README.md)
4. [docs/](docs/) 下的文档
5. 假设

如果某个业务规则在前四类来源里都看不到，就把它当成“不确定”，不要硬编码成事实。

## 地图
- 启动和本地运行：[README.md](README.md)
- 架构总览：[ARCHITECTURE.md](ARCHITECTURE.md)
- 产品规则：[docs/PRODUCT_RULES.md](docs/PRODUCT_RULES.md)
- UI 规则：[docs/DESIGN.md](docs/DESIGN.md)
- 技术债和功能缺口：[docs/TECH_DEBT.md](docs/TECH_DEBT.md)
- AI 工作日志：[docs/AI_LOG.md](docs/AI_LOG.md)
- 审计报告：[docs/audits/](docs/audits/)
- 工程图谱：[docs/diagrams/](docs/diagrams/)
- 自动生成的事实：[docs/generated/](docs/generated/)
- 排障和运维：[docs/runbooks/](docs/runbooks/)

代码入口：
- 后端应用装配：`backend/app/bootstrap/`
- 后端共享基础设施：`backend/app/shared/`
- 后端业务模块：`backend/app/modules/<domain>/`
- 后端测试：`backend/tests/`
- 前端路由：`frontend/src/app/`
- 前端业务模块：`frontend/src/features/<domain>/`
- 前端共享认证、布局、UI、工具：`frontend/src/shared/`

## 工作规则
- 改动前先看最近的相似实现。
- FastAPI route 保持薄，业务规则放到模块 service。
- 写接口 `flush` 后如需返回 ORM 数据，先 `refresh` 或重新查询，再做 `model_validate`。
- 前端 API 数据清洗放在 feature-local API module、hook 或 shared API client，不放展示组件。
- `shared/` 只放真正跨业务复用的基础设施或基础组件。
- 不要重新创建旧式全局桶目录，例如全局 `services`、`components`、`lib`、`types`。
- 改动范围收敛在本次需求和所属模块内。
- 新增或修改写接口时，补最窄的 create/update/delete API 测试。
- 完成非平凡代码、测试、文档或配置改动后，追加更新 `docs/AI_LOG.md`，记录时间、范围、结果、验证和遗留问题，保持简短。

## 高风险区域
碰到这些地方要额外验证：
- 库存数量和单车流转
- 采购、入库、采购退货、采购换货
- 销售、出库、销售退货、销售换货
- 财务记录和业务单据联动
- 登录、权限、公司作用域、数据隔离
- migration 或已有数据改写

## 验证
后端改动通常跑最窄相关测试：
```bash
cd backend
pytest backend/tests/<related_test>.py
```

前端改动通常跑：
```bash
cd frontend
npm run lint
```

全栈改动要核对后端 model/schema/service/route 和前端 API module/type/hook/页面是否一致。

## 文档规则
这个文件是地图，不是手册，保持 100 行左右。细节放到：
- 架构：`ARCHITECTURE.md` 和 `docs/architecture/`
- 产品规则：`docs/PRODUCT_RULES.md`
- 技术债和功能缺口：`docs/TECH_DEBT.md`
- AI 工作日志：`docs/AI_LOG.md`
- 审计报告：`docs/audits/`
- 工程图谱：`docs/diagrams/`
- 自动生成事实：`docs/generated/`
- UI 规则：`docs/DESIGN.md`

发现过期文档时，优先更新、合并或删除，不要继续追加历史流水账。

## 升级处理
如果任务出现下面情况，先停下来说明：
- 和高风险流程的现有行为冲突
- 需要代码、测试、文档都没有的产品规则
- 可能静默破坏或重写已有数据
- 前后端依赖互相矛盾的假设

不确定时，先实现最小安全范围，并说明缺口。
