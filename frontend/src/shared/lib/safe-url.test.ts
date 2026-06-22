import test from "node:test";
import assert from "node:assert/strict";
import { safeExternalHref } from "./safe-url";

test("safeExternalHref allows http and https links", () => {
  assert.equal(safeExternalHref("https://files.example.com/a.jpg"), "https://files.example.com/a.jpg");
  assert.equal(safeExternalHref("http://localhost:9002/a.jpg"), "http://localhost:9002/a.jpg");
});

test("safeExternalHref rejects scriptable schemes", () => {
  assert.equal(safeExternalHref("javascript:alert(1)"), undefined);
  assert.equal(safeExternalHref("data:text/html,hello"), undefined);
});
