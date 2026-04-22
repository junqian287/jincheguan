# ComeBike — 电动车门店经营系统

## 快速启动

### 1. 复制环境变量
```bash
cp .env.example .env
```

### 2. 启动所有服务（Docker）
```bash
docker-compose up -d
```

### 3. 执行数据库迁移
```bash
docker-compose exec backend alembic upgrade head
```

### 4. 访问
- 前端：http://localhost:3100
- 后端 API 文档：http://localhost:8000/api/v1/openapi.json（Swagger UI：/docs）
- MinIO 控制台：http://localhost:9001（账号/密码：minioadmin/minioadmin）

## 分支协作

项目已按 Gitflow 团队落地版规划分支模型：

- `main`：稳定可发布
- `develop`：日常开发集成
- `feature/*`：功能开发
- `release/*`：发版准备
- `hotfix/*`：线上热修

详细规则见：[docs/gitflow-branching.md](/Users/jinjin/code/project/ebike-erp/docs/gitflow-branching.md)

常用分支创建命令：

```bash
./scripts/gitflow-branch.sh feature stock-in-warehouse-filter
./scripts/gitflow-branch.sh release v1.4.0
./scripts/gitflow-branch.sh hotfix login-cookie-domain
```

---

## 常见问题

- 如果前端操作时提示 `Network Error`，优先看后端日志和数据库迁移状态，不要先判断成前端断网。
- 排查与修复手册见：[docs/network-error-runbook.md](/Users/qianqian/Develpoment/ERP-System/docs/network-error-runbook.md)
- 生产运维与备份/告警配置见：[docs/operations-runbook.md](/Users/qianqian/Develpoment/ERP-System/docs/operations-runbook.md)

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
ERP-System/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI 路由
│   │   ├── services/        # 业务逻辑
│   │   ├── models/          # SQLAlchemy 模型
│   │   ├── schemas/         # Pydantic Schema
│   │   └── core/            # 配置、DB、异常
│   ├── alembic/             # 数据库迁移
│   └── tests/
└── frontend/
    └── src/
        ├── app/inventory/   # 商品信息页面
        ├── components/inventory/  # 业务组件
        ├── lib/             # API client、hooks、schema
        └── types/           # TS 类型定义
```
