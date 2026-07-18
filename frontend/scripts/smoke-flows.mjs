import { chromium, request } from "playwright";

const frontendBaseUrl = process.env.SMOKE_FRONTEND_URL ?? "http://localhost:3100";
const apiBaseUrl = process.env.SMOKE_API_URL ?? "http://localhost:8001/api/v1";
const platformAdminUsername = process.env.SMOKE_PLATFORM_ADMIN_USERNAME ?? "admin";
const platformAdminPassword = process.env.SMOKE_PLATFORM_ADMIN_PASSWORD ?? "admin123";
const transientNetworkErrors = new Set([
  "net::ERR_ABORTED",
  "net::ERR_CONNECTION_RESET",
  "net::ERR_EMPTY_RESPONSE",
  "net::ERR_INCOMPLETE_CHUNKED_ENCODING",
  "net::ERR_SOCKET_NOT_CONNECTED",
]);

const routes = [
  "/dashboard",
  "/inventory/vehicles",
  "/reference/color-groups",
  "/purchase-order",
  "/stock-in",
  "/purchase-return",
  "/purchase-exchange",
  "/purchase-documents",
  "/stock-out",
  "/sales-return",
  "/sales-exchange",
  "/sales-documents",
  "/finance",
  "/settings",
];

function fail(message, detail) {
  const suffix = detail ? `\n${JSON.stringify(detail, null, 2)}` : "";
  throw new Error(`${message}${suffix}`);
}

function isTransientNetworkError(message) {
  if (!message) return false;
  return Array.from(transientNetworkErrors).some((item) => message.includes(item));
}

async function csrfHeaders(api) {
  const state = await api.storageState();
  const token = state.cookies.find((cookie) => cookie.name === "ev_erp_csrf_token")?.value;
  if (!token) {
    fail("冒烟测试登录后缺少 CSRF cookie");
  }
  return { "X-CSRF-Token": token };
}

async function createSmokeUser() {
  const api = await request.newContext({ baseURL: apiBaseUrl });
  const suffix = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
  const username = `smoke-${suffix}@example.com`;
  const password = "Smoke123456";
  const loginResponse = await api.post(`${apiBaseUrl}/auth/login`, {
    data: {
      username: platformAdminUsername,
      password: platformAdminPassword,
    },
  });
  if (loginResponse.status() !== 200) {
    fail("冒烟测试平台开户账号登录失败", {
      status: loginResponse.status(),
      body: await loginResponse.text(),
    });
  }
  const response = await api.post(`${apiBaseUrl}/platform/companies`, {
    headers: await csrfHeaders(api),
    data: {
      company_name: `冒烟测试门店${suffix}`,
      username,
      phone: `139${String(suffix).slice(-8).padStart(8, "0")}`,
      password,
      real_name: "冒烟测试",
      access_status: "正式",
      service_days: 365,
    },
  });
  if (response.status() !== 201) {
    fail("冒烟测试账号开通失败", {
      status: response.status(),
      body: await response.text(),
    });
  }
  await api.dispose();
  return { username, password };
}

async function loginApi(username, password) {
  const api = await request.newContext({ baseURL: apiBaseUrl });
  const response = await api.post(`${apiBaseUrl}/auth/login`, {
    data: { username, password },
  });
  if (response.status() !== 200) {
    fail("冒烟测试业务账号 API 登录失败", {
      status: response.status(),
      body: await response.text(),
    });
  }
  const storageState = await api.storageState();
  await api.dispose();
  return storageState;
}

async function expectApi(response, action, expectedStatus) {
  if (response.status() !== expectedStatus) {
    fail(`${action}失败`, {
      status: response.status(),
      body: await response.text(),
    });
  }
  return response.json();
}

function smokeFrameNumber(prefix, suffix, index) {
  const normalizedPrefix = String(prefix).replace(/[^A-Z0-9]/gi, "").toUpperCase().slice(0, 5).padEnd(5, "X");
  const numeric = String(suffix).replace(/\D/g, "").slice(-10).padStart(10, "0");
  return `${normalizedPrefix}${numeric}${String(index).padStart(2, "0")}`;
}

