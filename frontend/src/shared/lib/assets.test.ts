import assert from "node:assert/strict";
import test from "node:test";
import { resolvePublicAssetUrl } from "@/shared/lib/assets";

test("built-in vehicle library images stay on the frontend origin", () => {
  const input = "/vehicle-image-library/two-wheel/NZ.avif";

  assert.equal(resolvePublicAssetUrl(input), input);
});

test("uploaded object references still resolve against the asset service", () => {
  const previousValue = process.env.NEXT_PUBLIC_ASSET_BASE_URL;
  process.env.NEXT_PUBLIC_ASSET_BASE_URL = "https://assets.example.com";

  try {
    assert.equal(
      resolvePublicAssetUrl("tenants/demo/vehicle-images/example.avif"),
      "https://assets.example.com/tenants/demo/vehicle-images/example.avif"
    );
  } finally {
    if (previousValue === undefined) {
      delete process.env.NEXT_PUBLIC_ASSET_BASE_URL;
    } else {
      process.env.NEXT_PUBLIC_ASSET_BASE_URL = previousValue;
    }
  }
});
