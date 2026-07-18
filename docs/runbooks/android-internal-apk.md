# Android 内测安装包 Runbook

## 当前状态

- Android 原生工程位置：`mobile-shell/android/`
- App 壳配置位置：`mobile-shell/capacitor.config.ts`
- App 加载入口：`/mobile-app`
- 默认加载地址：`http://localhost:3100/mobile-app`
- debug APK 目标路径：`mobile-shell/android/app/build/outputs/apk/debug/app-debug.apk`

## 构建前置条件

1. 安装 Android Studio 或 Android SDK。
2. 确认 Java 17 可用。
3. 配置 Android SDK 路径：

   ```bash
   export ANDROID_HOME=$HOME/Library/Android/sdk
   ```

   或写入 `mobile-shell/android/local.properties`：

   ```properties
   sdk.dir=/Users/qianqian/Library/Android/sdk
   ```

4. 确认 App 要连接的服务地址。

## debug APK 构建

局域网测试：

```bash
cd /Users/qianqian/Develpoment/jincheguan/mobile-shell
JCG_MOBILE_SERVER_URL=http://电脑局域网IP:3100 npm run sync
npm run build:android:debug
```

公网/测试环境：

```bash
cd /Users/qianqian/Develpoment/jincheguan/mobile-shell
JCG_MOBILE_SERVER_URL=http://公网IP或测试域名 npm run sync
npm run build:android:debug
```

构建成功后，APK 在：

```bash
/Users/qianqian/Develpoment/jincheguan/mobile-shell/android/app/build/outputs/apk/debug/app-debug.apk
```

## Android 手机安装

1. 把 `app-debug.apk` 发送到 Android 手机。
2. 手机上打开 APK。
3. 如系统提示，允许当前来源安装未知应用。
4. 安装完成后打开“云车管”。
5. 输入测试账号登录。

## 真机验收清单

- 能安装 APK。
- 打开 App 后能看到登录页。
- 登录成功后进入 `/mobile-app`。
- 退出登录后再次进入需要重新登录。
- 能查看商品/库存。
- 能进入采购入库，并触发相机/相册权限。
- 拍照或扫码识别后能进入待入库流程。
- 能查看销售出库、车辆状态、财务和报表。
- 断网或服务器不可达时，有可理解的失败表现。

## 当前阻塞项

- 缺少手机可访问的公网 IP、域名或确认的局域网测试地址。
- 缺少真实测试账号，无法验证登录后的完整业务闭环。
- 当前机器未检测到 Android SDK 路径，debug APK 构建会失败；需要安装 Android Studio/SDK 或配置 `ANDROID_HOME` / `local.properties`。
- 缺少正式 release 签名证书；当前阶段只适合 debug 内测包。
