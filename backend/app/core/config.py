from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    LOG_LEVEL: str = "INFO"

    # 数据库
    DATABASE_URL: str = "postgresql+asyncpg://erp:erp_secret@localhost:5432/erp_db"
    SQL_SLOW_QUERY_THRESHOLD_MS: int = 200

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # S3 / MinIO
    S3_ENDPOINT_URL: str = "http://localhost:9000"        # 后端容器内部访问地址
    S3_PUBLIC_ENDPOINT_URL: str = "http://localhost:9000" # 浏览器可访问的公开地址
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET_NAME: str = "erp-assets"
    S3_PRESIGNED_DOWNLOAD_EXPIRY: int = 3600  # seconds

    # 安全
    SECRET_KEY: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7
    AUTH_COOKIE_NAME: str = "ev_erp_access_token"
    AUTH_COOKIE_SECURE: bool = False
    AUTH_COOKIE_SAMESITE: str = "lax"
    AUTH_COOKIE_DOMAIN: str | None = None
    UPLOAD_IMAGE_MAX_BYTES: int = 5 * 1024 * 1024
    UPLOAD_ATTACHMENT_MAX_BYTES: int = 10 * 1024 * 1024
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.0

    # 应用
    PROJECT_NAME: str = "Bikeflow"
    API_V1_PREFIX: str = "/api/v1"
    BUSINESS_TIMEZONE: str = "Asia/Shanghai"
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3100",
        "http://127.0.0.1:3100",
    ]

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of: {', '.join(sorted(allowed))}")
        return normalized

    @field_validator("AUTH_COOKIE_SAMESITE")
    @classmethod
    def validate_cookie_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"lax", "strict", "none"}
        if normalized not in allowed:
            raise ValueError(f"AUTH_COOKIE_SAMESITE must be one of: {', '.join(sorted(allowed))}")
        return normalized

    @field_validator("AUTH_COOKIE_DOMAIN", "SENTRY_DSN")
    @classmethod
    def normalize_optional_string(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        if self.ENVIRONMENT != "production":
            return self

        if self.SECRET_KEY == "change_me_in_production" or len(self.SECRET_KEY.strip()) < 32:
            raise ValueError("SECRET_KEY must be replaced with a strong value in production")
        if not self.AUTH_COOKIE_SECURE:
            raise ValueError("AUTH_COOKIE_SECURE must be true in production")
        if any("localhost" in origin or "127.0.0.1" in origin for origin in self.CORS_ORIGINS):
            raise ValueError("CORS_ORIGINS must be set to real domains in production")
        return self


settings = Settings()
