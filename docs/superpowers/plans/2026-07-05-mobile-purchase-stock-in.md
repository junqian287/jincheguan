# 2026-07-05 移动客户端采购入库接入计划

## 目标

将现有手机端采购入库能力接入新的 `/mobile-app/purchase/stock-in` 客户端路径，使 App 壳首页和模块抽屉中的“拍照入库/采购入库”进入同一套移动入库流程。

## 范围

- 复用已有 `MobileStockInPage`，不重写识别、建档、草稿、提交审核逻辑。
- 在新移动 App 壳内为采购入库启用全屏业务模式，避免通用 header/bottom nav 与入库页自身顶部栏、底部拍照按钮重叠。
- 新增静态测试，保证新路由不误用桌面 `StockInPage`。

## 验收

- 访问 `/mobile-app/purchase/stock-in` 能加载 `MobileStockInPage`。
- 新路径未登录时跳转 `/login`，且 `next` 保留 `/mobile-app/purchase/stock-in`。
- 页面代码不复用桌面端 `StockInPage`、`AppShell` 或 `Sidebar`。
- 现有移动入库测试继续通过，前端完整测试和 lint 通过。
