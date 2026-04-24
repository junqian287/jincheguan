# 本地 Docker 启动手册

当前项目用 Docker Compose 启动本地完整环境：

- `db`：PostgreSQL 16
- `redis`：Redis 7
- `minio`：S3 兼容对象存储
- `backend`：FastAPI + Alembic 自动迁移
- `frontend`：Next.js production build

## 1. 首次启动

```bash
cp .env.example .env
docker compose up -d --build
```

后端容器启动时会执行：

```bash
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

前端容器会执行：

```bash
npm run build
npm run start
```

## 2. 本地访问地址

- 前端：http://localhost:3100
- 后端健康检查：http://localhost:8001/health
- 后端 OpenAPI：http://localhost:8001/api/v1/openapi.json
- PostgreSQL：localhost:5433
- Redis：localhost:6380
- MinIO API：http://localhost:9002
- MinIO 控制台：http://localhost:9003

端口从 `.env` 读取：

```env
DB_HOST_PORT=5433
REDIS_HOST_PORT=6380
BACKEND_HOST_PORT=8001
FRONTEND_HOST_PORT=3100
MINIO_API_PORT=9002
MINIO_CONSOLE_PORT=9003
```

## 3. 日常更新代码后的启动

代码更新后重建服务：

```bash
docker compose up -d --build
```

只查看状态：

```bash
docker compose ps
```

查看日志：

```bash
docker compose logs -f backend
docker compose logs -f frontend
```

## 4. Docker Hub 超时处理

如果构建时卡在 `failed to fetch oauth token` 或拉取 Docker Hub 镜像超时，可以在 `.env` 覆盖镜像源。这台机器上已验证可访问的备用配置是：

```env
PYTHON_IMAGE=docker.m.daocloud.io/library/python:3.12-slim
NODE_IMAGE=docker.m.daocloud.io/library/node:20-alpine
POSTGRES_IMAGE=docker.m.daocloud.io/library/postgres:16-alpine
REDIS_IMAGE=docker.m.daocloud.io/library/redis:7-alpine
MINIO_IMAGE=quay.io/minio/minio:latest
NPM_REGISTRY=https://registry.npmmirror.com
```

然后重新执行：

```bash
docker compose up -d --build
```

## 5. 端口冲突处理

如果本机已有其他容器占用默认端口，只改 `.env` 即可。例如当前本机把 ComeBike 前端、Redis、MinIO 改到：

```env
REDIS_HOST_PORT=6381
FRONTEND_HOST_PORT=3101
MINIO_API_PORT=9012
MINIO_CONSOLE_PORT=9013
S3_PUBLIC_ENDPOINT_URL=http://localhost:9012
NEXT_PUBLIC_ASSET_BASE_URL=http://localhost:9012
```

`docker-compose.yml` 会根据 `FRONTEND_HOST_PORT` 自动给后端生成 `CORS_ORIGINS`。因此前端从 `3100` 改到 `3101` 时，不需要再手动修改后端 CORS 白名单。

后端内部仍然通过 Docker 网络访问 `redis:6379` 和 `minio:9000`，不受宿主机端口变化影响。

## 6. 验证

```bash
curl -fsS http://127.0.0.1:8001/health
curl -fsS http://127.0.0.1:${FRONTEND_HOST_PORT:-3100}
```

预期后端健康检查返回：

```json
{"status":"ok","environment":"development"}
```

## 7. 重置本地数据

这会删除数据库、Redis 和 MinIO 的 Docker volume，只在确认不需要本地数据时执行：

```bash
docker compose down -v
docker compose up -d --build
```
