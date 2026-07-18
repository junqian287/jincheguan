import json
import uuid
from typing import Literal
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[4] / ".env",
        extra="ignore",
    )

    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    LOG_LEVEL: str = "INFO"

    # 数据库
    DATABASE_URL: str = "postgresql+asyncpg://erp:erp_secret@localhost:5433/erp_db"
    SQL_SLOW_QUERY_THRESHOLD_MS: int = 200
    API_SLOW_REQUEST_THRESHOLD_MS: int = 500

    # Redis
    REDIS_URL: str = "redis://localhost:6380/0"

    # S3 / MinIO
    S3_ENDPOINT_URL: str = "http://localhost:9002"
    S3_PUBLIC_ENDPOINT_URL: str = "http://localhost:9002"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET_NAME: str = "erp-assets"
    S3_ADDRESSING_STYLE: Literal["auto", "virtual", "path"] = "auto"
    S3_PRESIGNED_DOWNLOAD_EXPIRY: int = 600  # seconds

    # 安全
    AUTH_PROVIDER: Literal["local", "supabase"] = "supabase"
    AUTH_LOCAL_FALLBACK_ENABLED: bool = False
    SECRET_KEY: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    AUTH_COOKIE_NAME: str = "ev_erp_access_token"
    AUTH_REFRESH_COOKIE_NAME: str = "ev_erp_refresh_token"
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
    PUBLIC_REGISTRATION_ENABLED: bool = False
    PLATFORM_ADMIN_USER_IDS: str = ""
    EXPOSE_OPENAPI_IN_PRODUCTION: bool = False
    SUPABASE_API_URL: str | None = None
    SUPABASE_AUTH_URL: str | None = None
    SUPABASE_ANON_KEY: str | None = None
    SUPABASE_SERVICE_ROLE_KEY: str | None = None
    SUPABASE_AUTH_EMAIL_DOMAIN: str = "auth.jincheguan.example.com"
    SUPABASE_REQUEST_TIMEOUT_SECONDS: float = 10.0
    SUPABASE_REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    ALIYUN_OCR_ACCESS_KEY_ID: str | None = None
    ALIYUN_OCR_ACCESS_KEY_SECRET: str | None = None
    ALIYUN_OCR_ENDPOINT: str = "ocr-api.cn-hangzhou.aliyuncs.com"
    ALIYUN_OCR_CONNECT_TIMEOUT_MS: int = 5_000
    ALIYUN_OCR_READ_TIMEOUT_MS: int = 15_000
    ALIYUN_OCR_IMAGE_MAX_BYTES: int = 10 * 1024 * 1024
    DASHSCOPE_API_KEY: str | None = None
    DASHSCOPE_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    ASSISTANT_MAIN_AGENT_BASE_URL: str | None = None
    ASSISTANT_MAIN_AGENT_ENABLED: bool = True
    ASSISTANT_MAIN_AGENT_MODEL: str | None = "qwen-plus-latest"
    ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS: float = 10.0
    VIN_OCR_ASSIST_ENABLED: bool = True
    VIN_OCR_ASSIST_MODEL: str = "qwen3-vl-plus"
    VIN_OCR_ASSIST_TIMEOUT_SECONDS: float = 20.0
    MOBILE_LABEL_RECOGNITION_MODEL: str = "qwen3-vl-plus"
    MOBILE_LABEL_RECOGNITION_TIMEOUT_SECONDS: float = 20.0
    # PII 对称加密（Fernet）。逗号分隔多钥：首钥加密，全部可解密。生成：
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    PII_FERNET_KEYS: str = ""

    # 应用
    PROJECT_NAME: str = "云车管"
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

    @field_validator(
        "AUTH_COOKIE_DOMAIN",
        "SENTRY_DSN",
        "SUPABASE_API_URL",
        "SUPABASE_AUTH_URL",
        "SUPABASE_ANON_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "ALIYUN_OCR_ACCESS_KEY_ID",
        "ALIYUN_OCR_ACCESS_KEY_SECRET",
        "ALIYUN_OCR_ENDPOINT",
        "DASHSCOPE_API_KEY",
        "DASHSCOPE_BASE_URL",
        "ASSISTANT_MAIN_AGENT_BASE_URL",
        "ASSISTANT_MAIN_AGENT_MODEL",
        "VIN_OCR_ASSIST_MODEL",
        "MOBILE_LABEL_RECOGNITION_MODEL",
    )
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

    @field_validator("PLATFORM_ADMIN_USER_IDS")
    @classmethod
    def validate_platform_admin_user_ids(cls, value: str) -> str:
        stripped = (value or "").strip()
        if not stripped:
            return ""
        _parse_uuid_list(stripped)
        return stripped

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        public_staging = self.ENVIRONMENT == "staging" and any(
            _is_public_origin(origin) for origin in self.CORS_ORIGINS
        )
        if self.ENVIRONMENT != "production" and not public_staging:
            return self

        safety_context = "production" if self.ENVIRONMENT == "production" else "public staging"
        if self.SECRET_KEY == "change_me_in_production" or len(self.SECRET_KEY.strip()) < 32:
            raise ValueError(f"SECRET_KEY must be replaced with a strong value in {safety_context}")
        if not self.AUTH_COOKIE_SECURE:
            raise ValueError(f"AUTH_COOKIE_SECURE must be true in {safety_context}")
        if self.AUTH_COOKIE_SAMESITE not in {"lax", "strict"}:
            raise ValueError(
                f"AUTH_COOKIE_SAMESITE must be 'lax' or 'strict' in {safety_context}"
            )
        if any("localhost" in origin or "127.0.0.1" in origin for origin in self.CORS_ORIGINS):
            raise ValueError(f"CORS_ORIGINS must be set to real domains in {safety_context}")
        if any(origin and not origin.startswith("https://") for origin in self.CORS_ORIGINS):
            raise ValueError(f"CORS_ORIGINS must use HTTPS origins in {safety_context}")
        if "*" in self.CORS_ORIGINS:
            raise ValueError(
                f"CORS_ORIGINS must not contain '*' in {safety_context} when allow_credentials is true"
            )
        if self.S3_SECRET_KEY in {"minioadmin", "change_me", ""} or len(self.S3_SECRET_KEY) < 16:
            raise ValueError(f"S3_SECRET_KEY must be replaced with a strong value in {safety_context}")
        if self.S3_ACCESS_KEY in {"minioadmin", ""}:
            raise ValueError(f"S3_ACCESS_KEY must be replaced in {safety_context}")
        if "erp_secret" in self.DATABASE_URL or "minioadmin" in self.DATABASE_URL:
            raise ValueError(f"DATABASE_URL must use a non-default password in {safety_context}")
        placeholder_fields = {
            "DATABASE_URL": self.DATABASE_URL,
            "S3_ENDPOINT_URL": self.S3_ENDPOINT_URL,
            "S3_PUBLIC_ENDPOINT_URL": self.S3_PUBLIC_ENDPOINT_URL,
            "S3_ACCESS_KEY": self.S3_ACCESS_KEY,
            "S3_SECRET_KEY": self.S3_SECRET_KEY,
            "SECRET_KEY": self.SECRET_KEY,
            "PII_FERNET_KEYS": self.PII_FERNET_KEYS,
            "SUPABASE_API_URL": self.SUPABASE_API_URL,
            "SUPABASE_AUTH_URL": self.SUPABASE_AUTH_URL,
            "SUPABASE_ANON_KEY": self.SUPABASE_ANON_KEY,
            "SUPABASE_SERVICE_ROLE_KEY": self.SUPABASE_SERVICE_ROLE_KEY,
            "ALIYUN_OCR_ACCESS_KEY_ID": self.ALIYUN_OCR_ACCESS_KEY_ID,
            "ALIYUN_OCR_ACCESS_KEY_SECRET": self.ALIYUN_OCR_ACCESS_KEY_SECRET,
            "DASHSCOPE_API_KEY": self.DASHSCOPE_API_KEY,
            "ASSISTANT_MAIN_AGENT_BASE_URL": self.ASSISTANT_MAIN_AGENT_BASE_URL,
        }
        for field_name, field_value in placeholder_fields.items():
            if _has_template_placeholder(field_value):
                raise ValueError(
                    f"{field_name} must not contain template placeholders in {safety_context}"
                )
        if not self.S3_PUBLIC_ENDPOINT_URL.startswith("https://"):
            raise ValueError(f"S3_PUBLIC_ENDPOINT_URL must use HTTPS in {safety_context}")
        if not (self.PII_FERNET_KEYS or "").strip():
            raise ValueError(
                f"PII_FERNET_KEYS must be set in {safety_context} (Fernet key(s) for id card encryption)"
            )
        if self.AUTH_PROVIDER != "supabase":
            raise ValueError(f"AUTH_PROVIDER must be 'supabase' in {safety_context}")
        if self.AUTH_PROVIDER == "supabase":
            if not (self.SUPABASE_API_URL or self.SUPABASE_AUTH_URL):
                raise ValueError("SUPABASE_API_URL or SUPABASE_AUTH_URL must be set for Supabase Auth")
            if not self.SUPABASE_ANON_KEY:
                raise ValueError("SUPABASE_ANON_KEY must be set for Supabase Auth")
            if not self.SUPABASE_SERVICE_ROLE_KEY:
                raise ValueError("SUPABASE_SERVICE_ROLE_KEY must be set for Supabase Auth")
        if self.PUBLIC_REGISTRATION_ENABLED:
            raise ValueError(f"PUBLIC_REGISTRATION_ENABLED must be false in {safety_context}")
        if not self.platform_admin_user_id_set():
            raise ValueError(
                f"PLATFORM_ADMIN_USER_IDS must include at least one user id in {safety_context}"
            )
        return self

    def platform_admin_user_id_set(self) -> set[uuid.UUID]:
        return _parse_uuid_list(self.PLATFORM_ADMIN_USER_IDS)

    def is_platform_admin_user_id(self, user_id: uuid.UUID | str) -> bool:
        try:
            parsed = uuid.UUID(str(user_id))
        except (TypeError, ValueError):
            return False
        return parsed in self.platform_admin_user_id_set()


def _parse_uuid_list(raw: str) -> set[uuid.UUID]:
    stripped = (raw or "").strip()
    if not stripped:
        return set()
    if stripped.startswith("["):
        values = json.loads(stripped)
        if not isinstance(values, list):
            raise ValueError("PLATFORM_ADMIN_USER_IDS must be a list or comma-separated UUIDs")
        parts = [str(item).strip() for item in values]
    else:
        parts = [part.strip() for part in stripped.split(",")]
    return {uuid.UUID(part) for part in parts if part}


def _has_template_placeholder(value: object) -> bool:
    if value is None:
        return False
    text = str(value)
    return "{{" in text or "}}" in text


def _is_public_origin(origin: str) -> bool:
    normalized = origin.strip().lower()
    if not normalized:
        return False
    if normalized == "*":
        return True
    return not (
        "localhost" in normalized
        or "127.0.0.1" in normalized
        or "[::1]" in normalized
        or "::1" in normalized
    )


settings = Settings()
