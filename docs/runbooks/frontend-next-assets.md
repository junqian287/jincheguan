# Next.js 开发页面样式丢失排障

## 现象

- 页面能返回业务 HTML，但呈现为浏览器默认样式。
- 导航、桌面/移动结构同时裸露，按钮和表单失去布局。
- `/_next/static/css/app/layout.css`、`main-app.js` 等开发态资源返回 404。

## 已确认原因

运行中的 `next dev` 会持有开发态资源清单。如果同时运行 `next build`，且两者共用 `.next`，生产构建会把开发态 CSS/JS 替换为带哈希的生产文件；开发服务仍引用旧文件，因此页面只剩无样式 HTML。

本问题曾在 2026-07-20 和 2026-07-21 两次复现。第二次确认的时间线是：业务前端开发服务 14:58 启动，生产构建 15:11 写入 `.next/BUILD_ID`，随后开发态 CSS 和脚本请求全部变为 404。

## 永久防护

业务前端和平台后台的 `next.config.mjs` 均按运行阶段隔离输出目录：

- `next dev` 使用 `.next-dev`
- `next build` 和 `next start` 使用 `.next`

两套目录都已加入 `.gitignore`。不要删除这项隔离，也不要把开发目录改回 `.next`。

## 检查与恢复

先确认静态资源是否失败：

```bash
curl -I http://localhost:3100/login
lsof -nP -iTCP:3100 -sTCP:LISTEN
```

当前配置下，重新启动 `npm run dev` 会从 `.next-dev` 生成开发资源，不需要删除生产 `.next`。如果页面仍引用旧资源，停止旧的开发进程后再启动：

```bash
cd frontend
npm run dev
```

平台后台使用相同处理方式，端口为 `3200`、目录为 `admin-frontend`。
