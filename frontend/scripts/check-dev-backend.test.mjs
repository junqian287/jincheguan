import test from "node:test";
import assert from "node:assert/strict";
import { backendHealthUrl, checkDevBackend } from "./check-dev-backend.mjs";

test("builds the health URL from the configured proxy target", () => {
  assert.equal(backendHealthUrl("http://backend-dev:8000"), "http://backend-dev:8000/health");
});

test("accepts a healthy backend", async () => {
  const healthUrl = await checkDevBackend({
    target: "http://backend-dev:8000",
    fetchImpl: async () => new Response(JSON.stringify({ status: "ok" }), { status: 200 }),
  });

  assert.equal(healthUrl, "http://backend-dev:8000/health");
});

test("rejects an unavailable backend response", async () => {
  await assert.rejects(
    checkDevBackend({
      target: "http://localhost:8001",
      fetchImpl: async () => new Response("Internal Server Error", { status: 500 }),
    }),
    /HTTP 500/
  );
});
