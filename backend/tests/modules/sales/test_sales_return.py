import pytest

from .test_stock_out import confirm_stock_in, create_account, create_battery_product, create_vehicle_with_sku, self_plate_inputs


@pytest.mark.asyncio
async def test_create_sales_return_draft(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货测试账户-草稿")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6TSR000000000001"]
    await confirm_stock_in(client, sku_id, frame_numbers)
    await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-11T09:00:00Z",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": self_plate_inputs(frame_numbers),
                }
            ],
        },
    )
    stock_out_list_res = await client.get("/api/v1/stock-out-orders")
    source_order = stock_out_list_res.json()["items"][0]

    create_res = await client.post(
        "/api/v1/sales-return-orders",
        json={
            "return_at": "2026-04-12T09:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "张三",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["status"] == "草稿"


@pytest.mark.asyncio
async def test_confirm_sales_return_order_increases_stock(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货测试账户-确认")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6TSR000000000002", "L6TSR000000000003"]
    await confirm_stock_in(client, sku_id, frame_numbers)
    outbound_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "南城批发商",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_price": 3980,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": self_plate_inputs(frame_numbers),
                }
            ],
        },
    )
    assert outbound_res.status_code == 201
    source_order = outbound_res.json()

    confirm_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-12T11:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "南城批发商",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 2, "unit_price": 3980, "frame_numbers": frame_numbers}],
        },
    )
    assert confirm_res.status_code == 201
    assert confirm_res.json()["status"] == "已退货"
    stock_out_detail_res = await client.get(f"/api/v1/stock-out-orders/{source_order['id']}")
    assert stock_out_detail_res.status_code == 200
    assert stock_out_detail_res.json()["special_status"] == "已退货"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 2

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == confirm_res.json()["order_no"])
    assert finance_record["related_order_type"] == "销售退货"
    assert finance_record["entry_type"] == "支出"
    assert finance_record["reference_amount"] == "7960.00"
    assert finance_record["unsettled_amount"] == "7960.00"


@pytest.mark.asyncio
async def test_sales_return_quantity_only_product_uses_source_quantity(client):
    product = await create_battery_product(client)
    account = await create_account(client, name="销售退货测试账户-电池")
    sku_id = product["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-11T09:00:00Z",
            "supplier_name": "天能",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 5, "unit_cost": 520, "frame_numbers": []}],
        },
    )
    assert stock_in_res.status_code == 201
    outbound_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "电池客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 3, "unit_price": 680, "frame_numbers": []}],
        },
    )
    assert outbound_res.status_code == 201
    source_order = outbound_res.json()

    confirm_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-12T11:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "电池客户",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 2, "unit_price": 680, "frame_numbers": []}],
        },
    )
    assert confirm_res.status_code == 201

    exceed_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-12T12:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "电池客户",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 2, "unit_price": 680, "frame_numbers": []}],
        },
    )
    assert exceed_res.status_code == 400
    assert "超过来源单可退数量" in exceed_res.json()["detail"]


@pytest.mark.asyncio
async def test_sales_return_rejects_frames_from_other_source_order(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货测试账户-跨单")
    sku_id = vehicle["skus"][0]["id"]
    first_frames = ["L6TSRSM0000000001"]
    second_frames = ["L6TSRSM0000000002"]
    await confirm_stock_in(client, sku_id, first_frames + second_frames)

    first_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": first_frames,
                    "vehicle_unit_inputs": self_plate_inputs(first_frames),
                }
            ],
        },
    )
    assert first_order_res.status_code == 201
    source_order = first_order_res.json()

    second_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:05:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": second_frames,
                    "vehicle_unit_inputs": self_plate_inputs(second_frames),
                }
            ],
        },
    )
    assert second_order_res.status_code == 201

    confirm_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-12T11:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": second_frames}],
        },
    )
    assert confirm_res.status_code == 400
    assert "不属于所选销售出库单" in confirm_res.json()["detail"]

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0


@pytest.mark.asyncio
async def test_sales_return_meta_only_returns_currently_returnable_frames(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货测试账户-元数据")
    sku_id = vehicle["skus"][0]["id"]
    sold_frames = ["L6TSRMT0000000001", "L6TSRMT0000000002"]
    await confirm_stock_in(client, sku_id, sold_frames)

    source_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_price": 4399,
                    "frame_numbers": sold_frames,
                    "vehicle_unit_inputs": self_plate_inputs(sold_frames),
                }
            ],
        },
    )
    assert source_order_res.status_code == 201
    source_order = source_order_res.json()

    first_return_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-12T11:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": [sold_frames[0]]}],
        },
    )
    assert first_return_res.status_code == 201

    meta_res = await client.get("/api/v1/sales-return-orders/meta")
    assert meta_res.status_code == 200
    meta = meta_res.json()
    assert meta["returnable_orders"] == []

    returnable_res = await client.get(
        "/api/v1/sales-return-orders/returnable-orders",
        params={"customer_name": "王亿"},
    )
    assert returnable_res.status_code == 200
    returnable_orders = returnable_res.json()
    assert [item["order_no"] for item in returnable_orders] == [source_order["order_no"]]
    assert returnable_orders[0]["items"][0]["frame_numbers"] == [sold_frames[1]]


@pytest.mark.asyncio
async def test_confirm_sales_return_requires_source_order(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货测试账户-来源校验")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6TSRMS0000000001"]
    await confirm_stock_in(client, sku_id, frame_numbers)
    await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": self_plate_inputs(frame_numbers),
                }
            ],
        },
    )

    confirm_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-12T11:00:00Z",
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert confirm_res.status_code == 400
    assert confirm_res.json()["detail"] == "确认退货前必须选择销售出库单"


