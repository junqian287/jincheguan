# 2026-07-06 Android 内测安装包交付推进计划

## 目标

推进金车管 Android 内测安装包交付准备：生成 Android 原生工程，检查 Capacitor/Android 构建环境，尝试打 debug APK，并整理安装说明、真机验收清单和剩余阻塞项。

## 安全边界

- 不改生产数据。
- 不改库存、采购、销售、财务等高风险业务规则。
- 不绕过登录、权限或后端校验。
- 不硬编码账号密码、签名证书或假公网地址。
- 不提交代码、不推送远程、不发布线上。
- 遇到公网地址、测试账号、签名证书、Android SDK/Android Studio 授权等缺口时，记录为阻塞项，并继续推进不依赖它的事项。

## 执行步骤

1. 记录当前仓库和移动壳基线。
2. 检查 Node/npm、Java、Android SDK、Capacitor 自检结果。
3. 生成 `mobile-shell/android/` 原生工程。
4. 同步 Capacitor 配置，保持 App 加载 `/mobile-app`。
5. 尝试构建 debug APK。
6. 若构建成功，记录 APK 路径；若失败，记录失败原因和下一步。
7. 补充 Android 安装说明、真机验收清单和阻塞项。
8. 运行可用的前端验证和 diff 检查。
9. 更新 `docs/AI_LOG.md`。

## 当前已知风险

- 目前没有用户确认的公网 IP/域名，打出的包可能只能作为工程/本地调试包，不能保证员工手机在外网直接使用。
- 目前没有测试账号，不能验证真实登录成功后的完整业务闭环。
- 初始检查未发现 `ANDROID_HOME` / `ANDROID_SDK_ROOT` 环境变量，可能需要 Android Studio 或 Android SDK 配置后才能完成本机打包。
