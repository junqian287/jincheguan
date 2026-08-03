# GitHub 项目恢复快照

## 用途

`recovery/jincheguan-local-recovery-2026-08-03.tar.gz` 是在不保留外部备份的前提下，为重建本机开发环境准备的 GitHub 恢复快照。

该归档包含不能仅靠重新安装依赖恢复的本地状态：

- 根目录 `.env` 与 `frontend/.env.local`
- Android release keystore 及对应钥匙串密码
- 2026-05-19 与 2026-08-03 PostgreSQL 逻辑备份、校验和及元数据
- 2026-08-03 本地 MinIO 数据快照
- Vercel 项目关联信息
- 当前 Android SDK 本机路径配置

`node_modules`、Python 虚拟环境、Next.js、Gradle、Xcode 和 Capacitor 构建产物未纳入归档，因为它们可以由源码和依赖清单重新生成。

## 安全边界

归档中的凭据和业务数据可以直接读取，没有额外加密层。仓库必须保持 Private，并严格限制协作者权限。任何凭据轮换后都应重新生成快照，旧凭据应同步失效。

## 完整性

对应校验文件：`recovery/jincheguan-local-recovery-2026-08-03.tar.gz.sha256`。

恢复前在仓库根目录执行：

```bash
shasum -a 256 -c recovery/jincheguan-local-recovery-2026-08-03.tar.gz.sha256
mkdir -p ./recovery-extracted
tar -xzf recovery/jincheguan-local-recovery-2026-08-03.tar.gz -C ./recovery-extracted
```

先阅读解压后的 `RECOVERY_MANIFEST.txt`，再按新机器路径恢复配置。PostgreSQL 备份可交给 `scripts/restore_postgres.sh`；MinIO 快照应在目标 MinIO 停止写入后恢复。