@pytest.mark.asyncio
async def test_sales_return_returnable_orders_can_be_filtered_by_business_type(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货测试账户-业务类型")
    sku_id = vehicle["skus"][0]["id"]
    retail_frames = ["L6TSRBT0000000001"]
    wholesale_frames = ["L6TSRBT0000000002"]
    await confirm_stock_in(client, sku_id, retail_frames + wholesale_frames)

    retail_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "双渠道客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": retail_frames,
                    "vehicle_unit_inputs": self_plate_inputs(retail_frames),
                }
            ],
        },
    )
    assert retail_order_res.status_code == 201

    wholesale_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "outbound_at": "2026-04-12T10:05:00Z",
            "customer_name": "双渠道客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3980,
                    "frame_numbers": wholesale_frames,
                    "vehicle_unit_inputs": self_plate_inputs(wholesale_frames),
                }
            ],
        },
    )
    assert wholesale_order_res.status_code == 201

    retail_res = await client.get(
        "/api/v1/sales-return-orders/returnable-orders",
        params={"customer_name": "双渠道客户", "business_type": "零售"},
    )
    assert retail_res.status_code == 200
    assert [item["order_no"] for item in retail_res.json()] == [retail_order_res.json()["order_no"]]

    wholesale_res = await client.get(
        "/api/v1/sales-return-orders/returnable-orders",
        params={"customer_name": "双渠道客户", "business_type": "批发"},
    )
    assert wholesale_res.status_code == 200
    assert [item["order_no"] for item in wholesale_res.json()] == [wholesale_order_res.json()["order_no"]]


@pytest.mark.asyncio
async def test_sales_return_can_use_sales_exchange_as_source(client):
    source_vehicle = await create_vehicle_with_sku(client)
    replacement_vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="换后退货账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    sold_frame = ["L6TSRCHAIN0000001"]
    replacement_frame = ["L6TSRCHAIN0000002"]
    await confirm_stock_in(client, source_sku_id, sold_frame)
    await confirm_stock_in(client, replacement_sku_id, replacement_frame)

    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T09:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": sold_frame,
                    "vehicle_unit_inputs": self_plate_inputs(sold_frame),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    exchange_res = await client.post(
        "/api/v1/sales-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T11:00:00Z",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": sold_frame,
                    "to_frame_numbers": replacement_frame,
                    "difference_amount": 0,
                }
            ],
        },
    )
    assert exchange_res.status_code == 201
    exchange = exchange_res.json()

    exchanged_detail_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
    assert exchanged_detail_res.status_code == 200
    exchanged_frame_status = exchanged_detail_res.json()["items"][0]["frame_after_sales"][0]
    assert exchanged_frame_status["frame_number"] == sold_frame[0]
    assert exchanged_frame_status["status"] == "已换"
    assert exchanged_frame_status["sales_exchange_order_no"] == exchange["order_no"]
    assert exchanged_frame_status["replacement_frame_number"] == replacement_frame[0]

    return_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-13T09:00:00Z",
            "source_order_type": "sales_exchange",
            "source_order_id": exchange["id"],
            "source_order_no": exchange["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": replacement_frame,
                }
            ],
        },
    )
    assert return_res.status_code == 201
    body = return_res.json()
    assert body["status"] == "已退货"
    assert body["source_order_type"] == "sales_exchange"
    assert body["source_order_no"] == exchange["order_no"]
    assert body["source_stock_out_order_no"] == stock_out["order_no"]

    vehicles_res = await client.get("/api/v1/vehicles")
    replacement_after = next(item for item in vehicles_res.json()["items"] if item["id"] == replacement_vehicle["id"])
    assert replacement_after["skus"][0]["stock"] == 1

    returned_detail_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
    assert returned_detail_res.status_code == 200
    returned_frame_status = returned_detail_res.json()["items"][0]["frame_after_sales"][0]
    assert returned_frame_status["frame_number"] == sold_frame[0]
    assert returned_frame_status["status"] == "换后已退"
    assert returned_frame_status["sales_exchange_order_no"] == exchange["order_no"]
    assert returned_frame_status["sales_return_order_no"] == body["order_no"]


@pytest.mark.asyncio
async def test_void_confirmed_sales_return_reverses_inventory_and_finance(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售退货作废账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6TSRVOID00000001"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T09:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": self_plate_inputs(frame_numbers),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    return_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-13T09:00:00Z",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert return_res.status_code == 201
    order = return_res.json()

    finance_res = await client.get("/api/v1/financial-records")
    source_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == order["order_no"])
    pay_res = await client.post(
        f"/api/v1/financial-records/{source_record['id']}/pay",
        json={"amount": 4399, "payment_method": "现金"},
    )
    assert pay_res.status_code == 200

    void_res = await client.post(f"/api/v1/sales-return-orders/{order['id']}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"

    stock_out_detail_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
    assert stock_out_detail_res.status_code == 200
    assert stock_out_detail_res.json()["special_status"] == "无"

    finance_after_res = await client.get("/api/v1/financial-records")
    records = finance_after_res.json()["items"]
    original = next(item for item in records if item["id"] == source_record["id"])
    reversal = next(item for item in records if item["reversal_of_record_id"] == source_record["id"])
    assert original["reversal_status"] == "已冲销"
    assert reversal["entry_type"] == "收入"
    assert reversal["reference_amount"] == "4399.00"
