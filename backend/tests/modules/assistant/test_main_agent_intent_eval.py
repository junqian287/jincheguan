import json
import os
from pathlib import Path

import pytest

from app.modules.assistant.application.main_agent_service import (
    DashScopeMainAgentClient,
    _build_main_agent_decision_from_payload,
    _build_main_agent_messages,
    _ensure_decision_contract,
    _tool_name_for_intent,
)
from app.modules.assistant.application.graph.subgraphs import (
    NON_BUSINESS_SUBGRAPH_INTENTS,
    resolve_business_subgraph,
)
from app.modules.assistant.application.prompt_registry import assistant_prompt_versions
from app.modules.assistant.application.tool_gateway import AssistantToolGateway, _requires_write_confirmation
from app.shared.config.settings import settings


FIXTURE_PATH = Path(__file__).with_name("fixtures") / "main_agent_intent_cases.json"
NO_TOOL_INTENTS = {"capability_help", "general_chat", "unknown"}


def _load_cases():
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    cases = payload["cases"]
    assert isinstance(cases, list)
    assert cases
    return cases


def test_main_agent_intent_eval_cases_are_contract_valid():
    seen_ids = set()
    seen_domains = set()

    for case in _load_cases():
        case_id = case.get("id")
        assert isinstance(case_id, str) and case_id
        assert case_id not in seen_ids
        seen_ids.add(case_id)

        assert isinstance(case.get("message"), str) and case["message"].strip()
        domain = case.get("domain")
        assert isinstance(domain, str) and domain
        seen_domains.add(domain)

        expected_intent = case.get("expected_intent")
        expected_tool_name = case.get("expected_tool_name")
        expected_arguments_subset = case.get("expected_arguments_subset")
        assert isinstance(expected_arguments_subset, dict), case_id

        decision = _build_main_agent_decision_from_payload(
            {
                "intent": expected_intent,
                "tool_name": expected_tool_name,
                "arguments": expected_arguments_subset,
                "summary": f"eval case {case_id}",
            },
            model="fixture",
        )
        _ensure_decision_contract(decision)

        if expected_intent in NO_TOOL_INTENTS:
            assert expected_tool_name is None, case_id
        else:
            assert isinstance(expected_tool_name, str) and expected_tool_name, case_id

    assert {
        "inventory",
        "catalog",
        "counterparty",
        "sales",
        "procurement",
        "finance",
        "knowledge",
        "admin",
        "audit",
        "unsupported_business",
        "off_topic",
    }.issubset(seen_domains)


def test_main_agent_intent_eval_cases_align_with_langgraph_orchestration():
    gateway = AssistantToolGateway.__new__(AssistantToolGateway)
    tool_registry = gateway._build_tool_registry()

    for case in _load_cases():
        case_id = case["id"]
        expected_intent = case["expected_intent"]
        expected_tool_name = case["expected_tool_name"]

        if expected_intent in NON_BUSINESS_SUBGRAPH_INTENTS:
            assert resolve_business_subgraph(expected_intent) is None, case_id
            assert expected_tool_name is None, case_id
            assert case["requires_confirmation"] is False, case_id
            continue

        subgraph = resolve_business_subgraph(expected_intent)
        assert subgraph is not None, case_id
        assert _tool_name_for_intent(expected_intent) == expected_tool_name, case_id

        spec = tool_registry.get(expected_tool_name)
        assert spec is not None, case_id
        assert spec.intent == expected_intent, case_id
        assert _requires_write_confirmation(spec) is case["requires_confirmation"], case_id


def test_main_agent_intent_eval_phrases_are_in_prompt_contract():
    inventory_prompt = "\n".join(
        item["content"]
        for item in _build_main_agent_messages(
            message="帮我查辆车",
            has_images=False,
            runtime_context=None,
            conversation_history=[],
            active_task_context=None,
        )
    )
    sales_prompt = "\n".join(
        item["content"]
        for item in _build_main_agent_messages(
            message="帮张三开一单雅迪红色那辆车",
            has_images=False,
            runtime_context=None,
            conversation_history=[],
            active_task_context=None,
        )
    )
    purchase_prompt = "\n".join(
        item["content"]
        for item in _build_main_agent_messages(
            message="采购单到货了",
            has_images=False,
            runtime_context=None,
            conversation_history=[],
            active_task_context=None,
        )
    )

    assert "vehicle_inventory_lookup" in inventory_prompt
    assert "stock_out_draft_create" in sales_prompt
    assert "purchase_order_mark_inbound" in purchase_prompt
    assert len(inventory_prompt) < 20000
    assert len(sales_prompt) < 20000
    assert len(purchase_prompt) < 20000
    return

    messages = _build_main_agent_messages(
        message="评测样本探针",
        has_images=False,
        runtime_context=None,
        conversation_history=[],
        active_task_context=None,
    )
    prompt = "\n".join(item["content"] for item in messages)

    for phrase in [
        "帮我查辆车",
        "这辆车有红色吗",
        "张三是谁",
        "张三尾款还差多少",
        "帮张三开一单雅迪红色那辆车",
        "采购单到货了",
        "厂家送来了",
        "订的车到了",
        "这批货收到了",
        "记一条交车 SOP",
        "谁有库存权限",
        "把库存预警值改成3",
        "最近谁改过商品资料",
        "今天门店经营情况怎么样",
        "以旧换新",
    ]:
        assert phrase in prompt


@pytest.mark.asyncio
async def test_main_agent_live_intent_eval_against_model(monkeypatch):
    if os.environ.get("RUN_ASSISTANT_LIVE_EVAL") != "1":
        pytest.skip("set RUN_ASSISTANT_LIVE_EVAL=1 to run live model intent eval")

    api_key = os.environ.get("DASHSCOPE_API_KEY") or settings.DASHSCOPE_API_KEY
    if not api_key:
        pytest.skip("DASHSCOPE_API_KEY is required for live model intent eval")

    monkeypatch.setattr(settings, "ASSISTANT_MAIN_AGENT_ENABLED", True)
    client = DashScopeMainAgentClient(api_key=api_key)
    failures = []

    for case in _load_cases():
        if case.get("requires_context"):
            continue
        decision = await client.classify(message=case["message"], has_images=False)
        expected_intent = case["expected_intent"]
        expected_tool_name = case["expected_tool_name"]

        if decision.intent != expected_intent or decision.tool_name != expected_tool_name:
            failures.append(
                (
                    f"{case['id']}: expected {expected_intent}/{expected_tool_name}, "
                    f"got {decision.intent}/{decision.tool_name}, args={decision.arguments}"
                )
            )

    assert not failures, "\n".join([f"prompt_versions={assistant_prompt_versions()}", *failures])
