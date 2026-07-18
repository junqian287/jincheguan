# Supabase Auth 迁移运行手册

本文描述云车管从本地密码登录切到阿里云 RDS Supabase Auth 的最小安全步骤。业务身份、租户、角色、权限仍以 `users` 表和 FastAPI 业务服务为准。

## 目标架构

- 前端只调用云车管 FastAPI 的 `/api/v1/auth/*`。
- FastAPI 通过 Supabase Auth REST API 完成登录、刷新会话、创建员工和重置密码。
- Supabase Auth 只保存认证身份、密码和会话。
- `users.auth_user_id` 关联 Supabase Auth 用户 ID。
- `users.tenant_id`、`role`、`permission_codes`、公司/员工关系和业务权限继续由云车管维护。
- 库存、销售、采购、财务等业务接口继续只走 FastAPI，不切到 Supabase Data API。

## 生产环境变量

生产环境必须补齐以下变量，真实值只放在 `/Users/qianqian/.jincheguan/jincheguan-prod.env` 或部署平台密钥，不提交仓库：

```bash
AUTH_PROVIDER=supabase
AUTH_LOCAL_FALLBACK_ENABLED=false
SUPABASE_API_URL=
SUPABASE_AUTH_URL=
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_AUTH_EMAIL_DOMAIN=
```

`SUPABASE_AUTH_URL` 可以直接指向 Auth API，例如 `https://<endpoint>/auth/v1`。如果只配置 `SUPABASE_API_URL`，后端会自动拼成 `<SUPABASE_API_URL>/auth/v1`。

## 数据库迁移

先在生产库备份完成后执行 Alembic：

```bash
cd /Users/qianqian/Develpoment/jincheguan/backend
alembic upgrade head
```

迁移会做三件事：
- 给 `users` 增加 `auth_user_id`，并允许 Supabase 模式下 `password_hash` 为空。
- 开启并强制核心业务表 RLS。
- 通过 `app.current_user_id`、`app.current_tenant_id`、`app.auth_user_id` 这三个事务级上下文做数据库层租户兜底。

## 现有管理员迁移

不要直接删除本地管理员。先创建或绑定 Supabase Auth 用户，再回填 `users.auth_user_id`。

干跑：

```bash
cd /Users/qianqian/Develpoment/jincheguan
SUPABASE_MIGRATION_TEMP_PASSWORD=<只在当前 shell 中输入强临时密码> \
python3 scripts/migrate_supabase_auth_users.py --create-missing
```

确认输出后提交：

```bash
SUPABASE_MIGRATION_TEMP_PASSWORD=<只在当前 shell 中输入强临时密码> \
python3 scripts/migrate_supabase_auth_users.py --create-missing --commit
```

迁移后让管理员用临时密码登录并立即改密。改密会写入 Supabase Auth，并使旧本地会话版本失效。

## 发布前检查

- 确认生产 env 已包含 Supabase URL 和 key。
- 确认没有 `.env`、AccessKey、JWT secret、service role key 进入 git diff。
- 用现有管理员登录，检查 `/api/v1/auth/me` 返回正确 `tenant_id`、`role`、`permissions`。
- 用管理员创建员工，检查员工 `tenant_id` 等于管理员公司 ID。
- 用员工登录，检查只能看到同一公司业务数据。
- 确认库存、销售、采购、财务接口仍通过 FastAPI 调用。
