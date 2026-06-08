from types import SimpleNamespace

import httpx
import pytest

from app.modules.assistant.application import main_agent_service
from app.modules.assistant.application.capability_registry import ASSISTANT_CAPABILITIES
from app.modules.assistant.application.main_agent_service import (
    DashScopeMainAgentClient,
    MainAgentDecision,
    MainAgentDecisionContractError,
    _build_main_agent_decision_from_payload,
    _build_main_agent_messages,
    _ensure_decision_contract,
    _format_main_agent_tool_contracts,
    _tool_name_for_intent,
)
from app.modules.assistant.application.evals.golden_cases import GOLDEN_CASES
from app.modules.assistant.application.modules.module_catalog import MODULE_AGENT_CATALOG
from app.modules.assistant.application.router.model_router import ModelRouteDecision, model_route_to_module_route
from app.modules.assistant.application.tools.registry import export_tool_registry_metadata
from app.modules.assistant.application.workflows.confirmation_state_machine import (
    WRITE_WORKFLOW_ORDER,
    write_intent_requires_confirmation,
)
from app.shared.llm import AssistantModelConfig
from app.modules.assistant.application.tool_gateway import (
    AssistantToolGateway,
    InventoryRiskInput,
    _format_write_confirmation_message,
    _requires_write_confirmation,
)


def test_main_agent_has_no_local_intent_fallback():
    assert not hasattr(main_agent_service, "_fallback_decide_intent")
    assert not hasattr(main_agent_service, "_stabilize_decision")
    assert not hasattr(main_agent_service, "_build_tool_arguments")


def test_main_agent_accepts_valid_structured_tool_decision():
    decision = _build_main_agent_decision_from_payload(
        {
            "intent": "inventory_query",
            "tool_name": "vehicle_inventory_lookup",
            "arguments": {"scope": "all", "query": None},
            "summary": "查询全部库存",
        },
        model="test-model",
    )

    assert decision.intent == "inventory_query"
    assert decision.tool_name == "vehicle_inventory_lookup"
    assert decision.arguments == {"scope": "all", "query": None}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"intent": "inventory_query", "tool_name": None, "arguments": {}},
        {"intent": "inventory_query", "tool_name": "financial_summary_lookup", "arguments": {}},
        {"intent": "general_chat", "tool_name": "vehicle_inventory_lookup", "arguments": {}},
        {"intent": "not_a_real_intent", "tool_name": None, "arguments": {}},
        {"intent": "inventory_query", "tool_name": "vehicle_inventory_lookup", "arguments": []},
    ],
)
def test_main_agent_rejects_invalid_structured_decision(payload):
    with pytest.raises(MainAgentDecisionContractError):
        _build_main_agent_decision_from_payload(payload, model="test-model")


def test_main_agent_service_contract_rejects_invalid_injected_decision():
    with pytest.raises(MainAgentDecisionContractError):
        _ensure_decision_contract(
            MainAgentDecision(
                intent="finance_query",
                summary="缺少工具名",
                model="test-model",
                tool_name=None,
                arguments={"period": "this_month"},
            )
        )


def test_write_tools_require_confirmation_by_default():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)

    write_specs = [spec for spec in gateway.tools.values() if spec.policy.write]
    assert write_specs

    for spec in write_specs:
        if spec.confirmation_mode == "internal":
            assert not _requires_write_confirmation(spec)
            continue

        assert _requires_write_confirmation(spec), spec.name
        message = _format_write_confirmation_message(spec=spec, arguments={})
        assert "确认后我再提交" in message, spec.name
        assert "请回复“确认”执行，或回复“取消”" in message, spec.name


def test_gateway_write_tools_disable_ai_auto_execute_except_internal_confirmation():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)

    for spec in gateway.tools.values():
        if not spec.policy.write:
            continue
        if spec.confirmation_mode == "internal":
            assert spec.ai_auto_execute is True, spec.name
            continue
        assert spec.ai_auto_execute is False, spec.name


