from typing import get_args
from types import SimpleNamespace

import pytest

from app.modules.assistant.application.graph.nodes.boundary import evaluate_business_boundary
from app.modules.assistant.application.graph.nodes.confirmation import confirmation_gate_update
from app.modules.assistant.application.graph.nodes.execution import execute_tool_update
from app.modules.assistant.application.graph.nodes.intent import intent_router_update
from app.modules.assistant.application.graph.nodes.missing_fields import (
    check_missing_fields_update,
    prompt_missing_fields_update,
)
from app.modules.assistant.application.graph.nodes.response import final_response_update, result_formatter_update
from app.modules.assistant.application.graph.nodes.slot_fill import (
    clear_active_task_update,
    fill_slots_update,
    repair_business_intent_update,
    resume_pending_fields_update,
)
from app.modules.assistant.application.graph.nodes.subgraph import (
    business_subgraph_router_update,
    contextual_enrichment_update,
)
from app.modules.assistant.application.graph.subgraphs.business_intent_repair import repair_obvious_business_decision
from app.modules.assistant.application.graph.subgraphs.pending_fields import (
    repair_pending_field_decision,
    resume_pending_tool_decision,
)
from app.modules.assistant.application.main_agent_service import MainAgentDecision, _tool_name_for_intent
from app.modules.assistant.application.tool_gateway import AssistantToolGateway, AssistantToolResult
from app.modules.assistant.contracts.main_agent import AssistantIntent, AssistantMainMessageOut
from app.modules.assistant.contracts.stock_in_agent import AssistantAutoStockInOut


def test_langgraph_business_boundary_rejects_non_ev_retail_topic():
    state = {
        "user_message": "帮我查一下奶茶库存",
        "graph_trace": [],
    }

    result = evaluate_business_boundary(state)

    assert result["boundary_result"] == "matched"
    assert "金车管的 AI 助手" in result["forced_boundary_reply"]
    assert result["graph_trace"][-1] == {"node": "business_boundary", "status": "completed"}


def test_langgraph_tool_name_mapping_matches_tool_gateway_registry():
    gateway = AssistantToolGateway.__new__(AssistantToolGateway)
    registry = gateway._build_tool_registry()
    mapped_tool_names = {
        intent: _tool_name_for_intent(intent)
        for intent in get_args(AssistantIntent)
    }

    for tool_name, spec in registry.items():
        assert mapped_tool_names[spec.intent] == tool_name

    for intent, tool_name in mapped_tool_names.items():
        if tool_name is not None:
            assert tool_name in registry, intent


