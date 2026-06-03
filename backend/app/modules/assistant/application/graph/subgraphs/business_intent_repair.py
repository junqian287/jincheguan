from __future__ import annotations

import re
from typing import Any

from app.modules.assistant.application.main_agent_service import (
    NO_TOOL_INTENTS,
    MainAgentDecision,
    _extract_business_order_no,
    _extract_contextual_stock_out_quantity,
    _extract_contextual_unit_price,
    _format_forced_risk_boundary_reply,
    _format_forced_unsupported_boundary_reply,
    _infer_counterparty_role_from_message,
    _looks_like_contextual_purchase_order_mark_inbound_reference,
    _looks_like_contextual_vehicle_reference,
    _message_asks_counterparty_identity,
)


def repair_obvious_business_decision(*, decision: MainAgentDecision, message: str) -> MainAgentDecision:
    if decision.intent not in NO_TOOL_INTENTS:
        return decision
    if not (message or "").strip():
        return decision
    if _format_forced_risk_boundary_reply(message) or _format_forced_unsupported_boundary_reply(message):
        return decision

    for builder in (
        _repair_purchase_order_arrival_decision,
        _repair_finance_decision,
        _repair_product_lookup_decision,
        _repair_sales_detail_decision,
        _repair_stock_out_decision,
        _repair_inventory_decision,
        _repair_counterparty_decision,
    ):
        repaired = builder(message=message, model=decision.model)
        if repaired is not None:
            return repaired
    return decision


def _repair_purchase_order_arrival_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    if not _looks_like_contextual_purchase_order_mark_inbound_reference(message):
        return None
    return MainAgentDecision(
        intent="purchase_order_mark_inbound",
        summary="已修正为采购单到货标记意图。",
        model=model,
        tool_name="purchase_order_mark_inbound",
        arguments={"order_no": _extract_business_order_no(message), "query": _extract_purchase_arrival_query(message)},
    )


def _repair_finance_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized or "尾款" not in normalized:
        return None

    counterparty_name = _extract_name_before_marker(normalized, "尾款")
    if any(token in normalized for token in ("还差", "还剩", "剩多少", "差多少", "多少")):
        return MainAgentDecision(
            intent="receivable_payable_query",
            summary="已修正为客户尾款查询意图。",
            model=model,
            tool_name="receivable_payable_lookup",
            arguments={"entry_type": "收入", "counterparty_name": counterparty_name},
        )

    if any(token in normalized for token in ("收了", "收齐", "结清", "结了", "付了", "给了")):
        return MainAgentDecision(
            intent="financial_record_pay",
            summary="已修正为客户尾款收款登记意图。",
            model=model,
            tool_name="financial_record_pay",
            arguments={
                "entry_type": "收入",
                "query": counterparty_name,
                "counterparty_name": counterparty_name,
                "payment_method": _extract_payment_method(message),
                "pay_full": True,
            },
        )
    return None


def _repair_product_lookup_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if not any(token in normalized for token in ("多少钱", "什么价", "啥价", "价格", "售价", "报价", "卖多少钱")):
        return None
    if not any(token in normalized for token in ("车", "车型", "商品", "电池", "配件")):
        return None

    query = _extract_product_lookup_repair_query(message)
    return MainAgentDecision(
        intent="product_query",
        summary="已修正为商品资料价格查询意图。",
        model=model,
        tool_name="product_info_lookup",
        arguments={"query": query, "product_type": "全部", "include_cost": False},
    )


def _repair_sales_detail_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if not any(token in normalized for token in ("卖过什么车", "买过什么车", "买了什么车", "卖给过什么车", "销售记录")):
        return None

    query = _extract_sales_detail_repair_query(message)
    return MainAgentDecision(
        intent="sales_detail_query",
        summary="已修正为客户销售明细查询意图。",
        model=model,
        tool_name="sales_detail_lookup",
        arguments={
            "period": "this_month",
            "document_type": "销售出库",
            "mode": "detail",
            "status": None,
            "outbound_type": "全部",
            "query": query,
        },
    )


def _repair_stock_out_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if not any(token in normalized for token in ("开单", "开一单", "卖给", "批发给", "给客户出车", "给经销商出车")):
        return None
    if any(token in normalized for token in ("退货", "换货", "不要这辆车", "不要这台车")):
        return None

    customer_name = _extract_stock_out_customer_name(message)
    item = _extract_stock_out_item(message, customer_name=customer_name)
    return MainAgentDecision(
        intent="stock_out_draft",
        summary="已修正为销售出库草稿意图。",
        model=model,
        tool_name="stock_out_draft_create",
        arguments={
            "outbound_type": "批发" if any(token in normalized for token in ("批发", "经销商")) else "零售",
            "customer_name": customer_name,
            "items": [item] if item else [],
        },
    )