function selfPlateInputs(frameNumbers) {
  return frameNumbers.map(() => ({ plate_handling_type: "self" }));
}

async function createColorGroup(api, csrf, { brand, color, suffix }) {
  return expectApi(
    await api.post(`${apiBaseUrl}/color-groups`, {
      headers: csrf,
      data: {
        brand,
        name: `冒烟颜色组${suffix}-${color}`,
        colors: [color],
      },
    }),
    "颜色组创建",
    201
  );
}

async function createVehicleProduct(api, csrf, { brand, modelName, color, suffix, costPrice, salePrice, wholesalePrice }) {
  const colorGroup = await createColorGroup(api, csrf, { brand, color, suffix });
  const vehicle = await expectApi(
    await api.post(`${apiBaseUrl}/vehicles`, {
      headers: csrf,
      data: {
        brand,
        model_name: modelName,
        vehicle_category: "三轮车",
        vehicle_type: "三开",
        battery_spec: "60V45Ah",
        cost_price: costPrice,
        sale_price: salePrice,
        wholesale_price: wholesalePrice,
        status: "在售",
        color_group_id: colorGroup.id,
        skus: [{ color }],
      },
    }),
    "整车商品创建",
    201
  );
  const skuId = vehicle.skus?.[0]?.id;
  if (!skuId) fail("整车商品创建后缺少 SKU", vehicle);
  return { vehicle, skuId };
}

async function confirmStockIn(api, csrf, { skuId, frameNumbers, unitCost, supplierName }) {
  return expectApi(
    await api.post(`${apiBaseUrl}/stock-in-orders/confirm`, {
      headers: csrf,
      data: {
        inbound_at: new Date().toISOString(),
        supplier_name: supplierName,
        handler_name: "冒烟测试",
        warehouse_name: "主仓库",
        items: [
          {
            sku_id: skuId,
            quantity: frameNumbers.length,
            unit_cost: unitCost,
            frame_numbers: frameNumbers,
          },
        ],
      },
    }),
    "整车入库确认",
    201
  );
}

async function confirmStockOut(api, csrf, { skuId, frameNumbers, unitPrice, customerName, accountId }) {
  return expectApi(
    await api.post(`${apiBaseUrl}/stock-out-orders/confirm`, {
      headers: csrf,
      data: {
        outbound_type: "零售",
        outbound_at: new Date().toISOString(),
        customer_name: customerName,
        account_id: accountId,
        handler_name: "冒烟测试",
        warehouse_name: "主仓库",
        items: [
          {
            sku_id: skuId,
            quantity: frameNumbers.length,
            unit_price: unitPrice,
            frame_numbers: frameNumbers,
            vehicle_unit_inputs: selfPlateInputs(frameNumbers),
          },
        ],
      },
    }),
    "整车出库确认",
    201
  );
}

async function assertFinanceRecord(api, { orderNo, relatedType, entryType }) {
  const financeRecords = await expectApi(
    await api.get(`${apiBaseUrl}/financial-records`),
    `${relatedType}财务记录查询`,
    200
  );
  const record = financeRecords.items?.find(
    (item) => item.related_order_no === orderNo && item.related_order_type === relatedType
  );
  if (!record) fail(`${relatedType}未生成财务记录`, { order_no: orderNo });
  if (record.entry_type !== entryType) {
    fail(`${relatedType}财务记录收支方向错误`, {
      order_no: orderNo,
      expected: entryType,
      actual: record.entry_type,
    });
  }
}

