from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_migration_module():
    backend_root = next(
        parent for parent in Path(__file__).resolve().parents if (parent / "alembic").is_dir()
    )
    path = backend_root / "alembic" / "versions" / "0041_backfill_document_sequences.py"
    spec = importlib.util.spec_from_file_location("migration_0041", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parse_sequence_value_keeps_business_prefix_and_date() -> None:
    module = _load_migration_module()

    assert module._parse_sequence_value(
        "account",
        module.DOCUMENT_SOURCES[0][3],
        "ACC20260415001",
    ) == ("ACC20260415", 1)
    assert module._parse_sequence_value(
        "stock_in_order",
        module.DOCUMENT_SOURCES[4][3],
        "RK202604151234",
    ) == ("RK20260415", 1234)
    assert module._parse_sequence_value(
        "purchase_order",
        module.DOCUMENT_SOURCES[3][3],
        "CGXD20260415015",
    ) == ("CGXD20260415", 15)


def test_parse_sequence_value_rejects_unknown_shapes() -> None:
    module = _load_migration_module()

    assert module._parse_sequence_value(
        "stock_in_order",
        module.DOCUMENT_SOURCES[4][3],
        "RK20260415",
    ) is None
    assert module._parse_sequence_value(
        "financial_record",
        module.DOCUMENT_SOURCES[2][3],
        "JY-20260415-001",
    ) is None
