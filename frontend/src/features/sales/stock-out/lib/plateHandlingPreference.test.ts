import test from "node:test";
import assert from "node:assert/strict";

import {
  getStockOutPlateHandlingPreference,
  getStockOutPlateHandlingPreferenceKey,
  setStockOutPlateHandlingPreference,
  STOCK_OUT_PLATE_HANDLING_STORAGE_PREFIX,
} from "./plateHandlingPreference";

function createMemoryStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    get length() {
      return data.size;
    },
    key(index: number) {
      return Array.from(data.keys())[index] ?? null;
    },
    getItem(key: string) {
      return data.get(key) ?? null;
    },
    setItem(key: string, value: string) {
      data.set(key, value);
    },
    removeItem(key: string) {
      data.delete(key);
    },
    clear() {
      data.clear();
    },
  } as Storage;
}

test("stock-out plate handling preference defaults to enabled", () => {
  const storage = createMemoryStorage();

  assert.equal(getStockOutPlateHandlingPreference("company-a:user-a", storage), true);
});

test("stock-out plate handling preference is scoped by company and user", () => {
  const storage = createMemoryStorage();
  const userAScope = "company-a:user-a";
  const userBScope = "company-a:user-b";

  setStockOutPlateHandlingPreference(userAScope, false, storage);

  assert.equal(getStockOutPlateHandlingPreference(userAScope, storage), false);
  assert.equal(getStockOutPlateHandlingPreference(userBScope, storage), true);
  assert.match(
    getStockOutPlateHandlingPreferenceKey(userAScope),
    new RegExp(`^${STOCK_OUT_PLATE_HANDLING_STORAGE_PREFIX}\\.company-a:user-a\\.enabled$`)
  );
});
