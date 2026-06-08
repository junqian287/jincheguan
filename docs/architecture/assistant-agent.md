# AI 助手 Agent 架构

这份文档定义金车管 AI 助手的目标架构和新增能力流程。它用于约束后续实现，避免继续把业务能力、工具参数和边界规则塞回一个超大主 Prompt。

## 目标

AI 助手采用分层 Agent 架构：

```text
本地确定性入口
-> 轻量意图路由
-> 模块 Agent
-> Tool Registry
-> Tool Gateway
-> 参数归一化 / 校验 / 缺字段追问
-> 草稿 / 确认状态机
-> 领域 Service 执行
-> 审计 / 回放 / 评测
```

核心原则：

- LLM 负责理解、路由、字段抽取和自然语言回复。
- 后端代码负责工具契约、参数默认值、校验、权限、确认、执行和审计。
- Prompt 不是业务规则存放地；库存、财务、权限、单据状态等规则必须留在所属 service、policy、schema 或测试附近。
- 不通过无限扩展话术库解决工具调用问题。固定参数、默认值和参数兼容应由 Tool Gateway 归一化。
- 写入类业务动作不能让 AI 直接落库，必须进入草稿或待确认状态。
- 多租户数据必须按当前登录用户和公司作用域隔离。
- Agent 每一步必须可追踪、可回放、可测试。

## 参考实践

当前设计借鉴这些行业路径：

- OpenAI Agents SDK：应用掌控 orchestration、tool execution、approvals 和 state。
- Anthropic / Claude：工具 schema 会占上下文，subagent 只加载最少工具，工具按需加载。
- AWS Bedrock Agents：Action Group 定义参数、缺字段追问、Return Control 和用户确认。
- Salesforce Agentforce：LLM 与确定性业务逻辑混合推理。
- Microsoft Copilot Studio：Topic、Connector、Knowledge、显式工具调用和生成式编排并存。
- Dify、Qwen-Agent、百炼：工具注册、参数 schema、知识库、工作流和函数调用解析。

金车管采用这些实践背后的工程原则，不复制某个厂商的运行时。

## 分层边界

### Local Router

只处理确定性入口：

- 问候、感谢、身份问题。
- 当前任务的确认、取消、续写。
- 明确的默认命令，例如上传图片并只说“入库”。
- 明确越界或高风险拒绝。

Local Router 不维护大规模话术库，不替代模型理解自然语言。

### Model Router

只做轻量路由，输出模块和意图方向，例如：

```json
{
  "module": "purchase",
  "intent_family": "stock_in",
  "candidate_tool": "stock_in_auto",
  "confidence": 0.82,
  "reason": "用户上传车辆标签图片并要求入库"
}
```

Model Router 不输出完整复杂业务参数，不加载全量工具说明，不决定是否落库。

### Module Agent

模块 Agent 只加载当前模块工具，并做工具选择和字段抽取：

- `purchase`：采购、入库、采购退货、采购换货、到货标记。
- `sales`：销售出库、销售退货、销售换货。
- `inventory`：库存查询、库存风险、调拨、盘点、单车状态。
- `finance`：收支、账户、收付款、结清、流水查询。
- `product`：商品、车型、SKU、价格、颜色组。
- `counterparty`：客户、供应商、经销商、检测人等往来单位。
- `admin`：账号、权限、平台公司、经营参数、导航、审计。
- `document`：业务单据、草稿删除、附件规则。
- `knowledge`：系统知识、SOP 和 AI 知识库。

### Tool Registry

Tool Registry 是工具事实来源。每个工具必须声明：

- `tool_name`
- `module`
- `intent`
- `read_write`
- `risk_level`
- `requires_confirmation`
- `input_model`
- `output_model`
- `required_fields`
- `askable_fields`
- `default_arguments`
- `normalizer`
- `service_handler`
- `ai_auto_execute`
- `permission_required`
- `tenant_scope_required`
- `audit_resource_type`

新增工具不应该继续扩大主 Prompt。模块 Agent 和 Tool Gateway 都从 Registry 读取工具事实。

### Tool Gateway

Tool Gateway 是真正执行业务动作的统一入口，负责：

- 固定参数和兼容参数归一化。
- Pydantic 校验。
- 缺字段追问。
- 权限和多租户作用域校验。
- 风险等级和确认策略。
- 幂等控制。
- 调用领域 Service。
- 记录审计和运行回放。

例如 `stock_in_auto` 是固定参数工具，模型只需要选中该工具，Gateway 必须将参数归一化为 `{"mode": "auto_stock_in"}`，不能要求模型背这个参数。

### Confirmation State Machine

写入类工具统一走状态机：

```text
intent
-> collect_fields
-> validate
-> waiting_for_fields
-> draft_created / pending_confirmation
-> user_confirmed
-> service_commit
-> audit_recorded
-> completed
```

覆盖入库、出库、采购、销售、退换货、财务、商品删除、客户删除、权限修改、库存调拨和盘点等高风险动作。

## 多租户隔离

以下数据必须按 `owner_user_id`、`company_id` 和当前用户权限隔离：

- AI memory
- conversation history
- knowledge base
- replay runs
- tool call logs
- draft context
- confirmation context
- audit logs
- tool execution context

不使用模型厂商自带跨用户记忆，不把 A 公司上下文传给 B 公司请求。

## Prompt 预算

- 问候：0 LLM token。
- 简单查询：只加载目标模块。
- 写入任务：只加载目标模块和当前任务上下文。
- 普通业务请求不允许回到 10 万字符级 Prompt。
- 工具说明必须 compact，完整业务规则由代码和测试保证。

## 运行回放

Replay 至少记录：

- request message
- uploaded image count
- local router decision
- model router decision
- module agent decision
- selected tool
- raw arguments
- normalized arguments
- missing fields
- policy decision
- confirmation status
- service result
- final response
- model provider / model
- upstream error summary
- prompt size / latency

Replay 不得泄露完整 API Key。

## 新增工具流程

1. 在 Tool Registry 注册工具事实。
2. 定义或复用 Pydantic input/output model。
3. 为固定参数、别名字段或兼容旧模型输出添加 normalizer。
4. 接入 Tool Gateway handler，handler 调用所属领域 service。
5. 写入类工具接入确认状态机，不直接落库。
6. 增加模块 Agent 的 compact 工具说明。
7. 增加 golden eval case，覆盖路由、工具、参数、确认和结果。
8. 增加最窄 API/service 测试。
9. 确认 replay 和 audit 记录完整且按租户隔离。

## 当前迁移顺序

按风险和价值迁移：

1. `purchase` / `stock_in` / `stock_in_auto`
2. `sales` / `stock_out`
3. `inventory`
4. `finance`
5. `product`
6. `counterparty`
7. `admin`
8. `document`
9. `knowledge` / `general_chat`

每迁移一个模块，都要减少 `main_agent_service.py` 对应职责，并保持旧行为兼容或写明迁移边界。