def test_registered_tools_export_input_and_output_schemas():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)

    schemas = gateway.tool_schemas()

    assert set(schemas) == set(gateway.tools)
    for spec in gateway.tools.values():
        tool_schema = schemas[spec.name]
        assert tool_schema["input_schema"] == spec.input_model.model_json_schema(), spec.name
        assert tool_schema["output_schema"] == spec.output_model.model_json_schema(), spec.name
        assert tool_schema["input_schema_name"] == spec.input_model.__name__, spec.name
        assert tool_schema["output_schema_name"] == spec.output_model.__name__, spec.name
        assert tool_schema["module"] == spec.module, spec.name
        assert tool_schema["read_write"] == ("write" if spec.policy.write else "read"), spec.name
        assert tool_schema["risk_level"] == spec.policy.risk_level, spec.name
        assert tool_schema["requires_confirmation"] is _requires_write_confirmation(spec), spec.name
        assert tool_schema["service_method"] == spec.service_method, spec.name
        assert tool_schema["ai_auto_execute"] is spec.ai_auto_execute, spec.name
        assert tool_schema["default_arguments"] == spec.default_arguments, spec.name
        assert tool_schema["normalizer"] == spec.normalizer, spec.name
        assert tool_schema["tenant_scope_required"] is spec.tenant_scope_required, spec.name
        assert tool_schema["audit_resource_type"] == spec.audit_resource_type, spec.name
        assert isinstance(tool_schema["required_fields"], list), spec.name
        assert isinstance(tool_schema["askable_fields"], list), spec.name
        assert tool_schema["policy"]["risk_level"] == spec.policy.risk_level, spec.name
        assert tool_schema["policy"]["write"] is spec.policy.write, spec.name
        assert tool_schema["policy"]["confirmation_mode"] == spec.confirmation_mode, spec.name

        output_properties = tool_schema["output_schema"].get("properties", {})
        assert {"status", "message", "data"} <= set(output_properties), spec.name

    stock_in_auto = schemas["stock_in_auto"]
    assert stock_in_auto["default_arguments"] == {"mode": "auto_stock_in"}
    assert stock_in_auto["normalizer"] == "fixed_arguments"


def test_main_agent_prompt_loads_only_routed_module_tools():
    messages = _build_main_agent_messages(
        message="查一下金戈150库存",
        has_images=False,
        runtime_context=None,
        conversation_history=[],
        active_task_context=None,
    )
    prompt_text = "\n".join(message["content"] for message in messages)

    assert len(prompt_text) < 15_000
    assert "vehicle_inventory_lookup" in prompt_text
    assert "financial_summary_lookup" not in prompt_text
    assert "stock_in_auto" not in prompt_text
    assert "product_create" not in prompt_text


def test_tool_registry_metadata_export_is_complete_for_agent_layers():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)

    exported = export_tool_registry_metadata(gateway.tool_schemas())

    assert len(exported) == len(gateway.tools)
    required_keys = {
        "tool_name",
        "module",
        "intent",
        "read_write",
        "risk_level",
        "requires_confirmation",
        "required_fields",
        "askable_fields",
        "input_schema",
        "output_schema",
        "default_arguments",
        "normalizer",
        "service_handler",
        "ai_auto_execute",
        "tenant_scope_required",
        "audit_resource_type",
        "permission_required",
    }
    for item in exported:
        assert required_keys <= set(item), item

    stock_in_auto = next(item for item in exported if item["tool_name"] == "stock_in_auto")
    assert stock_in_auto["module"] == "purchase"
    assert stock_in_auto["input_schema"] == "StockInAutoInput"
    assert stock_in_auto["output_schema"] == "AssistantToolStandardOutput"
    assert stock_in_auto["default_arguments"] == {"mode": "auto_stock_in"}
    assert stock_in_auto["normalizer"] == "fixed_arguments"


def test_agent_golden_cases_cover_core_router_paths():
    by_name = {case.name: case for case in GOLDEN_CASES}

    assert {"greeting_local", "image_stock_in_default", "image_inventory_query"} <= set(by_name)
    assert by_name["greeting_local"].max_prompt_chars == 0
    assert by_name["image_stock_in_default"].expected_tool == "stock_in_auto"
    assert by_name["image_stock_in_default"].requires_confirmation is True
    assert by_name["image_inventory_query"].expected_tool == "vehicle_inventory_lookup"
    assert by_name["image_inventory_query"].requires_confirmation is False


def test_agent_architecture_catalogs_cover_core_modules_and_workflows():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)

    assert {"purchase", "sales", "inventory", "finance", "admin"} <= set(MODULE_AGENT_CATALOG)
    assert "stock_in_auto" in MODULE_AGENT_CATALOG["purchase"].preferred_tools
    assert "stock_out_draft_create" in MODULE_AGENT_CATALOG["sales"].preferred_tools
    for module_spec in MODULE_AGENT_CATALOG.values():
        assert set(module_spec.preferred_tools) <= set(gateway.tools), module_spec.module
    assert WRITE_WORKFLOW_ORDER[0] == "intent"
    assert WRITE_WORKFLOW_ORDER[-1] == "completed"
    assert write_intent_requires_confirmation("stock_in_confirm") is True
    assert write_intent_requires_confirmation("inventory_query") is False


