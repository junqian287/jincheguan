from typing import get_args
from types import SimpleNamespace
import uuid

import pytest

from app.modules.assistant.application.graph import AssistantLangGraphService
from app.modules.assistant.application.graph.subgraphs import (
    NON_BUSINESS_SUBGRAPH_INTENTS,
    list_business_subgraph_keys,
    resolve_business_subgraph,
)
from app.modules.assistant.application.main_agent_service import DashScopeMainAgentClient, MainAgentDecision, MainAgentService
from app.modules.assistant.application.tool_gateway import AssistantToolGateway, AssistantToolResult
from app.modules.assistant.contracts.main_agent import AssistantIntent, AssistantMainMessageOut
from app.modules.identity.domain.user import User


@pytest.mark.asyncio
async def test_assistant_messages_enter_langgraph_service(client):
    conversation_id = "assistant-langgraph-entry"
    called = {}

    async def tool_execute(self, state):
        called["conversation_id"] = state["conversation_id"]
        called["message"] = state["user_message"]
        message = "LangGraph 入口已执行"
        return {
            "response": AssistantMainMessageOut(
                intent="capability_help",
                message=message,
                agent_trace=[],
                conversation_id=state["conversation_id"],
            ),
            "intent": "capability_help",
            "final_message": message,
        }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(AssistantLangGraphService, "_tool_execute", tool_execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你能做什么", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["message"] == "LangGraph 入口已执行"
    assert body["conversation_id"] == conversation_id
    assert called == {"conversation_id": conversation_id, "message": "你能做什么"}


@pytest.mark.asyncio
async def test_legacy_main_agent_dispatch_delegates_to_langgraph(db_session):
    user = await db_session.get(User, uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"))
    service = MainAgentService(db_session, user)
    called = {}

    async def dispatch(self, *, message, images, supplier_name, warehouse_name, conversation_id=None, page_context=None):
        called["main_agent_service"] = self.main_agent_service
        called["message"] = message
        called["images"] = images
        called["supplier_name"] = supplier_name
        called["warehouse_name"] = warehouse_name
        called["conversation_id"] = conversation_id
        called["page_context"] = page_context
        return AssistantMainMessageOut(
            intent="capability_help",
            message="旧入口已委托 LangGraph",
            agent_trace=[],
            conversation_id=conversation_id,
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(AssistantLangGraphService, "dispatch_message", dispatch)
    try:
        response = await service.dispatch_message(
            message="查一下库存",
            images=[],
            supplier_name="测试供应商",
            warehouse_name="测试仓库",
            conversation_id="legacy-main-agent-entry",
            page_context=None,
        )
    finally:
        monkeypatch.undo()

    assert response.message == "旧入口已委托 LangGraph"
    assert called == {
        "main_agent_service": service,
        "message": "查一下库存",
        "images": [],
        "supplier_name": "测试供应商",
        "warehouse_name": "测试仓库",
        "conversation_id": "legacy-main-agent-entry",
        "page_context": None,
    }


def test_assistant_langgraph_declares_business_subgraphs():
    assert set(list_business_subgraph_keys()) >= {
        "inventory",
        "catalog",
        "purchase",
        "sales",
        "counterparty",
        "finance",
        "admin",
        "knowledge",
        "audit",
    }


def test_assistant_langgraph_maps_all_business_intents_to_subgraphs():
    for intent in get_args(AssistantIntent):
        if intent in NON_BUSINESS_SUBGRAPH_INTENTS:
            continue
        assert resolve_business_subgraph(intent) is not None, intent


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("subgraph_key", "message", "decision"),
    [
        (
            "inventory",
            "库存有多少车",
            MainAgentDecision(
                intent="inventory_query",
                summary="查询库存",
                model="test-model",
                tool_name="vehicle_inventory_lookup",
                arguments={"scope": "all", "query": None, "include_available_frame_numbers": False},
            ),
        ),
        (
            "catalog",
            "金戈这车多少钱",
            MainAgentDecision(
                intent="product_query",
                summary="查询商品价格",
                model="test-model",
                tool_name="product_info_lookup",
                arguments={"query": "金戈", "product_type": "全部", "include_cost": False},
            ),
        ),
        (
            "purchase",
            "这个月采购多少",
            MainAgentDecision(
                intent="purchase_detail_query",
                summary="查询采购统计",
                model="test-model",
                tool_name="purchase_detail_lookup",
                arguments={
                    "period": "this_month",
                    "document_type": "全部",
                    "mode": "summary",
                    "status": None,
                    "query": None,
                },
            ),
        ),
        (
            "sales",
            "本月销售多少",
            MainAgentDecision(
                intent="sales_detail_query",
                summary="查询销售统计",
                model="test-model",
                tool_name="sales_detail_lookup",
                arguments={
                    "period": "this_month",
                    "document_type": "全部",
                    "mode": "summary",
                    "outbound_type": "全部",
                    "status": None,
                    "query": None,
                },
            ),
        ),
        (
            "counterparty",
            "张三是谁",
            MainAgentDecision(
                intent="counterparty_query",
                summary="查询往来对象",
                model="test-model",
                tool_name="counterparty_lookup",
                arguments={"query": "张三", "role": "全部", "include_identity": False},
            ),
        ),
        (
            "finance",
            "这个月赚了多少钱",
            MainAgentDecision(
                intent="finance_query",
                summary="查询财务概览",
                model="test-model",
                tool_name="financial_summary_lookup",
                arguments={"period": "this_month"},
            ),
        ),
        (
            "admin",
            "有哪些后台账号",
            MainAgentDecision(
                intent="admin_user_query",
                summary="查询后台账号",
                model="test-model",
                tool_name="admin_user_lookup",
                arguments={"query": None, "role": "全部", "permission": None},
            ),
        ),
        (
            "knowledge",
            "知识库里有哪些规则",
            MainAgentDecision(
                intent="knowledge_query",
                summary="查询 AI 知识库",
                model="test-model",
                tool_name="knowledge_base_lookup",
                arguments={"query": None, "mode": "list"},
            ),
        ),
        (
            "audit",
            "最近谁改过商品资料",
            MainAgentDecision(
                intent="audit_log_query",
                summary="查询审计日志",
                model="test-model",
                tool_name="audit_log_lookup",
                arguments={"query": "商品资料", "action": None, "resource_type": "vehicle"},
            ),
        ),
    ],
)
async def test_langgraph_routes_representative_business_subgraphs_through_main_graph(
    client,
    subgraph_key,
    message,
    decision,
):
    conversation_id = f"assistant-langgraph-subgraph-{subgraph_key}"
    calls = {}

    async def fail_legacy_dispatch(self, **kwargs):
        raise AssertionError("legacy MainAgentService.dispatch_message should not run")

    async def classify(self, **kwargs):
        assert kwargs["message"] == message
        return decision

    def inspect_missing_fields(self, *, tool_name, arguments):
        return SimpleNamespace(
            tool_name=tool_name,
            intent=decision.intent,
            write=False,
            risk_level="L1",
            policy_allowed=True,
            arguments_valid=True,
            missing_fields=[],
            message=None,
            arguments=arguments,
        )

    async def execute(self, *, tool_name, arguments, request):
        calls["tool_name"] = tool_name
        calls["arguments"] = arguments
        calls["message"] = request.message
        return AssistantToolResult(
            status="completed",
            message=f"{subgraph_key} 子图工具已执行。",
            data={"subgraph": subgraph_key},
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(MainAgentService, "dispatch_message", fail_legacy_dispatch)
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "inspect_missing_fields", inspect_missing_fields)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": message, "conversation_id": conversation_id},
        )
        replay_res = await client.get(
            "/api/v1/assistant/runs",
            params={"conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == decision.intent
    assert body["message"] == f"{subgraph_key} 子图工具已执行。"
    assert calls["tool_name"] == decision.tool_name
    assert calls["message"] == message

    assert replay_res.status_code == 200
    run = replay_res.json()["items"][0]
    assert run["intent"] == decision.intent
    assert run["tool_name"] == decision.tool_name
    assert run["tool_result"]["tool_name"] == decision.tool_name
    assert run["tool_result"]["status"] == "completed"

    graph_trace = run["graph_trace"]
    graph_nodes = [step["node"] for step in graph_trace]
    for expected_node in (
        "load_context",
        "business_boundary",
        "capability_boundary",
        "intent_router",
        "context_resolver",
        "resume_pending_fields",
        "business_intent_repair",
        "active_task_cleanup",
        "business_subgraph_router",
        "contextual_enrichment",
        "missing_fields",
        "missing_field_prompt",
        "confirmation_gate",
        "tool_execute",
        "result_formatter",
        "final_response",
        "record_trace",
    ):
        assert expected_node in graph_nodes
    assert {"node": "business_subgraph_router", "status": subgraph_key} in graph_trace
    assert {"node": "contextual_enrichment", "status": subgraph_key} in graph_trace


@pytest.mark.asyncio
async def test_langgraph_orchestrates_tool_execution_without_legacy_dispatch(client):
    async def fail_legacy_dispatch(self, **kwargs):
        raise AssertionError("legacy MainAgentService.dispatch_message should not run")

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        return MainAgentDecision(
            intent="inventory_query",
            summary="查询库存",
            model="test-model",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "all", "query": None, "include_available_frame_numbers": False},
        )

    async def execute(self, *, tool_name, arguments, request):
        assert tool_name == "vehicle_inventory_lookup"
        assert arguments["scope"] == "all"
        assert request.message == "库存有多少车"
        return AssistantToolResult(
            status="completed",
            message="当前库存共有 0 辆。",
            data={"total": 0},
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(MainAgentService, "dispatch_message", fail_legacy_dispatch)
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "库存有多少车", "conversation_id": "assistant-langgraph-tool-execute"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["message"] == "当前库存共有 0 辆。"
    assert any(step["agent"] == "inventory_query_agent" for step in body["agent_trace"])


@pytest.mark.asyncio
async def test_langgraph_missing_field_prompt_is_recorded_before_tool_execution(client):
    conversation_id = "assistant-langgraph-missing-field-entry"

    async def classify(self, **kwargs):
        return MainAgentDecision(
            intent="knowledge_create",
            summary="新增知识但缺少内容",
            model="test-model",
            tool_name="knowledge_article_create",
            arguments={"title": "交车 SOP"},
        )

    def inspect_missing_fields(self, *, tool_name, arguments):
        assert tool_name == "knowledge_article_create"
        assert arguments["title"] == "交车 SOP"
        return SimpleNamespace(
            tool_name="knowledge_article_create",
            intent="knowledge_create",
            write=True,
            risk_level="L2",
            policy_allowed=True,
            arguments_valid=True,
            missing_fields=["知识内容"],
            message="还不能保存 AI 知识。\n缺少或无法确认：知识内容\n请补充后我再继续处理。",
            arguments={"title": "交车 SOP", "content": None, "tags": []},
        )

    async def execute(self, **kwargs):
        raise AssertionError("缺字段追问不应进入工具执行")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "inspect_missing_fields", inspect_missing_fields)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增一条交车 SOP 知识", "conversation_id": conversation_id},
        )
        replay_res = await client.get(
            "/api/v1/assistant/runs",
            params={"conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_create"
    assert body["message"].startswith("还不能保存 AI 知识。")
    assert any(step["action"] == "ask_missing_fields" for step in body["agent_trace"])

    assert replay_res.status_code == 200
    run = replay_res.json()["items"][0]
    graph_nodes = [step["node"] for step in run["graph_trace"]]
    assert "missing_fields" in graph_nodes
    assert "missing_field_prompt" in graph_nodes
    assert "tool_execute" in graph_nodes
    assert "record_trace" in graph_nodes
