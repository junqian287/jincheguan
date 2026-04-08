# EV Precision ERP — 电动车进销存管理系统

## 快速启动

### 1. 复制环境变量
```bash
cp .env.example .env
```

### 2. 启动所有服务（Docker）
```bash
docker-compose up -d
```

### 3. 执行数据库迁移
```bash
docker-compose exec backend alembic upgrade head
```

### 4. 访问
- 前端：http://localhost:3000
- 后端 API 文档：http://localhost:8000/api/v1/openapi.json（Swagger UI：/docs）
- MinIO 控制台：http://localhost:9001（账号/密码：minioadmin/minioadmin）

---

## 本地开发（不用 Docker）

### 后端
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# 需要本地运行 PostgreSQL / Redis / MinIO，或修改 .env 指向 Docker 容器
alembic upgrade head
uvicorn app.main:app --reload
```

### 前端
```bash
cd frontend
npm install
npm run dev
```

---

## 项目结构

```
ERP-System/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI 路由
│   │   ├── services/        # 业务逻辑
│   │   ├── models/          # SQLAlchemy 模型
│   │   ├── schemas/         # Pydantic Schema
│   │   └── core/            # 配置、DB、异常
│   ├── alembic/             # 数据库迁移
│   └── tests/
└── frontend/
    └── src/
        ├── app/inventory/   # 商品管理页面
        ├── components/inventory/  # 业务组件
        ├── lib/             # API client、hooks、schema
        └── types/           # TS 类型定义
```
