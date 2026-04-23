from __future__ import annotations

import re
from pathlib import Path


BACKEND_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "alembic").is_dir()
)
VERSIONS_DIR = BACKEND_ROOT / "alembic" / "versions"
REVISION_RE = re.compile(r'^revision(?:\s*:\s*[^=]+)?\s*=\s*"([^"]+)"', re.MULTILINE)
DOWN_REVISION_RE = re.compile(
    r'^down_revision(?:\s*:\s*[^=]+)?\s*=\s*(?:"([^"]+)"|None)',
    re.MULTILINE,
)


def _load_revision_metadata() -> list[tuple[Path, str, str | None]]:
    records: list[tuple[Path, str, str | None]] = []

    for path in sorted(VERSIONS_DIR.glob("*.py")):
        if path.name == "__init__.py":
            continue

        content = path.read_text(encoding="utf-8")
        revision_match = REVISION_RE.search(content)
        down_revision_match = DOWN_REVISION_RE.search(content)

        assert revision_match, f"{path.name} 缺少 revision 定义"
        assert down_revision_match, f"{path.name} 缺少 down_revision 定义"

        revision = revision_match.group(1)
        down_revision = down_revision_match.group(1)
        records.append((path, revision, down_revision))

    return records


def test_alembic_revision_ids_fit_version_table() -> None:
    records = _load_revision_metadata()

    for path, revision, _ in records:
        assert len(revision) <= 32, (
            f"{path.name} 的 revision '{revision}' 超过 32 字符，"
            "无法写入 alembic_version.version_num"
        )


def test_alembic_down_revisions_exist() -> None:
    records = _load_revision_metadata()
    revision_ids = {revision for _, revision, _ in records}

    for path, _, down_revision in records:
        if down_revision is None:
            continue
        assert down_revision in revision_ids, (
            f"{path.name} 引用了不存在的 down_revision '{down_revision}'"
        )
