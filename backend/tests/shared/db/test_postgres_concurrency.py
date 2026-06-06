import asyncio
import os
import re
import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.shared.db.database import Base, get_db
from app.shared.security.security import create_access_token, get_password_hash
from app.main import app
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import VehicleSKU
from tests.helpers import with_color_group

DEFAULT_POSTGRES_ADMIN_URL = "postgresql+asyncpg://erp:erp_secret@localhost:5433/postgres"
DEFAULT_USER_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
ACCOUNT_NO_RE = re.compile(r"(\d+)$")


def _resolve_postgres_admin_url() -> str:
    from app.shared.config.settings import settings

    configured = os.getenv("POSTGRES_TEST_ADMIN_URL")
    if configured:
        return configured

    database_url = make_url(settings.DATABASE_URL)
    if not database_url.drivername.startswith("postgresql"):
        return DEFAULT_POSTGRES_ADMIN_URL
    return database_url.set(database="postgres").render_as_string(hide_password=False)


@pytest_asyncio.fixture(loop_scope="function")
async def postgres_client() -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession]]]:
    admin_url = _resolve_postgres_admin_url()
    db_name = f"erp_pgtest_{uuid.uuid4().hex[:10]}"
    test_url = make_url(admin_url).set(database=db_name).render_as_string(hide_password=False)

    admin_engine = create_async_engine(
        admin_url,
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
        connect_args={"timeout": 5},
    )

    try:
        async with admin_engine.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    except (OperationalError, OSError) as exc:
        await admin_engine.dispose()
        pytest.skip(f"Postgres 不可用，跳过并发集成测试: {exc}")

    engine = create_async_engine(test_url, pool_pre_ping=True, connect_args={"timeout": 5})
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with session_factory() as session:
            session.add(
                User(
                    id=DEFAULT_USER_ID,
                    username="admin",
                    password_hash=get_password_hash("admin123"),
                    real_name="陈学文",
                    role="超级管理员",
                    status="启用",
                )
            )
            await session.commit()

        async def override_get_db() -> AsyncIterator[AsyncSession]:
            async with session_factory() as session:
                try:
                    yield session
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise

        app.dependency_overrides[get_db] = override_get_db
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            client.headers["Authorization"] = f"Bearer {create_access_token(str(DEFAULT_USER_ID))}"
            yield client, session_factory
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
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


async def create_vehicle_with_sku(client: AsyncClient, *, model_name: str) -> dict:
    payload = {
        "brand": "宗申",
        "model_name": model_name,
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V45Ah",
        "cost_price": 3600,
        "sale_price": 4399,
        "wholesale_price": 3980,
        "status": "在售",
        "skus": [{"color": "并发灰"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def create_account(client: AsyncClient, *, name: str) -> dict:
    res = await client.post(
        "/api/v1/accounts",
        json={
            "name": name,
            "account_type": "银行卡",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    assert res.status_code == 201
    return res.json()


async def confirm_stock_in(client: AsyncClient, *, sku_id: str, frame_numbers: list[str]) -> None:
    res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-15T09:00:00Z",
            "supplier_name": "并发工厂",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": len(frame_numbers),
                    "unit_cost": 3600,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert res.status_code == 201


def _sequence_suffix(value: str) -> int:
    match = ACCOUNT_NO_RE.search(value)
    assert match is not None
    return int(match.group(1))


@pytest.mark.asyncio
async def test_postgres_concurrent_stock_out_confirm_blocks_double_sale(
    postgres_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
):
    client, session_factory = postgres_client
    vehicle = await create_vehicle_with_sku(client, model_name="并发出库车型")
    account = await create_account(client, name="并发收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6TPGCONC00000001"
    await confirm_stock_in(client, sku_id=sku_id, frame_numbers=[frame_number])

    async def submit_sale(customer_name: str):
        return await client.post(
            "/api/v1/stock-out-orders/confirm",
            json={
                "outbound_type": "零售",
                "outbound_at": "2026-04-15T10:00:00Z",
                "customer_name": customer_name,
                "account_id": account["id"],
                "handler_name": "陈学文",
                "items": [
                    {
                        "sku_id": sku_id,
                        "quantity": 1,
                        "unit_price": 4399,
                        "frame_numbers": [frame_number],
                        "vehicle_unit_inputs": [{"plate_handling_type": "self"}],
                    }
                ],
            },
        )

    first_res, second_res = await asyncio.gather(
        submit_sale("并发客户A"),
        submit_sale("并发客户B"),
    )

    statuses = sorted([first_res.status_code, second_res.status_code])
    assert statuses == [201, 400]

    success_res = first_res if first_res.status_code == 201 else second_res
    failure_res = second_res if first_res.status_code == 201 else first_res
    assert "车架号" in failure_res.json()["detail"] or "库存不足" in failure_res.json()["detail"]

    list_res = await client.get("/api/v1/stock-out-orders", params={"search": success_res.json()["order_no"]})
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    async with session_factory() as session:
        sku = (
            await session.execute(select(VehicleSKU).where(VehicleSKU.id == uuid.UUID(sku_id)))
        ).scalar_one()
        unit = (
            await session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert sku.stock == 0
        assert unit.status == "out_stock"
        assert str(unit.outbound_order_id) == success_res.json()["id"]


@pytest.mark.asyncio
async def test_postgres_concurrent_stock_in_confirm_blocks_duplicate_new_frame(
    postgres_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
):
    client, session_factory = postgres_client
    vehicle = await create_vehicle_with_sku(client, model_name="并发入库车型")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6TPGSTOCKIN00001"

    async def submit_stock_in(supplier_name: str):
        return await client.post(
            "/api/v1/stock-in-orders/confirm",
            json={
                "inbound_at": "2026-04-15T09:00:00Z",
                "supplier_name": supplier_name,
                "handler_name": "陈学文",
                "items": [
                    {
                        "sku_id": sku_id,
                        "quantity": 1,
                        "unit_cost": 3600,
                        "frame_numbers": [frame_number],
                    }
                ],
            },
        )

    first_res, second_res = await asyncio.gather(
        submit_stock_in("并发入库工厂A"),
        submit_stock_in("并发入库工厂B"),
    )

    statuses = sorted([first_res.status_code, second_res.status_code])
    assert statuses == [201, 400]

    failure_res = second_res if first_res.status_code == 201 else first_res
    assert "车架号已存在" in failure_res.json()["detail"]

    async with session_factory() as session:
        sku = (
            await session.execute(select(VehicleSKU).where(VehicleSKU.id == uuid.UUID(sku_id)))
        ).scalar_one()
        units = (
            await session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalars().all()
        assert sku.stock == 1
        assert len(units) == 1
        assert units[0].status == "in_stock"


@pytest.mark.asyncio
async def test_postgres_concurrent_account_creation_keeps_unique_sequences(
    postgres_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
):
    client, _session_factory = postgres_client
    total_requests = 12

    async def create_one(index: int):
        return await client.post(
            "/api/v1/accounts",
            json={
                "name": f"并发账户{index:02d}",
                "account_type": "银行卡",
                "initial_balance": 0,
                "status": "启用",
            },
        )

    responses = await asyncio.gather(*(create_one(index) for index in range(total_requests)))
    assert all(response.status_code == 201 for response in responses)

    account_nos = [response.json()["account_no"] for response in responses]
    assert len(set(account_nos)) == total_requests

    suffixes = sorted(_sequence_suffix(value) for value in account_nos)
    assert suffixes == list(range(suffixes[0], suffixes[0] + total_requests))
