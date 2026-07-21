# 云车管 ERP 设计系统

> 面向开发者、设计者和 AI agent 的可执行 UI 规范。路径、CSS token、类名保持英文，解释全部使用中文。

## 1. 视觉气质

**关键词**：稳重 ERP、后台管理感、克制、高信息密度、键盘优先。

**参考方向**：
- 结构和密度参考后台 ERP：字段对齐、表格优先、稳定行高
- 信息组织参考 Linear：紧凑行高、细分割线、单一强调色
- 精度参考 Vercel：Geist 字体、黑白精确、克制动效
- 强调色参考 Claude：暖陶色，但只用于关键动作和少量状态
- 留白节奏以业务效率为先：清晰但不展示化

**布局策略**：应用内使用低对比浅色侧栏 + 亮色内容区。主应用采用 B2 稳重 ERP 气质，用 1px 边框、浅灰表头、字段对齐和稳定行高表达层级；不使用大圆角、玻璃拟态、大面积渐变或强投影。登录、营销和品牌叙事页可以保留更强视觉表达。

## 2. 颜色

### 主内容区

| Token | 值 | 用途 |
|---|---|---|
| `--canvas` | `hsl(30 20% 99%)` | 页面主背景，偏暖，避免纯白 |
| `--surface` | `hsl(0 0% 100%)` | 卡片、表格背景 |
| `--surface-muted` | `hsl(30 15% 97%)` | 次级容器、表头行 |
| `--ink` | `hsl(220 14% 10%)` | 主文本，避免纯黑 |
| `--ink-muted` | `hsl(220 9% 40%)` | 次级文本 |
| `--ink-subtle` | `hsl(220 6% 58%)` | 提示文字、placeholder |
| `--hairline` | `hsl(220 13% 91%)` | 1px 细分割线 |
| `--hairline-strong` | `hsl(220 13% 85%)` | 强分割线 |

### 深色 Rail

| Token | 值 | 用途 |
|---|---|---|
| `--rail` | `hsl(222 22% 6%)` | 深色品牌面主背景 |
| `--rail-elevated` | `hsl(222 18% 10%)` | 侧栏浮层 |
| `--rail-ink` | `hsl(0 0% 96%)` | 侧栏主文本 |
| `--rail-ink-muted` | `hsl(220 10% 62%)` | 侧栏次级文本 |
| `--rail-hairline` | `hsl(220 10% 16%)` | 侧栏分割线 |

### 应用侧栏

| Token | 值 | 用途 |
|---|---|---|
| `--sidebar` | `hsl(219 60% 27%)` | 应用侧栏深海军蓝背景 |
| `--sidebar-surface` | `hsl(219 56% 34%)` | 侧栏内浮起层 |
| `--sidebar-active` | `hsl(0 0% 100%)` | 当前项白色实底 |
| `--sidebar-active-ink` | `hsl(219 64% 28%)` | 当前项深蓝色文字和图标 |
| `--sidebar-hover` | `hsl(0 0% 100% / 0.14)` | 悬停态 |
| `--sidebar-ink` | `hsl(0 0% 100%)` | 侧栏主文本 |
| `--sidebar-ink-muted` | `hsl(0 0% 100% / 0.88)` | 侧栏次级文本 |
| `--sidebar-ink-subtle` | `hsl(0 0% 100% / 0.68)` | 侧栏弱提示文本 |
| `--sidebar-hairline` | `hsl(0 0% 100% / 0.22)` | 分隔线和层级引导线 |

### 强调色

| Token | 值 | 用途 |
|---|---|---|
| `--accent` | `hsl(14 65% 52%)` | 主强调色，按钮、选中态、重要数据 |
| `--accent-hover` | `hsl(14 70% 47%)` | 悬停态 |
| `--accent-ink` | `hsl(0 0% 100%)` | 强调色上的文本 |
| `--accent-wash` | `hsl(14 70% 96%)` | 低饱和底色 |
| `--accent-ring` | `hsl(14 65% 52% / 0.25)` | 预留给少量强调态，不用于输入框 focus |

### 语义色

| Token | 值 | 用途 |
|---|---|---|
| `--success` | `hsl(155 45% 40%)` | 成功、上行 |
| `--warning` | `hsl(35 85% 50%)` | 警告 |
| `--danger` | `hsl(2 70% 52%)` | 错误、下行 |
| `--info` | `hsl(210 70% 50%)` | 信息 |

