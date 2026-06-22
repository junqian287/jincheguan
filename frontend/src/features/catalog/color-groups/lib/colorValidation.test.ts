import test from "node:test";
import assert from "node:assert/strict";
import { isValidColorName, normalizeColor } from "./colorValidation";

test("normalizeColor keeps single colors and normalizes dual-tone separators", () => {
  assert.equal(normalizeColor(" 冰沙绿 "), "冰沙绿");
  assert.equal(normalizeColor("冰沙绿／奶白"), "冰沙绿/奶白");
  assert.equal(normalizeColor("冰沙绿 / 奶白"), "冰沙绿/奶白");
});

test("isValidColorName keeps existing single-color behavior", () => {
  assert.equal(isValidColorName("冰沙绿"), true);
  assert.equal(isValidColorName("中国红"), true);
  assert.equal(isValidColorName("普通款"), false);
});

test("isValidColorName allows slash-structured dual-tone text without semantic color checks", () => {
  assert.equal(isValidColorName("冰沙绿/奶白"), true);
  assert.equal(isValidColorName("普通款/豪华版"), true);
});

test("isValidColorName rejects malformed dual-tone structures", () => {
  assert.equal(isValidColorName("冰沙绿/"), false);
  assert.equal(isValidColorName("/奶白"), false);
  assert.equal(isValidColorName("冰沙绿//奶白"), false);
});
