from __future__ import annotations

import importlib.util
from decimal import Decimal
from pathlib import Path


def _load_migration_module():
    backend_root = next(
        parent for parent in Path(__file__).resolve().parents if (parent / "alembic").is_dir()
    )
    path = backend_root / "alembic" / "versions" / "0070_add_profit_lines.py"
    spec = importlib.util.spec_from_file_location("migration_0070", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_allocate_amount_preserves_total_with_rounding() -> None:
    module = _load_migration_module()

    shares = module.allocate_amount(Decimal("100.00"), [Decimal("1"), Decimal("1"), Decimal("1")])

    assert shares == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
    assert sum(shares, start=Decimal("0.00")) == Decimal("100.00")


def test_as_list_accepts_json_and_python_lists() -> None:
    module = _load_migration_module()

    assert module._as_list('["L6T90000000000001", ""]') == ["L6T90000000000001"]
    assert module._as_list(["L6T90000000000002"]) == ["L6T90000000000002"]
    assert module._as_list("not-json") == []


def test_profit_lines_rls_migration_enforces_owner_policy() -> None:
    backend_root = next(
        parent for parent in Path(__file__).resolve().parents if (parent / "alembic").is_dir()
    )
    migration = backend_root / "alembic" / "versions" / "0073_enable_profit_lines_rls.py"
    text = migration.read_text()

    assert 'ALTER TABLE "profit_lines" ENABLE ROW LEVEL SECURITY' in text
    assert 'ALTER TABLE "profit_lines" FORCE ROW LEVEL SECURITY' in text
    assert 'CREATE POLICY "profit_lines_tenant_isolation"' in text
    assert "owner_user_id = (SELECT app_rls_tenant_id())" in text
