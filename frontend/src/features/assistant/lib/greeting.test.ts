import test from "node:test";
import assert from "node:assert/strict";
import { getAssistantTimeGreeting } from "./greeting";

test("getAssistantTimeGreeting returns time based assistant greeting", () => {
  assert.equal(getAssistantTimeGreeting(new Date("2026-06-11T09:00:00+08:00")), "上午好");
  assert.equal(getAssistantTimeGreeting(new Date("2026-06-11T12:00:00+08:00")), "中午好");
  assert.equal(getAssistantTimeGreeting(new Date("2026-06-11T15:00:00+08:00")), "下午好");
  assert.equal(getAssistantTimeGreeting(new Date("2026-06-11T20:00:00+08:00")), "晚上好");
  assert.equal(getAssistantTimeGreeting(new Date("2026-06-11T02:00:00+08:00")), "晚上好");
});
