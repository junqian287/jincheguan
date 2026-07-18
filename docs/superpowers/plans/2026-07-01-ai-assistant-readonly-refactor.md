# AI助手只读查询重构计划

> **For qianqian:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan step-by-step.

**Goal:** 将 AI助手从“多功能但不稳定的写入代理”重构为“稳定可用的只读查询助手”，保留产品名“AI助手”，现阶段只支持对话查询，不保留旧写入执行链路。

**Architecture:** 后端保留 `/api/v1/assistant/messages` 和 `/api/v1/assistant/runs`，新增轻量只读查询 service，复用现有库存、商品、车辆状态查询服务；前端保留 AI助手入口，改为纯文本对话查询面板。删除入库、草稿、知识库写入、工具网关、图编排等旧 AI 写入代码。

**Tech Stack:** FastAPI, SQLAlchemy async, React, TypeScript, Vitest/source tests, pytest.

## Acceptance Criteria

1. 用户看到的名称仍是“AI助手”，不能改成“查询助手”。
2. AI助手现阶段只支持只读查询；入库、出库、创建、修改、删除、确认、收款、付款等写入意图必须被明确拒绝。
3. 用户可以在 AI助手里用自然语言查询库存、商品信息、车辆状态，不需要进入“库存”页面。
4. 后端不再暴露旧 AI 写入入口：`/assistant/stock-in/prepare`、`/assistant/drafts/*`、`/assistant/knowledge` 等必须不可用。
5. 前端 AI助手不再包含拍照识别、入库草稿、确认写入、知识库维护等旧功能入口。
6. 仓库里不保留旧 AI 写入执行链路代码；保留的 assistant 代码必须能解释为只读查询、对话展示或运行审计。
7. 本地最窄验证通过：新增后端只读边界测试、前端 assistant source tests、相关 lint/test。

## Tasks

### 1. Lock Read-Only Contract With Tests

- [ ] Add backend tests for:
  - [ ] `/assistant/messages` rejects write requests without creating business records.
  - [ ] legacy write routes return 404/405.
  - [ ] inventory query still returns usable data.
- [ ] Add frontend tests for:
  - [ ] visible naming remains `AI助手`.
  - [ ] API module exposes only messages/runs.
  - [ ] assistant panel has no file upload, draft, stock-in prepare, or knowledge management hooks.
- [ ] Run the new tests once before implementation and confirm they fail for the expected old-code reasons.

### 2. Replace Backend Assistant Runtime

- [ ] Create a lightweight read-only assistant query service.
- [ ] Simplify assistant contracts to read-only intents and replay types.
- [ ] Replace assistant router with `/messages` and `/runs` only.
- [ ] Refuse write-like messages with clear user-facing copy.
- [ ] Reuse existing read-only query services for inventory, product, and vehicle status.
- [ ] Remove old AI write chain files: stock-in agent, draft services, tool gateway, graph/router/tools/workflows, legacy stock-in/draft/knowledge contracts.

### 3. Replace Frontend Assistant UI

- [ ] Replace `AssistantStockInPanel` with a simple `AssistantPanel`.
- [ ] Remove upload, draft, stock-in, confirmation, and knowledge management UI.
- [ ] Keep `compact` mode for the app shell assistant surface.
- [ ] Update assistant page and app layout imports.
- [ ] Simplify assistant API/types to messages and runs.

### 4. Verify And Document

- [ ] Run targeted backend pytest.
- [ ] Run targeted frontend tests or lint.
- [ ] Search for old write-chain terms under assistant code and remove remaining executable references.
- [ ] Append concise entry to `docs/AI_LOG.md`.
