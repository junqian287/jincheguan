import pytest
from pydantic import ValidationError

from app.shared.config.settings import Settings


def test_development_defaults_are_valid():
    settings = Settings()
    assert settings.ENVIRONMENT == "development"
    assert settings.LOG_LEVEL == "INFO"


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
