# 云车管 — 电动车门店经营系统

## 快速启动

### 1. 复制环境变量
```bash
cp .env.example .env
```

### 2. 启动基础服务（半 Docker）
```bash
docker compose up -d
```

默认只启动 PostgreSQL、Redis、本地 MinIO。前端和后端在本机跑，改代码更快。MinIO 只用于本地模拟对象存储；阿里云部署使用 OSS。

### 3. 启动后端
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8001
```

### 4. 启动业务前端
```bash
cd frontend
npm install
npm run dev
```

`npm run dev` 会先检查后端健康接口；8001 后端未启动时会停止并给出启动指引，避免出现“页面正常但登录代理返回 500”。

### 5. 可选：启动平台后台
```bash
cd admin-frontend
npm install
npm run dev
```

平台后台仅限平台管理员使用，开发时同样通过 `/api` 代理访问本机后端。

### 6. 访问
- 业务前端：http://localhost:3100
- 平台后台：http://localhost:3200
- 后端健康检查：http://localhost:8001/health
- 后端 OpenAPI：http://localhost:8001/api/v1/openapi.json
- PostgreSQL：localhost:5433
- Redis：localhost:6380
- 本地 MinIO 控制台：http://localhost:9003（账号/密码：minioadmin/minioadmin）

## Docker 开发模式

如果不想在本机安装 Python / Node 依赖，又希望改代码后立刻生效，用开发容器：

```bash
docker compose down
docker compose --profile dev up -d --build
```

这个模式会启动：

- `backend-dev`：挂载 `backend/` 本地源码，使用 `uvicorn --reload`
- `frontend-dev`：挂载 `frontend/` 本地源码，使用 `npm run dev`
- `db`、`redis`、`minio`：仍然由 Docker 管理，`minio` 仅用于本地开发对象存储

开发业务前端时访问仍然是：http://localhost:3100

这种模式下，修改前端代码后刷新页面就会看到变化，不需要重新 build 前端镜像。
如果改了 `frontend/package.json` 或 `frontend/package-lock.json`，重启前端开发容器：

```bash
docker compose restart frontend-dev
```

## 全 Docker 模式

上线前自测或演示时，用全 Docker：

```bash
docker compose --profile full up -d --build
```

全 Docker 会同时启动业务前端、后端、PostgreSQL、Redis、本地 MinIO。这个模式用于本机自测或演示；阿里云部署使用 `deploy/aliyun/`，文件上传走 OSS。
后端容器启动时会自动执行 Alembic 数据库迁移。
全 Docker 的业务前端是构建后的生产包，不挂载本地源码；日常改前端不要用这个模式。
独立平台后台不包含在根 `docker-compose.yml` 中，本地开发用 `admin-frontend/`，部署见 `deploy/admin-frontend/`。

## 上线前安全检查

上线或预发环境至少确认这些环境变量已经替换为真实值：

- `SECRET_KEY`：使用强随机串，例如 `openssl rand -hex 48`
- `PII_FERNET_KEYS`：使用 Fernet key，执行 `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` 生成
- `INITIAL_ADMIN_USERNAME`、`INITIAL_ADMIN_PASSWORD`：生产首次管理员，必须和本地 `admin/admin123` 不同
- `PLATFORM_ADMIN_USER_IDS`：平台管理员用户 ID 列表，默认初始管理员 ID 是 `4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100`
- `AUTH_PROVIDER=supabase`、`AUTH_LOCAL_FALLBACK_ENABLED=false`：生产使用 Supabase Auth，本地 `local` 只用于离线开发和 smoke
- `POSTGRES_PASSWORD`、`DATABASE_URL`、`S3_ACCESS_KEY`、`S3_SECRET_KEY`：不要使用示例默认值。阿里云部署时这些 `S3_*` 变量填写 OSS 的访问配置；本地 MinIO 仍可使用 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`
- `CORS_ORIGINS`、`AUTH_COOKIE_SECURE`、`AUTH_COOKIE_SAMESITE`、`AUTH_COOKIE_DOMAIN`：按真实 HTTPS 域名配置
- `TRUST_PROXY_HEADERS`：只有后端不对公网直连、且可信反向代理会覆盖 `X-Forwarded-For` 时才设为 `true`
- `PUBLIC_REGISTRATION_ENABLED=false`：公开自助注册已下线，客户公司由平台开户后台开通
- `ADMIN_FRONTEND_URL`：独立平台后台域名；配置后主系统旧 `/platform/*` 路由会跳转到该后台
- `EXPOSE_OPENAPI_IN_PRODUCTION`：生产默认保持 `false`

数据库迁移要在同一套 `PII_FERNET_KEYS` 环境下执行：

```bash
cd backend
alembic upgrade head
```

这样 `0056` 迁移才能把旧身份证号明文一并加密。

## 分支协作

