# 云车管移动客户端壳

这个目录只承载 Android App 壳。业务页面仍在 `frontend` 中开发，App 壳加载 `/mobile-app`。

## 开发调试

首次生成 Android 工程：

```bash
cd mobile-shell
npm install
npx cap add android
```

本仓库已经生成 `android/` 工程。后续不需要重复执行 `npx cap add android`，除非删除 Android 工程后重建。

1. 在 `frontend` 启动开发服务：

   ```bash
   cd ../frontend
   npm run dev
   ```

2. 手机和电脑连接同一个 Wi-Fi。
3. 设置局域网地址并同步 Android：

   ```bash
   cd ../mobile-shell
   npm install
   JCG_MOBILE_SERVER_URL=http://电脑局域网IP:3100 npm run sync
   npm run open:android
   ```

开发包加载 `http://电脑局域网IP:3100/mobile-app`，改前端代码后刷新 WebView 即可看到变化。

## 构建 debug APK

构建前需要本机安装 Android Studio 或 Android SDK，并配置 SDK 路径：

```bash
export ANDROID_HOME=$HOME/Library/Android/sdk
```

或者在 `android/local.properties` 中写入：

```properties
sdk.dir=/Users/qianqian/Library/Android/sdk
```

同步配置后构建：

```bash
cd mobile-shell
npm run sync
npm run build:android:debug
```

debug APK 生成路径：

```bash
mobile-shell/android/app/build/outputs/apk/debug/app-debug.apk
```

## 测试和正式环境

测试包使用测试域名：

```bash
JCG_MOBILE_SERVER_URL=https://test.example.com npm run sync
```

正式包使用正式域名：

```bash
JCG_MOBILE_SERVER_URL=https://正式域名 npm run sync
```

确认类业务操作仍由后端和服务器数据库处理，App 本地不保存正式库存、单据、财务数据。

## 当前注意事项

- 默认配置仍是 `http://localhost:3100/mobile-app`，只适合模拟器或开发机，不适合员工手机直接使用。
- 给真实手机安装测试前，必须把 `JCG_MOBILE_SERVER_URL` 设置为手机可访问的公网 IP、域名或同 Wi-Fi 局域网 IP。
- 没有正式签名证书前，只构建 debug APK；正式客户分发前需要 release 签名和版本策略。
