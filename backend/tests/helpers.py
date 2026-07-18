from __future__ import annotations

import uuid
from typing import Any

from httpx import AsyncClient


async def create_brand(client: AsyncClient, name: str, status: str = "启用") -> dict[str, Any]:
    list_res = await client.get("/api/v1/brands", params={"status": "全部"})
    assert list_res.status_code == 200
    brand = next((item for item in list_res.json() if item["name"] == name), None)
    if brand is None:
        res = await client.post("/api/v1/brands", json={"name": name})
        assert res.status_code == 201
        brand = res.json()

    if brand["status"] != status:
        update_res = await client.put(
            f"/api/v1/brands/{brand['id']}",
            json={"status": status},
        )
        assert update_res.status_code == 200
        brand = update_res.json()
    return brand


async def create_color_group(
    client: AsyncClient,
    colors: list[str],
    name: str | None = None,
    brand: str = "测试品牌",
) -> dict[str, Any]:
    normalized_colors: list[str] = []
    seen: set[str] = set()
    for color in colors:
        normalized = color.strip()
        if not normalized:
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized_colors.append(normalized)

    await create_brand(client, brand)
    res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": brand,
            "name": name or f"测试颜色组-{uuid.uuid4().hex[:8]}",
            "colors": normalized_colors,
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_vehicle_type(client: AsyncClient, name: str) -> dict[str, Any]:
    list_res = await client.get("/api/v1/vehicle-types")
    assert list_res.status_code == 200
    vehicle_type = next((item for item in list_res.json() if item["name"] == name), None)
    if vehicle_type is None:
        res = await client.post("/api/v1/vehicle-types", json={"name": name})
        assert res.status_code == 201
        vehicle_type = res.json()
    return vehicle_type


async def with_color_group(
    client: AsyncClient,
    payload: dict[str, Any],
    *,
    name: str | None = None,
) -> dict[str, Any]:
    vehicle_type = str(payload.get("vehicle_type") or "").strip()
    if vehicle_type:
        await create_vehicle_type(client, vehicle_type)
    colors = [
        str(sku.get("color", "")).strip()
        for sku in payload.get("skus", [])
        if str(sku.get("color", "")).strip()
    ]
    group = await create_color_group(client, colors, name=name, brand=payload["brand"])
    return {**payload, "color_group_id": group["id"]}