async function runReturnExchangeSmokeFlow(api, csrf, { accountId, suffix }) {
  const purchaseReturn = await createVehicleProduct(api, csrf, {
    brand: "冒烟整车",
    modelName: `采购退货车-${suffix}`,
    color: "灰色",
    suffix: `${suffix}-pr`,
    costPrice: 3200,
    salePrice: 4200,
    wholesalePrice: 3900,
  });
  const purchaseReturnFrames = [
    smokeFrameNumber("SMKPR", suffix, 1),
    smokeFrameNumber("SMKPR", suffix, 2),
  ];
  await confirmStockIn(api, csrf, {
    skuId: purchaseReturn.skuId,
    frameNumbers: purchaseReturnFrames,
    unitCost: 3200,
    supplierName: "冒烟退货供应商",
  });
  const purchaseReturnOrder = await expectApi(
    await api.post(`${apiBaseUrl}/purchase-return-orders/confirm`, {
      headers: csrf,
      data: {
        return_at: new Date().toISOString(),
        supplier_name: "冒烟退货供应商",
        handler_name: "冒烟测试",
        warehouse_name: "主仓库",
        items: [
          {
            sku_id: purchaseReturn.skuId,
            quantity: purchaseReturnFrames.length,
            unit_cost: 3200,
            frame_numbers: purchaseReturnFrames,
          },
        ],
      },
    }),
    "采购退货确认",
    201
  );
  await assertFinanceRecord(api, {
    orderNo: purchaseReturnOrder.order_no,
    relatedType: "采购退货",
    entryType: "收入",
  });

  const purchaseExchangeSource = await createVehicleProduct(api, csrf, {
    brand: "冒烟整车",
    modelName: `采购换出车-${suffix}`,
    color: "白色",
    suffix: `${suffix}-pex-src`,
    costPrice: 3300,
    salePrice: 4300,
    wholesalePrice: 4000,
  });
  const purchaseExchangeTarget = await createVehicleProduct(api, csrf, {
    brand: "冒烟整车",
    modelName: `采购换入车-${suffix}`,
    color: "红色",
    suffix: `${suffix}-pex-tgt`,
    costPrice: 3500,
    salePrice: 4500,
    wholesalePrice: 4200,
  });
  const purchaseExchangeFromFrame = smokeFrameNumber("SPEXF", suffix, 1);
  const purchaseExchangeToFrame = smokeFrameNumber("SPEXT", suffix, 1);
  await confirmStockIn(api, csrf, {
    skuId: purchaseExchangeSource.skuId,
    frameNumbers: [purchaseExchangeFromFrame],
    unitCost: 3300,
    supplierName: "冒烟换货供应商",
  });
  const purchaseExchangeOrder = await expectApi(
    await api.post(`${apiBaseUrl}/purchase-exchange-orders/confirm`, {
      headers: csrf,
      data: {
        exchange_at: new Date().toISOString(),
        supplier_name: "冒烟换货供应商",
        handler_name: "冒烟测试",
        warehouse_name: "主仓库",
        items: [
          {
            from_sku_id: purchaseExchangeSource.skuId,
            to_sku_id: purchaseExchangeTarget.skuId,
            quantity: 1,
            frame_numbers: [purchaseExchangeFromFrame],
            to_frame_numbers: [purchaseExchangeToFrame],
            difference_amount: -200,
          },
        ],
      },
    }),
    "采购换货确认",
    201
  );
  await assertFinanceRecord(api, {
    orderNo: purchaseExchangeOrder.order_no,
    relatedType: "采购换货",
    entryType: "收入",
  });

  const salesReturn = await createVehicleProduct(api, csrf, {
    brand: "冒烟整车",
    modelName: `销售退货车-${suffix}`,
    color: "蓝色",
    suffix: `${suffix}-sr`,
    costPrice: 3400,
    salePrice: 4600,
    wholesalePrice: 4300,
  });
  const salesReturnFrame = smokeFrameNumber("SMKSR", suffix, 1);
  await confirmStockIn(api, csrf, {
    skuId: salesReturn.skuId,
    frameNumbers: [salesReturnFrame],
    unitCost: 3400,
    supplierName: "冒烟销售供应商",
  });
  const salesReturnStockOut = await confirmStockOut(api, csrf, {
    skuId: salesReturn.skuId,
    frameNumbers: [salesReturnFrame],
    unitPrice: 4600,
    customerName: "冒烟退货客户",
    accountId,
  });
  const salesReturnOrder = await expectApi(
    await api.post(`${apiBaseUrl}/sales-return-orders/confirm`, {
      headers: csrf,
      data: {
        return_at: new Date().toISOString(),
        source_stock_out_order_id: salesReturnStockOut.id,
        source_stock_out_order_no: salesReturnStockOut.order_no,
        customer_name: "冒烟退货客户",
        handler_name: "冒烟测试",
        warehouse_name: "主仓库",
        items: [
          {
            sku_id: salesReturn.skuId,
            quantity: 1,
            unit_price: 4600,
            frame_numbers: [salesReturnFrame],
          },
        ],
      },
    }),
    "销售退货确认",
    201
  );
  await assertFinanceRecord(api, {
    orderNo: salesReturnOrder.order_no,
    relatedType: "销售退货",
    entryType: "支出",
  });

  const salesExchangeSource = await createVehicleProduct(api, csrf, {
    brand: "冒烟整车",
    modelName: `销售换出车-${suffix}`,
    color: "绿色",
    suffix: `${suffix}-sex-src`,
    costPrice: 3600,
    salePrice: 4800,
    wholesalePrice: 4500,
  });
  const salesExchangeTarget = await createVehicleProduct(api, csrf, {
    brand: "冒烟整车",
    modelName: `销售换入车-${suffix}`,
    color: "黑色",
    suffix: `${suffix}-sex-tgt`,
    costPrice: 3800,
    salePrice: 5000,
    wholesalePrice: 4700,
  });
  const salesExchangeFromFrame = smokeFrameNumber("SSEXF", suffix, 1);
  const salesExchangeToFrame = smokeFrameNumber("SSEXT", suffix, 1);
  await confirmStockIn(api, csrf, {
    skuId: salesExchangeSource.skuId,
    frameNumbers: [salesExchangeFromFrame],
    unitCost: 3600,
    supplierName: "冒烟销售换货供应商",
  });
  await confirmStockIn(api, csrf, {
    skuId: salesExchangeTarget.skuId,
    frameNumbers: [salesExchangeToFrame],
    unitCost: 3800,
    supplierName: "冒烟销售换货供应商",
  });
  const salesExchangeStockOut = await confirmStockOut(api, csrf, {
    skuId: salesExchangeSource.skuId,
    frameNumbers: [salesExchangeFromFrame],
    unitPrice: 4800,
    customerName: "冒烟换货客户",
    accountId,
  });
  const salesExchangeOrder = await expectApi(
    await api.post(`${apiBaseUrl}/sales-exchange-orders/confirm`, {
      headers: csrf,
      data: {
        exchange_at: new Date().toISOString(),
        source_stock_out_order_id: salesExchangeStockOut.id,
        source_stock_out_order_no: salesExchangeStockOut.order_no,
        customer_name: "冒烟换货客户",
        handler_name: "冒烟测试",
        warehouse_name: "主仓库",
        items: [
          {
            from_sku_id: salesExchangeSource.skuId,
            to_sku_id: salesExchangeTarget.skuId,
            quantity: 1,
            frame_numbers: [salesExchangeFromFrame],
            to_frame_numbers: [salesExchangeToFrame],
            difference_amount: 300,
          },
        ],
      },
    }),
    "销售换货确认",
    201
  );
  await assertFinanceRecord(api, {
    orderNo: salesExchangeOrder.order_no,
    relatedType: "销售换货",
    entryType: "收入",
  });
}

