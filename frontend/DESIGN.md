# ComeBike ERP — Design System

> 面向 AI agents & designers 的可执行设计规范。本项目从 2025-Q2 起遵循本文档重构。

## 1. Visual Theme & Atmosphere

**品格关键词**：editorial、technical、quiet-luxury、information-dense、keyboard-first。

**灵感矩阵**：
- 骨架/密度 ← **Linear**（紧凑行高、hairline、单一 accent）
- 精度/字重 ← **Vercel**（Geist、黑白精确、微动效）
- 标题/排版 ← **Notion**（serif display headings 作为品质锚）
- Accent ← **Claude**（terracotta 暖陶色——脱离商务蓝套路）
- 留白/节奏 ← **Apple**（generous breathing room）

**整体布局策略**：`layered light sidebar + light canvas`——应用内导航使用低对比浅色侧栏，主内容区继续保持暖白画布。登录/注册等品牌叙事页可保留深色 editorial rail。

---

## 2. Color Palette & Roles

### Canvas（主内容区）

| Token | Value | 角色 |
|---|---|---|
| `--canvas` | `hsl(30 20% 99%)` | 页面主背景（偏暖的 off-white，非纯白） |
| `--surface` | `hsl(0 0% 100%)` | 卡片/表格背景 |
| `--surface-muted` | `hsl(30 15% 97%)` | 次级容器、表头行 |
| `--ink` | `hsl(220 14% 10%)` | 主文本（不用纯黑） |
| `--ink-muted` | `hsl(220 9% 40%)` | 次级文本 |
| `--ink-subtle` | `hsl(220 6% 58%)` | 提示/placeholder |
| `--hairline` | `hsl(220 13% 91%)` | 发丝分隔线（1px） |
| `--hairline-strong` | `hsl(220 13% 85%)` | 强分隔 |

### Rail（侧栏 / 深色面）

| Token | Value | 角色 |
|---|---|---|
| `--rail` | `hsl(222 20% 7%)` | 侧栏主背景 |
| `--rail-elevated` | `hsl(222 18% 10%)` | 侧栏卡片 |
| `--rail-ink` | `hsl(0 0% 96%)` | 侧栏主文本 |
| `--rail-ink-muted` | `hsl(220 10% 62%)` | 侧栏次级 |
| `--rail-hairline` | `hsl(220 10% 18%)` | 侧栏分隔 |

### App Sidebar（应用内浅色导航）

| Token | Value | 角色 |
|---|---|---|
| `--sidebar` | `hsl(205 8% 94%)` | 应用侧栏背景，低对比浅灰 |
| `--sidebar-active` | `hsl(0 0% 100%)` | 当前项 / 浮起层 |
| `--sidebar-hover` | `hsl(205 10% 90%)` | 悬停态 |
| `--sidebar-ink` | `hsl(220 14% 16%)` | 侧栏主文本 |
| `--sidebar-ink-muted` | `hsl(220 7% 39%)` | 次级文本 |
| `--sidebar-hairline` | `hsl(210 10% 84%)` | 分隔线 / 内联层级线 |

### Accent — Terracotta（核心品牌色）

| Token | Value | 角色 |
|---|---|---|
| `--accent` | `hsl(14 65% 52%)` | 主强调（按钮、active、重要数据） |
| `--accent-hover` | `hsl(14 70% 47%)` | 悬停 |
| `--accent-ink` | `hsl(0 0% 100%)` | 在 accent 上的文本 |
| `--accent-wash` | `hsl(14 70% 96%)` | 低饱和底（标签、选中态底色） |
| `--accent-ring` | `hsl(14 65% 52% / 0.25)` | focus ring |

### Semantic（克制使用）

| Token | Value | 角色 |
|---|---|---|
| `--success` | `hsl(155 45% 40%)` | 成功/上行 |
| `--warning` | `hsl(35 85% 50%)` | 警告 |
| `--danger` | `hsl(2 70% 52%)` | 错误/下行 |
| `--info` | `hsl(210 70% 50%)` | 信息 |

每个 semantic 也有对应的 `-wash` 低饱和底（`hsl(X Y% 96%)`）。

---

## 3. Typography

**字体族**（通过 `next/font/google` 接入）：

| 用途 | 字体 | CSS var |
|---|---|---|
| Sans body | **Geist Sans** | `--font-sans` |
| Display（H1/品牌） | **Instrument Serif** | `--font-display` |
| Mono（数字/编号/代码） | **Geist Mono** | `--font-mono` |
| Fallback CJK | "PingFang SC", "Microsoft YaHei", system-ui | — |

### Hierarchy

| Level | Font | Size | Weight | Line | Tracking |
|---|---|---|---|---|---|
| Display (marketing hero) | Instrument Serif | 64px / 80px | 400 | 1.05 | -0.02em |
| H1 (page title) | Instrument Serif | 40px | 400 | 1.1 | -0.015em |
| H2 (section) | Geist Sans | 22px | 600 | 1.25 | -0.01em |
| H3 (card title) | Geist Sans | 15px | 600 | 1.3 | -0.005em |
| Body | Geist Sans | 14px | 400 | 1.55 | 0 |
| Body-sm | Geist Sans | 13px | 400 | 1.5 | 0 |
| Caption / Label | Geist Sans | 11px | 500 | 1.4 | +0.08em UPPERCASE |
| Metric (数字) | Geist Mono | — | 500 | 1.1 | -0.01em tabular-nums |

