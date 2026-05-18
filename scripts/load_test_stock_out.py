#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
import uuid
from dataclasses import dataclass

import httpx


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="压测出库确认链路")
    parser.add_argument("--base-url", default="http://localhost:8001", help="后端 API 根地址")
    parser.add_argument("--username", default="admin", help="登录用户名")
    parser.add_argument("--password", default="admin123", help="登录密码")
    parser.add_argument("--orders", type=int, default=50, help="要压测的出库单数量")
    parser.add_argument("--concurrency", type=int, default=10, help="并发数")
    parser.add_argument("--timeout", type=float, default=20.0, help="单请求超时秒数")
    return parser


def frame_number_for(unique_suffix: str, index: int) -> str:
    return f"L6{unique_suffix.upper()[:4]}{index:011d}"


@dataclass
class TimedResult:
    status_code: int
    latency_ms: float
    detail: str | None = None


async def request_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    attempts: int = 5,
    retry_delay: float = 1.0,
    **kwargs,
) -> httpx.Response:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            response = await client.request(method, url, **kwargs)
            if response.status_code not in {502, 503, 504}:
                return response
            last_error = httpx.HTTPStatusError(
                f"upstream unavailable status={response.status_code}",
                request=response.request,
                response=response,
            )
        except httpx.HTTPError as exc:
            last_error = exc

        if attempt == attempts:
            break
        await asyncio.sleep(retry_delay)

    assert last_error is not None
    raise last_error


async def login(client: httpx.AsyncClient, username: str, password: str) -> str:
    response = await request_with_retry(
        client,
        "POST",
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    response.raise_for_status()
    return response.json()["access_token"]


async def create_vehicle(client: httpx.AsyncClient, unique_suffix: str) -> dict:
    color_group = await create_color_group(client, unique_suffix)
    response = await request_with_retry(
        client,
        "POST",
        "/api/v1/vehicles",
        json={
            "brand": "压测品牌",
            "model_name": f"压测车型-{unique_suffix}",
            "color_group_id": color_group["id"],
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V45Ah",
            "cost_price": 3600,
            "sale_price": 4399,
            "wholesale_price": 3980,
            "status": "在售",
            "skus": [{"color": "压测灰"}],
        },
    )
    response.raise_for_status()
    return response.json()


async def create_color_group(client: httpx.AsyncClient, unique_suffix: str) -> dict:
    response = await request_with_retry(
        client,
        "POST",
        "/api/v1/color-groups",
        json={
            "brand": "压测品牌",
            "name": f"压测色系-{unique_suffix}",
            "colors": ["压测灰"],
        },
    )
    response.raise_for_status()
    return response.json()


async def create_account(client: httpx.AsyncClient, unique_suffix: str) -> dict:
    response = await request_with_retry(
        client,
        "POST",
        "/api/v1/accounts",
        json={
            "name": f"压测收款账户-{unique_suffix}",
            "account_type": "银行卡",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    response.raise_for_status()
    return response.json()


async def stock_in_inventory(
    client: httpx.AsyncClient,
    sku_id: str,
    total_orders: int,
    unique_suffix: str,
) -> None:
    frame_numbers = [frame_number_for(unique_suffix, index) for index in range(1, total_orders + 1)]
    response = await request_with_retry(
        client,
        "POST",
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-15T09:00:00Z",
            "supplier_name": "压测工厂",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": total_orders,
                    "unit_cost": 3600,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    response.raise_for_status()


async def confirm_stock_out(
    client: httpx.AsyncClient,
    *,
    sku_id: str,
    account_id: str,
    unique_suffix: str,
    index: int,
    semaphore: asyncio.Semaphore,
) -> TimedResult:
    async with semaphore:
        started_at = time.perf_counter()
        response = await client.post(
            "/api/v1/stock-out-orders/confirm",
            json={
                "outbound_type": "批发",
                "outbound_at": "2026-04-15T10:00:00Z",
                "customer_name": f"压测客户-{index:04d}",
                "account_id": account_id,
                "handler_name": "陈学文",
                "items": [
                    {
                        "sku_id": sku_id,
                        "quantity": 1,
                        "unit_price": 3980,
                        "frame_numbers": [frame_number_for(unique_suffix, index)],
                        "vehicle_unit_inputs": [{"plate_handling_type": "self"}],
                    }
                ],
            },
        )
        elapsed_ms = (time.perf_counter() - started_at) * 1000
        detail = None
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except Exception:
                detail = response.text
        return TimedResult(status_code=response.status_code, latency_ms=elapsed_ms, detail=detail)


def percentile(latencies: list[float], ratio: float) -> float:
    if not latencies:
        return 0.0
    ordered = sorted(latencies)
    index = max(0, min(len(ordered) - 1, int(len(ordered) * ratio) - 1))
    return ordered[index]


async def main() -> int:
    args = build_parser().parse_args()
    unique_suffix = uuid.uuid4().hex[:8]

    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"),
        timeout=args.timeout,
        trust_env=False,
    ) as client:
        token = await login(client, args.username, args.password)
        client.headers["Authorization"] = f"Bearer {token}"

        vehicle = await create_vehicle(client, unique_suffix)
        account = await create_account(client, unique_suffix)
        sku_id = vehicle["skus"][0]["id"]

        print(f"[load-test] seeding inventory orders={args.orders}")
        await stock_in_inventory(client, sku_id, args.orders, unique_suffix)

        semaphore = asyncio.Semaphore(args.concurrency)
        started_at = time.perf_counter()
        results = await asyncio.gather(
            *(
                confirm_stock_out(
                    client,
                    sku_id=sku_id,
                    account_id=account["id"],
                    unique_suffix=unique_suffix,
                    index=index,
                    semaphore=semaphore,
                )
                for index in range(1, args.orders + 1)
            )
        )
        total_seconds = time.perf_counter() - started_at

        latencies = [item.latency_ms for item in results]
        success_count = sum(1 for item in results if item.status_code == 201)
        failure_items = [item for item in results if item.status_code != 201]

        print("[load-test] summary")
        print(f"  orders={args.orders}")
        print(f"  concurrency={args.concurrency}")
        print(f"  success={success_count}")
        print(f"  failed={len(failure_items)}")
        print(f"  total_seconds={total_seconds:.2f}")
        print(f"  throughput_ops_per_sec={success_count / total_seconds:.2f}")
        print(f"  avg_ms={statistics.fmean(latencies):.2f}")
        print(f"  p50_ms={percentile(latencies, 0.50):.2f}")
        print(f"  p95_ms={percentile(latencies, 0.95):.2f}")
        print(f"  max_ms={max(latencies):.2f}")

        if failure_items:
            print("[load-test] failures")
            for item in failure_items[:10]:
                print(f"  status={item.status_code} latency_ms={item.latency_ms:.2f} detail={item.detail}")
            return 1

        vehicle_list = await request_with_retry(
            client,
            "GET",
            "/api/v1/vehicles",
            params={"search": vehicle["model_name"]},
        )
        vehicle_list.raise_for_status()
        remaining_stock = vehicle_list.json()["items"][0]["skus"][0]["stock"]
        print(f"  remaining_stock={remaining_stock}")
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
