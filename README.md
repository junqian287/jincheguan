# ComeBike — 电动车门店经营系统

## 快速启动（Docker）

当前项目的推荐启动方式是 Docker Compose：`db`、`redis`、`minio`、`backend`、`frontend` 会一起启动，后端容器启动时会自动执行 Alembic 数据库迁移。

### 1. 复制环境变量
```bash
cp .env.example .env
```

### 2. 启动所有服务
```bash
docker compose up -d --build
```

如果只是日常重启且镜像不需要重建，可以执行：

```bash
docker compose up -d
```

### 3. 访问
- 前端：http://localhost:3100
- 后端健康检查：http://localhost:8001/health
- 后端 OpenAPI：http://localhost:8001/api/v1/openapi.json
- MinIO 控制台：http://localhost:9003（账号/密码：minioadmin/minioadmin）

### 4. 常用检查

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f frontend
```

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

## 本地开发（不用 Docker）

### 后端
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# 需要本地运行 PostgreSQL / Redis / MinIO，或修改 .env 指向 Docker 容器
alembic upgrade head
uvicorn app.main:app --reload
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
│   ├── architecture/        # 架构、Gitflow、模块边界
│   ├── product/             # 产品与业务对象说明
│   ├── runbooks/            # 排障、运维、备份恢复手册
│   └── adr/                 # 架构决策记录
├── assets/
│   └── marketing/raw/       # 原始营销素材
└── frontend/
    └── src/
        ├── app/             # Next.js 路由与薄包装
        ├── features/        # 按业务域划分的真实前端实现，含 documents 单据工具
        └── shared/          # 认证、布局、通用 UI、共享工具
```

模块边界与协作约定见：[docs/architecture/module-boundaries.md](docs/architecture/module-boundaries.md)。
