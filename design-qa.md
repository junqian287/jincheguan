# 云车管 Android 下载页设计 QA

日期：2026-08-01
范围：公开下载页 `/download`、官网入口、APK 下载接口、桌面端与手机端响应式布局

## 视觉基线

- 现有官网首屏：`docs/audits/download-page-2026-08-01/source-home.png`
- 下载页桌面首屏：`docs/audits/download-page-2026-08-01/implementation-desktop-viewport-v1.png`
- 同视口联合对照：`docs/audits/download-page-2026-08-01/comparison-source-implementation-v1.png`
- 对照视口：`1440×900` CSS 像素；截图可视区域为 `1430×894/900` 像素。
- 对照结论：保留了官网白色画布、黑色主按钮、品牌蓝标识、克制圆角、细边框、大标题层级和留白节奏；下载卡片只承载二维码、版本和包名，没有引入新的视觉体系。

## 手机端证据

- 首屏与主下载按钮：`docs/audits/download-page-2026-08-01/implementation-mobile-viewport-v1.png`
- 华为安装说明：`docs/audits/download-page-2026-08-01/implementation-mobile-install-v1.png`
- 安装失败排查：`docs/audits/download-page-2026-08-01/implementation-mobile-troubleshooting-v1.png`
- 测试视口：`390×844` CSS 像素。
- 布局检查：文档宽度 `380px`、视口宽度 `390px`，无横向溢出；下载按钮、二维码、步骤卡片和长 SHA-256 摘要均可读。

## 点击与文件验证

- 官网桌面导航中的“下载 App”实际点击后进入 `http://localhost:3100/download`。
- 桌面端和 `390×844` 手机端分别点击主下载按钮，均捕获到真实浏览器下载事件，页面保持在下载页。
- 下载接口返回 `200 OK`、`application/vnd.android.package-archive` 和附件文件名 `yuncheguan-android-v1.0.0.apk`。
- 下载文件大小为 `5,754,400` 字节。
- 下载文件 SHA-256 为 `87d367e13bacc588c19315e9aaa5934722fd608377cd82eb6653cb2e4434bda6`，与 release APK 一致。
- 下载页控制台 error 日志为 0。

## 内容完整性

- 显示版本、发布日期、文件大小、最低 Android 版本、包名和正式签名状态。
- 明确支持华为及主流 Android 手机、不依赖 Google 服务、不需要应用商店。
- 包含华为安装四步说明。
- 包含旧测试包签名冲突、安装包解析失败和外部来源安装权限三类处理方法。
- 包含 APK SHA-256 和签名证书 SHA-256，二维码指向正式域名下载页。

## 工程验证

- `npm run lint`：通过。
- `npx tsc --noEmit`：通过。
- `npm test`：178/178 通过。
- `npm run build`：通过，`/download` 静态生成，`/downloads/android/latest` 动态下载接口生成。
- `git diff --check`：通过。

final result: passed

## 2026-08-02 Stitch 风格重构复验

范围：公开下载页 `/download` 的品牌首屏、Android 主下载动作、多端预留入口、安装说明与发布文件校验。

### 设计输入与视觉对照

- 用户参考图：`docs/audits/download-page-2026-08-02/source-reference.png`。
- Stitch 项目：`云车管 App 下载页`（项目 `1700066037109985100`）；桌面画面 `4ccbc5a75f3d4af1a2037200088061b9`，移动画面 `6fefc23846a94b5d953c33d6b36bf744`。
- Stitch 设计稿：`docs/audits/download-page-2026-08-02/stitch-desktop.png`、`docs/audits/download-page-2026-08-02/stitch-mobile.png`。
- 实现截图：`docs/audits/download-page-2026-08-02/implementation-desktop-final.png`、`docs/audits/download-page-2026-08-02/implementation-mobile-final.png`。
- 同视口联合对照：`docs/audits/download-page-2026-08-02/comparison-desktop-final.png`；参考图去除浏览器栏后按 `1440×900` 等比例裁切，实现截图可视区域为 `1430×894`。
- 对照结论：实现延续参考图的纯色品牌主场、居中品牌与主动作、发布信息条和圆形平台矩阵；色彩替换为云车管品牌蓝，文案与发布数据均使用项目真实内容。首轮复验发现桌面平台文字落在首屏边缘，收紧大屏首屏纵向节奏后复验通过。

### 响应式与交互

- `390×844` 手机视口中二维码自动隐藏，标题、Android 下载按钮和版本信息保持单列；文档宽度与视口客户端宽度均为 `380px`，无横向溢出。
- Android、iOS、HarmonyOS、Windows、macOS、Web 管理端六个入口完整呈现；Android 与 Web 可用，另外四项以不可点击的“筹备中 / 规划中”状态预留。
- 浏览器确认主下载入口唯一且指向 `/downloads/android/latest`；页面含 3 个 Android 下载入口、3 个 Web 登录入口、4 个禁用平台入口，控制台 error 为 0。
- 下载接口返回 `200 OK`、APK MIME、附件文件名和 `5,754,400` 字节；下载文件 SHA-256 为 `87d367e13bacc588c19315e9aaa5934722fd608377cd82eb6653cb2e4434bda6`。

### 工程验证

- `npx tsc --noEmit`：通过。
- `npm run lint`：通过。
- `npm test`：178/178 通过。
- `npm run build`：通过；`/download` 静态生成，`/downloads/android/latest` 动态接口生成。
- 目标文件 `git diff --check`：通过。

final result: passed
