import uuid
from io import BytesIO

import boto3
from botocore.config import Config

from app.core.config import settings


class StorageService:
    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            config=Config(signature_version="s3v4"),
        )
        self._public_client = boto3.client(
            "s3",
            endpoint_url=settings.S3_PUBLIC_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            config=Config(signature_version="s3v4"),
        )
        self._bucket = settings.S3_BUCKET_NAME

    def ensure_bucket(self) -> None:
        """启动时确保 bucket 存在且设置公开读取策略（幂等）"""
        import json

        # 如果 bucket 不存在则创建
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except Exception:
            self._client.create_bucket(Bucket=self._bucket)

        # 设置公开读取策略（允许任何人 GET 对象）
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{self._bucket}/*"],
                }
            ],
        }
        self._client.put_bucket_policy(
            Bucket=self._bucket,
            Policy=json.dumps(policy),
        )

    def generate_presigned_upload(
        self, filename: str, content_type: str = "image/jpeg"
    ) -> dict[str, str]:
        """生成 Presigned URL 供前端直传图片"""
        ext = filename.rsplit(".", 1)[-1] if "." in filename else "jpg"
        object_key = f"vehicles/{uuid.uuid4()}.{ext}"

        upload_url = self._public_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._bucket,
                "Key": object_key,
                "ContentType": content_type,
            },
            ExpiresIn=settings.S3_PRESIGNED_EXPIRY,
        )

        public_url = f"{settings.S3_PUBLIC_ENDPOINT_URL}/{self._bucket}/{object_key}"

        return {
            "upload_url": upload_url,
            "object_key": object_key,
            "public_url": public_url,
        }

    def upload_bytes(
        self,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
    ) -> dict[str, str]:
        """由后端代理上传文件到对象存储，避免浏览器端签名/跨域问题。"""
        ext = filename.rsplit(".", 1)[-1] if "." in filename else "bin"
        object_key = f"vehicles/{uuid.uuid4()}.{ext}"

        self._client.upload_fileobj(
            Fileobj=BytesIO(data),
            Bucket=self._bucket,
            Key=object_key,
            ExtraArgs={"ContentType": content_type},
        )

        return {
            "object_key": object_key,
            "public_url": f"{settings.S3_PUBLIC_ENDPOINT_URL}/{self._bucket}/{object_key}",
        }


storage_service = StorageService()
