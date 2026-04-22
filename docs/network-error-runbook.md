# `Network Error` 排查与预防手册

这个文档只针对当前仓库 `EV Precision ERP`。

## 1. 现象

前端点击保存、确认、下单、去付款等动作后，页面提示：

- `Network Error`

但这通常不是“浏览器真的断网了”，而是：

- 前端请求发出去了
- 后端接口报了 `500`
- 前端把这类失败统一显示成了 `Network Error`

## 2. 这个项目里最常见的真实根因

到目前为止，这个项目里反复出现的根因都属于同一类：

- 代码已经改了
- SQLAlchemy 模型 / schema / service 已经开始使用新字段
- 但本地数据库还没跑到最新 Alembic migration

这样接口一落库就会报 PostgreSQL 的 `UndefinedColumnError`，前端最终只看到 `Network Error`。

### 已出现过的真实案例

1. `financial_records.reference_amount` 不存在

后端真实报错：

```text
column "reference_amount" of relation "financial_records" does not exist
```

对应原因：

- 代码已使用 [backend/alembic/versions/0032_add_financial_reference_amount.py](/Users/qianqian/Develpoment/ERP-System/backend/alembic/versions/0032_add_financial_reference_amount.py)
- 但数据库还停在 `0031`

2. `financial_records.account_id` 不存在

后端真实报错：

```text
column "account_id" of relation "financial_records" does not exist
```

对应原因：

- 代码已使用 [backend/alembic/versions/0033_add_accounts_and_financial_account_link.py](/Users/qianqian/Develpoment/ERP-System/backend/alembic/versions/0033_add_accounts_and_financial_account_link.py)
- 但数据库还停在 `0032`

## 3. 标准排查流程

出现 `Network Error` 时，不要先猜前端，也不要先猜端口。

按这个顺序查：

### 3.1 查后端日志

```bash
docker compose logs --tail=160 backend
```

重点看有没有：

- `UndefinedColumnError`
- `ProgrammingError`
- `relation ... does not exist`
- 其他明确的 traceback

### 3.2 查当前数据库版本

```bash
docker compose exec backend alembic current
docker compose exec db psql -U erp -d erp_db -c "SELECT version_num FROM alembic_version;"
```

### 3.3 查仓库里最新 migration

```bash
ls backend/alembic/versions
```

如果仓库里已经有比当前数据库更高的版本号，基本就可以判定是“迁移没跑”。

### 3.4 执行迁移

```bash
docker compose exec backend alembic upgrade head
```

然后再确认一次：

```bash
docker compose exec backend alembic current
```

预期应该看到：

```text
0033 (head)
```

或后续更高版本的 `head`。

## 4. 这次问题的直接修复方式

当前仓库这次需要的修复命令是：

```bash
docker compose exec backend alembic upgrade head
```

执行后确认：

```bash
docker compose exec backend alembic current
```

如果需要核对字段是否真的落库：

```bash
docker compose exec db psql -U erp -d erp_db -c "\d financial_records"
```

## 5. 为什么会反复出现

根因不是 Docker 自己随机坏掉，而是开发流程里少了“迁移同步”这一步。

这个项目最近连续新增了：

- 采购下单
- 采购下单已入库状态
- 财务关联应付基准金额
- 财务账户关联

这些功能都改到了数据库结构。只要本地代码更新了，但数据库没同步到最新 migration，就会在第一次写入时炸掉。

换句话说，反复出现的真正原因是：

- 应用代码和数据库 schema 发生了版本漂移

## 6. 如何杜绝以后再出现

以后只要满足下面任意一种情况，就必须执行一次 migration：

1. 新增了 Alembic 文件
2. 改了 SQLAlchemy model 字段
3. 后端 service 开始读写新列
4. pull / merge 了别人提交的后端结构改动

固定动作：

```bash
docker compose exec backend alembic upgrade head
```

建议把下面这组命令当成这个仓库的固定开发收尾动作：

```bash
docker compose up -d
docker compose exec backend alembic upgrade head
docker compose logs --tail=80 backend
```

## 7. 推荐的日常开发规则

### 7.1 每次拉最新代码后

```bash
docker compose exec backend alembic upgrade head
```

### 7.2 每次自己新增 migration 后

先提交 migration 文件，再立即本地执行：

```bash
docker compose exec backend alembic upgrade head
```

### 7.3 不要依赖“服务能启动就代表数据库没问题”

后端容器能启动，只说明 Python 进程起来了。
很多字段缺失问题只有在真正执行插入 / 更新 SQL 时才会暴露。

## 8. 如果又看到 `Network Error`

下一次直接先执行这三步：

```bash
docker compose logs --tail=160 backend
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
```

如果升级后问题仍在，再继续查新的 traceback，不要停留在前端提示文案本身。
