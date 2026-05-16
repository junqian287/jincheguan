import pytest
from httpx import AsyncClient

from app.shared.security.security import create_access_token


async def create_purchase_document_drafts(client: AsyncClient, suffix: str):
    payloads = [
        (
            "/api/v1/purchase-orders",
            {
                "ordered_at": "2026-04-01T09:00:00Z",
                "supplier_name": f"单据供应商-{suffix}",
                "items": [],
            },
        ),
        (
            "/api/v1/stock-in-orders",
            {
                "inbound_at": "2026-04-02T09:00:00Z",
                "supplier_name": f"单据供应商-{suffix}",
                "items": [],
            },
        ),
        (
            "/api/v1/purchase-return-orders",
            {
                "return_at": "2026-04-03T09:00:00Z",
                "supplier_name": f"单据供应商-{suffix}",
                "items": [],
            },
        ),
        (
            "/api/v1/purchase-exchange-orders",
            {
                "exchange_at": "2026-04-04T09:00:00Z",
                "supplier_name": f"换货供应商-{suffix}",
                "items": [],
            },
        ),
    ]
    created = []
    for path, payload in payloads:
        res = await client.post(path, json=payload)
        assert res.status_code == 201
        created.append(res.json())
    return created


@pytest.mark.asyncio
async def test_purchase_documents_list_and_filters(client: AsyncClient):
    created = await create_purchase_document_drafts(client, "A")

    all_res = await client.get(
        "/api/v1/purchase-documents",
        params={"counterparty_name": "单据供应商-A", "limit": 10},
    )
    assert all_res.status_code == 200
    all_body = all_res.json()
    assert all_body["total"] == 3
    assert {item["document_kind"] for item in all_body["items"]} == {
        "purchase_order",
        "stock_in",
        "purchase_return",
    }
    assert all_body["items"][0]["document_kind"] == "purchase_return"

    kind_res = await client.get(
        "/api/v1/purchase-documents",
        params={"kind": "purchase_exchange", "search": "换货供应商-A"},
    )
    assert kind_res.status_code == 200
    kind_body = kind_res.json()
    assert kind_body["total"] == 1
    assert kind_body["items"][0]["order_no"] == created[3]["order_no"]
    assert kind_body["items"][0]["document_type_label"] == "采购换货"

    status_res = await client.get(
        "/api/v1/purchase-documents",
        params={"status": "草稿", "start_date": "2026-04-02", "end_date": "2026-04-03"},
    )
    assert status_res.status_code == 200
    assert {item["document_kind"] for item in status_res.json()["items"]} >= {
        "stock_in",
        "purchase_return",
    }


@pytest.mark.asyncio
async def test_purchase_documents_use_company_scope_for_employee_drafts(client: AsyncClient):
    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "purchase_docs_staff",
            "password": "Purchase-docs-2024",
            "real_name": "采购单据员工",
            "role": "仓管",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    employee = create_user_res.json()
    employee_headers = {"Authorization": f"Bearer {create_access_token(employee['id'])}"}

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=employee_headers,
        json={
            "inbound_at": "2026-04-05T09:00:00Z",
            "supplier_name": "员工采购草稿供应商",
            "items": [],
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()

    employee_docs_res = await client.get(
        "/api/v1/purchase-documents",
        headers=employee_headers,
        params={
            "kind": "stock_in",
            "status": "草稿",
            "search": "员工采购草稿供应商",
        },
    )
    assert employee_docs_res.status_code == 200
    assert any(item["id"] == draft["id"] for item in employee_docs_res.json()["items"])

    admin_docs_res = await client.get(
        "/api/v1/purchase-documents",
        params={
            "kind": "stock_in",
            "status": "草稿",
            "search": "员工采购草稿供应商",
        },
    )
    assert admin_docs_res.status_code == 200
    assert any(item["id"] == draft["id"] for item in admin_docs_res.json()["items"])