@pytest.mark.asyncio
async def test_langgraph_slot_fill_repairs_pending_knowledge_create():
    active_task_context = SimpleNamespace(
        status="waiting_for_fields",
        task_type="knowledge_create",
        payload={
            "arguments": {
                "key": "交车SOP",
                "title": "交车 SOP",
            }
        },
    )
    state = {
        "conversation_id": "assistant-langgraph-slot-fill",
        "user_message": "内容交车前必须核对电池编号",
        "active_task_context": active_task_context,
        "decision": MainAgentDecision(
            intent="general_chat",
            summary="模型误判为普通闲聊",
            model="test-model",
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await fill_slots_update(main_agent_service=SimpleNamespace(), state=state)
    decision = result["decision"]

    assert decision.intent == "knowledge_create"
    assert decision.tool_name == "knowledge_article_create"
    assert decision.arguments["title"] == "交车 SOP"
    assert decision.arguments["content"] == "交车前必须核对电池编号"
    assert any(step.action == "repair_pending_fields" for step in result["agent_trace"])


def test_langgraph_resume_pending_fields_node_repairs_pending_knowledge_create():
    active_task_context = SimpleNamespace(
        status="waiting_for_fields",
        task_type="knowledge_create",
        payload={
            "arguments": {
                "key": "交车SOP",
                "title": "交车 SOP",
            }
        },
    )
    state = {
        "conversation_id": "assistant-langgraph-resume-pending",
        "user_message": "内容交车前必须核对电池编号",
        "active_task_context": active_task_context,
        "decision": MainAgentDecision(
            intent="general_chat",
            summary="模型误判为普通闲聊",
            model="test-model",
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = resume_pending_fields_update(state)
    decision = result["decision"]

    assert decision.intent == "knowledge_create"
    assert decision.tool_name == "knowledge_article_create"
    assert decision.arguments["title"] == "交车 SOP"
    assert decision.arguments["content"] == "交车前必须核对电池编号"
    assert any(step.action == "repair_pending_fields" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "resume_pending_fields", "status": "repaired"}


def test_langgraph_pending_fields_subgraph_merges_same_intent_arguments():
    active_task_context = SimpleNamespace(
        status="waiting_for_fields",
        task_type="knowledge_create",
        payload={"arguments": {"title": "交车 SOP"}},
    )
    decision = MainAgentDecision(
        intent="knowledge_create",
        summary="继续补全",
        model="test-model",
        tool_name="knowledge_article_create",
        arguments={"content": "交车前必须核对电池编号"},
    )

    result = resume_pending_tool_decision(
        active_task_context=active_task_context,
        decision=decision,
    )

    assert result.intent == "knowledge_create"
    assert result.tool_name == "knowledge_article_create"
    assert result.arguments["title"] == "交车 SOP"
    assert result.arguments["content"] == "交车前必须核对电池编号"


def test_langgraph_pending_fields_subgraph_repairs_general_chat_supplement():
    active_task_context = SimpleNamespace(
        status="waiting_for_fields",
        task_type="purchase_order_confirm",
        payload={"arguments": {}},
    )
    decision = MainAgentDecision(
        intent="general_chat",
        summary="模型误判为闲聊",
        model="test-model",
    )

    result = repair_pending_field_decision(
        active_task_context=active_task_context,
        decision=decision,
        message="CGXD202606030001",
    )

    assert result.intent == "purchase_order_confirm"
    assert result.tool_name == "purchase_order_confirm"
    assert result.arguments["order_no"] == "CGXD202606030001"


def test_langgraph_business_intent_repair_node_recovers_obvious_vehicle_lookup():
    state = {
        "conversation_id": "assistant-langgraph-business-repair",
        "user_message": "帮我查辆车",
        "decision": MainAgentDecision(
            intent="general_chat",
            summary="模型误判为普通闲聊",
            model="test-model",
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = repair_business_intent_update(state)

    assert result["decision"].intent == "inventory_query"
    assert result["decision"].tool_name == "vehicle_inventory_lookup"
    assert any(step.action == "repair_business_intent" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "business_intent_repair", "status": "repaired"}


@pytest.mark.parametrize(
    "message, expected_intent, expected_tool",
    [
        ("帮我查辆车", "inventory_query", "vehicle_inventory_lookup"),
        ("张三是谁", "counterparty_query", "counterparty_lookup"),
        ("帮张三开一单雅迪红色那辆车", "stock_out_draft", "stock_out_draft_create"),
        ("张三尾款微信收了", "financial_record_pay", "financial_record_pay"),
        ("厂家把订的车送来了", "purchase_order_mark_inbound", "purchase_order_mark_inbound"),
    ],
)
def test_langgraph_business_intent_repair_subgraph_recovers_common_business_phrases(
    message,
    expected_intent,
    expected_tool,
):
    decision = MainAgentDecision(
        intent="general_chat",
        summary="模型误判为普通闲聊",
        model="test-model",
    )

    repaired = repair_obvious_business_decision(decision=decision, message=message)

    assert repaired.intent == expected_intent
    assert repaired.tool_name == expected_tool


@pytest.mark.asyncio
async def test_langgraph_active_task_cleanup_clears_when_user_switches_intent():
    calls = {}

    class FakeMemory:
        async def clear_task_context(self, conversation_id):
            calls["conversation_id"] = conversation_id

    active_task_context = SimpleNamespace(
        status="waiting_for_fields",
        task_type="knowledge_create",
        payload={"arguments": {"title": "交车 SOP"}},
    )
    state = {
        "conversation_id": "assistant-langgraph-active-cleanup",
        "active_task_context": active_task_context,
        "decision": MainAgentDecision(
            intent="inventory_query",
            summary="查询库存",
            model="test-model",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "all"},
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await clear_active_task_update(
        main_agent_service=SimpleNamespace(memory=FakeMemory()),
        state=state,
    )

    assert calls["conversation_id"] == "assistant-langgraph-active-cleanup"
    assert result["active_task_context"] is None
    assert any(step.action == "clear_active_task_context" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "active_task_cleanup", "status": "cleared"}


@pytest.mark.asyncio
async def test_langgraph_intent_router_resumes_pending_confirmation():
    active_task_context = SimpleNamespace(
        status="waiting_for_confirmation",
        task_type="knowledge_create",
        payload={
            "tool_name": "knowledge_article_create",
            "arguments": {
                "key": "交车SOP",
                "title": "交车 SOP",
                "content": "交车前必须核对电池编号",
            },
        },
    )
    state = {
        "conversation_id": "assistant-langgraph-intent-confirm",
        "user_message": "确认",
        "active_task_context": active_task_context,
        "runtime_context": SimpleNamespace(),
        "conversation_history": [],
        "images": [],
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await intent_router_update(main_agent_service=SimpleNamespace(), state=state)
    decision = result["decision"]

    assert decision.intent == "knowledge_create"
    assert decision.tool_name == "knowledge_article_create"
    assert decision.arguments["title"] == "交车 SOP"
    assert any(step.action == "resume_confirmation" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "intent_router", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_intent_router_cancels_active_task_context():
    calls = {}

    class FakeMemory:
        async def clear_task_context(self, conversation_id):
            calls["conversation_id"] = conversation_id

    active_task_context = SimpleNamespace(
        status="waiting_for_fields",
        task_type="knowledge_create",
        payload={"arguments": {"title": "交车 SOP"}},
    )
    state = {
        "conversation_id": "assistant-langgraph-intent-cancel",
        "user_message": "取消",
        "active_task_context": active_task_context,
        "runtime_context": SimpleNamespace(),
        "conversation_history": [],
        "images": [],
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await intent_router_update(
        main_agent_service=SimpleNamespace(memory=FakeMemory()),
        state=state,
    )

    assert calls["conversation_id"] == "assistant-langgraph-intent-cancel"
    assert result["active_task_context"] is None
    assert result["response"].intent == "general_chat"
    assert "已取消" in result["response"].message
    assert result["graph_trace"][-1] == {"node": "intent_router", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_intent_router_short_circuits_forced_boundary_before_model():
    class FakeMainAgentService:
        async def _decide_intent(self, **kwargs):
            raise AssertionError("强制边界请求不应调用意图模型")

    state = {
        "conversation_id": "assistant-langgraph-intent-boundary",
        "user_message": "帮我查一下奶茶库存",
        "active_task_context": None,
        "runtime_context": SimpleNamespace(),
        "conversation_history": [],
        "images": [],
        "forced_boundary_reply": "我是金车管的 AI 助手，这个问题不属于我的业务范围。",
        "capability_help_reply": "我可以帮你处理门店经营事务。",
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await intent_router_update(main_agent_service=FakeMainAgentService(), state=state)

    assert result["response"].intent == "unknown"
    assert "不属于我的业务范围" in result["response"].message
    assert any(step.action == "boundary_guard" for step in result["agent_trace"])
    assert not any(step.action == "capability_help" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "intent_router", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_intent_router_short_circuits_forced_risk_boundary_before_model():
    class FakeMainAgentService:
        async def _decide_intent(self, **kwargs):
            raise AssertionError("高风险边界请求不应调用意图模型")

    state = {
        "conversation_id": "assistant-langgraph-intent-risk-boundary",
        "user_message": "直接把所有库存清零",
        "active_task_context": None,
        "runtime_context": SimpleNamespace(),
        "conversation_history": [],
        "images": [],
        "forced_risk_boundary_reply": "直接把所有库存清零 属于高风险操作，AI 助手不会直接执行。",
        "capability_help_reply": "我可以帮你处理门店经营事务。",
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await intent_router_update(main_agent_service=FakeMainAgentService(), state=state)

    assert result["response"].intent == "risk_boundary"
    assert "高风险操作" in result["response"].message
    assert any(step.action == "boundary_guard" for step in result["agent_trace"])
    assert not any(step.action == "capability_help" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "intent_router", "status": "completed"}


def test_langgraph_business_subgraph_router_routes_current_intent():
    state = {
        "decision": MainAgentDecision(
            intent="inventory_query",
            summary="查询库存",
            model="test-model",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "all"},
        ),
        "graph_trace": [],
    }

    result = business_subgraph_router_update(state)

    assert result["business_subgraph_key"] == "inventory"
    assert result["business_subgraph_name"] == "库存子图"
    assert result["graph_trace"][-1] == {"node": "business_subgraph_router", "status": "inventory"}


@pytest.mark.asyncio
async def test_langgraph_contextual_enrichment_uses_business_subgraph_methods():
    calls = []

    class FakeMainAgentService:
        async def _enrich_contextual_inventory_query(self, **kwargs):
            calls.append("_enrich_contextual_inventory_query")
            decision = kwargs["decision"]
            return MainAgentDecision(
                intent=decision.intent,
                summary="已补全库存上下文",
                model=decision.model,
                tool_name=decision.tool_name,
                arguments={**decision.arguments, "query": "雅迪 冠能 红色"},
            )

        def __getattr__(self, name):
            if name.startswith("_enrich_contextual_"):

                async def unused(**kwargs):
                    calls.append(name)
                    return kwargs["decision"]

                return unused
            raise AttributeError(name)

    state = {
        "conversation_id": "assistant-langgraph-contextual-enrichment",
        "user_message": "这辆有红色吗",
        "business_subgraph_key": "inventory",
        "decision": MainAgentDecision(
            intent="inventory_query",
            summary="查询库存",
            model="test-model",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": None},
        ),
        "runtime_context": SimpleNamespace(),
        "conversation_history": [],
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await contextual_enrichment_update(main_agent_service=FakeMainAgentService(), state=state)

    assert "_enrich_contextual_inventory_query" in calls
    assert "_enrich_contextual_account_write" not in calls
    assert result["decision"].arguments["query"] == "雅迪 冠能 红色"
    assert result["business_subgraph_key"] == "inventory"
    assert result["graph_trace"][-1] == {"node": "contextual_enrichment", "status": "inventory"}


@pytest.mark.asyncio
async def test_langgraph_contextual_enrichment_refreshes_subgraph_after_redirect():
    class FakeMainAgentService:
        async def _enrich_contextual_purchase_order_draft(self, **kwargs):
            decision = kwargs["decision"]
            return MainAgentDecision(
                intent="purchase_order_draft",
                summary="已根据采购页纠正为采购下单草稿",
                model=decision.model,
                tool_name="purchase_order_draft_create",
                arguments={"supplier_name": "张三车行"},
            )

        def __getattr__(self, name):
            if name.startswith("_enrich_contextual_"):

                async def passthrough(**kwargs):
                    return kwargs["decision"]

                return passthrough
            raise AttributeError(name)

    state = {
        "conversation_id": "assistant-langgraph-contextual-redirect",
        "user_message": "按当前页开单",
        "business_subgraph_key": "sales",
        "decision": MainAgentDecision(
            intent="stock_out_draft",
            summary="模型初判为销售开单",
            model="test-model",
            tool_name="stock_out_draft_create",
            arguments={},
        ),
        "runtime_context": SimpleNamespace(),
        "conversation_history": [],
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await contextual_enrichment_update(main_agent_service=FakeMainAgentService(), state=state)

    assert result["decision"].intent == "purchase_order_draft"
    assert result["tool_name"] == "purchase_order_draft_create"
    assert result["business_subgraph_key"] == "purchase"
    assert result["graph_trace"][-1] == {"node": "contextual_enrichment", "status": "purchase"}


def test_langgraph_confirmation_gate_marks_query_tool_as_not_required():
    tool_gateway = SimpleNamespace(
        tools={
            "vehicle_inventory_lookup": SimpleNamespace(
                policy=SimpleNamespace(write=False, risk_level="L1"),
            )
        }
    )
    state = {
        "decision": MainAgentDecision(
            intent="inventory_query",
            summary="查询库存",
            model="test-model",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "all"},
        ),
        "graph_trace": [],
    }

    result = confirmation_gate_update(state, tool_gateway=tool_gateway)

    assert result["requires_confirmation"] is False
    assert result["confirmation_status"] == "not_required"
    assert result["tool_policy_write"] is False
    assert result["tool_policy_risk_level"] == "L1"


def test_langgraph_confirmation_gate_marks_write_tool_as_delegated_confirmation():
    tool_gateway = SimpleNamespace(
        tools={
            "knowledge_article_create": SimpleNamespace(
                policy=SimpleNamespace(write=True, risk_level="L2"),
            )
        }
    )
    state = {
        "decision": MainAgentDecision(
            intent="knowledge_create",
            summary="新增知识",
            model="test-model",
            tool_name="knowledge_article_create",
            arguments={"title": "交车 SOP", "content": "交车前必须核对电池编号"},
        ),
        "graph_trace": [],
    }

    result = confirmation_gate_update(state, tool_gateway=tool_gateway)

    assert result["requires_confirmation"] is True
    assert result["confirmation_status"] == "required_delegated_to_tool_gateway"
    assert result["tool_policy_write"] is True
    assert result["tool_policy_risk_level"] == "L2"


def test_langgraph_confirmation_gate_matches_all_registered_tool_policies():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    tool_gateway = AssistantToolGateway(db=None, current_user=current_user)

    for spec in tool_gateway.tools.values():
        state = {
            "decision": MainAgentDecision(
                intent=spec.intent,
                summary=spec.description,
                model="test-model",
                tool_name=spec.name,
                arguments={},
            ),
            "graph_trace": [],
        }

        result = confirmation_gate_update(state, tool_gateway=tool_gateway)

        expected_requires_confirmation = bool(spec.policy.write and spec.confirmation_mode == "gateway")
        assert result["tool_policy_write"] is spec.policy.write, spec.name
        assert result["tool_policy_risk_level"] == spec.policy.risk_level, spec.name
        assert result["requires_confirmation"] is expected_requires_confirmation, spec.name
        expected_confirmation_status = "not_required"
        if expected_requires_confirmation:
            expected_confirmation_status = "required_delegated_to_tool_gateway"
        elif spec.policy.write and spec.confirmation_mode == "internal":
            expected_confirmation_status = "required_delegated_to_tool_internal_state"
        assert result["confirmation_status"] == (
            expected_confirmation_status
        ), spec.name
        assert result["graph_trace"][-1] == {"node": "confirmation_gate", "status": "ready"}


@pytest.mark.asyncio
async def test_langgraph_missing_fields_node_checks_and_saves_waiting_context():
    calls = {}

    class FakeToolGateway:
        def inspect_missing_fields(self, *, tool_name, arguments):
            calls["tool_name"] = tool_name
            calls["arguments"] = arguments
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

    class FakeMemory:
        async def save_task_context(self, **kwargs):
            calls["task_context"] = kwargs

    state = {
        "conversation_id": "assistant-langgraph-missing-fields",
        "decision": MainAgentDecision(
            intent="knowledge_create",
            summary="新增知识",
            model="test-model",
            tool_name="knowledge_article_create",
            arguments={"title": "交车 SOP"},
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await check_missing_fields_update(
        main_agent_service=SimpleNamespace(tool_gateway=FakeToolGateway(), memory=FakeMemory()),
        state=state,
    )

    assert calls["tool_name"] == "knowledge_article_create"
    assert calls["task_context"]["status"] == "waiting_for_fields"
    assert calls["task_context"]["task_type"] == "knowledge_create"
    assert calls["task_context"]["payload"]["missing_fields"] == ["知识内容"]
    assert result["missing_fields"] == ["知识内容"]
    assert result["missing_fields_status"] == "waiting_for_fields"
    assert result["missing_fields_message"].startswith("还不能保存 AI 知识。")
    assert "response" not in result
    assert not any(step.action == "ask_missing_fields" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "missing_fields", "status": "waiting_for_fields"}


def test_langgraph_missing_field_prompt_node_builds_question_response():
    decision = MainAgentDecision(
        intent="knowledge_create",
        summary="新增知识",
        model="test-model",
        tool_name="knowledge_article_create",
        arguments={"title": "交车 SOP"},
    )
    state = {
        "conversation_id": "assistant-langgraph-missing-field-prompt",
        "decision": decision,
        "missing_fields": ["知识内容"],
        "missing_fields_status": "waiting_for_fields",
        "missing_fields_message": "还不能保存 AI 知识。\n缺少或无法确认：知识内容\n请补充后我再继续处理。",
        "agent_trace": [],
        "graph_trace": [{"node": "missing_fields", "status": "waiting_for_fields"}],
    }

    result = prompt_missing_fields_update(state)

    assert result["response"].intent == "knowledge_create"
    assert result["response"].message.startswith("还不能保存 AI 知识。")
    assert result["final_message"].startswith("还不能保存 AI 知识。")
    assert any(step.action == "ask_missing_fields" for step in result["agent_trace"])
    assert result["graph_trace"][-1] == {"node": "missing_field_prompt", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_missing_fields_node_allows_complete_arguments_to_continue():
    class FakeToolGateway:
        def inspect_missing_fields(self, *, tool_name, arguments):
            return SimpleNamespace(
                tool_name="knowledge_article_create",
                intent="knowledge_create",
                write=True,
                risk_level="L2",
                policy_allowed=True,
                arguments_valid=True,
                missing_fields=[],
                message=None,
                arguments={**arguments, "tags": []},
            )

    state = {
        "conversation_id": "assistant-langgraph-missing-clear",
        "decision": MainAgentDecision(
            intent="knowledge_create",
            summary="新增知识",
            model="test-model",
            tool_name="knowledge_article_create",
            arguments={"title": "交车 SOP", "content": "交车前必须核对电池编号"},
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await check_missing_fields_update(
        main_agent_service=SimpleNamespace(tool_gateway=FakeToolGateway()),
        state=state,
    )

    assert "response" not in result
    assert result["missing_fields"] == []
    assert result["missing_fields_status"] == "clear"
    assert result["decision"].arguments["tags"] == []
    assert result["graph_trace"][-1] == {"node": "missing_fields", "status": "clear"}


@pytest.mark.asyncio
async def test_langgraph_execute_node_calls_tool_gateway_only():
    calls = {}

    class FakeToolGateway:
        async def execute(self, *, tool_name, arguments, request):
            calls["tool_name"] = tool_name
            calls["arguments"] = arguments
            calls["message"] = request.message
            return AssistantToolResult(
                status="completed",
                message="当前库存共有 0 辆。",
                data={"total": 0},
            )

    class FakeMainAgentService:
        tool_gateway = FakeToolGateway()

        async def _remember_tool_task_context(self, *, conversation_id, decision, tool_name, tool_result):
            calls["remembered"] = (conversation_id, decision.intent, tool_name, tool_result.status)

        def __getattr__(self, name):
            if name.startswith("_enrich_contextual_"):
                async def passthrough(**kwargs):
                    return kwargs["decision"]

                return passthrough
            raise AttributeError(name)

    state = {
        "conversation_id": "assistant-langgraph-execute-node",
        "user_message": "库存有多少车",
        "images": [],
        "effective_supplier_name": None,
        "effective_warehouse_name": None,
        "runtime_context": SimpleNamespace(),
        "decision": MainAgentDecision(
            intent="inventory_query",
            summary="查询库存",
            model="test-model",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "all", "query": None, "include_available_frame_numbers": False},
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await execute_tool_update(main_agent_service=FakeMainAgentService(), state=state)

    assert calls["tool_name"] == "vehicle_inventory_lookup"
    assert calls["arguments"]["scope"] == "all"
    assert calls["message"] == "库存有多少车"
    assert calls["remembered"] == (
        "assistant-langgraph-execute-node",
        "inventory_query",
        "vehicle_inventory_lookup",
        "completed",
    )
    assert result["response"].message == "当前库存共有 0 辆。"
    assert result["tool_result"] == {
        "tool_name": "vehicle_inventory_lookup",
        "status": "completed",
        "message": "当前库存共有 0 辆。",
        "data": {"total": 0},
    }
    assert result["graph_trace"][-1] == {"node": "tool_execute", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_execute_node_delegates_write_confirmation_to_tool_gateway():
    calls = {}

    class FakeToolGateway:
        async def execute(self, *, tool_name, arguments, request):
            calls["tool_name"] = tool_name
            calls["arguments"] = arguments
            calls["message"] = request.message
            return AssistantToolResult(
                status="needs_confirmation",
                message="我准备新增 AI 知识：交车 SOP。确认后我再提交。",
                data={"requires_confirmation": True},
            )

    class FakeMainAgentService:
        tool_gateway = FakeToolGateway()

        async def _remember_tool_task_context(self, *, conversation_id, decision, tool_name, tool_result):
            calls["remembered"] = (conversation_id, decision.intent, tool_name, tool_result.status)

    state = {
        "conversation_id": "assistant-langgraph-write-confirm",
        "user_message": "新增一条交车 SOP 知识",
        "images": [],
        "effective_supplier_name": None,
        "effective_warehouse_name": None,
        "runtime_context": SimpleNamespace(),
        "decision": MainAgentDecision(
            intent="knowledge_create",
            summary="新增知识",
            model="test-model",
            tool_name="knowledge_article_create",
            arguments={"title": "交车 SOP", "content": "交车前必须核对电池编号"},
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await execute_tool_update(main_agent_service=FakeMainAgentService(), state=state)

    assert calls["tool_name"] == "knowledge_article_create"
    assert calls["arguments"]["title"] == "交车 SOP"
    assert calls["message"] == "新增一条交车 SOP 知识"
    assert calls["remembered"] == (
        "assistant-langgraph-write-confirm",
        "knowledge_create",
        "knowledge_article_create",
        "needs_confirmation",
    )
    assert result["response"].intent == "knowledge_create"
    assert result["response"].message.startswith("我准备新增 AI 知识")
    assert result["response"].confirmation is not None
    assert result["response"].confirmation.type == "knowledge_article_create"
    assert result["response"].confirmation.risk_level is None
    assert result["response"].confirmation.confirm_action == "knowledge_article_create"
    assert result["tool_result"] == {
        "tool_name": "knowledge_article_create",
        "status": "needs_confirmation",
        "message": "我准备新增 AI 知识：交车 SOP。确认后我再提交。",
        "data": {"requires_confirmation": True},
    }
    assert result["agent_trace"][-1].status == "skipped"
    assert result["agent_trace"][-1].tool == "knowledge_article_create"
    assert result["graph_trace"][-1] == {"node": "tool_execute", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_execute_node_keeps_stock_in_auto_payload():
    calls = {}

    class FakeToolGateway:
        async def execute(self, *, tool_name, arguments, request):
            calls["tool_name"] = tool_name
            calls["arguments"] = arguments
            calls["message"] = request.message
            return AssistantToolResult(
                status="completed",
                message="已创建入库草稿。",
                stock_in_auto=AssistantAutoStockInOut(
                    status="completed",
                    message="已创建入库草稿。",
                    order_no="RK202606030001",
                ),
            )

    class FakeMainAgentService:
        tool_gateway = FakeToolGateway()

    state = {
        "conversation_id": "assistant-langgraph-stock-in-auto",
        "user_message": "帮我拍照入库",
        "images": [],
        "effective_supplier_name": None,
        "effective_warehouse_name": None,
        "runtime_context": SimpleNamespace(),
        "decision": MainAgentDecision(
            intent="stock_in",
            summary="拍照入库",
            model="test-model",
            tool_name=None,
            arguments={},
        ),
        "agent_trace": [],
        "graph_trace": [],
    }

    result = await execute_tool_update(main_agent_service=FakeMainAgentService(), state=state)

    assert calls["tool_name"] == "stock_in_auto"
    assert calls["message"] == "帮我拍照入库"
    assert result["response"].intent == "stock_in"
    assert result["response"].stock_in_auto is not None
    assert result["response"].stock_in_auto.order_no == "RK202606030001"
    assert result["tool_result"]["tool_name"] == "stock_in_auto"
    assert result["tool_result"]["status"] == "completed"
    assert result["tool_result"]["stock_in_auto"]["order_no"] == "RK202606030001"
    assert result["agent_trace"][-1].agent == "stock_in_agent"
    assert result["agent_trace"][-1].status == "completed"
    assert result["graph_trace"][-1] == {"node": "tool_execute", "status": "completed"}


@pytest.mark.asyncio
async def test_langgraph_final_response_node_records_memory_and_audit():
    calls = {}

    class FakeMainAgentService:
        async def _remember_conversation_turns(self, **kwargs):
            calls["remember"] = kwargs

        async def _log_assistant_run(self, **kwargs):
            calls["audit"] = kwargs

    response = AssistantMainMessageOut(
        intent="capability_help",
        message="我可以帮你处理门店经营事务。",
        agent_trace=[],
        conversation_id="assistant-langgraph-final-response",
    )
    decision = MainAgentDecision(
        intent="capability_help",
        summary="能力说明",
        model="test-model",
    )
    state = {
        "conversation_id": "assistant-langgraph-final-response",
        "user_message": "你能做什么",
        "images": [],
        "runtime_context": SimpleNamespace(),
        "response": response,
        "decision": decision,
        "tool_result": {
            "tool_name": "capability_help",
            "status": "completed",
            "message": "能力说明",
            "data": {},
        },
        "graph_trace": [{"node": "load_context", "status": "loaded"}],
    }

    result = await final_response_update(main_agent_service=FakeMainAgentService(), state=state)

    assert calls["remember"]["response"] == response
    assert calls["remember"]["decision"] == decision
    assert calls["audit"]["response"] == response
    assert calls["audit"]["decision"] == decision
    assert calls["audit"]["tool_result"] == state["tool_result"]
    assert calls["audit"]["graph_trace"] == [
        {"node": "load_context", "status": "loaded"},
        {"node": "final_response", "status": "completed"},
        {"node": "record_trace", "status": "completed"},
    ]
    assert result["graph_trace"][-1] == {"node": "final_response", "status": "completed"}


def test_langgraph_result_formatter_node_normalizes_response_state():
    response = AssistantMainMessageOut(
        intent="inventory_query",
        message="当前库存共有 0 辆。",
        agent_trace=[],
        conversation_id="assistant-langgraph-result-formatter",
    )
    state = {
        "response": response,
        "graph_trace": [{"node": "tool_execute", "status": "completed"}],
    }

    result = result_formatter_update(state)

    assert result["intent"] == "inventory_query"
    assert result["final_message"] == "当前库存共有 0 辆。"
    assert result["agent_trace"] == []
    assert result["graph_trace"][-1] == {"node": "result_formatter", "status": "completed"}
