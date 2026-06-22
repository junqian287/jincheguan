import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.memory_service import AssistantMemoryService
from app.modules.assistant.application.security import (
    protect_task_context_payload,
    redact_sensitive_data,
    redact_sensitive_text,
    reveal_task_context_payload,
)
from app.modules.assistant.domain.memory import AssistantTaskContext
from app.modules.identity.domain.user import User


DEFAULT_ADMIN_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")


def test_redact_sensitive_text_masks_embedded_phone_and_id_card() -> None:
    text = "新增客户张三，身份证号11010119900101567X，电话13900001111"

    redacted = redact_sensitive_text(text)

    assert "11010119900101567X" not in redacted
    assert "13900001111" not in redacted
    assert "1101**********567X" in redacted
    assert "139****1111" in redacted


def test_redact_sensitive_data_masks_embedded_pii_inside_nested_payload() -> None:
    payload = {
        "message": "手机号13900001111，身份证号11010119900101567X",
        "items": [{"remark": "客户手机号13900002222"}],
    }

    redacted = redact_sensitive_data(payload)

    assert "13900001111" not in redacted["message"]
    assert "11010119900101567X" not in redacted["message"]
    assert "13900002222" not in redacted["items"][0]["remark"]
    assert "139****1111" in redacted["message"]
    assert "1101**********567X" in redacted["message"]
    assert "139****2222" in redacted["items"][0]["remark"]


def test_task_context_payload_encrypts_sensitive_arguments_and_redacts_free_text() -> None:
    payload = {
        "arguments": {
            "name": "张三客户",
            "phone": "13900001111",
            "id_card_number": "11010119900101567X",
        },
        "message": "新增客户张三，身份证号11010119900101567X，电话13900001111",
        "confirmation_message": "确认新增张三，手机号13900001111",
    }

    protected = protect_task_context_payload(payload)

    assert "13900001111" not in str(protected)
    assert "11010119900101567X" not in str(protected)
    assert protected["arguments"]["phone"].startswith("cse1$")
    assert protected["arguments"]["id_card_number"].startswith("cse1$")
    assert "139****1111" in protected["message"]
    assert "1101**********567X" in protected["message"]

    revealed = reveal_task_context_payload(protected)

    assert revealed["arguments"]["phone"] == "13900001111"
    assert revealed["arguments"]["id_card_number"] == "11010119900101567X"
    assert "13900001111" not in revealed["message"]
    assert "11010119900101567X" not in revealed["message"]


@pytest.mark.asyncio
async def test_memory_service_stores_task_context_without_raw_pii(db_session: AsyncSession) -> None:
    user = await db_session.get(User, DEFAULT_ADMIN_ID)
    assert user is not None
    service = AssistantMemoryService(db_session, user)

    await service.save_task_context(
        conversation_id="pii-context-test",
        task_type="counterparty_update",
        status="waiting_for_confirmation",
        payload={
            "tool_name": "counterparty_update",
            "arguments": {
                "name": "张三客户",
                "phone": "13900001111",
                "id_card_number": "11010119900101567X",
            },
            "message": "把张三客户身份证号补成11010119900101567X，电话13900001111",
        },
    )
    await db_session.flush()

    result = await db_session.execute(
        select(AssistantTaskContext).where(
            AssistantTaskContext.conversation_id == "pii-context-test"
        )
    )
    stored = result.scalar_one()
    assert "13900001111" not in str(stored.payload)
    assert "11010119900101567X" not in str(stored.payload)
    assert stored.payload["arguments"]["phone"].startswith("cse1$")
    assert stored.payload["arguments"]["id_card_number"].startswith("cse1$")

    loaded = await service.load_task_context("pii-context-test")
    assert loaded is not None
    assert loaded.payload["arguments"]["phone"] == "13900001111"
    assert loaded.payload["arguments"]["id_card_number"] == "11010119900101567X"
    assert "13900001111" not in loaded.payload["message"]
    assert "11010119900101567X" not in loaded.payload["message"]
