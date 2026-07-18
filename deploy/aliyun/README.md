# 云车管阿里云 ECS 部署

这套部署用于阿里云 ECS + RDS Supabase/PostgreSQL + OSS。它不会启动本地 PostgreSQL 或 MinIO：

- `backend` 连接阿里云 RDS PostgreSQL。
- `backend` 通过 S3 兼容接口连接阿里云 OSS，并使用 `S3_ADDRESSING_STYLE=virtual`。
- `redis` 暂时运行在 ECS 本机 Docker 容器中。
- `frontend` 和 `backend` 只绑定到 `127.0.0.1`，公网流量由 Nginx 的 `80/443` 端口转发。
- Docker Hub 在国内 ECS 上可能超时，本部署默认使用 `public.ecr.aws/docker/library/*` 基础镜像。

首次公网 IP 测试只能用于 `ENVIRONMENT=staging`。生产环境必须等域名完成阿里云接入备案、DNS、HTTPS 证书后，再切换为 `ENVIRONMENT=production`、`AUTH_COOKIE_SECURE=true` 和 HTTPS 域名。

## 服务文件

服务器目录建议使用：

```bash
/opt/jincheguan
```

关键文件：

- `/opt/jincheguan/.env`：生产环境变量，只存在服务器，不提交到 Git。
- `/opt/jincheguan/deploy/aliyun/docker-compose.yml`：ECS 上运行的服务。
- `/etc/nginx/sites-available/jincheguan`：由 GitHub Actions 按公网地址渲染 HTTP 或 HTTPS Nginx 配置。

## 启动

```bash
cd /opt/jincheguan
docker compose --env-file .env -f deploy/aliyun/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/aliyun/docker-compose.yml ps
curl -f http://127.0.0.1:8001/health
curl -f http://127.0.0.1:3100
```

上线前审计使用仓库脚本的阿里云模式：

```bash
AUDIT_DEPLOYMENT_MODE=aliyun ./scripts/audit_production.sh
```

公网验证：

```bash
curl -I https://app.example.com
curl -f https://app.example.com/health
```

## GitHub Actions 自动部署

仓库包含 `.github/workflows/deploy-aliyun.yml`。它不会保存任何服务器密码或私钥；部署凭证必须放在 GitHub 仓库的 Secrets 里。

触发规则：

- `main` 分支 push 后，等待 `CI` workflow 成功，再自动部署到 ECS。
- 也可以在 GitHub Actions 页面手动运行 `Deploy Aliyun Production`。

必须配置的 Secrets：

- `ALIYUN_ECS_HOST`：ECS 公网 IP 或域名，例如 `39.106.213.161`。
- `ALIYUN_ECS_USER`：SSH 登录用户，例如 `ecs-user`。
- `ALIYUN_ECS_SSH_PRIVATE_KEY`：ECS 登录私钥内容，例如本地 `.pem` 文件的完整内容。

可选 Secrets：

- `ALIYUN_ECS_PORT`：SSH 端口，默认 `22`。
- `ALIYUN_DEPLOY_PATH`：服务器部署目录，默认 `/opt/jincheguan`。
- `ALIYUN_PUBLIC_BASE_URL`：生产公网健康检查地址。生产应使用不带 `www` 的 canonical HTTPS 域名，例如 `https://app.example.com`；`www.<domain>` 会在 Nginx 层 301 到该域名。
- `ALIYUN_CERTBOT_EMAIL`：可选。配置后 Let’s Encrypt 证书注册使用该邮箱；不配置时 Actions 会用无邮箱模式申请证书。

本机已登录 `gh` 时，可以用下面的命令写入 Secrets：

```bash
gh secret set ALIYUN_ECS_HOST --body "39.106.213.161"
gh secret set ALIYUN_ECS_USER --body "ecs-user"
gh secret set ALIYUN_ECS_SSH_PRIVATE_KEY < /Users/qianqian/Downloads/jincheguan-app-01-key.pem
gh secret set ALIYUN_DEPLOY_PATH --body "/opt/jincheguan"
gh secret set ALIYUN_PUBLIC_BASE_URL --body "https://app.example.com"
gh secret set ALIYUN_CERTBOT_EMAIL --body "ops@example.com"
```

服务器上的 `/opt/jincheguan/.env` 仍然只保存在 ECS，不会被 GitHub Actions 覆盖或删除。

当 `ALIYUN_PUBLIC_BASE_URL` 以 `https://` 开头时，Actions 会：

1. 先安装一个 HTTP 配置，用于 Let’s Encrypt 的 ACME 验证。
2. 如果 `/etc/letsencrypt/live/<domain>/` 下没有证书，自动执行 `certbot certonly --webroot` 申请证书。
3. 渲染 `deploy/aliyun/nginx-https.conf.template`，让 Nginx 监听 `443 ssl`。
4. 安装证书续期后的 Nginx reload hook。

ECS 安全组和系统防火墙必须放行 `80` 和 `443`。
