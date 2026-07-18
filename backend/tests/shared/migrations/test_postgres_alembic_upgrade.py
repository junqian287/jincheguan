import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine


DEFAULT_POSTGRES_ADMIN_URL = "postgresql+asyncpg://erp:erp_secret@localhost:5433/postgres"
BACKEND_DIR = Path(__file__).resolve().parents[3]
PROJECT_ROOT = BACKEND_DIR.parent


@pytest.mark.asyncio
async def test_postgres_alembic_upgrade_head_succeeds_against_empty_database():
    admin_url = os.getenv("POSTGRES_TEST_ADMIN_URL", DEFAULT_POSTGRES_ADMIN_URL)
    db_name = f"erp_migration_test_{uuid.uuid4().hex[:10]}"
    test_url = admin_url.rsplit("/", 1)[0] + f"/{db_name}"
    admin_engine = create_async_engine(
        admin_url,
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
        connect_args={"timeout": 5},
    )
    db_created = False

    try:
        try:
            async with admin_engine.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
                db_created = True
        except (OperationalError, OSError) as exc:
            pytest.skip(f"Postgres 不可用，跳过 Alembic 集成测试: {exc}")

        env = os.environ.copy()
        env.update(
            {
                "DATABASE_URL": test_url,
                "PYTHONPATH": str(BACKEND_DIR),
                "ENVIRONMENT": "development",
                "AUTH_PROVIDER": "local",
                "PUBLIC_REGISTRATION_ENABLED": "true",
                "PLATFORM_ADMIN_USER_IDS": "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100",
            }
        )
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                str(BACKEND_DIR / "alembic.ini"),
                "upgrade",
                "head",
            ],
            cwd=PROJECT_ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=90,
            check=False,
        )

        assert result.returncode == 0, result.stdout + result.stderr

        test_engine = create_async_engine(
            test_url,
            pool_pre_ping=True,
            connect_args={"timeout": 5},
        )
        try:
            async with test_engine.connect() as conn:
                columns = await conn.execute(
                    text(
                        """
                        SELECT column_name
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = 'stock_movements'
                          AND column_name IN (
                              'source_order_type',
                              'source_order_id',
                              'source_order_no'
                          )
                        """
                    )
                )
                assert {row[0] for row in columns} == {
                    "source_order_type",
                    "source_order_id",
                    "source_order_no",
                }

                vehicle_status_column = await conn.execute(
                    text(
                        """
                        SELECT column_name
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = 'vehicles'
                          AND column_name = 'status'
                        """
                    )
                )
                assert vehicle_status_column.first() is None

                vehicle_type_table = await conn.execute(
                    text(
                        """
                        SELECT table_name
                        FROM information_schema.tables
                        WHERE table_schema = 'public'
                          AND table_name = 'vehicle_type_definitions'
                        """
                    )
                )
                assert vehicle_type_table.scalar_one() == "vehicle_type_definitions"

                vehicle_type_policy = await conn.execute(
                    text(
                        """
                        SELECT policyname
                        FROM pg_policies
                        WHERE schemaname = 'public'
                          AND tablename = 'vehicle_type_definitions'
                        """
                    )
                )
                assert vehicle_type_policy.scalar_one() == (
                    "vehicle_type_definitions_tenant_isolation"
                )
        finally:
            await test_engine.dispose()
    finally:
        if db_created:
            async with admin_engine.connect() as conn:
                await conn.execute(
                    text(
                        """
                        SELECT pg_terminate_backend(pid)
                        FROM pg_stat_activity
                        WHERE datname = :database_name
                          AND pid <> pg_backend_pid()
                        """
                    ),
                    {"database_name": db_name},
                )
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
        await admin_engine.dispose()
