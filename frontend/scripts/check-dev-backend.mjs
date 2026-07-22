import { pathToFileURL } from "node:url";

const DEFAULT_BACKEND_TARGET = "http://localhost:8001";

export function backendHealthUrl(target = DEFAULT_BACKEND_TARGET) {
  return new URL("/health", target.endsWith("/") ? target : `${target}/`).toString();
}

export async function checkDevBackend({
  target = process.env.DEV_API_PROXY_TARGET || DEFAULT_BACKEND_TARGET,
  fetchImpl = globalThis.fetch,
  timeoutMs = 3_000,
} = {}) {
  const healthUrl = backendHealthUrl(target);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetchImpl(healthUrl, {
      headers: { accept: "application/json" },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const payload = await response.json();
    if (payload?.status !== "ok") {
      throw new Error("unexpected health response");
    }
    return healthUrl;
  } finally {
    clearTimeout(timeout);
  }
}

async function main() {
  if (process.env.SKIP_DEV_BACKEND_CHECK === "1") {
    console.warn("[dev] 已跳过后端健康检查；仅在明确只开发公开页面时使用。");
    return;
  }

  try {
    const healthUrl = await checkDevBackend();
    console.log(`[dev] 后端健康检查通过：${healthUrl}`);
  } catch (error) {
    const target = process.env.DEV_API_PROXY_TARGET || DEFAULT_BACKEND_TARGET;
    console.error(
      [
        `[dev] 后端不可用，前端未启动：${backendHealthUrl(target)}`,
        `[dev] 原因：${error instanceof Error ? error.message : String(error)}`,
        "[dev] 请先启动 backend-dev：docker compose --profile dev up -d --build backend-dev",
        "[dev] 或按 README 在 backend/ 中启动本地 uvicorn。",
      ].join("\n")
    );
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await main();
}
