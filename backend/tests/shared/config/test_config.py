import base64
import hashlib

import pytest
from pydantic import ValidationError

from app.shared.config.settings import Settings

_PROD_PII_FERNET = base64.urlsafe_b64encode(
    hashlib.sha256(b"pytest-production-pii-fernet").digest()
).decode()


def test_development_defaults_are_valid():
    settings = Settings()
    assert settings.ENVIRONMENT == "development"
    assert settings.LOG_LEVEL == "INFO"
    assert settings.API_SLOW_REQUEST_THRESHOLD_MS == 500


def test_production_requires_strong_secret_key():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            AUTH_COOKIE_SECURE=True,
            CORS_ORIGINS=["https://erp.example.com"],
        )


def test_production_requires_secure_cookie():
    with pytest.raises(ValidationError, match="AUTH_COOKIE_SECURE"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="x" * 32,
            CORS_ORIGINS=["https://erp.example.com"],
        )


def test_production_rejects_localhost_cors():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="x" * 32,
            AUTH_COOKIE_SECURE=True,
            CORS_ORIGINS=["http://localhost:3000"],
        )


def test_production_rejects_http_cors_origin():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**_production_kwargs(CORS_ORIGINS=["http://erp.example.com"]))


def _production_kwargs(**overrides) -> dict:
    base = dict(
        ENVIRONMENT="production",
        SECRET_KEY="x" * 32,
        AUTH_COOKIE_SECURE=True,
        CORS_ORIGINS=["https://erp.example.com"],
        S3_ACCESS_KEY="prod-access",
        S3_SECRET_KEY="x" * 32,
        S3_PUBLIC_ENDPOINT_URL="https://files.example.com",
        DATABASE_URL="postgresql+asyncpg://erp:strong-prod-password@db:5432/erp_db",
        PII_FERNET_KEYS=_PROD_PII_FERNET,
        AUTH_PROVIDER="supabase",
        SUPABASE_API_URL="https://rds-supabase.example.com",
        SUPABASE_ANON_KEY="anon-key",
        SUPABASE_SERVICE_ROLE_KEY="service-role-key",
        PLATFORM_ADMIN_USER_IDS="4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100",
        PUBLIC_REGISTRATION_ENABLED=False,
    )
    base.update(overrides)
    return base


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**_production_kwargs(CORS_ORIGINS=["*"]))


def test_production_rejects_default_minio_credentials():
    with pytest.raises(ValidationError, match="S3_SECRET_KEY"):
        Settings(**_production_kwargs(S3_SECRET_KEY="minioadmin"))


def test_production_rejects_default_database_password():
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(
            **_production_kwargs(
                DATABASE_URL="postgresql+asyncpg://erp:erp_secret@db:5432/erp_db"
            )
        )


@pytest.mark.parametrize(
    ("field_name", "field_value"),
    [
        ("DATABASE_URL", "postgresql+asyncpg://erp:{{POSTGRES_PASSWORD}}@db:5432/erp_db"),
        ("S3_ACCESS_KEY", "{{MINIO_ROOT_USER}}"),
        ("S3_SECRET_KEY", "{{MINIO_ROOT_PASSWORD}}"),
        ("SUPABASE_ANON_KEY", "{{SUPABASE_ANON_KEY}}"),
        ("SUPABASE_SERVICE_ROLE_KEY", "{{SUPABASE_SERVICE_ROLE_KEY}}"),
    ],
)
def test_production_rejects_template_placeholders(field_name: str, field_value: str):
    with pytest.raises(ValidationError, match=field_name):
        Settings(**_production_kwargs(**{field_name: field_value}))


def test_production_requires_https_public_s3_endpoint():
    with pytest.raises(ValidationError, match="S3_PUBLIC_ENDPOINT_URL"):
        Settings(**_production_kwargs(S3_PUBLIC_ENDPOINT_URL="http://files.example.com"))


def test_production_accepts_strong_configuration():
    settings = Settings(**_production_kwargs())
    assert settings.ENVIRONMENT == "production"
    assert settings.AUTH_COOKIE_SECURE is True


def test_production_requires_supabase_auth_provider():
    with pytest.raises(ValidationError, match="AUTH_PROVIDER"):
        Settings(**_production_kwargs(AUTH_PROVIDER="local"))


def test_production_supabase_auth_requires_provider_settings():
    with pytest.raises(ValidationError, match="SUPABASE"):
        Settings(
            **_production_kwargs(
                SUPABASE_API_URL=None,
                SUPABASE_AUTH_URL=None,
                SUPABASE_ANON_KEY=None,
                SUPABASE_SERVICE_ROLE_KEY=None,
            )
        )


def test_production_accepts_supabase_auth_configuration():
    settings = Settings(
        **_production_kwargs(
            SUPABASE_AUTH_URL="https://rds-supabase.example.com/auth/v1",
        )
    )
    assert settings.AUTH_PROVIDER == "supabase"


def test_production_rejects_public_registration():
    with pytest.raises(ValidationError, match="PUBLIC_REGISTRATION_ENABLED"):
        Settings(**_production_kwargs(PUBLIC_REGISTRATION_ENABLED=True))


def test_production_requires_platform_admin_user_ids():
    with pytest.raises(ValidationError, match="PLATFORM_ADMIN_USER_IDS"):
        Settings(**_production_kwargs(PLATFORM_ADMIN_USER_IDS=""))


def test_production_requires_pii_fernet_keys(monkeypatch: pytest.MonkeyPatch):
    # conftest 会为测试套件注入 PII_FERNET_KEYS；本用例需验证「未配置密钥」在生产被拒绝。
    monkeypatch.delenv("PII_FERNET_KEYS", raising=False)
    kwargs = {k: v for k, v in _production_kwargs().items() if k != "PII_FERNET_KEYS"}
    with pytest.raises(ValidationError, match="PII_FERNET_KEYS"):
        Settings(**kwargs)


def test_invalid_pii_fernet_key_rejected():
    with pytest.raises(ValidationError):
        Settings(PII_FERNET_KEYS="not-a-valid-fernet-key")


def test_public_staging_rejects_weak_production_like_configuration():
    with pytest.raises(ValidationError, match="public staging"):
        Settings(
            ENVIRONMENT="staging",
            CORS_ORIGINS=["https://staging.jincheguan.example.com"],
            SECRET_KEY="change_me_in_production",
            AUTH_COOKIE_SECURE=False,
            AUTH_PROVIDER="local",
        )


def test_public_staging_rejects_http_cors_origin():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**_production_kwargs(ENVIRONMENT="staging", CORS_ORIGINS=["http://staging.example.com"]))
