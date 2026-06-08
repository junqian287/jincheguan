from __future__ import annotations

from typing import Any


FIXED_TOOL_ARGUMENTS: dict[str, dict[str, Any]] = {
    "stock_in_auto": {"mode": "auto_stock_in"},
}


def normalize_tool_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    fixed_arguments = FIXED_TOOL_ARGUMENTS.get(tool_name)
    if fixed_arguments is not None:
        return dict(fixed_arguments)
    return dict(arguments)
