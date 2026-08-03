# 云车管 Android 第一版设计 QA

日期：2026-07-31
范围：Stitch 终版 P01–P16、Android 移动端实现、原生 WebView 与发布 APK

## 视觉基线

- Stitch 全画布：`docs/audits/stitch-android-implementation-2026-07-31/00-stitch-canvas-overview.png`
- Stitch 终版页面组：`docs/audits/stitch-android-implementation-2026-07-31/01-stitch-all-screens-fit.png`
- Stitch 终态页面组：`docs/audits/stitch-android-implementation-2026-07-31/02-stitch-terminal-groups.png`
- 对照原则：保留白色卡片、浅灰画布、细描边、克制蓝色、Material Symbols、五项权限化底部导航和手机单列信息密度。

## 实现证据

- 浏览器登录：首页、库存、报表、业务中心、我的和全部业务子页使用真实本地后端。
- Android 模拟器：`320×640`、API 35、标准 arm64 Google APIs 系统镜像。
- 原生登录：首页：`docs/audits/android-app-qa-2026-07-31/emulator-home.png`
- 原生库存与详情：
  - `docs/audits/android-app-qa-2026-07-31/emulator-stock.png`
  - `docs/audits/android-app-qa-2026-07-31/emulator-stock-detail.png`
- 原生销售出库：`docs/audits/android-app-qa-2026-07-31/emulator-stock-out-step-1.png`
- 原生员工与分权：
  - `docs/audits/android-app-qa-2026-07-31/emulator-users.png`
  - `docs/audits/android-app-qa-2026-07-31/emulator-user-permissions.png`
- 发布包断网兜底：`docs/audits/android-app-qa-2026-07-31/emulator-release-offline-fallback.png`

## 对照历史

### V0：功能和视觉落地

- 用当前系统真实权限、库存、仓库、客户、账户和员工数据替换 Stitch 中的演示信息。
- 将首页、业务中心、库存、报表、我的做成独立顶层页面。
- 销售出库按客户、车辆、收款与上牌、确认、成功拆成明确步骤。
- 员工页支持 5 类角色和 15 项权限逐项授权，不把产品做成“老板专属版”。

### V1：联合对照

- 对照图：`docs/audits/android-app-qa-2026-07-31/comparison-mine-stitch-v1.png`
- 通过项：整体层级、卡片比例、底部导航、色彩、边框、留白和触控密度与 Stitch 一致。
- 有意差异：
  - 不使用虚构头像、公司、账号、环境或权限。
  - “我的”展示当前登录员工和真实 `15/15` 权限。
  - 版本文案使用“云车管 Android 客户端 · 第一版”。

### V2：原生环境修正

- 修复 Capacitor 原生返回监听兼容性，Android 返回键可回退页面。
- 商品图片不可访问时改用真实图标库的车型图标，避免破图。
- 路由切换回到页面顶部。
- 相机声明改为可选硬件，不因无相机设备被排除。
- 增加正式服务无法连接时的品牌化错误页和重试入口，替代系统 WebView 错误页。

## 功能与安全检查

- 权限：底部导航、业务入口、成本和员工管理均按当前账号权限过滤。
- 库存：显示真实仓库、SKU、库存数量、成本权限和车架号明细。
- 销售：使用真实客户、车辆、SKU、车架号、账户和幂等提交接口；测试过程未提交业务单据。
- 发布：release 关闭明文 HTTP、混合内容和 WebView 调试；不依赖 Google Play Services 或 Firebase。
- 安装：`minSdk 23`、`targetSdk 35`、标准 APK，支持直接分发安装。
- 签名：v1、v2、v3、v4 均验证通过；证书 SHA-256 为 `18:64:8D:83:46:55:6A:11:F4:89:7E:79:B0:46:BD:E2:67:95:DC:99:DE:0B:FA:C1:6E:C6:77:B9:B1:BA:19:1A`。

## 验证结果

- 前端：ESLint 通过；176/176 测试通过；Next.js 生产构建通过。
- Android：Gradle 单元测试与 lint 通过；签名 release 构建通过。
- 模拟器：安装、冷启动、登录、底部导航、库存详情、销售出库入口、员工权限、Android 返回键均通过。
- 稳定性：核心流程未出现崩溃、ANR 或原生致命异常。

final result: passed
