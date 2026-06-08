from __future__ import annotations

from dataclasses import dataclass

from app.modules.assistant.application.router.route_types import AssistantModuleRoute


@dataclass(frozen=True)
class ModelRouteDecision:
    module: str
    intent_family: str
    candidate_tool: str | None
    confidence: float | None
    reason: str


def model_route_to_module_route(decision: ModelRouteDecision) -> AssistantModuleRoute:
    modules = () if decision.module in {"general_chat", "boundary", "unknown"} else (decision.module,)
    return AssistantModuleRoute(
        primary=decision.module,
        modules=modules,
        reason=decision.reason,
    )
