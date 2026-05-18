# 金车管阿里云 ECS 部署

这套部署用于阿里云 ECS + RDS Supabase/PostgreSQL + OSS。它不会启动本地 PostgreSQL 或 MinIO：

- `backend` 连接阿里云 RDS PostgreSQL。
- `backend` 通过 S3 兼容接口连接阿里云 OSS，并使用 `S3_ADDRESSING_STYLE=virtual`。
- `redis` 暂时运行在 ECS 本机 Docker 容器中。
- `frontend` 和 `backend` 只绑定到 `127.0.0.1`，公网流量由 Nginx 的 `80` 端口转发。
- Docker Hub 在国内 ECS 上可能超时，本部署默认使用 `public.ecr.aws/docker/library/*` 基础镜像。

首次公网 IP 测试使用 `ENVIRONMENT=staging` 和 HTTP。等域名完成阿里云接入备案、DNS、HTTPS 证书后，再切换为 `ENVIRONMENT=production`、`AUTH_COOKIE_SECURE=true` 和 HTTPS 域名。

## 服务文件

服务器目录建议使用：

```bash
/opt/jincheguan
```

关键文件：

- `/opt/jincheguan/.env`：生产环境变量，只存在服务器，不提交到 Git。
- `/opt/jincheguan/deploy/aliyun/docker-compose.yml`：ECS 上运行的服务。
- `/etc/nginx/sites-available/jincheguan`：从 `deploy/aliyun/nginx-http.conf` 复制。

## 启动

```bash
cd /opt/jincheguan
docker compose --env-file .env -f deploy/aliyun/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/aliyun/docker-compose.yml ps
curl -f http://127.0.0.1:8001/health
curl -f http://127.0.0.1:3100
```

公网验证：

```bash
curl -I http://39.106.213.161
curl -f http://39.106.213.161/health
```
