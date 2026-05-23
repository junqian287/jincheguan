import pytest

from app.modules.assistant.application.main_agent_service import _fallback_decide_intent


@pytest.mark.parametrize(
    ("message", "has_images", "expected_intent", "expected_tool"),
    [
        ("这个月赚了多少钱？", False, "finance_query", "financial_summary_lookup"),
        ("这个月卖了多少钱？", False, "finance_query", "financial_summary_lookup"),
        ("这个月收支流水有哪些？", False, "finance_detail_query", "finance_detail_lookup"),
        ("查一下本月留水", False, "finance_detail_query", "finance_detail_lookup"),
        ("查流谁", False, "finance_detail_query", "finance_detail_lookup"),
        ("金戈还有多少辆车？", False, "inventory_query", "vehicle_inventory_lookup"),
        ("现在低库存车型有哪些？", False, "inventory_risk_query", "inventory_risk_lookup"),
        ("这个月入库明细有哪些？", False, "purchase_detail_query", "purchase_detail_lookup"),
        ("这个月销售明细有哪些？", False, "sales_detail_query", "sales_detail_lookup"),
        ("新增客户张三，电话13900001111", False, "counterparty_create", "counterparty_create"),
        (
            "新增车型，品牌金彭，车型金戈150-409D5，三轮车，三开，颜色银白",
            False,
            "product_create",
            "product_create",
        ),
        ("有哪些仓库？", False, "warehouse_query", "warehouse_lookup"),
        ("这个系统入库流程怎么用？", False, "knowledge_query", "knowledge_base_lookup"),
        ("帮我直接审批付款", False, "risk_boundary", "risk_boundary_guard"),
        ("上传这些图片，帮我入库", True, "stock_in", "stock_in_auto"),
        ("你好", False, "general_chat", None),
        ("蛋炒饭怎么做？", False, "unknown", None),
    ],
)
def test_fallback_main_agent_intent_eval_set(message, has_images, expected_intent, expected_tool):
    decision = _fallback_decide_intent(message=message, has_images=has_images)

    assert decision.intent == expected_intent
    assert decision.tool_name == expected_tool
