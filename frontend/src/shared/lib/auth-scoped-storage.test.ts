import test from "node:test";
import assert from "node:assert/strict";

import {
  AUTH_SCOPED_STORAGE_PREFIXES,
  buildUserStorageScope,
  clearAuthScopedBrowserState,
  scopedStorageKey,
} from "./auth-scoped-storage";
import type { User } from "@/shared/auth/types/user";

const userA = {
  id: "user-a",
  company_id: "company-a",
} as User;

const userB = {
  id: "user-b",
  company_id: "company-b",
} as User;

test("scopedStorageKey includes company and user scope", () => {
  assert.notEqual(
    scopedStorageKey("jincheguan.pageState.v1", "finance.search", buildUserStorageScope(userA)),
    scopedStorageKey("jincheguan.pageState.v1", "finance.search", buildUserStorageScope(userB))
  );
});

test("clearAuthScopedBrowserState removes only Jincheguan auth scoped state", () => {
  const removed: string[] = [];
  const keys = [
    "jincheguan.pageState.v1.company-a:user-a.finance.search",
    "jincheguan.pageTabs.v1.company-a:user-a.openTabs",
    "jincheguan.stockOut.plateHandling.v1.company-a:user-a.enabled",
    "jincheguan.assistant.conversationId.company-a:user-a",
    "jincheguan.assistant.float.position",
    "other.product.key",
  ];
  const storage = {
    get length() {
      return keys.length;
    },
    key(index: number) {
      return keys[index] ?? null;
    },
    removeItem(key: string) {
      removed.push(key);
    },
  } as Storage;

  clearAuthScopedBrowserState(storage);

  assert.deepEqual(
    removed.sort(),
    [
      "jincheguan.assistant.conversationId.company-a:user-a",
      "jincheguan.assistant.float.position",
      "jincheguan.pageTabs.v1.company-a:user-a.openTabs",
      "jincheguan.pageState.v1.company-a:user-a.finance.search",
      "jincheguan.stockOut.plateHandling.v1.company-a:user-a.enabled",
    ].sort()
  );
  assert.equal(
    removed.every((key) => AUTH_SCOPED_STORAGE_PREFIXES.some((prefix) => key.startsWith(prefix))),
    true
  );
});
