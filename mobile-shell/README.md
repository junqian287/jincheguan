# 云车管 Android 客户端壳

此目录使用 Capacitor 7 打包 `https://comebike-erp.com/mobile-app`。业务数据、登录、库存与单据全部来自云车管后端，App 不在本地复制业务数据库。

## 兼容范围

- Android 6.0（API 23）及以上
- Android 15（API 35）目标版本
- 华为、小米、OPPO、vivo、荣耀及其他标准 Android 设备
- 不依赖 Google Play Services、Firebase 或 Google 账号
- 仅支持 HTTPS 正式服务；release 包关闭 WebView 调试和明文 HTTP

## 开发调试

先启动前端，再将本机局域网地址同步进 debug 壳：

```bash
cd frontend
npm run dev

cd ../mobile-shell
JCG_MOBILE_SERVER_URL=http://电脑局域网IP:3100 npm run sync
npm run build:android:debug
```

## 正式构建

release 构建必须提供独立签名证书。证书和密码不提交到 Git：

```bash
cd mobile-shell
npm run sync:release

export JCG_RELEASE_STORE_FILE=/absolute/path/to/release.jks
export JCG_RELEASE_STORE_PASSWORD='...'
export JCG_RELEASE_KEY_ALIAS='jincheguan'
export JCG_RELEASE_KEY_PASSWORD='...'
npm run build:android:release
```

构建产物位于：

```text
android/app/build/outputs/apk/release/app-release.apk
```

正式包安装前应校验 SHA-256，并在至少一个 API 23 模拟器和一台实体 Android／华为手机上完成登录、库存查看、销售出库、权限切换与相机授权测试。
