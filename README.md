# ComeBike — 电动车门店经营系统

## 快速启动

### 1. 复制环境变量
```bash
cp .env.example .env
```

### 2. 启动基础服务（半 Docker）
```bash
docker compose up -d
```

默认只启动 PostgreSQL、Redis、MinIO。前端和后端在本机跑，改代码更快。

### 3. 启动后端
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8001
```

### 4. 启动前端
```bash
cd frontend
npm install
npm run dev
```

### 5. 访问
- 前端：http://localhost:3100
- 后端健康检查：http://localhost:8001/health
- 后端 OpenAPI：http://localhost:8001/api/v1/openapi.json
- PostgreSQL：localhost:5433
- Redis：localhost:6380
- MinIO 控制台：http://localhost:9003（账号/密码：minioadmin/minioadmin）

## 全 Docker 模式

上线前自测或演示时，用全 Docker：

```bash
docker compose --profile full up -d --build
```

全 Docker 会同时启动前端、后端、PostgreSQL、Redis、MinIO。
后端容器启动时会自动执行 Alembic 数据库迁移。

## 分支协作

项目已按 Gitflow 团队落地版规划分支模型：

- `main`：稳定可发布
- `develop`：日常开发集成
- `feature/*`：功能开发
- `release/*`：发版准备
- `hotfix/*`：线上热修

详细规则见：[docs/architecture/gitflow-branching.md](docs/architecture/gitflow-branching.md)

常用分支创建命令：

```bash
./scripts/gitflow-branch.sh feature stock-in-warehouse-filter
./scripts/gitflow-branch.sh release v1.4.0
./scripts/gitflow-branch.sh hotfix login-cookie-domain
```

---

## 常见问题

- 如果前端操作时提示 `Network Error`，优先看后端日志和数据库迁移状态，不要先判断成前端断网。
- 排查与修复手册见：[docs/runbooks/network-error-runbook.md](docs/runbooks/network-error-runbook.md)
- 生产运维与备份/告警配置见：[docs/runbooks/operations-runbook.md](docs/runbooks/operations-runbook.md)

## 本地开发说明

推荐日常使用半 Docker：

- Docker 跑：PostgreSQL、Redis、MinIO
- 本机跑：FastAPI 后端、Next.js 前端

### 后端
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8001
```

## 运维命令

### 手动备份 PostgreSQL
```bash
./scripts/backup_postgres.sh
```

### 恢复 PostgreSQL
```bash
./scripts/restore_postgres.sh ./backups/postgres-20260415-210000.sql.gz
```

### 前端
```bash
cd frontend
npm install
npm run dev
```

## 仓库知识系统

- Agent 入口地图：[AGENTS.md](AGENTS.md)
- 架构总览：[ARCHITECTURE.md](ARCHITECTURE.md)
- 产品规则：[docs/PRODUCT_RULES.md](docs/PRODUCT_RULES.md)
- 技术债和功能缺口：[docs/TECH_DEBT.md](docs/TECH_DEBT.md)
- 生成摘要：[docs/generated/](docs/generated/)

本地文档和边界检查：

```bash
python3 scripts/check_docs.py
python3 scripts/check_boundaries.py
python3 scripts/generate_docs.py --check
```

---

## 项目结构

```
ComeBike/
├── backend/
│   ├── app/
│   │   ├── bootstrap/       # FastAPI 应用装配与路由聚合
│   │   ├── modules/         # 按业务域划分的真实实现
│   │   └── shared/          # 配置、DB、安全、日志、存储等共享基础设施
│   ├── alembic/             # 数据库迁移
│   └── tests/               # 后端模块与共享基础设施测试
├── docs/
│   ├── DESIGN.md            # UI 设计系统
│   ├── PRODUCT_RULES.md     # 库存、采购、销售、财务产品规则
│   ├── TECH_DEBT.md         # 技术债和功能缺口
│   ├── architecture/        # 架构细节、Gitflow、模块边界
│   ├── generated/           # 脚本生成的 API / DB / 路由摘要
│   └── runbooks/            # 排障、运维、备份恢复手册
├── assets/
│   └── marketing/raw/       # 原始营销素材
└── frontend/
    └── src/
        ├── app/             # Next.js 路由与薄包装
        ├── features/        # 按业务域划分的真实前端实现，含 documents 单据工具
        └── shared/          # 认证、布局、通用 UI、共享工具
```

架构总览见：[ARCHITECTURE.md](ARCHITECTURE.md)。Agent 入口地图见：[AGENTS.md](AGENTS.md)。