def _repair_inventory_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None

    loose_lookup_terms = ("帮我查辆车", "查辆车", "查个车", "找辆车", "看辆车", "查台车", "找台车")
    if any(token in normalized for token in loose_lookup_terms):
        return MainAgentDecision(
            intent="inventory_query",
            summary="已修正为车辆库存查询意图。",
            model=model,
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": None},
        )

    availability_terms = ("有货", "还有货", "还有没有", "有现车", "有没有", "库存多少", "有几台", "多少辆")
    if _looks_like_contextual_vehicle_reference(message) and (
        any(token in normalized for token in availability_terms)
        or ("有" in normalized and _extract_common_color(message) is not None)
    ):
        return MainAgentDecision(
            intent="inventory_query",
            summary="已修正为上下文车辆库存查询意图。",
            model=model,
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": None},
        )

    if not any(token in normalized for token in availability_terms):
        return None
    query = _extract_inventory_repair_query(message)
    if not query:
        return None
    return MainAgentDecision(
        intent="inventory_query",
        summary="已修正为车辆库存查询意图。",
        model=model,
        tool_name="vehicle_inventory_lookup",
        arguments={"scope": "filtered", "query": query},
    )


def _repair_counterparty_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    query = _extract_counterparty_repair_query(message)
    if not query:
        return None
    return MainAgentDecision(
        intent="counterparty_query",
        summary="已修正为往来对象查询意图。",
        model=model,
        tool_name="counterparty_lookup",
        arguments={
            "query": query,
            "role": _infer_counterparty_role_from_message(message) or "全部",
            "include_identity": _message_asks_counterparty_identity(message),
        },
    )


def _extract_purchase_arrival_query(message: str) -> str | None:
    order_no = _extract_business_order_no(message)
    if order_no:
        return None
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in ("采购单", "采购下单", "订的车", "订货", "厂家", "这批货", "到货了", "到了", "送来了", "收到了", "把"):
        normalized = normalized.replace(token, "")
    return normalized if len(normalized) > 1 else None


def _extract_name_before_marker(normalized_message: str, marker: str) -> str | None:
    pattern = rf"([\u4e00-\u9fffA-Za-z0-9_\-]{{2,30}}){re.escape(marker)}"
    match = re.search(pattern, normalized_message)
    if not match:
        return None
    value = _strip_repair_query_noise(match.group(1))
    return value or None


