#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".next", ".pytest_cache", ".venv", ".venv-codex", "node_modules", "__pycache__"}
OLD_PATTERNS = [
    "/Users/jinjin/",
    "/Users/qianqian/Develpoment/ERP-System",
    "ebike-erp",
    "ERP-System",
    "LOCAL_DOCKER_RUNBOOK.md",
    "frontend-dropdown-positioning.md",
    "optimization-log.md",
    "vehicle-unit-detail.md",
    "frontend/README.md",
    "backend/app/modules/README.md",
    "frontend/src/features/README.md",
    "frontend/DESIGN.md",
    "docs/FRONTEND.md",
    "docs/PLANS.md",
    "docs/PRODUCT_SENSE.md",
    "docs/QUALITY_SCORE.md",
    "docs/RELIABILITY.md",
    "docs/SECURITY.md",
    "docs/product-specs/",
    "docs/exec-plans/",
    "docs/design-docs/",
    "docs/references/",
    "docs/generated/README.md",
]
LINK_RE = re.compile(r"!?\[[^\]]*]\(([^)]+)\)")


def iter_markdown_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path)
    return sorted(files)


def is_external(target: str) -> bool:
    return target.startswith(("http://", "https://", "mailto:", "tel:"))


def strip_target(target: str) -> str:
    target = target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    return target.split("#", 1)[0]


def main() -> int:
    errors: list[str] = []
    for path in iter_markdown_files():
        text = path.read_text()
        if path != ROOT / "docs" / "AI_LOG.md":
            for pattern in OLD_PATTERNS:
                if pattern == "ebike-erp":
                    found = re.search(r"(?<![a-z0-9])ebike-erp(?![a-z0-9])", text, re.IGNORECASE)
                else:
                    found = pattern in text
                if found:
                    errors.append(f"{path.relative_to(ROOT)} contains stale pattern: {pattern}")

        for match in LINK_RE.finditer(text):
            raw_target = match.group(1)
            target = strip_target(raw_target)
            if not target or is_external(target):
                continue
            if target.startswith("/"):
                errors.append(f"{path.relative_to(ROOT)} uses absolute local link: {raw_target}")
                continue
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                errors.append(f"{path.relative_to(ROOT)} has missing link: {raw_target}")

    if errors:
        print("Documentation check failed:")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("Documentation check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
