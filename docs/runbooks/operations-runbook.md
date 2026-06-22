# 生产运维手册

## 必配环境变量

- `ENVIRONMENT=production`
- `SECRET_KEY`：生产环境必须替换为至少 32 位强随机值
- `INITIAL_ADMIN_USERNAME` / `INITIAL_ADMIN_PASSWORD`：生产首次管理员，必须和本地 `admin/admin123` 不同
- `PLATFORM_ADMIN_USER_IDS`：平台开户管理员 ID 列表，生产必须配置
- `PUBLIC_REGISTRATION_ENABLED=false`：公开自助注册已下线
- `AUTH_PROVIDER=supabase` / `AUTH_LOCAL_FALLBACK_ENABLED=false`
- `AUTH_COOKIE_SECURE=true`
- `CORS_ORIGINS`：生产环境不要保留 `localhost/127.0.0.1`
- `SENTRY_DSN`：启用异常上报时配置
- `SQL_SLOW_QUERY_THRESHOLD_MS`：慢查询阈值，默认 `200`
- `API_SLOW_REQUEST_THRESHOLD_MS`：API 请求耗时日志阈值，默认 `500`

后端启动时会做基础校验：

- 生产环境下如果还在用默认 `SECRET_KEY` 会直接启动失败
- 生产环境下如果 `AUTH_COOKIE_SECURE=false` 会直接启动失败
- 生产环境下如果 `CORS_ORIGINS` 还含有 `localhost` 会直接启动失败
- 生产环境下如果 `PUBLIC_REGISTRATION_ENABLED=true` 或缺少 `PLATFORM_ADMIN_USER_IDS` 会直接启动失败
- 生产迁移如果发现默认管理员仍是本地密码 `admin123`，会要求配置生产专用 `INITIAL_ADMIN_USERNAME` / `INITIAL_ADMIN_PASSWORD` 后再继续

## 本地运行模式

日常开发默认使用半 Docker：

```bash
docker compose up -d
```

这只启动 PostgreSQL、Redis、本地 MinIO。前端和后端在本机跑。MinIO 只用于本地模拟对象存储，阿里云部署使用 OSS。

上线前自测或演示时使用全 Docker：

```bash
docker compose --profile full up -d --build
```

这会同时启动前端、后端、PostgreSQL、Redis、本地 MinIO。这个模式用于本机自测或演示，不是当前阿里云 OSS 生产形态。

## 密码恢复

当前阶段不依赖邮箱或短信找回密码，避免为了 1-2 个月试用额外购买验证服务。密码恢复走人工重置：

- 员工忘记密码：本公司超级管理员在「后台管理 → 系统用户」重置。
- 客户公司唯一超级管理员忘记密码：平台管理员在客户公司管理里重置该公司管理员密码。
- 平台管理员自己忘记密码：有服务器和数据库权限的人执行脚本重置。

服务器脚本示例：

```bash
backend/.venv/bin/python scripts/reset_user_password.py --username admin
```

也可以按手机号或用户 ID 定位：

```bash
backend/.venv/bin/python scripts/reset_user_password.py --phone 13800000000
backend/.venv/bin/python scripts/reset_user_password.py --user-id 4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100
```

脚本会要求输入两次新密码，并复用系统的密码强度规则。生产 `AUTH_PROVIDER=supabase` 时，必须保证 `.env` 里 Supabase service role 配置可用。

## 慢查询日志

后端已经在 SQLAlchemy 引擎层打开慢查询日志，并在 FastAPI 中记录超过阈值的 API 请求耗时。

- 超过 `SQL_SLOW_QUERY_THRESHOLD_MS` 的 SQL 会打印 `slow_query`
- 日志包含执行耗时、阈值、`rowcount`、是否批量执行、归一化后的 SQL 语句
- 默认只记 SQL 模板，不展开参数，避免把敏感值直接打到日志里
- 超过 `API_SLOW_REQUEST_THRESHOLD_MS` 的接口会打印 `api_request`，包含方法、路径、状态码和耗时

建议：

- 开发环境：`200-500ms`
- 生产环境：先用 `200ms`，再根据噪音调到 `300-500ms`

## 错误告警

项目已接入可选 Sentry 初始化逻辑。

- 只要安装依赖并配置 `SENTRY_DSN`，FastAPI 和 SQLAlchemy 异常就会自动上报
- `SENTRY_TRACES_SAMPLE_RATE` 默认 `0.0`
- 如果只是先接错误告警，保持 `0.0` 即可；需要性能追踪时再逐步调高

## PostgreSQL 备份

### 备份

```bash
./scripts/backup_postgres.sh
```

行为：

- 从 `docker compose` 里的 `db` 服务执行 `pg_dump`
- 默认导出到 `./backups/`
- 文件名格式：`postgres-YYYYMMDD-HHMMSS.sql.gz`
- 同时生成 `.sha256` 校验文件和 `.meta` 元数据文件
- 生成后会执行 `gzip -t` 和最小文件大小检查，避免留下明显损坏的备份
- 会按 `BACKUP_RETENTION_DAYS` 自动清理旧备份

### 验证

```bash
./scripts/verify_postgres_backup.sh ./backups/postgres-20260415-210000.sql.gz
```

不传文件时会验证最新一份 PostgreSQL 备份。验证脚本会校验 `.sha256`、检查 gzip 完整性、创建临时数据库、恢复备份、检查表数量和 `alembic_version`，最后自动删除临时数据库。