语义色要克制使用，每种语义色可配一个低饱和底色。

## 3. 字体

| 用途 | 字体 | CSS 变量 |
|---|---|---|
| 正文 | Geist Sans | `--font-sans` |
| H1 / 品牌标题 | Instrument Serif | `--font-display` |
| 数字 / 编号 / 代码 | Geist Mono | `--font-mono` |
| 中文兜底 | PingFang SC、Microsoft YaHei、system-ui | - |

### 层级

| 层级 | 字体 | 大小 | 字重 | 行高 | 字距 |
|---|---|---|---|---|---|
| 营销大标题 | Instrument Serif | 64px / 80px | 400 | 1.05 | -0.02em |
| 页面 H1 | Geist Sans | 28px | 600 | 1.2 | 0 |
| 分区 H2 | Geist Sans | 22px | 600 | 1.25 | -0.01em |
| 卡片 H3 | Geist Sans | 15px | 600 | 1.3 | -0.005em |
| 正文 | Geist Sans | 14px | 400 | 1.55 | 0 |
| 小正文 | Geist Sans | 13px | 400 | 1.5 | 0 |
| 标签 | Geist Sans | 11px | 500 | 1.4 | +0.08em，大写 |
| 数字 | Geist Mono | 按场景 | 500 | 1.1 | tabular-nums |

规则：
- 主应用 H1/H2/H3 用 sans，避免后台页面过于杂志化；营销页和登录页可使用 serif 品牌标题。
- 金额、日期、编号、百分比、计数一律使用 Geist Mono + tabular-nums。
- 小标签使用 11px、大写、字距 +0.08em。

## 4. 组件

### 按钮

- 主按钮：`bg-ink text-white`，高度 32-36px，圆角 4-6px，`font-medium`
- 强调按钮：同主按钮，但底色使用 `--accent`
- 次级按钮：`text-ink-muted hover:bg-surface-muted hover:text-ink`
- 纯图标按钮：点击区至少 36px 正方形、图标 20px，圆角 4-6px；适用于新增、关闭、查看、编辑、删除等只有图标的操作
- 所有按钮 active 时使用 `scale-[0.98]`，过渡 120ms

### 卡片

- 主应用背景 `--surface`，1px `--hairline` 边框，圆角 4-6px
- 优先使用细边框和留白，不使用阴影
- 内边距 20px（紧凑）或 28px（宽松）
- `card-editorial` 只用于营销页、登录页、空状态等少量展示场景，不进入出入库、退换货、库存台账等主业务工作台。

### 输入框

- 高度 32-36px，圆角 4px，1px `--hairline` 边框
- 背景 `--surface`
- focus 时只切换为 `--color-focus-line` 边框和轻微底色，不使用外发光或橙色 ring
- placeholder 使用 `--ink-subtle`
- 主应用输入、下拉、行内选择器不使用渐变、内高光或投影。

### 下拉 / 选择器

- 普通稳定布局可以使用常规选择器。
- Modal、Dialog、Drawer、滚动表格、`transform` 容器内优先使用共享 `PortalDropdown`。
- 下拉面板渲染到 `document.body`，用 trigger 的 `getBoundingClientRect()` 和 `position: fixed` 定位。
- 展开后监听 `scroll` / `resize` 重新计算位置，避免被父容器裁切或错位。
- 不要在业务页面重复手写下拉定位逻辑；先复用 `frontend/src/shared/ui/PortalDropdown.tsx`。
- 搜索型 Picker 按信息复杂度选择形态：品牌、仓库、账户等单列数据使用贴近字段的紧凑搜索弹层；商品等多列数据使用管理表格弹窗。两者都保持小圆角、细边框、紧凑行高，不使用 `card-editorial`、玻璃拟态或大阴影。

### 表格

- 表头使用 `--surface-muted` 背景、11px 大写标签。
- 行之间使用 1px `--hairline` 底边线，不给整行套粗边框。
- 行高 36-44px（紧凑）或 52px（带状态）。
- 所有数字列右对齐，并使用 Geist Mono。
- 出入库、退换货明细区优先使用表格结构；行内控件视觉高度接近普通单元格，避免控件像浮在表格上。

### 应用侧栏