async function runBusinessSmokeFlow(storageState) {
  const api = await request.newContext({
    baseURL: apiBaseUrl,
    storageState,
  });
  const suffix = `${Date.now()}${Math.floor(Math.random() * 1000)}`;

  try {
    const csrf = await csrfHeaders(api);
    const product = await expectApi(
      await api.post(`${apiBaseUrl}/vehicles`, {
        headers: csrf,
        data: {
          product_type: "电池",
          brand: "冒烟品牌",
          battery_spec: `60V20Ah-${suffix}`,
          cost_price: 420,
          sale_price: 680,
          wholesale_price: 620,
          status: "在售",
        },
      }),
      "商品创建",
      201
    );
    const skuId = product.skus?.[0]?.id;
    if (!skuId) fail("商品创建后缺少 SKU", product);

    await expectApi(
      await api.post(`${apiBaseUrl}/stock-in-orders/confirm`, {
        headers: csrf,
        data: {
          inbound_at: new Date().toISOString(),
          supplier_name: "冒烟供应商",
          handler_name: "冒烟测试",
          warehouse_name: "主仓库",
          items: [{ sku_id: skuId, quantity: 3, unit_cost: 420, frame_numbers: [] }],
        },
      }),
      "入库确认",
      201
    );

    const account = await expectApi(
      await api.post(`${apiBaseUrl}/accounts`, {
        headers: csrf,
        data: {
          name: `冒烟收款账户${suffix}`,
          account_type: "现金",
          initial_balance: 0,
          status: "启用",
        },
      }),
      "收款账户创建",
      201
    );

    const stockOut = await expectApi(
      await api.post(`${apiBaseUrl}/stock-out-orders/confirm`, {
        headers: csrf,
        data: {
          outbound_type: "零售",
          outbound_at: new Date().toISOString(),
          customer_name: "冒烟客户",
          account_id: account.id,
          handler_name: "冒烟测试",
          warehouse_name: "主仓库",
          items: [{ sku_id: skuId, quantity: 1, unit_price: 680, frame_numbers: [] }],
        },
      }),
      "仓库出库",
      201
    );

    const financeRecords = await expectApi(
      await api.get(`${apiBaseUrl}/financial-records`),
      "财务记录查询",
      200
    );
    const linkedFinance = financeRecords.items?.find(
      (item) => item.related_order_no === stockOut.order_no && item.related_order_type === "出库单"
    );
    if (!linkedFinance) fail("销售出库未生成财务记录", { stock_out_order_no: stockOut.order_no });

    await runReturnExchangeSmokeFlow(api, csrf, { accountId: account.id, suffix });
  } finally {
    await api.dispose();
  }
}

