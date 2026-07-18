# 云车管独立平台后台部署

这套部署用于单独阿里云 ECS + 独立后台域名。后台服务器只运行 `admin-frontend` 和 Nginx，不运行 FastAPI、不连接数据库。

## Runtime Shape

- `admin-frontend`：Next.js 平台后台，宿主机只监听 `127.0.0.1:3200`。
- Nginx：公网暴露后台域名。
- 浏览器访问后台域名的 `/api/*`，Nginx 反代到主系统域名的 `/api/*`。
- 后端 `AUTH_COOKIE_DOMAIN` 保持空值，让后台域名获得独立 Cookie。

## GitHub Actions

仓库包含 `.github/workflows/deploy-admin-frontend.yml`。

- `main` 分支 push 后，等待 `CI` workflow 成功，再自动部署到后台 ECS。
- 也可以在 GitHub Actions 页面手动运行 `Deploy Admin Frontend`。
- 这个 workflow 只部署 `admin-frontend`，不会重启主系统后端或业务前端。

需要配置的 GitHub Secrets：

- `ADMIN_ECS_HOST`：后台服务器公网 IP，例如 `39.96.68.72`。
- `ADMIN_ECS_USER`：SSH 登录用户，例如 `root`。
- `ADMIN_ECS_SSH_PRIVATE_KEY`：后台服务器 SSH 私钥完整内容。
- `ADMIN_ECS_PORT`：SSH 端口，默认 `22`。
- `ADMIN_DEPLOY_PATH`：后台部署目录，默认 `/opt/jincheguan-admin`。
- `ADMIN_PUBLIC_BASE_URL`：可选。配置后 Actions 会额外校验公网地址，例如 `https://admin.example.com`。
- `ADMIN_API_PROXY_ORIGIN`：可选。后台 `/api/*` 反代的主系统 origin，例如 `http://39.106.213.161` 或 `https://example.com`。未配置时优先使用 `ALIYUN_PUBLIC_BASE_URL`，再退回 `http://ALIYUN_ECS_HOST`。

不要把服务器密码放进 GitHub Secrets。建议先用密码登录服务器，写入一个专门用于部署的 SSH 公钥，然后把对应私钥放进 `ADMIN_ECS_SSH_PRIVATE_KEY`。

## 服务器文件

建议目录：

```bash
/opt/jincheguan-admin
```

关键文件：

- `/opt/jincheguan-admin/.env`：首次部署时 Actions 会从 `deploy/admin-frontend/env.example` 自动复制。
- `/opt/jincheguan-admin/deploy/admin-frontend/docker-compose.yml`
- `/etc/nginx/sites-available/jincheguan-admin`：由 Actions 从 `deploy/admin-frontend/nginx*.conf.template` 渲染。

## 手动启动

```bash
cd /opt/jincheguan-admin
docker compose --env-file .env -f deploy/admin-frontend/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/admin-frontend/docker-compose.yml ps
curl -f http://127.0.0.1:3200
```

上线前审计使用独立后台模式：

```bash
AUDIT_DEPLOYMENT_MODE=admin-frontend ./scripts/audit_production.sh
```

## Nginx 和 HTTPS

模板变量：

- `{{ADMIN_DOMAIN}}`：后台域名，例如 `admin.example.com`。
- `{{MAIN_APP_ORIGIN}}`：主系统 origin，例如 `http://39.106.213.161` 或 `https://example.com`。

首次申请证书前可先渲染 `nginx-http.conf.template`：

```bash
sudo mkdir -p /var/www/html /etc/nginx/sites-available /etc/nginx/sites-enabled
sed \
  -e 's/{{ADMIN_DOMAIN}}/admin.example.com/g' \
  -e 's#{{MAIN_APP_ORIGIN}}#http://39.106.213.161#g' \
  deploy/admin-frontend/nginx-http.conf.template \
  | sudo tee /etc/nginx/sites-available/jincheguan-admin >/dev/null
sudo ln -sf /etc/nginx/sites-available/jincheguan-admin /etc/nginx/sites-enabled/jincheguan-admin
sudo nginx -t
sudo systemctl reload nginx
```

申请证书：

```bash
sudo certbot certonly --webroot -w /var/www/html -d admin.example.com
```

证书完成后渲染 HTTPS 模板：

```bash
sed \
  -e 's/{{ADMIN_DOMAIN}}/admin.example.com/g' \
  -e 's#{{MAIN_APP_ORIGIN}}#http://39.106.213.161#g' \
  deploy/admin-frontend/nginx.conf.template \
  | sudo tee /etc/nginx/sites-available/jincheguan-admin >/dev/null
sudo nginx -t
sudo systemctl reload nginx
```

## 主系统配置

主系统服务器的 `.env` 需要配置：

```env
ADMIN_FRONTEND_URL=https://admin.example.com
AUTH_COOKIE_DOMAIN=
```

这样主系统旧 `/platform/*` 路由会跳转到独立后台。`AUTH_COOKIE_DOMAIN` 保持空值，后台域名下的登录 Cookie 才能独立生效。
