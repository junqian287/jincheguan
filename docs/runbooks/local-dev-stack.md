# 本地前后端健康检查与登录失败排障

## 现象

- 登录页可正常显示，但提交后提示“服务器内部错误，请稍后重试”。
- 前端日志出现 `Failed to proxy .../api/v1/auth/login` 和 `ECONNREFUSED`。
- `http://localhost:8001/health` 无法连接。

## 已确认原因

3100 前端运行时，8001 FastAPI 后端没有运行。Next.js 的 `/api` 代理无法连接认证接口，只能向浏览器返回 500。

2026-07-21 的故障发生在前端重启之后：只验证了页面和静态资源，没有检查 8001 与登录代理，导致“前端已恢复”的结论不完整。

## 防复发机制

业务前端和平台后台都配置了 `predev` 健康检查：

- 按 `DEV_API_PROXY_TARGET` 计算真实后端地址，默认检查 `http://localhost:8001/health`。
- 后端未返回 `{"status":"ok"}` 时，`npm run dev` 直接停止并输出启动指引。
- Docker 开发模式检查容器地址 `http://backend-dev:8000/health`。
- 仅明确开发无需后端的公开页面时，才可临时使用 `SKIP_DEV_BACKEND_CHECK=1 npm run dev`。

本地长期开发优先使用 `backend-dev` 容器，它带有健康检查和 `restart: unless-stopped`：

```bash
docker compose --profile dev up -d --build backend-dev
```

## 恢复与验收

```bash
curl http://localhost:8001/health
curl -I http://localhost:3100/login
curl -i http://localhost:3100/api/v1/auth/me
```

预期结果：后端健康接口为 200；登录页为 200；未登录的 `/auth/me` 为 401，而不是代理 500。只有三项同时满足，才能确认本地登录链路已恢复。
