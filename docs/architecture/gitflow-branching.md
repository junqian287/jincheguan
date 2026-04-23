# Git 分支策略

本项目采用经典 Gitflow 的团队落地版：

- `main`
- `develop`
- `feature/*`
- `release/*`
- `hotfix/*`

目标不是把流程做重，而是把“稳定发布”和“持续开发”分开，避免继续直接在 `main` 上开发。

在这个模型里，真正应该长期存在的只有：

- `main`
- `develop`

`feature/*`、`release/*`、`hotfix/*` 都是临时分支，按需创建，完成后删除，不建议预先创建一批空分支挂在远端。

## 分支职责

### `main`

- 始终保持可发布
- 只接收 `release/*` 或 `hotfix/*` 合并
- 每次正式发布后打版本标签，例如 `v1.4.0`

### `develop`

- 日常开发集成主线
- 所有功能开发默认从这里拉出
- 测试通过后，准备发版时从这里切 `release/*`

### `feature/*`

- 单个功能、单个缺陷修复、单个重构任务
- 统一从 `develop` 拉出，再合回 `develop`
- 命名格式：
  - `feature/inventory-batch-edit`
  - `feature/stock-out-print`
  - `feature/auth-session-hardening`

### `release/*`

- 发版准备分支
- 从 `develop` 拉出
- 允许在上面做：
  - 版本号调整
  - 文案修正
  - 回归修复
  - 发布前配置检查
- 完成后同时合并到：
  - `main`
  - `develop`
- 命名格式：
  - `release/v1.4.0`

### `hotfix/*`

- 线上紧急修复分支
- 必须从 `main` 拉出
- 修完后同时合并到：
  - `main`
  - `develop`
- 命名格式：
  - `hotfix/login-cookie-domain`
  - `hotfix/finance-rounding-error`

## 合并规则

- 禁止直接 push 到 `main`
- 禁止直接 push 到 `develop`
- 所有变更必须通过 Pull Request
- `feature/* -> develop` 推荐使用 `Squash merge`
- `release/* -> main` 使用 `Merge commit`
- `release/* -> develop` 使用 `Merge commit`
- `hotfix/* -> main` 使用 `Merge commit`
- `hotfix/* -> develop` 使用 `Merge commit`
- 不允许 `feature/*` 直接合到 `main`

这样做的原因很直接：

- 功能分支的开发提交通常比较碎，`Squash` 后 `develop` 历史更干净
- 发布分支和热修复分支需要保留边界，`Merge commit` 更容易追踪一次发布或一次线上修复

## 标准流转

### 日常功能开发

```bash
./scripts/gitflow-branch.sh feature stock-in-warehouse-filter
```

开发完成后：

- 发 PR 到 `develop`
- 合并后删除该 `feature/*` 分支

### 发版

```bash
./scripts/gitflow-branch.sh release v1.4.0
```

发版完成后：

1. 将 `release/v1.4.0` 合并到 `main`
2. 在 `main` 打标签 `v1.4.0`
3. 将同一个 `release/v1.4.0` 再合并回 `develop`
4. 删除 `release/v1.4.0`

### 线上热修

```bash
./scripts/gitflow-branch.sh hotfix login-cookie-domain
```

热修完成后：

1. 合并到 `main`
2. 如有必要打补丁标签，例如 `v1.4.1`
3. 再合并回 `develop`
4. 删除 `hotfix/*`

## 版本约定

推荐使用语义化版本：

- `v主版本.次版本.修订号`
- 例如：
  - `v1.4.0`
  - `v1.4.1`

建议约定：

- 新功能发版：增加次版本
- 紧急修复发版：增加修订号
- 破坏性改动：增加主版本

## 仓库内辅助命令

项目已提供统一分支创建脚本：

```bash
./scripts/gitflow-branch.sh feature stock-in-warehouse-filter
./scripts/gitflow-branch.sh release v1.4.0
./scripts/gitflow-branch.sh hotfix login-cookie-domain
```

脚本会自动执行这些规则：

- `feature/*` 从 `develop` 创建
- `release/*` 从 `develop` 创建
- `hotfix/*` 从 `main` 创建
- 创建前要求工作区干净
- 已存在同名本地或远端分支时直接阻止

仅预览而不真正创建时：

```bash
./scripts/gitflow-branch.sh feature stock-in-warehouse-filter --dry-run
```

## GitHub 仓库设置建议

以下需要在 GitHub 仓库设置里完成，这部分不能靠本地 Git 自动替代：

- 为 `main` 开启保护：
  - 禁止直接 push
  - 必须 PR 合并
  - 至少 1 个 review
  - 要求 CI 通过
- 为 `develop` 开启保护：
  - 禁止直接 push
  - 必须 PR 合并
  - 要求 CI 通过
- 启用两种合并方式：
  - `Squash merge`
  - `Merge commit`
- 关闭 `Rebase merge`，避免团队历史风格混乱

关于默认分支：

- 当前建议继续保留 GitHub 默认分支为 `main`
- 团队日常开发统一使用 `develop`
- 如果后续频繁出现 PR 错投到 `main`，再考虑把默认分支切到 `develop`

## 本项目的实际建议

结合当前仓库状态，建议这样落地：

- `main`：只保留“可发布版本”
- `develop`：你的后续二次开发主线
- 需求开发：从 `develop` 开 `feature/*`
- 上线前：从 `develop` 开 `release/*`
- 线上故障：从 `main` 开 `hotfix/*`

这套模型对现在这个项目是合适的，因为：

- 你正在接手别人的代码，先把稳定线和开发线分开更安全
- 项目已经进入持续迭代阶段，不适合继续所有工作都堆在 `main`
- 后端、前端、数据库迁移都在同一仓库里，发版边界需要更清楚