### 恢复

```bash
./scripts/restore_postgres.sh ./backups/postgres-20260415-210000.sql.gz
```

恢复脚本会：

- 校验备份文件存在
- 如果存在 `.sha256`，先校验文件哈希
- 自动执行 `gzip -t`
- 自动解压 `.gz`
- 通过 `psql` 恢复到当前 `docker compose` 里的数据库

## OSS / 文件备份

PostgreSQL 备份不包含上传图片和附件。当前阿里云部署的上传文件保存在 OSS Bucket，不再通过服务器本地 MinIO 存储。

阿里云 OSS 建议：

- Bucket 保持私有，应用通过后端签发短期访问链接
- 开启版本控制，降低误删和覆盖风险
- 配置生命周期规则，按业务需要转低频或归档
- 按需开启访问日志、告警、跨区域复制或离线备份

如果是旧的自托管 MinIO 环境，才需要运行：

```bash
./scripts/backup_minio.sh
```

行为：

- 自动定位 `minio` 服务挂载到 `/data` 的宿主机目录
- 默认导出到 `./backups/`
- 文件名格式：`minio-YYYYMMDD-HHMMSS.tar.gz`
- 会按 `BACKUP_RETENTION_DAYS` 自动清理旧备份

## 异地备份

本机备份只能防误删和小范围故障，不能防服务器整机丢失。当前阿里云部署建议把 PostgreSQL 备份同步到独立 OSS Bucket 或其他异地备份介质；旧脚本仍支持把 `./backups/` 同步到腾讯云 COS 私有桶：

```bash
./scripts/sync_backups_to_cos.sh
```

脚本会上传：

- `postgres-*.sql.gz`
- `postgres-*.sql.gz.sha256`
- `postgres-*.sql.gz.meta`
- `minio-*.tar.gz`（仅旧自托管 MinIO 环境）

脚本会在 `BACKUP_DIR` 里维护 `.cos-uploaded.sha256`，已经成功上传过且内容没变的文件会跳过，避免 COS 版本控制产生重复版本。

必配环境变量：

```env
COSCLI_CONFIG_PATH=/home/ubuntu/.cos.yaml
COS_BACKUP_BUCKET_ALIAS=jincheguan-backup
COS_BACKUP_PREFIX=jincheguan/production/backups
```

异地备份桶建议配置：

- 存储桶保持私有读写
- 使用最小权限子账号密钥，不使用主账号密钥
- 子账号只授予当前备份桶的上传、读取、列举权限
- 开启版本控制
- 设置生命周期规则，例如保留 90 天后转低频或清理

## 生产巡检

```bash
./scripts/audit_production.sh
```

巡检会检查生产环境变量、服务运行状态、端口是否只绑定本机、近 48 小时 PostgreSQL/MinIO 备份和当前用户 crontab。阿里云 OSS 部署下，文件资产的健康情况需要在 OSS 控制台或后续专用巡检里确认。

备份专项巡检：

```bash
./scripts/check_backups.sh
```

这个脚本会检查最新 PostgreSQL 备份是否存在、是否过期，并校验 PostgreSQL 备份的 `.sha256`。MinIO 检查仅适用于旧自托管环境：默认 `CHECK_MINIO_BACKUPS=auto`，在 `AUDIT_DEPLOYMENT_MODE=self-hosted` 或已存在 `minio-*.tar.gz` 时检查；阿里云 OSS 部署会输出 `minio_backup_skipped=1`。

## 推荐巡检项

- 每天检查一次最近备份文件是否生成
- 每周实际恢复一次备份到临时库
- 定期查看 `slow_query` 日志，针对高频语句补索引或改查询
- Sentry 启用后，至少配置一个告警接收渠道

## 真实 Postgres 并发验证

如果数据库是从旧版本升级上来的，先确认已经跑过：

```bash
alembic upgrade head
```

`0041` 会把历史单据号回填到 `document_sequences`，避免升级后新单号从 `001` 重新开始，撞上旧数据。

如果本地已经起了 `docker compose` 里的 PostgreSQL，可以直接运行：

```bash
POSTGRES_TEST_ADMIN_URL=postgresql+asyncpg://erp:erp_secret@localhost:5433/postgres \
PYTHONPATH=backend \
pytest -q backend/tests/shared/db/test_postgres_concurrency.py
```

这组测试会：

- 为每个测试创建独立临时数据库
- 用真实 Postgres 跑并发请求，而不是 SQLite
- 验证同一台车不会被并发重复出库
- 验证并发创建账户时单号序列不会冲突

## 压测脚本

运行一个最小可重复的出库链路压测：

```bash
python scripts/load_test_stock_out.py --base-url http://localhost:8001 --orders 50 --concurrency 10
```

脚本会：

- 登录后台
- 自动创建压测车型和收款账户
- 先入库足够库存
- 并发确认多张出库单
- 输出成功率、吞吐、平均耗时、P50/P95、最大耗时

一次本地样例输出：

```text
[load-test] summary
  orders=12
  concurrency=4
  success=12
  failed=0
  total_seconds=0.25
  throughput_ops_per_sec=47.24
  avg_ms=78.40
  p50_ms=69.12
  p95_ms=121.60
  max_ms=145.88
  remaining_stock=0
```