def _extract_payment_method(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    for token in ("微信", "支付宝", "现金", "银行卡", "转账", "对公转账"):
        if token in normalized:
            return token
    return None


def _extract_stock_out_customer_name(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    patterns = (
        r"批发给(?P<name>.+?)(?:[一二两三四五六七八九十\d]+[辆台]|卖|出|开)",
        r"帮(?P<name>.+?)(?:开一单|开单)",
        r"给(?P<name>.+?)(?:开一单|开单|出车)",
        r"卖给(?P<name>.+?)(?:[一二两三四五六七八九十\d]+[辆台]|一辆|一台|这辆|那辆|这台|那台)",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            name = _strip_repair_query_noise(match.group("name"))
            return name or None
    return None


def _extract_stock_out_item(message: str, *, customer_name: str | None) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    quantity = _extract_contextual_stock_out_quantity(message) or 1
    color = _extract_common_color(message)
    product_query = normalized
    for token in (
        "帮我",
        "帮",
        "帮忙",
        "批发",
        "零售",
        "开一单",
        "开单",
        "卖给",
        "批发给",
        "给",
        "出车",
        "那辆车",
        "这辆车",
        "那台车",
        "这台车",
        "那款车",
        "这款车",
    ):
        product_query = product_query.replace(token, "")
    if customer_name:
        product_query = product_query.replace(customer_name, "")
    if color:
        product_query = product_query.replace(color, "")
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:售价|价格|单价|卖价)(?:是|为|按|到|成|:|：)?\d{2,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = _strip_repair_query_noise(product_query)
    item: dict[str, Any] = {"product_query": product_query or None, "color": color, "quantity": quantity}
    unit_price = _extract_contextual_unit_price(message)
    if unit_price is not None:
        item["unit_price"] = unit_price
    return item


def _extract_product_lookup_repair_query(message: str) -> str | None:
    query = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in (
        "帮我",
        "帮忙",
        "查一下",
        "查下",
        "查",
        "看一下",
        "看下",
        "看看",
        "这车多少钱",
        "这款车多少钱",
        "这个车多少钱",
        "多少钱",
        "什么价",
        "啥价",
        "价格",
        "售价",
        "报价",
        "卖多少钱",
        "这车",
        "这款车",
        "这个车",
        "吗",
    ):
        query = query.replace(token, "")
    return _strip_repair_query_noise(query) or None


def _extract_sales_detail_repair_query(message: str) -> str | None:
    query = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in (
        "给",
        "帮我",
        "帮忙",
        "查一下",
        "查下",
        "查",
        "看一下",
        "看下",
        "看看",
        "卖过什么车",
        "买过什么车",
        "买了什么车",
        "卖给过什么车",
        "销售记录",
        "的",
    ):
        query = query.replace(token, "")
    return _strip_repair_query_noise(query) or None


def _extract_inventory_repair_query(message: str) -> str | None:
    query = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in (
        "帮我",
        "帮忙",
        "查一下",
        "查下",
        "查看",
        "查",
        "看一下",
        "看下",
        "看看",
        "库存",
        "有货吗",
        "还有货吗",
        "还有没有",
        "有没有",
        "有现车吗",
        "有现车",
        "库存多少",
        "多少辆",
        "有几台",
        "吗",
    ):
        query = query.replace(token, "")
    return _strip_repair_query_noise(query) or None


def _extract_counterparty_repair_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized:
        return None
    patterns = (
        r"^(?:帮我)?(?:查一下|查下|查|找一下|找下|找)(?P<query>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30})$",
        r"^(?P<query>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30})(?:是谁|是什么人|是哪位|资料|电话多少|联系方式)$",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if not match:
            continue
        query = _strip_repair_query_noise(match.group("query"))
        if _looks_like_counterparty_repair_candidate(query):
            return query
    return None


def _looks_like_counterparty_repair_candidate(query: str | None) -> bool:
    if not query:
        return False
    if query in {"你", "我", "他", "她", "它", "这个人", "那个人"}:
        return False
    if any(token in query for token in ("客户", "供应商", "经销商", "检测人", "检测场", "车行", "商行", "公司")):
        return True
    if re.fullmatch(r"[\u4e00-\u9fff]{2,4}", query):
        common_surnames = (
            "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
            "谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐"
            "费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟"
            "平黄和穆萧尹姚邵汪祁毛禹狄米贝明臧计伏成戴宋庞熊纪舒屈项祝"
            "董梁杜阮蓝闵席季麻强贾路娄江童颜郭梅盛林钟徐邱骆高夏蔡田胡"
            "凌霍虞万支柯昝管卢莫经房裘缪干解应宗丁宣邓郁单杭洪包诸左石"
            "崔吉龚程邢裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫"
            "乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘斜厉戎祖"
            "武符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺"
            "屠蒙池乔阳胥能苍双闻莘党翟谭贡劳姬申扶堵冉宰郦雍郤璩桑桂濮"
            "牛寿通边扈燕冀浦尚农温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易"
            "慎戈廖庾终暨居衡步都耿满弘匡国文寇广禄阙东欧殳沃利蔚越夔隆"
            "师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查"
            "后荆红游竺权逯盖益桓公"
        )
        return query[0] in common_surnames
    return False


def _extract_common_color(message: str) -> str | None:
    colors = _extract_common_colors(message)
    return colors[0] if colors else None


def _extract_common_colors(message: str) -> list[str]:
    normalized = re.sub(r"\s+", "", message or "")
    colors: list[str] = []
    for color in (
        "银白",
        "红色",
        "黑色",
        "白色",
        "蓝色",
        "绿色",
        "灰色",
        "黄色",
        "金色",
        "橙色",
        "紫色",
        "粉色",
        "红",
        "黑",
        "白",
        "蓝",
        "绿",
        "灰",
        "黄",
    ):
        if color in normalized:
            if len(color) == 1 and any(len(item) > 1 and color in item for item in colors):
                continue
            colors.append(color)
    return colors


def _strip_repair_query_noise(value: str | None) -> str:
    text = re.sub(r"[\s，,。.!！?？]", "", value or "")
    for token in ("请", "帮我", "帮忙", "一下", "这个", "那个", "这位", "那位", "把"):
        text = text.replace(token, "")
    return text.strip()
