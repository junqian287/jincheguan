from typing import Literal

from cryptography.fernet import Fernet
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    LOG_LEVEL: str = "INFO"

    # 数据库
    DATABASE_URL: str = "postgresql+asyncpg://erp:erp_secret@localhost:5433/erp_db"
    SQL_SLOW_QUERY_THRESHOLD_MS: int = 200

    # Redis
    REDIS_URL: str = "redis://localhost:6380/0"

    # S3 / MinIO
    S3_ENDPOINT_URL: str = "http://localhost:9002"
    S3_PUBLIC_ENDPOINT_URL: str = "http://localhost:9002"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET_NAME: str = "erp-assets"
    S3_PRESIGNED_DOWNLOAD_EXPIRY: int = 600  # seconds

    # 安全
    SECRET_KEY: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    AUTH_COOKIE_NAME: str = "ev_erp_access_token"
    AUTH_COOKIE_SECURE: bool = False
    AUTH_COOKIE_SAMESITE: str = "lax"
    AUTH_COOKIE_DOMAIN: str | None = None
    CSRF_COOKIE_NAME: str = "ev_erp_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    UPLOAD_IMAGE_MAX_BYTES: int = 5 * 1024 * 1024
    UPLOAD_ATTACHMENT_MAX_BYTES: int = 10 * 1024 * 1024
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.0
    # 限流（基于 Redis 的滑动窗口）。值为 0 表示禁用。
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10
    REGISTER_RATE_LIMIT_PER_HOUR: int = 5
    TRUST_PROXY_HEADERS: bool = False
    PUBLIC_REGISTRATION_ENABLED: bool = True
    EXPOSE_OPENAPI_IN_PRODUCTION: bool = False
    # PII 对称加密（Fernet）。逗号分隔多钥：首钥加密，全部可解密。生成：
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    PII_FERNET_KEYS: str = ""

    # 应用
    PROJECT_NAME: str = "ComeBike"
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

    @field_validator("PII_FERNET_KEYS")
    @classmethod
    def validate_pii_fernet_keys(cls, value: str) -> str:
        stripped = (value or "").strip()
        if not stripped:
            return ""
        for part in stripped.split(","):
            token = part.strip().encode("ascii")
            if not token:
                raise ValueError("PII_FERNET_KEYS must not contain empty segments")
            Fernet(token)
        return stripped

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        if self.ENVIRONMENT != "production":
            return self

        if self.SECRET_KEY == "change_me_in_production" or len(self.SECRET_KEY.strip()) < 32:
            raise ValueError("SECRET_KEY must be replaced with a strong value in production")
        if not self.AUTH_COOKIE_SECURE:
            raise ValueError("AUTH_COOKIE_SECURE must be true in production")
        if self.AUTH_COOKIE_SAMESITE not in {"lax", "strict"}:
            raise ValueError(
                "AUTH_COOKIE_SAMESITE must be 'lax' or 'strict' in production"
            )
        if any("localhost" in origin or "127.0.0.1" in origin for origin in self.CORS_ORIGINS):
            raise ValueError("CORS_ORIGINS must be set to real domains in production")
        if "*" in self.CORS_ORIGINS:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' in production when allow_credentials is true"
            )
        if self.S3_SECRET_KEY in {"minioadmin", "change_me", ""} or len(self.S3_SECRET_KEY) < 16:
            raise ValueError("S3_SECRET_KEY must be replaced with a strong value in production")
        if self.S3_ACCESS_KEY in {"minioadmin", ""}:
            raise ValueError("S3_ACCESS_KEY must be replaced in production")
        if "erp_secret" in self.DATABASE_URL or "minioadmin" in self.DATABASE_URL:
            raise ValueError("DATABASE_URL must use a non-default password in production")
        if not (self.PII_FERNET_KEYS or "").strip():
            raise ValueError(
                "PII_FERNET_KEYS must be set in production (Fernet key(s) for id card encryption)"
            )
        return self


settings = Settings()
