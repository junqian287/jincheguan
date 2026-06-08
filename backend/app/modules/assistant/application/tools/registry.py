from __future__ import annotations

from typing import Any


def export_tool_registry_metadata(tool_schemas: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Return compact registry facts that are stable enough for docs, evals, and prompts."""

    result: list[dict[str, Any]] = []
    for name, schema in sorted(tool_schemas.items()):
        policy = schema.get("policy") if isinstance(schema.get("policy"), dict) else {}
        result.append(
            {
                "tool_name": name,
                "module": schema.get("module"),
                "intent": schema.get("intent"),
                "read_write": schema.get("read_write"),
                "risk_level": schema.get("risk_level"),
                "requires_confirmation": schema.get("requires_confirmation"),
                "required_fields": list(schema.get("required_fields") or []),
                "askable_fields": list(schema.get("askable_fields") or []),
                "input_schema": schema.get("input_schema_name"),
                "output_schema": schema.get("output_schema_name"),
                "default_arguments": dict(schema.get("default_arguments") or {}),
                "normalizer": schema.get("normalizer"),
                "service_handler": schema.get("service_method"),
                "ai_auto_execute": schema.get("ai_auto_execute"),
                "tenant_scope_required": schema.get("tenant_scope_required"),
                "audit_resource_type": schema.get("audit_resource_type"),
                "permission_required": list(policy.get("required_permissions") or []),
            }
        )
    return result
