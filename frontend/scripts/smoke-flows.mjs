import { chromium, request } from "playwright";

const frontendBaseUrl = process.env.SMOKE_FRONTEND_URL ?? "http://localhost:3100";
const apiBaseUrl = process.env.SMOKE_API_URL ?? "http://localhost:8001/api/v1";
const platformAdminUsername = process.env.SMOKE_PLATFORM_ADMIN_USERNAME ?? "admin";
const platformAdminPassword = process.env.SMOKE_PLATFORM_ADMIN_PASSWORD ?? "admin123";

const routes = [
  "/dashboard",
  "/inventory/vehicles",
  "/reference/color-groups",
  "/purchase-order",
  "/stock-in",
  "/purchase-documents",
  "/stock-out",
  "/sales-documents",
  "/finance",
  "/settings",
];

function fail(message, detail) {
  const suffix = detail ? `\n${JSON.stringify(detail, null, 2)}` : "";
  throw new Error(`${message}${suffix}`);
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
  const adminToken = (await loginResponse.json()).access_token;
  const response = await api.post(`${apiBaseUrl}/platform/companies`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      company_name: `冒烟测试门店${suffix}`,
      username,
      phone: `139${String(suffix).slice(-8).padStart(8, "0")}`,
      password,
      real_name: "冒烟测试",
      access_status: "试用",
      trial_days: 7,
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

async function waitForPageReady(page) {
  await page.waitForLoadState("domcontentloaded");
  await page.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => {});
}

async function main() {
  const account = await createSmokeUser();
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  const failures = [];

  page.on("pageerror", (error) => {
    failures.push({ type: "pageerror", message: error.message });
  });
  page.on("console", (message) => {
    if (message.type() === "error") {
      failures.push({ type: "console", message: message.text() });
    }
  });
  page.on("requestfailed", (requestInfo) => {
    const message = requestInfo.failure()?.errorText;
    if (message === "net::ERR_ABORTED") {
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
    await page.goto(`${frontendBaseUrl}/login`, { waitUntil: "domcontentloaded" });
    await waitForPageReady(page);
    await page.fill("#signin-account", account.username);
    await page.fill("#signin-password", account.password);
    await page.getByRole("button", { name: /^登录$/ }).click();
    await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 10000 });
    await waitForPageReady(page);

    const visited = [];
    for (const route of routes) {
      await page.goto(`${frontendBaseUrl}${route}`, { waitUntil: "domcontentloaded" });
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