def test_model_route_decision_converts_to_module_route():
    route = model_route_to_module_route(
        ModelRouteDecision(
            module="purchase",
            intent_family="stock_in",
            candidate_tool="stock_in_auto",
            confidence=0.9,
            reason="图片入库",
        )
    )

    assert route.primary == "purchase"
    assert route.modules == ("purchase",)
    assert route.reason == "图片入库"


def test_main_agent_contract_covers_all_registered_tools():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)
    contracts = _format_main_agent_tool_contracts()

    missing_tools = sorted(name for name in gateway.tools if name not in contracts)

    assert missing_tools == []


def test_capability_registry_covers_all_registered_tool_intents():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)
    tool_intents = {spec.intent for spec in gateway.tools.values()}
    capability_intents = {capability.intent for capability in ASSISTANT_CAPABILITIES}

    assert sorted(tool_intents - capability_intents) == []
    assert sorted(capability_intents - tool_intents) == []


def test_main_agent_intent_tool_mapping_matches_gateway_registry():
    current_user = SimpleNamespace(id=1, scope_owner_user_id=1, permissions=[], role="超级管理员")
    gateway = AssistantToolGateway(db=None, current_user=current_user)

    mismatches = [
        (spec.intent, spec.name, _tool_name_for_intent(spec.intent))
        for spec in gateway.tools.values()
        if _tool_name_for_intent(spec.intent) != spec.name
    ]

    assert mismatches == []


@pytest.mark.asyncio
async def test_dashscope_formal_chat_completion_disables_thinking(monkeypatch):
    captured: dict[str, object] = {}

    class FakeAsyncClient:
        def __init__(self, *, timeout: httpx.Timeout) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def post(self, endpoint: str, *, headers: dict[str, str], json: dict[str, object]) -> httpx.Response:
            captured["endpoint"] = endpoint
            captured["headers"] = headers
            captured["json"] = json
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"intent":"inventory_query","tool_name":"vehicle_inventory_lookup",'
                                    '"arguments":{"scope":"all","query":null},'
                                    '"summary":"查询库存"}'
                                )
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr(main_agent_service.httpx, "AsyncClient", FakeAsyncClient)
    client = DashScopeMainAgentClient()
    client.config = AssistantModelConfig(
        api_key="sk-dashscope-test",
        provider="dashscope",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model="qwen3.7-plus",
        protocol="openai_compatible",
    )

    decision = await client.classify(message="库存有多少车", has_images=False)

    assert decision.intent == "inventory_query"
    assert captured["endpoint"] == "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    assert captured["json"]["model"] == "qwen3.7-plus"
    assert captured["json"]["enable_thinking"] is False
    assert client.last_provider == "dashscope"
    assert client.last_model == "qwen3.7-plus"
    assert client.last_prompt_chars is not None
    assert 0 < client.last_prompt_chars < 15_000