项目长期保留开发分支和线上稳定分支：

- `develop` 是日常开发和集成分支，未发布改动先进入 `develop`。
- `main` 是线上稳定分支，只接收已验证、准备发布的改动。
- 正常发布由 `develop` 合入 `main`；`main` 的线上热修复发布后必须立即同步回 `develop`。
- 两个长期分支都禁止 force push，合并前先拉取远程最新状态并跑必要检查。

详细规则见：[docs/architecture/gitflow-branching.md](docs/architecture/gitflow-branching.md)

---

## 常见问题

- 如果前端操作时提示 `Network Error`，优先看后端日志和数据库迁移状态，不要先判断成前端断网。
- 排查与修复手册见：[docs/runbooks/network-error-runbook.md](docs/runbooks/network-error-runbook.md)
- 如果页面只剩无样式 HTML，检查 Next 静态资源是否为 404；开发与生产构建已使用不同输出目录，详见：[docs/runbooks/frontend-next-assets.md](docs/runbooks/frontend-next-assets.md)
- 如果登录页提交后提示服务器内部错误，检查 8001 和前端认证代理，详见：[docs/runbooks/local-dev-stack.md](docs/runbooks/local-dev-stack.md)
- 生产运维与备份/告警配置见：[docs/runbooks/operations-runbook.md](docs/runbooks/operations-runbook.md)

## 本地开发说明

推荐日常使用半 Docker：

- Docker 跑：PostgreSQL、Redis、本地 MinIO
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

### 本地 MinIO 图片和附件备份
```bash
./scripts/backup_minio.sh
```

阿里云部署的上传文件保存在 OSS，不使用这个 MinIO 备份脚本。生产环境应在 OSS 控制台配置私有 Bucket、版本控制、生命周期和必要的跨区域/离线备份策略。

### 生产巡检
```bash
./scripts/audit_production.sh
```

### 恢复 PostgreSQL
```bash
./scripts/restore_postgres.sh ./backups/postgres-20260415-210000.sql.gz
```

### 业务前端
```bash
cd frontend
npm install
npm run dev
```

### 平台后台
```bash
cd admin-frontend
npm install
npm run dev
```

## 仓库知识系统

- Agent 入口地图：[AGENTS.md](AGENTS.md)
- 架构总览：[ARCHITECTURE.md](ARCHITECTURE.md)
- 产品规则：[docs/PRODUCT_RULES.md](docs/PRODUCT_RULES.md)
- UI 规则：[docs/DESIGN.md](docs/DESIGN.md)
- 技术债和功能缺口：[docs/TECH_DEBT.md](docs/TECH_DEBT.md)
- AI 工作日志：[docs/AI_LOG.md](docs/AI_LOG.md)
- 生成摘要：[docs/generated/](docs/generated/)
- 审计报告：[docs/audits/](docs/audits/)
- 工程图谱：[docs/diagrams/](docs/diagrams/)
- 排障和运维：[docs/runbooks/](docs/runbooks/)
- 阿里云主系统部署：[deploy/aliyun/README.md](deploy/aliyun/README.md)
- 独立平台后台部署：[deploy/admin-frontend/](deploy/admin-frontend/)

本地文档和边界检查：

```bash
python3 scripts/check_docs.py
python3 scripts/check_boundaries.py
python3 scripts/generate_docs.py --check
```

前端核心页面冒烟检查：

```bash
cd frontend
npm run smoke
```

这个命令会先用平台管理员开通一个本地测试客户账号，再登录后访问经营总览、商品、颜色组、采购、入库、销售、财务、设置等核心页面，并检查是否出现 `Network Error`、加载失败或 500 级接口错误。

---

## 项目结构

```
jincheguan/
├── admin-frontend/
│   └── src/
│       ├── app/             # 独立平台后台路由
│       ├── components/      # 平台后台布局和基础组件
│       ├── features/        # 平台公司、审计、账号等后台功能
│       └── shared/          # 平台后台共享认证、API、工具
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
│   ├── AI_LOG.md            # AI 跨对话工作日志
│   ├── architecture/        # 架构细节、分支策略、模块边界
│   ├── audits/              # 安全、数据隔离等阶段性审计报告
│   ├── diagrams/            # Mermaid 工程图和导出图片
│   ├── generated/           # 脚本生成的 API / DB / 路由摘要
│   └── runbooks/            # 排障、运维、备份恢复手册
├── assets/
│   └── marketing/raw/       # 原始营销素材
└── frontend/
    └── src/
        ├── app/             # 业务前端 Next.js 路由与薄包装
        ├── features/        # 按业务域划分的真实前端实现，含 documents 单据工具
        └── shared/          # 认证、布局、通用 UI、共享工具
```

架构总览见：[ARCHITECTURE.md](ARCHITECTURE.md)。Agent 入口地图见：[AGENTS.md](AGENTS.md)。
