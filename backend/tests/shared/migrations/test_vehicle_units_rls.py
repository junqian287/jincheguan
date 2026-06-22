from __future__ import annotations

from pathlib import Path


def test_vehicle_units_rls_covers_purchase_exchange_source_orders() -> None:
    backend_root = next(
        parent for parent in Path(__file__).resolve().parents if (parent / "alembic").is_dir()
    )
    migration = backend_root / "alembic" / "versions" / "0075_fix_vehicle_units_source_order_rls.py"
    text = migration.read_text(encoding="utf-8")

    assert 'DROP POLICY IF EXISTS "vehicle_units_parent_tenant_isolation"' in text
    assert 'CREATE POLICY "vehicle_units_parent_tenant_isolation"' in text
    assert "purchase_exchange_orders" in text
    assert 'purchase_exchange_orders" parent_row' in text
    assert 'parent_row."id" = "vehicle_units"."source_order_id"' in text
    assert "parent_row.owner_user_id = (SELECT app_rls_tenant_id())" in text
