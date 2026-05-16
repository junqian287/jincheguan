import importlib.util
from pathlib import Path

import pytest


def _load_migration_0058():
    path = (
        Path(__file__).resolve().parents[3]
        / "alembic"
        / "versions"
        / "0058_require_production_initial_admin.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0058", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_0058_detects_legacy_default_admin_password():
    migration = _load_migration_0058()
    legacy_hash = (
        "$pbkdf2-sha256$29000$.h8jRMi5d47xvleKEaI05g"
        "$JsXU0qDY/YKz8IA5J6BibirCo2EX7OdSIoUkb1lQ4MY"
    )

    assert migration._verify_password("admin123", legacy_hash) is True
    assert migration._verify_password("wrong-password", legacy_hash) is False


def test_0058_rejects_missing_or_default_production_initial_admin(
    monkeypatch: pytest.MonkeyPatch,
):
    migration = _load_migration_0058()

    monkeypatch.delenv("INITIAL_ADMIN_USERNAME", raising=False)
    with pytest.raises(RuntimeError, match="INITIAL_ADMIN_USERNAME"):
        migration._production_initial_admin_username()

    monkeypatch.setenv("INITIAL_ADMIN_USERNAME", "admin")
    with pytest.raises(RuntimeError, match="local default"):
        migration._production_initial_admin_username()

    monkeypatch.setenv("INITIAL_ADMIN_USERNAME", "{{PRODUCTION_ADMIN_USERNAME}}")
    with pytest.raises(RuntimeError, match="placeholder"):
        migration._production_initial_admin_username()


def test_0058_accepts_production_only_initial_admin(monkeypatch: pytest.MonkeyPatch):
    migration = _load_migration_0058()

    monkeypatch.setenv("INITIAL_ADMIN_USERNAME", "prod-owner")
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "Prod-owner-2026")

    username = migration._production_initial_admin_username()
    assert username == "prod-owner"
    assert migration._production_initial_admin_password(username) == "Prod-owner-2026"
