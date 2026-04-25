# 生产运维手册

## 必配环境变量

- `ENVIRONMENT=production`
- `SECRET_KEY`：生产环境必须替换为至少 32 位强随机值
- `AUTH_COOKIE_SECURE=true`
- `CORS_ORIGINS`：生产环境不要保留 `localhost/127.0.0.1`
- `SENTRY_DSN`：启用异常上报时配置
- `SQL_SLOW_QUERY_THRESHOLD_MS`：慢查询阈值，默认 `200`

后端启动时会做基础校验：

- 生产环境下如果还在用默认 `SECRET_KEY` 会直接启动失败
- 生产环境下如果 `AUTH_COOKIE_SECURE=false` 会直接启动失败
- 生产环境下如果 `CORS_ORIGINS` 还含有 `localhost` 会直接启动失败

## 本地运行模式

日常开发默认使用半 Docker：

```bash
docker compose up -d
```

这只启动 PostgreSQL、Redis、MinIO。前端和后端在本机跑。

上线前自测或演示时使用全 Docker：

```bash
docker compose --profile full up -d --build
```

这会同时启动前端、后端、PostgreSQL、Redis、MinIO。

## 慢查询日志

后端已经在 SQLAlchemy 引擎层打开慢查询日志。

- 超过 `SQL_SLOW_QUERY_THRESHOLD_MS` 的 SQL 会打印 `slow_query`
- 日志包含执行耗时、阈值、`rowcount`、是否批量执行、归一化后的 SQL 语句
- 默认只记 SQL 模板，不展开参数，避免把敏感值直接打到日志里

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
- 会按 `BACKUP_RETENTION_DAYS` 自动清理旧备份

### 恢复

```bash
./scripts/restore_postgres.sh ./backups/postgres-20260415-210000.sql.gz
```

恢复脚本会：

- 校验备份文件存在
- 自动解压 `.gz`
- 通过 `psql` 恢复到当前 `docker compose` 里的数据库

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
