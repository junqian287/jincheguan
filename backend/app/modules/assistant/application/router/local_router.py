from __future__ import annotations

import re

from app.modules.assistant.application.router.route_types import MainAgentDecision


def format_local_fast_path_reply(message: str) -> str | None:
    normalized = _normalize_local_fast_path_message(message)
    if not normalized:
        return None
    if normalized in {"你好", "您好", "在吗"}:
        return "你好，我是金车管 AI 助手，可以帮你查库存、处理入库出库草稿、看财务和单据。"
    if normalized in {"谢谢", "感谢", "辛苦了"}:
        return "不客气。需要查库存、单据或继续处理业务时直接告诉我。"
    if normalized == "你是谁":
        return "我是金车管 AI 助手，主要协助电动车门店处理商品、库存、采购、销售、财务、客户和后台管理相关事务。"
    if re.fullmatch(r"(hi|hello|hey|哈喽|嗨|你好呀|您好呀|在不在|有人吗)+", normalized, flags=re.IGNORECASE):
        return "你好，我是金车管 AI 助手，可以直接告诉我要查什么或处理哪张业务单。"
    if re.fullmatch(r"(谢谢你?|感谢你?|辛苦啦|辛苦你了|多谢)+", normalized):
        return "不客气。"
    if re.fullmatch(r"(你是谁|你是干嘛的|你是哪位|你是什么助手)", normalized):
        return "我是金车管 AI 助手，专注协助电动车门店经营系统内的查询、草稿和确认流程。"
    return None


def build_image_stock_in_decision(*, message: str, has_images: bool) -> MainAgentDecision | None:
    if not has_images or not looks_like_image_stock_in_request(message):
        return None
    return MainAgentDecision(
        intent="stock_in",
        summary="上传图片并明确要求入库，本地直达拍照入库工具。",
        model=None,
        tool_name="stock_in_auto",
        arguments={"mode": "auto_stock_in"},
    )


def looks_like_image_stock_in_request(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return False
    if re.search(r"(查|查询|查看|库存|在库|有没有|还有没有|多少|几台)", normalized) and "入库" not in normalized:
        return False
    return normalized in {"入库", "到货", "收货"} or normalized.startswith(("入库", "到货", "收货"))


def looks_like_greeting_or_smalltalk(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    return normalized in {
        "你好",
        "您好",
        "在吗",
        "谢谢",
        "感谢",
        "辛苦了",
        "你是谁",
    }


def _normalize_local_fast_path_message(message: str) -> str:
    text = (message or "").strip()
    text = re.sub(r"[\s，,。.!！?？~～]+", "", text)
    return text
