# AI 助手 LangGraph 编排

本文记录金车管 AI 助手当前的编排层架构。真实业务规则仍以代码、schema、service 和测试为准；本文只说明 AI 请求如何被编排。

## 定位

金车管 AI 助手是系统的自然语言入口。用户通过 `/api/v1/assistant/messages` 表达意图，助手负责理解、追问、确认、调用工具和反馈。

LangGraph 只负责编排层，不直接写业务数据库。所有真实业务动作必须继续经过 `AssistantToolGateway.execute()`，由已有权限、确认、幂等、审计和业务 service 处理。

## 入口

- HTTP 入口：`backend/app/modules/assistant/api/stock_in_agent.py`
- LangGraph 服务：`backend/app/modules/assistant/application/graph/graph_service.py`
- 兼容入口：`MainAgentService.dispatch_message()` 只作为兼容 shim，继续委托给 `AssistantLangGraphService`
- 工具安全入口：`backend/app/modules/assistant/application/tool_gateway.py`

## 主图流程

`AssistantLangGraphService` 使用 `StateGraph(AssistantGraphState)` 建立统一主图。当前节点顺序为：

1. `load_context`：加载会话历史、页面上下文、当前任务上下文和运行上下文。
2. `business_boundary`：判断是否属于电动车门店经营范围。
3. `capability_boundary`：判断是否命中当前未接入或不允许直接执行的能力边界。
4. `intent_router`：调用主模型或边界兜底逻辑识别业务意图。
5. `context_resolver`：整理页面上下文、供应商和仓库等有效上下文。
6. `resume_pending_fields`：用户只补充缺失信息时，恢复上一次等待补字段的任务。
7. `business_intent_repair`：对明显业务表达做意图修正，避免模型误判为闲聊或未知。
8. `active_task_cleanup`：必要时清理已完成或过期任务上下文。
9. `business_subgraph_router`：按业务域路由到业务子图注册表。
10. `contextual_enrichment`：按业务域补全页面/对话上下文。
11. `missing_fields`：检查执行工具前是否缺少必要字段。
12. `missing_field_prompt`：缺字段时生成追问回复。
13. `confirmation_gate`：识别写工具确认策略，并把真实确认处理交给 Tool Gateway。
14. `tool_execute`：调用 `AssistantToolGateway.execute()`。
15. `result_formatter`：整理最终 intent、message 和 agent trace。
16. `final_response`：记录会话、运行审计、graph trace 和 tool result。
17. `record_trace`：为回放记录完整图轨迹。

## 状态

`AssistantGraphState` 承载以下关键状态：

- 当前输入：`user_message`、`images`
- 会话：`conversation_id`、`conversation_history`
- 页面上下文：`page_context`、`runtime_context`
- 当前任务：`active_task_context`
- 意图和工具：`decision`、`intent`、`tool_name`、`arguments`
- 缺字段：`missing_fields`、`missing_fields_status`、`missing_fields_message`
- 边界：`boundary_result`、`capability_result`、`forced_boundary_reply`
- 业务子图：`business_subgraph_key`、`business_subgraph_name`
- 确认策略：`requires_confirmation`、`confirmation_status`、`tool_policy_write`、`tool_policy_risk_level`
- 执行结果：`tool_result`、`response`、`final_message`
- 可观测性：`agent_trace`、`graph_trace`

## 业务子图

业务子图注册在 `backend/app/modules/assistant/application/graph/subgraphs/__init__.py`。

当前按业务域拆分为：

- `inventory`：库存、单车状态、车牌和验车相关意图
- `catalog`：商品、车辆、车型顺序、颜色组
- `purchase`：采购下单、入库、采购退货、采购换货
- `sales`：销售出库、销售退货、销售换货
- `counterparty`：客户、供应商和往来单位
- `finance`：财务查询、流水、应收应付、账户
- `admin`：仓库、个人资料、用户权限、平台公司、公司设置
- `knowledge`：AI 知识库
- `audit`：审计查询

当前子图以“业务域路由 + 上下文增强节点组”的形式承载。真正执行业务动作时，仍由对应工具和业务 service 完成。

## 确认和安全

`confirmation_gate` 只判断工具策略是否属于写操作，并把确认状态写入 graph state。确认上下文的创建、匹配、权限判断、幂等和工具审计仍由 `AssistantToolGateway.execute()` 负责。

规则：

- 查询类工具可直接执行。
- 写工具必须先返回 `needs_confirmation`，确认前不得落库。
- 用户确认后，下一轮同会话请求才可命中 Tool Gateway 中保存的确认上下文并执行。
- 权限不足时 Tool Gateway 返回 `denied`，并记录 `assistant_tool` 审计。

## 审计和回放

每次助手运行都会写入 `assistant_run` 审计日志，包含：

- 用户请求和 `conversation_id`
- 模型意图、工具名、参数和 prompt version
- 页面/运行上下文
- `graph.trace`
- `graph.tool_result`

每次工具调用都会写入 `assistant_tool` 审计日志，包含工具名、意图、风险级别、是否写操作、参数、状态、结果和上下文。

`AssistantReplayService` 会从 `assistant_run` 审计中读取 `graph_trace` 和 `tool_result`，用于复盘 AI 如何判断、调用了什么工具、执行结果是什么。

## 测试重点

LangGraph 相关测试集中在：

- `backend/tests/modules/assistant/test_langgraph_entry.py`
- `backend/tests/modules/assistant/test_langgraph_nodes.py`
- `backend/tests/modules/assistant/test_main_agent_intent_eval.py`
- `backend/tests/modules/assistant/test_main_agent_no_fallback.py`
- `backend/tests/modules/assistant/test_stock_in_agent.py`

重点覆盖统一入口、主图节点、业务子图路由、自然语言意图修正、缺字段恢复、写操作确认、权限拒绝、审计和回放。
