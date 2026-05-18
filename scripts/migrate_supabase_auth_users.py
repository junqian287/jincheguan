#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
DEFAULT_ENV_FILE = Path.home() / ".jincheguan" / "jincheguan-prod.env"

sys.path.insert(0, str(BACKEND_DIR))


def load_env_file(path: Path) -> None:
    if not path.exists():
        raise SystemExit(f"env file not found: {path}")
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


async def run() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill local users.auth_user_id from RDS Supabase Auth."
    )
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    parser.add_argument(
        "--create-missing",
        action="store_true",
        help="Create missing Supabase Auth users with a temporary password.",
    )
    parser.add_argument(
        "--temporary-password-env",
        default="SUPABASE_MIGRATION_TEMP_PASSWORD",
        help="Environment variable that holds the temporary password for --create-missing.",
    )
    parser.add_argument("--include-disabled", action="store_true")
    parser.add_argument("--commit", action="store_true", help="Persist changes. Default is dry-run.")
    args = parser.parse_args()

    load_env_file(args.env_file)

    from app.modules.identity.application.auth_providers import (
        AuthProviderError,
        SupabaseAuthProvider,
        build_supabase_auth_email,
        build_supabase_user_metadata,
    )
    from app.modules.identity.domain.user import User
    from app.shared.config.settings import settings

    if not (settings.SUPABASE_API_URL or settings.SUPABASE_AUTH_URL):
        raise SystemExit("SUPABASE_API_URL or SUPABASE_AUTH_URL is required")
    if not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise SystemExit("SUPABASE_SERVICE_ROLE_KEY is required")

    temporary_password = os.environ.get(args.temporary_password_env, "")
    if args.create_missing and not temporary_password:
        raise SystemExit(f"{args.temporary_password_env} is required when --create-missing is used")

    engine = create_async_engine(settings.DATABASE_URL)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    provider = SupabaseAuthProvider()

    created = 0
    cleared_hashes = 0
    skipped = 0
    failed = 0
    async with session_factory() as session:
        stmt = select(User).order_by(User.created_at.asc())
        if not args.include_disabled:
            stmt = stmt.where(User.status == "启用")
        result = await session.execute(stmt)
        users = list(result.scalars().all())

        for user in users:
            if user.auth_user_id is not None:
                if user.password_hash is not None:
                    user.password_hash = None
                    cleared_hashes += 1
                skipped += 1
                continue
            if not args.create_missing:
                skipped += 1
                continue
            try:
                supabase_user = await provider.create_user(
                    email=build_supabase_auth_email(user.username),
                    password=temporary_password,
                    phone=user.phone,
                    metadata=build_supabase_user_metadata(user),
                )
            except AuthProviderError:
                failed += 1
                print(f"failed username={user.username}")
                continue
            user.auth_user_id = supabase_user.id
            if user.password_hash is not None:
                user.password_hash = None
                cleared_hashes += 1
            created += 1
            print(f"created username={user.username} auth_user_id={supabase_user.id}")

        if args.commit:
            await session.commit()
        else:
            await session.rollback()

    await engine.dispose()
    mode = "committed" if args.commit else "dry-run"
    print(
        f"{mode} total={len(users)} created={created} "
        f"cleared_hashes={cleared_hashes} skipped={skipped} failed={failed}"
    )


if __name__ == "__main__":
    asyncio.run(run())
