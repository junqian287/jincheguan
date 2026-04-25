#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".next", ".pytest_cache", ".venv", ".venv-codex", "node_modules", "__pycache__"}

FRONTEND_SHARED = ROOT / "frontend/src/shared"
BACKEND_SHARED = ROOT / "backend/app/shared"

FRONTEND_FORBIDDEN = [
    re.compile(r'from\s+["\']@/features/'),
    re.compile(r'import\s+.*["\']@/features/'),
    re.compile(r'from\s+["\'][.]{2,}/features/'),
    re.compile(r'import\s+.*["\'][.]{2,}/features/'),
]
BACKEND_FORBIDDEN = [
    re.compile(r"^\s*from\s+app\.modules\.", re.MULTILINE),
    re.compile(r"^\s*import\s+app\.modules\.", re.MULTILINE),
]


def iter_files(root: Path, suffixes: set[str]) -> list[Path]:
    files: list[Path] = []
    if not root.exists():
        return files
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix in suffixes:
            files.append(path)
    return sorted(files)


def main() -> int:
    errors: list[str] = []

    for path in iter_files(FRONTEND_SHARED, {".ts", ".tsx"}):
        text = path.read_text()
        for pattern in FRONTEND_FORBIDDEN:
            if pattern.search(text):
                errors.append(f"{path.relative_to(ROOT)} imports from frontend features")
                break

    for path in iter_files(BACKEND_SHARED, {".py"}):
        text = path.read_text()
        for pattern in BACKEND_FORBIDDEN:
            if pattern.search(text):
                errors.append(f"{path.relative_to(ROOT)} imports from backend modules")
                break

    if errors:
        print("Boundary check failed:")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("Boundary check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
