from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.schemas.vehicle import PresignedUrlResponse, UploadedFileResponse
from app.services.storage_service import storage_service

router = APIRouter(prefix="/upload", tags=["upload"])


@router.post("/presigned-url", response_model=PresignedUrlResponse)
async def get_presigned_url(
    filename: str = Query(..., description="原始文件名，用于提取扩展名"),
    content_type: str = Query("image/jpeg", description="文件 MIME 类型"),
) -> PresignedUrlResponse:
    result = storage_service.generate_presigned_upload(filename, content_type)
    return PresignedUrlResponse(**result)


@router.post("/image", response_model=UploadedFileResponse)
async def upload_image(
    file: UploadFile = File(..., description="要上传的图片文件"),
) -> UploadedFileResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="仅支持图片文件上传")

    result = storage_service.upload_bytes(
        data=await file.read(),
        filename=file.filename,
        content_type=file.content_type or "application/octet-stream",
    )
    return UploadedFileResponse(**result)
