# Frontend Dropdown Positioning

## 问题现象

在弹窗、抽屉、带滚动容器的表格或 `transform` 容器里，点击下拉选择时，常见问题有：

- 下拉面板位置偏移
- 滚动后下拉面板和触发按钮错位
- 面板被父容器裁切
- 某些浏览器里原生 `select` 表现和预期不一致

这次出问题的场景是：

- 页面：`入库管理`
- 位置：新建入库单弹窗
- 字段：`选择车型`、`颜色`

## 根因

这类问题的根因不是“样式没调好”，而是**定位上下文不稳定**。

当前项目里的入库弹窗有这些特点：

- 外层是 fixed 弹窗
- 中间内容区可滚动
- 表格区本身也可滚动
- 某些容器带有边界裁切和层级控制

如果在这种结构里直接使用原生 `select`，或者把自定义下拉面板渲染在当前容器内部，就容易出现：

1. 面板相对错误的父容器定位
2. 触发器滚动了，但面板位置没同步更新
3. 面板被父容器 `overflow: hidden/auto` 裁掉

## 这次的解决办法

本次没有继续微调原生 `select`，而是改成了 **portal dropdown** 方案。

实现要点：

1. 触发按钮仍然放在原位置
2. 下拉面板通过 `createPortal(..., document.body)` 渲染到 `body`
3. 展开时读取 trigger 的 `getBoundingClientRect()`
4. 用 `position: fixed` 把面板定位到 trigger 下方
5. 在 `scroll` 和 `resize` 时重新计算位置
6. 点击外部区域时关闭面板

本仓库对应实现位置：

- [`frontend/src/components/stock-in/StockInOrderDialog.tsx`](/Users/qianqian/Develpoment/ERP-System/frontend/src/components/stock-in/StockInOrderDialog.tsx)

## 为什么这样能解决

因为 portal 方案把下拉面板从原来的复杂容器树里“拿出来”了。

这样做之后：

- 面板不再受父容器滚动裁切影响
- 面板不再依赖局部定位上下文
- 位置只由 trigger 的屏幕坐标决定
- 滚动和缩放时可以主动同步位置

## 这是不是最优解

对当前项目来说，**这是正确且接近最优的解法**。

原因：

- 这个项目已经有类似思路，商品管理里的下拉也在用 portal 方案
- 现在的问题不是数据问题，而是 UI 定位问题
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

## 以后怎么避免再犯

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

这是当前前端的实际经验规则，后续新增类似字段时应优先遵守。