**规则**：
- H1 永远用 serif；H2/H3 永远用 sans。这个**对比**是品质感的关键。
- 所有金额、日期、编号、百分比、计数——**一律用 Geist Mono + tabular-nums**。
- 小标签（"今日待办"、"库存风险"之类）**一律用大写字母 + 字间距 +0.08em**（editorial 杂志质感）。

---

## 4. Components

### Button

- **Primary**：`bg-ink text-white`，高度 36px，圆角 6px，`font-medium`，hover 轻微提亮 + `shadow-[0_1px_0_inset_rgba(255,255,255,0.08)]`
- **Accent**：同上但底色为 `--accent`
- **Ghost**：`text-ink-muted hover:bg-surface-muted hover:text-ink`
- **Icon-only**：32px 正方形，圆角 6px
- 所有按钮：**active 时 scale-[0.98]**，transition 120ms

### Card

- 底色 `--surface`，1px `--hairline` 边框，圆角 10px
- **无阴影**（Linear 派）或极弱阴影 `0 1px 2px rgba(0,0,0,0.04)`
- 内边距 20px（紧凑）/ 28px（宽松）

### Input

- 高度 36px，圆角 6px，1px `--hairline` 边框
- 背景 `--surface`，focus 时边框切到 `--ink`，ring `--accent-ring`
- Placeholder `--ink-subtle`

### Table

- 表头 `--surface-muted` 底 + 11px UPPERCASE tracking
- 行间 1px `--hairline` 底边线（不是整行边框）
- 行高 44px（紧凑）或 52px（带状态）
- 所有数字列右对齐 + Geist Mono

### Sidebar (App)

- 背景 `--sidebar`，宽 252px
- 导航项高度 32px，圆角 6px，horizontal padding 10px
- Active：`--sidebar-active` 白色浮起面 + 左侧 2px accent 条
- Icon 16px，间距 10px
- 分组标题：11px UPPERCASE +0.08em，`--sidebar-ink-subtle`，上下 margin
- 分组使用内联展开层级，子项缩进并带 1px `--sidebar-hairline` 竖向引导线

---

## 5. Layout & Spacing

**Spacing scale**（4px base）：`4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 56 / 80`

**页面容器**：
- Max content width 1440px
- 左右 padding：`px-8 lg:px-12`
- 页面 top padding：`pt-10`（给 H1 呼吸）
- Section 之间：`space-y-10` 或 `space-y-14`

**网格**：12 column，gap 24px。

**原则**：
- 大面积留白好过塞满
- 同一页面最多 1 个 accent 色块（否则视觉降级）
- 信息分组用**空间间隔**代替 divider（可能时）

---

## 6. Elevation

极简阴影系统（大部分时候用 hairline 代替）：

| Token | Value | 场景 |
|---|---|---|
| `shadow-hair` | inset 0 0 0 1px `--hairline` | 默认卡片 |
| `shadow-xs` | `0 1px 2px rgb(0 0 0 / 0.04)` | 弱提升 |
| `shadow-sm` | `0 2px 8px -2px rgb(0 0 0 / 0.05), 0 1px 3px rgb(0 0 0 / 0.04)` | 悬浮卡片 |
| `shadow-md` | `0 8px 24px -6px rgb(0 0 0 / 0.08), 0 4px 10px -4px rgb(0 0 0 / 0.05)` | Popover / Modal |
| `shadow-lg` | `0 20px 48px -12px rgb(0 0 0 / 0.15), 0 8px 20px -8px rgb(0 0 0 / 0.08)` | Dialog |

---

## 7. Motion

- 默认 timing：`cubic-bezier(0.16, 1, 0.3, 1)`（premium ease-out）
- 默认时长：140ms（小元素）/ 220ms（容器）/ 320ms（面板进出）
- Hover：仅做轻微 opacity/background 变化，**不要位移**（除非 affordance 需要）
- Active：`scale-[0.98]`
- Loading：`animate-pulse` 或 shimmer（骨架屏）
- 尊重 `prefers-reduced-motion`

---

## 8. Do / Don't

### Do
- 所有数字 → Geist Mono + tabular-nums
- 所有页面标题 → Instrument Serif
- 小标签 → 11px UPPERCASE +0.08em
- 一页最多 1 种 accent 用法
- 优先用 hairline + spacing 划分信息，少用阴影
- 中文数字/金额前后加小空格缓冲

### Don't
- 不要用多彩色渐变（廉价）
- 不要多层叠加玻璃拟物
- 不要用纯黑 `#000` 或纯白 `#fff` 作大面积底（用微暖偏移）
- 不要让文字尺寸 < 12px（除非 UPPERCASE label）
- 不要在同一视图用超过 2 种字号层级之外的字号

---

## 9. Agent Prompt Quick Reference

```
Canvas bg: hsl(30 20% 99%)
Ink:       hsl(220 14% 10%)
Accent:    hsl(14 65% 52%)  ← terracotta
Sidebar:   hsl(205 8% 94%)
Hairline:  hsl(220 13% 91%)

Body font: Geist Sans 14/1.55
Display:   Instrument Serif 40/1.1 for H1
Mono:      Geist Mono tabular-nums for all numbers

Button:    h-9 rounded-md bg-ink text-white hover:shadow-inset
Card:      rounded-[10px] border border-hairline bg-surface p-6
Input:     h-9 rounded-md border-hairline focus:border-ink
```
