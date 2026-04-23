import uuid
from io import BytesIO
from urllib.parse import unquote, urlparse

import boto3
from botocore.config import Config

from app.shared.config.settings import settings


LEGACY_OBJECT_KEY_PREFIXES = (
    "vehicles/",
    "financial-attachments/",
    "stock-in-attachments/",
)


class StorageService:
    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            config=Config(signature_version="s3v4"),
        )
        self._download_client = boto3.client(
            "s3",
            endpoint_url=settings.S3_PUBLIC_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            config=Config(signature_version="s3v4"),
        )
        self._bucket = settings.S3_BUCKET_NAME

    def ensure_bucket(self) -> None:
        """启动时确保 bucket 存在（幂等）。"""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except Exception:
            self._client.create_bucket(Bucket=self._bucket)

    def build_object_key(self, *, owner_user_id: uuid.UUID, category: str, filename: str) -> str:
        ext = filename.rsplit(".", 1)[-1] if "." in filename else "bin"
        return f"tenants/{owner_user_id}/{category}/{uuid.uuid4()}.{ext.lower()}"

    def generate_presigned_download_url(self, object_key: str) -> str:
        return self._download_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": object_key,
            },
            ExpiresIn=settings.S3_PRESIGNED_DOWNLOAD_EXPIRY,
        )

    def normalize_object_reference(self, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            return None
        if self._looks_like_object_key(stripped):
            return stripped

        parsed = urlparse(stripped)
        if not parsed.scheme or not parsed.netloc:
            return stripped

        path = unquote(parsed.path or "")
        bucket_prefix = f"/{self._bucket}/"
        if bucket_prefix in path:
            candidate = path.split(bucket_prefix, 1)[1]
            return candidate or stripped
        return stripped

    def resolve_access_url(self, value: str | None) -> str | None:
        normalized = self.normalize_object_reference(value)
        if normalized is None:
            return None
        if self._looks_like_object_key(normalized):
            return self.generate_presigned_download_url(normalized)
        return normalized

    def _looks_like_object_key(self, value: str) -> bool:
        return value.startswith("tenants/") or value.startswith(LEGACY_OBJECT_KEY_PREFIXES)

    def upload_bytes(
        self,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        *,
        owner_user_id: uuid.UUID,
        category: str,
    ) -> dict[str, str]:
        """由后端代理上传文件到对象存储，并返回短期访问地址。"""
        object_key = self.build_object_key(
            owner_user_id=owner_user_id,
            category=category,
            filename=filename,
        )

        self._client.upload_fileobj(
            Fileobj=BytesIO(data),
            Bucket=self._bucket,
            Key=object_key,
            ExtraArgs={"ContentType": content_type},
        )

        return {
            "object_key": object_key,
            "access_url": self.generate_presigned_download_url(object_key),
        }


storage_service = StorageService()
