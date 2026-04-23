# Frontend Dropdown Positioning

## 背景

这份文档描述的是当前前端对“下拉选择交互”的统一约定。

这里要先澄清一点：

- 之前页面里使用的原生 `select` 或普通下拉形式，**不一定是 bug**
- 很多情况下它们是浏览器默认行为，或者是一种可工作的实现方式
- 这次改造的重点不是“修复错误”，而是**统一交互形式**

当前项目决定：

- 在普通、简单页面里，可以接受常规选择器
- 一旦进入弹窗、抽屉、滚动表格、复杂定位容器，统一优先使用 **portal dropdown**

这是一条前端实现规范，不再把之前那种形式定义为“有 bug 才需要改”。

## 为什么要统一

在弹窗、抽屉、带滚动容器的表格或 `transform` 容器里，不同下拉实现虽然都可能“能用”，但体验和稳定性并不一致。

常见差异包括：

- 下拉面板可能和触发按钮的视觉关系不稳定
- 滚动后面板可能显得别扭或难以预期
- 面板可能受父容器裁切影响
- 某些浏览器里原生 `select` 的表现不一致

因此这里的目标不是判断“旧方案错了”，而是为了让复杂场景下的交互更统一、更可控。

本次重点场景是：

- 页面：`入库管理`
- 位置：新建入库单弹窗
- 字段：`选择车型`、`颜色`

## 根因

这类场景的核心问题不是“样式没调好”，而是**复杂容器里的定位上下文不稳定**。

当前项目里的入库弹窗有这些特点：

- 外层是 fixed 弹窗
- 中间内容区可滚动
- 表格区本身也可滚动
- 某些容器带有边界裁切和层级控制

如果在这种结构里继续使用普通实现，或者把自定义下拉面板渲染在当前容器内部，就更容易遇到：

1. 面板相对错误的父容器定位
2. 触发器滚动了，但面板位置没同步更新
3. 面板被父容器 `overflow: hidden/auto` 裁掉

这不代表旧实现一定“坏了”，而是说明它不适合作为当前复杂场景下的统一方案。

## 当前统一方案

本次没有继续沿用普通下拉形式，而是统一切换到 **portal dropdown** 方案。

实现要点：

1. 触发按钮仍然放在原位置
2. 下拉面板通过 `createPortal(..., document.body)` 渲染到 `body`
3. 展开时读取 trigger 的 `getBoundingClientRect()`
4. 用 `position: fixed` 把面板定位到 trigger 下方
5. 在 `scroll` 和 `resize` 时重新计算位置
6. 点击外部区域时关闭面板

本仓库对应实现位置：

- [`frontend/src/features/procurement/stock-in/components/StockInOrderDialog.tsx`](/Users/jinjin/code/project/ebike-erp/frontend/src/features/procurement/stock-in/components/StockInOrderDialog.tsx)
- [`frontend/src/shared/ui/PortalDropdown.tsx`](/Users/jinjin/code/project/ebike-erp/frontend/src/shared/ui/PortalDropdown.tsx)

## 为什么采用这种方案

因为 portal 方案把下拉面板从原来的复杂容器树里“拿出来”了。

这样做之后：

- 面板不再受父容器滚动裁切影响
- 面板不再依赖局部定位上下文
- 位置只由 trigger 的屏幕坐标决定
- 滚动和缩放时可以主动同步位置

## 这是不是最优解

对当前项目来说，**这是当前阶段最合适的统一解法**。

原因：

- 这个项目已经有类似思路，商品信息里的下拉也在用 portal 方案
- 现在关注点不是“修 bug”，而是统一复杂场景下的 UI 交互方案
- 在弹窗/抽屉/滚动表格里，portal dropdown 是成熟且稳定的处理方式

但它不是“理论上唯一最优解”。

更长期、更好的做法是：

- 抽一个全局复用的 `PortalSelect` / `Dropdown` 组件
- 不要在各个页面重复写一份下拉定位逻辑
- 统一支持：
  - `options`
  - disabled
  - placeholder
  - 定位更新
  - 点击外部关闭
  - 键盘交互
  - 可访问性

也就是说：

- **短期最优解**：当前页面改成 portal dropdown，先稳定功能
- **中期最优解**：把 portal dropdown 抽成共享组件，全项目统一复用

## 以后怎么避免再出现不统一

以后前端遇到下面这些场景时，默认不要先上原生 `select`：

- Modal / Dialog
- Drawer / Slide-over
- 带 `overflow: auto` 的容器
- 表格内嵌下拉
- 有 `transform` 的父容器

默认策略：

1. 优先使用共享的 portal dropdown 组件
2. 下拉面板渲染到 `document.body`
3. 用 `getBoundingClientRect()` 计算位置
4. 监听 `scroll` / `resize`
5. 需要时补键盘交互和 a11y

## 当前约定

在这个仓库里：

- 普通、简单、稳定布局里的选择器，可以继续使用普通实现
- 一旦进入弹窗、抽屉、滚动容器、复杂定位上下文，默认改用 portal dropdown

这是当前前端的交互规范，后续新增类似字段时应优先遵守。
