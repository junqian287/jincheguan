import pytest
from httpx import AsyncClient

from app.shared.security.security import create_access_token


async def create_sales_document_drafts(client: AsyncClient, suffix: str):
    payloads = [
        (
            "/api/v1/stock-out-orders",
            {
                "outbound_type": "零售",
                "outbound_at": "2026-04-01T09:00:00Z",
                "customer_name": f"零售客户-{suffix}",
                "items": [],
            },
        ),
        (
            "/api/v1/sales-return-orders",
            {
                "business_type": "零售",
                "return_at": "2026-04-02T09:00:00Z",
                "customer_name": f"零售客户-{suffix}",
                "source_stock_out_order_no": f"XS-{suffix}",
                "items": [],
            },
        ),
        (
            "/api/v1/stock-out-orders",
            {
                "outbound_type": "批发",
                "outbound_at": "2026-04-03T09:00:00Z",
                "customer_name": f"批发经销商-{suffix}",
                "items": [],
            },
        ),
        (
            "/api/v1/sales-exchange-orders",
            {
                "business_type": "批发",
                "exchange_at": "2026-04-04T09:00:00Z",
                "customer_name": f"批发经销商-{suffix}",
                "source_stock_out_order_no": f"PF-{suffix}",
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
async def test_sales_documents_separate_retail_and_wholesale(client: AsyncClient):
    created = await create_sales_document_drafts(client, "A")

    retail_res = await client.get(
        "/api/v1/sales-documents",
        params={"business_type": "零售", "counterparty_name": "零售客户-A"},
    )
    assert retail_res.status_code == 200
    retail_body = retail_res.json()
    assert retail_body["total"] == 2
    assert {item["document_kind"] for item in retail_body["items"]} == {
        "stock_out",
        "sales_return",
    }
    assert all(item["business_type"] == "零售" for item in retail_body["items"])

    wholesale_res = await client.get(
        "/api/v1/sales-documents",
        params={"business_type": "批发", "search": "批发经销商-A"},
    )
    assert wholesale_res.status_code == 200
    wholesale_body = wholesale_res.json()
    assert wholesale_body["total"] == 2
    assert wholesale_body["items"][0]["document_kind"] == "sales_exchange"
    assert all(item["business_type"] == "批发" for item in wholesale_body["items"])

    kind_res = await client.get(
        "/api/v1/sales-documents",
        params={"business_type": "批发", "kind": "sales_exchange", "status": "草稿"},
    )
    assert kind_res.status_code == 200
    assert kind_res.json()["total"] >= 1
    assert any(item["order_no"] == created[3]["order_no"] for item in kind_res.json()["items"])


@pytest.mark.asyncio
async def test_sales_documents_use_company_scope_for_employee_drafts(client: AsyncClient):
    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "sales_docs_staff",
            "password": "Sales-docs-2024",
            "real_name": "销售单据员工",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    employee = create_user_res.json()
    employee_headers = {"Authorization": f"Bearer {create_access_token(employee['id'])}"}

    draft_res = await client.post(
        "/api/v1/stock-out-orders",
        headers=employee_headers,
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-05T09:00:00Z",
            "customer_name": "员工销售草稿客户",
            "items": [],
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()

    employee_docs_res = await client.get(
        "/api/v1/sales-documents",
        headers=employee_headers,
        params={
            "business_type": "零售",
            "kind": "stock_out",
            "status": "草稿",
            "search": "员工销售草稿客户",
        },
    )
    assert employee_docs_res.status_code == 200
    assert any(item["id"] == draft["id"] for item in employee_docs_res.json()["items"])

    admin_docs_res = await client.get(
        "/api/v1/sales-documents",
        params={
            "business_type": "零售",
            "kind": "stock_out",
            "status": "草稿",
            "search": "员工销售草稿客户",
        },
    )
    assert admin_docs_res.status_code == 200
    assert any(item["id"] == draft["id"] for item in admin_docs_res.json()["items"])
