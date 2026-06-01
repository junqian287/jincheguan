#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_providers import AuthProviderError, SupabaseAuthProvider
from app.modules.identity.domain.user import User
from app.shared.config.settings import settings
from app.shared.db.database import AsyncSessionLocal
from app.shared.security.security import assert_password_strength, get_password_hash
from app.shared.web.exceptions import BadRequestError


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reset a user password from the server without email/SMS recovery.",
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--username", help="Login username")
    target.add_argument("--phone", help="Bound phone number")
    target.add_argument("--user-id", help="User UUID")
    parser.add_argument("--password", help="New password. If omitted, prompts securely.")
    return parser.parse_args()


def read_password(raw: str | None) -> str:
    if raw is not None:
        return raw
    first = getpass.getpass("New password: ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        raise SystemExit("Passwords do not match.")
    return first


async def find_user(session: AsyncSession, args: argparse.Namespace) -> User | None:
    if args.user_id:
        try:
            user_id = uuid.UUID(args.user_id)
        except ValueError as exc:
            raise SystemExit("Invalid --user-id UUID.") from exc
        result = await session.execute(select(User).where(User.id == user_id))
    else:
        conditions = []
        if args.username:
            conditions.append(User.username == args.username.strip())
        if args.phone:
            conditions.append(User.phone == args.phone.strip())
        result = await session.execute(select(User).where(or_(*conditions)))
    return result.scalar_one_or_none()


async def reset_password(args: argparse.Namespace) -> None:
    password = read_password(args.password)

    async with AsyncSessionLocal() as session:
        user = await find_user(session, args)
        if user is None:
            raise SystemExit("User not found.")

        try:
            assert_password_strength(password, username=user.username, phone=user.phone)
        except BadRequestError as exc:
            raise SystemExit(str(exc)) from exc

        if settings.AUTH_PROVIDER == "supabase":
            if user.auth_user_id is None:
                raise SystemExit("User is not bound to Supabase Auth; cannot reset in supabase mode.")
            try:
                await SupabaseAuthProvider().update_user_password(user.auth_user_id, password)
            except AuthProviderError as exc:
                raise SystemExit("Supabase password reset failed. Check Supabase service role config.") from exc
            user.password_hash = None
        else:
            user.password_hash = get_password_hash(password)

        user.auth_version += 1
        await session.commit()
        print(f"Password reset for {user.username} ({user.id}).")


if __name__ == "__main__":
    asyncio.run(reset_password(parse_args()))