- 背景 `--sidebar`，宽 252px。
- 导航项高度 32px，圆角 6px，水平内边距 10px。
- 侧栏使用标准蓝 `--sidebar` 实底；激活态使用白色 `--sidebar-active` 实底和蓝色文字、图标，形成明确的当前位置提示。
- 打开其他分组浮层时只使用半透明白色 `--sidebar-hover` 悬停反馈；浮层打开不等同于路由激活，不得覆盖当前项的持久选中态。
- 图标 16px，和文字间距 10px。
- 分组标题使用 11px 大写标签和 `--sidebar-ink-subtle`。
- 分组使用内联展开层级，子项缩进并带 1px `--sidebar-hairline` 竖向引导线。

### 顶部页面层级

- 业务页面在 64px 顶栏左侧显示页面层级，例如“商品 > 车型”和“库存 > 库存查看”。
- 父级使用 `--ink-muted`，当前页面使用 `--ink`；层级之间使用 15px `ChevronRight` 和 8px 间距。
- 顶栏右侧保留通知、帮助和用户操作。应用不使用“已打开页面”工作页签，也不额外占用第二行导航。
- 经营总览作为默认页面时只显示单级“经营总览”。

## 5. 布局和间距

间距使用 4px 基准：`4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 56 / 80`。

页面容器：
- 最大内容宽度 1440px
- 左右 padding：`px-8 lg:px-12`
- 页面顶部 padding：`pt-10`
- 分区之间使用 `space-y-10` 或 `space-y-14`

原则：
- 留白优先于堆满。
- 同一页面最多一种强调色用法。
- 信息分组优先用空间间隔，少用分割线。

## 6. 阴影

主应用优先用细边框和浅灰底，默认不用阴影。阴影只用于真正浮层和弹窗，且必须克制。

| Token | 值 | 场景 |
|---|---|---|
| `shadow-hair` | inset 0 0 0 1px `--hairline` | 默认卡片 |
| `shadow-xs` | `0 1px 2px rgb(0 0 0 / 0.04)` | 弱提升 |
| `shadow-sm` | `0 2px 8px -2px rgb(0 0 0 / 0.05), 0 1px 3px rgb(0 0 0 / 0.04)` | 悬浮卡片 |
| `shadow-md` | `0 8px 24px -6px rgb(0 0 0 / 0.08), 0 4px 10px -4px rgb(0 0 0 / 0.05)` | Popover / Modal |
| `shadow-lg` | `0 20px 48px -12px rgb(0 0 0 / 0.15), 0 8px 20px -8px rgb(0 0 0 / 0.08)` | Dialog |

## 7. 动效

- 默认缓动：`cubic-bezier(0.16, 1, 0.3, 1)`
- 默认时长：小元素 140ms，容器 220ms，面板进出 320ms
- Hover 只做轻微透明度或背景变化，默认不位移
- Active 使用 `scale-[0.98]`
- Loading 使用 `animate-pulse` 或 shimmer
- 尊重 `prefers-reduced-motion`

## 8. 做 / 不做

应该做：
- 数字使用 Geist Mono + tabular-nums
- 主应用页面标题使用 Geist Sans，营销和登录页可使用 Instrument Serif
- 小标签使用 11px、大写、字距 +0.08em
- 一页最多一种强调色用法
- 优先用细边框和留白划分信息

不要做：
- 不要使用廉价的多彩渐变
- 不要多层叠加玻璃拟物
- 不要在主应用单据页使用大圆角、强阴影、强 blur 或展示型入场动画
- 不要大面积使用纯黑 `#000` 或纯白 `#fff`
- 不要让文字小于 12px，除非是大写标签
- 不要在同一视图里使用过多字号层级

## 9. Agent 速查

```text
主背景：hsl(30 20% 99%)
主文本：hsl(220 14% 10%)
强调色：hsl(14 65% 52%)
侧栏：hsl(219 60% 27%)
细线：hsl(220 13% 91%)

正文：Geist Sans 14/1.55
H1：Geist Sans 28/1.2（营销页可用 Instrument Serif）
数字：Geist Mono + tabular-nums

按钮：h-8/h-9 rounded bg-ink text-white
卡片：rounded border border-hairline bg-surface p-5，不加阴影
输入：h-8/h-9 rounded border-hairline bg-surface，focus 只变边框和底色，不加外发光
选择器：PortalDropdown 保留搜索和 portal 能力，但 picker 面板使用管理表格风格
```
