# 本地 Docker 更新运行手册

这个文件用来解决一个反复出现的问题：

- 本地改完代码后同步到 Docker
- 前端能打开，但接口开始报 `502 Bad Gateway`
- 或者菜单、动态路由、权限数据看起来像“没生效”

后续每次本地更新 Docker，都先按这份手册执行。

## 1. 已知根因

### 1.1 `502` 的根因

之前本地 `web` 容器里的 Nginx 代理有两个问题：

- 上游地址依赖容器内部服务名，`backend` 重建后容易出现代理异常
- `/api/...` 路径转发规则不对，可能把真实接口路径吃掉

当前代码已经修复：

- `web` 固定代理到宿主机：
  - HTTP API: `host.docker.internal:19000`
  - WebSocket: `host.docker.internal:3001`
- `/api/` 会先去掉前缀，再转发给后端

相关文件：

- `docker-compose.yml`
- `frontend/nginx-docker.conf`

### 1.2 菜单/页面不生效的根因

本项目前端是“动态菜单 + 动态路由”模式：

- 菜单来自后端 `/permmenu`
- 浏览器本地还会缓存：
  - `base.menuGroup`
  - `base.menuPerms`

所以即使代码已经改了，如果：

- Docker 里的后端没重建成功
- 数据库菜单记录没更新
- 浏览器没清缓存

页面表现仍然可能是旧的。

## 2. 本地 Docker 更新标准流程

每次本地代码改完后，统一执行：

```bash
docker compose up -d --build --force-recreate backend web
```

如果 Agent 代码也改了，再执行：

```bash
docker compose up -d --build --force-recreate agent
```

不要只重建 `web` 不重建 `backend`，也不要只重建 `backend` 后直接相信前端一定没问题。

## 3. 更新后必须执行的检查

### 3.1 检查容器状态

```bash
docker compose ps
```

应至少看到：

- `backend` `Up`
- `web` `Up`
- `postgres` `Up`
- `redis` `Up`

### 3.2 检查后端直连是否正常

```bash
curl -sS -i "http://127.0.0.1:19000/admin/base/open/captcha?height=50&width=120"
```

预期：

- HTTP `200`
- 返回 JSON `code: 1000`

### 3.3 检查前端代理是否正常

```bash
curl -sS -i "http://127.0.0.1:8080/api/admin/base/open/captcha?height=50&width=120"
```

预期：

- HTTP `200`
- 返回 JSON `code: 1000`

如果这里是 `502`：

- 先看 `web` 容器日志
- 再看 `backend` 容器日志

命令：

```bash
docker compose logs --tail=100 web
docker compose logs --tail=100 backend
```

### 3.4 浏览器端验证

打开：

- `http://localhost:8080`

如果菜单、权限、页面还像旧版本：

1. 退出登录
2. 强制刷新
3. 清理浏览器本地缓存：
   - `base.menuGroup`
   - `base.menuPerms`
4. 重新登录

## 4. 常见问题与处理

### 4.1 一进页面就跳登录页

先区分两种情况：

- `401`：权限接口被拦，前端会强制登出
- `404`：动态菜单记录里 `view_path` 缺失或路由没注册

排查顺序：

1. 看浏览器网络面板，请求状态码是 `401` 还是 `404`
2. 看后端菜单记录是否有正确的 `view_path`
3. 看该页面权限按钮是否已分配到角色

### 4.2 `提示词管理` 点击后进 404

这个功能有一个历史坑：

- 菜单记录存在
- 但数据库里 `view_path` 可能是 `null`

正确值应为：

```text
modules/wxwork/views/prompt-template/index.vue
```

### 4.3 `admin` 能看到别人的企微账号

这个功能也有一个历史坑：

- 旧逻辑里 `admin` 会跳过 `sysUserId` 过滤
- 所以会看到所有企微账号

当前目标逻辑：

- 所有后台账号都只看自己绑定的企微账号
- 不再因为是 `admin` 就自动看全量

## 5. 当前本地端口约定

- 前端：`8080`
- 后端：`19000`
- WebSocket：`3001`
- Agent：`18000`
- Redis：`6379`

## 6. 每次我处理本地 Docker 问题时的默认动作

以后如果再次出现“更新 Docker 后异常”，默认先按这套流程处理：

1. 查 `docker compose ps`
2. 查后端直连 `19000`
3. 查前端代理 `8080/api/...`
4. 查 `web` / `backend` 日志
5. 确认菜单缓存是否需要清理

不要跳过这些步骤直接猜。
