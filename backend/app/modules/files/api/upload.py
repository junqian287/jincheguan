from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.modules.files.contracts.upload import UploadedFileResponse
from app.modules.identity.application.auth_service import CurrentUserDep
from app.shared.config.settings import settings
from app.shared.security.permissions import PermissionCode, has_permission
from app.shared.storage.service import storage_service
from app.shared.web.exceptions import BadRequestError

router = APIRouter(prefix="/upload", tags=["upload"])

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


def _resolve_upload_policy(purpose: UploadPurpose) -> tuple[str, set[str], int]:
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
    raise HTTPException(status_code=400, detail="不支持的上传类型")


def _required_permission_for_purpose(purpose: UploadPurpose) -> PermissionCode | None:
    if purpose == "vehicle_image":
        return "inventory.manage"
    if purpose == "profile_avatar":
        return None
    if purpose == "financial_attachment":
        return "finance.manage"
    if purpose == "counterparty_attachment":
        return "counterparties.manage"
    raise HTTPException(status_code=400, detail="不支持的上传类型")


def _ensure_upload_permission(*, current_user: CurrentUserDep, purpose: UploadPurpose) -> None:
    required_permission = _required_permission_for_purpose(purpose)
    if required_permission is None:
        return
    if not has_permission(current_user.permissions, required_permission):
        raise BadRequestError("当前账号没有权限执行该操作")


def _validate_upload_metadata(
    *,
    filename: str | None,
    content_type: str | None,
    purpose: UploadPurpose,
) -> tuple[str, str, int, str]:
    normalized_filename = (filename or "").strip()
    if not normalized_filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    normalized_content_type = (content_type or "").strip().lower()
    category, allowed_content_types, max_bytes = _resolve_upload_policy(purpose)
    if normalized_content_type not in allowed_content_types:
        raise HTTPException(status_code=400, detail="文件类型不支持")
    return normalized_filename, normalized_content_type, max_bytes, category


async def _read_limited_file(file: UploadFile, *, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"文件大小不能超过 {max_bytes // 1024 // 1024}MB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def _upload_file(
    *,
    file: UploadFile,
    current_user: CurrentUserDep,
    purpose: UploadPurpose,
) -> UploadedFileResponse:
    _ensure_upload_permission(current_user=current_user, purpose=purpose)
    filename, content_type, max_bytes, category = _validate_upload_metadata(
        filename=file.filename,
        content_type=file.content_type,
        purpose=purpose,
    )
    data = await _read_limited_file(file, max_bytes=max_bytes)
    result = storage_service.upload_bytes(
        data=data,
        filename=filename,
        content_type=content_type,
        owner_user_id=current_user.scope_owner_user_id,
        category=category,
    )
    return UploadedFileResponse(**result)


@router.post("/image", response_model=UploadedFileResponse)
async def upload_image(
    current_user: CurrentUserDep,
    file: UploadFile = File(..., description="要上传的图片文件"),
) -> UploadedFileResponse:
    return await _upload_file(
        file=file,
        current_user=current_user,
        purpose="vehicle_image",
    )


@router.post("/file", response_model=UploadedFileResponse)
async def upload_attachment(
    current_user: CurrentUserDep,
    purpose: UploadPurpose = Form(..., description="上传用途"),
    file: UploadFile = File(..., description="要上传的附件"),
) -> UploadedFileResponse:
    return await _upload_file(
        file=file,
        current_user=current_user,
        purpose=purpose,
    )