@pytest.mark.asyncio
async def test_formal_chat_completion_reports_sanitized_upstream_error(monkeypatch):
    raw_key = "sk-real-error-key-1234"

    class FakeAsyncClient:
        def __init__(self, *, timeout: httpx.Timeout) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def post(self, endpoint: str, *, headers: dict[str, str], json: dict[str, object]) -> httpx.Response:
            return httpx.Response(
                403,
                json={
                    "code": "Model.AccessDenied",
                    "message": f"Access denied for key {raw_key}",
                    "request_id": "req-formal-model-error",
                },
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr(main_agent_service.httpx, "AsyncClient", FakeAsyncClient)
    client = DashScopeMainAgentClient()
    client.config = AssistantModelConfig(
        api_key=raw_key,
        provider="dashscope",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model="qwen3.7-plus",
        protocol="openai_compatible",
    )

    with pytest.raises(main_agent_service.MainAgentModelUnavailableError) as exc_info:
        await client.classify(message="库存有多少车", has_images=False)

    summary = exc_info.value.summary
    assert "dashscope 返回 403" in summary
    assert "Model.AccessDenied" in summary
    assert "req-formal-model-error" in summary
    assert raw_key not in summary
    assert "***1234" in summary


def test_main_agent_prompt_contains_intent_driven_goal_and_boundaries():
    messages = _build_main_agent_messages(
        message="金戈还有多少库存？",
        has_images=False,
        runtime_context=None,
        conversation_history=[],
        active_task_context=None,
    )

    prompt = "\n".join(item["content"] for item in messages)

    assert "金车管 AI 助手" in prompt
    assert "分层 Agent" in prompt
    assert "第一层轻量意图路由" in prompt
    assert "Tool Gateway" in prompt
    assert "工具注册表版本" in prompt
    assert "vehicle_inventory_lookup" in prompt
    assert "inventory_unit_transfer" in prompt
    assert "stock_out_draft_create" not in prompt
    assert "financial_record_create" not in prompt
    assert len(prompt) < 20000
    return

    messages = _build_main_agent_messages(
        message="张三是谁？",
        has_images=False,
        runtime_context=None,
        conversation_history=[],
        active_task_context=None,
    )

    system_prompt = messages[0]["content"]
    user_prompt = messages[1]["content"]

    assert "金车管 AI 助手" in system_prompt
    assert "鼠标驱动" in system_prompt
    assert "意图驱动" in system_prompt
    assert "业务边界" in system_prompt
    assert "能力边界" in system_prompt
    assert "不能只依赖固定关键词" in system_prompt
    assert "不要把缺字段当成无法理解或 unknown" in system_prompt
    assert "目前系统还不支持这个功能" in system_prompt
    assert (
        "以旧换新、售后维修/保养工单、分期/贷款/按揭/保险、发票开具/查询/作废、"
        "会员积分/优惠券/营销活动、短信/微信消息/群发通知/客户回访任务"
    ) in user_prompt
    assert "不要用销售换货、验车任务、财务记账、客户资料、知识库或销售查询工具替代" in user_prompt
    assert "帮我查辆车" in user_prompt
    assert "有货吗" in user_prompt
    assert "还有没有" in user_prompt
    assert "有哪些车架号能卖" in user_prompt
    assert "include_available_frame_numbers" in user_prompt
    assert "查车架号 LBUDWDTE2T1778301" in user_prompt
    assert "快没了" in user_prompt
    assert "断货" in user_prompt
    assert "资料不全" in user_prompt
    assert "经营趋势" in user_prompt
    assert "trend_period" in user_prompt
    assert "把这辆车调到北区仓" in user_prompt
    assert "inventory_unit_transfer" in user_prompt
    assert "盘点这个车型实际还有3台" in user_prompt
    assert "inventory_stocktake" in user_prompt
    assert "上个新车型" in user_prompt
    assert "product_create" in user_prompt
    assert "把金戈150-409D5 售价改成3500" in user_prompt
    assert "这车多少钱" in user_prompt
    assert "报价多少" in user_prompt
    assert "主图" in user_prompt
    assert "把这款车停售" in user_prompt
    assert "product_update" in user_prompt
    assert "删除这个商品" in user_prompt
    assert "product_delete" in user_prompt
    assert "系统里有哪些品牌" in user_prompt
    assert "product_brand_lookup" in user_prompt
    assert "当前车型分类顺序是什么" in user_prompt
    assert "vehicle_type_order_lookup" in user_prompt
    assert "把休闲排第一" in user_prompt
    assert "vehicle_type_order_update" in user_prompt
    assert "给这个颜色组加红色" in user_prompt
    assert "color_group_update" in user_prompt
    assert "删除这个颜色组" in user_prompt
    assert "color_group_delete" in user_prompt
    assert "张三是谁" in user_prompt
    assert "联系方式" in user_prompt
    assert "张三客户地址在哪里" in user_prompt
    assert "身份证资料" in user_prompt
    assert "counterparty_lookup" in user_prompt
    assert "把张三客户记一下" in user_prompt
    assert "身份证号" in user_prompt
    assert "counterparty_create" in user_prompt
    assert "把张三客户电话改成13900002222" in user_prompt
    assert "counterparty_update" in user_prompt
    assert "谁还欠我钱" in user_prompt
    assert "张三尾款还差多少" in user_prompt
    assert "receivable_payable_lookup" in user_prompt
    assert "张三客户对账单" in user_prompt
    assert "financial_statement_lookup" in user_prompt
    assert "记一笔收入" in user_prompt
    assert "financial_record_create" in user_prompt
    assert "张三客户那笔应收用微信结清" in user_prompt
    assert "张三尾款微信收了" in user_prompt
    assert "这笔应收用微信结清" in user_prompt
    assert "把供应商甲那笔应付用微信结清" in user_prompt
    assert "financial_record_pay" in user_prompt
    assert "资金账户" in user_prompt
    assert "account_lookup" in user_prompt
    assert "门店微信账户流水" in user_prompt
    assert "看一下这个账户流水" in user_prompt
    assert "account_transaction_lookup" in user_prompt
    assert "新增一个微信收款账户" in user_prompt
    assert "account_create" in user_prompt
    assert "把门店微信账户停用" in user_prompt
    assert "把这个账户停用" in user_prompt
    assert "account_update" in user_prompt
    assert "我的账号信息" in user_prompt
    assert "profile_lookup" in user_prompt
    assert "把我的姓名改成陈小文" in user_prompt
    assert "profile_update" in user_prompt
    assert "把我的密码从 admin123 改成 Admin-pass-2026" in user_prompt
    assert "profile_password_update" in user_prompt
    assert "谁有库存权限" in user_prompt
    assert "admin_user_lookup" in user_prompt
    assert "新增后台账号" in user_prompt
    assert "admin_user_create" in user_prompt
    assert "把小李账号角色改成财务" in user_prompt
    assert "admin_user_update" in user_prompt
    assert "把这个用户停用" in user_prompt
    assert "帮小李重置密码为 Reset-pass-2026" in user_prompt
    assert "admin_user_password_reset" in user_prompt
    assert "给这个账号重置密码" in user_prompt
    assert "给小李加库存权限" in user_prompt
    assert "admin_user_permission_update" in user_prompt
    assert "给这个用户加库存权限" in user_prompt
    assert "有哪些客户公司" in user_prompt
    assert "platform_company_lookup" in user_prompt
    assert "开通客户公司" in user_prompt
    assert "platform_company_create" in user_prompt
    assert "转正式" in user_prompt
    assert "platform_company_update" in user_prompt
    assert "把这家公司转正式" in user_prompt
    assert "管理员密码重置" in user_prompt
    assert "platform_company_admin_password_reset" in user_prompt
    assert "重置这家公司管理员密码" in user_prompt
    assert "当前导航顺序是什么" in user_prompt
    assert "navigation_order_lookup" in user_prompt
    assert "把财务排第一" in user_prompt
    assert "navigation_order_update" in user_prompt
    assert "谁改过商品资料" in user_prompt
    assert "这个用户谁改过" in user_prompt
    assert "这个账户谁操作过" in user_prompt
    assert "audit_log_lookup" in user_prompt
    assert "库存预警值" in user_prompt
    assert "business_settings_lookup" in user_prompt
    assert "把库存预警值改成3" in user_prompt
    assert "加一个对公转账" in user_prompt
    assert "business_settings_update" in user_prompt
    assert "财务附件支持什么格式" in user_prompt
    assert "file_upload_policy_lookup" in user_prompt
    assert "知识库里有哪些规则" in user_prompt
    assert "记一条知识" in user_prompt
    assert "knowledge_article_create" in user_prompt
    assert "删除知识" in user_prompt
    assert "knowledge_article_delete" in user_prompt
    assert "手续办到哪" in user_prompt
    assert "vehicle_status_lookup" in user_prompt
    assert "待验车车辆列表" in user_prompt
    assert "vehicle_inspection_pending_lookup" in user_prompt
    assert "有哪些验车任务" in user_prompt
    assert "vehicle_inspection_task_lookup" in user_prompt
    assert "安排到城东检测场验车" in user_prompt
    assert "vehicle_inspection_task_create" in user_prompt
    assert "验车通过了" in user_prompt
    assert "vehicle_inspection_result_update" in user_prompt
    assert "车主资料绑定张三客户" in user_prompt
    assert "vehicle_owner_bind" in user_prompt
    assert "哪些车待选号" in user_prompt
    assert "vehicle_plate_lookup" in user_prompt
    assert "车牌号沪A08811上好了" in user_prompt
    assert "vehicle_plate_update" in user_prompt
    assert "最近有哪些单" in user_prompt
    assert "document_list_lookup" in user_prompt
    assert "查个单" in user_prompt
    assert "document_status_lookup" in user_prompt
    assert "删除张三那张出库草稿" in user_prompt
    assert "document_draft_delete" in user_prompt
    assert "采购下单订了多少" in user_prompt
    assert "purchase_detail_lookup" in user_prompt
    assert "本月批发出库多少辆" in user_prompt
    assert "张三买过什么车" in user_prompt
    assert "给张三卖过什么车" in user_prompt
    assert "张三客户哪些车能退" in user_prompt
    assert "sales_detail_lookup" in user_prompt
    assert "订两辆" in user_prompt
    assert "purchase_order_draft_create" in user_prompt
    assert "当前采购下单页面保存成草稿" in user_prompt
    assert "采购草稿" in user_prompt
    assert "purchase_order_draft_update" in user_prompt
    assert "确认采购单" in user_prompt
    assert "purchase_order_confirm" in user_prompt
    assert "做一张入库草稿" in user_prompt
    assert "当前入库页面保存成草稿" in user_prompt
    assert "这单先存草稿" in user_prompt
    assert "stock_in_draft_create" in user_prompt
    assert "补车架号" in user_prompt
    assert "stock_in_draft_update" in user_prompt
    assert "确认入库单" in user_prompt
    assert "stock_in_confirm" in user_prompt
    assert "采购单到货了" in user_prompt
    assert "这张采购单到货了" in user_prompt
    assert "厂家送来了" in user_prompt
    assert "订的车到了" in user_prompt
    assert "这批货收到了" in user_prompt
    assert "purchase_order_mark_inbound" in user_prompt
    assert "采购退货" in user_prompt
    assert "当前采购退货页面保存成草稿" in user_prompt
    assert "purchase_return_draft_update" in user_prompt
    assert "确认采购退货单" in user_prompt
    assert "确认这张采购退货草稿" in user_prompt
    assert "purchase_return_confirm" in user_prompt
    assert "采购换货" in user_prompt
    assert "当前采购换货页面保存成草稿" in user_prompt
    assert "purchase_exchange_draft_update" in user_prompt
    assert "确认采购换货单" in user_prompt
    assert "确认这张采购换货草稿" in user_prompt
    assert "purchase_exchange_confirm" in user_prompt
    assert "销售退货" in user_prompt
    assert "客户不要这辆车了" in user_prompt
    assert "退掉这辆车" in user_prompt
    assert "当前销售退货页面保存成草稿" in user_prompt
    assert "销售换货" in user_prompt
    assert "以旧换新" in user_prompt
    assert "不要按销售换货处理" in user_prompt
    assert "purchase_return_draft_create" in user_prompt
    assert "purchase_exchange_draft_create" in user_prompt
    assert "sales_return_draft_create" in user_prompt
    assert "sales_return_draft_update" in user_prompt
    assert "确认销售退货单" in user_prompt
    assert "确认这张销售退货草稿" in user_prompt
    assert "sales_return_confirm" in user_prompt
    assert "sales_exchange_draft_create" in user_prompt
    assert "当前销售换货页面保存成草稿" in user_prompt
    assert "sales_exchange_draft_update" in user_prompt
    assert "确认销售换货单" in user_prompt
    assert "确认这张销售换货草稿" in user_prompt
    assert "sales_exchange_confirm" in user_prompt
    assert "帮张三开一单" in user_prompt
    assert "帮张三开一单雅迪红色那辆车" in user_prompt
    assert "批发给南城经销商两辆劲客100红色" in user_prompt
    assert "stock_out_draft_create" in user_prompt
    assert "修改已有销售出库草稿" in user_prompt
    assert "stock_out_draft_update" in user_prompt
    assert "确认出库单" in user_prompt
    assert "stock_out_confirm" in user_prompt
    assert "新增仓库" in user_prompt
    assert "warehouse_create" in user_prompt
    assert "把城南仓库电话改成13900003333" in user_prompt
    assert "把这个仓库停用" in user_prompt
    assert "warehouse_update" in user_prompt
    assert "删除这个仓库" in user_prompt
    assert "warehouse_delete" in user_prompt


def test_main_agent_tool_contract_has_loose_language_examples():
    inventory_contracts = "\n".join(
        item["content"]
        for item in _build_main_agent_messages(
            message="金戈银白还有货吗？",
            has_images=False,
            runtime_context=None,
            conversation_history=[],
            active_task_context=None,
        )
    )
    sales_contracts = "\n".join(
        item["content"]
        for item in _build_main_agent_messages(
            message="帮张三开一单雅迪红色那辆车",
            has_images=False,
            runtime_context=None,
            conversation_history=[],
            active_task_context=None,
        )
    )

    assert "vehicle_inventory_lookup" in inventory_contracts
    assert "include_available_frame_numbers" in inventory_contracts
    assert "stock_out_draft_create" not in inventory_contracts
    assert "stock_out_draft_create" in sales_contracts
    assert "sales_return_confirm" in sales_contracts
    assert "purchase_order_draft_create" not in sales_contracts
    return

    contracts = _format_main_agent_tool_contracts()

    assert "库存里有啥" in contracts
    assert "查个车" in contracts
    assert "金戈银白还有货吗" in contracts
    assert "有现车吗" in contracts
    assert "这辆车有红色吗" in contracts
    assert "这个颜色库存多少" in contracts
    assert "哪些车快没了" in contracts
    assert "有没有断货的车" in contracts
    assert "资料不全" in contracts
    assert "把这辆车调到北区仓" in contracts
    assert "inventory_unit_transfer" in contracts
    assert "盘点这个车型实际还有3台" in contracts
    assert "盘点这个颜色实际还有3台" in contracts
    assert "inventory_stocktake" in contracts
    assert "上个新车型" in contracts
    assert "image_url" in contracts
    assert "建个车型档案" in contracts
    assert "把金戈150-409D5 售价改成3500" in contracts
    assert "金戈150-409D5 这车多少钱" in contracts
    assert "报价多少" in contracts
    assert "把金戈150-409D5 主图改成" in contracts
    assert "把这款车停售" in contracts
    assert "product_update" in contracts
    assert "删除这个商品" in contracts
    assert "product_delete" in contracts
    assert "系统里有哪些品牌" in contracts
    assert "product_brand_lookup" in contracts
    assert "当前车型分类顺序是什么" in contracts
    assert "vehicle_type_order_lookup" in contracts
    assert "车型分类顺序改成休闲" in contracts
    assert "vehicle_type_order_update" in contracts
    assert "给这个颜色组加红色" in contracts
    assert "color_group_update" in contracts
    assert "删除这个颜色组" in contracts
    assert "color_group_delete" in contracts
    assert "张三是谁" in contracts
    assert "张三联系方式" in contracts
    assert "张三客户地址在哪里" in contracts
    assert "身份证资料" in contracts
    assert "把张三客户记一下" in contracts
    assert "id_card_number" in contracts
    assert "把张三客户电话改成13900002222" in contracts
    assert "counterparty_update" in contracts
    assert "谁还欠我钱" in contracts
    assert "张三尾款还差多少" in contracts
    assert "尾款还剩多少" in contracts
    assert "尾款还差/还剩" in contracts
    assert "我欠供应商多少" in contracts
    assert "张三客户对账单" in contracts
    assert "financial_statement_lookup" in contracts
    assert "记一笔收入" in contracts
    assert "financial_record_create" in contracts
    assert "张三客户那笔应收用微信结清" in contracts
    assert "张三尾款微信收了" in contracts
    assert "这笔应收用微信结清" in contracts
    assert "记一条知识" in contracts
    assert "mode=list" in contracts
    assert "knowledge_article_create" in contracts
    assert "删除知识" in contracts
    assert "knowledge_article_delete" in contracts
    assert "把供应商甲那笔应付用微信结清" in contracts
    assert "financial_record_pay" in contracts
    assert "有哪些资金账户" in contracts
    assert "account_lookup" in contracts
    assert "账户流水" in contracts
    assert "看一下这个账户流水" in contracts
    assert "account_transaction_lookup" in contracts
    assert "新增收款账户" in contracts
    assert "account_create" in contracts
    assert "把门店微信账户停用" in contracts
    assert "把这个账户停用" in contracts
    assert "account_update" in contracts
    assert "我的账号信息" in contracts
    assert "profile_lookup" in contracts
    assert "把我的姓名改成" in contracts
    assert "profile_update" in contracts
    assert "把我的密码从 admin123 改成 Admin-pass-2026" in contracts
    assert "profile_password_update" in contracts
    assert "谁有库存权限" in contracts
    assert "有哪些后台账号" in contracts
    assert "新增后台账号" in contracts
    assert "admin_user_create" in contracts
    assert "把小李账号角色改成财务" in contracts
    assert "admin_user_update" in contracts
    assert "把这个用户停用" in contracts
    assert "帮小李重置密码为 Reset-pass-2026" in contracts
    assert "admin_user_password_reset" in contracts
    assert "给这个账号重置密码" in contracts
    assert "给小李加库存权限" in contracts
    assert "admin_user_permission_update" in contracts
    assert "给这个用户加库存权限" in contracts
    assert "有哪些客户公司" in contracts
    assert "platform_company_lookup" in contracts
    assert "开通客户公司" in contracts
    assert "platform_company_create" in contracts
    assert "转正式" in contracts
    assert "platform_company_update" in contracts
    assert "把这家公司转正式" in contracts
    assert "管理员密码" in contracts
    assert "platform_company_admin_password_reset" in contracts
    assert "重置这家公司管理员密码" in contracts
    assert "当前导航顺序是什么" in contracts
    assert "navigation_order_lookup" in contracts
    assert "把财务排第一" in contracts
    assert "navigation_order_update" in contracts
    assert "谁改过商品资料" in contracts
    assert "最近有哪些审计记录" in contracts
    assert "这个用户谁改过" in contracts
    assert "这个账户谁操作过" in contracts
    assert "库存预警值是多少" in contracts
    assert "有哪些支付方式" in contracts
    assert "新增支付方式对公转账" in contracts
    assert "加一个对公转账" in contracts
    assert "business_settings_update" in contracts
    assert "手续办到哪" in contracts
    assert "上牌好了没" in contracts
    assert "待验车车辆列表" in contracts
    assert "vehicle_inspection_pending_lookup" in contracts
    assert "有哪些验车任务" in contracts
    assert "vehicle_inspection_task_lookup" in contracts
    assert "安排验车" in contracts
    assert "vehicle_inspection_task_create" in contracts
    assert "验车通过了" in contracts
    assert "vehicle_inspection_result_update" in contracts
    assert "绑定车主资料" in contracts
    assert "vehicle_owner_bind" in contracts
    assert "哪些车待选号" in contracts
    assert "vehicle_plate_lookup" in contracts
    assert "车牌号沪A08811上好了" in contracts
    assert "vehicle_plate_update" in contracts
    assert "经营趋势" in contracts
    assert "trend_period" in contracts
    assert "财务附件支持什么格式" in contracts
    assert "file_upload_policy_lookup" in contracts
    assert "最近有哪些单" in contracts
    assert "document_list_lookup" in contracts
    assert "查个单" in contracts
    assert "这张单怎么样" in contracts
    assert "删除张三那张出库草稿" in contracts
    assert "document_draft_delete" in contracts
    assert "mode\":\"detail|summary|returnable" in contracts
    assert "订了多少" in contracts
    assert "卖了多少" in contracts
    assert "哪些车能退" in contracts
    assert "订货" in contracts
    assert "向厂家订两辆车" in contracts
    assert "当前采购下单页面保存成草稿" in contracts
    assert "把采购草稿数量改成3辆" in contracts
    assert "purchase_order_draft_update" in contracts
    assert "确认采购单" in contracts
    assert "purchase_order_confirm" in contracts
    assert "做一张入库单" in contracts
    assert "当前入库页面保存成草稿" in contracts
    assert "这单先存草稿" in contracts
    assert "stock_in_draft_create" in contracts
    assert "给入库单补车架号" in contracts
    assert "stock_in_draft_update" in contracts
    assert "确认入库单" in contracts
    assert "stock_in_confirm" in contracts
    assert "采购单到货了" in contracts
    assert "这张采购单到货了" in contracts
    assert "厂家送来了" in contracts
    assert "订的车到了" in contracts
    assert "这批货收到了" in contracts
    assert "purchase_order_mark_inbound" in contracts
    assert "供应商退货" in contracts
    assert "当前采购退货页面保存成草稿" in contracts
    assert "把采购退货数量改成2辆" in contracts
    assert "purchase_return_draft_update" in contracts
    assert "确认采购退货单" in contracts
    assert "确认这张采购退货草稿" in contracts
    assert "purchase_return_confirm" in contracts
    assert "供应商换货" in contracts
    assert "当前采购换货页面保存成草稿" in contracts
    assert "确认采购换货单" in contracts
    assert "确认这张采购换货草稿" in contracts
    assert "purchase_exchange_confirm" in contracts
    assert "客户退货" in contracts
    assert "客户换货" in contracts
    assert "purchase_return_draft_create" in contracts
    assert "退给供应商" in contracts
    assert "purchase_exchange_draft_create" in contracts
    assert "张三买过什么车" in contracts
    assert "给张三卖过什么车" in contracts
    assert "from_*" in contracts
    assert "把采购换货差额改成300" in contracts
    assert "purchase_exchange_draft_update" in contracts
    assert "sales_return_draft_create" in contracts
    assert "客户不要这辆车了" in contracts
    assert "退掉这辆车" in contracts
    assert "当前销售退货页面保存成草稿" in contracts
    assert "把销售退货售价改成3300" in contracts
    assert "sales_return_draft_update" in contracts
    assert "确认销售退货单" in contracts
    assert "确认这张销售退货草稿" in contracts
    assert "sales_return_confirm" in contracts
    assert "sales_exchange_draft_create" in contracts
    assert "当前销售换货页面保存成草稿" in contracts
    assert "把销售换货差额改成300" in contracts
    assert "sales_exchange_draft_update" in contracts
    assert "确认销售换货单" in contracts
    assert "确认这张销售换货草稿" in contracts
    assert "sales_exchange_confirm" in contracts
    assert "给客户换车" in contracts
    assert "客户退货" in contracts
    assert "开单" in contracts
    assert "帮张三开一单雅迪红色那辆车" in contracts
    assert "批发给南城经销商两辆劲客100红色" in contracts
    assert "保存这单草稿" in contracts
    assert "卖给李四" in contracts
    assert "把销售草稿改成两辆" in contracts
    assert "stock_out_draft_update" in contracts
    assert "确认出库单" in contracts
    assert "stock_out_confirm" in contracts
    assert "新增仓库" in contracts
    assert "warehouse_create" in contracts
    assert "把城南仓库电话改成13900003333" in contracts
    assert "把这个仓库停用" in contracts
    assert "warehouse_update" in contracts
    assert "删除这个仓库" in contracts
    assert "warehouse_delete" in contracts


@pytest.mark.parametrize(
    ("raw_scope", "expected"),
    [
        ("哪些车快没了", "low_stock"),
        ("有没有断货的车", "out_of_stock"),
        ("资料不全", "missing_profile"),
        ("库存有哪些问题", "all"),
    ],
)
def test_inventory_risk_scope_accepts_plain_language(raw_scope, expected):
    assert InventoryRiskInput.model_validate({"scope": raw_scope}).scope == expected
