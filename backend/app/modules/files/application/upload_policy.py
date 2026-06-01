from __future__ import annotations

from typing import Literal

from app.shared.config.settings import settings
from app.shared.security.permissions import PermissionCode

UploadPurpose = Literal[
    "vehicle_image",
    "profile_avatar",
    "financial_attachment",
    "counterparty_attachment",
]

ATTACHMENT_ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/csv",
    "image/jpeg",
    "image/png",
    "image/webp",
}
IMAGE_ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


def resolve_upload_policy(purpose: UploadPurpose) -> tuple[str, set[str], int]:
    if purpose == "vehicle_image":
        return ("vehicle-images", IMAGE_ALLOWED_CONTENT_TYPES, settings.UPLOAD_IMAGE_MAX_BYTES)
    if purpose == "profile_avatar":
        return ("profile-avatars", IMAGE_ALLOWED_CONTENT_TYPES, settings.UPLOAD_IMAGE_MAX_BYTES)
    if purpose == "financial_attachment":
        return (
            "financial-attachments",
            ATTACHMENT_ALLOWED_CONTENT_TYPES,
            settings.UPLOAD_ATTACHMENT_MAX_BYTES,
        )
    if purpose == "counterparty_attachment":
        return (
            "counterparty-attachments",
            ATTACHMENT_ALLOWED_CONTENT_TYPES,
            settings.UPLOAD_ATTACHMENT_MAX_BYTES,
        )
    raise ValueError("不支持的上传类型")


def required_permission_for_purpose(purpose: UploadPurpose) -> PermissionCode | None:
    if purpose == "vehicle_image":
        return "inventory.manage"
    if purpose == "profile_avatar":
        return None
    if purpose == "financial_attachment":
        return "finance.manage"
    if purpose == "counterparty_attachment":
        return "counterparties.manage"
    raise ValueError("不支持的上传类型")
