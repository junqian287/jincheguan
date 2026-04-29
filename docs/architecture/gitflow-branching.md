# 单主干分支策略

> 文件名暂时保留 `gitflow-branching.md`，是为了兼容已有链接；当前项目已经不再采用 Gitflow。

## 当前决策

当前仓库只长期保留一个分支：

- `main`

本地和远程都不再长期保留：

- `develop`
- `feature/*`
- `release/*`
- `hotfix/*`

原因很直接：当前项目主要是单人或小范围协作，Gitflow 会增加分支切换、合并、回同步成本。现在更重要的是让 `main` 始终代表最新可运行状态。

## 核心原则

- `main` 是唯一长期主线。
- 所有正式代码最终都进入 `main`。
- 每次提交前必须先跑必要检查。
- 不把半成品长期留在远程分支。
- 如果临时开分支，完成后立即合回 `main` 并删除。

## 日常开发流程

### 小改动

适合文档、小修、小 UI 调整、配置修正。

```bash
git switch main
git pull --ff-only origin main
```

完成修改后：

```bash
python3 scripts/check_docs.py
python3 scripts/check_boundaries.py
python3 scripts/generate_docs.py --check
```

如果改到前端：

```bash
cd frontend
npm run lint
npm run build
```

如果改到后端：

```bash
cd backend
source .venv/bin/activate
pytest -q
```

检查通过后提交：

```bash
git add -A
git commit -m "说明这次改了什么"
git push origin main
```

### 大改动

适合重构、跨模块功能、大量文件调整。

可以临时从 `main` 拉一个本地分支：

```bash
git switch main
git pull --ff-only origin main
git switch -c work/short-description
```

完成后合回：

```bash
git switch main
git merge --ff-only work/short-description
git branch -d work/short-description
git push origin main
```

临时分支只用于保护本地工作过程，不作为长期分支模型。

## 上线前

上线前不再创建 `release/*` 分支。直接在 `main` 上做发布前检查：

```bash
python3 scripts/check_docs.py
python3 scripts/check_boundaries.py
python3 scripts/generate_docs.py --check
cd frontend && npm run lint && npm run build
cd ../backend && source .venv/bin/activate && pytest -q
```

如果需要验证全 Docker：

```bash
docker compose --profile full up -d --build
```

发布完成后可以打标签：

```bash
git tag v1.0.0
git push origin v1.0.0
```

## 线上紧急修复

线上紧急修复也直接基于 `main`。

```bash
git switch main
git pull --ff-only origin main
```

修复、验证、提交、推送：

```bash
git add -A
git commit -m "fix: 修复具体问题"
git push origin main
```

如果这次修复对应一个发布版本，可以打补丁标签：

```bash
git tag v1.0.1
git push origin v1.0.1
```

## GitHub 设置建议

建议只保护 `main`：

- 禁止 force push
- 删除分支时不要删除 `main`
- 如果后续多人协作，再开启 Pull Request 和 CI 必过
- 默认分支保持 `main`

如果未来团队变大，再重新评估是否恢复 `develop` 或 `release/*`。目前不需要。

## 不再使用的旧流程

以下是旧 Gitflow 流程，不再作为本项目默认工作方式：

- `develop`
- `feature/*`
- `release/*`
- `hotfix/*`
- `scripts/gitflow-branch.sh`

如果后续确定长期只用 `main`，可以再删除 `scripts/gitflow-branch.sh`，避免误用。