async function waitForPageReady(page) {
  await page.waitForLoadState("domcontentloaded");
  await page.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => {});
}

async function gotoWithRetry(page, url, options = {}) {
  const attempts = options.attempts ?? 6;
  const waitUntil = options.waitUntil ?? "domcontentloaded";
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      await page.goto(url, { waitUntil, timeout: options.timeout ?? 30000 });
      return;
    } catch (error) {
      lastError = error;
      if (attempt === attempts) break;
      await page.waitForTimeout(options.retryDelayMs ?? 5000);
    }
  }
  throw lastError;
}

async function main() {
  const account = await createSmokeUser();
  const storageState = await loginApi(account.username, account.password);
  await runBusinessSmokeFlow(storageState);
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  const failures = [];

  page.on("pageerror", (error) => {
    failures.push({ type: "pageerror", message: error.message });
  });
  page.on("console", (message) => {
    if (message.type() === "error") {
      const text = message.text();
      if (/Failed to load resource: the server responded with a status of (400|401)/.test(text)) {
        return;
      }
      if (isTransientNetworkError(text)) {
        return;
      }
      failures.push({ type: "console", message: text });
    }
  });
  page.on("requestfailed", (requestInfo) => {
    const message = requestInfo.failure()?.errorText;
    if (isTransientNetworkError(message)) {
      return;
    }
    failures.push({
      type: "requestfailed",
      url: requestInfo.url(),
      message,
    });
  });
  page.on("response", (response) => {
    const status = response.status();
    if (status >= 500) {
      failures.push({ type: "response", status, url: response.url() });
    }
  });

  try {
    await gotoWithRetry(page, `${frontendBaseUrl}/login`);
    await waitForPageReady(page);
    await page.fill("#signin-account", account.username);
    await page.fill("#signin-password", account.password);
    await page.getByRole("button", { name: /^(进入云车管|登录)$/ }).click();
    await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 10000 });
    await waitForPageReady(page);

    const visited = [];
    for (const route of routes) {
      await gotoWithRetry(page, `${frontendBaseUrl}${route}`);
      await waitForPageReady(page);
      const bodyText = await page.locator("body").innerText();
      const hasVisibleFailure =
        bodyText.includes("Network Error") ||
        bodyText.includes("加载失败") ||
        bodyText.includes("请求失败");
      if (hasVisibleFailure) {
        failures.push({ type: "visible-failure", route });
      }
      visited.push(route);
    }

    if (failures.length > 0) {
      fail("冒烟流程发现前端错误", failures);
    }

    console.log(JSON.stringify({ ok: true, visited }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
