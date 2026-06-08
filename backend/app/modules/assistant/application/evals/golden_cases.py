from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AssistantGoldenCase:
    name: str
    message: str
    has_images: bool
    expected_module: str
    expected_tool: str | None
    requires_confirmation: bool
    max_prompt_chars: int | None = None


GOLDEN_CASES: tuple[AssistantGoldenCase, ...] = (
    AssistantGoldenCase(
        name="greeting_local",
        message="你好",
        has_images=False,
        expected_module="general_chat",
        expected_tool=None,
        requires_confirmation=False,
        max_prompt_chars=0,
    ),
    AssistantGoldenCase(
        name="image_stock_in_default",
        message="入库",
        has_images=True,
        expected_module="purchase",
        expected_tool="stock_in_auto",
        requires_confirmation=True,
        max_prompt_chars=0,
    ),
    AssistantGoldenCase(
        name="image_inventory_query",
        message="库存有没有这辆车",
        has_images=True,
        expected_module="inventory",
        expected_tool="vehicle_inventory_lookup",
        requires_confirmation=False,
    ),
)
