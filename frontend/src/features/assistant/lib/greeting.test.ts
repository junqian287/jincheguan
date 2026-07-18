import test from "node:test";
import assert from "node:assert/strict";
import { getAssistantTimeGreeting } from "./greeting";

test("getAssistantTimeGreeting returns time based assistant greeting", () => {
  assert.equal(getAssistantTimeGreeting(new Date(2026, 5, 11, 6)), "早上好");
  assert.equal(getAssistantTimeGreeting(new Date(2026, 5, 11, 9)), "上午好");
  assert.equal(getAssistantTimeGreeting(new Date(2026, 5, 11, 12)), "中午好");
  assert.equal(getAssistantTimeGreeting(new Date(2026, 5, 11, 15)), "下午好");
  assert.equal(getAssistantTimeGreeting(new Date(2026, 5, 11, 20)), "晚上好");
  assert.equal(getAssistantTimeGreeting(new Date(2026, 5, 11, 2)), "晚上好");
});
