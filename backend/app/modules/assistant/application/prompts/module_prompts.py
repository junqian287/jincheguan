from __future__ import annotations

from app.modules.assistant.application.router.route_types import (
    ASSISTANT_MODULE_DESCRIPTIONS,
    AssistantModuleRoute,
)


def format_module_route_prompt(route: AssistantModuleRoute) -> str:
    if route.modules:
        lines = [
            "第一层轻量意图路由：",
            f"- primary: {route.primary}",
            f"- reason: {route.reason}",
            "- 本次只加载这些模块：",
        ]
        lines.extend(
            f"- {module}: {ASSISTANT_MODULE_DESCRIPTIONS[module]}"
            for module in route.modules
            if module in ASSISTANT_MODULE_DESCRIPTIONS
        )
        return "\n".join(lines)
    return "\n".join(
        [
            "第一层轻量意图路由：",
            f"- primary: {route.primary}",
            f"- reason: {route.reason}",
            "- 未加载具体模块工具。",
        ]
    )
