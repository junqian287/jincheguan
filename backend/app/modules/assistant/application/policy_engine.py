from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.modules.identity.domain.user import User
from app.shared.security.permissions import PermissionCode, has_permission


AssistantRiskLevel = Literal["L0", "L1", "L2", "L3", "L4", "L5"]


@dataclass(frozen=True)
class AssistantPolicyDecision:
    allowed: bool
    reason: str | None = None
    requires_confirmation: bool = False


@dataclass(frozen=True)
class AssistantToolPolicy:
    required_permissions: tuple[PermissionCode, ...] = ()
    any_permissions: tuple[PermissionCode, ...] = ()
    requires_platform_admin: bool = False
    risk_level: AssistantRiskLevel = "L1"
    write: bool = False
    requires_confirmation: bool = False


class AssistantPolicyEngine:
    def evaluate(self, *, current_user: User, policy: AssistantToolPolicy) -> AssistantPolicyDecision:
        if policy.requires_platform_admin and not current_user.is_platform_admin:
            return AssistantPolicyDecision(
                allowed=False,
                reason="只有平台管理员可以使用这个 AI 工具。",
            )

        missing_permissions = [
            permission
            for permission in policy.required_permissions
            if not has_permission(current_user.permissions, permission)
        ]
        if missing_permissions:
            return AssistantPolicyDecision(
                allowed=False,
                reason=f"当前账号没有权限使用这个 AI 工具，需要权限：{', '.join(missing_permissions)}。",
            )
        if policy.any_permissions and not any(
            has_permission(current_user.permissions, permission)
            for permission in policy.any_permissions
        ):
            return AssistantPolicyDecision(
                allowed=False,
                reason=f"当前账号没有权限使用这个 AI 工具，需要其中任一权限：{', '.join(policy.any_permissions)}。",
            )

        if policy.risk_level in {"L4", "L5"} and policy.requires_confirmation:
            return AssistantPolicyDecision(
                allowed=False,
                reason="这个操作需要人工确认后才能执行。",
                requires_confirmation=True,
            )

        return AssistantPolicyDecision(allowed=True)
