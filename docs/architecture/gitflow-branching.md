# `develop` / `main` 双分支策略

## 分支定位

仓库长期保留两个分支：

- `develop`：日常开发和集成分支，允许包含尚未发布的已验证改动。
- `main`：线上稳定分支，每个提交都应当可发布，推送并通过 CI 后会触发生产部署。

不要把日常功能直接提交到 `main`。`main` 只承担发布和线上紧急修复。

## 同步原则

- 正常方向是 `develop` → `main`：开发完成、检查通过后发布。
- 只要 `main` 产生了 `develop` 没有的提交，必须尽快将 `main` 反向合并到 `develop`。
- 反向合并使用普通 merge 保留历史，不要用 rebase 改写已推送的长期分支历史。
- `develop` 和 `main` 都禁止 force push。
- 合并前必须确认工作区干净，并先 `git fetch origin --prune`。

## 日常开发

小改动可以直接在 `develop` 完成：

```bash
git switch develop
git pull --ff-only origin develop
```

跨模块功能或需要独立评审时，从 `develop` 创建短分支：

```bash
./scripts/gitflow-branch.sh feature short-description
```

完成后合回 `develop` 并删除短分支。

## 发布到生产

发布前先确认两个远程分支都是最新状态：

```bash
git fetch origin --prune
git switch develop
git pull --ff-only origin develop
git switch main
git pull --ff-only origin main
git merge --no-ff develop
```

在 `main` 上运行发布前检查：

```bash
python3 scripts/check_docs.py
python3 scripts/check_boundaries.py
python3 scripts/generate_docs.py --check
cd frontend && npm test && npm run lint && npm run build
cd ../backend && .venv/bin/python -m pytest -q
```

检查通过后推送 `main`：

```bash
git push origin main
```

`main` 的 CI 成功后会触发生产部署。推送前应该确认这次操作确实是发布，不要把试验性提交推入 `main`。

## 线上紧急修复

热修复从 `main` 创建：

```bash
./scripts/gitflow-branch.sh hotfix short-description
```

修复验证后先合入 `main` 并发布。发布成功后立即同步回 `develop`：

```bash
git switch develop
git pull --ff-only origin develop
git merge --no-ff main
git push origin develop
```

这一步不能省略，否则后续从 `develop` 发布时可能会覆盖线上修复。

## CI 与部署

- CI 同时检查 `develop` 和 `main` 的 push / pull request。
- `develop` 的 CI 成功只代表开发基线可用，不触发生产部署。
- 生产部署工作流只监听 `main` 的 CI 成功事件。

GitHub 建议：

- 保护 `main`：禁止 force push，要求 CI 通过后才能合并。
- 保护 `develop`：禁止 force push，至少要求 CI 通过。
- 日常开发如果经常从 GitHub 创建分支，可将默认分支设为 `develop`，降低误推 `main` 的概率。
