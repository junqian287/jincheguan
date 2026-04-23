# Frontend Features

这是前端模块化重组后的主实现目录。

- `shared/`：跨业务复用的布局、认证、通用 UI
- `features/`：按业务域收口的组件、hooks、api、类型入口
- `app/`：只保留 Next.js 路由和页面装配职责

旧的全局 `components/`、`lib/`、`types/` 目录已经移除。后续新增页面逻辑，应优先从 `features/*` 或 `shared/*` 引用，不要重新创建全局桶目录。
跨采购 / 销售复用的单据打印和导出逻辑放在 `features/documents`，避免 `shared/` 反向依赖业务 feature 类型。
