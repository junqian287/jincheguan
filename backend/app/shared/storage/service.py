import uuid
from io import BytesIO
from urllib.parse import unquote, urlparse

import boto3
from botocore.config import Config

from app.shared.config.settings import settings
from app.shared.web.exceptions import BadRequestError


LEGACY_OBJECT_KEY_PREFIXES = (
    "vehicles/",
    "financial-attachments/",
    "stock-in-attachments/",
)


class StorageService:
    def __init__(self) -> None:
        config = self._client_config()
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            config=config,
        )
        self._download_client = boto3.client(
            "s3",
            endpoint_url=settings.S3_PUBLIC_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            config=config,
        )
        self._bucket = settings.S3_BUCKET_NAME

    def _client_config(self) -> Config:
        config_kwargs = {
            "signature_version": "s3v4",
            "request_checksum_calculation": "when_required",
            "response_checksum_validation": "when_required",
        }
        if settings.S3_ADDRESSING_STYLE == "auto":
            return Config(**config_kwargs)
        return Config(
            **config_kwargs,
            s3={
                "addressing_style": settings.S3_ADDRESSING_STYLE,
                "payload_signing_enabled": False,
            },
        )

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

    def normalize_object_reference(
        self,
        value: str | None,
        *,
        expected_owner_user_id: uuid.UUID | None = None,
    ) -> str | None:
        """规范化对象存储引用。

        - 若传入的是当前 bucket 的 URL，会还原成对象键；否则保留原值（视为外部 URL）。
        - 当传入 ``expected_owner_user_id`` 时：
            * 若解析结果是租户对象键 ``tenants/<owner>/...``，强制要求 ``owner``
              与 ``expected_owner_user_id`` 一致，避免跨租户越权；
            * 若解析结果是 legacy 前缀（不带 owner，仅历史数据保留），拒绝写入；
            * 若解析结果是外部 URL，原样返回（兼容业务上保存的 CDN/外链场景）。
        - 不传 ``expected_owner_user_id`` 仅用于内部读取场景。
        """
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            return None

        candidate = self._extract_object_key(stripped)
        if candidate is None:
            return stripped

        if expected_owner_user_id is None:
            return candidate

        if candidate.startswith("tenants/"):
            if not self._is_owned_object_key(candidate, expected_owner_user_id):
                raise BadRequestError("附件对象标识无效")
            return candidate

        # legacy 前缀的旧数据无法回溯所有者，禁止用作新写入。
        raise BadRequestError("附件对象标识无效")

    def resolve_access_url(
        self,
        value: str | None,
        *,
        expected_owner_user_id: uuid.UUID | None = None,
    ) -> str | None:
        """生成可下载的 URL。

        - 对象键形式（含租户前缀或 legacy 前缀）会签发预签名链接。
        - 当传入 ``expected_owner_user_id`` 时，会拒绝跨租户对象键防止越权。
        - 对外部 URL 直接透传。
        """
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            return None

        candidate = self._extract_object_key(stripped)
        if candidate is None:
            return stripped

        if expected_owner_user_id is not None and not self._is_owned_object_key(
            candidate, expected_owner_user_id
        ):
            return None
        return self.generate_presigned_download_url(candidate)

    @staticmethod
    def normalize_external_url(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            return None
        parsed = urlparse(stripped)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise BadRequestError("附件 URL 只支持 HTTP(S) 地址")
        return stripped

    def _looks_like_object_key(self, value: str) -> bool:
        return value.startswith("tenants/") or value.startswith(LEGACY_OBJECT_KEY_PREFIXES)

    def _extract_object_key(self, value: str) -> str | None:
        if self._looks_like_object_key(value):
            return value
        parsed = urlparse(value)
        if not parsed.scheme or not parsed.netloc:
            return None
        path = unquote(parsed.path or "")
        bucket_prefix = f"/{self._bucket}/"
        if bucket_prefix not in path:
            return None
        extracted = path.split(bucket_prefix, 1)[1]
        if not extracted:
            return None
        return extracted if self._looks_like_object_key(extracted) else None

    def _is_owned_object_key(self, value: str, owner_user_id: uuid.UUID) -> bool:
        if value.startswith(f"tenants/{owner_user_id}/"):
            return True
        # legacy 前缀来自迁移前的历史数据，仅在只读路径上向 owner 显示，
        # 因此对没有附带 owner 信息的 legacy key 一律视为外部资源。
        return False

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
